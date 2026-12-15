"""One authority for how an LLM endpoint behaves on the concurrency path.

Every caller that needs to know whether an endpoint is cloud or local, or
how its capacity is decided, asks :func:`resolve_provider_profile`. The
answer comes from ``prep/data/concurrency_limits.json``; nothing here, and
nothing that calls it, names a provider.

Capacity models:

``fixed_plan``
    The provider queues requests over the plan's concurrency instead of
    rejecting them, so the plan number the user picked is the ceiling and
    no response can teach us a better one. Ollama Cloud only.
``adaptive``
    The provider rejects over-limit requests, so capacity is discovered
    from demand and rejections, under an optional user ceiling. Every other
    cloud endpoint, including any OpenAI-compatible host this table has
    never heard of.
``local``
    A server on this machine or this network. Capacity is the user's
    ``local_concurrency``.

This module does no settings I/O: callers pass the endpoint mapping in.
The dashboard has the same matcher in TypeScript
(``packages/ui/src/components/llm/providerProfile.ts``); both are held to
``tests/fixtures/provider_profile_cases.json``.
"""
from __future__ import annotations

import functools
import ipaddress
import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

logger = logging.getLogger(__name__)

CapacityModel = Literal["fixed_plan", "adaptive", "local"]

_TABLE_PATH = Path(__file__).resolve().parents[2] / "data" / "concurrency_limits.json"

# Used only when the table cannot be read or names no default.
_FALLBACK_CLOUD_KEY = "openai_compatible"
_FALLBACK_LOCAL_KEY = "local_server"

# Address ranges that are never a public internet host. Listed out rather
# than taken from ``ipaddress.is_private`` so the TypeScript matcher can
# hold the same list.
_LOCAL_V4 = tuple(
    ipaddress.ip_network(cidr)
    for cidr in (
        "0.0.0.0/8",        # "this host"
        "10.0.0.0/8",       # private
        "100.64.0.0/10",    # carrier-grade NAT, Tailscale
        "127.0.0.0/8",      # loopback
        "169.254.0.0/16",   # link-local
        "172.16.0.0/12",    # private
        "192.168.0.0/16",   # private
    )
)
_LOCAL_V6 = tuple(
    ipaddress.ip_network(cidr)
    for cidr in (
        "::/128",       # unspecified
        "::1/128",      # loopback
        "fc00::/7",     # unique local
        "fe80::/10",    # link-local
    )
)


@dataclass(frozen=True)
class ProviderProfile:
    """How one endpoint, or one of its scheduler slots, behaves."""

    table_key: str
    is_cloud: bool
    capacity_model: CapacityModel
    label: str

    @property
    def cloud_only(self) -> bool:
        """True when the endpoint has a cloud slot and no local one.

        Ollama and the local servers keep both a ``local:`` and a
        ``cloud:`` slot, as they always have; an adaptive cloud endpoint
        has nothing local to schedule.
        """
        return self.capacity_model == "adaptive"

    @property
    def offers_auto(self) -> bool:
        """Whether ``cloud_concurrency == 0`` (Auto) means anything here."""
        return self.capacity_model == "adaptive"


@functools.lru_cache(maxsize=1)
def load_limits_table() -> dict[str, Any]:
    """Read ``concurrency_limits.json`` once per process.

    Returns an empty dict when the file cannot be read; resolution then
    falls back to classifying by host alone.
    """
    try:
        data = json.loads(_TABLE_PATH.read_text())
    except Exception as exc:
        logger.warning("provider_profile: cannot read %s: %s", _TABLE_PATH, exc)
        return {}
    return data if isinstance(data, dict) else {}


def endpoint_host(url: str) -> str:
    """The lower-cased host of an endpoint URL, or ``""``.

    Accepts URLs without a scheme (``localhost:1234/v1``), scheme-relative
    URLs (``//gpu-box:8000/v1``), and IPv6 literals (``http://[::1]:1234``).
    """
    raw = (url or "").strip()
    if not raw:
        return ""
    if "://" not in raw and not raw.startswith("//"):
        raw = "//" + raw
    try:
        host = urlsplit(raw).hostname or ""
    except ValueError:
        return ""
    return host.lower().rstrip(".")


def _parse_ipv4_lenient(host: str) -> tuple[bool, ipaddress.IPv4Address | None]:
    """Parse canonical, shorthand, hex, or octal IPv4 forms without DNS.

    Returns ``(looks_numeric_ipv4, parsed_ipv4_or_None)``. When
    ``looks_numeric_ipv4`` is True and the address is None (e.g. ``256.1.1.1``),
    the string is an invalid IPv4 literal rather than a public DNS host.
    """
    parts = host.split(".")
    if len(parts) < 2:
        return False, None
    numeric_tokens = True
    values: list[int] = []
    valid = len(parts) <= 4
    for idx, part in enumerate(parts):
        if part.startswith("0x"):
            hex_digits = part[2:]
            if not hex_digits or any(ch not in "0123456789abcdef" for ch in hex_digits):
                return False, None
            val = int(hex_digits, 16)
        elif part.isdigit():
            if len(part) > 1 and part.startswith("0"):
                if any(ch not in "01234567" for ch in part):
                    valid = False
                    val = -1
                else:
                    val = int(part, 8)
            else:
                val = int(part, 10)
        else:
            return False, None
        values.append(val)
    if not valid:
        return numeric_tokens, None
    for prefix_val in values[:-1]:
        if prefix_val < 0 or prefix_val > 255:
            return True, None
    tail_max = (1 << (8 * (5 - len(values)))) - 1
    if values[-1] < 0 or values[-1] > tail_max:
        return True, None
    combined = 0
    for prefix_val in values[:-1]:
        combined = (combined << 8) | prefix_val
    shift = 8 * (5 - len(values))
    combined = (combined << shift) | values[-1]
    return True, ipaddress.IPv4Address(combined)


