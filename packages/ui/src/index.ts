// SourcePrep UI - Shared Component Library
// This package provides the design system foundation for SourcePrep app and website

// Utilities
export { cn } from './lib/utils';
export { getTaskTokenEstimate, estimateTaskTokens, getTaskTokenDescription, getTaskTokenVolume } from './lib/token-estimates';
export type { TaskTokenEstimate, TokenVolume } from './lib/token-estimates';
export {
  RECOMMENDED_MODELS,
  STACK_PRESETS,
  applyStackPreset,
  findRecommended,
  modelInList,
} from './lib/llm-presets';
export type { StackPresetId, StackPresetResult } from './lib/llm-presets';

// Types
export type { 
  StatusState, 
  SearchResult, 
  CodeChunk, 
  ProjectSummary, 
  ProjectConfig,
  ActivityStatus,
  PriorityLevel,
  PipelineMode,
  ProjectAdvancedConfig,
  AdvancedConfig,
  ProjectMode,
  LLMConfig,
  AssignmentMode,
  LLMAssignmentBlock,
  SavedEndpoint, 
  EndpointTestResult,
  ModelReadinessStatus,
  ModelStatusResult,
  ProjectStatus,
  WatchStatus,
  WatchState,
  ApiError,
  TraceCoverageFile,
  TraceCoverageSummary,
  TraceCoverage,
  LicenseTier,
  UserRole,
  LicenseInfo,
  LicenseStatus,
  FeatureAvailability,
  AdminPolicy,
  ProviderPolicy,
  ModelPolicy,
  DataPolicy,
  SyncPolicy,
  NetworkPolicy,
  BudgetPolicy,
  TaskProgress,
  LogEntry,
  EvidenceTier,
  DeepEnrichmentConfig,
  DeepEnrichmentRunStatus,
  DeepAnalysisScheduleConfig,
  DeepAnalysisRunStatus,
  TraceAugmentation,
  InferredEdgesStatus,
  AugmentationStatus,
  EpistemicStatus,
  ModuleStatus,
  DeepeningStatus,
  LLMSlotStatus,
  LLMBlockStatus,
  LLMSlotsStatus,
  RunningTask,
  SwarmPhaseBucket,
  SwarmPhasesBreakdown,
  GraphEngineStatus,
  GraphEngineConfig,
  KnowledgeEmbeddingStatus,
  AtlasStatus,
  AtlasSegmentStatus,
  RoleVectorPayload,
  RoleOverride,
  StageProvenance,
  PipelineProvenance,
  PipelineStatus,
  PipelineGroupRun,
  PipelineGroupRuns,
  PipelineLastRun,
  PipelineLastRuns,
  ArcheologyStatus,
  ArcheologyClusterStatus,
  ArcheologyPreflight,
  ArcheologyAuthorizeArgs,
  ArcheologySnapshot,
  CrashedPipelineRun,
  RulesStatus,
  ConceptsStatus,
  AuditPipelineStatus,
  AntibodiesStatus,
  AgentStatus,
  AgentGateStatus,
  ScopeStatus,
  SyncStatus,
  ServerStatus,
  ServerMode,
  TeamConfig,
  TeamConfigStatus as TeamConfigStatusType,
  // per-stage restore
  StageBackupKind,
  StageBackup,
  StageBackupsResponse,
  StageRestoreResponse,
  // scoped rebuild
  RebuildScope,
  // Phase 120 — named scopes
  ScopeRecord,
  ScopeSummary,
  ScopesListResponse,
  // Used by docs-site demos.tsx + AdvancedLLMSettings component
  ModelSlotType,
  AdvancedLLMSettings as AdvancedLLMSettingsValue,
  PipelinePauseResult,
  PipelineResumeResult,
} from './types';

// Components - Status
export { StatusBadge, StatusCard, BuildProgress, ProgressIndicator } from './components/status';
export type { StatusBadgeProps, StatusCardProps, BuildProgressProps, ProgressIndicatorProps } from './components/status';

