import type { Meta, StoryObj } from '@storybook/react';
import { AppShell } from '../../components/navigation/AppShell';
import { Sidebar } from '../../components/navigation/Sidebar';
import { ProjectList } from '../../components/navigation/ProjectList';
import { ProjectTabs } from '../../components/navigation/ProjectTabs';
import { EmptyState } from '../../components/patterns/EmptyState';
import type { ProjectSummary } from '../../types';

const meta: Meta<typeof AppShell> = {
  title: 'Dashboard/Layouts/AppShell',
  component: AppShell,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
};

export default meta;
type Story = StoryObj<typeof AppShell>;

const mockProjects: ProjectSummary[] = [
  {
    id: '1',
    name: 'prep',
    path: '/Users/dev/prep',
    mode: 'standalone',
    status: 'fresh',
    chunk_count: 1234,
    activity_status: 'active',
    priority_level: 'boost',
    auto_rebuild_enabled: true,
    status_known: true,
  },
  {
    id: '2',
    name: 'website',
    path: '/Users/dev/website',
    mode: 'standalone',
    status: 'stale',
    activity_status: 'active',
    priority_level: 'none',
    status_known: true,
  },
  {
    id: '3',
    name: 'api-server',
    path: '/Users/dev/api',
    mode: 'standalone',
    status: 'building',
    activity_status: 'inactive',
    priority_level: 'none',
    status_known: true,
  },
];

const mockTabs = [
  { id: '1', name: 'prep', path: '/Users/dev/prep' },
  { id: '2', name: 'website', path: '/Users/dev/website' },
];

export const Default: Story = {
  render: () => (
    <AppShell
      sidebar={
        <Sidebar>
          <ProjectList
            projects={mockProjects}
            selectedProjectId="1"
            onProjectSelect={() => {}}
            onAddProject={() => {}}
          />
        </Sidebar>
      }
      tabs={
        <ProjectTabs
          tabs={mockTabs}
          activeTabId="1"
          onTabSelect={() => {}}
          onTabClose={() => {}}
        />
      }
    >
      <div className="p-4">
        <h1 className="text-2xl font-bold">Main Content Area</h1>
        <p className="mt-2 text-gray-500">This is where the project-specific content goes.</p>
      </div>
    </AppShell>
  ),
};

export const EmptyProjects: Story = {
  render: () => (
    <AppShell
      sidebar={
        <Sidebar>
          <ProjectList
            projects={[]}
            onProjectSelect={() => {}}
            onAddProject={() => {}}
          />
        </Sidebar>
      }
    >
      <EmptyState
        title="No projects yet"
        description="Add your first project to get started with SourcePrep. Projects are indexed locally; nothing is uploaded."
        action={{
          label: 'Add Project',
          onClick: () => {},
        }}
      />
    </AppShell>
  ),
};

export const CollapsedSidebar: Story = {
  render: () => (
    <AppShell
      sidebar={
        <Sidebar collapsed onCollapseToggle={() => {}}>
          <ProjectList
            projects={mockProjects}
            selectedProjectId="1"
            collapsed
            onProjectSelect={() => {}}
            onAddProject={() => {}}
            onToggleOperations={() => {}}
          />
        </Sidebar>
      }
      tabs={
        <ProjectTabs
          tabs={mockTabs}
          activeTabId="1"
          onTabSelect={() => {}}
          onTabClose={() => {}}
        />
      }
    >
      <div className="p-4">
        <h1 className="text-2xl font-bold">Main Content</h1>
      </div>
    </AppShell>
  ),
};

export const WithOverlay: Story = {
  parameters: {
    docs: {
      description: {
        story:
          'The overlay renders as a sibling of the main content, inside the content region below the tab strip. An `absolute inset-y-0 left-0` child therefore starts at the sidebar’s right edge at any sidebar width — the sidebar is user-resizable 240–480px with its width in React state, so no static CSS offset could track it — and it stops short of the tabs, which stay visible and clickable. Drag the sidebar’s resize handle to both extremes: the overlay’s left edge must stay flush against it, and the tab strip must never be covered.',
      },
    },
  },
  render: () => (
    <AppShell
      sidebar={
        <Sidebar>
          <ProjectList
            projects={mockProjects}
            selectedProjectId="1"
            onProjectSelect={() => {}}
            onAddProject={() => {}}
            onToggleOperations={() => {}}
            operationsProjectId="1"
          />
        </Sidebar>
      }
      tabs={
        <ProjectTabs
          tabs={mockTabs}
          activeTabId="1"
          onTabSelect={() => {}}
          onTabClose={() => {}}
        />
      }
      overlay={
        <aside className="absolute inset-y-0 left-0 z-[45] w-[22rem] max-w-full border-r border-border bg-surface p-4 shadow-xl">
          <p className="text-sm font-semibold text-text">Overlay slot</p>
          <p className="mt-2 text-xs text-text-muted">
            Anchored to the content region, not to a pixel offset. The tab strip above stays
            reachable, and the canvas does not reflow when this opens — the overlay is out of flow.
          </p>
        </aside>
      }
    >
      <div className="p-4">
        <h1 className="text-2xl font-bold">Main Content Area</h1>
        <p className="mt-2 text-text-muted">
          Still scrollable and still clickable while the overlay is up. The panel is
          complementary, not modal.
        </p>
      </div>
    </AppShell>
  ),
};
