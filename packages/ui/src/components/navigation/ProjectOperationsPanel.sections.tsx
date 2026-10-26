import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import type { ActivityStatus, PipelineMode, PriorityLevel, ProjectSummary } from '../../types';
import { cn } from '../../lib/utils';
import { Button } from '../primitives/Button';
import { Checkbox } from '../primitives/Checkbox';
import { ConfirmDialog } from '../primitives/ConfirmDialog';

export interface ProjectOperationsSectionsProps {
  /** The project these controls act on. */
  project: ProjectSummary;
  /** The account tier. Free and paid tiers offer different lifecycle controls. */
  isPro: boolean;
  onSetActive(active: boolean): void;
  onSetAutoBuild(enabled: boolean): void;
  onSetPriority(level: PriorityLevel): void;
  onSetPipelineMode?(mode: PipelineMode): void;
  /** Rendered only on the Free tier; on paid tiers archiving is a one-way trip. */
  onArchive(): void;
  onUnarchive(): void;
  /** `purge` is true on the Free tier, matching what the row does today. */
  onDelete(purge: boolean): void;
  onLaunchArcheologyPreflight?(): void;
}

const PIPELINE_MODES: Array<{ mode: PipelineMode; label: string; hint: string }> = [
  {
    mode: 'production',
    label: 'Production',
    hint: 'The standard index + 15-stage enrichment pipeline.',
  },
  {
    mode: 'reverse_engineer',
    label: 'Reverse-engineer',
    hint: 'Archeology profile — subsystem blueprints and protocol boundaries. Auto-run is disabled.',
  },
];

const PRIORITIES: Array<{ level: PriorityLevel; label: string; hint: string }> = [
  { level: 'none', label: 'Standard', hint: 'Fair-share scheduling.' },
  { level: 'boost', label: 'Boost', hint: 'Extra worker threads for this project.' },
  {
    level: 'exclusive',
    label: 'Exclusive',
    hint: 'Soft-holds other projects. Affects other projects, not just this one.',
  },
];

function Section({
  id,
  title,
  children,
}: {
  /** Set it when something inside needs `aria-labelledby` on this heading. */
  id?: string;
  title: string;
  children: ReactNode;
}) {
  return (
    <section className="p-4 border-b border-border">
      <h3
        id={id}
        className="text-[11px] font-semibold uppercase tracking-wide text-text-subtle mb-3"
      >
        {title}
      </h3>
      {children}
    </section>
  );
}

/**
 * A labelled, described checkbox row.
 *
 * The design-system `Checkbox` is a bare button with an explicit `aria-label`
 * and no label or description props of its own, so the text lives here. An
 * `aria-label` wins the accessible-name computation outright, which means
 * adjacent prose is unreachable unless it is wired up — hence `aria-describedby`
 * rather than mere proximity.
 *
 * When the control is disabled the reason goes in the same described element,
 * so assistive tech gets it, and on the wrapper's `title`, so pointer users get
 * it. A panel that exists to explain itself can do better than a dead checkbox
 * with no stated reason.
 */
function ControlRow({
  id,
  label,
  description,
  checked,
  disabled = false,
  disabledReason,
  onCheckedChange,
}: {
  id: string;
  label: string;
  description: string;
  checked: boolean;
  disabled?: boolean;
  disabledReason?: string;
  onCheckedChange: (v: boolean) => void;
}) {
  const descriptionId = `${id}-desc`;
  const reason = disabled ? disabledReason : undefined;
  return (
    <div className="flex items-start gap-2.5" title={reason}>
      <Checkbox
        id={id}
        size="sm"
        checked={checked}
        disabled={disabled}
        onCheckedChange={onCheckedChange}
        aria-label={label}
        aria-describedby={descriptionId}
        className="mt-0.5"
      />
      <label
        htmlFor={id}
        className={cn('min-w-0', disabled ? 'cursor-not-allowed opacity-60' : 'cursor-pointer')}
      >
        <span className="block text-sm text-text">{label}</span>
        <span id={descriptionId} className="block text-xs text-text-muted">
          {description}
          {reason ? ` ${reason}` : ''}
        </span>
      </label>
    </div>
  );
}

/**
 * ProjectOperationsSections — the controls the project row gives up.
 *
 * Each one has an explicit name here instead of the row's overloaded glyphs: the
 * star becomes three named priority levels, and the bare toggle becomes a
 * labelled checkbox that says what it does.
 *
 * The tier rules are carried over from the row rather than reinvented. Delete
 * purges only on the Free tier; Active is dead while the Free tier's project is
 * the active one, and while any project is archived; Archive is offered only on
 * the Free tier, because on paid tiers nothing else brings the project back;
 * and a stale archived status on a paid tier is read as merely inactive, the
 * same normalisation the row performs.
 *
 * Auto-build is a live control (Amendment A1): independent of the MCP-exposure
 * toggle, disabled only for reverse-engineer projects and locked projects.
 *
 * Control ids are derived from `useId()` so that several instances in one
 * document — a Storybook docs page, or a future split view — cannot cross-wire
 * their labels.
 */
