import { useState } from 'react';
import { AlertTriangle, CheckCircle2, Cloud, HardDrive, Loader2, Lock, Plus } from 'lucide-react';
import { cn } from '../../../lib/utils';
import type { AdminPolicy, EndpointTestResult, SavedEndpoint } from '../../../types';
import type { PlanLimitsTable } from '../PlanDropdown';
import { RowMenu } from './RoleRow';
import { capacitySummary, hostOf, providerTypeLabel } from './provider-capacity';
import { isCloudEndpoint } from './roles';

export interface ProviderListProps {
  endpoints: SavedEndpoint[];
  /** Role labels that use each endpoint, keyed by endpoint id. */
  usage: Record<string, string[]>;
  onEdit: (ep: SavedEndpoint) => void;
  onConnect: () => void;
  onRemove: (ep: SavedEndpoint) => void;
  onTest: (ep: SavedEndpoint) => Promise<EndpointTestResult>;
  planLimits?: PlanLimitsTable | null;
  adminPolicy?: AdminPolicy | null;
  disabled?: boolean;
}

/**
 * Connected providers, one line each. Editing happens in the provider sheet,
 * so the page never fills with forms.
 */
export function ProviderList({ endpoints, usage, onEdit, onConnect, onRemove, onTest, planLimits, adminPolicy, disabled }: ProviderListProps) {
  const [testing, setTesting] = useState<string | null>(null);
  const [results, setResults] = useState<Record<string, EndpointTestResult>>({});
  const locked = adminPolicy?.provider.locked_endpoints ?? [];
  const canAdd = adminPolicy?.provider.allow_user_endpoints ?? true;

  const test = async (ep: SavedEndpoint) => {
    setTesting(ep.id);
    try {
      const r = await onTest(ep);
      setResults((p) => ({ ...p, [ep.id]: r }));
    } catch (e) {
      setResults((p) => ({ ...p, [ep.id]: { success: false, message: e instanceof Error ? e.message : 'Could not reach the provider.' } }));
    } finally {
      setTesting(null);
    }
  };

  return (
    <div>
      {locked.map((le, i) => (
        <div key={`locked-${i}`} className="flex items-center gap-3 border-b border-border-subtle py-3 -mx-6 px-6">
          <Lock className="w-4 h-4 shrink-0 text-text-muted" aria-hidden />
          <div className="min-w-0 flex-1">
            <div className="text-sm font-medium text-text">{le.name || 'IT endpoint'}</div>
            <div className="text-xs text-text-muted truncate">{le.provider || 'provider'} · {le.url ? hostOf(le.url) : ''} · Managed by IT</div>
          </div>
        </div>
      ))}

      {endpoints.map((ep) => {
        const cloud = isCloudEndpoint(ep, planLimits ?? undefined);
        const used = usage[ep.id] ?? [];
        const r = results[ep.id];
        const summary = [providerTypeLabel(ep.provider), hostOf(ep.url), capacitySummary(ep, planLimits ?? undefined)].filter(Boolean).join(' · ');
        return (
          <div key={ep.id} className="border-b border-border-subtle py-3 -mx-6 px-6">
            <div className="flex items-center gap-3">
              {cloud
                ? <Cloud className="w-4 h-4 shrink-0 text-text-muted" aria-label="Cloud" />
                : <HardDrive className="w-4 h-4 shrink-0 text-text-muted" aria-label="Local" />}
              <div className="min-w-0 flex-1">
                <div className="flex items-baseline gap-2">
                  <span className="text-sm font-medium text-text truncate">{ep.name}</span>
                  <span className="text-xs text-text-muted whitespace-nowrap">
                    {used.length === 0 ? 'not used' : `used by ${used.length} role${used.length === 1 ? '' : 's'}`}
                  </span>
                </div>
                <div className="text-xs text-text-muted truncate" title={ep.url}>{summary}</div>
              </div>
              {testing === ep.id && <Loader2 className="w-4 h-4 text-text-muted motion-safe:animate-spin" aria-label="Testing" />}
              <RowMenu
                label={`Options for ${ep.name}`}
                items={[
                  { label: 'Edit…', onSelect: () => onEdit(ep), disabled },
                  { label: 'Test connection', onSelect: () => void test(ep), disabled: disabled || testing === ep.id },
                  { label: 'Remove…', onSelect: () => onRemove(ep), disabled, danger: true },
                ]}
              />
            </div>
            {r && (
              <p role="status" className={cn('mt-1.5 ml-7 flex items-start gap-1.5 text-xs', r.success ? 'text-success' : 'text-error')}>
                {r.success ? <CheckCircle2 className="w-3.5 h-3.5 mt-px shrink-0" /> : <AlertTriangle className="w-3.5 h-3.5 mt-px shrink-0" />}
                <span className="min-w-0 break-words">{r.success ? 'Connected.' : r.message}</span>
              </p>
            )}
          </div>
        );
      })}

      {canAdd ? (
        <button
          type="button"
          onClick={onConnect}
          disabled={disabled}
          className="-mx-6 flex w-[calc(100%+3rem)] items-center gap-3 px-6 py-3 text-left text-sm text-text-muted transition-colors hover:bg-surface-raised/60 hover:text-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary disabled:cursor-not-allowed disabled:opacity-60"
        >
          <Plus className="w-4 h-4" aria-hidden />
          Connect a provider
        </button>
      ) : (
        <p className="flex items-center gap-2 py-3 text-sm text-text-muted"><Lock className="w-3.5 h-3.5" /> Adding providers is restricted by IT policy.</p>
      )}
    </div>
  );
}
