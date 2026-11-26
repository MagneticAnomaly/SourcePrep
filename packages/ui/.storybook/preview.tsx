import type { Preview } from '@storybook/react';
import React from 'react';
import type { LucideIcon } from 'lucide-react';
import { Zap, Settings, Eye, FolderTree, BarChart3 } from 'lucide-react';
import '../src/styles/index.css';
import 'react-grid-layout/css/styles.css';
import 'react-resizable/css/styles.css';
import { PanelChrome } from '../src/components/layout/PanelChrome';
import { PANEL_REGISTRY } from '../src/config/panelRegistry';
import type { PanelDefinition } from '../src/config/panelRegistry';
import { ToastProvider } from '../src/components/primitives/Toast';

// ────────────────────────────────────────────────────────────────────────────
// Panel-chrome wrapping
//
// Legacy modular dashboard panel stories are wrapped in PanelChrome so
// existing docs embeds continue to match their documented framing. New
// `Workspace/*` stories, primitives, patterns, and full layouts render bare
// without PanelChrome wrapping.
// ────────────────────────────────────────────────────────────────────────────

type InlinePanelSpec = { title: string; icon: LucideIcon; description?: string };
type PanelSpec = string | InlinePanelSpec;

const STORY_PANELS: Record<string, PanelSpec> = {
  // Registry-backed entries (canonical title/icon/description from PANEL_REGISTRY)
  'Dashboard/Search/SearchPanel': 'search',
  'Dashboard/Search/ContextOutput': 'context-output',
  'Dashboard/Index/IndexStatusCard': 'status',
  'Dashboard/Index/UsageGuidePanel': 'usage-guide',
  'Dashboard/Project/FolderTreePanel': 'file-tree',
  'Dashboard/Trace/AtlasLensPanel': 'atlas',
  'Dashboard/Trace/Graph': 'trace',
  'Dashboard/Trace/GraphStructurePanel': 'graph-structure',
  'Dashboard/Visualization/ActivityHeatmap': 'activity-heatmap',
  'Dashboard/LLM/LLMStatusWidget': 'llm-status',
  'Dashboard/Agents/AgentOpsPanel': 'agent-ops',
  'Dashboard/Console/LogConsole': 'log-console',
  'Dashboard/Audit/AuditPanel': 'audit',
  'Dashboard/Audit/OpportunitiesPanel': 'opportunities',
  'Dashboard/Roadmap/RoadmapPanel': 'roadmap',
  'Dashboard/Pipeline/GraphEnrichmentPipeline': 'trace-pipeline',
  'Dashboard/Build/BuildCard': 'build',

  // Inline entries
  'Dashboard/LLM/EndpointManager': { title: 'LLM Endpoints', icon: Zap },
  'Dashboard/LLM/AdvancedLLMSettings': { title: 'Advanced LLM', icon: Settings },
  'Dashboard/LLM/DeepAnalysisSettings': { title: 'Deep Analysis', icon: Settings },
  'Dashboard/Project/ProjectSettingsPanel': { title: 'Project Settings', icon: Settings },
  'Dashboard/Watch/WatchControls': { title: 'File Watch', icon: Eye },
  'Dashboard/Index/IndexStats': { title: 'Index Stats', icon: BarChart3 },
  'Dashboard/Project/FolderTree': { title: 'Project Files', icon: FolderTree },
};

function resolvePanel(title: string): InlinePanelSpec | null {
  if (title.startsWith('Workspace/')) return null;
  const spec = STORY_PANELS[title];
  if (!spec) return null;
  if (typeof spec === 'string') {
    const def: PanelDefinition | undefined = PANEL_REGISTRY.find((p) => p.id === spec);
    if (!def) return null;
    return { title: def.title, icon: def.icon, description: def.description };
  }
  return spec;
}

// ────────────────────────────────────────────────────────────────────────────
// Layout resolver
// ────────────────────────────────────────────────────────────────────────────

type LayoutKind = 'fullscreen' | 'centered' | 'padded' | 'modal-backdrop';

function pickLayout(title: string): LayoutKind {
  // Fullscreen product and workspace surfaces — render edge-to-edge without padding.
  if (title.startsWith('Workspace/')) return 'fullscreen';
  if (title.startsWith('Demos/')) return 'fullscreen';
  if (title.startsWith('Dashboard/Layouts/')) return 'fullscreen';
  if (title.startsWith('Website/Layout/')) return 'fullscreen';
  if (title === 'Website/Marketing/Hero') return 'fullscreen';
  if (title === 'Website/Marketing/FeatureBlocks') return 'fullscreen';

  // Modals — centered over a dimmed backdrop.
  if (title.startsWith('Modals/')) return 'modal-backdrop';

  // Marketing demos — centered with breathing room.
  if (title.startsWith('Website/Demos/')) return 'centered';

  // Long-form / specimen content.
  if (title.startsWith('Foundations/')) return 'padded';
  if (title.startsWith('Patterns/')) return 'padded';
  if (title.startsWith('Website/Marketing/Research/')) return 'padded';
  if (title.startsWith('Website/')) return 'padded';

  // Primitives → centered with breathing room.
  if (title.startsWith('Primitives/')) return 'centered';

  // Dashboard panels (chromed) → padded canvas; sub-components → centered.
  if (title.startsWith('Dashboard/')) {
    return STORY_PANELS[title] ? 'padded' : 'centered';
  }

  return 'fullscreen';
}