// Components - Console
export {
  LogConsole, AnimatedCLI, TerminalFrame, AnimatedIDE, AnimatedDesktop,
  // Claude Desktop UX/Prototyper & Engineering Demo Library
  CLAUDE_DEMO_LIBRARY, UX_PROTOTYPER_DEMOS, ENGINEER_DEMOS, claudeDesktopFeaturedDemos,
  uxInviteButtonSilentClickDemo, uxBillingDrawerPrototypeDemo, uxOnboardingStepMergeDemo,
  uxEmptyStateCtaAuditDemo, uxSaveSpinnerClassicDemo,
  engTransitiveImpactGuardrailDemo, engStaleObservationClueDemo,
  engDiGatewayMismatchDemo, engPrePrHubAuditDemo,
  // The canonical Claude Desktop demo — one typical interaction
  claudeDesktopDemo, claudeCodeDemo,
  // Sequence arrays (cycle through multiple demos)
  prepDemos, prepSearchDemos, prepImpactDemos, prepAuditDemos, prepObserveDemos, prepConceptsDemos, ideDemos,
  // Single-script aliases (first pick of each sequence)
  prepOverviewDemo, prepSearchDemo, prepImpactDemo, prepAuditDemo, prepObserveDemo, prepConceptsDemo, ideDemoScript,
  // Named individual scripts — for docs pages that want a specific scenario
  prepRateLimitingDemo, prepTldrOverviewDemo, prepBuildWebhookDemo,
  searchRetryReuseDemo, searchMaxConnectionsDemo, searchBuildWorkerDemo,
  impactDeleteUnusedDemo, impactExtractServiceDemo, impactAsyncMigrationDemo,
  auditPrSanityCheckDemo, auditSecurityScanDemo, auditTightenTypesDemo,
  observeCachingRecallDemo, observeInvestigationRecallDemo, observeSaveOwnershipDemo,
  conceptsTransactionRuleDemo, conceptsQueuePitfallsDemo, conceptsBuildRefundDemo,
  ideDoubleSubmitFixDemo, ideLoadingSkeletonDemo, ideAddCsvExportDemo,
} from './components/console';
export type {
  LogConsoleProps, AnimatedCLIProps, TerminalFrameProps, AnimatedIDEProps, AnimatedDesktopProps,
  CliEvent, CliScript, TerminalTheme,
  ClaudeDemoEntry, ClaudeDemoPersona,
} from './components/console';

// Components - Navigation
export { Sidebar, ProjectList, ProjectTabs, AppShell, SidebarAIGateway, SidebarPipelineQueue, ProjectRowIndicators, ProjectOperationsPanel, PROJECT_OPERATIONS_PANEL_ID, ProjectOperationsSections } from './components/navigation';
export type { SidebarProps, ProjectListProps, ProjectTabsProps, ProjectTab, AppShellProps, SidebarAIGatewayProps, SidebarPipelineQueueProps, QueueItem, ProjectRowIndicatorsProps, ProjectOperationsPanelProps, ProjectOperationsSectionsProps } from './components/navigation';

// Components - Search
export { SearchInput, SearchResultRow, ChunkViewer, SearchPanel, ContextOptionsPanel, SearchResultsList, ChunkPreview, ContextOutput } from './components/search';
export type { SearchInputProps, SearchResultRowProps, ChunkViewerProps, SearchPanelProps, ContextOptionsPanelProps, SearchResultsListProps, ChunkPreviewProps, ContextOutputProps, ContextMeta } from './components/search';

// Components - Context
export { CopyButton, CitationBlock, ContextViewer } from './components/context';
export type { CopyButtonProps, CitationBlockProps, ContextViewerProps, ContextChunk } from './components/context';

// Components - Patterns (shared states)
export { EmptyState, LoadingState, ErrorState } from './components/patterns';
export type { EmptyStateProps, LoadingStateProps, ErrorStateProps } from './components/patterns';