export function ProjectOperationsSections({
  project,
  isPro,
  onSetActive,
  onSetAutoBuild,
  onSetPriority,
  onSetPipelineMode,
  onArchive,
  onUnarchive,
  onDelete,
  onLaunchArcheologyPreflight,
}: ProjectOperationsSectionsProps) {
  const uid = useId();
  const [confirming, setConfirming] = useState<'archive' | 'delete' | null>(null);
  const [typed, setTyped] = useState('');
  const nameInputRef = useRef<HTMLInputElement>(null);

  // ConfirmDialog gives the dialog its role and description; it does not move
  // focus into an arbitrary child, so the typed gate is focused here.
  useEffect(() => {
    if (confirming === 'delete') nameInputRef.current?.focus();
  }, [confirming]);

  // ProjectList.tsx:48-51 — on Pro there are no locked projects, only
  // active/inactive; a stale `locked` from a race is forced to `inactive`.
  const rawStatus: ActivityStatus = project.activity_status ?? 'active';
  const status: ActivityStatus = isPro && rawStatus === 'locked' ? 'inactive' : rawStatus;

  // Archived-ness reads the RAW value on purpose. The normalisation above is a
  // display convention for the activity control; is_project_archived() is
  // checked before the tier branch server-side
  // (services/project_helpers.py:249-250), so a Pro project reporting `locked`
  // really is archived and must keep a reachable way back.
  const archived = rawStatus === 'locked';

  // ProjectList.tsx:57, computed on the normalised status.
  const activeDisabled = (!isPro && status === 'active') || status === 'locked';
  const activeReason =
    status === 'locked'
      ? 'This project is archived — unarchive it first.'
      : 'Cannot deactivate active project on Free tier; activate another project to swap.';

  const priority = project.priority_level ?? 'none';
  const autoBuild = project.auto_rebuild_enabled ?? false;
  const pipelineMode = project.pipeline_mode ?? 'production';
  const priorityHeadingId = `${uid}-priority`;
  const pipelineModeHeadingId = `${uid}-pipeline-mode`;

  const closeConfirm = () => {
    setConfirming(null);
    setTyped('');
  };

  return (
    <>
      <Section title="Background tasks">
        <div className="flex flex-col gap-3">
          <ControlRow
            id={`${uid}-active`}
            label="Serve over MCP"
            description="Expose this project's index to connected tools."
            checked={status === 'active'}
            disabled={activeDisabled}
            disabledReason={activeReason}
            onCheckedChange={onSetActive}
          />

          {/*
            Amendment A1: auto-build is a live control, independent of the
            MCP-exposure toggle above. The backend refuses to enable it for a
            reverse_engineer project (crud.py:377-383, AUTO_REBUILD_NOT_ALLOWED),
            so the toggle is disabled with an explanation for those rather than
            firing a 400 the panel cannot explain. Locked projects cannot
            auto-build either. No tier guard — auto-run is not the Free-tier
            active slot.
          */}
          <ControlRow
            id={`${uid}-autobuild`}
            label="Auto-run incremental builds"
            description="Rebuild this project's index when files change."
            checked={autoBuild}
            disabled={archived || pipelineMode === 'reverse_engineer'}
            disabledReason={
              archived
                ? 'This project is archived — unarchive it first.'
                : 'Auto-run is not available for reverse-engineering projects.'
            }
            onCheckedChange={onSetAutoBuild}
          />
        </div>
      </Section>

      <Section id={priorityHeadingId} title="Scheduler priority">
        <div role="radiogroup" aria-labelledby={priorityHeadingId} className="flex flex-col gap-2">
          {PRIORITIES.map(({ level, label, hint }) => {
            const hintId = `${uid}-priority-${level}-desc`;
            return (
              <label key={level} className="flex items-start gap-2 cursor-pointer">
                <input
                  type="radio"
                  name={`${uid}-priority-group`}
                  aria-label={label}
                  aria-describedby={hintId}
                  checked={priority === level}
                  onChange={() => onSetPriority(level)}
                  className="mt-1 accent-primary"
                />
                <span className="min-w-0">
                  <span className="block text-sm text-text">{label}</span>
                  <span id={hintId} className="block text-xs text-text-muted">
                    {hint}
                  </span>
                </span>
              </label>
            );
          })}
        </div>
      </Section>

      {/*
        Rendered only when a setter is supplied — same optional-prop pattern as
        the archeology launcher below. Switching to reverse_engineer disables
        auto-run server-side (crud.py flips auto_rebuild.enabled off), which is
        also why the auto-build toggle above reads pipelineMode for its disabled
        state rather than waiting for a refresh.
      */}
      {onSetPipelineMode && (
        <Section id={pipelineModeHeadingId} title="Pipeline profile">
          <div role="radiogroup" aria-labelledby={pipelineModeHeadingId} className="flex flex-col gap-2">
            {PIPELINE_MODES.map(({ mode, label, hint }) => {
              const hintId = `${uid}-pipeline-mode-${mode}-desc`;
              return (
                <label key={mode} className="flex items-start gap-2 cursor-pointer">
                  <input
                    type="radio"
                    name={`${uid}-pipeline-mode-group`}
                    aria-label={label}
                    aria-describedby={hintId}
                    checked={pipelineMode === mode}
                    onChange={() => onSetPipelineMode(mode)}
                    disabled={archived}
                    className="mt-1 accent-primary"
                  />
                  <span className="min-w-0">
                    <span className="block text-sm text-text">{label}</span>
                    <span id={hintId} className="block text-xs text-text-muted">
                      {hint}
                    </span>
                  </span>
                </label>
              );
            })}
          </div>
        </Section>
      )}

      {/*
        Rendered only when a launcher is supplied, so `packages/ui` consumers
        that have no API client — Storybook, the docs site — get no dead button.
        The copy names no model, no tier and no estimate (A1): the endpoint's
        display name, its context window and the computed cost all come from
        ArcheologyPreflight and belong to the modal, which already renders them
        and can refuse three separate ways. A second copy in a side panel would
        go stale and misreport all three.

        The <p> is the button's DESCRIPTION, not decoration placed next to it.
        Its id is derived from `uid` — the same useId() scoping the priority
        radios use for `${uid}-priority-${level}-desc` — so two panels in one
        document (a Storybook docs page, a future split view) cannot point their
        aria-describedby at each other's prose.
      */}
      {onLaunchArcheologyPreflight && (
        <Section title="Reverse-engineering">
          <p id={`${uid}-archeology-desc`} className="text-xs text-text-muted mb-3">
            Decomposes the codebase into architectural clusters and synthesises state
            machines and protocol boundaries. The whole source tree is sent to the
            assigned endpoint, so the run needs your consent first — the pre-flight
            shows what will be sent, where it goes, and what it is estimated to cost.
          </p>
          <Button
            variant="outline"
            size="sm"
            onClick={onLaunchArcheologyPreflight}
            aria-describedby={`${uid}-archeology-desc`}
            className="justify-start"
          >
            Reverse-engineering pre-flight…
          </Button>
        </Section>
      )}

      <Section title="Lifecycle">
        <div className="flex flex-col gap-2">
          {archived ? (
            <Button variant="outline" size="sm" onClick={onUnarchive} className="justify-start">
              Unarchive project
            </Button>
          ) : (
            !isPro && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => setConfirming('archive')}
                className="justify-start"
              >
                Archive project
              </Button>
            )
          )}

          <Button
            variant="outline"
            size="sm"
            onClick={() => setConfirming('delete')}
            className="justify-start text-error border-error/40 hover:bg-error/10"
          >
            {isPro ? 'Delete project…' : 'Delete & purge index…'}
          </Button>
        </div>
      </Section>

      <ConfirmDialog
        open={confirming === 'archive'}
        title="Archive project?"
        description="Locks the project and stops its builds. The index stays on disk — select the project in the list to bring it back."
        warning=""
        confirmLabel="Archive"
        variant="default"
        onCancel={closeConfirm}
        onConfirm={() => {
          closeConfirm();
          onArchive();
        }}
        testId="project-archive-confirm"
      />

      <ConfirmDialog
        open={confirming === 'delete'}
        title="Delete project?"
        description={
          isPro
            ? 'This removes the project from SourcePrep. Its index files stay on disk.'
            : 'This removes the project and deletes its index from disk. Archiving instead locks the project and keeps the index.'
        }
        confirmLabel="Delete"
        confirmDisabled={typed !== project.name}
        onCancel={closeConfirm}
        onConfirm={() => {
          closeConfirm();
          onDelete(!isPro);
        }}
        testId="project-delete-confirm"
      >
        <label className="block text-xs text-text-muted" htmlFor={`${uid}-delete-name`}>
          Type the project name to confirm
        </label>
        <input
          id={`${uid}-delete-name`}
          ref={nameInputRef}
          value={typed}
          onChange={(e) => setTyped(e.target.value)}
          className="mt-1 w-full px-2 py-1 text-sm rounded border border-border bg-background text-text"
        />
      </ConfirmDialog>
    </>
  );
}
