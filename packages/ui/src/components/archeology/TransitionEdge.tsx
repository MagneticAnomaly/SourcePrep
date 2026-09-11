import { BaseEdge, EdgeLabelRenderer, getBezierPath, type EdgeProps } from '@xyflow/react';

export interface TransitionEdgeData extends Record<string, unknown> {
  /** Rendered as `event [guard] / action` — the conventional state-chart label. */
  event: string;
  guard: string;
  action: string;
}

/**
 * TransitionEdge — one transition, labelled `event [guard] / action` (plan S3).
 *
 * The guard is dropped from the label when it is the trivial `true`, which is
 * what the worker emits for an unconditional transition; printing `[true]` on
 * every edge would bury the ones that actually carry a condition.
 */
export function TransitionEdge({
  id, sourceX, sourceY, targetX, targetY, sourcePosition, targetPosition, data, selected,
}: EdgeProps) {
  const [edgePath, labelX, labelY] = getBezierPath({
    sourceX, sourceY, sourcePosition, targetX, targetY, targetPosition,
  });
  const d = (data ?? {}) as Partial<TransitionEdgeData>;
  const guard = d.guard && d.guard.trim().toLowerCase() !== 'true' ? ` [${d.guard}]` : '';
  const action = d.action ? ` / ${d.action}` : '';
  const label = `${d.event ?? ''}${guard}${action}`.trim();

  return (
    <>
      <BaseEdge
        id={id}
        path={edgePath}
        style={{ strokeWidth: selected ? 2 : 1.25, stroke: selected ? 'var(--color-primary)' : 'var(--color-border)' }}
      />
      {label && (
        <EdgeLabelRenderer>
          <div
            data-testid={`archeology-transition-label-${id}`}
            style={{
              position: 'absolute',
              transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)`,
              pointerEvents: 'all',
            }}
            className="px-1.5 py-0.5 rounded bg-surface border border-border text-[10px] text-text-muted whitespace-nowrap"
          >
            {label}
          </div>
        </EdgeLabelRenderer>
      )}
    </>
  );
}
