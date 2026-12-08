import { useEffect, useId, useRef, useState, type ReactNode } from 'react';
import type { ActivityStatus, PipelineMode, PriorityLevel, ProjectSummary } from '../../types';
import { cn } from '../../lib/utils';
import { Button } from '../primitives/Button';
import { Checkbox } from '../primitives/Checkbox';
import { ConfirmDialog } from '../primitives/ConfirmDialog';

export interface ProjectOperationsSectionsProps {
  /** The project these controls act on. */
  project: ProjectSummary;
  onSetActive(active: boolean): void;
  onSetAutoBuild(enabled: boolean): void;
  onSetPriority(level: PriorityLevel): void;
  onSetPipelineMode?(mode: PipelineMode): void;
  onUnarchive(): void;
  /** Removes the project from SourcePrep. Its index files stay on disk. */
  onDelete(): void;
  onLaunchArcheologyPreflight?(): void;
  /** Relinks the project to a moved directory on disk (Phase 152). */
  onRelink?(path: string, confirm?: boolean): void | Promise<void>;
}

function middleTruncatePath(value: string, maxChars = 44): string {
  if (value.length <= maxChars) return value;
  const keep = Math.max(10, Math.floor((maxChars - 1) / 2));
  return `${value.slice(0, keep)}…${value.slice(value.length - keep)}`;
}