// Components - Dashboard
export { IndexStatusCard, IndexStatsDisplay, LLMStatusWidget, UsageGuidePanel, BuildCard, McpSnippetCard } from './components/dashboard';
export type { IndexStatusCardProps, IndexStats, IndexStatsProps, StatItem, LLMStatusWidgetProps, LLMServiceStatus, UsageGuidePanelProps, BuildCardProps, McpSnippetCardProps } from './components/dashboard';

// Components - LLM
export { ModelCard, EndpointManager, AIModelsSettings, DeepAnalysisSettings, AdvancedLLMSettings } from './components/llm';
export type { DeepAnalysisSchedule, DeepAnalysisStatus } from './components/llm';
export { AIModelsPanel, AIModelsSummary, AI_MODELS_ANCHOR } from './components/llm/models';
export type { AIModelsPanelProps, AIModelsSummaryProps, AIModelsFocus } from './components/llm/models';
export { PlanDropdown } from './components/llm/PlanDropdown';
export type { PlanDropdownProps, PlanLimitsTable, PlanLimitProvider, PlanLimitTier } from './components/llm/PlanDropdown';
export { resolveProviderProfile, isLocalHost, endpointHost } from './components/llm/providerProfile';
export type { CapacityModel, ProviderProfile, ProviderTable } from './components/llm/providerProfile';

// Components - Primitives
export { Button } from './components/primitives/Button';
export { ConfirmDialog } from './components/primitives/ConfirmDialog';
export type { ConfirmDialogProps } from './components/primitives/ConfirmDialog';
export { Select } from './components/primitives/Select';
export type { SelectProps, SelectOption } from './components/primitives/Select';
export { PathInput } from './components/primitives/PathInput';
export type { PathInputProps, PathPickerMode, NativeFolderPicker } from './components/primitives/PathInput';
export { FolderBrowser } from './components/primitives/FolderBrowser';
export type { FolderBrowserProps, FolderLister } from './components/primitives/FolderBrowser';
export type { FolderListing, FolderEntry, FolderCrumb, FolderPlace, NativeFolderPickOptions, NativeFolderPickResult } from './types';
export { Toggle } from './components/primitives/Toggle';
export type { ToggleProps } from './components/primitives/Toggle';
export { SlidingSwitch2, SlidingSwitch3 } from './components/primitives/SlidingSwitch';
export { SettingsSection } from './components/primitives/SettingsSection';
export type { SettingsSectionProps } from './components/primitives/SettingsSection';
export { SettingsRow } from './components/primitives/SettingsRow';
export type { SettingsRowProps } from './components/primitives/SettingsRow';
export { TagListEditor } from './components/primitives/TagListEditor';
export type { TagListEditorProps } from './components/primitives/TagListEditor';
export { BudgetPill } from './components/primitives/BudgetPill';
export type { BudgetPillProps } from './components/primitives/BudgetPill';
export { BudgetPreview } from './components/primitives/BudgetPreview';
export type { BudgetPreviewProps } from './components/primitives/BudgetPreview';
export { AdminSection } from './components/primitives/AdminSection';
export type { AdminSectionProps } from './components/primitives/AdminSection';
export { PanelLoading } from './components/primitives/PanelLoading';
export { InfoTooltip } from './components/primitives/InfoTooltip';
export type { InfoTooltipProps } from './components/primitives/InfoTooltip';
export { ToastProvider, useToast } from './components/primitives/Toast';
export type { ToastInput, ToastVariant } from './components/primitives/Toast';

// Components - Settings primitives (v2)
export * from './components/settings';

// Hooks - Enterprise (EA-C4)
export { useAdminPolicy } from './hooks/useAdminPolicy';

// Hooks - Named Scopes (Phase 120)
export { useScopes } from './hooks/useScopes';
export type { ScopesApi } from './hooks/useScopes';

