/**
 * Regression tests for the rebuild-snapshot capture gate.
 *
 * Context (2026-08-26 warp dogfood): the Graph Enrichment panel rendered
 * warp's Structural Graph / Edge Discovery rows next to SourcePrep's Fast
 * Catalogue ("100% coverage · 92% conf"), Knowledge ("9761 chunks"), Deep
 * Reasoning ("2001 enriched"), Group Reasoning ("189 groups") and Module
 * Synthesis ("751 modules"). The API reported 0 for every one of those
 * stages on warp — the numbers belonged to a different project.
 *
 * Mechanism: `rebuildSnapshotRef` is captured on the render where
 * `isRebuilding` first goes true, and `rebuildAware()` substitutes it for
 * the whole rebuild whenever the live value looks wiped (which, during a
 * rebuild, is every downstream row). The dashboard resets enrichment state
 * from a `useEffect`, so the render where `projectId` changes still carries
 * the PREVIOUS project's status props. Capturing on that render freezes
 * another project's numbers into a ref for the rest of the run — not a
 * one-frame flicker.
 *
 * The gate below defers capture past the project-switch render so the
 * snapshot can only ever hold data for the project it is labelled with.
 */
import { describe, it, expect } from 'vitest';
import { rebuildSnapshotDecision } from '../rebuildSnapshot';

describe('rebuildSnapshotDecision', () => {
  it('captures on the rising edge of a rebuild', () => {
    expect(rebuildSnapshotDecision({
      isRebuilding: true,
      wasRebuilding: false,
      projectChangedThisRender: false,
    })).toEqual({ capture: true, clear: false, nextWasRebuilding: true });
  });

  it('does not re-capture on later renders of the same rebuild', () => {
    expect(rebuildSnapshotDecision({
      isRebuilding: true,
      wasRebuilding: true,
      projectChangedThisRender: false,
    })).toEqual({ capture: false, clear: false, nextWasRebuilding: true });
  });

  it('clears the snapshot when the rebuild ends', () => {
    expect(rebuildSnapshotDecision({
      isRebuilding: false,
      wasRebuilding: true,
      projectChangedThisRender: false,
    })).toEqual({ capture: false, clear: true, nextWasRebuilding: false });
  });

  it('stays idle when no rebuild is running', () => {
    expect(rebuildSnapshotDecision({
      isRebuilding: false,
      wasRebuilding: false,
      projectChangedThisRender: false,
    })).toEqual({ capture: false, clear: false, nextWasRebuilding: false });
  });

  // ── The cross-project leak ──────────────────────────────────

  it('never captures on the render where the project changed', () => {
    // Props on this render still belong to the outgoing project.
    const decision = rebuildSnapshotDecision({
      isRebuilding: true,
      wasRebuilding: false,
      projectChangedThisRender: true,
    });

    expect(decision.capture).toBe(false);
    expect(decision.clear).toBe(true);
  });

  it('leaves the rising edge armed so the next render can capture', () => {
    // If the switch render consumed the rising edge, the incoming project
    // would never get a snapshot at all.
    const onSwitch = rebuildSnapshotDecision({
      isRebuilding: true,
      wasRebuilding: false,
      projectChangedThisRender: true,
    });
    expect(onSwitch.nextWasRebuilding).toBe(false);

    const nextRender = rebuildSnapshotDecision({
      isRebuilding: true,
      wasRebuilding: onSwitch.nextWasRebuilding,
      projectChangedThisRender: false,
    });
    expect(nextRender.capture).toBe(true);
  });

  it('does not capture when switching into a project that is not rebuilding', () => {
    const decision = rebuildSnapshotDecision({
      isRebuilding: false,
      wasRebuilding: true,
      projectChangedThisRender: true,
    });

    expect(decision.capture).toBe(false);
    expect(decision.clear).toBe(true);
    expect(decision.nextWasRebuilding).toBe(false);
  });

  it('discards a snapshot carried in from the previous project', () => {
    // Switching mid-rebuild from A (rebuilding) to B (also rebuilding):
    // A's captured numbers must not survive into B's render pass.
    const decision = rebuildSnapshotDecision({
      isRebuilding: true,
      wasRebuilding: true,
      projectChangedThisRender: true,
    });

    expect(decision.clear).toBe(true);
    expect(decision.capture).toBe(false);
  });
});
