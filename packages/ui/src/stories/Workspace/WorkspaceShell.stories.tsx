import { useState } from 'react';
import type { Meta, StoryObj } from '@storybook/react';
import {
  WorkspaceShell,
  ProjectHeader,
  OverviewCanvas,
  RagFileTreeView,
  ProjectRowOverflowMenu,
  PipelineDock,
  type WorkspaceSection,
  type WorkspaceColorModePreference,
  type WorkspaceNavBadge,
  type RightAuxTab,
  type WorkspaceBanner,
  type AgentActivityData,
  type OverviewFreshnessSummary,
} from '../../components/workspace';
import { ProjectList } from '../../components/navigation/ProjectList';
import { McpSnippetCard } from '../../components/dashboard/McpSnippetCard';
import { sampleFileTree } from '../../components/project/FolderTree';
import { pipelineHeadline } from '../../components/trace/stageResolver';
import type { PipelineHeadline } from '../../components/trace/stageResolver';
import type { ProjectSummary } from '../../types';

const meta: Meta<typeof WorkspaceShell> = {
  title: 'Workspace/WorkspaceShell',
  component: WorkspaceShell,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
};

export default meta;
type Story = StoryObj<typeof WorkspaceShell>;

const SAMPLE_PROJECTS: ProjectSummary[] = [
  {
    id: 'p-sourceprep',
    name: 'SourcePrep',
    path: '/Volumes/4TB-BAD/HumanAI/CoDRAG',
    mode: 'standalone',
    status: 'fresh',
    activity_status: 'active',
    priority_level: 'none',
    auto_rebuild_enabled: true,
    status_known: true,
  },
  {
    id: 'p-applifier',
    name: 'applifier',
    path: '/Users/dev/repos/applifier',
    mode: 'standalone',
    status: 'building',
    activity_status: 'active',
    priority_level: 'boost',
    auto_rebuild_enabled: false,
    status_known: true,
  },
  {
    id: 'p-archived',
    name: 'legacy-monolith',
    path: '/Users/dev/archive/legacy-monolith',
    mode: 'standalone',
    status: 'stale',
    activity_status: 'locked',
    priority_level: 'none',
    status_known: true,
  },
];

const SAMPLE_FRESHNESS: OverviewFreshnessSummary = {
  indexExists: true,
  traceEnabled: true,
  traceExists: true,
  stale: false,
  staleCount: 0,
  traceStaleCount: 0,
  ragStaleCount: 0,
  pendingPipelineCount: 0,
  untracedCount: 0,
  coveragePct: 99.4,
  tracedFiles: 2397,
  totalFiles: 2397,
  totalChunks: 14280,
  graphNodes: 33631,
  graphEdges: 92410,
  enrichedNodes: 2035,
  totalEnrichableNodes: 2343,
  deepComplete: true,
  includedPathsList: ['src', 'packages/ui', 'docs'],
  activeScopeName: 'Global',
  excludedCount: 12,
  lastBuildAt: new Date(Date.now() - 4 * 60_000).toISOString(),
};

const SAMPLE_AGENT: AgentActivityData = {
  served: true,
  activityStatus: 'active',
  lastCallAt: Math.floor(Date.now() / 1000) - 180,
  lastClientDisplay: 'Claude Code',
  calls24h: 42,
  emptyRate: 0.08,
  consecutiveEmptySearches: 0,
  p50LatencyMs: 1450,
  p90LatencyMs: 6200,
  unattributedCalls: 0,
  observationsTotal: 67,
  observationsFresh: 67,
  observationsStale: 0,
  recentCalls: [
    {
      at: Math.floor(Date.now() / 1000) - 180,
      tool: 'prep_search',
      intent: 'explain',
      empty: false,
      elapsed_ms: 1420,
      result_chars: 4722,
      client: 'Claude Code',
      query_preview: 'how does stageResolver resolve live vs journal verdicts',
    },
    {
      at: Math.floor(Date.now() / 1000) - 540,
      tool: 'prep_impact',
      intent: 'trace',
      empty: false,
      elapsed_ms: 310,
      result_chars: 1940,
      client: 'Antigravity',
      query_preview: 'packages/ui/src/components/navigation/ProjectList.tsx',
    },
  ],
  alerts: [],
};

interface InteractiveWorkspaceProps {
  headline: PipelineHeadline;
  freshness: OverviewFreshnessSummary;
  agent: AgentActivityData;
  banners?: WorkspaceBanner[];
  initialAuxOpen?: boolean;
  initialAuxTab?: RightAuxTab;
  forceNarrow?: boolean;
  alertCount?: number;
}