// Components - Project
export { FolderTree, sampleFileTree, ProjectSettingsPanel, FolderTreePanel, PinnedTextFilesPanel, AddProjectModal, FilePreviewPane, FileExplorerDetail, CodeViewer, GitignoreHygieneModal, InitExcludeReviewModal } from './components/project';
export type { FolderTreeProps, TreeNode, FileStatus, ProjectSettingsPanelProps, FolderTreePanelProps, PinnedTextFilesPanelProps, PinnedTextFile, AddProjectModalProps, FilePreviewPaneProps, FileExplorerDetailProps, CodeViewerProps, GitignoreHygieneModalProps, GitignoreGap, InitExcludeReviewModalProps, VendorCandidateView } from './components/project';

// Components - Agent Operations (Phase 67 / Unified Surfaces)
export { AgentOpsPanel, MCPConnectionCard, PushSettings } from './components/agents';
export type { AgentOpsPanelProps, AgentOpsData, EngineStatus, MCPConnectionCardProps, MCPStatusData, MCPRuntimeStatus, MCPInstallResult, PushSettingsData, PushSettingsProps } from './components/agents';

// Components - Watch (Phase 03)
export { WatchStatusIndicator, WatchControlPanel } from './components/watch';
export type { WatchStatusIndicatorProps, WatchControlPanelProps } from './components/watch';

// Components - Trace (Phase 04)
export { TraceStatusCard, TraceExplorer, TraceCoveragePanel, GraphEnrichmentPipeline, GraphStructurePanel, AtlasLensPanel, StatusStrip, SubAtlasTree, RoleLens, BudgetBar, BudgetSlider, PinnedConceptsList, RecoverStagePanel, formatBackupLabel, BarrierIndicator, isBarrierStale, barrierGuidance, TraceGraph, TraceGraphMini, NodeDetailPanel, SymbolSearchInput } from './components/trace';
export type { TraceStatusCardProps, TraceExplorerProps, TraceCoveragePanelProps, GraphEnrichmentPipelineProps, TraceStageInfo, EnrichmentStageId, GraphStructurePanelProps, AtlasLensPanelProps, StatusStripProps, SubAtlasTreeProps, RoleLensProps, BudgetBarProps, BudgetSliderProps, PinnedConceptsListProps, RecoverStagePanelProps, BarrierIndicatorProps, TraceGraphProps, NodeDetailPanelProps, SymbolSearchInputProps } from './components/trace';
// TraceGraph component uses a lighter node shape (id, name, kind, inDegree, outDegree)
// than the canonical API TraceNode (file_path, span, metadata, language). Re-export
// the graph-render shape under TraceGraphNode/TraceGraphEdge to avoid name clashes;
// the canonical TraceNode/TraceEdge are bulk-exported from ./types above.
export type { TraceNode as TraceGraphNode, TraceEdge as TraceGraphEdge } from './components/trace';
export type { TraceNode, TraceEdge } from './types';
export type { BarrierStatus } from './types';

// Components - Pipeline (unified stage controls)
export { StageRegenerateButton } from './components/pipeline';
export type { StageRegenerateButtonProps } from './components/pipeline';

// Components - Pipeline health badge
export { HealthBadge, computeHealthSummary } from './components/pipeline/HealthBadge';
export type { HealthBadgeProps, HealthSummary } from './components/pipeline/HealthBadge';
export type { PipelineHealth, StageHealth } from './types';

// Components - Layout (Modular Dashboard - Phase 15)
export { PanelChrome, DashboardGrid, PanelPicker, ModularDashboard, useLayoutPersistence } from './components/layout';
export type { PanelChromeProps, DashboardGridProps, PanelPickerProps, ModularDashboardProps, PanelContentMap, DashboardLayoutApi } from './components/layout';