function extractRelinkError(err: unknown): { code: string; message: string } {
  if (err && typeof err === 'object') {
    const rec = err as { code?: unknown; message?: unknown; apiError?: { code?: unknown; message?: unknown } };
    const code = typeof rec.code === 'string'
      ? rec.code
      : typeof rec.apiError?.code === 'string'
        ? rec.apiError.code
        : 'ERROR';
    const message = typeof rec.apiError?.message === 'string'
      ? rec.apiError.message
      : typeof rec.message === 'string'
        ? rec.message
        : 'Could not update project folder.';
    return { code, message };
  }
  return { code: 'ERROR', message: String(err ?? 'Could not update project folder.') };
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
 * The controls are the same on every license tier. Serve over MCP is dead only
 * while the project is archived. Delete leaves the index on disk. Archive is not
 * offered: it existed to free a slot under the retired Free-tier project limit.
 * A project that is already archived keeps Unarchive, so it is never stranded.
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
  onSetActive,
  onSetAutoBuild,
  onSetPriority,
  onSetPipelineMode,
  onUnarchive,
  onDelete,
  onLaunchArcheologyPreflight,
  onRelink,
}: ProjectOperationsSectionsProps) {
  const uid = useId();
  const [confirming, setConfirming] = useState<'delete' | null>(null);
  const [typed, setTyped] = useState('');
  const nameInputRef = useRef<HTMLInputElement>(null);

  const [editingPath, setEditingPath] = useState(false);
  const [draftPath, setDraftPath] = useState(project.path);
  const [relinkBusy, setRelinkBusy] = useState(false);
  const [relinkError, setRelinkError] = useState<{ code: string; message: string } | null>(null);
  const relinkInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setEditingPath(false);
    setDraftPath(project.path);
    setRelinkBusy(false);
    setRelinkError(null);
  }, [project.id, project.path]);

  const submitRelink = async (confirmOverride = false) => {
    if (!onRelink) return;
    const trimmed = draftPath.trim();
    if (!trimmed) {
      setRelinkError({ code: 'VALIDATION_ERROR', message: 'Enter an existing directory path.' });
      relinkInputRef.current?.focus();
      return;
    }
    setRelinkBusy(true);
    setRelinkError(null);
    try {
      await onRelink(trimmed, confirmOverride || undefined);
      setEditingPath(false);
      setRelinkError(null);
    } catch (err) {
      setRelinkError(extractRelinkError(err));
      relinkInputRef.current?.focus();
    } finally {
      setRelinkBusy(false);
    }
  };

  // ConfirmDialog gives the dialog its role and description; it does not move
  // focus into an arbitrary child, so the typed gate is focused here.
  useEffect(() => {
    if (confirming === 'delete') nameInputRef.current?.focus();
  }, [confirming]);

  // `locked` means archived (services/project_helpers.py). An archived project
  // is read-only until it is unarchived, on every tier.
  const status: ActivityStatus = project.activity_status ?? 'active';
  const archived = status === 'locked';
  const activeReason = 'This project is archived — unarchive it first.';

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
            disabled={archived}
            disabledReason={activeReason}
            onCheckedChange={onSetActive}
          />

          {/*
            Amendment A1: auto-build is a live control, independent of the
            MCP-exposure toggle above. The backend refuses to enable it for a
            reverse_engineer project (crud.py:377-383, AUTO_REBUILD_NOT_ALLOWED),
            so the toggle is disabled with an explanation for those rather than
            firing a 400 the panel cannot explain. Locked projects cannot
            auto-build either.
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

      {onRelink && (
        <Section title="Location">
          {project.path_exists === false && (
            <p className="text-xs text-error mb-2">
              Folder not found — relink to the moved directory.
            </p>
          )}
          <p
            id={`${uid}-location-current`}
            className="text-xs font-mono text-text-muted break-all mb-3"
            title={project.path}
          >
            {middleTruncatePath(project.path)}
          </p>
          {!editingPath ? (
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setDraftPath(project.path);
                setRelinkError(null);
                setEditingPath(true);
              }}
              aria-describedby={`${uid}-location-current`}
              className="justify-start"
            >
              Edit path…
            </Button>
          ) : (
            <div className="flex flex-col gap-2">
              <label htmlFor={`${uid}-relink-path`} className="text-xs text-text-muted">
                Project folder path
              </label>
              <input
                id={`${uid}-relink-path`}
                ref={relinkInputRef}
                type="text"
                value={draftPath}
                disabled={relinkBusy}
                aria-invalid={relinkError !== null ? 'true' : 'false'}
                aria-describedby={
                  relinkError !== null
                    ? `${uid}-relink-error`
                    : `${uid}-location-current`
                }
                onChange={(e) => {
                  setDraftPath(e.target.value);
                  if (relinkError !== null) setRelinkError(null);
                }}
                className="w-full px-2 py-1 text-xs font-mono rounded border border-border bg-background text-text"
              />
              {relinkError !== null && (
                <div id={`${uid}-relink-error`} className="text-xs text-error flex flex-col gap-2">
                  <span>
                    {relinkError.code === 'UNVERIFIED'
                      ? 'No SourcePrep marker found — relink anyway?'
                      : relinkError.message}
                  </span>
                  {relinkError.code === 'UNVERIFIED' && (
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={relinkBusy}
                      onClick={() => { void submitRelink(true); }}
                      className="justify-start text-error border-error/40 hover:bg-error/10"
                    >
                      Relink anyway
                    </Button>
                  )}
                </div>
              )}
              <div className="flex items-center gap-2">
                <Button
                  variant="default"
                  size="sm"
                  disabled={relinkBusy}
                  onClick={() => { void submitRelink(false); }}
                >
                  Save
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  disabled={relinkBusy}
                  onClick={() => {
                    setEditingPath(false);
                    setDraftPath(project.path);
                    setRelinkError(null);
                  }}
                >
                  Cancel
                </Button>
              </div>
            </div>
          )}
        </Section>
      )}

      <Section title="Lifecycle">
        <div className="flex flex-col gap-2">
          {archived ? (
            <Button variant="outline" size="sm" onClick={onUnarchive} className="justify-start">
              Unarchive project
            </Button>
          ) : null}

          <Button
            variant="outline"
            size="sm"
            onClick={() => setConfirming('delete')}
            className="justify-start text-error border-error/40 hover:bg-error/10"
          >
            Delete project…
          </Button>
        </div>
      </Section>

      <ConfirmDialog
        open={confirming === 'delete'}
        title="Delete project?"
        description="This removes the project from SourcePrep. Its index files stay on disk."
        confirmLabel="Delete"
        confirmDisabled={typed !== project.name}
        onCancel={closeConfirm}
        onConfirm={() => {
          closeConfirm();
          onDelete();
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
