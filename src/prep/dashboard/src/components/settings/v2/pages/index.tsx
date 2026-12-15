import { Button } from '@prep/ui';
import type { AdvancedConfig, DeepAnalysisSchedule, LicenseStatus, LicenseTier, MCPInstallResult, MCPStatusData, ProjectConfig, UserRole } from '@prep/ui';
import type { SettingsPageId } from '../routeParser';
import { SettingsPage } from '../SettingsPage';
import { AIModelsPage, type AIModelsPageProps } from './AIModels';
import { SourcesPage } from './Sources';
import { TraceIndexingPage } from './TraceIndexing';
import { DeepAnalysisPage } from './DeepAnalysis';
import { DangerZonePage } from './DangerZone';
import { AppearancePage, type AppearanceMode } from './Appearance';
import { ChunkingEmbeddingsPage } from './ChunkingEmbeddings';
import { PipelineDefaultsPage } from './PipelineDefaults';
import { LicensePage } from './License';
import { IntegrationsPage } from './Integrations';
import { DevTogglesPage } from './DevToggles';
import { DiagnosticsPage } from './Diagnostics';
import { SelectiveResetPage } from './SelectiveReset';

export interface PageHostProps {
  activeProjectId: string | null;

  // ── Project-scope: Sources / Trace & Indexing pages ───────────────
  // Autosave — onProjectChange persists on change via debounced useEffect
  // in App.tsx. projectSaving drives the "Saving…" indicator in the page header.
  projectName: string | null;
  /** The selected project's config; null while it loads (or with none selected). */
  projectConfigTyped: ProjectConfig | null;
  /** Every attempt to load the selected project's config failed; the project
   *  pages say so in place of their loading state, with a Retry. */
  projectConfigLoadFailed: boolean;
  onRetryProjectConfig: () => void;
  projectSaving: boolean;
  onProjectChange: (next: ProjectConfig) => void;
  onDetectStack?: () => Promise<{
    recommended_globs: string[];
    detected_presets: string[];
    all_presets: Record<string, string[]>;
  }>;

  // ── Project-scope: Deep Analysis page (Task 16) ───────────────────
  // Autosave — onDeepAnalysisScheduleChange persists immediately via
  // setDeepAnalysisSchedule in App.tsx, so no Save/Discard
  // wiring is needed for this page.
  /** The selected project's schedule; null while its config loads. */
  deepAnalysisSchedule: DeepAnalysisSchedule | null;
  onDeepAnalysisScheduleChange: (next: DeepAnalysisSchedule) => void;
  largeModelConfigured: boolean;
  fastModelConfigured: boolean;
  /** Opens Settings → AI Models, optionally at a row (fix-it links). */
  onOpenAIModels: (focus?: string) => void;

  // ── Global-scope: AI Models page ───────────────────────────────────────
  // Autosave — role changes go through useLLMConfig's debounced save;
  // provider CRUD persists immediately.
  aiModels: AIModelsPageProps;

  // ── Project-scope: Danger Zone page (Task 17) ─────────────────────
  // One-shot destructive actions — no dirty/save. Each button opens the
  // shared ConfirmDialog with a typed-confirm gate for Rebuild Pipeline
  // (Phase 114 UX preserved verbatim from the drawer).
  //
  // Phase 117b: collapsed four rows (Rebuild / Reset All / Reset
  // Enrichment / Reset Finalize) into two scoped action rows. The host
  // routes scope to the appropriate destroy/rebuild handler.
  pipelineRunning: boolean;
  onRebuildScoped: (scope: 'all' | 'sync' | 'enrichment') => void;
  onResetScoped: (scope: 'all' | 'enrichment' | 'finalize' | 'code-index') => void;

  // ── Global-scope: Appearance page (Phase 150 Plan B) ──────────────
  // Autosave — App.tsx handleUiModeChange persists via localStorage + global config.
  uiMode: AppearanceMode;
  onModeChange: (mode: AppearanceMode) => void;
  systemPrefersDark?: boolean;

