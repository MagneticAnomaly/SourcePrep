import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { ChevronRight, Cloud, Download, HardDrive, Info, Plus } from 'lucide-react';
import { cn } from '../../../lib/utils';
import type {
  AdminPolicy,
  ComputeNode,
  EndpointTestResult,
  LLMConfig,
  LLMProvider,
  SavedEndpoint,
  SchedulerStatus,
} from '../../../types';
import { Button } from '../../primitives/Button';
import { ConfirmDialog } from '../../primitives/ConfirmDialog';
import { ModelCombobox, formatContext, type LeadingOption, type ProviderGroup } from './ModelCombobox';
import { ProviderList } from './ProviderList';
import { ProviderSheet } from './ProviderSheet';
import type { PlanLimitsTable } from '../PlanDropdown';
import { QuickSetup } from './QuickSetup';
import { RoleRow, type RowMenuItem } from './RoleRow';
import { RoutingLine, type RoutingStage } from './RoutingLine';
import { Safeguards } from './Safeguards';
import {
  BUILTIN_VALUE,
  INHERIT_VALUE,
  ROLES,
  applyRoleChoice,
  assignmentStatus,
  choiceToValue,
  decodeModelValue,
  getRoleChoice,
  isCloudEndpoint,
  isCloudModelName,
  isOverridden,
  resolveRole,
  roleDef,
  roleStatus,
  runsInCloud,
  valueToChoice,
  type RoleDef,
  type RoleKey,
  type RoleStatus,
  type StatusInputs,
  type TestSlot,
} from './roles';
import { OLLAMA_CLOUD_URL, isOllamaCloudUrl } from './provider-capacity';

export const AI_MODELS_ANCHOR = (target: string) => `ai-models-${target}`;

/** Deep-link targets: a role key, `embedding`, `providers`, or `archeology`. */
export type AIModelsFocus = RoleKey | 'embedding' | 'providers' | 'archeology';

type ModelDetail = { name: string; context_window?: string; context_tokens?: number; cost_tier?: string };

export interface AIModelsPanelProps {
  config: LLMConfig;
  onConfigChange: (config: LLMConfig) => void;

  onAddEndpoint: (endpoint: Omit<SavedEndpoint, 'id'>) => void;
  onEditEndpoint: (endpoint: SavedEndpoint) => void;
  onDeleteEndpoint: (id: string) => void;
  onTestEndpoint: (endpoint: SavedEndpoint) => Promise<EndpointTestResult>;

  onFetchModels: (endpointId: string, slot?: string) => Promise<string[]>;
  onTestModel: (slot: TestSlot) => Promise<EndpointTestResult>;
  onClearTestResult?: (slot: string) => void;
  onHFDownload: (slot: 'embedding') => void;

  availableModels?: Record<string, string[]>;
  modelDetails?: Record<string, ModelDetail[]>;
  loadingModels?: Record<string, boolean>;
  cloudModels?: Record<string, string[]>;
  loadingCloudModels?: Record<string, boolean>;
  onFetchCloudModels?: (endpointId: string) => Promise<string[]>;
  testingSlot?: TestSlot | null;
  testResults?: Record<string, EndpointTestResult>;

  computeNodes?: ComputeNode[];
  adminPolicy?: AdminPolicy | null;
  schedulerStatus?: SchedulerStatus | null;
  baseUrl?: string;

  /** Scroll to and highlight this row on mount / when it changes. */
  focus?: AIModelsFocus | null;
  /** When set, every control is disabled and this reason is shown. */
  readOnlyReason?: string | null;
  className?: string;
}

const EMBEDDING_TEST: TestSlot = 'embedding';

/**
 * Settings → AI Models.
 *
 * One column in setup order: routing summary, providers, models, reverse
 * engineering, safeguards. Every role is one row with one picker; optional
 * roles default to "Same as …" and stay collapsed until used.
 */