// Components - Marketing & Site (Phase 12)
export { MarketingHero, FeatureBlocks, prepFeatures, marketingFeatures, TechStackMatrix, techStackComponents, CompetitorMatrix, DetailPageLayout } from './components/marketing';
export type { MarketingHeroProps, FeatureBlocksProps, Feature, TechStackMatrixProps, StackComponent, CompetitorMatrixProps, DetailPageLayoutProps, DetailPageSection } from './components/marketing';
export { SiteHeader, SiteFooter, XIcon, buildSiteHeaderConfig, buildFooterSections } from './components/site';
export type { SiteHeaderProps, SiteHeaderSubsite, SiteFooterProps, NavLink, PrepSiteId, BuildSiteHeaderOptions, FooterSection, FooterLink } from './components/site';

// Components - Docs (Phase 12)
export { DocsLayout, DocsSidebarNav, TableOfContents } from './components/docs';
export type { DocsLayoutProps, DocsSidebarNavProps, DocNode, TableOfContentsProps, TocItem } from './components/docs';

// Components - Team (License & Server Mode)
export {
  ServerModeIndicator,
  TeamConfigStatus,
  EmbeddedModeIndicator,
  LicenseStatusCard,
  TeamSyncIndicator,
} from './components/team';

export type {
  ServerModeIndicatorProps,
  TeamConfigStatusProps,
  EmbeddedModeIndicatorProps,
  LicenseStatusCardProps,
  TeamSyncIndicatorProps,
} from './components/team';

// Components - Audit (Phase 43)
export { AuditPanel } from './components/audit';
export type { AuditPanelProps } from './components/audit';
export type { AuditConfig, AuditFinding, AuditStatus, AuditReport, AuditSeverity, AuditCategory } from './types';

// Components - Spaghetti Finder (Phase 52)
export { SpaghettiFinderPanel } from './components/audit';
export type { SpaghettiFinderPanelProps } from './components/audit';
export type { SpaghettiFileScore, SpaghettiResult, SpaghettiTab } from './types';
export type { SchedulerStatus, SchedulerNodeStatus, ComputeNode, ComputeHardwareProfile } from './types';

// Components - Health Scanner (Phase 57B consolidated)
export { HealthScannerPanel } from './components/audit';
export type { HealthScannerPanelProps } from './components/audit';
export { OpportunitiesPanel } from './components/audit';
export type { OpportunitiesPanelProps, AgentStatusData } from './components/audit';

// Components - Goalposts (Phase 57)
export { GoalpostsPanel } from './components/goalposts';
export type { GoalpostsPanelProps } from './components/goalposts';
export type { GoalpostCategory, GoalpostState, GoalpostTask, GoalpostProposal, GoalpostQuestion, GoalpostsResponse } from './types';

// Components - Advisor (Phase 57B consolidated)
export { AdvisorPanel } from './components/goalposts';
export type { AdvisorPanelProps } from './components/goalposts';

// Components - Roadmap (Phase 59)
export { RoadmapPanel } from './components/goalposts';
export type { RoadmapPanelProps } from './components/goalposts';
export { RoadmapTimeline } from './components/goalposts';
export type { RoadmapTimelineProps } from './components/goalposts';
export type { RoadmapTier, RoadmapNodeSource, RoadmapNodeState, RoadmapTask, RoadmapNode, RoadmapNorthStar, RoadmapResponse, GitHubSyncState, GitHubStatus, VelocitySnapshot, BurndownPoint, VelocityResponse, SprintSuggestion, PushGitHubResult, WebhookResult } from './types';

// Types - Architecture Diagram (Phase 71)
export type {
  ArchModule, ArchFile, ArchEdge, ArchStats, ArchGraphResponse,
  ArchSummaryResponse, ArchNoteType, ArchNote, ArchNoteCreate,
  ArchNoteUpdate, ArchNodePosition, ArchLayerLayout, ArchState,
  ArchBreadcrumb, ModuleNodeData, FileNodeData, ExternalRefNodeData,
  AnnotationNodeData, ACRStatus, ACR, ACRCreate,
  IssuePriority, IssueStatus, LinkedIssue, LinkIssueRequest,
  EntryPointNodeData,
} from './types/architecture';

