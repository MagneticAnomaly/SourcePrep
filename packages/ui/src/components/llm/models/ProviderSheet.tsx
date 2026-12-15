import { useEffect, useId, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { AlertTriangle, CheckCircle2, Loader2, Lock, X } from 'lucide-react';
import { cn } from '../../../lib/utils';
import type { AdminPolicy, ComputeNode, EndpointTestResult, LLMProvider, SavedEndpoint } from '../../../types';
import { Button } from '../../primitives/Button';
import { Select } from '../../primitives/Select';
import { PlanDropdown, type PlanLimitsTable } from '../PlanDropdown';
import { mapProviderToTableKey, providerNeedsCloudPlan } from '../providerProfile';
import { ProbeButton } from '../ProbeButton';
import {
  PROVIDER_TYPES,
  defaultUrlFor,
  isLocalProviderType,
  needsApiKey,
  ollamaCloudTier,
  usesCloudPlan,
} from './provider-capacity';

export interface ProviderSheetProps {
  open: boolean;
  /** The provider being edited; null to connect a new one. */
  endpoint: SavedEndpoint | null;
  /** Pre-selected type when connecting a new provider. */
  initialType?: LLMProvider;
  initialUrl?: string;
  onClose: () => void;
  onSave: (endpoint: SavedEndpoint | Omit<SavedEndpoint, 'id'>) => void;
  onTest: (endpoint: SavedEndpoint) => Promise<EndpointTestResult>;
  computeNodes?: ComputeNode[];
  adminPolicy?: AdminPolicy | null;
  baseUrl?: string;
  planLimits?: PlanLimitsTable | null;
}

interface Form {
  name: string;
  provider: LLMProvider;
  url: string;
  apiKey: string;
  localConcurrency: number;
  cloudConcurrency: number;
  planTier?: string;
  computeNodeId: string;
}

function formFrom(ep: SavedEndpoint | null, type?: LLMProvider, url?: string): Form {
  if (ep) {
    return {
      name: ep.name,
      provider: ep.provider,
      url: ep.url,
      apiKey: ep.api_key ?? '',
      localConcurrency: ep.local_concurrency ?? 1,
      cloudConcurrency: ep.cloud_concurrency ?? 0,
      planTier: ep.plan_tier,
      computeNodeId: ep.compute_node_id ?? '',
    };
  }
  const provider = type ?? 'ollama';
  return {
    name: '',
    provider,
    url: url ?? defaultUrlFor(provider),
    apiKey: '',
    localConcurrency: 1,
    // 0 = "auto": a cloud endpoint saved without touching the plan surfaces
    // the backend's plan-tier hint instead of silently saving a guess.
    cloudConcurrency: 0,
    planTier: undefined,
    computeNodeId: '',
  };
}

function suggestName(f: Form): string {
  const label = PROVIDER_TYPES.find((t) => t.value === f.provider)?.label ?? f.provider;
  if (f.provider === 'ollama') return f.url.includes('ollama.com') ? 'Ollama Cloud' : 'Local Ollama';
  return label;
}

const inputCls = 'w-full h-9 rounded-md border border-border bg-surface px-2.5 text-sm text-text placeholder:text-text-subtle focus:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60';

/**
 * Side sheet for connecting or editing one provider. Only the fields that
 * apply to the chosen type render. "Test & save" checks the connection
 * first and saves on success; a failed check offers "Save anyway".
 */
export function ProviderSheet({
  open,
  endpoint,
  initialType,
  initialUrl,
  onClose,
  onSave,
  onTest,
  computeNodes,
  adminPolicy,
  baseUrl,
  planLimits: externalPlanLimits,
}: ProviderSheetProps) {
  const uid = useId();
  const [form, setForm] = useState<Form>(() => formFrom(endpoint, initialType, initialUrl));
  const [testing, setTesting] = useState(false);
  const [result, setResult] = useState<EndpointTestResult | null>(null);
  const [fetchedLimits, setFetchedLimits] = useState<PlanLimitsTable | null>(null);
  const planLimits = externalPlanLimits ?? fetchedLimits;
  const panelRef = useRef<HTMLDivElement>(null);
  const openerRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!open) return;
    openerRef.current = document.activeElement as HTMLElement | null;
    setForm(formFrom(endpoint, initialType, initialUrl));
    setResult(null);
    setTesting(false);
    requestAnimationFrame(() => panelRef.current?.querySelector<HTMLElement>('[data-autofocus]')?.focus());
    return () => {
      openerRef.current?.focus?.();
    };
    // Keyed on identity, not the object: a config refresh while the sheet is
    // open must not wipe what the user has typed.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, endpoint?.id, initialType, initialUrl]);

  useEffect(() => {
    if (!open || planLimits) return;
    const root = (baseUrl ?? '').replace(/\/$/, '');
    fetch(`${root}/llm/plan-limits`)
      .then((r) => r.json())
      .then((body) => {
        const data = body?.data ?? body;
        setFetchedLimits(data && typeof data === 'object' && 'providers' in data ? (data as PlanLimitsTable) : null);
      })
      .catch(() => setFetchedLimits(null));
  }, [open, planLimits, baseUrl]);

  if (!open) return null;

  const isEdit = !!endpoint;
  const policy = adminPolicy?.provider;
  const canEditKeys = policy?.allow_user_api_keys ?? true;
  const allowed = (p: string) => {
    if (!policy) return true;
    const lower = p.toLowerCase();
    if (isLocalProviderType(p as LLMProvider) && policy.allow_local_providers) return true;
    if (policy.blocked_providers.map((x) => x.toLowerCase()).includes(lower)) return false;
    if (policy.allowed_providers.length > 0) return policy.allowed_providers.map((x) => x.toLowerCase()).includes(lower);
    return true;
  };
  const types = PROVIDER_TYPES.filter((t) => allowed(t.value));

  const set = (patch: Partial<Form>) => {
    setForm((f) => ({ ...f, ...patch }));
    setResult(null);
  };

  const changeType = (provider: LLMProvider) => {
    const prevDefault = defaultUrlFor(form.provider);
    set({
      provider,
      url: !form.url || form.url === prevDefault ? defaultUrlFor(provider) : form.url,
    });
  };

  const isCloud = planLimits
    ? providerNeedsCloudPlan(planLimits, form.provider, form.url)
    : usesCloudPlan(form.provider, form.url);
  const ollamaCloud = form.provider === 'ollama' && isCloud;
  const local = !isCloud;
  const showCapacity = isCloud || isLocalProviderType(form.provider) || local;
  const keyNeeded = needsApiKey(form.provider, form.url, planLimits ?? undefined);
  const name = form.name.trim() || suggestName(form);
  const canSubmit = !!form.url.trim();

  const build = (): Omit<SavedEndpoint, 'id'> => ({
    name,
    provider: form.provider,
    url: form.url.trim(),
    api_key: form.apiKey.trim() || undefined,
    local_concurrency: local ? form.localConcurrency : 1,
    cloud_concurrency: (isCloud || form.provider === 'ollama') ? form.cloudConcurrency : 0,
    plan_tier: isCloud
      ? (form.planTier ?? (!ollamaCloud && form.cloudConcurrency === 0 ? 'auto' : undefined))
      : undefined,
    compute_node_id: form.computeNodeId || null,
  });

  const save = () => {
    const ep = build();
    onSave(isEdit ? { ...ep, id: endpoint!.id } : ep);
    onClose();
  };

  const testAndSave = async () => {
    setTesting(true);
    setResult(null);
    try {
      const r = await onTest({ ...build(), id: endpoint?.id ?? `draft-${uid}` });
      setResult(r);
      if (r.success) save();
    } catch (e) {
      setResult({ success: false, message: e instanceof Error ? e.message : 'Could not reach the provider.' });
    } finally {
      setTesting(false);
    }
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') {
      e.stopPropagation();
      onClose();
      return;
    }
    if (e.key !== 'Tab') return;
    const els = Array.from(
      panelRef.current?.querySelectorAll<HTMLElement>('button:not([disabled]), input:not([disabled]), select:not([disabled]), a[href]') ?? [],
    );
    if (els.length === 0) return;
    const first = els[0];
    const last = els[els.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  };

  const titleId = `${uid}-title`;

  return createPortal(
    <div className="fixed inset-0 z-[130]" onKeyDown={onKeyDown}>
      <div className="absolute inset-0 bg-black/40" onClick={onClose} aria-hidden />
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="absolute inset-y-0 right-0 flex w-full max-w-[460px] flex-col border-l border-border bg-background shadow-[-8px_0_24px_-12px_rgba(0,0,0,0.3)] motion-safe:animate-in motion-safe:slide-in-from-right-4 motion-safe:duration-200"
      >
        <header className="flex items-center justify-between gap-3 border-b border-border px-5 py-4">
          <h2 id={titleId} className="text-base font-semibold text-text">
            {isEdit ? `Edit ${endpoint!.name}` : 'Connect a provider'}
          </h2>
          <Button variant="ghost" size="icon-sm" onClick={onClose} aria-label="Close">
            <X className="w-4 h-4" />
          </Button>
        </header>

        <div className="flex-1 overflow-y-auto px-5 py-5 space-y-6">
          <fieldset>
            <legend className="text-sm font-medium text-text mb-2">Type</legend>
            <div role="radiogroup" aria-label="Provider type" className="flex flex-wrap gap-1.5">
              {types.map((t, i) => {
                const selected = form.provider === t.value;
                return (
                  <button
                    key={t.value}
                    type="button"
                    role="radio"
                    aria-checked={selected}
                    data-autofocus={(isEdit ? selected : i === 0) || undefined}
                    onClick={() => changeType(t.value)}
                    className={cn(
                      'h-8 rounded-md border px-2.5 text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
                      selected ? 'border-primary bg-primary/10 text-text font-medium' : 'border-border text-text-muted hover:text-text hover:bg-surface-raised',
                    )}
                  >
                    {t.label}
                  </button>
                );
              })}
            </div>
          </fieldset>

          <div className="space-y-4">
            <Field id={`${uid}-name`} label="Name" hint={form.name ? undefined : `Defaults to “${suggestName(form)}”`}>
              <input id={`${uid}-name`} className={inputCls} value={form.name} placeholder={suggestName(form)} onChange={(e) => set({ name: e.target.value })} />
            </Field>
            <Field id={`${uid}-url`} label="URL">
              <div className="flex gap-2">
                <input id={`${uid}-url`} className={inputCls} value={form.url} placeholder={defaultUrlFor(form.provider) || 'https://…'} onChange={(e) => set({ url: e.target.value })} />
                {defaultUrlFor(form.provider) && form.url !== defaultUrlFor(form.provider) && (
                  <Button variant="outline" size="sm" onClick={() => set({ url: defaultUrlFor(form.provider) })}>
                    Use default
                  </Button>
                )}
              </div>
              {form.provider === 'ollama' && !form.url.includes('ollama.com') && (
                <p className="mt-1.5 text-xs text-text-muted">
                  Connecting to Ollama’s hosted API directly?{' '}
                  <button type="button" className="text-primary hover:underline" onClick={() => set({ url: 'https://ollama.com' })}>
                    Use ollama.com
                  </button>
                </p>
              )}
            </Field>
            {keyNeeded && (
              <Field id={`${uid}-key`} label="API key">
                {canEditKeys ? (
                  <>
                    <input id={`${uid}-key`} type="password" autoComplete="off" className={inputCls} value={form.apiKey} placeholder="Paste key" onChange={(e) => set({ apiKey: e.target.value })} />
                    <p className="mt-1.5 text-xs text-text-muted">Stored on this machine in SourcePrep’s config.</p>
                    {form.provider === 'google' && (
                      <p className="mt-1 text-xs text-warning">Gemini sends the key as a URL parameter, so it can appear in HTTP logs.</p>
                    )}
                  </>
                ) : (
                  <p className="flex items-center gap-2 text-sm text-text-muted"><Lock className="w-3.5 h-3.5" /> Managed by IT (environment variable)</p>
                )}
              </Field>
            )}
          </div>

          {showCapacity && (
            <section className="space-y-3 border-t border-border-subtle pt-5">
              <h3 className="text-sm font-medium text-text">Capacity</h3>
              {isCloud ? (
                planLimits ? (
                  <PlanDropdown
                    providerKey={mapProviderToTableKey(planLimits, form.provider, form.url)}
                    value={form.planTier}
                    customConcurrent={form.cloudConcurrency}
                    limits={planLimits}
                    onChange={({ plan_tier, cloud_concurrency }) => set({ planTier: plan_tier || undefined, cloudConcurrency: cloud_concurrency })}
                  />
                ) : ollamaCloud ? (
                  <Field id={`${uid}-par`} label="Ollama Cloud concurrency" hint={`Ollama Cloud plan: ${ollamaCloudTier(form.cloudConcurrency || 1)}`}>
                    <Select
                      id={`${uid}-par`}
                      size="sm"
                      value={String(Math.max(1, Math.min(10, form.cloudConcurrency || 1)))}
                      onChange={(e) => set({ cloudConcurrency: Number(e.target.value) })}
                      options={[
                        { value: '1', label: '1 (free)' },
                        { value: '2', label: '2' },
                        { value: '3', label: '3 (pro)' },
                        { value: '4', label: '4' },
                        { value: '5', label: '5' },
                        { value: '6', label: '6' },
                        { value: '7', label: '7' },
                        { value: '8', label: '8' },
                        { value: '9', label: '9' },
                        { value: '10', label: '10 (max)' },
                      ]}
                    />
                  </Field>
                ) : (
                  <p className="text-xs text-text-muted">Auto-managed adaptive concurrency (ceiling: {form.cloudConcurrency > 0 ? form.cloudConcurrency : 'Auto'}).</p>
                )
              ) : (
                <div className="grid grid-cols-2 gap-3">
                  <Field id={`${uid}-gpu`} label="Models loaded at once" hint="Bound by GPU memory.">
                    <Select id={`${uid}-gpu`} size="sm" value={String(form.localConcurrency)} onChange={(e) => set({ localConcurrency: Number(e.target.value) })} options={[1, 2, 3, 4].map((n) => ({ value: String(n), label: String(n) }))} />
                  </Field>
                  {form.provider === 'ollama' && (
                    <Field id={`${uid}-cr`} label="Cloud-routed calls" hint={`Ollama Cloud plan: ${ollamaCloudTier(form.cloudConcurrency)}`}>
                      <Select
                        id={`${uid}-cr`}
                        size="sm"
                        value={String(form.cloudConcurrency)}
                        onChange={(e) => set({ cloudConcurrency: Number(e.target.value) })}
                        options={[{ value: '0', label: 'None' }, ...Array.from({ length: 10 }, (_, i) => ({ value: String(i + 1), label: String(i + 1) }))]}
                      />
                    </Field>
                  )}
                </div>
              )}

              {form.provider === 'ollama' && local && form.localConcurrency + form.cloudConcurrency > 1 && (
                <p className="flex items-start gap-2 text-xs text-text-muted">
                  <AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0 text-warning" aria-hidden />
                  <span>
                    Start Ollama with <code className="font-mono text-text">OLLAMA_NUM_PARALLEL={form.localConcurrency + form.cloudConcurrency}</code>, or requests will queue one at a time.
                  </span>
                </p>
              )}

              {ollamaCloud && isEdit && (
                <ProbeButton
                  endpointId={endpoint!.id}
                  baseUrl={baseUrl}
                  burstSize={20}
                  onApply={(n) => set({ cloudConcurrency: n, planTier: 'custom' })}
                />
              )}
            </section>
          )}

          {computeNodes && computeNodes.length > 0 && (
            <section className="space-y-3 border-t border-border-subtle pt-5">
              <Field id={`${uid}-node`} label="Compute node" hint="Which machine runs this provider’s models.">
                <Select
                  id={`${uid}-node`}
                  size="sm"
                  value={form.computeNodeId}
                  onChange={(e) => set({ computeNodeId: e.target.value })}
                  options={[{ value: '', label: 'Automatic' }, ...computeNodes.map((n) => ({ value: n.id, label: `${n.name}${n.gpu_name ? ` · ${n.gpu_name}` : ''}` }))]}
                />
              </Field>
            </section>
          )}
        </div>

        <footer className="border-t border-border px-5 py-4 space-y-3">
          {result && (
            <div role="status" className={cn('flex items-start gap-2 text-sm', result.success ? 'text-success' : 'text-error')}>
              {result.success ? <CheckCircle2 className="w-4 h-4 mt-0.5 shrink-0" /> : <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />}
              <span className="min-w-0 break-words">{result.success ? 'Connected.' : result.message || 'Could not reach the provider.'}</span>
            </div>
          )}
          <div className="flex items-center justify-end gap-2">
            <Button variant="ghost" size="sm" onClick={onClose}>Cancel</Button>
            {result && !result.success && (
              <Button variant="outline" size="sm" onClick={save}>Save anyway</Button>
            )}
            <Button size="sm" onClick={testAndSave} disabled={!canSubmit || testing}>
              {testing ? <><Loader2 className="w-3.5 h-3.5 mr-1.5 motion-safe:animate-spin" /> Testing…</> : isEdit ? 'Test & save' : 'Test & connect'}
            </Button>
          </div>
        </footer>
      </div>
    </div>,
    document.body,
  );
}

function Field({ id, label, hint, children }: { id: string; label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-sm font-medium text-text">{label}</label>
      {children}
      {hint && <p className="mt-1.5 text-xs text-text-muted">{hint}</p>}
    </div>
  );
}