  // ── Global-scope: Chunking & Embeddings page (Task 19) ────────────
  // Autosave — onGlobalAdvancedChange persists immediately via App.tsx.
  // Shared state: this same object will power Pipeline Defaults (Task 20).
  globalAdvanced: AdvancedConfig;
  onGlobalAdvancedChange: (patch: Partial<AdvancedConfig>) => void;

  // ── Global-scope: Pipeline Defaults page (Task 20) ────────────────
  // Autosave — shares globalAdvanced/onGlobalAdvancedChange with Chunking &
  // Embeddings (Task 19). maxActiveProjects persists via handleMaxActiveProjectsChange.
  maxActiveProjects: number | 'infinite';
  onMaxActiveProjectsChange: (value: number | 'infinite') => void;

  // ── Global-scope: License page (Task 21) ──────────────────────────
  // Activation/deactivation are explicit button actions with their own
  // loading state. devTierOverride is read-only here — the control lives
  // in Developer Diagnostics (Task 23).
  licenseStatus: LicenseStatus | null;
  licenseKeyInput: string;
  onLicenseKeyInputChange: (value: string) => void;
  onActivateLicense: () => void | Promise<void>;
  onDeactivateLicense: () => void | Promise<void>;
  licenseLoading: boolean;
  licenseError: string | null;
  devTierOverride: LicenseTier | null;

  // ── Global-scope: Integrations page (Task 22 + Phase 150 Plan B) ──
  // onOpenAiGateway closes the overlay (drops ?settings= from URL) and
  // dispatches 'prep:open-ai-gateway' which App.tsx routes to the
  // Right Auxiliary Pane AI & Budget tab.
  onOpenAiGateway: () => void;
  resolveMcpConfig?: (
    ideId: string,
  ) => Promise<{ file: string; path_hint?: string; config: object } | null>;
  mcpStatus?: MCPStatusData | null;
  onMCPInstall?: () => Promise<MCPInstallResult>;
  onMCPUninstall?: () => Promise<void>;
  onMCPRefresh?: () => void;

  // ── Developer-scope: Debug Toggles / Diagnostics / Selective Reset (Task 23)
  // Dev-gated via devGate.filterPagesForBuild — the nav hides these in
  // production builds, and the overlay redirects away defensively.
  globalConfig: {
    developer_debug_mode?: boolean;
    exploratory_testing_mode?: boolean;
    developer_show_dev_panels?: boolean;
  };
  onGlobalConfigChange: (patch: Partial<{
    developer_debug_mode?: boolean;
    exploratory_testing_mode?: boolean;
    developer_show_dev_panels?: boolean;
  }>) => void;
  onDevTierOverrideChange: (tier: LicenseTier | null) => void;
  devRoleOverride: UserRole | null;
  onDevRoleOverrideChange: (role: UserRole | null) => void;
  onDestroyAtlas: () => void;
  onDestroyGroupReasoning: () => void;
  onDestroyDeepEnrichment: () => void;
}

/** What the project pages show until the selected project's config loads. */
function ProjectSettingsLoading({ host }: { host: PageHostProps }) {
  if (!host.projectConfigLoadFailed) return <>{'Loading this project\u2019s settings\u2026'}</>;
  return (
    <div className="flex items-center gap-3">
      <span>{'Couldn\u2019t load this project\u2019s settings.'}</span>
      <Button variant="outline" size="sm" onClick={host.onRetryProjectConfig}>
        Retry
      </Button>
    </div>
  );
}

