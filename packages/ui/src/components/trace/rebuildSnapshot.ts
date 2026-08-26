/**
 * Pure gate for the rebuild-snapshot capture in `GraphEnrichmentPipeline`.
 *
 * Background: during a rebuild the API reports every not-yet-rebuilt stage
 * as wiped (count 0 / exists false / generated false). Rendering that
 * verbatim would flip a panel full of real numbers to "Not generated / Not
 * seeded / Not run" even though the prior run's artifacts are still on
 * disk. Phase 118 U3 handles this by snapshotting the status props at the
 * moment the rebuild starts and substituting them back for any row whose
 * live value looks wiped (`rebuildAware`).
 *
 * Bug (2026-08-26 warp dogfood): the panel showed warp's Structural Graph
 * (83,177 nodes) and Edge Discovery (2,455 edges) alongside SourcePrep's
 * Fast Catalogue (100% / 92% conf), Knowledge (9,761 chunks), Deep
 * Reasoning (2,001 enriched), Group Reasoning (189 groups) and Module
 * Synthesis (751 modules) — warp's API reported 0 for all of those.
 *
 * The dashboard resets enrichment state from a `useEffect`, which runs
 * AFTER render. So on the render where `projectId` changes, the panel holds
 * the NEW project id and the OLD project's status props. If `isRebuilding`
 * is already true on that render, the rising-edge capture freezes the
 * outgoing project's numbers into `rebuildSnapshotRef` — and `rebuildAware`
 * then serves them for the entire rebuild. Not a one-frame flicker: a ref
 * pinned to the wrong project until the run ends.
 *
 * Fix: defer capture past the project-switch render without consuming the
 * rising edge, so the snapshot can only ever hold data for the project it
 * is labelled with. Kept pure and separate (same pattern as `freezeGreen`)
 * so the contract is pinned by vitest without rendering the panel.
 */

export interface RebuildSnapshotInputs {
  /** Is a rebuild active on this render? */
  isRebuilding: boolean;
  /** Value of `wasRebuildingRef.current` coming into this render. */
  wasRebuilding: boolean;
  /**
   * Did `projectId` change on this render? Status props have not been
   * re-fetched yet, so they still describe the outgoing project.
   */
  projectChangedThisRender: boolean;
}

export interface RebuildSnapshotDecision {
  /** Store the current status props as the rebuild snapshot. */
  capture: boolean;
  /** Empty the snapshot — nothing in it applies to what we're rendering. */
  clear: boolean;
  /** Value to write back to `wasRebuildingRef.current`. */
  nextWasRebuilding: boolean;
}

export function rebuildSnapshotDecision(
  inputs: RebuildSnapshotInputs,
): RebuildSnapshotDecision {
  const { isRebuilding, wasRebuilding, projectChangedThisRender } = inputs;

  // Project just changed: the props belong to the previous project, so
  // there is nothing here worth keeping and nothing safe to capture.
  // `nextWasRebuilding: false` deliberately leaves the rising edge armed —
  // the next render (props reset by the dashboard's effect, then refilled
  // from the new project's fetch) takes the snapshot instead. Consuming
  // the edge here would leave the incoming project with no snapshot at all.
  if (projectChangedThisRender) {
    return { capture: false, clear: true, nextWasRebuilding: false };
  }

  if (isRebuilding && !wasRebuilding) {
    return { capture: true, clear: false, nextWasRebuilding: true };
  }

  // Rebuild finished — drop the snapshot so future renders read live values.
  if (!isRebuilding && wasRebuilding) {
    return { capture: false, clear: true, nextWasRebuilding: false };
  }

  return { capture: false, clear: false, nextWasRebuilding: isRebuilding };
}
