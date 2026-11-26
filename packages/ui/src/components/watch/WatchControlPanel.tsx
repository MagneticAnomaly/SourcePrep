import { cn } from '../../lib/utils';
import type { WatchStatus } from '../../types';
import { Eye, EyeOff } from 'lucide-react';
import { Button } from '../primitives/Button';
import { WatchStatusIndicator } from './WatchStatusIndicator';

export interface WatchControlPanelProps {
  status: WatchStatus;
  onStartWatch: () => void;
  onStopWatch: () => void;
  onRebuildNow?: () => void;
  loading?: boolean;
  className?: string;
  bare?: boolean;
  /** When true, the project is explicitly marked inactive */
  inactive?: boolean;
}

export function WatchControlPanel({
  status,
  onStartWatch,
  onStopWatch,
  onRebuildNow,
  loading = false,
  className,
  bare = false,
  inactive = false,
}: WatchControlPanelProps) {
  const isActive = status.state !== 'disabled';
  const Container = bare ? 'div' : 'div';

  return (
    <Container
      className={cn(
        !bare && 'rounded-lg border border-border bg-surface p-4 shadow-sm',
        bare && 'p-2',
        'flex flex-col gap-3',
        className
      )}
    >
      <div className="flex items-center justify-between gap-3">
        <WatchStatusIndicator
          status={status}
          onRebuildNow={inactive ? undefined : onRebuildNow}
          showDetails
        />

        <Button
          onClick={isActive ? onStopWatch : onStartWatch}
          variant={isActive ? 'outline' : 'default'}
          size="sm"
          loading={loading}
          disabled={inactive}
          title={inactive ? "Activate this project to run live sync" : undefined}
          icon={isActive ? EyeOff : Eye}
        >
          {isActive ? 'Disable Sync' : 'Enable Sync'}
        </Button>
      </div>
    </Container>
  );
}
