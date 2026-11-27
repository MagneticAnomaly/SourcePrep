import { cn } from '../../lib/utils';

export interface ToggleProps {
  checked: boolean;
  onChange: (checked: boolean) => void;
  disabled?: boolean;
  size?: 'sm' | 'md';
  className?: string;
  /** Optional id on the underlying button so a `<label htmlFor>` can wire up. */
  id?: string;
}

/**
 * Toggle - A simple toggle switch component.
 * 
 * Replaces Tremor's Switch which has rendering issues.
 */
export function Toggle({
  checked,
  onChange,
  disabled = false,
  size = 'md',
  className,
  id,
}: ToggleProps) {
  const sizes = {
    sm: {
      track: 'w-8 h-4',
      thumb: 'w-3 h-3',
      translate: 'translate-x-3.5',
    },
    md: {
      track: 'w-10 h-5',
      thumb: 'w-4 h-4',
      translate: 'translate-x-[18px]',
    },
  };

  const s = sizes[size];

  return (
    <button
      type="button"
      id={id}
      role="switch"
      aria-checked={checked}
      disabled={disabled}
      onClick={() => !disabled && onChange(!checked)}
      className={cn(
        'relative inline-flex items-center px-0.5 shrink-0 cursor-pointer rounded-full border transition-colors duration-200 ease-in-out focus:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2',
        s.track,
        checked ? 'bg-primary border-transparent' : 'bg-surface-raised border-border',
        disabled && 'cursor-not-allowed opacity-50',
        className
      )}
    >
      <span
        className={cn(
          'pointer-events-none inline-block rounded-full shadow-sm ring-0 transition-transform duration-200 ease-in-out',
          checked ? 'bg-primary-foreground' : 'bg-text-muted',
          s.thumb,
          checked && s.translate
        )}
      />
    </button>
  );
}
