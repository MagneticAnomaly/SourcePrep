import { useState } from 'react';
import { ChevronRight } from 'lucide-react';
import { cn } from '../../../lib/utils';
import type { AdvancedLLMSettings } from '../../../types';
import { Toggle } from '../../primitives/Toggle';
import { ConcurrencyResetPanel } from '../../concurrency/ConcurrencyResetPanel';

export interface SafeguardsProps {
  value: AdvancedLLMSettings;
  onChange: (next: AdvancedLLMSettings) => void;
  /** A role runs an Ollama `:cloud` model. */
  cloudModelInUse: boolean;
  /** A reasoning-heavy role (deep reasoning, archeology) has a model. */
  reasoningInUse: boolean;
  /** Scheduler nodes that have a discovered concurrency ceiling. */
  cloudNodeIds: string[];
  baseUrl?: string;
  disabled?: boolean;
}

/**
 * Runtime safeguards that apply to the models currently assigned — and only
 * those. With nothing applicable the section does not render.
 */
export function Safeguards({ value, onChange, cloudModelInUse, reasoningInUse, cloudNodeIds, baseUrl, disabled }: SafeguardsProps) {
  const [open, setOpen] = useState(false);
  const showReset = !!baseUrl && cloudNodeIds.length > 0;
  const count = Number(cloudModelInUse) + Number(reasoningInUse) + Number(showReset);
  if (count === 0) return null;

  return (
    <section aria-labelledby="ai-models-safeguards">
      <button
        type="button"
        id="ai-models-safeguards"
        aria-expanded={open}
        aria-controls="ai-models-safeguards-body"
        onClick={() => setOpen((o) => !o)}
        className="flex items-center gap-1.5 rounded-sm text-sm text-text-muted hover:text-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
      >
        <ChevronRight className={cn('w-4 h-4 transition-transform duration-150', open && 'rotate-90')} aria-hidden />
        <span className="font-medium text-text">Safeguards</span>
        <span>· {count} appl{count === 1 ? 'ies' : 'y'} to your models</span>
      </button>

      {open && (
        <div id="ai-models-safeguards-body" className="mt-2 border border-border-subtle rounded-lg px-6 bg-surface-raised/30">
          {cloudModelInUse && (
            <Row
              label="Cloud token safety"
              description="Keeps batches small on Ollama Cloud models so a call never exceeds the plan’s token limits. Turn off only on a paid plan."
              control={
                <Toggle
                  id="ai-models-token-safety"
                  checked={value.enforce_cloud_token_safety}
                  onChange={(checked) => onChange({ ...value, enforce_cloud_token_safety: checked })}
                  size="sm"
                  disabled={disabled}
                />
              }
              htmlFor="ai-models-token-safety"
              last={!reasoningInUse && !showReset}
            />
          )}
          {reasoningInUse && (
            <Row
              label="Thinking budget"
              description="Upper limit on reasoning tokens per call for Ollama models with thinking mode (default 24,576). Cloud models such as SubQ Savant manage reasoning effort per stage."
              control={
                <input
                  type="number"
                  aria-label="Thinking budget in tokens"
                  min={4096}
                  max={131072}
                  step={1024}
                  disabled={disabled}
                  value={value.max_thinking_budget}
                  onChange={(e) => onChange({
                    ...value,
                    max_thinking_budget: Math.max(4096, Math.min(131072, parseInt(e.target.value, 10) || 24576)),
                  })}
                  className="w-28 h-9 rounded-md border border-border bg-surface px-2.5 text-sm tabular-nums text-text focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                />
              }
              last={!showReset}
            />
          )}
          {showReset && (
            <Row
              label="Discovered concurrency"
              description="SourcePrep learns how many parallel calls each cloud endpoint accepts. Reset it after changing plans."
              control={<ConcurrencyResetPanel cloudNodeIds={cloudNodeIds} baseUrl={baseUrl!} />}
              last
            />
          )}
        </div>
      )}
    </section>
  );
}

function Row({ label, description, control, last, htmlFor }: { label: string; description: string; control: React.ReactNode; last?: boolean; htmlFor?: string }) {
  return (
    <div className={cn('flex items-start justify-between gap-6 py-4', !last && 'border-b border-border-subtle')}>
      <div className="min-w-0 flex-1">
        {htmlFor
          ? <label htmlFor={htmlFor} className="text-sm font-medium text-text">{label}</label>
          : <div className="text-sm font-medium text-text">{label}</div>}
        <p className="mt-1 text-sm text-text-muted">{description}</p>
      </div>
      <div className="shrink-0">{control}</div>
    </div>
  );
}