export function renderSettingsPage(id: SettingsPageId, host: PageHostProps) {
  switch (id) {
    case 'sources':
      return host.projectConfigTyped ? (
        <SourcesPage
          projectName={host.projectName}
          config={host.projectConfigTyped}
          saving={host.projectSaving}
          onChange={host.onProjectChange}
          onDetectStack={host.onDetectStack}
        />
      ) : (
        <SettingsPage title="Sources & Scope" scope="project">
          <div className="text-sm text-text-muted">
            {host.activeProjectId
              ? <ProjectSettingsLoading host={host} />
              : 'Select a project to configure sources.'}
          </div>
        </SettingsPage>
      );
    case 'trace-indexing':
      return host.projectConfigTyped ? (
        <TraceIndexingPage
          projectName={host.projectName}
          config={host.projectConfigTyped}
          saving={host.projectSaving}
          onChange={host.onProjectChange}
        />
      ) : (
        <SettingsPage title="Trace & Indexing" scope="project">
          <div className="text-sm text-text-muted">
            {host.activeProjectId
              ? <ProjectSettingsLoading host={host} />
              : 'Select a project to configure trace settings.'}
          </div>
        </SettingsPage>
      );
    case 'deep-analysis':
      return host.deepAnalysisSchedule ? (
        <DeepAnalysisPage
          projectName={host.projectName}
          schedule={host.deepAnalysisSchedule}
          onScheduleChange={host.onDeepAnalysisScheduleChange}
          largeModelConfigured={host.largeModelConfigured}
          fastModelConfigured={host.fastModelConfigured}
          onOpenModels={() => host.onOpenAIModels(host.fastModelConfigured ? 'large_model' : 'small_model')}
        />
      ) : (
        <SettingsPage title="Deep Analysis" scope="project">
          <div className="text-sm text-text-muted">
            <ProjectSettingsLoading host={host} />
          </div>
        </SettingsPage>
      );
    case 'danger-zone':
      return (
        <DangerZonePage
          projectName={host.projectName}
          projectId={host.activeProjectId}
          pipelineRunning={host.pipelineRunning}
          onRebuildScoped={host.onRebuildScoped}
          onResetScoped={host.onResetScoped}
        />
      );
    case 'ai-models':
      return <AIModelsPage {...host.aiModels} />;
    case 'appearance':
      return (
        <AppearancePage
          uiMode={host.uiMode}
          onModeChange={host.onModeChange}
          systemPrefersDark={host.systemPrefersDark}
        />
      );
    case 'chunking-embeddings':
      return (
        <ChunkingEmbeddingsPage
          config={host.globalAdvanced}
          onChange={host.onGlobalAdvancedChange}
        />
      );
    case 'pipeline-defaults':
      return (
        <PipelineDefaultsPage
          maxActiveProjects={host.maxActiveProjects}
          onMaxActiveProjectsChange={host.onMaxActiveProjectsChange}
          config={host.globalAdvanced}
          onChange={host.onGlobalAdvancedChange}
        />
      );
    case 'license':
      return (
        <LicensePage
          licenseStatus={host.licenseStatus}
          licenseKeyInput={host.licenseKeyInput}
          onLicenseKeyInputChange={host.onLicenseKeyInputChange}
          onActivateLicense={host.onActivateLicense}
          onDeactivateLicense={host.onDeactivateLicense}
          licenseLoading={host.licenseLoading}
          licenseError={host.licenseError}
          devTierOverride={host.devTierOverride}
        />
      );
    case 'integrations':
      return (
        <IntegrationsPage
          onOpenAiGateway={host.onOpenAiGateway}
          resolveMcpConfig={host.resolveMcpConfig}
          mcpStatus={host.mcpStatus}
          onMCPInstall={host.onMCPInstall}
          onMCPUninstall={host.onMCPUninstall}
          onMCPRefresh={host.onMCPRefresh}
        />
      );
    case 'developer-debug':
      return (
        <DevTogglesPage
          globalConfig={host.globalConfig}
          onGlobalConfigChange={host.onGlobalConfigChange}
          devTierOverride={host.devTierOverride}
          onDevTierOverrideChange={host.onDevTierOverrideChange}
          devRoleOverride={host.devRoleOverride}
          onDevRoleOverrideChange={host.onDevRoleOverrideChange}
        />
      );
    case 'developer-diagnostics':
      return (
        <DiagnosticsPage
          licenseStatus={host.licenseStatus}
          devTierOverride={host.devTierOverride}
        />
      );
    case 'developer-reset':
      return (
        <SelectiveResetPage
          projectName={host.projectName}
          projectId={host.activeProjectId}
          onDestroyAtlas={host.onDestroyAtlas}
          onDestroyGroupReasoning={host.onDestroyGroupReasoning}
          onDestroyDeepEnrichment={host.onDestroyDeepEnrichment}
        />
      );
  }
}
