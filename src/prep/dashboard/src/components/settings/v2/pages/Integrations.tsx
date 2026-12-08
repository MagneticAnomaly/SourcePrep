import { SettingRow, Section } from '@prep/ui';
import { SettingsPage } from '../SettingsPage';

export interface IntegrationsPageProps {
  onOpenAiGateway: () => void;
}

export function IntegrationsPage({ onOpenAiGateway }: IntegrationsPageProps) {
  return (
    <SettingsPage
      title="Integrations"
      scope="global"
      description="Connected IDEs and AI models."
    >
      <Section>
        <SettingRow
          label="AI Models"
          description="Providers, model roles and capacity live on the AI Models page."
          control={
            <button
              type="button"
              onClick={onOpenAiGateway}
              className="text-sm border border-border-subtle hover:bg-surface-raised rounded-md px-3 py-1.5 text-text"
            >
              Open AI Models
            </button>
          }
          last
        />
      </Section>
    </SettingsPage>
  );
}
