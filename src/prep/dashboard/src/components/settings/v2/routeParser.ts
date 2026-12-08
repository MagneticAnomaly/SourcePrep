export const PROJECT_PAGES = [
  'sources', 'trace-indexing', 'deep-analysis', 'danger-zone',
] as const;

export const GLOBAL_PAGES = [
  'ai-models', 'appearance', 'chunking-embeddings', 'pipeline-defaults', 'license', 'integrations',
] as const;

export const DEVELOPER_PAGES = [
  'developer-debug', 'developer-diagnostics', 'developer-reset',
] as const;

export type ProjectPageId = typeof PROJECT_PAGES[number];
export type GlobalPageId = typeof GLOBAL_PAGES[number];
export type DeveloperPageId = typeof DEVELOPER_PAGES[number];
export type SettingsPageId = ProjectPageId | GlobalPageId | DeveloperPageId;

const ALL: readonly string[] = [...PROJECT_PAGES, ...GLOBAL_PAGES, ...DEVELOPER_PAGES];

export function isKnownPage(id: string): id is SettingsPageId {
  return ALL.includes(id);
}

export function parseSettingsParam(search: string): SettingsPageId | null {
  const params = new URLSearchParams(search);
  const raw = params.get('settings');
  if (!raw) return null;
  return isKnownPage(raw) ? raw : null;
}

/**
 * `?focus=<row>` names a row inside the page to scroll to and highlight
 * (e.g. `?settings=ai-models&focus=large_model`).
 */
export function parseSettingsFocus(search: string): string | null {
  return new URLSearchParams(search).get('focus');
}

/** Builds the query string for a page. Changing page always drops `focus`
 *  unless a new one is given — a row id only means something on its page. */
export function buildSettingsParam(search: string, page: SettingsPageId | null, focus?: string | null): string {
  const params = new URLSearchParams(search);
  if (page === null) params.delete('settings');
  else params.set('settings', page);
  if (page !== null && focus) params.set('focus', focus);
  else params.delete('focus');
  const out = params.toString();
  return out ? `?${out}` : '';
}

export function scopeForPage(id: SettingsPageId): 'project' | 'global' | 'developer' {
  if ((PROJECT_PAGES as readonly string[]).includes(id)) return 'project';
  if ((GLOBAL_PAGES as readonly string[]).includes(id)) return 'global';
  return 'developer';
}
