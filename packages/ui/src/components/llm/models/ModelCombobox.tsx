import { Fragment, useCallback, useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { ChevronDown, Cloud, HardDrive, Plus, RefreshCw, Search } from 'lucide-react';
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

type Item =
  | { type: 'option'; value: string; label: string; hint?: string; meta?: ModelMeta; missing?: boolean; groupKey: string }
  | { type: 'header'; key: string; group: ProviderGroup }
  | { type: 'empty'; key: string; group: ProviderGroup }
  | { type: 'extra'; key: string; group: ProviderGroup };

function formatContext(tokens: number): string {
  if (tokens >= 1_000_000) return `${+(tokens / 1_000_000).toFixed(1)}M ctx`;
  if (tokens >= 1_000) return `${Math.round(tokens / 1_000)}k ctx`;
  return `${tokens} ctx`;
}

/**
 * One picker for "which model, on which provider".
 *
 * Lists the models of every connected provider, grouped by provider, behind
 * a search field. A saved choice that is no longer listed stays visible at
 * the top, marked missing, so a configuration never silently disappears.
 *
 * Accessibility: the search field is a `combobox` that owns a `listbox`;
 * arrow keys move `aria-activedescendant`, Enter picks, Escape closes and
 * returns focus to the trigger. The list renders in a portal with fixed
 * positioning so scrolling containers never clip it.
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
  const triggerRef = useRef<HTMLButtonElement>(null);
  const popRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const [pos, setPos] = useState<{ top: number; left: number; width: number; maxHeight: number } | null>(null);

  const openList = useCallback(() => {
    if (disabled) return;
    setOpen(true);
    onOpen?.();
  }, [disabled, onOpen]);

  const close = useCallback((refocus = true) => {
    setOpen(false);
    setQuery('');
    if (refocus) triggerRef.current?.focus();
  }, []);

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

  // ── Build the list ────────────────────────────────────────────
  const items = useMemo<Item[]>(() => {
    const q = query.trim().toLowerCase();
    const match = (s: string) => !q || s.toLowerCase().includes(q);
    const out: Item[] = [];

    for (const opt of leading) {
      if (match(opt.label)) out.push({ type: 'option', value: opt.value, label: opt.label, hint: opt.hint, groupKey: 'leading' });
    }

    // Pin a saved model that is no longer listed anywhere.
    const saved = decodeModelValue(value);
    if (saved) {
      const g = groups.find((x) => x.endpoint.id === saved.endpointId);
      const listed = g
        ? [...g.models, ...(g.extraModels ?? [])].some((m) => sameModel(m.name, saved.model))
        : false;
      const anyLoaded = g ? g.models.length > 0 : false;
      if (!listed && (anyLoaded || !g) && match(saved.model)) {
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
      const models = [...g.models, ...extra.filter((m) => !seen.has(m.name))].filter((m) => match(m.name));
      if (q && models.length === 0) continue;
      out.push({ type: 'header', key: `h-${key}`, group: g });
      if (models.length === 0) {
        out.push({ type: 'empty', key: `e-${key}`, group: g });
      }
      for (const m of models) {
        out.push({ type: 'option', value: encodeModelValue(key, m.name), label: m.name, meta: m, groupKey: key });
      }
      if (g.onShowExtra && !q) out.push({ type: 'extra', key: `x-${key}`, group: g });
    }
    return out;
  }, [query, leading, groups, value]);

  const options = useMemo(
    () => items.filter((i): i is Extract<Item, { type: 'option' }> => i.type === 'option'),
    [items],
  );

  // Start on the current value when the list opens.
  useEffect(() => {
    if (!open) return;
    const i = options.findIndex((o) => o.value === value);
    setActive(i >= 0 ? i : 0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  useEffect(() => {
    if (active >= options.length) setActive(Math.max(0, options.length - 1));
  }, [options.length, active]);

  useEffect(() => {
    if (!open) return;
    document.getElementById(`${baseId}-opt-${active}`)?.scrollIntoView({ block: 'nearest' });
  }, [active, open, baseId]);

  const pick = (v: string) => {
    onChange(v);
    close();
  };

  const onKey = (e: React.KeyboardEvent) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActive((i) => Math.min(options.length - 1, i + 1));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActive((i) => Math.max(0, i - 1));
    } else if (e.key === 'Home') {
      e.preventDefault();
      setActive(0);
    } else if (e.key === 'End') {
      e.preventDefault();
      setActive(options.length - 1);
    } else if (e.key === 'Enter') {
      e.preventDefault();
      const o = options[active];
      if (o) pick(o.value);
    } else if (e.key === 'Escape') {
      e.preventDefault();
      e.stopPropagation();
      close();
    } else if (e.key === 'Tab') {
      close(false);
    }
  };

  const totalModels = groups.reduce((n, g) => n + g.models.length, 0);
  let optIndex = -1;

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
          <div className="flex items-center gap-2 border-b border-border-subtle px-2.5 py-2">
            <Search className="w-3.5 h-3.5 text-text-muted shrink-0" aria-hidden />
            <input
              ref={inputRef}
              role="combobox"
              aria-expanded
              aria-controls={listId}
              aria-autocomplete="list"
              aria-activedescendant={options[active] ? `${baseId}-opt-${active}` : undefined}
              aria-label={`Search models for ${ariaLabel}`}
              value={query}
              onChange={(e) => { setQuery(e.target.value); setActive(0); }}
              onKeyDown={onKey}
              placeholder={totalModels > 0 ? `Search ${totalModels} models…` : 'Search models…'}
              className="flex-1 min-w-0 bg-transparent text-sm text-text placeholder:text-text-muted focus:outline-none"
            />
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
                return (
                  <li key={item.key} role="presentation" className="flex items-center gap-1.5 px-3 pt-2.5 pb-1 text-[11px] font-medium text-text-muted select-none border-t border-border-subtle first:border-t-0 mt-1 first:mt-0">
                    {g.cloud ? <Cloud className="w-3 h-3" aria-hidden /> : <HardDrive className="w-3 h-3" aria-hidden />}
                    <span className="truncate">{g.endpoint.name}</span>
                    <span className="text-text-subtle">· {g.cloud ? 'cloud' : 'local'}</span>
                    {g.loading && <span className="ml-auto text-text-subtle">loading…</span>}
                  </li>
                );
              }
              if (item.type === 'empty') {
                const g = item.group;
                return (
                  <li key={item.key} role="presentation" className="flex items-center justify-between gap-2 px-3 py-1.5 text-xs text-text-muted">
                    <span>{g.loading ? 'Loading models…' : 'No models listed — is it running?'}</span>
                    {!g.loading && onRefresh && (
                      <button type="button" onClick={() => onRefresh(g.endpoint.id)} className="inline-flex items-center gap-1 text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-sm">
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
                  <li key={item.key} role="presentation" className="px-3 py-1">
                    <button
                      type="button"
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
              optIndex += 1;
              const i = optIndex;
              const selected = item.value === value;
              const ctx = item.meta?.contextTokens;
              const lowCtx = !!ctx && !!minContext && ctx < minContext;
              return (
                <li
                  key={`${item.groupKey}-${item.value}`}
                  id={`${baseId}-opt-${i}`}
                  role="option"
                  aria-selected={selected}
                  onMouseEnter={() => setActive(i)}
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => pick(item.value)}
                  className={cn(
                    'mx-1 flex items-center gap-2 rounded px-2 py-1.5 text-sm cursor-pointer',
                    i === active ? 'bg-primary/10 text-text' : 'text-text',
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
