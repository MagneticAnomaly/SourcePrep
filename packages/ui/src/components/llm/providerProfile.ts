/**
 * Map an endpoint to its entry in the provider limits table.
 *
 * The TypeScript twin of `prep.services.pipeline.provider_profile`: the
 * daemon decides how an endpoint's capacity is managed from
 * `concurrency_limits.json` (served at `/llm/plan-limits`), and the form
 * that edits the endpoint has to reach the same answer before the user
 * saves. Nothing here names a provider. The rules are data in the table:
 *
 * - `match` rules name provider ids and, optionally, host suffixes. A rule
 *   that names the host wins over one that names only the provider.
 * - An endpoint no rule names is classified by its host: a local host gets
 *   `default_local_provider`, anything else `default_cloud_provider`.
 *
 * Both matchers are held to `tests/fixtures/provider_profile_cases.json`.
 */

export type CapacityModel = 'fixed_plan' | 'adaptive' | 'local';

export interface ProviderMatchRule {
  providers: string[];
  hosts?: string[];
}

export interface ProviderTableEntry {
  label?: string;
  capacity_model?: CapacityModel;
  match?: ProviderMatchRule[];
}

export interface ProviderTable {
  default_cloud_provider?: string;
  default_local_provider?: string;
  local_hosts?: { exact?: string[]; suffixes?: string[] };
  providers: Record<string, ProviderTableEntry>;
}

export interface ProviderProfile {
  tableKey: string;
  isCloud: boolean;
  capacityModel: CapacityModel;
  label: string;
}

const FALLBACK_CLOUD_KEY = 'openai_compatible';
const FALLBACK_LOCAL_KEY = 'local_server';

/** The lower-cased host of an endpoint URL, or ''. Accepts URLs without a
 * scheme (`localhost:1234/v1`) and IPv6 literals (`http://[::1]:1234`). */
export function endpointHost(url: string): string {
  const raw = (url ?? '').trim();
  if (!raw) return '';
  const target = raw.startsWith('//')
    ? `http:${raw}`
    : raw.includes('://')
      ? raw
      : `http://${raw}`;
  let host = '';
  try {
    host = new URL(target).hostname;
  } catch {
    return '';
  }
  host = host.toLowerCase();
  if (host.startsWith('[') && host.endsWith(']')) host = host.slice(1, -1);
  return host.replace(/\.+$/, '');
}

/** Parse canonical, shorthand, hex, or octal IPv4 forms without DNS.
 * Mirrors `_parse_ipv4_lenient` in provider_profile.py. */
function parseIpv4Lenient(host: string): { looksNumeric: boolean; octets: number[] | null } {
  const parts = host.split('.');
  if (parts.length < 2) return { looksNumeric: false, octets: null };
  let valid = parts.length <= 4;
  const values: number[] = [];
  for (const part of parts) {
    if (part.startsWith('0x')) {
      const hex = part.slice(2);
      if (!hex || !/^[0-9a-f]+$/.test(hex)) {
        return { looksNumeric: false, octets: null };
      }
      values.push(parseInt(hex, 16));
    } else if (/^\d+$/.test(part)) {
      if (part.length > 1 && part.startsWith('0')) {
        if (!/^[0-7]+$/.test(part)) {
          valid = false;
          values.push(-1);
        } else {
          values.push(parseInt(part, 8));
        }
      } else {
        values.push(Number(part));
      }
    } else {
      return { looksNumeric: false, octets: null };
    }
  }
  if (!valid) return { looksNumeric: true, octets: null };
  for (let i = 0; i < values.length - 1; i++) {
    if (!Number.isInteger(values[i]) || values[i] < 0 || values[i] > 255) {
      return { looksNumeric: true, octets: null };
    }
  }
  const shift = 8 * (5 - values.length);
  const tailMax = (shift === 32 ? 0xffffffff : (1 << shift) - 1) >>> 0;
  const last = values[values.length - 1];
  if (!Number.isInteger(last) || last < 0 || last > tailMax) {
    return { looksNumeric: true, octets: null };
  }
  let combined = 0;
  for (let i = 0; i < values.length - 1; i++) {
    combined = ((combined << 8) | values[i]) >>> 0;
  }
  combined = ((combined * (1 << shift)) + last) >>> 0;
  return {
    looksNumeric: true,
    octets: [
      (combined >>> 24) & 0xff,
      (combined >>> 16) & 0xff,
      (combined >>> 8) & 0xff,
      combined & 0xff,
    ],
  };
}

/** The ranges that are never a public internet host. The same list as
 * `_LOCAL_V4` in provider_profile.py. */
