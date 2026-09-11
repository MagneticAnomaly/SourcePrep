import type { Meta, StoryObj } from '@storybook/react';
import { ProjectRowIndicators } from '../../components/navigation/ProjectRowIndicators';
import type { ProjectSummary } from '../../types';

/**
 * The read-only half of the project row. Every mark here reports state; none of
 * them takes a click, and none of them is focusable. The controls they replaced
 * live in the operations panel.
 *
 * Each case is drawn on the three backgrounds a row can paint — the list ground,
 * the selected row, and a locked row — because a mark that resolves to its own
 * background on any one of them is not a mark.
 */
const meta: Meta<typeof ProjectRowIndicators> = {
  title: 'Dashboard/Project/ProjectRowIndicators',
  component: ProjectRowIndicators,
  tags: ['autodocs'],
};

export default meta;
type Story = StoryObj<typeof ProjectRowIndicators>;

const base: ProjectSummary = {
  id: 'p1',
  name: 'prep',
  path: '/Users/dev/prep',
  mode: 'standalone',
  status: 'pending',
  activity_status: 'active',
  priority_level: 'none',
  auto_rebuild_enabled: false,
  status_known: false,
};

function project(over: Partial<ProjectSummary> = {}): ProjectSummary {
  return { ...base, ...over };
}

const GROUNDS: Array<{ label: string; className: string }> = [
  { label: 'list row', className: 'bg-surface' },
  { label: 'selected row', className: 'bg-surface-raised' },
  { label: 'locked row', className: 'bg-background' },
];

function Case({
  caption,
  project: p,
  isPro = false,
  deprioritized = false,
}: {
  caption: string;
  project: ProjectSummary;
  isPro?: boolean;
  deprioritized?: boolean;
}) {
  return (
    <div className="w-[26rem]">
      <p className="mb-2 text-xs text-text-muted">{caption}</p>
      <div className="overflow-hidden rounded border border-border">
        {GROUNDS.map((ground) => (
          <div
            key={ground.label}
            className={`flex items-center justify-between gap-2 border-b border-border px-4 py-3 last:border-b-0 ${ground.className}`}
          >
            <span className="truncate text-sm text-text-subtle">{ground.label}</span>
            <ProjectRowIndicators project={p} isPro={isPro} deprioritized={deprioritized} />
          </div>
        ))}
      </div>
    </div>
  );
}

export const Active: Story = {
  render: () => (
    <Case
      caption="Active. activity_status is on the wire for every project, so this mark is honest on every row."
      project={project()}
    />
  ),
};

export const Inactive: Story = {
  render: () => (
    <Case
      caption="Inactive — deactivated by the user. Builds and syncing stop; the index stays on disk."
      project={project({ activity_status: 'inactive' })}
    />
  ),
};

export const LockedOnFree: Story = {
  render: () => (
    <Case
      caption="Locked — archived, or over the Free-tier project limit. A locked row is never selectable, which is why the operations trigger has to be reachable without selecting it."
      project={project({ activity_status: 'locked' })}
    />
  ),
};

export const LockedNormalisedOnPro: Story = {
  render: () => (
    <Case
      caption="The same payload with isPro. Paid tiers have no locked state, so a stale 'locked' reads as Inactive — the same rule the row applies to its own styling, run once and passed in, not recomputed here from raw data."
      project={project({ activity_status: 'locked' })}
      isPro
    />
  ),
};

export const AutoBuildConfigured: Story = {
  render: () => (
    <Case
      caption="Auto-build is configured for this project. This reports a saved preference, not a running watcher — nothing here claims a file watcher is armed."
      project={project({ auto_rebuild_enabled: true })}
    />
  ),
};

export const Boosted: Story = {
  render: () => (
    <Case
      caption="Boost — extra worker threads for this project."
      project={project({ priority_level: 'boost' })}
    />
  ),
};

export const Exclusive: Story = {
  render: () => (
    <Case
      caption="Exclusive — soft-holds the other projects. Singular: taking it clears whoever held it."
      project={project({ priority_level: 'exclusive' })}
    />
  ),
};

