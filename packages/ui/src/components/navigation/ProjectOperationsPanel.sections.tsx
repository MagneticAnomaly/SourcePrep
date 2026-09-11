import type { PriorityLevel, ProjectSummary } from '../../types';

export interface ProjectOperationsSectionsProps {
  /** The project these controls act on. */
  project: ProjectSummary;
  /** The account tier. Free and paid tiers offer different lifecycle controls. */
  isPro: boolean;
  onSetActive(active: boolean): void;
  onSetPriority(level: PriorityLevel): void;
  /** Rendered only on the Free tier; on paid tiers archiving is a one-way trip. */
  onArchive(): void;
  onUnarchive(): void;
  /** `purge` is true on the Free tier, matching what the row does today. */
  onDelete(purge: boolean): void;
  onLaunchArcheologyPreflight?(): void;
}

/**
 * ProjectOperationsSections — the controls the row gives up.
 *
 * INTERFACE PIN, for the same reason as the shell beside it: contract §3
 * requires this name to appear in Task 4's single replacement of the navigation
 * lines in packages/ui/src/index.ts, so the module must exist. The sections
 * themselves are Task 7's, written test-first against this stub.
 *
 * Note what is absent and stays absent: there is no auto-build callback.
 * Auto-build is reported here, never edited — the backend refuses that key for
 * reverse-engineer projects, and a second unguarded editor would produce a 400
 * this panel could not explain.
 */
export function ProjectOperationsSections(_props: ProjectOperationsSectionsProps) {
  return null;
}