function ipv4IsLocal([a, b]: number[]): boolean {
  return (
    a === 0 ||                          // 0.0.0.0/8      "this host"
    a === 10 ||                         // 10.0.0.0/8     private
    (a === 100 && b >= 64 && b <= 127) || // 100.64.0.0/10  CGNAT, Tailscale
    a === 127 ||                        // 127.0.0.0/8    loopback
    (a === 169 && b === 254) ||         // 169.254.0.0/16 link-local
    (a === 172 && b >= 16 && b <= 31) || // 172.16.0.0/12  private
    (a === 192 && b === 168)            // 192.168.0.0/16 private
  );
}

/** Classify an IPv6 literal, or return null if `host` is not one. */
function ipv6IsLocal(host: string): boolean | null {
  if (!host.includes(':')) return null;
  const address = host.split('%')[0];
  if (!/^[0-9a-f:.]+$/.test(address)) return null;
  if (address === '::' || address === '::1') return true;
  // IPv4-mapped, in either spelling: ::ffff:127.0.0.1 or ::ffff:7f00:1.
  const dotted = /^::ffff:(\d{1,3}(?:\.\d{1,3}){3})$/.exec(address);
  if (dotted) {
    const parsed = parseIpv4Lenient(dotted[1]);
    return parsed.octets ? ipv4IsLocal(parsed.octets) : false;
  }
  const hex = /^::ffff:([0-9a-f]{1,4}):([0-9a-f]{1,4})$/.exec(address);
  if (hex) {
    const high = parseInt(hex[1], 16);
    const low = parseInt(hex[2], 16);
    return ipv4IsLocal([high >> 8, high & 0xff, low >> 8, low & 0xff]);
  }
  const first = address.startsWith('::') ? 0 : parseInt(address.split(':')[0], 16);
  if (Number.isNaN(first)) return false;
  return (
    (first & 0xfe00) === 0xfc00 ||      // fc00::/7   unique local
    (first & 0xffc0) === 0xfe80         // fe80::/10  link-local
  );
}

/** True unless `host` is clearly a public internet host. */
export function isLocalHost(host: string, table?: Pick<ProviderTable, 'local_hosts'>): boolean {
  const name = (host ?? '').trim().toLowerCase().replace(/\.+$/, '');
  if (!name) return true;
  const v6 = ipv6IsLocal(name);
  if (v6 !== null) return v6;
  const v4 = parseIpv4Lenient(name);
  if (v4.looksNumeric) return v4.octets ? ipv4IsLocal(v4.octets) : true;
  if (!name.includes('.')) return true;
  const rules = table?.local_hosts ?? {};
  if ((rules.exact ?? []).includes(name)) return true;
  return (rules.suffixes ?? []).some((suffix) => name.endsWith(suffix));
}

function hostMatches(host: string, suffixes: string[]): boolean {
  return suffixes.some((suffix) => {
    const s = suffix.toLowerCase();
    return host === s || host.endsWith(`.${s}`);
  });
}

function matchKey(table: ProviderTable, provider: string, host: string): string {
  let byProvider: string | null = null;
  for (const [key, entry] of Object.entries(table.providers ?? {})) {
    for (const rule of entry?.match ?? []) {
      if (!(rule.providers ?? []).includes(provider)) continue;
      if (rule.hosts && rule.hosts.length > 0) {
        if (hostMatches(host, rule.hosts)) return key;
      } else if (byProvider === null) {
        byProvider = key;
      }
    }
  }
  if (byProvider !== null) return byProvider;
  return isLocalHost(host, table)
    ? table.default_local_provider ?? FALLBACK_LOCAL_KEY
    : table.default_cloud_provider ?? FALLBACK_CLOUD_KEY;
}

/** Resolve an endpoint's provider id and URL to its table entry. */
export function resolveProviderProfile(
  table: ProviderTable,
  provider: string,
  url: string,
): ProviderProfile {
  const id = (provider || 'ollama').trim().toLowerCase();
  const tableKey = matchKey(table, id, endpointHost(url));
  const entry = table.providers?.[tableKey];
  const localKey = table.default_local_provider ?? FALLBACK_LOCAL_KEY;
  const capacityModel: CapacityModel =
    entry?.capacity_model ?? (tableKey === localKey ? 'local' : 'adaptive');
  return {
    tableKey,
    isCloud: capacityModel !== 'local',
    capacityModel,
    label: entry?.label ?? tableKey,
  };
}

/** True when the endpoint's form should show the plan dropdown: a cloud
 * endpoint, on a fixed plan or adaptive. */
export function providerNeedsCloudPlan(table: ProviderTable, provider: string, url: string): boolean {
  return resolveProviderProfile(table, provider, url).isCloud;
}

/** The table key whose label, tiers and Auto option the plan dropdown shows. */
export function mapProviderToTableKey(table: ProviderTable, provider: string, url: string): string {
  return resolveProviderProfile(table, provider, url).tableKey;
}