function InteractiveWorkspace({
  headline,
  freshness,
  agent,
  banners = [],
  initialAuxOpen = false,
  initialAuxTab = 'logs',
  forceNarrow = false,
  alertCount = 0,
}: InteractiveWorkspaceProps) {
  const [selectedId, setSelectedId] = useState(SAMPLE_PROJECTS[0].id);
  const [section, setSection] = useState<WorkspaceSection>('overview');
  const [navHistory, setNavHistory] = useState<WorkspaceSection[]>([]);
  const [pipelineExpanded, setPipelineExpanded] = useState(false);
  const [exploreTab, setExploreTab] = useState('search');
  const [healthTab, setHealthTab] = useState('audit');
  const [auxOpen, setAuxOpen] = useState(initialAuxOpen);
  const [auxTab, setAuxTab] = useState<RightAuxTab>(initialAuxTab);
  const [served, setServed] = useState(agent.served);
  const [autoRun, setAutoRun] = useState(false);
  const [colorModePref, setColorModePref] = useState<WorkspaceColorModePreference>('dark');
  const [scopes, setScopes] = useState([
    { id: 'global', display_name: 'Global', path_count: freshness.includedPathsList?.length ?? 3, assigned_to_role: null },
    { id: 'backend', display_name: 'Backend API', path_count: 2, assigned_to_role: null },
  ]);
  const [activeScopeId, setActiveScopeId] = useState('global');

  const sectionLabels: Record<WorkspaceSection, string> = {
    overview: 'Overview',
    pipeline: 'Graph Enrichment',
    scope: 'Knowledge Scope',
    explore: 'Explore',
    health: 'Knowledge Health',
  };
  const prevSection = navHistory[navHistory.length - 1] ?? null;
  const backLabel = prevSection ? `Back to ${sectionLabels[prevSection]}` : 'Overview';

  const navigateTo = (next: WorkspaceSection) => {
    if (next === section) return;
    if (next === 'overview') {
      setNavHistory([]);
    } else {
      setNavHistory((hist) => (hist[hist.length - 1] === section ? hist : [...hist, section]));
    }
    setSection(next);
  };

  const handleBack = () => {
    if (navHistory.length === 0) {
      setSection('overview');
      return;
    }
    const prev = navHistory[navHistory.length - 1];
    setNavHistory((hist) => hist.slice(0, -1));
    setSection(prev);
  };

  const handleCloseToOverview = () => {
    setNavHistory([]);
    setSection('overview');
  };

  const selectedProject = SAMPLE_PROJECTS.find((p) => p.id === selectedId) ?? SAMPLE_PROJECTS[0];

  const subTabs =
    section === 'explore'
      ? [
          { id: 'search', label: 'Search' },
          { id: 'impact', label: 'Code Graph Explorer' },
          { id: 'atlas', label: 'Codebase Atlas' },
          { id: 'architecture', label: 'Architecture' },
        ]
      : section === 'health'
        ? [
            { id: 'audit', label: 'Codebase Audit', badge: 4 },
            { id: 'opportunities', label: 'Opportunities', badge: 12 },
            { id: 'concepts', label: 'Concepts', badge: 19 },
          ]
        : undefined;

  const navBadges: Partial<Record<WorkspaceSection, WorkspaceNavBadge>> = {};
  const pendingCount =
    freshness.pendingPipelineCount ?? (freshness.traceStaleCount ?? freshness.staleCount) + freshness.untracedCount;
  if (headline.isAlert) navBadges.pipeline = { count: '!', tone: 'error' };
  else if (headline.state === 'running' || headline.state === 'rebuilding') {
    navBadges.pipeline = { count: 'Live', tone: 'active' };
  } else if (pendingCount > 0) {
    navBadges.pipeline = { count: pendingCount, tone: 'warning' };
  }
  if ((freshness.includedPathsList?.length ?? 0) > 0) {
    navBadges.scope = { count: freshness.includedPathsList!.length, tone: 'neutral' };
  }

  return (
    <WorkspaceShell
      forceNarrow={forceNarrow}
      banners={banners}
      activeSection={section}
      onSectionChange={navigateTo}
      onAddProject={() => {}}
      renderStageTabsInHeader
      onTogglePipelineDock={() => setPipelineExpanded((v) => !v)}
      pipelineDock={
        <PipelineDock
          headline={headline}
          pendingCount={pendingCount}
          stale={freshness.stale}
          indexExists={freshness.indexExists}
          traceExists={freshness.traceExists}
          autoRun={autoRun}
          onToggleAutoRun={setAutoRun}
          onRunOrPause={() => {}}
          expanded={pipelineExpanded}
          onExpandedChange={setPipelineExpanded}
          groups={[
            {
              id: 'fast_sync',
              label: 'Fast Sync',
              state: headline.state === 'running' ? 'running' : pendingCount > 0 ? 'warning' : 'complete',
              detail: headline.state === 'running' ? '3/5' : '5/5',
            },
            { id: 'deep_enrichment', label: 'Deep Enrichment', state: 'complete', detail: '5/5' },
            { id: 'finalize', label: 'Finalize', state: 'complete', detail: '5/5' },
          ]}
          onOpenQueue={() => navigateTo('scope')}
          onOpenIncidentLogs={() => {
            setAuxTab('logs');
            setAuxOpen(true);
          }}
        >
          <div data-testid="pipeline-panel" className="grid grid-cols-1 lg:grid-cols-3 gap-5 lg:divide-x lg:divide-border text-xs text-text-muted">
            <div data-testid="pipeline-group-fast_sync" className="space-y-1">
              <div className="font-semibold text-text">Fast Sync</div>
              <div>Structural Graph · Edge Discovery · Fast Catalogue · Validation · Embedding</div>
            </div>
            <div data-testid="pipeline-group-deep_enrichment" className="lg:pl-5 space-y-1">
              <div className="font-semibold text-text">Deep Enrichment</div>
              <div>Deep Reasoning · Group Reasoning · Module Synthesis · Deepening · Deep Embed</div>
            </div>
            <div data-testid="pipeline-group-finalize" className="lg:pl-5 space-y-1">
              <div className="font-semibold text-text">Finalize</div>
              <div>Atlas Building · Rules · Concepts · Audit · Immune System</div>
            </div>
          </div>
        </PipelineDock>
      }
      navBadges={navBadges}
      subTabs={subTabs}
      activeSubTab={section === 'explore' ? exploreTab : healthTab}
      onSubTabChange={(id) => (section === 'explore' ? setExploreTab(id) : setHealthTab(id))}
      onBack={handleBack}
      backLabel={backLabel}
      backTitle={prevSection ? `Back to ${sectionLabels[prevSection]}` : 'Back to Overview'}
      onCloseStageView={handleCloseToOverview}
      auxOpen={auxOpen}
      auxTab={auxTab}
      onAuxTabChange={setAuxTab}
      onAuxOpenChange={setAuxOpen}
      aiGateway={{ label: 'Ollama Cloud · Ready', status: 'ready' }}
      colorMode={colorModePref === 'light' ? 'light' : 'dark'}
      colorModePreference={colorModePref}
      onColorModePreferenceChange={setColorModePref}
      onOpenAiGateway={() => {
        setAuxTab('ai');
        setAuxOpen(true);
      }}
      onOpenSettings={() => {}}
      projectsSlot={
        <ProjectList
          hideAddButton
          compactStatusMode
          projects={SAMPLE_PROJECTS}
          selectedProjectId={selectedId}
          onProjectSelect={setSelectedId}
          onAddProject={() => {}}
          onUnarchiveProject={() => {}}
          renderRowAction={(p, { isLocked }) => (
            <ProjectRowOverflowMenu
              projectName={p.name}
              isLocked={isLocked}
              onUnarchive={() => {}}
              onArchive={() => {}}
              onDelete={() => {}}
            />
          )}
          projectHeadlines={{ [selectedId]: headline }}
        />
      }
      header={({ isNarrow, tabsSlot }) => (
        <ProjectHeader
          compact={forceNarrow || isNarrow}
          tabsSlot={tabsSlot}
          meta={{
            projectName: selectedProject.name,
            projectPath: selectedProject.path,
            branch: 'main',
            headline,
            freshness: {
              stale: freshness.stale,
              pendingPipelineCount: pendingCount,
              traceStaleCount: freshness.traceStaleCount ?? freshness.staleCount,
              untracedCount: freshness.untracedCount,
              ragStaleCount: freshness.ragStaleCount ?? 0,
              tracedFiles: freshness.tracedFiles,
              totalFiles: freshness.totalFiles,
              coverageLoading: freshness.coverageLoading,
              indexExists: freshness.indexExists,
              traceExists: freshness.traceExists,
            },
            includedRagCount: freshness.includedPathsList?.length ?? 0,
            served,
            autoRun,
            priority: selectedProject.priority_level ?? 'none',
            pipelineMode: 'production',
          }}
          auxOpen={auxOpen}
          ragTreeActive={section === 'scope'}
          alertCount={alertCount}
          onToggleServe={setServed}
          onToggleAutoRun={setAutoRun}
          onRunOrPause={() => {}}
          onToggleAux={() => setAuxOpen((v) => !v)}
          onOpenRagTree={() => (section === 'scope' ? handleCloseToOverview() : navigateTo('scope'))}
          onSetPriority={() => {}}
          onSetPipelineMode={() => {}}
          onArchive={() => {}}
          onDelete={() => {}}
        />
      )}
      auxContent={
        auxTab === 'logs' ? (
          <div className="space-y-2 font-mono text-xs text-text-muted">
            <p className="text-text font-sans font-medium">Daemon Logs (tail)</p>
            <div className="rounded-lg border border-border bg-background p-3 space-y-1">
              <div>12:14:02 [fast_sync] structural completed (2,333 files)</div>
              <div>12:14:08 [deep_enrichment] clustering 3/5 · 42%</div>
              <div>12:14:11 [mcp] prep_search · Claude Code · 1.4s</div>
            </div>
          </div>
        ) : auxTab === 'connect' ? (
          <McpSnippetCard />
        ) : (
          <div className="text-xs text-text-muted">
            Contextual inspector content for <strong className="text-text">{auxTab}</strong>.
          </div>
        )
      }
    >
      {section === 'overview' ? (
        <OverviewCanvas
          projectName={selectedProject.name}
          headline={headline}
          freshness={freshness}
          agent={{ ...agent, served }}
          scopes={scopes}
          activeScopeId={activeScopeId}
          onSelectScope={setActiveScopeId}
          onCreateScope={(name) => {
            const id = name.toLowerCase().replace(/[^a-z0-9]+/g, '-');
            setScopes((prev) => [...prev, { id, display_name: name, path_count: 0, assigned_to_role: null }]);
            setActiveScopeId(id);
          }}
          mcpSnippetSlot={<McpSnippetCard />}
          onInitializeIndex={() => {}}
          onQuickSearch={() => navigateTo('explore')}
          onOpenPipeline={() => navigateTo('scope')}
          onOpenScope={() => navigateTo('scope')}
          onOpenConnectIde={() => {
            setAuxTab('connect');
            setAuxOpen(true);
          }}
          onOpenIncidentLogs={() => {
            setAuxTab('logs');
            setAuxOpen(true);
          }}
          onEnableServe={() => setServed(true)}
        />
      ) : section === 'scope' ? (
        <RagFileTreeView
          folderTreeProps={{
            data: sampleFileTree,
            includedPaths: new Set(freshness.includedPathsList ?? []),
            excludedPaths: new Set(['node_modules', 'dist']),
            bare: true,
            scopes,
            activeScopeId,
            onSetActiveScope: setActiveScopeId,
            onCreateScope: async (name) => {
              const id = name.toLowerCase().replace(/[^a-z0-9]+/g, '-');
              const rec = { id, display_name: name, paths: [], assigned_to_role: null };
              setScopes((prev) => [...prev, { id, display_name: name, path_count: 0, assigned_to_role: null }]);
              setActiveScopeId(id);
              return rec;
            },
          }}
          graphStructureProps={{
            summary: {
              total: freshness.totalFiles ?? 2397,
              traced: freshness.tracedFiles ?? 2342,
              untraced: freshness.untracedCount,
              stale: freshness.traceStaleCount ?? freshness.staleCount,
              excluded: freshness.excludedCount ?? 12,
              coverage_pct: freshness.coveragePct ?? 97.7,
              last_build_at: freshness.lastBuildAt ?? null,
            },
            untracedFiles: [],
            staleFiles: [],
            excludedFiles: [],
            building: false,
            loading: false,
            traceExists: freshness.traceExists,
            onTraceAll: () => {},
            onRetraceStale: () => {},
            onAddExcludePattern: () => {},
            onRemoveExcludePattern: () => {},
            onRefresh: () => {},
          }}
          includedCount={freshness.includedPathsList?.length ?? 0}
          excludedCount={freshness.excludedCount ?? 0}
          pendingPipelineCount={pendingCount}
        />
      ) : (
        <div className="p-6 text-sm text-text-muted">
          Focused <strong className="text-text">{section}</strong> view
          {subTabs ? ` › ${section === 'explore' ? exploreTab : healthTab}` : ''}.
        </div>
      )}
    </WorkspaceShell>
  );
}

