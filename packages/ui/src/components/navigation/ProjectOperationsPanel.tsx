import type { ReactNode } from 'react';
import type { ProjectSummary } from '../../types';

/**
 * The `id` on the panel's `<aside>`. Exported so tests and deep links can
 * address it. It is deliberately not used as an `aria-controls` target: the
 * panel unmounts when closed, so the IDREF would dangle for the whole closed
 * state and fail an accessibility audit. The trigger carries `aria-expanded`
 * and nothing else.
 */
export const PROJECT_OPERATIONS_PANEL_ID = 'project-operations-panel';

export interface ProjectOperationsPanelProps {
  /** Whether the panel is open. When false it renders nothing at all. */
  open: boolean;
  /** The project whose operations the panel holds. */
  project: ProjectSummary;
  /** Called when the user dismisses the panel. */
  onClose(): void;
  className?: string;
  /** The panel's contents. The shell declares only what it reads. */
  children?: ReactNode;
}

/**
 * ProjectOperationsPanel — the shell.
 *
 * INTERFACE PIN. Contract §3 makes Task 4 the single editor of the two
 * navigation lines in packages/ui/src/index.ts and requires every new
 * navigation symbol to be named there in one replacement, so this module has to
 * exist by the end of Task 4 for that line to resolve. Its behaviour — the
 * open/closed treatment, the Escape effect (contract §8), focus movement,
 * w-[22rem], z-[45] — is Task 6's, written test-first against this stub.
 * Rendering nothing is what makes Task 6's first test go red for the right
 * reason.
 */
export function ProjectOperationsPanel(_props: ProjectOperationsPanelProps) {
  return null;
}
