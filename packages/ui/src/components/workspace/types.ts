import type { ReactNode } from 'react';
import type { PipelineHeadline } from '../trace/stageResolver';
import type { ArcheologyStatus, PipelineMode, PriorityLevel, SyncStatus } from '../../types';

/** Top-level focused workspace views (<=5 primary operational sections). */
export type WorkspaceSection = 'overview' | 'pipeline' | 'scope' | 'explore' | 'health';

/** Color mode preference exposed in Left Rail and Settings -> Appearance. */
export type WorkspaceColorModePreference = 'dark' | 'light' | 'system';

/** Optional live status badge rendered on a Left Rail navigation item. */
export interface WorkspaceNavBadge {
  count: number | string;
  tone?: 'neutral' | 'warning' | 'active' | 'error';
}

/** Sub-views inside Explore. */
export type ExploreSubTab = 'search' | 'impact' | 'atlas' | 'architecture' | 'blueprints';

/** Sub-views inside Health. */
export type HealthSubTab = 'audit' | 'opportunities' | 'concepts';

/** Contextual tabs inside the Right Auxiliary Pane. */
export type RightAuxTab = 'pipeline' | 'logs' | 'ai' | 'inspector' | 'connect';

/** Priority levels for the unified in-flow BannerStack (highest priority first). */
export type BannerKind = 'daemon_lost' | 'stale_daemon' | 'update' | 'notice';

export interface WorkspaceBanner {
  id: string;
  kind: BannerKind;
  message: string;
  severity: 'error' | 'warning' | 'info';
  /** Optional `data-testid` (e.g. `stale-daemon-banner` for Playwright smoke). */
  testId?: string;
  actionLabel?: string;
  onAction?: () => void;
  dismissible?: boolean;
  onDismiss?: () => void;
}

export interface AgentRecentCall {
  at: number;
  tool: string;
  intent?: string | null;
  empty: boolean;
  error?: string | null;
  elapsed_ms: number;
  result_chars: number;
  client: string;
  /** Server-redacted <=80-char preview; hidden until user expands a row. */
  query_preview?: string | null;
}

export interface AgentActivityAlert {
  id: 'not_served' | 'empty_search_streak' | string;
  severity: 'warning' | 'error';
  message: string;
}

export interface AgentActivityData {
  served: boolean;
  activityStatus: 'active' | 'inactive' | 'locked';
  lastCallAt?: number | null;
  lastClientDisplay?: string | null;
  calls24h: number;
  emptyRate?: number | null;
  consecutiveEmptySearches: number;
  p50LatencyMs?: number | null;
  p90LatencyMs?: number | null;
  unattributedCalls?: number;
  observationsTotal: number;
  observationsFresh: number;
  observationsStale: number;
  recentCalls: AgentRecentCall[];
  alerts: AgentActivityAlert[];
}

export interface OverviewFreshnessSummary {
  indexExists: boolean;
  traceEnabled: boolean;
  traceExists: boolean;
  stale: boolean;
  staleCount: number;
  /** Modified graph files from traceCoverage.summary.stale. */
  traceStaleCount?: number;
  /** CodeIndex stale file count from projectStatus.stale_count. */
  ragStaleCount?: number;
  /** Total pending files waiting for pipeline run (traceStaleCount + untracedCount). */
  pendingPipelineCount?: number;
  coverageLoading?: boolean;
  untracedCount: number;
  coveragePct?: number | null;
  tracedFiles?: number;
  totalFiles?: number;
  totalChunks?: number;
  graphNodes?: number;
  graphEdges?: number;
  enrichedNodes?: number;
  totalEnrichableNodes?: number;
  deepComplete?: boolean;
  pendingFilesPreview?: Array<{ path: string; kind: 'stale' | 'untraced' }>;
  includedPathsList?: string[];
  activeScopeName?: string;
  excludedCount?: number;
  lastBuildAt?: string | null;
  lastError?: string | null;
  statusUnreachable?: boolean;
}

export interface WorkspaceSubTabItem<T extends string = string> {
  id: T;
  label: string;
  badge?: number | string;
  icon?: ReactNode;
}

export interface ProjectHeaderMetadata {
  projectName: string;
  projectPath?: string;
  branch?: string | null;
  branchRestoredFrom?: string | null;
  archeology?: ArcheologyStatus;
  syncStatus?: SyncStatus;
  headline?: PipelineHeadline;
  freshness?: {
    stale: boolean;
    pendingPipelineCount: number;
    traceStaleCount: number;
    untracedCount: number;
    ragStaleCount: number;
    tracedFiles?: number;
    totalFiles?: number;
    coverageLoading?: boolean;
    indexExists: boolean;
    traceExists: boolean;
  };
  includedRagCount?: number;
  served: boolean;
  autoRun: boolean;
  priority: PriorityLevel;
  pipelineMode: PipelineMode;
  isLocked?: boolean;
}