export const SteadyState: Story = {
  render: () => (
    <InteractiveWorkspace
      headline={pipelineHeadline({
        lastRuns: {
          fast_sync: { source: 'journal', run_id: 'r1', status: 'completed', finished_at: 1, stage_results: { structural: 'completed' }, error: null },
          deep_enrichment: null,
          finalize: null,
        },
      })}
      freshness={SAMPLE_FRESHNESS}
      agent={SAMPLE_AGENT}
    />
  ),
};

export const ActiveBuild: Story = {
  render: () => (
    <InteractiveWorkspace
      headline={pipelineHeadline({
        live: {
          fast_sync: null,
          deep_enrichment: {
            project_id: 'p-sourceprep',
            group: 'deep_enrichment',
            phase: 'running',
            current_stage: 'clustering',
            current_stage_index: 2,
            total_stages: 5,
            started_at: Date.now() / 1000 - 78,
            finished_at: null,
            error: null,
            stage_results: { enrichment: 'completed', group_reasoning: 'completed' },
          },
          finalize: null,
        },
      })}
      freshness={SAMPLE_FRESHNESS}
      agent={SAMPLE_AGENT}
      initialAuxOpen
      initialAuxTab="pipeline"
    />
  ),
};

export const IncidentStalled: Story = {
  render: () => (
    <InteractiveWorkspace
      headline={pipelineHeadline({
        barrier: { active: true, reason: 'watchdog_heartbeat_stale', age_seconds: 3900 },
      })}
      freshness={SAMPLE_FRESHNESS}
      agent={{
        ...SAMPLE_AGENT,
        consecutiveEmptySearches: 3,
        alerts: [
          {
            id: 'empty_search_streak',
            severity: 'warning',
            message: "The agent's last 3 searches returned nothing.",
          },
        ],
      }}
      banners={[
        {
          id: 'stale',
          kind: 'stale_daemon',
          severity: 'warning',
          testId: 'stale-daemon-banner',
          message: 'Daemon running older code than disk (4 source files changed). Restart daemon to reload.',
          dismissible: true,
          onDismiss: () => {},
        },
      ]}
      initialAuxOpen
      initialAuxTab="logs"
      alertCount={2}
    />
  ),
};