def _ip_is_local(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return _ip_is_local(ip.ipv4_mapped)
        return any(ip in net for net in _LOCAL_V6)
    return any(ip in net for net in _LOCAL_V4)


def is_local_host(host: str, table: Mapping[str, Any] | None = None) -> bool:
    """True unless ``host`` is clearly a public internet host.

    Local: no host at all, loopback / private / link-local / CGNAT
    addresses (IPv4 and IPv6), single-label names (``gpu-box``), and the
    names and suffixes listed under ``local_hosts`` in the table
    (``localhost``, ``*.local``, ``*.lan``, ``*.ts.net`` and the rest).
    """
    host = (host or "").strip().lower().rstrip(".")
    if not host:
        return True
    try:
        ip = ipaddress.ip_address(host.split("%", 1)[0])
    except ValueError:
        looks_numeric, v4 = _parse_ipv4_lenient(host)
        if looks_numeric:
            return True if v4 is None else _ip_is_local(v4)
    else:
        return _ip_is_local(ip)
    if "." not in host:
        return True
    rules = (table if table is not None else load_limits_table()).get("local_hosts") or {}
    if host in (rules.get("exact") or ()):
        return True
    return any(host.endswith(suffix) for suffix in (rules.get("suffixes") or ()))


def _host_matches(host: str, suffixes: Any) -> bool:
    return any(
        host == str(s).lower() or host.endswith("." + str(s).lower())
        for s in (suffixes or ())
    )


def _match_key(table: Mapping[str, Any], provider: str, host: str) -> str:
    """Pick the table entry for a provider id and host.

    A rule that names the host wins over one that names only the provider.
    An endpoint no rule names is classified by its host: local hosts get
    the default local entry, anything else the default cloud entry.
    """
    providers = table.get("providers") or {}
    by_provider: str | None = None
    for key, entry in providers.items():
        for rule in (entry or {}).get("match") or ():
            if provider not in (rule.get("providers") or ()):
                continue
            if rule.get("hosts"):
                if _host_matches(host, rule["hosts"]):
                    return str(key)
            elif by_provider is None:
                by_provider = str(key)
    if by_provider is not None:
        return by_provider
    if is_local_host(host, table):
        return str(table.get("default_local_provider") or _FALLBACK_LOCAL_KEY)
    return str(table.get("default_cloud_provider") or _FALLBACK_CLOUD_KEY)


def _profile_for_key(table: Mapping[str, Any], key: str) -> ProviderProfile:
    entry = (table.get("providers") or {}).get(key) or {}
    model = entry.get("capacity_model")
    if model not in ("fixed_plan", "adaptive", "local"):
        local_key = table.get("default_local_provider") or _FALLBACK_LOCAL_KEY
        model = "local" if key == local_key else "adaptive"
    return ProviderProfile(
        table_key=key,
        is_cloud=model != "local",
        capacity_model=model,
        label=str(entry.get("label") or key),
    )


def resolve_provider_profile(
    endpoint: Mapping[str, Any],
    *,
    slot_is_cloud: bool | None = None,
) -> ProviderProfile:
    """Map a saved endpoint to its behaviour.

    ``endpoint`` needs ``provider`` and ``url`` (or ``base_url``).

    ``slot_is_cloud`` asks about one of the endpoint's two scheduler slots
    instead of the endpoint itself. It matters for an Ollama endpoint,
    whose ``cloud:`` slot carries Ollama Cloud traffic proxied through a
    local server and so follows the Ollama Cloud entry, and whose
    ``local:`` slot follows the local one. For every other endpoint the
    answer is the endpoint's own profile.
    """
    table = load_limits_table()
    provider = str(endpoint.get("provider") or "ollama").strip().lower()
    host = endpoint_host(str(endpoint.get("base_url") or endpoint.get("url") or ""))
    key = _match_key(table, provider, host)
    if slot_is_cloud is not None:
        entry = (table.get("providers") or {}).get(key) or {}
        key = str(entry.get("cloud_slot" if slot_is_cloud else "local_slot") or key)
    return _profile_for_key(table, key)


def default_cloud_profile() -> ProviderProfile:
    """The profile of a cloud endpoint nothing is known about."""
    table = load_limits_table()
    return _profile_for_key(
        table, str(table.get("default_cloud_provider") or _FALLBACK_CLOUD_KEY),
    )
