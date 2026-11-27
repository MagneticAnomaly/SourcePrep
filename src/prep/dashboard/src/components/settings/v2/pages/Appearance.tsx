import { Section, SettingRow, cn } from '@prep/ui';
import { Sun, Moon, Monitor } from 'lucide-react';
import { SettingsPage } from '../SettingsPage';

export type AppearanceMode = 'light' | 'dark' | 'system';

const APPEARANCE_OPTIONS: ReadonlyArray<{
  value: AppearanceMode;
  label: string;
  icon: typeof Sun;
}> = [
  { value: 'light', label: 'Light', icon: Sun },
  { value: 'dark', label: 'Dark', icon: Moon },
  { value: 'system', label: 'System', icon: Monitor },
];

export interface AppearancePageProps {
  uiMode: AppearanceMode;
  onModeChange: (mode: AppearanceMode) => void;
}

export function AppearancePage({ uiMode, onModeChange }: AppearancePageProps) {
  return (
    <SettingsPage
      title="Appearance"
      scope="global"
      description="Choose Light, Dark, or follow your operating system."
    >
      <Section>
        <SettingRow
          id="appearance-color-mode"
          label="Color Mode"
          description="Switches between the SourcePrep architectural Light theme and midnight Dark theme."
          control={
            <div
              role="radiogroup"
              aria-label="Color Mode"
              className="inline-flex items-center rounded-lg border border-border bg-background p-0.5 gap-0.5"
            >
              {APPEARANCE_OPTIONS.map((option) => {
                const Icon = option.icon;
                const selected = uiMode === option.value;
                return (
                  <button
                    key={option.value}
                    type="button"
                    role="radio"
                    aria-checked={selected}
                    data-testid={`appearance-mode-${option.value}`}
                    onClick={() => onModeChange(option.value)}
                    className={cn(
                      'inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition-colors',
                      'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary',
                      selected
                        ? 'bg-surface text-text shadow-sm border border-border-subtle'
                        : 'text-text-muted hover:text-text border border-transparent',
                    )}
                  >
                    <Icon className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
                    <span>{option.label}</span>
                  </button>
                );
              })}
            </div>
          }
          last
        />
      </Section>
    </SettingsPage>
  );
}