function LayoutWrapper({
  layout,
  children,
}: {
  layout: LayoutKind;
  children: React.ReactNode;
}) {
  const base = 'min-h-screen w-full bg-background text-foreground font-sans transition-colors duration-200';
  switch (layout) {
    case 'fullscreen':
      return <div className={base}>{children}</div>;
    case 'centered':
      return <div className={`${base} flex items-center justify-center p-12`}>{children}</div>;
    case 'padded':
      return <div className={`${base} mx-auto max-w-5xl p-8`}>{children}</div>;
    case 'modal-backdrop':
      return (
        <div
          className={`${base} flex items-center justify-center p-8`}
          style={{ backgroundColor: 'rgba(9, 13, 32, 0.55)' }}
        >
          {children}
        </div>
      );
  }
}

const preview: Preview = {
  parameters: {
    actions: { argTypesRegex: '^on[A-Z].*' },
    controls: {
      matchers: {
        color: /(background|color)$/i,
        date: /Date$/i,
      },
    },
    backgrounds: {
      disable: true,
    },
    layout: 'fullscreen',
    options: {
      storySort: {
        method: 'alphabetical',
        order: [
          'Demos',
          ['Design System', 'Dashboard'],
          'Workspace',
          ['WorkspaceShell', 'ProjectHeader', 'OverviewCanvas', 'BannerStack', 'RightAuxPane', '*'],
          'Foundations',
          ['Visual Directions', 'Accessibility', 'Tokens', ['Colors', 'Typography', 'Spacing']],
          'Primitives',
          'Patterns',
          'Modals',
          'Dashboard',
          ['Introduction', 'Layouts', '*'],
          'Website',
          ['Layout', 'Marketing', 'Demos', 'Research'],
        ],
      },
    },
  },
  globalTypes: {
    theme: {
      name: 'Mode',
      description: 'Canonical SourcePrep Light or Dark mode',
      defaultValue: 'dark',
      toolbar: {
        icon: 'circlehollow',
        items: [
          { value: 'light', icon: 'sun', title: 'Light' },
          { value: 'dark', icon: 'moon', title: 'Dark' },
        ],
        showName: true,
      },
    },
    docsMode: {
      name: 'Docs Mode',
      description: 'Reserved for embedded docs-site previews via StoryEmbed',
      defaultValue: 'false',
      toolbar: {
        icon: 'eye',
        items: [
          { value: 'false', title: 'Dev Mode' },
          { value: 'true', title: 'Docs Mode (clean)' },
        ],
      },
    },
  },
  decorators: [
    (Story) => (
      <ToastProvider>
        <Story />
      </ToastProvider>
    ),
    (Story, context) => {
      const mode = context.globals.theme === 'light' ? 'light' : 'dark';
      const title = (context.title as string) || '';
      const layout = pickLayout(title);
      const panel = resolvePanel(title);

      React.useEffect(() => {
        document.documentElement.classList.toggle('dark', mode === 'dark');
        document.documentElement.setAttribute('data-theme', mode);
        // Always strip legacy `data-prep-theme` overrides so Storybook renders
        // the canonical SourcePrep Light & Dark design tokens cleanly.
        document.documentElement.removeAttribute('data-prep-theme');
      }, [mode]);

      const body = panel ? (
        <>
          <style>{`
            .prep-panel > .prep-panel-content > .prep-panel-body > :first-child {
              border: 0 !important;
              box-shadow: none !important;
              border-radius: 0 !important;
              background-color: transparent !important;
            }
          `}</style>
          <PanelChrome
            title={panel.title}
            icon={panel.icon}
            description={panel.description}
            onClose={() => {}}
            onCollapse={() => {}}
            onDetails={() => {}}
          >
            <div className="prep-panel-body flex flex-col p-4 h-full min-h-0 overflow-hidden">
              <Story />
            </div>
          </PanelChrome>
        </>
      ) : (
        <Story />
      );

      return <LayoutWrapper layout={layout}>{body}</LayoutWrapper>;
    },
  ],
};

export default preview;
