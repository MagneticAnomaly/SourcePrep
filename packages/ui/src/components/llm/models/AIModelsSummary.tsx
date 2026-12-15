import type { EndpointTestResult, LLMConfig } from '../../../types';
import { Button } from '../../primitives/Button';
import { RoutingLine, type RoutingStage } from './RoutingLine';
import { resolveRole, roleDef, roleStatus, type RoleKey, type StatusInputs } from './roles';
import type { AIModelsFocus } from './AIModelsPanel';

export interface AIModelsSummaryProps {
  config: LLMConfig;
  availableModels?: Record<string, string[]>;
  loadingModels?: Record<string, boolean>;
  testResults?: Record<string, EndpointTestResult>;
  /** Opens Settings → AI Models, optionally at a row. */
  onOpenSettings: (focus?: AIModelsFocus) => void;
  className?: string;
}

/**
 * Read-only summary for dashboard surfaces: which model feeds each part of
 * the pipeline, with one way into Settings → AI Models to change it.
 */
export function AIModelsSummary({ config, availableModels = {}, loadingModels = {}, testResults = {}, onOpenSettings, className }: AIModelsSummaryProps) {
  const inputs: StatusInputs = { endpoints: config.saved_endpoints ?? [], availableModels, loadingModels, testResults };
  const stage = (label: string, key: RoleKey, target: AIModelsFocus, unset = 'not set'): RoutingStage => {
    const r = resolveRole(config, key);
    if (!r) return { label, value: unset, status: { kind: 'unset', label: unset }, target };
    return { label, value: r.model, status: roleStatus(config, roleDef(r.via ?? key), inputs), target };
  };
  const builtin = config.embedding.source === 'huggingface';
  const stages: RoutingStage[] = [
    {
      label: 'Search',
      value: builtin ? 'built-in' : config.embedding.model ?? 'not set',
      status: builtin
        ? config.embedding.hf_downloaded ? { kind: 'ready', label: 'Ready' } : { kind: 'unknown', label: 'Built-in model not downloaded' }
        : config.embedding.model ? { kind: 'unknown', label: 'Not checked' } : { kind: 'unset', label: 'Not set' },
      target: 'embedding',
    },
    stage('Sync', 'small_model', 'small_model'),
    stage('Enrich', 'large_model', 'large_model'),
    stage('Archeology', 'frontier_archeology_model', 'archeology', 'not set up'),
  ];
  const n = config.saved_endpoints?.length ?? 0;

  return (
    <div className={className}>
      <RoutingLine stages={stages} onJump={(t) => onOpenSettings(t as AIModelsFocus)} />
      <div className="mt-3 flex items-center justify-between gap-3">
        <span className="text-sm text-text-muted">
          {n === 0 ? 'No providers connected' : `${n} provider${n === 1 ? '' : 's'} connected`}
        </span>
        <Button variant="outline" size="sm" onClick={() => onOpenSettings()}>
          Open AI Models settings
        </Button>
      </div>
    </div>
  );
}
