/**
 * SourcePrep UI Components
 * 
 * Foundational wireframe components for the SourcePrep dashboard.
 * These are structural components - styling will be applied after
 * visual direction is finalized (Phase 13).
 */

// Status Components (Phase 01-02)
export { StatusBadge } from './status/StatusBadge';
export { StatusCard } from './status/StatusCard';
export { BuildProgress } from './status/BuildProgress';

// Navigation Components (Phase 01-02)
export { Sidebar } from './navigation/Sidebar';
export { ProjectList } from './navigation/ProjectList';
export { ProjectTabs } from './navigation/ProjectTabs';
export { AppShell } from './navigation/AppShell';

// Search Components (Phase 01-02)
export { SearchInput } from './search/SearchInput';
export { SearchResultRow } from './search/SearchResultRow';
export { ChunkViewer } from './search/ChunkViewer';

// Context Components (Phase 01-02)
export { ContextViewer } from './context/ContextViewer';
export { CitationBlock } from './context/CitationBlock';
export { CopyButton } from './context/CopyButton';

// Pattern Components - Shared States (Phase 01-02)
export { EmptyState } from './patterns/EmptyState';
export { LoadingState } from './patterns/LoadingState';
export { ErrorState } from './patterns/ErrorState';

// Project Management Components (Phase 01-02)
export { AddProjectModal } from './project/AddProjectModal';
export { ProjectSettingsPanel } from './project/ProjectSettingsPanel';

// Watch/Auto-Rebuild Components (Phase 03)
export { WatchStatusIndicator } from './watch/WatchStatusIndicator';

// Code Graph Components (Phase 04)
export { TraceStatusCard } from './trace/TraceStatusCard';
export { TraceExplorer } from './trace/TraceExplorer';
export { TraceCoveragePanel } from './trace/TraceCoveragePanel';
export { SymbolSearchInput } from './trace/SymbolSearchInput';
export { SymbolResultRow } from './trace/SymbolResultRow';
export { NodeDetailPanel } from './trace/NodeDetailPanel';

// Codebase Atlas (Phase 29 + Phase 104 lens panel)
export { AtlasLensPanel } from './trace/AtlasLensPanel';

// LLM Service Components
export { LLMStatusWidget } from './dashboard/LLMStatusWidget';
export { ModelCard } from './llm/ModelCard';
export { EndpointManager } from './llm/EndpointManager';
export { AIModelsSettings } from './llm/AIModelsSettings';

// Team & Enterprise Components (Phase 06)
export { ServerModeIndicator } from './team/ServerModeIndicator';
export { TeamConfigStatus } from './team/TeamConfigStatus';
export { EmbeddedModeIndicator } from './team/EmbeddedModeIndicator';
export { LicenseStatusCard } from './team/LicenseStatusCard';
export { TeamSyncIndicator } from './team/TeamSyncIndicator';

// Marketing Components (Phase 12)
export { MarketingHero, type MarketingHeroProps } from './marketing/MarketingHero';
export { FeatureBlocks, type FeatureBlocksProps, type Feature } from './marketing/FeatureBlocks';

// Site Layout Components (Phase 12)
export {
  SiteHeader,
  buildSiteHeaderConfig,
  type SiteHeaderProps,
  type SiteHeaderSubsite,
  type NavLink,
  type PrepSiteId,
  type BuildSiteHeaderOptions,
} from './site/SiteHeader';
export { SiteFooter, buildFooterSections, type SiteFooterProps, type FooterSection, type FooterLink } from './site/SiteFooter';

// Docs Layout Components (Phase 12)
export { DocsLayout, type DocsLayoutProps } from './docs/DocsLayout';
export { DocsSidebarNav, type DocsSidebarNavProps, type DocNode } from './docs/DocsSidebarNav';
export { TableOfContents, type TableOfContentsProps, type TocItem } from './docs/TableOfContents';

// Data Visualization Components (Phase 16)
export { ActivityHeatmap, generateSampleActivityData } from './viz/ActivityHeatmap';
export type { ActivityHeatmapProps, ActivityHeatmapData, ActivityDay } from './viz/ActivityHeatmap';

// Animated CLI Components (Phase 69)
export { AnimatedCLI, TerminalFrame, prepSearchDemo, prepImpactDemo, prepOverviewDemo, prepAuditDemo, prepObserveDemo, prepConceptsDemo } from './console';
export type { AnimatedCLIProps, TerminalFrameProps, CliEvent, CliScript, TerminalTheme } from './console';
export { DetailPageLayout } from './marketing';
export type { DetailPageLayoutProps, DetailPageSection } from './marketing';

// Concurrency Health (Phase 119 Task 15) — weather-report panel for AIMD state
export { ConcurrencyHealth } from './concurrency/ConcurrencyHealth';
export type {
  ConcurrencyHealthProps,
  ConcurrencyEvent,
  ConcurrencyNode,
  ConcurrencyState,
} from './concurrency/ConcurrencyHealth';

// Capacity Health (Phase 119 Phase C) — per-endpoint capacity weather report:
// plan tier (Phase A) + soft cap + live AIMD limit + saturation hint
// (Phase B) + last probe summary (Phase C). Sibling to ConcurrencyHealth.
export { CapacityHealth } from './concurrency/CapacityHealth';
export type {
  CapacityHealthProps,
  CapacityEndpoint,
  SaturationSnapshot,
} from './concurrency/CapacityHealth';

// Concurrency reset (Phase 119 Task 16) — developer-mode reset for the
// discovered ceiling lock. Lives in AI Gateway → Pipeline Activity.
export { ConcurrencyResetPanel } from './concurrency/ConcurrencyResetPanel';
export type { ConcurrencyResetPanelProps } from './concurrency/ConcurrencyResetPanel';

// Swarm activity panel (Phase 119 verbose-logging) — lists all active
// swarms with coordinator/worker/synthesizer role breakdown.  Lives in
// the AI Gateway developer popover; used to be inlined in the sidebar.
export { SwarmActivityPanel, SwarmRoleRows } from './concurrency/SwarmActivityPanel';
export type { SwarmActivityPanelProps } from './concurrency/SwarmActivityPanel';