export function AIModelsPanel(props: AIModelsPanelProps) {
  const {
    config,
    onConfigChange,
    onAddEndpoint,
    onEditEndpoint,
    onDeleteEndpoint,
    onTestEndpoint,
    onFetchModels,
    onTestModel,
    onClearTestResult,
    onHFDownload,
    availableModels = {},
    modelDetails = {},
    loadingModels = {},
    cloudModels = {},
    loadingCloudModels = {},
    onFetchCloudModels,
    testingSlot,
    testResults = {},
    computeNodes,
    adminPolicy,
    schedulerStatus,
    baseUrl,
    focus,
    readOnlyReason,
    className,
  } = props;

  const endpoints = config.saved_endpoints ?? [];
  const disabled = !!readOnlyReason;
  const firstRun = endpoints.length === 0;
  const [planLimits, setPlanLimits] = useState<PlanLimitsTable | null>(null);

  useEffect(() => {
    const root = (baseUrl ?? '').replace(/\/$/, '');
    if (typeof fetch !== 'function') return;
    Promise.resolve(fetch(`${root}/llm/plan-limits`))
      .then((r) => r.json())
      .then((body) => {
        const data = body?.data ?? body;
        setPlanLimits(data && typeof data === 'object' && 'providers' in data ? (data as PlanLimitsTable) : null);
      })
      .catch(() => setPlanLimits(null));
  }, [baseUrl]);

  // ── Model lists ──────────────────────────────────────────────
  const fetchMissingLists = useCallback(() => {
    for (const ep of endpoints) {
      if (!availableModels[ep.id]?.length && !loadingModels[ep.id]) void onFetchModels(ep.id);
    }
  }, [endpoints, availableModels, loadingModels, onFetchModels]);

  const didInitialFetch = useRef(false);
  useEffect(() => {
    if (didInitialFetch.current || disabled || endpoints.length === 0) return;
    didInitialFetch.current = true;
    fetchMissingLists();
  }, [fetchMissingLists, disabled, endpoints.length]);

  const contextIndex = useMemo(() => {
    const out = new Map<string, Map<string, number>>();
    for (const [epId, list] of Object.entries(modelDetails)) {
      const m = new Map<string, number>();
      for (const d of list ?? []) {
        if (d.context_tokens && d.context_tokens > 0) {
          m.set(d.name, d.context_tokens);
          m.set(d.name.replace(/:latest$/, ''), d.context_tokens);
        }
      }
      out.set(epId, m);
    }
    return out;
  }, [modelDetails]);

  const contextFor = useCallback((endpointId: string, model: string): number | undefined => {
    const epMap = contextIndex.get(endpointId);
    const fromDetails = epMap?.get(model) ?? epMap?.get(model.replace(/:latest$/, ''));
    if (fromDetails && fromDetails > 0) return fromDetails;
    const cached = config.model_context_cache?.[model];
    return cached && cached > 0 ? cached : undefined;
  }, [contextIndex, config.model_context_cache]);

  const buildGroups = useCallback((embeddingFirst = false): ProviderGroup[] => endpoints.map((ep) => {
    let names = availableModels[ep.id] ?? [];
    if (embeddingFirst) {
      const isEmb = (n: string) => /embed/i.test(n);
      names = [...names.filter(isEmb), ...names.filter((n) => !isEmb(n))];
    }
    const canShowExtra = ep.provider === 'ollama' && !!onFetchCloudModels && !isOllamaCloudUrl(ep.url) && !embeddingFirst;
    const extra = cloudModels[ep.id];
    return {
      endpoint: ep,
      cloud: isCloudEndpoint(ep, planLimits ?? undefined),
      models: names.map((name) => ({ name, contextTokens: contextFor(ep.id, name) })),
      loading: loadingModels[ep.id],
      extraModels: extra?.map((name) => ({ name, contextTokens: contextFor(ep.id, name) })),
      extraLoading: loadingCloudModels[ep.id],
      onShowExtra: canShowExtra ? () => void onFetchCloudModels!(ep.id) : undefined,
    };
  }), [endpoints, availableModels, loadingModels, cloudModels, loadingCloudModels, onFetchCloudModels, contextFor, planLimits]);

  const groups = useMemo(() => buildGroups(false), [buildGroups]);
  const embeddingGroups = useMemo(() => buildGroups(true), [buildGroups]);

  const statusInputs: StatusInputs = { endpoints, availableModels, loadingModels, testResults, testingSlot };

  // ── Verify on select ─────────────────────────────────────────
  // The test handler reads the hook's current config, so the check runs
  // after the new choice has landed in props, not in the click handler.
  const pendingVerify = useRef<Map<TestSlot, string>>(new Map());
  useEffect(() => {
    for (const [slot, value] of pendingVerify.current) {
      const current = slot === EMBEDDING_TEST
        ? (config.embedding.source === 'endpoint' && config.embedding.endpoint_id && config.embedding.model
          ? `m:${config.embedding.endpoint_id}::${config.embedding.model}` : '')
        : choiceToValue(getRoleChoice(config, ROLES.find((r) => r.testSlot === slot)!));
      if (current === value) {
        pendingVerify.current.delete(slot);
        void onTestModel(slot).catch(() => { /* the row shows the failure */ });
      }
    }
  }, [config, onTestModel]);

  const setRole = (def: RoleDef, value: string) => {
    onClearTestResult?.(def.testSlot);
    const choice = valueToChoice(value);
    onConfigChange(applyRoleChoice(config, def, choice));
    if (choice.kind === 'model') pendingVerify.current.set(def.testSlot, value);
  };

  const setEmbedding = (value: string) => {
    onClearTestResult?.(EMBEDDING_TEST);
    if (value === BUILTIN_VALUE) {
      onConfigChange({ ...config, embedding: { ...config.embedding, source: 'huggingface' } });
      return;
    }
    const m = decodeModelValue(value);
    if (!m) return;
    onConfigChange({ ...config, embedding: { ...config.embedding, source: 'endpoint', endpoint_id: m.endpointId, model: m.model } });
    pendingVerify.current.set(EMBEDDING_TEST, value);
  };

  // ── Disclosure ───────────────────────────────────────────────
  const moreOverridden = ROLES.filter((r) => r.group === 'more' && isOverridden(config, r.key));
  const archAssigned = isOverridden(config, 'frontier_archeology_model') || isOverridden(config, 'frontier_archeology_coordinator_model');
  // Overridden optional roles are always shown (see visibleMore); "More
  // roles" only reveals the ones still using the models above.
  const [moreOpen, setMoreOpen] = useState(false);
  const [archOpen, setArchOpen] = useState(archAssigned);
  useEffect(() => { if (archAssigned) setArchOpen(true); }, [archAssigned]);

  // ── Focus / jump ─────────────────────────────────────────────
  const [highlighted, setHighlighted] = useState<string | null>(null);
  const jump = useCallback((target: string) => {
    if (target === 'archeology' || target.startsWith('frontier_')) setArchOpen(true);
    if (target === 'code_model' || target === 'coordinator_model') setMoreOpen(true);
    requestAnimationFrame(() => {
      const el = document.getElementById(AI_MODELS_ANCHOR(target));
      if (!el) return;
      const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
      el.scrollIntoView({ block: 'center', behavior: reduce ? 'auto' : 'smooth' });
      setHighlighted(target);
      window.setTimeout(() => setHighlighted((h) => (h === target ? null : h)), 1800);
    });
  }, []);
  useEffect(() => { if (focus) jump(focus); }, [focus, jump]);

  // ── Providers ────────────────────────────────────────────────
  const [sheet, setSheet] = useState<{ endpoint: SavedEndpoint | null; type?: LLMProvider; url?: string; reopen?: string } | null>(null);
  const [openSignals, setOpenSignals] = useState<Record<string, number>>({});
  const pendingReopen = useRef<string | null>(null);
  const endpointCount = endpoints.length;
  const prevEndpointCount = useRef(endpointCount);
  useEffect(() => {
    if (endpointCount > prevEndpointCount.current && pendingReopen.current) {
      const target = pendingReopen.current;
      pendingReopen.current = null;
      setOpenSignals((s) => ({ ...s, [target]: (s[target] ?? 0) + 1 }));
    }
    prevEndpointCount.current = endpointCount;
  }, [endpointCount]);

  const usage = useMemo(() => {
    const out: Record<string, string[]> = {};
    const add = (id: string | undefined, label: string) => { if (id) (out[id] ??= []).push(label); };
    if (config.embedding.source === 'endpoint') add(config.embedding.endpoint_id, 'Search embeddings');
    for (const r of ROLES) {
      const c = getRoleChoice(config, r);
      if (c.kind === 'model') add(c.endpointId, r.label);
    }
    return out;
  }, [config]);

  const [removing, setRemoving] = useState<SavedEndpoint | null>(null);
  const confirmRemove = () => {
    if (!removing) return;
    let next = config;
    for (const r of ROLES) {
      const c = getRoleChoice(next, r);
      if (c.kind === 'model' && c.endpointId === removing.id) {
        next = applyRoleChoice(next, r, r.inheritsFrom ? { kind: 'inherit' } : { kind: 'unset' });
      }
    }
    if (next.embedding.source === 'endpoint' && next.embedding.endpoint_id === removing.id) {
      next = { ...next, embedding: { ...next.embedding, source: 'huggingface', endpoint_id: undefined, model: undefined } };
    }
    if (next !== config) onConfigChange(next);
    onDeleteEndpoint(removing.id);
    setRemoving(null);
  };

  const connectFrom = (target?: string) => {
    pendingReopen.current = target ?? null;
    setSheet({ endpoint: null, reopen: target });
  };

  // ── Rendering helpers ────────────────────────────────────────
  const epName = (id: string) => endpoints.find((e) => e.id === id)?.name ?? 'removed provider';

  const modelTrigger = (endpointId: string, model: string) => (
    <>
      <span className="text-text">{model}</span>
      <span className="text-text-muted"> · {epName(endpointId)}</span>
    </>
  );

  const facts = (endpointId: string, model: string, minContext?: number): ReactNode => {
    const ep = endpoints.find((e) => e.id === endpointId);
    const ctx = contextFor(endpointId, model);
    const cloud = runsInCloud(ep, model, planLimits ?? undefined);
    return (
      <>
        <span className="inline-flex items-center gap-1">
          {cloud ? <Cloud className="w-3 h-3" aria-hidden /> : <HardDrive className="w-3 h-3" aria-hidden />}
          {cloud ? 'Cloud' : 'Runs locally'}
        </span>
        {ctx ? (
          <span className={cn('tabular-nums', minContext && ctx < minContext && 'text-warning')}>
            {formatContext(ctx)}
            {minContext && ctx < minContext ? ` — ${formatContext(minContext).replace(' ctx', '')}+ recommended` : ''}
          </span>
        ) : minContext ? (
          <span>Context window checked at pre-flight</span>
        ) : null}
      </>
    );
  };

  const renderRole = (def: RoleDef, last = false) => {
    const choice = getRoleChoice(config, def);
    const value = choiceToValue(choice);
    const parent = def.inheritsFrom ? roleDef(def.inheritsFrom) : undefined;
    const resolvedParent = parent ? resolveRole(config, parent.key) : null;
    const leading: LeadingOption[] = parent
      ? [{
          value: INHERIT_VALUE,
          label: `Same as ${parent.label}`,
          hint: resolvedParent ? resolvedParent.model : 'not set',
        }]
      : [];

    const status = roleStatus(config, def, statusInputs);
    const trigger = choice.kind === 'model'
      ? modelTrigger(choice.endpointId, choice.model)
      : choice.kind === 'inherit' && parent
        ? (
          <>
            <span className="text-text">Same as {parent.label}</span>
            <span className="text-text-muted"> · {resolvedParent?.model ?? 'not set'}</span>
          </>
        )
        : <span className="text-text-muted">Choose a model…</span>;

    const menu: RowMenuItem[] = [];
    if (choice.kind === 'model') {
      const ep = endpoints.find((e) => e.id === choice.endpointId);
      menu.push({ label: 'Test again', onSelect: () => void onTestModel(def.testSlot).catch(() => undefined), disabled: disabled || testingSlot === def.testSlot });
      if (ep && !isCloudEndpoint(ep, planLimits ?? undefined) && !isCloudModelName(choice.model)) {
        const slot = config[def.key];
        menu.push({
          label: 'Keep loaded in memory',
          checked: !!slot?.always_on,
          disabled,
          onSelect: () => onConfigChange({ ...config, [def.key]: { ...(slot ?? { enabled: true }), always_on: !slot?.always_on } } as LLMConfig),
        });
      }
      menu.push({
        label: parent ? `Use ${parent.label} instead` : 'Clear',
        onSelect: () => setRole(def, parent ? INHERIT_VALUE : ''),
        disabled,
        danger: !parent,
      });
    }

    return (
      <RoleRow
        key={def.key}
        anchorId={AI_MODELS_ANCHOR(def.key)}
        label={def.label}
        powers={def.powers}
        status={status}
        highlighted={highlighted === def.key}
        last={last}
        picker={
          <ModelCombobox
            ariaLabel={def.label}
            value={value}
            leading={leading}
            groups={groups}
            onChange={(v) => setRole(def, v)}
            onOpen={fetchMissingLists}
            onRefresh={(id) => void onFetchModels(id)}
            onConnectProvider={adminPolicy?.provider.allow_user_endpoints === false ? undefined : () => connectFrom(def.key)}
            triggerContent={trigger}
            disabled={disabled}
            openSignal={openSignals[def.key]}
            minContext={def.minContext}
          />
        }
        facts={choice.kind === 'model' ? facts(choice.endpointId, choice.model, def.minContext) : undefined}
        menu={menu}
      />
    );
  };

  // ── Embedding row ────────────────────────────────────────────
  const emb = config.embedding;
  const embBuiltin = emb.source === 'huggingface';
  const embValue = embBuiltin ? BUILTIN_VALUE : emb.endpoint_id && emb.model ? `m:${emb.endpoint_id}::${emb.model}` : '';
  const embDownloading = embBuiltin && emb.hf_download_progress !== undefined && emb.hf_download_progress < 1 && !emb.hf_downloaded;
  const embStatus: RoleStatus = embBuiltin
    ? emb.hf_downloaded
      ? { kind: 'ready', label: 'Ready' }
      : embDownloading
        ? { kind: 'checking', label: `Downloading ${Math.round((emb.hf_download_progress ?? 0) * 100)}%` }
        : { kind: 'unset', label: 'Not downloaded yet' }
    : emb.endpoint_id && emb.model
      ? assignmentStatus(emb.endpoint_id, emb.model, EMBEDDING_TEST, statusInputs)
      : { kind: 'unset', label: 'Not set' };

  const embeddingRow = (
    <RoleRow
      anchorId={AI_MODELS_ANCHOR('embedding')}
      label="Search embeddings"
      powers="Semantic search over your code"
      status={embBuiltin ? undefined : embStatus}
      highlighted={highlighted === 'embedding'}
      picker={
        <ModelCombobox
          ariaLabel="Search embeddings"
          value={embValue}
          leading={[{ value: BUILTIN_VALUE, label: 'Built-in (offline)', hint: 'nomic-embed-text v1.5' }]}
          groups={embeddingGroups}
          onChange={setEmbedding}
          onOpen={fetchMissingLists}
          onRefresh={(id) => void onFetchModels(id, 'embedding')}
          onConnectProvider={adminPolicy?.provider.allow_user_endpoints === false ? undefined : () => connectFrom('embedding')}
          triggerContent={embBuiltin
            ? <><span className="text-text">Built-in</span><span className="text-text-muted"> · offline, on this machine</span></>
            : emb.endpoint_id && emb.model ? modelTrigger(emb.endpoint_id, emb.model) : <span className="text-text-muted">Choose a model…</span>}
          disabled={disabled}
          openSignal={openSignals.embedding}
        />
      }
      facts={embBuiltin ? (
        emb.hf_downloaded ? (
          <span className="inline-flex items-center gap-1 text-success"><HardDrive className="w-3 h-3" aria-hidden />Ready · runs locally</span>
        ) : embDownloading ? (
          <span className="tabular-nums">Downloading {Math.round((emb.hf_download_progress ?? 0) * 100)}%…</span>
        ) : (
          <button type="button" onClick={() => onHFDownload('embedding')} disabled={disabled} className="inline-flex items-center gap-1 text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-sm disabled:opacity-60">
            <Download className="w-3 h-3" aria-hidden /> Download the built-in model
          </button>
        )
      ) : emb.endpoint_id && emb.model ? facts(emb.endpoint_id, emb.model) : undefined}
      menu={!embBuiltin && emb.endpoint_id ? [
        { label: 'Test again', onSelect: () => void onTestModel(EMBEDDING_TEST).catch(() => undefined), disabled },
        { label: 'Use built-in instead', onSelect: () => setEmbedding(BUILTIN_VALUE), disabled },
      ] : undefined}
    />
  );

  // ── Routing line ─────────────────────────────────────────────
  const stage = (label: string, key: RoleKey, target: string, unsetLabel = 'not set'): RoutingStage => {
    const r = resolveRole(config, key);
    if (!r) return { label, value: unsetLabel, status: { kind: 'unset', label: unsetLabel }, target };
    const owner = r.via ?? key;
    const status = roleStatus(config, roleDef(owner), statusInputs);
    return { label, value: r.model, status, target };
  };
  const stages: RoutingStage[] = [
    {
      label: 'Search',
      value: embBuiltin ? 'built-in' : emb.model ?? 'not set',
      status: embStatus.kind === 'unset' && embBuiltin ? { kind: 'unknown', label: 'Built-in model not downloaded' } : embStatus,
      target: 'embedding',
    },
    stage('Sync', 'small_model', 'small_model'),
    stage('Enrich', 'large_model', 'large_model'),
    stage('Archeology', 'frontier_archeology_model', 'archeology', 'not set up'),
  ];

  // ── Safeguards inputs ────────────────────────────────────────
  const resolvedModels = ROLES.map((r) => resolveRole(config, r.key)?.model).filter(Boolean) as string[];
  const cloudModelInUse = resolvedModels.some(isCloudModelName);
  const reasoningInUse = !!resolveRole(config, 'large_model') && (isOverridden(config, 'large_model') || archAssigned);
  const cloudNodeIds = Object.keys(schedulerStatus?.nodes ?? {}).filter((id) => id.startsWith('cloud:'));

  const moreRoles = ROLES.filter((r) => r.group === 'more');
  const archRoles = ROLES.filter((r) => r.group === 'archeology');
  const visibleMore = moreOpen ? moreRoles : moreRoles.filter((r) => isOverridden(config, r.key));
  const hiddenMore = moreRoles.filter((r) => !visibleMore.includes(r));

  return (
    <div className={cn('space-y-8', className)}>
      {readOnlyReason && (
        <p role="status" className="flex items-start gap-2 rounded-lg border border-border px-4 py-3 text-sm text-text-muted">
          <Info className="w-4 h-4 mt-0.5 shrink-0" aria-hidden />
          <span>{readOnlyReason}</span>
        </p>
      )}

      {/* Routing summary */}
      {!firstRun && <RoutingLine stages={stages} onJump={jump} />}

      {/* Providers */}
      <section aria-labelledby="ai-models-providers-h" id={AI_MODELS_ANCHOR('providers')} className="scroll-mt-24">
        <h2 id="ai-models-providers-h" className="mb-2 text-xs uppercase tracking-wide text-text-muted">Providers</h2>
        {firstRun ? (
          <div className="rounded-lg border border-border-subtle bg-surface-raised/30 px-6 py-5">
            <p className="text-sm font-medium text-text">Connect a provider to assign models for enrichment.</p>
            <p className="mt-1 text-sm text-text-muted">Search already works offline with the built-in embedding model.</p>
            <div className="mt-4 flex flex-wrap gap-2">
              <Button size="sm" onClick={() => setSheet({ endpoint: null, type: 'ollama' })} disabled={disabled}>
                <HardDrive className="w-3.5 h-3.5 mr-1.5" aria-hidden /> Local Ollama
              </Button>
              <Button size="sm" variant="outline" onClick={() => setSheet({ endpoint: null, type: 'ollama', url: OLLAMA_CLOUD_URL })} disabled={disabled}>
                <Cloud className="w-3.5 h-3.5 mr-1.5" aria-hidden /> Ollama Cloud
              </Button>
              <Button size="sm" variant="ghost" onClick={() => setSheet({ endpoint: null, type: 'openai-compatible' })} disabled={disabled}>
                <Plus className="w-3.5 h-3.5 mr-1.5" aria-hidden /> Another provider…
              </Button>
            </div>
          </div>
        ) : (
          <div className={cn('rounded-lg border border-border-subtle bg-surface-raised/30 px-6', highlighted === 'providers' && 'ring-2 ring-primary/40')}>
            <ProviderList
              endpoints={endpoints}
              usage={usage}
              onEdit={(ep) => setSheet({ endpoint: ep })}
              onConnect={() => connectFrom()}
              onRemove={(ep) => ((usage[ep.id]?.length ?? 0) > 0 ? setRemoving(ep) : onDeleteEndpoint(ep.id))}
              onTest={onTestEndpoint}
              planLimits={planLimits}
              adminPolicy={adminPolicy}
              disabled={disabled}
            />
          </div>
        )}
      </section>

      {/* Models */}
      <section aria-labelledby="ai-models-models-h">
        <div className="mb-2 flex flex-wrap items-end justify-between gap-x-4 gap-y-1">
          <h2 id="ai-models-models-h" className="text-xs uppercase tracking-wide text-text-muted">Models</h2>
          {!firstRun && (
            <QuickSetup config={config} onConfigChange={onConfigChange} fetchModels={onFetchModels} disabled={disabled} />
          )}
        </div>
        <div className="rounded-lg border border-border-subtle bg-surface-raised/30 px-6">
          {firstRun ? (
            <>
              {embeddingRow}
              <p className="py-4 text-sm text-text-muted">The other models appear once a provider is connected.</p>
            </>
          ) : (
            <>
              {embeddingRow}
              {ROLES.filter((r) => r.group === 'core').map((r) => renderRole(r))}
              {visibleMore.map((r) => renderRole(r))}
              {hiddenMore.length > 0 ? (
                <button
                  type="button"
                  onClick={() => setMoreOpen(true)}
                  className="-mx-6 flex w-[calc(100%+3rem)] items-center gap-2 px-6 py-3.5 text-left text-sm transition-colors hover:bg-surface-raised/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary"
                  aria-expanded={false}
                >
                  <ChevronRight className="w-4 h-4 text-text-muted" aria-hidden />
                  <span className="whitespace-nowrap font-medium text-text">More roles</span>
                  <span className="min-w-0 truncate text-text-muted">
                    {hiddenMore.map((r) => r.label).join(' · ')} — {hiddenMore.length > 1 ? 'all use' : 'uses'} the models above
                  </span>
                </button>
              ) : moreOverridden.length < moreRoles.length && (
                <button
                  type="button"
                  onClick={() => setMoreOpen(false)}
                  aria-expanded
                  className="py-3 text-sm text-text-muted hover:text-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded-sm"
                >
                  Show fewer roles
                </button>
              )}
            </>
          )}
        </div>
      </section>

      {/* Reverse engineering */}
      {!firstRun && (
        <section aria-labelledby="ai-models-arch-h" id={AI_MODELS_ANCHOR('archeology')} className="scroll-mt-24">
          <h2 id="ai-models-arch-h" className="mb-2 text-xs uppercase tracking-wide text-text-muted">Reverse engineering</h2>
          <div className={cn('rounded-lg border border-border-subtle bg-surface-raised/30 px-6', highlighted === 'archeology' && 'ring-2 ring-primary/40')}>
            {archOpen ? (
              archRoles.map((r, i) => renderRole(r, i === archRoles.length - 1))
            ) : (
              <div className="flex flex-col gap-3 py-4 sm:flex-row sm:items-center sm:justify-between sm:gap-6">
                <div className="min-w-0">
                  <div className="text-sm font-medium text-text">Archeology models</div>
                  <p className="mt-0.5 text-sm text-text-muted">
                    Used only when you run a reverse-engineering snapshot. Needs a model with a large context window (200k+ tokens).
                  </p>
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    jump('frontier_archeology_model');
                    setOpenSignals((s) => ({ ...s, frontier_archeology_model: (s.frontier_archeology_model ?? 0) + 1 }));
                  }}
                  disabled={disabled}
                  className="shrink-0"
                >
                  Set up…
                </Button>
              </div>
            )}
          </div>
        </section>
      )}

      {!firstRun && (
        <Safeguards
          value={config.advanced ?? { enforce_cloud_token_safety: true, max_thinking_budget: 24576 }}
          onChange={(advanced) => onConfigChange({ ...config, advanced })}
          cloudModelInUse={cloudModelInUse}
          reasoningInUse={reasoningInUse}
          cloudNodeIds={cloudNodeIds}
          baseUrl={baseUrl}
          disabled={disabled}
        />
      )}

      <ProviderSheet
        open={!!sheet}
        endpoint={sheet?.endpoint ?? null}
        initialType={sheet?.type}
        initialUrl={sheet?.url}
        onClose={() => setSheet(null)}
        onSave={(ep) => ('id' in ep ? onEditEndpoint(ep as SavedEndpoint) : onAddEndpoint(ep))}
        onTest={onTestEndpoint}
        computeNodes={computeNodes}
        adminPolicy={adminPolicy}
        baseUrl={baseUrl}
        planLimits={planLimits}
      />

      <ConfirmDialog
        open={!!removing}
        title={removing ? `Remove ${removing.name}?` : ''}
        description={removing ? `${(usage[removing.id] ?? []).join(', ')} ${((usage[removing.id]?.length ?? 0) === 1) ? 'uses' : 'use'} this provider. ${(usage[removing.id]?.length ?? 0) === 1 ? 'It' : 'They'} will fall back to the models above, or be cleared.` : ''}
        warning=""
        confirmLabel="Remove provider"
        onConfirm={confirmRemove}
        onCancel={() => setRemoving(null)}
      />
    </div>
  );
}
