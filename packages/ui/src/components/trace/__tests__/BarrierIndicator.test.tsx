/**
 * BarrierIndicator tests
 *
 * Pure logic/unit tests following the RecoverStagePanel.test.tsx pattern —
 * source-inspection / function-call only (no DOM render). Convention,
 * not infra constraint: vitest + happy-dom + @testing-library/react ARE
 * wired in packages/ui as of PR-H (commits b3ca8d5f + dd1ff75c). Use
 * this pattern for syntactic / helper contracts; use the
 * GraphEnrichmentPipeline.behavioral.test.tsx pattern when the
 * contract is "what the user sees given a state snapshot".
 *
 * The 8 test cases cover:
 *   1. isBarrierStale — returns false when barrier is inactive
 *   2. isBarrierStale — returns false when age_seconds is under 3600
 *   3. isBarrierStale — returns true when age_seconds is over 3600
 *   4. isBarrierStale — returns false when age_seconds is exactly 3600 (boundary)
 *   5. isBarrierStale — returns false when age_seconds is undefined
 *   6. BarrierIndicator — returns null when barrier.active is false
 *   7. BarrierStatus type — active+reason+age shape satisfies contract
 *   8. BarrierIndicator — returns a non-null element when barrier is active
 */
import { describe, it, expect, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import type { ApiClient } from '../../../api/client';
import { isBarrierStale, BarrierIndicator, barrierGuidance } from '../BarrierIndicator';
import type { BarrierStatus } from '../../../types';

// ── Fixtures ─────────────────────────────────────────────────

const INACTIVE_BARRIER: BarrierStatus = {
  active: false,
};

const FRESH_BARRIER: BarrierStatus = {
  active: true,
  age_seconds: 120,
  reason: 'finalize in progress',
  written_at: Date.now() / 1000 - 120,
};

const STALE_BARRIER: BarrierStatus = {
  active: true,
  age_seconds: 7200, // 2 hours
  reason: 'leftover from interrupted run',
  written_at: Date.now() / 1000 - 7200,
};

const BOUNDARY_BARRIER: BarrierStatus = {
  active: true,
  age_seconds: 3600, // exactly 1h — NOT stale (must exceed threshold)
};

const NO_AGE_BARRIER: BarrierStatus = {
  active: true,
  // age_seconds intentionally omitted
  reason: 'rebuild triggered',
};

// ── isBarrierStale ───────────────────────────────────────────

describe('isBarrierStale', () => {
  // Test 1: inactive barrier is never stale
  it('returns false when barrier.active is false', () => {
    expect(isBarrierStale(INACTIVE_BARRIER)).toBe(false);
  });

  // Test 2: fresh active barrier is not stale
  it('returns false when age_seconds is under 3600', () => {
    expect(isBarrierStale(FRESH_BARRIER)).toBe(false);
  });

  // Test 3: old active barrier is stale
  it('returns true when age_seconds is over 3600', () => {
    expect(isBarrierStale(STALE_BARRIER)).toBe(true);
  });

  // Test 4: exactly 3600 is NOT stale (threshold is strictly greater than)
  it('returns false when age_seconds is exactly 3600 (boundary — not stale)', () => {
    expect(isBarrierStale(BOUNDARY_BARRIER)).toBe(false);
  });

  // Test 5: undefined age_seconds treated as 0 — not stale
  it('returns false when age_seconds is undefined', () => {
    expect(isBarrierStale(NO_AGE_BARRIER)).toBe(false);
  });
});

// ── BarrierIndicator structural ─────────────────────────────

describe('BarrierIndicator', () => {
  // Test 6: inactive barrier → null (component is a function we can call directly)
  it('returns null when barrier.active is false', () => {
    const result = BarrierIndicator({ barrier: INACTIVE_BARRIER });
    expect(result).toBeNull();
  });

  // Test 7: BarrierStatus type shape covers expected fields
  it('BarrierStatus with all optional fields satisfies the interface', () => {
    const b: BarrierStatus = {
      active: true,
      age_seconds: 300,
      reason: 'reset in progress',
      written_at: 1713369600,
    };
    expect(b.active).toBe(true);
    expect(b.age_seconds).toBe(300);
    expect(b.reason).toBe('reset in progress');
    expect(b.written_at).toBe(1713369600);
  });

  // Test 8: active barrier → BarrierIndicator returns a non-null JSX element
  it('returns a non-null React element when barrier is active', () => {
    const result = BarrierIndicator({ barrier: FRESH_BARRIER });
    expect(result).not.toBeNull();
  });

  it('keeps an interrupted rebuild visible when confirmation is incomplete', async () => {
    const apiClient = {
      rebuildRollbackPreview: vi.fn().mockResolvedValue({
        attempt_id: 'attempt-1', files: ['trace_nodes.jsonl'], conflicts: [],
        missing_evidence: ['trace_nodes.jsonl'], missing_checkpoint: true,
      }),
      confirmRebuildRollback: vi.fn().mockRejectedValue(new Error('Missing evidence; barrier retained')),
    } as unknown as ApiClient;
    const onClear = vi.fn();
    render(<BarrierIndicator
      barrier={{ active: true, reason: 'rebuild', age_seconds: 30 }}
      apiClient={apiClient} projectId="proj-1" onClear={onClear}
    />);

    fireEvent.click(screen.getByRole('button', { name: 'Restore prior data' }));
    expect(await screen.findByRole('dialog')).toHaveTextContent('trace_nodes.jsonl');
    fireEvent.click(screen.getByRole('button', { name: 'Confirm rollback' }));

    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('barrier retained'));
    expect(screen.getByTestId('pipeline-barrier-indicator')).toBeInTheDocument();
    expect(onClear).not.toHaveBeenCalled();
    expect(apiClient.confirmRebuildRollback).toHaveBeenCalledWith('proj-1', 'attempt-1');
    cleanup();
  });

  it('clears a rebuild barrier with no restore record through Keep current data', async () => {
    const apiClient = {
      rebuildRollbackPreview: vi.fn().mockResolvedValue({
        attempt_id: null, files: [], conflicts: [], missing_evidence: [], missing_checkpoint: true,
      }),
      confirmRebuildRollback: vi.fn(),
      discardRebuildAttempt: vi.fn(),
    } as unknown as ApiClient;
    const onClear = vi.fn();
    render(<BarrierIndicator
      barrier={{ active: true, reason: 'rebuild', age_seconds: 30 }}
      apiClient={apiClient} projectId="proj-1" onClear={onClear}
    />);

    fireEvent.click(screen.getByRole('button', { name: 'Restore prior data' }));
    await screen.findByRole('dialog', { name: 'No rebuild restore record' });
    fireEvent.click(screen.getByRole('button', { name: 'Keep current data' }));

    await waitFor(() => expect(onClear).toHaveBeenCalledTimes(1));
    expect(apiClient.discardRebuildAttempt).not.toHaveBeenCalled();
    cleanup();
  });
});

