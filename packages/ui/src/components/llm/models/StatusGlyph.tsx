import { AlertTriangle, CheckCircle2, CircleDashed, Loader2, MinusCircle, XCircle, CornerDownRight } from 'lucide-react';
import { cn } from '../../../lib/utils';
import type { RoleStatus } from './roles';

/**
 * Status mark for a model row. Shape and text always travel together —
 * meaning is never carried by colour alone (WCAG 1.4.1).
 */
export function StatusGlyph({ status, showLabel = true, className }: {
  status: RoleStatus;
  showLabel?: boolean;
  className?: string;
}) {
  const { icon, tone } = glyphFor(status.kind);
  return (
    <span
      className={cn('inline-flex items-center gap-1.5 text-xs whitespace-nowrap', tone, className)}
      data-status={status.kind}
      title={status.detail ?? status.label}
    >
      {icon}
      {showLabel ? <span>{status.label}</span> : <span className="sr-only">{status.label}</span>}
    </span>
  );
}

function glyphFor(kind: RoleStatus['kind']) {
  const cls = 'w-3.5 h-3.5 shrink-0';
  switch (kind) {
    case 'ready':
    case 'available':
      return { icon: <CheckCircle2 className={cls} aria-hidden />, tone: 'text-success' };
    case 'checking':
      return { icon: <Loader2 className={cn(cls, 'motion-safe:animate-spin')} aria-hidden />, tone: 'text-text-muted' };
    case 'missing':
      return { icon: <AlertTriangle className={cls} aria-hidden />, tone: 'text-warning' };
    case 'error':
      return { icon: <XCircle className={cls} aria-hidden />, tone: 'text-error' };
    case 'inherit':
      return { icon: <CornerDownRight className={cls} aria-hidden />, tone: 'text-text-muted' };
    case 'unset':
      return { icon: <MinusCircle className={cls} aria-hidden />, tone: 'text-text-muted' };
    default:
      return { icon: <CircleDashed className={cls} aria-hidden />, tone: 'text-text-muted' };
  }
}