// Components - Architecture Diagram (Phase 71)
export { ArchitectureDiagramPanel, ArchitectureDiagramDetail } from './components/architecture';
export type { ArchitectureDiagramPanelProps, ArchitectureDiagramDetailProps } from './components/architecture';

// Components - Concepts (Phase 74)
export { ConceptsPanel, ConceptsDetail } from './components/concepts';
export type { ConceptsPanelProps, ConceptsDetailProps, ConceptItem, ConceptQuestionItem, ConceptStats } from './components/concepts';

// Components - Archeology (Plan 2026-09-08)
export { ArcheologyFreezeBadge } from './components/archeology';
export type { ArcheologyFreezeBadgeProps } from './components/archeology';
export { ArcheologyPreflightModal } from './components/archeology';
export type { ArcheologyPreflightModalProps } from './components/archeology';
export { ArcheologyWaves } from './components/archeology';
export type { ArcheologyWavesProps } from './components/archeology';
export { SubsystemBlueprintsPanel, VerdictChip } from './components/archeology';
export type { SubsystemBlueprintsPanelProps } from './components/archeology';

// Components - Enterprise (Phase 06)
export { EnterpriseAdminPanel } from './components/enterprise';
export type { EnterpriseAdminPanelProps, SecurityHealthResult, TokenUsageSummary, SyncFleetEntry, UsageData } from './components/enterprise';

// Components - Viz
export { ActivityHeatmap, generateSampleActivityData, IndexHealthPanel, TokenBudgetPanel } from './components/viz';
export type { ActivityHeatmapProps, ActivityHeatmapData, ActivityDay, IndexHealthPanelProps, IndexHealthData, DeepHealthData, TokenBudgetPanelProps, TokenBudgetData } from './components/viz';

// Layout Types (Phase 15)
export type { 
  PanelConfig, 
  DashboardLayout, 
  PanelCategory, 
  PanelDefinition, 
  PanelProps, 
  GridLayoutItem 
} from './types/layout';
export { DEFAULT_LAYOUT, LAYOUT_STORAGE_KEY, BASE_COLS, toGridLayout, fromGridLayout, reflowLayout, computeGridCols, adjustLayoutForColChange } from './types/layout';

// Panel Registry (Phase 15)
export { PANEL_REGISTRY, getPanelDefinition, getPanelsByCategory } from './config/panelRegistry';

// MCP setup registry — single source of truth for integration JSON
export {
  MCP_TOOLS,
  MCP_CLI_TOOLS,
  MCP_IDE_TOOLS,
  getMcpTool,
  mcpConfigAsString,
} from './config/mcpSetup';
export type { McpToolConfig, McpCategory } from './config/mcpSetup';
export {
  MCP_TOOL_LIST,
  MCP_PRIMARY_TOOLS,
  MCP_SECONDARY_TOOLS,
  MCP_TOOL_CATEGORY_LABELS,
  getMcpToolEntry,
} from './config/mcpTools';
export type { McpToolEntry, McpToolCategory } from './config/mcpTools';

// Hooks
export { useEventStream } from './hooks/useEventStream';

// API (typed client + Storybook mocking helpers)
export * from './api';
export { SyncStatusCard } from './components/team/SyncStatusCard';
export type { SyncStatusCardProps } from './components/team/SyncStatusCard';
export {
  SourceCard,
  SourceSpotlight,
  ResearchHero,
  SourceFilterChips,
  ResearchAppendix,
  ResearchSection,
} from './components/marketing/research';
export type {
  SourceCardProps,
  SourceSpotlightProps,
  ResearchHeroProps,
  SourceFilterChipsProps,
  FilterValue,
  ResearchAppendixProps,
  ResearchSectionProps,
} from './components/marketing/research';
export { RESEARCH_SOURCES, validateResearchSources } from './data/researchSources';
export type { ResearchSource, SourceType, ProblemArea } from './data/researchSources';