export const FirstRunOnboarding: Story = {
  render: () => (
    <InteractiveWorkspace
      headline={pipelineHeadline({})}
      freshness={{
        ...SAMPLE_FRESHNESS,
        indexExists: false,
        traceExists: false,
        coveragePct: null,
        tracedFiles: undefined,
        totalFiles: undefined,
        totalChunks: 0,
        graphNodes: 0,
        lastBuildAt: null,
      }}
      agent={{
        ...SAMPLE_AGENT,
        lastCallAt: null,
        calls24h: 0,
        observationsTotal: 0,
        observationsFresh: 0,
        recentCalls: [],
      }}
    />
  ),
};

export const GraphOffCodeIndexOnly: Story = {
  render: () => (
    <InteractiveWorkspace
      headline={pipelineHeadline({})}
      freshness={{
        ...SAMPLE_FRESHNESS,
        traceEnabled: false,
        traceExists: false,
        coveragePct: null,
        tracedFiles: undefined,
        totalFiles: undefined,
        graphNodes: undefined,
      }}
      agent={SAMPLE_AGENT}
    />
  ),
};

export const Narrow200PercentZoom: Story = {
  parameters: {
    viewport: { defaultViewport: 'tablet' },
  },
  render: () => (
    <div className="w-[760px] h-[680px] border border-border overflow-hidden">
      <InteractiveWorkspace
        forceNarrow
        headline={pipelineHeadline({})}
        freshness={SAMPLE_FRESHNESS}
        agent={SAMPLE_AGENT}
        initialAuxOpen
        initialAuxTab="logs"
      />
    </div>
  ),
};

export const StalePendingFiles: Story = {
  render: () => (
    <InteractiveWorkspace
      headline={pipelineHeadline({})}
      freshness={{
        ...SAMPLE_FRESHNESS,
        stale: true,
        staleCount: 10,
        traceStaleCount: 10,
        untracedCount: 45,
        pendingPipelineCount: 55,
        tracedFiles: 2342,
        totalFiles: 2397,
        coveragePct: 97.7,
        pendingFilesPreview: [
          { path: 'src/prep/dashboard/src/App.tsx', kind: 'stale' },
          { path: 'packages/ui/src/components/workspace/OverviewCanvas.tsx', kind: 'stale' },
          { path: 'docs/Phase150_Dashboard-IA-Redesign/README.md', kind: 'untraced' },
          { path: 'PRODUCT.md', kind: 'untraced' },
        ],
      }}
      agent={SAMPLE_AGENT}
    />
  ),
};

export const WithRightAuxLogs: Story = {
  render: () => (
    <InteractiveWorkspace
      headline={pipelineHeadline({})}
      freshness={SAMPLE_FRESHNESS}
      agent={SAMPLE_AGENT}
      initialAuxOpen
      initialAuxTab="logs"
    />
  ),
};
