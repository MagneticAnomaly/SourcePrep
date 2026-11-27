import { SettingRow, Section, McpSnippetCard, MCPConnectionCard } from '@prep/ui';
import type { MCPStatusData, MCPInstallResult } from '@prep/ui';
import { SettingsPage } from '../SettingsPage';

export interface IntegrationsPageProps {
  onOpenAiGateway: () => void;
  resolveMcpConfig?: (
    ideId: string,
  ) => Promise<{ file: string; path_hint?: string; config: object } | null>;
  mcpStatus?: MCPStatusData | null;
  onMCPInstall?: () => Promise<MCPInstallResult>;
  onMCPUninstall?: () => Promise<void>;
  onMCPRefresh?: () => void;
}

export function IntegrationsPage({
  onOpenAiGateway,
  resolveMcpConfig,
  mcpStatus,
  onMCPInstall,
  onMCPUninstall,
  onMCPRefresh,
}: IntegrationsPageProps) {
  return (
    <SettingsPage
      title="Integrations"
      scope="global"
      description="Connect coding IDEs over MCP, manage Paperclip skills, and configure the AI Gateway."
    >
      <Section title="Connect Your IDE (MCP)">
        <div className="p-4">
          <McpSnippetCard resolveConfig={resolveMcpConfig} />
        </div>
      </Section>

      <Section title="AI Gateway">
        <SettingRow
          label="AI Gateway"
          description="Model slots, endpoints, and cloud concurrency reset live in the AI Gateway inspector."
          control={
            <button
              type="button"
              onClick={onOpenAiGateway}
              className="text-xs font-medium border border-border hover:bg-surface-raised rounded-md px-3 py-1.5 text-text transition-colors"
            >
              Open AI Gateway →
            </button>
          }
          last
        />
      </Section>

      {onMCPInstall && onMCPUninstall && onMCPRefresh && (
        <Section title="Paperclip skill">
          <div className="p-4">
            <MCPConnectionCard
              status={mcpStatus ?? null}
              onInstall={onMCPInstall}
              onUninstall={onMCPUninstall}
              onRefresh={onMCPRefresh}
            />
          </div>
        </Section>
      )}
    </SettingsPage>
  );
}