export const QueuedBehindExclusive: Story = {
  render: () => (
    <Case
      caption="Another project holds exclusive, so this one is queued behind it. The label deliberately avoids the word 'priority': this project has none of its own, and the mark is about somebody else's."
      project={project()}
      deprioritized
    />
  ),
};

export const StatusKnown: Story = {
  render: () => (
    <Case
      caption="A build status has been measured for this project, so the build dot is drawn, separated from the activity dot by a hairline."
      project={project({ status: 'fresh', status_known: true })}
    />
  ),
};

export const StatusUnknown: Story = {
  render: () => (
    <Case
      caption="Nothing has ever measured this project. No build mark at all — which is honest — rather than a 'Pending' that would mean 'we did not look'."
      project={project({ status: 'pending', status_known: false })}
    />
  ),
};

export const BuildingUnselected: Story = {
  render: () => (
    <Case
      caption="Building, on a row that is not the selected one. This state comes from a live per-project set rather than from the polled status of whichever project is open, so it stays truthful after the user switches away — and that is the one signal the row was asked to keep."
      project={project({ status: 'building', status_known: true })}
    />
  ),
};

export const FreshProject: Story = {
  render: () => (
    <Case
      caption="A project added ten seconds ago: no index, no pipeline history, no snapshot. Active, nothing configured, no priority, and no build mark until something has been measured. This records the cold start; it does not decide it."
      project={project({
        id: 'p-new',
        name: 'just-added',
        path: '/Users/dev/just-added',
        status: 'pending',
        status_known: false,
      })}
    />
  ),
};

export const CollapsedRail: Story = {
  render: () => (
    <div className="w-[26rem]">
      <p className="mb-2 text-xs text-text-muted">
        The 64px rail. The strip wraps instead of overflowing, and the hairline between the two dot
        groups is dropped — a horizontal rule points the wrong way inside a wrapped stack. Both
        specimens below are the worst case for width: four marks.
      </p>
      <div className="flex gap-4">
        {[
          {
            key: 'holder',
            monogram: 'PR',
            p: project({
              auto_rebuild_enabled: true,
              priority_level: 'exclusive',
              status: 'building',
              status_known: true,
            }),
            deprioritized: false,
          },
          {
            key: 'queued',
            monogram: 'WE',
            p: project({
              id: 'p2',
              name: 'website',
              auto_rebuild_enabled: true,
              status: 'stale',
              status_known: true,
            }),
            deprioritized: true,
          },
        ].map((row) => (
          <div key={row.key} className="w-16 overflow-hidden rounded border border-border bg-surface">
            <div className="flex flex-col items-center gap-1 px-1 py-2">
              <span className="text-[11px] font-medium uppercase tracking-wide text-text-muted">
                {row.monogram}
              </span>
              <ProjectRowIndicators
                project={row.p}
                isPro={false}
                deprioritized={row.deprioritized}
                collapsed
              />
            </div>
          </div>
        ))}
      </div>
    </div>
  ),
};

export const Vocabulary: Story = {
  render: () => (
    <div className="flex flex-col gap-5">
      <Case caption="Active" project={project()} />
      <Case caption="Inactive" project={project({ activity_status: 'inactive' })} />
      <Case caption="Locked (Free)" project={project({ activity_status: 'locked' })} />
      <Case caption="Auto-build configured" project={project({ auto_rebuild_enabled: true })} />
      <Case caption="Boost" project={project({ priority_level: 'boost' })} />
      <Case caption="Exclusive" project={project({ priority_level: 'exclusive' })} />
      <Case caption="Queued behind the exclusive holder" project={project()} deprioritized />
      <Case caption="Measured: fresh" project={project({ status: 'fresh', status_known: true })} />
      <Case caption="Measured: stale" project={project({ status: 'stale', status_known: true })} />
      <Case
        caption="Measured: building"
        project={project({ status: 'building', status_known: true })}
      />
      <Case caption="Measured: error" project={project({ status: 'error', status_known: true })} />
      <Case caption="Never measured" project={project()} />
      <Case
        caption="Everything at once"
        project={project({
          activity_status: 'active',
          priority_level: 'exclusive',
          auto_rebuild_enabled: true,
          status: 'stale',
          status_known: true,
        })}
      />
    </div>
  ),
};
