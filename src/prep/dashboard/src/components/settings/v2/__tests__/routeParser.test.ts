import { describe, it, expect } from 'vitest';
import {
  PROJECT_PAGES, GLOBAL_PAGES, DEVELOPER_PAGES,
  parseSettingsParam, buildSettingsParam, isKnownPage, parseSettingsFocus,
} from '../routeParser';

describe('parseSettingsParam', () => {
  it('returns null when search string has no settings param', () => {
    expect(parseSettingsParam('?foo=bar')).toBeNull();
  });
  it('returns the page id when present and known', () => {
    expect(parseSettingsParam('?settings=sources')).toBe('sources');
  });
  it('returns null when the page id is unknown', () => {
    expect(parseSettingsParam('?settings=not-a-page')).toBeNull();
  });
  it('preserves hyphenated page ids', () => {
    expect(parseSettingsParam('?settings=trace-indexing')).toBe('trace-indexing');
    expect(parseSettingsParam('?settings=ai-models')).toBe('ai-models');
  });
});

describe('buildSettingsParam', () => {
  it('writes the param preserving other query keys', () => {
    const s = buildSettingsParam('?foo=bar', 'appearance');
    expect(s).toContain('foo=bar');
    expect(s).toContain('settings=appearance');
  });
  it('removes the param when page is null', () => {
    const s = buildSettingsParam('?foo=bar&settings=sources', null);
    expect(s).toContain('foo=bar');
    expect(s).not.toContain('settings=');
  });
  it('writes a focus row with the page', () => {
    const s = buildSettingsParam('', 'ai-models', 'large_model');
    expect(parseSettingsParam(s)).toBe('ai-models');
    expect(parseSettingsFocus(s)).toBe('large_model');
  });
  it('drops a stale focus when the page changes', () => {
    const s = buildSettingsParam('?settings=ai-models&focus=large_model', 'appearance');
    expect(parseSettingsFocus(s)).toBeNull();
  });
  it('drops focus when closing', () => {
    const s = buildSettingsParam('?settings=ai-models&focus=large_model', null);
    expect(s).toBe('');
  });
});

describe('isKnownPage', () => {
  it('accepts every Project page', () => {
    for (const p of PROJECT_PAGES) expect(isKnownPage(p)).toBe(true);
  });
  it('accepts every Global page', () => {
    for (const p of GLOBAL_PAGES) expect(isKnownPage(p)).toBe(true);
  });
  it('accepts every Developer page', () => {
    for (const p of DEVELOPER_PAGES) expect(isKnownPage(p)).toBe(true);
  });
  it('rejects unknown ids', () => {
    expect(isKnownPage('zzz')).toBe(false);
  });
});
