import { Fragment, useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { ChevronDown, ChevronRight, Cloud, HardDrive, Plus, RefreshCw, Search, X } from 'lucide-react';
import { cn } from '../../../lib/utils';
import type { SavedEndpoint } from '../../../types';
import { decodeModelValue, encodeModelValue, sameModel } from './roles';

export interface ModelMeta {
  name: string;
  contextTokens?: number;
}

export interface ProviderGroup {
  endpoint: SavedEndpoint;
  /** Whether calls on this endpoint leave the machine. */
  cloud: boolean;
  models: ModelMeta[];
  loading?: boolean;
  /** On-demand Ollama Cloud models; listed only after the user asks. */
  extraModels?: ModelMeta[];
  extraLoading?: boolean;
  onShowExtra?: () => void;
}

export interface LeadingOption {
  value: string;
  label: string;
  hint?: string;
}

export interface ModelComboboxProps {
  value: string;
  groups: ProviderGroup[];
  /** Options above the provider groups ("Same as …", "Built-in"). */
  leading?: LeadingOption[];
  onChange: (value: string) => void;
  /** Fired when the list opens — the place to refresh model lists. */
  onOpen?: () => void;
  onRefresh?: (endpointId: string) => void;
  onConnectProvider?: () => void;
  /** Content of the closed trigger. */
  triggerContent: ReactNode;
  ariaLabel: string;
  id?: string;
  disabled?: boolean;
  /** Increment to open the list programmatically. */
  openSignal?: number;
  /** Highlights the "context" figure in amber below this many tokens. */
  minContext?: number;
  className?: string;
}

/** Single-provider lists up to this size open expanded; larger lists or
 *  multi-provider setups open as collapsed provider accordions. */
const AUTO_EXPAND_MAX_MODELS = 20;

type Item =
  | {
      type: 'option';
      value: string;
      label: string;
      hint?: string;
      meta?: ModelMeta;
      missing?: boolean;
      groupKey: string;
      indented?: boolean;
    }
  | {
      type: 'header';
      key: string;
      group: ProviderGroup;
      expanded: boolean;
      totalCount: number;
      matchCount: number;
      selectedModel?: string;
    }
  | { type: 'empty'; key: string; group: ProviderGroup }
  | { type: 'extra'; key: string; group: ProviderGroup };

type NavEntry =
  | { kind: 'option'; value: string; domId: string }
  | { kind: 'header'; endpointId: string; expanded: boolean; domId: string };

function formatContext(tokens: number): string {
  if (tokens >= 1_000_000) return `${+(tokens / 1_000_000).toFixed(1)}M ctx`;
  if (tokens >= 1_000) return `${Math.round(tokens / 1_000)}k ctx`;
  return `${tokens} ctx`;
}

function defaultExpandedFor(groups: ProviderGroup[]): Set<string> {
  if (groups.length === 1) {
    const g = groups[0];
    const count = g.models.length + (g.extraModels?.length ?? 0);
    if (count <= AUTO_EXPAND_MAX_MODELS) return new Set([g.endpoint.id]);
  }
  return new Set();
}

function matchesTokens(haystack: string, tokens: string[]): boolean {
  if (tokens.length === 0) return true;
  const lower = haystack.toLowerCase();
  return tokens.every((t) => lower.includes(t));
}

/**
 * One picker for "which model, on which provider".
 *
 * Connected providers render as collapsible accordions so large catalogs
 * (such as OpenRouter with 500+ models) never bury other providers. Typing
 * in the subtle filter bar searches across every provider — including closed
 * accordions — and clearing the filter returns hidden items back inside their
 * closed accordions.
 *
 * Accessibility: the filter field is a `combobox` that owns a `listbox`;
 * arrow keys move `aria-activedescendant`, Enter picks (or toggles a focused
 * provider accordion), Escape clears an active filter first and then closes.
 */
export function ModelCombobox({
  value,
  groups,
  leading = [],
  onChange,
  onOpen,
  onRefresh,
  onConnectProvider,
  triggerContent,
  ariaLabel,
  id,
  disabled,
  openSignal,
  minContext,
  className,
}: ModelComboboxProps) {
  const autoId = useId();
  const baseId = id ?? `model-combobox-${autoId}`;
  const listId = `${baseId}-list`;
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [active, setActive] = useState(0);
  const [expandedIds, setExpandedIds] = useState<Set<string>>(() => defaultExpandedFor(groups));
  // Temporary per-search collapses so clicking an accordion header during a
  // search still works without mutating the resting accordion state.
  const [searchCollapsedIds, setSearchCollapsedIds] = useState<Set<string>>(() => new Set());
  const userToggledRef = useRef(false);

  const triggerRef = useRef<HTMLButtonElement>(null);
  const popRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const [pos, setPos] = useState<{ top: number; left: number; width: number; maxHeight: number } | null>(null);

  const openList = useCallback(() => {
    if (disabled) return;
    userToggledRef.current = false;
    setExpandedIds(defaultExpandedFor(groups));
    setSearchCollapsedIds(new Set());
    setOpen(true);
    onOpen?.();
  }, [disabled, groups, onOpen]);

  const close = useCallback((refocus = true) => {
    setOpen(false);
    setQuery('');
    setSearchCollapsedIds(new Set());
    if (refocus) triggerRef.current?.focus();
  }, []);

  // If a single provider's models finish loading after open and exceed the
  // auto-expand cap (e.g. a 500-model OpenRouter fetch), fold it unless the
  // user already toggled accordions manually.
  useEffect(() => {
    if (!open || userToggledRef.current) return;
    setExpandedIds(defaultExpandedFor(groups));
  }, [open, groups]);

  // Programmatic open (e.g. after connecting a provider from this picker).
  const lastSignal = useRef(openSignal);
  useEffect(() => {
    if (openSignal !== undefined && openSignal !== lastSignal.current) {
      lastSignal.current = openSignal;
      openList();
    }
  }, [openSignal, openList]);

  const place = useCallback(() => {
    const el = triggerRef.current;
    if (!el) return;
    const r = el.getBoundingClientRect();
    const width = Math.max(r.width, 360);
    const left = Math.min(r.left, window.innerWidth - width - 8);
    const below = window.innerHeight - r.bottom - 12;
    const above = r.top - 12;
    const placeAbove = below < 240 && above > below;
    const maxHeight = Math.min(420, placeAbove ? above : below);
    setPos({
      top: placeAbove ? r.top - maxHeight - 4 : r.bottom + 4,
      left: Math.max(8, left),
      width,
      maxHeight,
    });
  }, []);

  useLayoutEffect(() => {
    if (!open) return;
    place();
    const onWin = () => place();
    window.addEventListener('resize', onWin);
    window.addEventListener('scroll', onWin, true);
    return () => {
      window.removeEventListener('resize', onWin);
      window.removeEventListener('scroll', onWin, true);
    };
  }, [open, place]);

  useEffect(() => {
    if (!open) return;
    requestAnimationFrame(() => inputRef.current?.focus());
    const onDown = (e: MouseEvent) => {
      const t = e.target as Node;
      if (!popRef.current?.contains(t) && !triggerRef.current?.contains(t)) close(false);
    };
    document.addEventListener('mousedown', onDown);
    return () => document.removeEventListener('mousedown', onDown);
  }, [open, close]);

  const tokens = useMemo(
    () => query.trim().toLowerCase().split(/\s+/).filter(Boolean),
    [query],
  );
  const isSearching = tokens.length > 0;

  const toggleGroup = useCallback((endpointId: string) => {
    if (isSearching) {
      setSearchCollapsedIds((prev) => {
        const next = new Set(prev);
        if (next.has(endpointId)) next.delete(endpointId);
        else next.add(endpointId);
        return next;
      });
      return;
    }
    userToggledRef.current = true;
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(endpointId)) next.delete(endpointId);
      else next.add(endpointId);
      return next;
    });
  }, [isSearching]);

  // ── Build the list ────────────────────────────────────────────
  const { items, matchedModelCount } = useMemo(() => {
    const out: Item[] = [];
    let matches = 0;

    for (const opt of leading) {
      if (matchesTokens(`${opt.label} ${opt.hint ?? ''}`, tokens)) {
        out.push({ type: 'option', value: opt.value, label: opt.label, hint: opt.hint, groupKey: 'leading' });
      }
    }

    // Pin a saved model that is no longer listed anywhere.
    const saved = decodeModelValue(value);
    if (saved) {
      const g = groups.find((x) => x.endpoint.id === saved.endpointId);
      const listed = g
        ? [...g.models, ...(g.extraModels ?? [])].some((m) => sameModel(m.name, saved.model))
        : false;
      const anyLoaded = g ? g.models.length > 0 : false;
      if (!listed && (anyLoaded || !g) && matchesTokens(saved.model, tokens)) {
        out.push({
          type: 'option',
          value,
          label: saved.model,
          hint: g ? `Not listed on ${g.endpoint.name}` : 'Provider removed',
          missing: true,
          groupKey: 'missing',
        });
      }
    }

    for (const g of groups) {
      const key = g.endpoint.id;
      const extra = g.extraModels ?? [];
      const seen = new Set(g.models.map((m) => m.name));
      const allModels = [...g.models, ...extra.filter((m) => !seen.has(m.name))];
      const matched = isSearching
        ? allModels.filter((m) => matchesTokens(`${g.endpoint.name} ${m.name}`, tokens))
        : allModels;

      if (isSearching && matched.length === 0) continue;
      matches += matched.length;

      // Searching temporarily reveals matches across every provider; clearing
      // the query restores the resting `expandedIds` accordion state.
      const expanded = isSearching ? !searchCollapsedIds.has(key) : expandedIds.has(key);
      const selectedModel = saved?.endpointId === key ? saved.model : undefined;

      out.push({
        type: 'header',
        key: `h-${key}`,
        group: g,
        expanded,
        totalCount: allModels.length,
        matchCount: matched.length,
        selectedModel,
      });

      if (expanded) {
        if (matched.length === 0) {
          out.push({ type: 'empty', key: `e-${key}`, group: g });
        } else {
          for (const m of matched) {
            out.push({
              type: 'option',
              value: encodeModelValue(key, m.name),
              label: m.name,
              meta: m,
              groupKey: key,
              indented: true,
            });
          }
        }
        if (g.onShowExtra && !isSearching) out.push({ type: 'extra', key: `x-${key}`, group: g });
      }
    }

    return { items: out, matchedModelCount: matches };
  }, [tokens, isSearching, leading, groups, value, expandedIds, searchCollapsedIds]);

  // Keyboard navigation steps through selectable options when searching (so
  // type + Enter always picks the top match immediately), and through both
  // options and provider accordion headers when browsing.
  const navEntries = useMemo<NavEntry[]>(() => {
    const out: NavEntry[] = [];
    for (const item of items) {
      if (item.type === 'option') {
        out.push({ kind: 'option', value: item.value, domId: `${baseId}-nav-${out.length}` });
      } else if (item.type === 'header' && !isSearching) {
        out.push({
          kind: 'header',
          endpointId: item.group.endpoint.id,
          expanded: item.expanded,
          domId: `${baseId}-nav-${out.length}`,
        });
      }
    }
    return out;
  }, [items, isSearching, baseId]);

  // Start on the current value (or its collapsed provider accordion) when opened.
  useEffect(() => {
    if (!open) return;
    const saved = decodeModelValue(value);
    const exactIdx = navEntries.findIndex((e) => e.kind === 'option' && e.value === value);
    if (exactIdx >= 0) {
      setActive(exactIdx);
      return;
    }
    if (saved) {
      const headerIdx = navEntries.findIndex((e) => e.kind === 'header' && e.endpointId === saved.endpointId);
      if (headerIdx >= 0) {
        setActive(headerIdx);
        return;
      }
    }
    setActive(0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  useEffect(() => {
    if (active >= navEntries.length) setActive(Math.max(0, navEntries.length - 1));
  }, [navEntries.length, active]);

  useEffect(() => {
    if (!open) return;
    const idToScroll = navEntries[active]?.domId;
    if (idToScroll) document.getElementById(idToScroll)?.scrollIntoView({ block: 'nearest' });
  }, [active, open, navEntries]);

  const pick = (v: string) => {
    onChange(v);
    close();
  };

  const clearQuery = () => {
    setQuery('');
    setSearchCollapsedIds(new Set());
    setActive(0);
    inputRef.current?.focus();
  };

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActive((i) => Math.min(navEntries.length - 1, i + 1));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActive((i) => Math.max(0, i - 1));
    } else if (e.key === 'Home') {
      e.preventDefault();
      setActive(0);
    } else if (e.key === 'End') {
      e.preventDefault();
      setActive(navEntries.length - 1);
    } else if (e.key === 'ArrowRight' && !isSearching) {
      const cur = navEntries[active];
      if (cur?.kind === 'header' && !cur.expanded) {
        e.preventDefault();
        toggleGroup(cur.endpointId);
      }
    } else if (e.key === 'ArrowLeft' && !isSearching) {
      const cur = navEntries[active];
      if (cur?.kind === 'header' && cur.expanded) {
        e.preventDefault();
        toggleGroup(cur.endpointId);
      }
    } else if (e.key === 'Enter') {
      e.preventDefault();
      const cur = navEntries[active];
      if (!cur) return;
      if (cur.kind === 'option') pick(cur.value);
      else toggleGroup(cur.endpointId);
    } else if (e.key === 'Escape') {
      e.preventDefault();
      e.stopPropagation();
      if (query) clearQuery();
      else close();
    } else if (e.key === 'Tab') {
      close(false);
    }
  };

  const totalModels = groups.reduce((n, g) => {
    const extra = g.extraModels ?? [];
    const seen = new Set(g.models.map((m) => m.name));
    return n + g.models.length + extra.filter((m) => !seen.has(m.name)).length;
  }, 0);

  let navCursor = -1;

  return (
    <div className={cn('relative min-w-0', className)}>
      <button
        ref={triggerRef}
        id={baseId}
        type="button"
        disabled={disabled}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={open ? listId : undefined}
        aria-label={ariaLabel}
        onClick={() => (open ? close(false) : openList())}
        onKeyDown={(e) => {
          if (e.key === 'ArrowDown' || e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            openList();
          }
        }}
        className={cn(
          'w-full h-9 flex items-center gap-2 rounded-md border border-border bg-surface px-2.5 text-left text-sm text-text',
          'transition-colors hover:border-text-muted/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-1 focus-visible:ring-offset-background',
          'disabled:cursor-not-allowed disabled:opacity-60',
          open && 'border-primary',
        )}
      >
        <span className="min-w-0 flex-1 truncate">{triggerContent}</span>
        <ChevronDown className="w-4 h-4 shrink-0 text-text-muted" aria-hidden />
      </button>

      {open && pos && createPortal(
        <div
          ref={popRef}
          className="fixed z-[140] flex flex-col rounded-md border border-border bg-surface shadow-[0_8px_24px_-6px_rgba(0,0,0,0.25)] overflow-hidden"
          style={{ top: pos.top, left: pos.left, width: pos.width, maxHeight: pos.maxHeight }}
        >
          {/* Subtle filter bar — searches across all providers, including closed accordions */}
          <div className="border-b border-border-subtle p-1.5">
            <div className="flex h-7 items-center gap-1.5 rounded border border-border-subtle/80 bg-surface-raised/50 px-2 transition-colors focus-within:border-primary/60 focus-within:bg-surface-raised">
              <Search className="w-3.5 h-3.5 text-text-muted shrink-0" aria-hidden />
              <input
                ref={inputRef}
                role="combobox"
                aria-expanded
                aria-controls={listId}
                aria-autocomplete="list"
                aria-activedescendant={
                  navEntries[active]?.kind === 'option' ? navEntries[active].domId : undefined
                }
                aria-label={`Search models for ${ariaLabel}`}
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setSearchCollapsedIds(new Set());
                  setActive(0);
                }}
                onKeyDown={onKey}
                placeholder={totalModels > 0 ? `Filter ${totalModels} models…` : 'Filter models…'}
                className="flex-1 min-w-0 bg-transparent text-xs text-text placeholder:text-text-muted focus:outline-none"
              />
              {isSearching && (
                <>
                  <span className="shrink-0 text-[11px] tabular-nums text-text-muted">
                    {matchedModelCount}
                  </span>
                  <button
                    type="button"
                    aria-label="Clear search"
                    onMouseDown={(e) => e.preventDefault()}
                    onClick={clearQuery}
                    className="shrink-0 rounded p-0.5 text-text-muted hover:bg-surface hover:text-text focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-primary"
                  >
                    <X className="w-3 h-3" aria-hidden />
                  </button>
                </>
              )}
            </div>
          </div>

          <ul id={listId} role="listbox" aria-label={ariaLabel} className="flex-1 overflow-y-auto py-1">
            {items.length === 0 && (
              <li className="px-3 py-3 text-sm text-text-muted">
                {groups.length === 0 ? 'No providers connected yet.' : `No models match “${query}”.`}
              </li>
            )}
            {items.map((item) => {
              if (item.type === 'header') {
                const g = item.group;
                const isNav = !isSearching;
                if (isNav) navCursor += 1;
                const navIdx = isNav ? navCursor : -1;
                const isFocused = isNav && navIdx === active;
                const domId = isNav ? `${baseId}-nav-${navIdx}` : undefined;
                const countLabel = g.loading && item.totalCount === 0
                  ? 'loading…'
                  : isSearching
                    ? `${item.matchCount} / ${item.totalCount}`
                    : String(item.totalCount);

                return (
                  <li
                    key={item.key}
                    role="presentation"
                    className={cn(
                      'border-t border-border-subtle first:border-t-0 mt-1 first:mt-0',
                      item.expanded && 'sticky top-0 z-10 bg-surface border-b border-border-subtle/70',
                    )}
                  >
                    <button
                      id={domId}
                      type="button"
                      aria-expanded={item.expanded}
                      onMouseEnter={() => { if (isNav) setActive(navIdx); }}
                      onMouseDown={(e) => e.preventDefault()}
                      onClick={() => toggleGroup(g.endpoint.id)}
                      className={cn(
                        'flex w-full items-center gap-1.5 px-2.5 py-2 text-left text-xs select-none transition-colors',
                        'hover:bg-surface-raised/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary',
                        isFocused && 'bg-primary/10',
                      )}
                    >
                      <ChevronRight
                        className={cn(
                          'w-3.5 h-3.5 shrink-0 text-text-muted motion-safe:transition-transform duration-150',
                          item.expanded && 'rotate-90',
                        )}
                        aria-hidden
                      />
                      {g.cloud
                        ? <Cloud className="w-3.5 h-3.5 shrink-0 text-text-muted" aria-hidden />
                        : <HardDrive className="w-3.5 h-3.5 shrink-0 text-text-muted" aria-hidden />}
                      <span className="shrink-0 max-w-[12rem] truncate font-medium text-text">{g.endpoint.name}</span>
                      <span className="shrink-0 text-text-subtle">· {g.cloud ? 'cloud' : 'local'}</span>

                      <span className="ml-auto flex min-w-0 items-center justify-end gap-2 pl-2">
                        {!item.expanded && item.selectedModel && (
                          <span className="min-w-0 max-w-[8rem] truncate rounded bg-primary/10 px-1.5 py-0.5 text-[11px] font-normal text-primary">
                            {item.selectedModel}
                          </span>
                        )}
                        <span className="shrink-0 text-[11px] tabular-nums text-text-muted">
                          {countLabel}
                        </span>
                      </span>
                    </button>
                  </li>
                );
              }
              if (item.type === 'empty') {
                const g = item.group;
                return (
                  <li key={item.key} role="presentation" className="flex items-center justify-between gap-2 pl-7 pr-3 py-1.5 text-xs text-text-muted">
                    <span>{g.loading ? 'Loading models…' : 'No models listed — is it running?'}</span>
                    {!g.loading && onRefresh && (
                      <button
                        type="button"
                        onMouseDown={(e) => e.preventDefault()}
                        onClick={() => onRefresh(g.endpoint.id)}
                        className="inline-flex items-center gap-1 text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-sm"
                      >
                        <RefreshCw className="w-3 h-3" aria-hidden /> Retry
                      </button>
                    )}
                  </li>
                );
              }
              if (item.type === 'extra') {
                const g = item.group;
                const shown = (g.extraModels?.length ?? 0) > 0;
                if (shown) return <Fragment key={item.key} />;
                return (
                  <li key={item.key} role="presentation" className="pl-7 pr-3 py-1">
                    <button
                      type="button"
                      onMouseDown={(e) => e.preventDefault()}
                      onClick={g.onShowExtra}
                      disabled={g.extraLoading}
                      className="inline-flex items-center gap-1.5 text-xs text-primary hover:underline disabled:text-text-muted disabled:no-underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-sm"
                    >
                      <Cloud className="w-3 h-3" aria-hidden />
                      {g.extraLoading ? 'Finding cloud models…' : 'Show on-demand cloud models'}
                    </button>
                  </li>
                );
              }

              navCursor += 1;
              const navIdx = navCursor;
              const domId = `${baseId}-nav-${navIdx}`;
              const selected = item.value === value;
              const ctx = item.meta?.contextTokens;
              const lowCtx = !!ctx && !!minContext && ctx < minContext;
              return (
                <li
                  key={`${item.groupKey}-${item.value}`}
                  id={domId}
                  role="option"
                  aria-selected={selected}
                  onMouseEnter={() => setActive(navIdx)}
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => pick(item.value)}
                  className={cn(
                    'mx-1 flex items-center gap-2 rounded py-1.5 pr-2 text-sm cursor-pointer',
                    item.indented ? 'pl-6' : 'pl-2',
                    navIdx === active ? 'bg-primary/10 text-text' : 'text-text',
                  )}
                >
                  <span className={cn('min-w-0 flex-1 truncate', selected && 'font-semibold', item.missing && 'text-warning')}>
                    {item.label}
                    {item.hint && <span className="ml-2 text-xs font-normal text-text-muted">{item.hint}</span>}
                  </span>
                  {ctx ? (
                    <span className={cn('shrink-0 text-[11px] tabular-nums', lowCtx ? 'text-warning' : 'text-text-muted')}>
                      {formatContext(ctx)}
                    </span>
                  ) : null}
                </li>
              );
            })}
          </ul>

          {(onConnectProvider || (onRefresh && groups.length > 0)) && (
            <div className="flex items-center justify-between gap-2 border-t border-border-subtle px-2.5 py-1.5">
              {onConnectProvider ? (
                <button
                  type="button"
                  onClick={() => { close(false); onConnectProvider(); }}
                  className="inline-flex items-center gap-1.5 text-xs text-text-muted hover:text-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-sm"
                >
                  <Plus className="w-3.5 h-3.5" aria-hidden /> Connect another provider…
                </button>
              ) : <span />}
              {onRefresh && groups.length > 0 && (
                <button
                  type="button"
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => groups.forEach((g) => onRefresh(g.endpoint.id))}
                  className="inline-flex items-center gap-1 text-xs text-text-muted hover:text-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-sm"
                  aria-label="Refresh model lists"
                >
                  <RefreshCw className={cn('w-3.5 h-3.5', groups.some((g) => g.loading) && 'motion-safe:animate-spin')} aria-hidden />
                  Refresh
                </button>
              )}
            </div>
          )}
        </div>,
        document.body,
      )}
    </div>
  );
}

export { formatContext };
