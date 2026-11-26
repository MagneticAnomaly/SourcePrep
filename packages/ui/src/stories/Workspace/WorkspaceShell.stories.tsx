import { useState } from 'react';
import type { Meta, StoryObj } from '@storybook/react';
import {
  WorkspaceShell,
  ProjectHeader,
  OverviewCanvas,
  ProjectRowOverflowMenu,
  type WorkspaceSection,
  type RightAuxTab,
  type WorkspaceBanner,
  type AgentActivityData,
  type OverviewFreshnessSummary,
} from '../../components/workspace';
import { ProjectList } from '../../components/navigation/ProjectList';
import { McpSnippetCard } from '../../components/dashboard/McpSnippetCard';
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
  untracedCount: 0,
  coveragePct: 99.4,
  tracedFiles: 2333,
  totalFiles: 2358,
  totalChunks: 14280,
  graphNodes: 33631,
  graphEdges: 92410,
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
  const [exploreTab, setExploreTab] = useState('search');
  const [healthTab, setHealthTab] = useState('audit');
  const [auxOpen, setAuxOpen] = useState(initialAuxOpen);
  const [auxTab, setAuxTab] = useState<RightAuxTab>(initialAuxTab);
  const [served, setServed] = useState(agent.served);
  const [autoRun, setAutoRun] = useState(false);

  const selectedProject = SAMPLE_PROJECTS.find((p) => p.id === selectedId) ?? SAMPLE_PROJECTS[0];

  const subTabs =
    section === 'explore'
      ? [
          { id: 'search', label: 'Search' },
          { id: 'impact', label: 'Impact' },
          { id: 'atlas', label: 'Atlas' },
          { id: 'architecture', label: 'Architecture' },
        ]
      : section === 'health'
        ? [
            { id: 'audit', label: 'Audit', badge: 4 },
            { id: 'opportunities', label: 'Opportunities', badge: 12 },
            { id: 'concepts', label: 'Concepts', badge: 19 },
          ]
        : undefined;

  return (
    <WorkspaceShell
      forceNarrow={forceNarrow}
      banners={banners}
      activeSection={section}
      onSectionChange={setSection}
      subTabs={subTabs}
      activeSubTab={section === 'explore' ? exploreTab : healthTab}
      onSubTabChange={(id) => (section === 'explore' ? setExploreTab(id) : setHealthTab(id))}
      auxOpen={auxOpen}
      auxTab={auxTab}
      onAuxTabChange={setAuxTab}
      onAuxOpenChange={setAuxOpen}
      aiGateway={{ label: 'Ollama Cloud · Ready', status: 'ready' }}
      onOpenAiGateway={() => {
        setAuxTab('ai');
        setAuxOpen(true);
      }}
      onOpenSettings={() => {}}
      projectsSlot={
        <ProjectList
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
      header={
        <ProjectHeader
          compact={forceNarrow}
          meta={{
            projectName: selectedProject.name,
            projectPath: selectedProject.path,
            branch: 'main',
            headline,
            served,
            autoRun,
            priority: selectedProject.priority_level ?? 'none',
            pipelineMode: 'production',
          }}
          auxOpen={auxOpen}
          alertCount={alertCount}
          onToggleServe={setServed}
          onToggleAutoRun={setAutoRun}
          onRunOrPause={() => {}}
          onToggleAux={() => setAuxOpen((v) => !v)}
          onSetPriority={() => {}}
          onSetPipelineMode={() => {}}
          onArchive={() => {}}
          onDelete={() => {}}
        />
      }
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
          pipelineSlot={
            <div data-testid="pipeline-panel" className="text-xs text-text-muted space-y-1.5">
              <div className="font-medium text-text">3 × 5 Pipeline Stages (inline live mount)</div>
              <div>Fast Sync: 5/5 complete · Deep Enrichment: 5/5 complete · Finalize: 5/5 complete</div>
            </div>
          }
          mcpSnippetSlot={<McpSnippetCard />}
          onInitializeIndex={() => {}}
          onQuickSearch={() => setSection('explore')}
          onOpenScope={() => setSection('scope')}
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
