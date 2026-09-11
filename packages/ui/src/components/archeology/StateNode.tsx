import { Handle, Position } from '@xyflow/react';
import { cn } from '../../lib/utils';

export interface StateNodeData {
  label: string;
  /** A state nothing transitions into — an entry point, drawn differently. */
  isEntry?: boolean;
  /** A state nothing transitions out of — terminal. */
  isTerminal?: boolean;
}

/**
 * StateNode — one state in a subsystem's state machine (plan S3).
 *
 * States come from the worker's `state_machine` 5-tuples. Entry and terminal
 * states are derived from the transition set rather than declared, because the
 * model is never asked to name them and would guess.
 */
export function StateNode({ data }: { data: StateNodeData }) {
  return (
    <div
      data-testid={`archeology-state-${data.label}`}
      className={cn(
        'px-3 py-1.5 rounded-md border text-[11px] font-medium min-w-[80px] text-center',
        data.isEntry
          ? 'border-success/50 bg-success/10 text-success'
          : data.isTerminal
            ? 'border-text-muted/40 bg-surface-raised text-text-muted'
            : 'border-primary/40 bg-primary/5 text-text',
      )}
    >
      <Handle type="target" position={Position.Left} className="!bg-border !w-1.5 !h-1.5" />
      {data.label}
      <Handle type="source" position={Position.Right} className="!bg-border !w-1.5 !h-1.5" />
    </div>
  );
}
