import { useState } from 'react';
import { ArrowRight, ChevronDown, Loader2, Wand2 } from 'lucide-react';
import type { LLMConfig } from '../../../types';
import { Button } from '../../primitives/Button';
import { STACK_PRESETS, applyStackPreset, type StackPresetId } from '../../../lib/llm-presets';
import { RowMenu } from './RoleRow';
import { ROLES, resolveRole, type RoleKey } from './roles';

type FetchModels = (endpointId: string, slot?: string) => Promise<string[]>;

interface Preview {
  id: StackPresetId;
  patch: Partial<LLMConfig>;
  warnings: string[];
  lines: Array<{ label: string; from: string; to: string }>;
}

function describe(config: LLMConfig, key: RoleKey): string {
  const r = resolveRole(config, key);
  if (!r) return 'not set';
  const ep = config.saved_endpoints.find((e) => e.id === r.endpointId);
  return `${r.model}${ep ? ` (${ep.name})` : ''}`;
}

function describeEmbedding(config: LLMConfig): string {
  if (config.embedding.source === 'huggingface') return 'built-in (offline)';
  return config.embedding.model ?? 'not set';
}

/**
 * "Quick setup": a one-time write of a whole stack, never a mode. Picking a
 * preset shows exactly what will change before anything is written; after
 * Apply, an Undo restores the fields the preset touched.
 */
export function QuickSetup({ config, onConfigChange, fetchModels, disabled }: {
  config: LLMConfig;
  onConfigChange: (c: LLMConfig) => void;
  fetchModels: FetchModels;
  disabled?: boolean;
}) {
  const [loading, setLoading] = useState<StackPresetId | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [undo, setUndo] = useState<{ label: string; restore: Partial<LLMConfig> } | null>(null);

  const start = async (id: StackPresetId) => {
    setUndo(null);
    setLoading(id);
    try {
      const { patch, warnings } = await applyStackPreset(id, config, fetchModels);
      const next = { ...config, ...patch } as LLMConfig;
      const lines: Preview['lines'] = [];
      const embFrom = describeEmbedding(config);
      const embTo = describeEmbedding(next);
      if (embFrom !== embTo) lines.push({ label: 'Search embeddings', from: embFrom, to: embTo });
      for (const role of ROLES) {
        const from = describe(config, role.key);
        const to = describe(next, role.key);
        if (from !== to) lines.push({ label: role.label, from, to });
      }
      setPreview({ id, patch, warnings, lines });
    } finally {
      setLoading(null);
    }
  };

  const apply = () => {
    if (!preview) return;
    const restore: Partial<LLMConfig> = {};
    for (const k of Object.keys(preview.patch) as Array<keyof LLMConfig>) {
      (restore as Record<string, unknown>)[k] = config[k];
    }
    onConfigChange({ ...config, ...preview.patch } as LLMConfig);
    const label = STACK_PRESETS.find((p) => p.value === preview.id)?.label ?? preview.id;
    setUndo({ label, restore });
    setPreview(null);
  };

  const presetLabel = (id: StackPresetId) => STACK_PRESETS.find((p) => p.value === id)?.label ?? id;

  return (
    <>
      <RowMenu
        label="Quick setup"
        triggerContent={
          <span className="inline-flex items-center gap-1.5">
            {loading ? <Loader2 className="w-3.5 h-3.5 motion-safe:animate-spin" aria-hidden /> : <Wand2 className="w-3.5 h-3.5" aria-hidden />}
            Quick setup
            <ChevronDown className="w-3.5 h-3.5 text-text-muted" aria-hidden />
          </span>
        }
        triggerClassName="inline-flex h-8 items-center rounded-md border border-border px-2.5 text-sm text-text transition-colors hover:bg-surface-raised focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
        items={STACK_PRESETS.map((p) => ({
          label: `${p.label} — ${p.description}`,
          onSelect: () => void start(p.value),
          disabled: disabled || loading !== null,
        }))}
      />

      {preview && (
        <div role="region" aria-label={`${presetLabel(preview.id)} preview`} className="basis-full mb-1 mt-2 rounded-lg border border-border bg-surface-raised/40 p-4">
          <p className="text-sm font-medium text-text">{presetLabel(preview.id)} will change:</p>
          {preview.lines.length === 0 ? (
            <p className="mt-2 text-sm text-text-muted">Nothing — your setup already matches.</p>
          ) : (
            <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
              {preview.lines.map((l) => (
                <div key={l.label} className="contents">
                  <dt className="text-text-muted">{l.label}</dt>
                  <dd className="min-w-0 truncate text-text">
                    <span className="text-text-muted line-through decoration-text-subtle">{l.from}</span>
                    <ArrowRight className="mx-1.5 inline w-3.5 h-3.5 align-[-2px] text-text-subtle" aria-label="becomes" />
                    {l.to}
                  </dd>
                </div>
              ))}
            </dl>
          )}
          {preview.warnings.map((w) => (
            <p key={w} className="mt-2 text-sm text-warning">{w}</p>
          ))}
          <div className="mt-3 flex justify-end gap-2">
            <Button variant="ghost" size="sm" onClick={() => setPreview(null)}>Cancel</Button>
            <Button size="sm" onClick={apply} disabled={preview.lines.length === 0}>Apply</Button>
          </div>
        </div>
      )}

      {undo && (
        <div role="status" className="basis-full mb-1 mt-2 flex items-center justify-between gap-3 rounded-lg border border-border-subtle px-4 py-2.5 text-sm">
          <span className="text-text">{undo.label} applied.</span>
          <span className="flex gap-1">
            <Button variant="link" size="sm" className="h-auto px-1" onClick={() => { onConfigChange({ ...config, ...undo.restore } as LLMConfig); setUndo(null); }}>
              Undo
            </Button>
            <Button variant="ghost" size="sm" className="h-auto px-1 text-text-muted" onClick={() => setUndo(null)}>
              Dismiss
            </Button>
          </span>
        </div>
      )}
    </>
  );
}
