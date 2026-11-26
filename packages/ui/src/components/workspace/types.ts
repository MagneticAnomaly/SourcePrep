import type { ReactNode } from 'react';
import type { PipelineHeadline } from '../trace/stageResolver';
import type { ArcheologyStatus, PipelineMode, PriorityLevel, SyncStatus } from '../../types';

/** Top-level focused workspace views (Miller's <=4 rule). */
export type WorkspaceSection = 'overview' | 'explore' | 'health' | 'scope';

/** Sub-views inside Explore. */
export type ExploreSubTab = 'search' | 'impact' | 'atlas' | 'architecture' | 'blueprints';

/** Sub-views inside Health. */
export type HealthSubTab = 'audit' | 'opportunities' | 'concepts';

/** Contextual tabs inside the Right Auxiliary Pane. */
export type RightAuxTab = 'pipeline' | 'logs' | 'ai' | 'inspector' | 'connect';

/** Priority levels for the unified in-flow BannerStack (highest priority first). */
export type BannerKind = 'daemon_lost' | 'stale_daemon' | 'update' | 'project_limit';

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
  untracedCount: number;
  coveragePct?: number | null;
  tracedFiles?: number;
  totalFiles?: number;
  totalChunks?: number;
  graphNodes?: number;
  graphEdges?: number;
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
  served: boolean;
  autoRun: boolean;
  priority: PriorityLevel;
  pipelineMode: PipelineMode;
  isLocked?: boolean;
  isPro?: boolean;
}
