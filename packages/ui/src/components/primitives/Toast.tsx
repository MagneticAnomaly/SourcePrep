/**
 * Shared toast primitive — unified light/dark notification stack above
 * SettingsOverlay (`z-[120]`), positioned centered at the bottom edge so it
 * stays clear of both the Left Rail and Right Auxiliary Pane.
 */
import {
  useState,
  useCallback,
  createContext,
  useContext,
  useEffect,
  useRef,
  type ReactNode,
} from 'react';
import { createPortal } from 'react-dom';
import { AlertCircle, AlertTriangle, CheckCircle2, Info, X } from 'lucide-react';
import { cn } from '../../lib/utils';

export type ToastVariant = 'info' | 'success' | 'warn' | 'error';

export interface ToastInput {
  id?: string;
  title: string;
  body?: string;
  variant?: ToastVariant;
  action?: { label: string; onClick: () => void };
  durationMs?: number; // default 12000; 0 = sticky
}

interface ToastEntry {
  id: string;
  title: string;
  body?: string;
  variant: ToastVariant;
  action?: ToastInput['action'];
  durationMs: number;
}

interface ToastContextValue {
  push: (t: ToastInput) => string;
  dismiss: (id: string) => void;
}

// Default to a no-op so components calling useToast() stay portable in isolated
// Storybook stories and unit tests without crashing.
let _warnedNoProvider = false;
const _NOOP_TOAST_CTX: ToastContextValue = {
  push: () => {
    if (
      typeof process !== 'undefined' &&
      process.env?.NODE_ENV !== 'production' &&
      !_warnedNoProvider
    ) {
      _warnedNoProvider = true;
      // eslint-disable-next-line no-console
      console.warn(
        'useToast() called without a <ToastProvider> ancestor — ' +
          'toasts are being silently dropped. Wrap your tree in ' +
          '<ToastProvider> from @prep/ui to see them.',
      );
    }
    return '';
  },
  dismiss: () => {
    /* no-op */
  },
};

const ToastContext = createContext<ToastContextValue>(_NOOP_TOAST_CTX);

export function useToast(): ToastContextValue {
  return useContext(ToastContext);
}

const VARIANT_STYLES: Record<
  ToastVariant,
  { border: string; iconClass: string; Icon: typeof Info }
> = {
  info: {
    border: 'border-border',
    iconClass: 'text-info-foreground',
    Icon: Info,
  },
  success: {
    border: 'border-success/40',
    iconClass: 'text-success-foreground',
    Icon: CheckCircle2,
  },
  warn: {
    border: 'border-warning/40',
    iconClass: 'text-warning-foreground',
    Icon: AlertTriangle,
  },
  error: {
    border: 'border-error/40',
    iconClass: 'text-error-foreground',
    Icon: AlertCircle,
  },
};

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastEntry[]>([]);
  const timers = useRef<Map<string, number>>(new Map());

  const dismiss = useCallback((id: string) => {
    const h = timers.current.get(id);
    if (h !== undefined) {
      window.clearTimeout(h);
      timers.current.delete(id);
    }
    setToasts((t) => t.filter((x) => x.id !== id));
  }, []);

  const push = useCallback(
    (t: ToastInput): string => {
      const id = t.id ?? `t-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
      const entry: ToastEntry = {
        id,
        title: t.title,
        body: t.body,
        variant: t.variant ?? 'info',
        action: t.action,
        durationMs: t.durationMs ?? 12000,
      };
      setToasts((prev) => [...prev.filter((x) => x.id !== id), entry]);
      if (entry.durationMs > 0) {
        const h = window.setTimeout(() => dismiss(id), entry.durationMs);
        timers.current.set(id, h);
      }
      return id;
    },
    [dismiss],
  );

  useEffect(() => {
    return () => {
      timers.current.forEach((h) => window.clearTimeout(h));
      timers.current.clear();
    };
  }, []);

  const viewport = (
    <div
      aria-live="polite"
      className="fixed bottom-5 left-1/2 -translate-x-1/2 z-[120] flex flex-col items-center gap-2 w-full max-w-md px-4 pointer-events-none"
    >
      {toasts.map((t) => {
        const { border, iconClass, Icon } = VARIANT_STYLES[t.variant];
        return (
          <div
            key={t.id}
            className={cn(
              'pointer-events-auto w-full rounded-lg border bg-surface text-text px-3.5 py-2.5 shadow-lg text-sm',
              border,
            )}
            role={t.variant === 'error' ? 'alert' : 'status'}
          >
            <div className="flex items-start gap-2.5">
              <Icon className={cn('w-4 h-4 mt-0.5 shrink-0', iconClass)} aria-hidden="true" />
              <div className="flex-1 min-w-0">
                <div className="font-medium text-text leading-snug">{t.title}</div>
                {t.body && (
                  <div className="text-xs text-text-muted mt-0.5 leading-relaxed">{t.body}</div>
                )}
                {t.action && (
                  <button
                    type="button"
                    className="text-xs font-medium text-primary hover:text-primary-hover underline underline-offset-2 hover:no-underline mt-1.5"
                    onClick={() => {
                      t.action!.onClick();
                      dismiss(t.id);
                    }}
                  >
                    {t.action.label}
                  </button>
                )}
              </div>
              <button
                type="button"
                aria-label="Dismiss"
                className="text-text-muted hover:text-text rounded p-0.5 transition-colors shrink-0"
                onClick={() => dismiss(t.id)}
              >
                <X className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        );
      })}
    </div>
  );

  return (
    <ToastContext.Provider value={{ push, dismiss }}>
      {children}
      {typeof document !== 'undefined' ? createPortal(viewport, document.body) : viewport}
    </ToastContext.Provider>
  );
}