// ── barrierGuidance ──────────────────────────────────────────

describe('barrierGuidance', () => {
  it('returns empty string when barrier is inactive', () => {
    expect(barrierGuidance(INACTIVE_BARRIER)).toBe('');
  });

  // Phase 118 U17: copy rewritten in user-facing terms ("Resume" / "Discard"
  // / "Run again" / "Dismiss") instead of internal jargon ("barrier",
  // "selfheal", "finalize", "auto-clear", "heartbeat"). Tests assert the
  // new wording.
  it('gives reset-action guidance when a recent _reset barrier is present', () => {
    const b: BarrierStatus = { active: true, age_seconds: 120, reason: 'enrichment_reset' };
    const msg = barrierGuidance(b);
    expect(msg).toMatch(/Run Deep Enrichment/i);
    expect(msg.length).toBeGreaterThan(0);
  });

  it.each([30, 7200])('names the rebuild choices that exist (age %is)', (age) => {
    const b: BarrierStatus = { active: true, age_seconds: age, reason: 'rebuild' };
    const msg = barrierGuidance(b);
    expect(msg).toMatch(/Resume/);
    expect(msg).toMatch(/Restore prior data/);
    expect(msg).toMatch(/Keep current data/);
    expect(msg).not.toMatch(/Discard/);
  });

  it('describes interruption when reason is startup_recovery', () => {
    const b: BarrierStatus = { active: true, age_seconds: 60, reason: 'startup_recovery' };
    const msg = barrierGuidance(b);
    expect(msg).toMatch(/interrupted|server restart/i);
  });

  it('describes stalled pipeline for stale watchdog_heartbeat_stale reason', () => {
    const b: BarrierStatus = { active: true, age_seconds: 9000, reason: 'watchdog_heartbeat_stale' };
    const msg = barrierGuidance(b);
    expect(msg).toMatch(/stalled|abandoned|hour/i);
    expect(msg).toMatch(/Run|Discard/i);
  });
});