// Concurrency Health (Phase 119 Task 15) — weather-report panel for AIMD state
export { ConcurrencyHealth } from './components/concurrency/ConcurrencyHealth';
export type {
  ConcurrencyHealthProps,
  ConcurrencyEvent,
  ConcurrencyNode,
  ConcurrencyState,
} from './components/concurrency/ConcurrencyHealth';

// Capacity Health (Phase 119 Phase C) — per-endpoint capacity weather report
// (plan tier + soft cap + live AIMD limit + saturation hint + last probe).
export { CapacityHealth } from './components/concurrency/CapacityHealth';
export type {
  CapacityHealthProps,
  CapacityEndpoint,
  SaturationSnapshot,
} from './components/concurrency/CapacityHealth';

// Probe button (Phase 119 Phase C) — empirical capacity probe per endpoint.
export { ProbeButton } from './components/llm/ProbeButton';
export type {
  ProbeButtonProps,
  ProbeResult,
  ProbeButtonState,
} from './components/llm/ProbeButton';

// Concurrency reset (Phase 119 Task 16) — developer-mode reset for the
// discovered ceiling lock. Lives in Settings → Diagnostics.
export { ConcurrencyResetPanel } from './components/concurrency/ConcurrencyResetPanel';
export type { ConcurrencyResetPanelProps } from './components/concurrency/ConcurrencyResetPanel';

// Swarm activity (Phase 119) — per-role coordinator/worker/synthesizer
// breakdown for currently-running swarms. Lives in Settings → Diagnostics.
export { SwarmActivityPanel, SwarmRoleRows } from './components/concurrency/SwarmActivityPanel';
export type { SwarmActivityPanelProps } from './components/concurrency/SwarmActivityPanel';

// Recent swarm logs (Phase 119 verbose-logging) — developer popover
// browser for the per-swarm-execution JSONL event logs written by
// SwarmEventLogger. Replaces the static path footer in the AI Gateway
// dev popover with a dynamic, expandable list.
export { RecentSwarmLogs, parseSwarmLogName } from './components/concurrency/RecentSwarmLogs';
export type {
  RecentSwarmLogsProps,
  SwarmLogFile,
  SwarmLogEvent,
} from './components/concurrency/RecentSwarmLogs';

// Phase 150 single-source pipeline headline selector
export { pipelineHeadline, groupRunViewsFrom, resolveStageState } from './components/trace/stageResolver';
export type {
  PipelineHeadline,
  PipelineHeadlineState,
  PipelineHeadlineInput,
  PipelineIncidentAnchor,
  GroupKey,
  GroupRunView,
  GroupRunViews,
} from './components/trace/stageResolver';

// Phase 150 Plan B — Antigravity / Claude 3-Zone Workspace Design System
export {
  BannerStack,
  RightAuxPane,
  ProjectHeader,
  WorkspaceShell,
  OverviewCanvas,
  UnifiedSearchView,
  UnifiedScopeView,
  PipelineQueueView,
  RagFileTreeView,
  ProjectRowOverflowMenu,
  PipelineDock,
} from './components/workspace';
export type {
  BannerStackProps,
  RightAuxPaneProps,
  RightAuxTabDef,
  ProjectHeaderProps,
  WorkspaceShellProps,
  WorkspaceAIGatewayPill,
  OverviewCanvasProps,
  UnifiedSearchViewProps,
  UnifiedScopeViewProps,
  PipelineQueueViewProps,
  RagFileTreeViewProps,
  ProjectRowOverflowMenuProps,
  PipelineDockProps,
  PipelineDockGroupSummary,
  WorkspaceSection,
  WorkspaceColorModePreference,
  WorkspaceNavBadge,
  ExploreSubTab,
  HealthSubTab,
  RightAuxTab,
  BannerKind,
  WorkspaceBanner,
  AgentRecentCall,
  AgentActivityAlert,
  AgentActivityData,
  OverviewFreshnessSummary,
  WorkspaceSubTabItem,
  ProjectHeaderMetadata,
} from './components/workspace';
