"""Phase 145 T3 — pytest coverage for tools.phase145_uat.run_session.

Covers:
    - parse_iter_result over real fixture files (no I/O mocking — per
      feedback_test_full_import_chain.md, the seam under test (filesystem
      read) is exercised real).
    - render_scorecard over synthetic manifests (pass-only, mixed, empty).
    - SessionManifest JSON round-trip.
    - is_completed pre/post-condition.
    - daemon_healthy failure path (no daemon needed; we hit a guaranteed
      unreachable URL).
    - persist_manifest atomic write semantics.

NOT covered here (deferred to integration runs against HomeColab):
    - run_one_iter subprocess invocation — needs a real playwright_smoke
      install + a live daemon. Smoke-tested via the end-to-end session
      run that produces SCORECARD_uat_baseline_*.md per T4.
    - The new playwright_smoke --refresh-at-secs / --update-at-secs flags
      end-to-end. Argparse smoke-test below catches the obvious mis-wires.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from tools.phase145_uat.run_session import (
    INV_TO_FINDING,
    OPERATIONS,
    OP_BY_ID,
    SHIPPED_INVARIANTS,
    IterResult,
    SessionManifest,
    _CANCELLABLE_PHASES,
    _NOTES_MAX_LEN,
    _TERMINAL_PHASES,
    _clip_notes,
    _md_cell,
    _resolve_evidence_paths,
    _summarise_event_kind,
    cancel_and_quiesce,
    daemon_healthy,
    is_completed,
    parse_iter_result,
    persist_manifest,
    project_pipeline_ready,
    render_scorecard,
    wait_for_pipeline_idle,
)

from tools.playwright_smoke import (
    _NON_RUNNING_PHASES,
    _VERDICT_ELIGIBLE_PHASES,
    _advance_scheduled_actions,
    is_any_running,
)
from tools.phase145_uat.invariants import ACTIVE_PIPELINE_PHASES, ALL_INVARIANTS, GROUPS


# ── Fixture builders ──────────────────────────────────────────────


def _write_smoke_output(
    base: Path,
    *,
    mode: str,
    summary: dict,
    events: list[dict],
) -> Path:
    """Mimic playwright_smoke's per-iteration output tree on disk.

    Returns the `run_<ts>` dir that parse_iter_result expects to receive.
    """
    run_dir = base / "run_20260622T120000Z"
    mode_dir = run_dir / mode
    mode_dir.mkdir(parents=True, exist_ok=True)
    (mode_dir / "summary.json").write_text(json.dumps(summary))
    with (mode_dir / "events.jsonl").open("w") as f:
        for ev in events:
            f.write(json.dumps(ev) + "\n")
    return run_dir


def _op(op_id: str):
    return OP_BY_ID[op_id]


# ── parse_iter_result ─────────────────────────────────────────────


class TestParseIterResult:
    def test_clean_pass_marks_every_invariant_passing(self, tmp_path):
        op = _op("Op-1")
        run_dir = _write_smoke_output(
            tmp_path,
            mode=op.smoke_mode,
            summary={"mode": "rebuild", "pass": True,
                     "started_at": 1_750_000_000.0, "ended_at": 1_750_000_300.0,
                     "desync_count": 0, "anomaly_count": 0,
                     "invariant_failure_count": 0, "error_count": 0,
                     "stages_seen": ["structural"], "trigger_reason": "",
                     "notes": []},
            events=[
                {"ts": 1_750_000_010.0, "kind": "stage-start", "stage": "structural"},
            ],
        )
        r = parse_iter_result(op, 1, run_dir)
        assert r.status == "pass"
        assert r.invariants == {k: True for k in SHIPPED_INVARIANTS}
        assert r.failures == []
        assert r.started_at.startswith("2025-06-15")  # UTC ISO from epoch
        assert r.ended_at  # populated

    def test_invariant_failure_flips_specific_inv_to_false(self, tmp_path):
        op = _op("Op-3")
        run_dir = _write_smoke_output(
            tmp_path,
            mode=op.smoke_mode,
            summary={"mode": "rebuild", "pass": False,
                     "started_at": 1_750_000_000.0, "ended_at": 1_750_000_300.0,
                     "desync_count": 0, "anomaly_count": 0,
                     "invariant_failure_count": 1, "error_count": 0,
                     "stages_seen": ["enrichment"], "trigger_reason": "",
                     "notes": []},
            events=[
                {"ts": 1_750_000_040.0, "kind": "invariant_failure",
                 "invariant_id": "I13", "label": "current-stage decoration",
                 "evidence": {"group": "deep_enrichment", "marked_count": 0}},
            ],
        )
        r = parse_iter_result(op, 2, run_dir)
        assert r.status == "fail"
        assert r.invariants["I13"] is False
        assert r.invariants["I1"] is True
        assert r.invariants["I2"] is True
        assert r.invariants["I3"] is True
        assert len(r.failures) == 1
        assert r.failures[0]["invariant_id"] == "I13"
        assert r.failures[0]["count"] == 1
        assert r.failures[0]["first_evidence"]["group"] == "deep_enrichment"

    def test_multiple_failures_for_same_invariant_counted(self, tmp_path):
        op = _op("Op-4")
        run_dir = _write_smoke_output(
            tmp_path,
            mode=op.smoke_mode,
            summary={"mode": "rebuild", "pass": False,
                     "started_at": 1_750_000_000.0, "ended_at": 1_750_000_400.0,
                     "desync_count": 0, "anomaly_count": 0,
                     "invariant_failure_count": 3, "error_count": 0,
                     "stages_seen": [], "trigger_reason": "", "notes": []},
            events=[
                {"ts": 1, "kind": "invariant_failure", "invariant_id": "I3",
                 "label": "downstream not complete", "evidence": {"k": 1}},
                {"ts": 2, "kind": "invariant_failure", "invariant_id": "I3",
                 "label": "downstream not complete", "evidence": {"k": 2}},
                {"ts": 3, "kind": "invariant_failure", "invariant_id": "I1",
                 "label": "one running row per group", "evidence": {"k": 3}},
            ],
        )
        r = parse_iter_result(op, 1, run_dir)
        assert r.invariants["I3"] is False
        assert r.invariants["I1"] is False
        assert r.invariants["I2"] is True
        assert r.invariants["I13"] is True
        # Sorted alphabetically by invariant_id ⇒ I1 first.
        assert [f["invariant_id"] for f in r.failures] == ["I1", "I3"]
        # First evidence is the EARLIEST event for that invariant
        # (preserves chronological insight, e.g. "this is the moment it
        # first broke" rather than "this is the latest re-observation").
        i3 = next(f for f in r.failures if f["invariant_id"] == "I3")
        assert i3["count"] == 2
        assert i3["first_evidence"] == {"k": 1}

    def test_missing_summary_returns_error_status(self, tmp_path):
        op = _op("Op-1")
        # Create the mode dir but no summary.json.
        (tmp_path / "run_x" / op.smoke_mode).mkdir(parents=True)
        r = parse_iter_result(op, 1, tmp_path / "run_x")
        assert r.status == "error"
        assert "missing summary" in r.notes
        # Invariants default to all-True so the row is not misread as a
        # silent invariant failure ("error" status carries the signal).
        assert r.invariants == {k: True for k in SHIPPED_INVARIANTS}

    def test_malformed_summary_returns_error_status(self, tmp_path):
        op = _op("Op-1")
        run_dir = tmp_path / "run_y"
        (run_dir / op.smoke_mode).mkdir(parents=True)
        (run_dir / op.smoke_mode / "summary.json").write_text("{not json")
        r = parse_iter_result(op, 1, run_dir)
        assert r.status == "error"
        assert "parse error" in r.notes

    def test_malformed_event_line_is_skipped_not_fatal(self, tmp_path):
        op = _op("Op-2")
        mode_dir = tmp_path / "run_z" / op.smoke_mode
        mode_dir.mkdir(parents=True)
        (mode_dir / "summary.json").write_text(json.dumps({
            "mode": "incremental", "pass": True,
            "started_at": 1.0, "ended_at": 2.0,
            "desync_count": 0, "anomaly_count": 0,
            "invariant_failure_count": 0, "error_count": 0,
            "stages_seen": [], "trigger_reason": "", "notes": [],
        }))
        (mode_dir / "events.jsonl").write_text(
            "not json\n"
            "\n"  # blank line
            + json.dumps({"kind": "note"}) + "\n"
            + json.dumps({"kind": "invariant_failure", "invariant_id": "I1",
                          "evidence": {"x": 1}}) + "\n"
        )
        r = parse_iter_result(op, 1, tmp_path / "run_z")
        # Malformed line ignored; valid invariant_failure picked up; pass
        # flipped to fail due to invariant failure event.
        assert r.status == "fail"
        assert r.invariants["I1"] is False

    def test_invariant_failure_event_with_missing_id_is_skipped(self, tmp_path):
        op = _op("Op-1")
        run_dir = _write_smoke_output(
            tmp_path,
            mode=op.smoke_mode,
            summary={"mode": "rebuild", "pass": True,
                     "started_at": 1.0, "ended_at": 2.0,
                     "desync_count": 0, "anomaly_count": 0,
                     "invariant_failure_count": 0, "error_count": 0,
                     "stages_seen": [], "trigger_reason": "", "notes": []},
            events=[
                {"kind": "invariant_failure", "evidence": {}},  # no invariant_id
            ],
        )
        r = parse_iter_result(op, 1, run_dir)
        assert r.failures == []
        assert all(r.invariants.values())


# ── parse_iter_result — error/desync evidence in notes (§9.3 #17) ─


class TestParseIterResultSurfacesErrorEvidence:
    """§9.3 #17 reframe — bare-fail rows in the post-I3-fix SCORECARD looked
    like `status=FAIL, I1/I2/I3/I13 ✓✓✓✓, notes='cancel-quiesce: already
    idle'`. Reading the original starter prompt suggested rc-vs-summary
    mismatch; the actual evidence (events.jsonl walk) showed THREE distinct
    real failures hiding in plain sight:

      - Op-1 iter 1: 3 desync events (no matching invariant in shipped set)
      - Op-2 iter 3: 1 error event "409 Conflict" on /pipeline/all
      - Op-3/Op-4 (6 iters): 1 error event "timed out" on api.rebuild()

    parse_iter_result previously walked only kind="invariant_failure" so all
    three classes rendered as bare-fail. The fix surfaces error+desync event
    evidence in IterResult.notes so the SCORECARD Notes column carries
    enough signal for a reviewer to triage without opening any jsonl file.
    """

    def test_error_event_surfaced_in_notes(self, tmp_path):
        op = _op("Op-3")
        run_dir = _write_smoke_output(
            tmp_path,
            mode=op.smoke_mode,
            summary={"mode": op.smoke_mode, "started_at": 1.0, "ended_at": 2.0,
                     "pass": False, "desync_count": 0, "anomaly_count": 0,
                     "invariant_failure_count": 0, "error_count": 1,
                     "stages_seen": [], "trigger_reason": "", "notes": []},
            events=[
                {"ts": 1.5, "where": "rebuild", "detail": "timed out", "kind": "error"},
            ],
        )
        r = parse_iter_result(op, 1, run_dir)
        assert r.status == "fail"
        # All shipped invariants pass (none of them caught this) — the
        # signal must come from notes.
        assert all(r.invariants.values())
        assert "error" in r.notes.lower()
        assert "timed out" in r.notes

    def test_desync_events_surfaced_in_notes(self, tmp_path):
        op = _op("Op-1")
        run_dir = _write_smoke_output(
            tmp_path,
            mode=op.smoke_mode,
            summary={"mode": op.smoke_mode, "started_at": 1.0, "ended_at": 100.0,
                     "pass": False, "desync_count": 3, "anomaly_count": 0,
                     "invariant_failure_count": 0, "error_count": 0,
                     "stages_seen": [], "trigger_reason": "", "notes": []},
            events=[
                {"ts": 10.0, "kind": "desync", "stage": "structural",
                 "subtype": "progress_gap"},
                {"ts": 20.0, "kind": "desync", "stage": "catalogue",
                 "subtype": "progress_gap"},
                {"ts": 30.0, "kind": "desync", "stage": "knowledge",
                 "subtype": "api_running_dom_not_running"},
            ],
        )
        r = parse_iter_result(op, 1, run_dir)
        assert r.status == "fail"
        assert all(r.invariants.values())
        assert "desync" in r.notes.lower()
        # Count surfaced so the reviewer sees magnitude, not just kind.
        assert "3" in r.notes

    def test_combines_errors_and_desyncs_in_notes(self, tmp_path):
        op = _op("Op-4")
        run_dir = _write_smoke_output(
            tmp_path,
            mode=op.smoke_mode,
            summary={"mode": op.smoke_mode, "started_at": 1.0, "ended_at": 30.0,
                     "pass": False, "desync_count": 2, "anomaly_count": 0,
                     "invariant_failure_count": 0, "error_count": 1,
                     "stages_seen": [], "trigger_reason": "", "notes": []},
            events=[
                {"ts": 5.0, "kind": "desync", "stage": "structural",
                 "subtype": "progress_gap"},
                {"ts": 10.0, "kind": "desync", "stage": "catalogue",
                 "subtype": "progress_gap"},
                {"ts": 20.0, "where": "rebuild", "detail": "timed out",
                 "kind": "error"},
            ],
        )
        r = parse_iter_result(op, 1, run_dir)
        assert r.status == "fail"
        assert "error" in r.notes.lower()
        assert "desync" in r.notes.lower()

    def test_does_not_surface_evidence_when_pass_is_true(self, tmp_path):
        """A passing iter's notes must stay clean. We only walk error/desync
        events when the smoke flagged failure — otherwise warning events
        from defensive code paths would pollute clean rows.
        """
        op = _op("Op-1")
        run_dir = _write_smoke_output(
            tmp_path,
            mode=op.smoke_mode,
            summary={"mode": op.smoke_mode, "started_at": 1.0, "ended_at": 100.0,
                     "pass": True, "desync_count": 0, "anomaly_count": 0,
                     "invariant_failure_count": 0, "error_count": 0,
                     "stages_seen": [], "trigger_reason": "", "notes": []},
            events=[
                # Stray error event from a non-fatal snapshot failure that
                # the smoke chose to keep `pass=True` despite. Don't
                # surface it.
                {"ts": 5.0, "where": "snap", "detail": "screenshot failed",
                 "kind": "error"},
            ],
        )
        r = parse_iter_result(op, 1, run_dir)
        assert r.status == "pass"
        assert "error" not in (r.notes or "").lower()

    def test_long_error_detail_truncated_in_notes(self, tmp_path):
        """Tracebacks and HTTPStatusError messages can be 500+ chars and
        would blow out the markdown table width. Cap the surfaced detail.
        """
        op = _op("Op-2")
        long_detail = "HTTPStatusError(" + "x" * 600 + ")"
        run_dir = _write_smoke_output(
            tmp_path,
            mode=op.smoke_mode,
            summary={"mode": op.smoke_mode, "started_at": 1.0, "ended_at": 2.0,
                     "pass": False, "desync_count": 0, "anomaly_count": 0,
                     "invariant_failure_count": 0, "error_count": 1,
                     "stages_seen": [], "trigger_reason": "", "notes": []},
            events=[
                {"ts": 1.5, "where": "mode_runner", "detail": long_detail,
                 "kind": "error"},
            ],
        )
        r = parse_iter_result(op, 1, run_dir)
        # Detail surfaced but bounded — the test guards against the full
        # 600-char dump landing in the SCORECARD table cell.
        assert len(r.notes) <= 200

    def test_invariant_failures_take_priority_over_error_notes(self, tmp_path):
        """When a real invariant fires, the failures list already populates
        the Notes column. Don't double-up by also writing the raw error/
        desync evidence — the invariant evidence is the authoritative
        signal and the failures list is what gets summarized.
        """
        op = _op("Op-1")
        run_dir = _write_smoke_output(
            tmp_path,
            mode=op.smoke_mode,
            summary={"mode": op.smoke_mode, "started_at": 1.0, "ended_at": 100.0,
                     "pass": False, "desync_count": 1, "anomaly_count": 0,
                     "invariant_failure_count": 1, "error_count": 0,
                     "stages_seen": [], "trigger_reason": "", "notes": []},
            events=[
                {"ts": 5.0, "kind": "desync", "stage": "structural",
                 "subtype": "progress_gap"},
                {"ts": 10.0, "kind": "invariant_failure", "invariant_id": "I3",
                 "label": "intra-group stale-leak",
                 "evidence": {"stage": "atlas"}},
            ],
        )
        r = parse_iter_result(op, 1, run_dir)
        assert r.invariants["I3"] is False
        # failures list populated — the SCORECARD renderer uses
        # _summarise_failures for the Notes cell when notes is empty, so
        # leaving notes empty is the right behavior.
        assert any(f["invariant_id"] == "I3" for f in r.failures)
        # No need to also dump the raw desync into notes — the invariant
        # surface is authoritative.
        assert r.notes == "" or "desync" not in r.notes.lower()


# ── render_scorecard ──────────────────────────────────────────────


def _manifest_with(results: list[IterResult]) -> SessionManifest:
    m = SessionManifest(
        session_id="2026-06-22T120000Z",
        project_id="proj-uuid",
        iterations=3,
        operations=[op.id for op in OPERATIONS],
        api_url="http://localhost:8400",
        dashboard_url="http://localhost:5174",
        out_root="tests/eval/ui_smoke",
    )
    m.completed = results
    return m


class TestRenderScorecard:
    def test_header_and_table_columns_present_on_empty_run(self):
        m = _manifest_with([])
        md = render_scorecard(m, today="2026-06-22")
        assert "# Phase 145 UAT Scorecard — 2026-06-22" in md
        assert "**Project:** `proj-uuid`" in md
        assert "**Iterations per op:** 3" in md
        assert f"**Iterations recorded:** 0/{3 * len(OPERATIONS)} (partial)" in md
        assert "NOTE: partial session" in md
        assert "Status legend:" in md
        assert "| Op | Iter | Status | I1 | I2 | I3 | I13 | I14 | I15 | Notes |" in md
        assert "|---|---:|:--:|:--:|:--:|:--:|:--:|:--:|:--:|---|" in md
        # No iterations recorded ⇒ explicit "none yet" fallback.
        assert "No iterations recorded yet" in md

    def test_pass_row_renders_with_checkmarks(self):
        m = _manifest_with([
            IterResult(op_id="Op-1", iter_num=1, run_dir="/tmp/run_a",
                       status="pass", invariants={k: True for k in SHIPPED_INVARIANTS}),
        ])
        md = render_scorecard(m, today="2026-06-22")
        assert "| Op-1 Rebuild All clean | 1 | pass | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | clean |" in md

    def test_fail_row_renders_with_x_and_failure_summary(self):
        m = _manifest_with([
            IterResult(
                op_id="Op-3", iter_num=2, run_dir="/tmp/run_b",
                status="fail",
                invariants={"I1": True, "I2": True, "I3": True, "I13": False},
                failures=[{"invariant_id": "I13", "count": 4,
                           "first_evidence": {"group": "deep_enrichment"}}],
            ),
        ])
        md = render_scorecard(m, today="2026-06-22")
        assert "| Op-3 Mid-rebuild refresh | 2 | FAIL |" in md
        assert "✓ | ✓ | ✓ | ✗" in md
        assert "I13 ×4" in md
        # Mapped-to-findings row also emitted.
        assert "Op-3 iter 2 I13" in md
        assert INV_TO_FINDING["I13"] in md

    def test_every_registered_invariant_maps_to_a_finding(self):
        # An invariant_failure's id comes from the events log, not from
        # SHIPPED_INVARIANTS, so every registered invariant needs a mapping
        # or its "Mapped to findings" row reads "?" (Phase 145 M1, I16).
        registered = {fn.__name__.split("_", 1)[0] for fn in ALL_INVARIANTS}
        assert registered <= set(INV_TO_FINDING)
        m = _manifest_with([
            IterResult(
                op_id="Op-1", iter_num=1, run_dir="/tmp/run_c", status="fail",
                invariants=dict.fromkeys(SHIPPED_INVARIANTS, True),
                failures=[{"invariant_id": "I16", "count": 2,
                           "first_evidence": {"stage_id": "antibodies"}}],
            ),
        ])
        md = render_scorecard(m, today="2026-06-22")
        assert f"| Op-1 iter 1 I16 | {INV_TO_FINDING['I16']} |" in md

    def test_trends_emit_per_op_per_invariant_failure_rate(self):
        m = _manifest_with([
            IterResult(op_id="Op-4", iter_num=1, run_dir="/r1", status="fail",
                       invariants={"I1": False, "I2": True, "I3": True, "I13": True}),
            IterResult(op_id="Op-4", iter_num=2, run_dir="/r2", status="fail",
                       invariants={"I1": False, "I2": True, "I3": True, "I13": True}),
            IterResult(op_id="Op-4", iter_num=3, run_dir="/r3", status="pass",
                       invariants={"I1": True, "I2": True, "I3": True, "I13": True}),
        ])
        md = render_scorecard(m, today="2026-06-22")
        assert "Op-4 I1" in md
        assert "2/3 (66.7%)" in md

    def test_skipped_and_errored_iters_surface_in_trends(self):
        m = _manifest_with([
            IterResult(op_id="Op-1", iter_num=1, run_dir="", status="skipped",
                       invariants={k: True for k in SHIPPED_INVARIANTS},
                       notes="daemon down"),
            IterResult(op_id="Op-1", iter_num=2, run_dir="", status="error",
                       invariants={k: True for k in SHIPPED_INVARIANTS},
                       notes="subprocess timeout"),
        ])
        md = render_scorecard(m, today="2026-06-22")
        # Trend denominator is PLANNED iters (3), not observed (2),
        # so a partial session doesn't silently understate severity.
        assert "1/3 iter(s) skipped" in md
        assert "1/3 iter(s) errored" in md

    def test_rows_sorted_by_op_then_iter(self):
        m = _manifest_with([
            IterResult(op_id="Op-4", iter_num=2, run_dir="/r", status="pass",
                       invariants={k: True for k in SHIPPED_INVARIANTS}),
            IterResult(op_id="Op-1", iter_num=3, run_dir="/r", status="pass",
                       invariants={k: True for k in SHIPPED_INVARIANTS}),
            IterResult(op_id="Op-1", iter_num=1, run_dir="/r", status="pass",
                       invariants={k: True for k in SHIPPED_INVARIANTS}),
        ])
        md = render_scorecard(m, today="2026-06-22")
        # Find the row lines in order; Op-1/1 < Op-1/3 < Op-4/2.
        op1_iter1 = md.index("| Op-1 Rebuild All clean | 1 |")
        op1_iter3 = md.index("| Op-1 Rebuild All clean | 3 |")
        op4_iter2 = md.index("| Op-4 Update during Rebuild | 2 |")
        assert op1_iter1 < op1_iter3 < op4_iter2


# ── SessionManifest round-trip ────────────────────────────────────


class TestSessionManifest:
    def test_to_json_then_from_json_preserves_completed(self):
        m = SessionManifest(
            session_id="sid",
            project_id="pid",
            iterations=3,
            operations=["Op-1", "Op-2"],
            api_url="u",
            dashboard_url="d",
            out_root="o",
            completed=[
                IterResult(op_id="Op-1", iter_num=1, run_dir="/r",
                           status="pass",
                           invariants={"I1": True, "I2": True, "I3": True, "I13": True},
                           failures=[],
                           started_at="2026-06-22T12:00:00+00:00",
                           ended_at="2026-06-22T12:05:00+00:00"),
                IterResult(op_id="Op-2", iter_num=1, run_dir="/r2",
                           status="fail",
                           invariants={"I1": False, "I2": True, "I3": True, "I13": True},
                           failures=[{"invariant_id": "I1", "count": 1,
                                      "first_evidence": {"x": 1}}]),
            ],
        )
        roundtrip = SessionManifest.from_json(json.loads(json.dumps(m.to_json())))
        assert roundtrip.session_id == "sid"
        assert roundtrip.iterations == 3
        assert roundtrip.operations == ["Op-1", "Op-2"]
        assert len(roundtrip.completed) == 2
        assert roundtrip.completed[1].failures[0]["first_evidence"] == {"x": 1}


# ── is_completed ─────────────────────────────────────────────────


class TestIsCompleted:
    def test_returns_true_for_any_terminal_status(self):
        m = _manifest_with([
            IterResult(op_id="Op-1", iter_num=1, run_dir="", status="pass",
                       invariants={k: True for k in SHIPPED_INVARIANTS}),
            IterResult(op_id="Op-1", iter_num=2, run_dir="", status="fail",
                       invariants={k: True for k in SHIPPED_INVARIANTS}),
            IterResult(op_id="Op-1", iter_num=3, run_dir="", status="skipped",
                       invariants={k: True for k in SHIPPED_INVARIANTS}),
            IterResult(op_id="Op-1", iter_num=4, run_dir="", status="error",
                       invariants={k: True for k in SHIPPED_INVARIANTS}),
        ])
        for n in (1, 2, 3, 4):
            assert is_completed(m, "Op-1", n) is True
        assert is_completed(m, "Op-1", 5) is False
        assert is_completed(m, "Op-2", 1) is False


# ── persist_manifest ─────────────────────────────────────────────


class TestPersistManifest:
    def test_writes_via_tmpfile_then_rename(self, tmp_path):
        m = _manifest_with([])
        target = tmp_path / "session.json"
        persist_manifest(m, target)
        assert target.is_file()
        loaded = json.loads(target.read_text())
        assert loaded["session_id"] == "2026-06-22T120000Z"
        # No leftover tmp.
        assert not (tmp_path / "session.json.tmp").exists()

    def test_overwrites_existing_atomically(self, tmp_path):
        m1 = _manifest_with([
            IterResult(op_id="Op-1", iter_num=1, run_dir="/r", status="pass",
                       invariants={k: True for k in SHIPPED_INVARIANTS}),
        ])
        target = tmp_path / "session.json"
        persist_manifest(m1, target)
        m1.completed.append(IterResult(
            op_id="Op-1", iter_num=2, run_dir="/r", status="fail",
            invariants={k: True for k in SHIPPED_INVARIANTS},
        ))
        persist_manifest(m1, target)
        loaded = json.loads(target.read_text())
        assert len(loaded["completed"]) == 2


# ── daemon_healthy failure path ──────────────────────────────────


class TestDaemonHealthyFailure:
    def test_returns_false_for_unreachable_url(self):
        # Port 0 is documented to be reserved; httpx surfaces this as
        # a connection error, which the helper coerces to False.
        assert daemon_healthy("http://127.0.0.1:1", timeout=0.5) is False

    def test_returns_false_on_garbage_url(self):
        assert daemon_healthy("http://not-a-real-host.invalid", timeout=0.5) is False


# ── playwright_smoke CLI smoke (argparse only — no daemon) ───────


class TestPlaywrightSmokeFlagsParse:
    def test_help_lists_new_flags(self):
        r = subprocess.run(
            [sys.executable, "-m", "tools.playwright_smoke", "--help"],
            capture_output=True, text=True, check=True,
        )
        assert "--refresh-at-secs" in r.stdout
        assert "--update-at-secs" in r.stdout

    def test_unknown_mode_returns_2_without_invoking_browser(self):
        # Catches an accidental break of the mode-allowlist when the
        # new T3 flags were threaded through.
        r = subprocess.run(
            [sys.executable, "-m", "tools.playwright_smoke",
             "--project-id", "x", "--modes", "bogus"],
            capture_output=True, text=True,
        )
        assert r.returncode == 2
        assert "unknown modes" in r.stderr

    def test_refresh_flag_with_non_rebuild_mode_is_fatal(self):
        # T3 Lens C #6 (in-drop fix): scheduled-action flags with a mode
        # that doesn't honour them are a hard error, not a silent skip.
        # Use --api-url at a guaranteed-down port so this test is
        # deterministic regardless of whether the user has a daemon
        # running on :8400 (Lens D #2 fix).
        r = subprocess.run(
            [sys.executable, "-m", "tools.playwright_smoke",
             "--project-id", "00000000-0000-0000-0000-000000000000",
             "--api-url", "http://127.0.0.1:1",
             "--modes", "incremental",
             "--refresh-at-secs", "5"],
            capture_output=True, text=True,
            timeout=10,
        )
        assert r.returncode == 2
        assert "only fire during `rebuild`" in r.stderr


# ── _advance_scheduled_actions (playwright_smoke pure helper) ────


class TestAdvanceScheduledActions:
    def test_no_action_when_both_at_secs_none(self):
        new_r, new_u, actions = _advance_scheduled_actions(
            elapsed=100.0,
            refresh_at_secs=None, update_at_secs=None,
            refresh_fired=False, update_fired=False,
        )
        assert (new_r, new_u, actions) == (False, False, [])

    def test_no_action_before_at_secs(self):
        new_r, new_u, actions = _advance_scheduled_actions(
            elapsed=5.0,
            refresh_at_secs=30.0, update_at_secs=10.0,
            refresh_fired=False, update_fired=False,
        )
        assert (new_r, new_u, actions) == (False, False, [])

    def test_fires_at_threshold(self):
        new_r, new_u, actions = _advance_scheduled_actions(
            elapsed=30.0,
            refresh_at_secs=30.0, update_at_secs=None,
            refresh_fired=False, update_fired=False,
        )
        assert (new_r, new_u, actions) == (True, False, ["refresh"])

    def test_does_not_refire_after_emitted(self):
        new_r, new_u, actions = _advance_scheduled_actions(
            elapsed=60.0,
            refresh_at_secs=30.0, update_at_secs=None,
            refresh_fired=True, update_fired=False,
        )
        assert (new_r, new_u, actions) == (True, False, [])

    def test_same_tick_fires_refresh_before_update(self):
        new_r, new_u, actions = _advance_scheduled_actions(
            elapsed=20.0,
            refresh_at_secs=10.0, update_at_secs=15.0,
            refresh_fired=False, update_fired=False,
        )
        # Both eligible on this tick; refresh first so the next page
        # operations land on the reloaded DOM, not the pre-reload one.
        assert actions == ["refresh", "update"]
        assert (new_r, new_u) == (True, True)

    def test_independent_eligibility(self):
        # refresh already done, update due now
        new_r, new_u, actions = _advance_scheduled_actions(
            elapsed=25.0,
            refresh_at_secs=10.0, update_at_secs=20.0,
            refresh_fired=True, update_fired=False,
        )
        assert actions == ["update"]
        assert (new_r, new_u) == (True, True)


# ── _md_cell escape ─────────────────────────────────────────────


class TestMdCellEscape:
    def test_none_returns_empty_string(self):
        assert _md_cell(None) == ""

    def test_non_string_coerced(self):
        assert _md_cell(42) == "42"

    def test_pipe_is_escaped(self):
        assert _md_cell("a | b") == "a \\| b"

    def test_newline_collapses(self):
        # Python tracebacks always include \n; stripping them is the
        # whole point of the helper (Lens B Tier-1).
        cell = _md_cell("Traceback (most recent call last):\n  File ...")
        assert "\n" not in cell
        assert " · " in cell

    def test_carriage_return_stripped(self):
        assert "\r" not in _md_cell("a\r\nb")

    def test_no_change_for_normal_text(self):
        assert _md_cell("clean cell") == "clean cell"


class TestMdCellInScorecard:
    def test_newline_in_notes_does_not_break_table(self):
        # Real-world reproduction: subprocess stderr tail from a Python
        # traceback. Before _md_cell, this would terminate the row and
        # corrupt every subsequent table line.
        m = _manifest_with([
            IterResult(
                op_id="Op-1", iter_num=1, run_dir="", status="error",
                invariants={k: True for k in SHIPPED_INVARIANTS},
                notes="rc=124: TIMEOUT after 900s\nstderr tail: stuck in stage_start",
            ),
            IterResult(
                op_id="Op-1", iter_num=2, run_dir="", status="pass",
                invariants={k: True for k in SHIPPED_INVARIANTS},
            ),
        ])
        md = render_scorecard(m, today="2026-06-22")
        # Every row in the Results section should be on a single line.
        results_section = md.split("## Results")[1].split("## Rolled-up trends")[0]
        row_lines = [line for line in results_section.splitlines() if line.startswith("| Op-")]
        assert len(row_lines) == 2  # iter 1 and iter 2 both present
        assert all("\n" not in line for line in row_lines)
        # The escaped newline shows up as ` · `.
        assert any(" · " in line for line in row_lines)

    def test_pipe_in_notes_does_not_split_cell(self):
        m = _manifest_with([
            IterResult(
                op_id="Op-1", iter_num=1, run_dir="", status="error",
                invariants={k: True for k in SHIPPED_INVARIANTS},
                notes="stderr: cmd|grep failed",
            ),
        ])
        md = render_scorecard(m, today="2026-06-22")
        row = [line for line in md.splitlines() if line.startswith("| Op-1")][0]
        # Op, Iter, Status, one column per shipped invariant, Notes: the
        # unescaped `|` count is one more than the column count.
        # Escaping the embedded `|` is what keeps the count right.
        columns = 4 + len(SHIPPED_INVARIANTS)
        assert row.count("|") - row.count("\\|") == columns + 1


# ── Partial-session banner + bare-fail trend (Lens A #4, B #2) ───


class TestPartialSessionRendering:
    def test_partial_banner_appears_when_some_iters_missing(self):
        m = _manifest_with([
            IterResult(op_id="Op-1", iter_num=1, run_dir="/r", status="pass",
                       invariants={k: True for k in SHIPPED_INVARIANTS}),
        ])
        md = render_scorecard(m, today="2026-06-22")
        # 1 of (3 iters × len(OPERATIONS)) planned — derived, not
        # hardcoded, so the op matrix can grow (Op-5 did).
        assert f"**Iterations recorded:** 1/{3 * len(OPERATIONS)} (partial)" in md
        assert "NOTE: partial session" in md

    def test_complete_session_marker_when_all_iters_recorded(self):
        results = []
        for op in OPERATIONS:
            for n in range(1, 4):  # 3 iters per op
                results.append(IterResult(
                    op_id=op.id, iter_num=n, run_dir=f"/r/{op.id}/{n}",
                    status="pass",
                    invariants={k: True for k in SHIPPED_INVARIANTS},
                ))
        m = _manifest_with(results)
        md = render_scorecard(m, today="2026-06-22")
        total = 3 * len(OPERATIONS)
        assert f"**Iterations recorded:** {total}/{total} (complete)" in md
        assert "NOTE: partial session" not in md

    def test_trends_use_planned_denominator_on_partial(self):
        m = _manifest_with([
            # Only 1 of 3 iters for Op-1 recorded; that one failed I3.
            IterResult(op_id="Op-1", iter_num=1, run_dir="/r", status="fail",
                       invariants={"I1": True, "I2": True, "I3": False, "I13": True}),
        ])
        md = render_scorecard(m, today="2026-06-22")
        # Denominator must be 3 (planned), not 1 (observed).
        assert "1/3" in md
        # Suffix names the actual sample size so the reader knows the trend
        # has only one data point.
        assert "observed 1/3" in md


class TestBareFailNoFailuresTrend:
    def test_status_fail_with_empty_failures_surfaces_in_trends(self):
        # An iter where smoke returned pass=False but no invariant_failure
        # event was logged (e.g. settle-timeout). Without Lens B #2 fix,
        # the trends section would say "All recorded iterations passed
        # every invariant" while the Results table shows FAIL.
        m = _manifest_with([
            IterResult(op_id="Op-2", iter_num=1, run_dir="/r", status="fail",
                       invariants={k: True for k in SHIPPED_INVARIANTS},
                       failures=[],  # critically: no per-invariant evidence
                       notes="watch_until_idle timeout"),
        ])
        md = render_scorecard(m, today="2026-06-22")
        assert "1/3 iter(s) failed without invariant evidence" in md
        assert "All recorded iterations passed every invariant" not in md


# ── Evidence path resolution (Lens B #4) ─────────────────────────


class TestResolveEvidencePaths:
    def test_returns_concrete_files_when_present(self, tmp_path):
        mode_dir = tmp_path / "rebuild"
        mode_dir.mkdir()
        (mode_dir / "003_invariant_I13_FAIL.png").write_bytes(b"\x89PNG")
        (mode_dir / "008_invariant_I13_FAIL.png").write_bytes(b"\x89PNG")
        (mode_dir / "005_invariant_I1_FAIL.png").write_bytes(b"\x89PNG")
        paths = _resolve_evidence_paths(str(tmp_path), "rebuild", "I13")
        assert len(paths) == 2
        # Sorted means deterministic doc output.
        assert paths[0].name == "003_invariant_I13_FAIL.png"

    def test_returns_empty_when_run_dir_missing(self, tmp_path):
        # run_dir from an iter that errored before snap fired.
        assert _resolve_evidence_paths(str(tmp_path / "ghost"), "rebuild", "I1") == []

    def test_returns_empty_when_no_matching_screenshots(self, tmp_path):
        (tmp_path / "rebuild").mkdir()
        assert _resolve_evidence_paths(str(tmp_path), "rebuild", "I3") == []

    def test_render_falls_back_to_pattern_when_no_files(self, tmp_path):
        m = _manifest_with([
            IterResult(
                op_id="Op-3", iter_num=1, run_dir=str(tmp_path / "ghost"),
                status="fail",
                invariants={"I1": True, "I2": True, "I3": True, "I13": False},
                failures=[{"invariant_id": "I13", "count": 1,
                           "first_evidence": {}}],
            ),
        ])
        md = render_scorecard(m, today="2026-06-22")
        assert "_(pattern; no files on disk)_" in md


# ── Health probe failure paths ──────────────────────────────────


class TestProjectPipelineReadyFailure:
    def test_returns_false_for_unreachable_url(self):
        assert project_pipeline_ready("http://127.0.0.1:1", "any-pid", timeout=0.5) is False


# ── cancel + quiesce (Lens A #1 Tier-1) ─────────────────────────


class TestCancelAndQuiesce:
    def test_returns_false_and_detail_when_daemon_down(self):
        # Daemon unreachable → _pipeline_snapshot returns all-empty →
        # targets is [] → wait_for_pipeline_idle times out → False
        # with "no active groups visible; still not idle" detail.
        # (Pre-fix: detail said "cancel post failed" because the helper
        # tried to post regardless of state; now it short-circuits when
        # snapshot has no active phases.)
        quiesced, detail = cancel_and_quiesce(
            "http://127.0.0.1:1", "any-pid", max_seconds=0.2,
        )
        assert quiesced is False
        assert "no active groups visible" in detail
        assert "still not idle" in detail

    def test_posts_correct_body_for_each_running_group(self, monkeypatch):
        """Body-shape regression test for PROPOSAL §9.1 cancel-quiesce
        empty-body false-negative.

        The bug: original cancel_and_quiesce posted with no body, hitting
        `/pipeline/cancel`'s `CancelRequest` validator and returning a
        silent 400. Pipeline kept running; harness moved on; next iter
        409'd on /rebuild and read ERR. This test verifies the post body
        is now `{group, reason}` for every group identified as running.
        """
        import tools.phase145_uat.run_session as rs

        captured: list[dict] = []
        snapshot_calls: list[int] = [0]

        class FakeResp:
            def __init__(self, code: int = 200, body: dict | None = None):
                self.status_code = code
                self._body = body if body is not None else {"data": {}}
            def json(self):
                return self._body

        def fake_get(url, *, timeout=None, **kw):  # noqa: ARG001
            assert "/pipeline/status" in url
            snapshot_calls[0] += 1
            if snapshot_calls[0] == 1:
                # Initial snapshot: deep_enrichment running, fast_sync
                # completed, finalize null. Cancel target list = [
                # "deep_enrichment"].
                return FakeResp(200, {"data": {
                    "fast_sync": {"phase": "completed"},
                    "deep_enrichment": {"phase": "running"},
                    "finalize": None,
                }})
            # Subsequent polls (from wait_for_pipeline_idle): idle.
            return FakeResp(200, {"data": {
                "fast_sync": {"phase": "completed"},
                "deep_enrichment": {"phase": "cancelled"},
                "finalize": None,
            }})

        def fake_post(url, *, json=None, timeout=None, **kw):  # noqa: ARG001
            captured.append({"url": url, "json": json})
            return FakeResp(200)

        monkeypatch.setattr(rs.httpx, "get", fake_get)
        monkeypatch.setattr(rs.httpx, "post", fake_post)

        quiesced, detail = rs.cancel_and_quiesce("http://x", "pid", max_seconds=1.0)

        assert quiesced is True
        assert len(captured) == 1
        assert captured[0]["url"].endswith("/projects/pid/pipeline/cancel")
        assert captured[0]["json"] == {
            "group": "deep_enrichment",
            "reason": "uat_session_cleanup",
        }
        assert "deep_enrichment:cancelled" in detail

    def test_treats_409_not_running_as_already_stopped(self, monkeypatch):
        """409 NOT_RUNNING is a fine outcome (group quiesced between our
        snapshot read and our cancel post). It must NOT be classified as
        a cancel error — the runner needs to know "already-stopped" so it
        can continue without flagging the iter as failed-cleanup.
        """
        import tools.phase145_uat.run_session as rs

        class FakeResp:
            def __init__(self, code: int = 200, body: dict | None = None):
                self.status_code = code
                self._body = body if body is not None else {"data": {}}
            def json(self):
                return self._body

        def fake_get(url, *, timeout=None, **kw):  # noqa: ARG001
            return FakeResp(200, {"data": {
                "fast_sync": {"phase": "running"},
                "deep_enrichment": None,
                "finalize": None,
            }})

        def fake_post(url, *, json=None, timeout=None, **kw):  # noqa: ARG001
            return FakeResp(409, {"error": {"code": "NOT_RUNNING"}})

        monkeypatch.setattr(rs.httpx, "get", fake_get)
        monkeypatch.setattr(rs.httpx, "post", fake_post)

        # Patch wait_for_pipeline_idle to return True instantly so we
        # don't burn budget on a fake-still-running snapshot.
        monkeypatch.setattr(rs, "wait_for_pipeline_idle", lambda *a, **k: True)

        quiesced, detail = rs.cancel_and_quiesce("http://x", "pid", max_seconds=0.5)
        assert quiesced is True
        assert "fast_sync:already-stopped" in detail
        assert "cancel-err" not in detail

    def test_cancels_every_active_group_in_snapshot(self, monkeypatch):
        """If multiple groups are simultaneously active (e.g. fast_sync
        running + deep_enrichment queued), every one of them needs a
        cancel post. Verifies the loop visits all targets rather than
        bailing after the first.
        """
        import tools.phase145_uat.run_session as rs

        class FakeResp:
            def __init__(self, code: int = 200, body: dict | None = None):
                self.status_code = code
                self._body = body if body is not None else {"data": {}}
            def json(self):
                return self._body

        def fake_get(url, *, timeout=None, **kw):  # noqa: ARG001
            return FakeResp(200, {"data": {
                "fast_sync": {"phase": "running"},
                "deep_enrichment": {"phase": "queued"},
                "finalize": {"phase": "queued"},
            }})

        captured_groups: list[str] = []
        def fake_post(url, *, json=None, timeout=None, **kw):  # noqa: ARG001
            captured_groups.append(json["group"])
            return FakeResp(200)

        monkeypatch.setattr(rs.httpx, "get", fake_get)
        monkeypatch.setattr(rs.httpx, "post", fake_post)
        monkeypatch.setattr(rs, "wait_for_pipeline_idle", lambda *a, **k: True)

        rs.cancel_and_quiesce("http://x", "pid", max_seconds=0.5)
        assert sorted(captured_groups) == ["deep_enrichment", "fast_sync", "finalize"]


class TestWaitForPipelineIdleFailure:
    def test_returns_false_when_daemon_unreachable(self):
        assert wait_for_pipeline_idle(
            "http://127.0.0.1:1", "any-pid", max_seconds=0.2,
        ) is False


class TestWaitForPipelineIdleStrictness:
    """§9.3 #17 root cause — wait_for_pipeline_idle previously only checked
    `phase == "running"`, so a daemon mid-transition reported as idle. The
    next iter fired POST /pipeline/rebuild or /pipeline/all while the daemon
    was still in `queued`, `pausing`, `recovering`, or `cancelling`, which
    either 409'd (still-running) or http-timed-out (>30s daemon hold).

    Per state_machine.py:94-200, terminal phases are `idle`, `completed`,
    `cancelled`, `failed`. Anything else is "still busy" and the poll must
    continue until terminal or the budget runs out.

    These tests are direct: mock /pipeline/status with each non-terminal
    phase in turn and assert the helper does NOT short-circuit to True.
    Each test uses a 0.3s budget so a buggy implementation that returns
    True instantly is visibly wrong (passes too fast), and a buggy
    implementation that loops forever is bounded by pytest's per-test
    budget.
    """

    @staticmethod
    def _mk_fake_get(phase_map):
        """Return a fake httpx.get that always responds with the given
        per-group phase dict wrapped in the canonical envelope."""
        class FakeResp:
            def __init__(self, body):
                self.status_code = 200
                self._body = body
            def json(self):
                return self._body

        def fake_get(url, *, timeout=None, **kw):  # noqa: ARG001
            return FakeResp({"data": {g: {"phase": p} for g, p in phase_map.items()}})

        return fake_get

    def test_terminal_idle_returns_true(self, monkeypatch):
        import tools.phase145_uat.run_session as rs
        monkeypatch.setattr(rs.httpx, "get", self._mk_fake_get({
            "fast_sync": "idle", "deep_enrichment": "idle", "finalize": "idle",
        }))
        assert wait_for_pipeline_idle("http://x", "pid", max_seconds=0.3) is True

    def test_terminal_completed_returns_true(self, monkeypatch):
        import tools.phase145_uat.run_session as rs
        monkeypatch.setattr(rs.httpx, "get", self._mk_fake_get({
            "fast_sync": "completed", "deep_enrichment": "completed",
            "finalize": "completed",
        }))
        assert wait_for_pipeline_idle("http://x", "pid", max_seconds=0.3) is True

    def test_terminal_cancelled_returns_true(self, monkeypatch):
        import tools.phase145_uat.run_session as rs
        monkeypatch.setattr(rs.httpx, "get", self._mk_fake_get({
            "fast_sync": "cancelled", "deep_enrichment": "cancelled",
            "finalize": "cancelled",
        }))
        assert wait_for_pipeline_idle("http://x", "pid", max_seconds=0.3) is True

    def test_terminal_failed_returns_true(self, monkeypatch):
        import tools.phase145_uat.run_session as rs
        monkeypatch.setattr(rs.httpx, "get", self._mk_fake_get({
            "fast_sync": "failed", "deep_enrichment": "failed",
            "finalize": "failed",
        }))
        assert wait_for_pipeline_idle("http://x", "pid", max_seconds=0.3) is True

    def test_queued_treated_as_busy(self, monkeypatch):
        """Pre-fix bug: queued reported as idle. This is the cascade root
        for Op-2 iter 3 in the 2026-06-22 SCORECARD."""
        import tools.phase145_uat.run_session as rs
        monkeypatch.setattr(rs.httpx, "get", self._mk_fake_get({
            "fast_sync": "completed", "deep_enrichment": "queued",
            "finalize": "idle",
        }))
        assert wait_for_pipeline_idle("http://x", "pid", max_seconds=0.3) is False

    def test_pausing_treated_as_busy(self, monkeypatch):
        import tools.phase145_uat.run_session as rs
        monkeypatch.setattr(rs.httpx, "get", self._mk_fake_get({
            "fast_sync": "pausing", "deep_enrichment": "completed",
            "finalize": "idle",
        }))
        assert wait_for_pipeline_idle("http://x", "pid", max_seconds=0.3) is False

    def test_recovering_treated_as_busy(self, monkeypatch):
        """recovering means daemon-restart mid-stage; the run is still in
        flight and the next /pipeline/rebuild WILL conflict if we proceed.
        """
        import tools.phase145_uat.run_session as rs
        monkeypatch.setattr(rs.httpx, "get", self._mk_fake_get({
            "fast_sync": "completed", "deep_enrichment": "recovering",
            "finalize": "idle",
        }))
        assert wait_for_pipeline_idle("http://x", "pid", max_seconds=0.3) is False

    def test_cancelling_treated_as_busy(self, monkeypatch):
        """We just posted cancel; daemon is acknowledging. Waiting through
        cancelling → cancelled is the WHOLE POINT of the helper.
        """
        import tools.phase145_uat.run_session as rs
        monkeypatch.setattr(rs.httpx, "get", self._mk_fake_get({
            "fast_sync": "cancelling", "deep_enrichment": "completed",
            "finalize": "idle",
        }))
        assert wait_for_pipeline_idle("http://x", "pid", max_seconds=0.3) is False

    def test_running_still_treated_as_busy(self, monkeypatch):
        """Regression: don't break the original primary case while
        tightening the others."""
        import tools.phase145_uat.run_session as rs
        monkeypatch.setattr(rs.httpx, "get", self._mk_fake_get({
            "fast_sync": "running", "deep_enrichment": "idle",
            "finalize": "idle",
        }))
        assert wait_for_pipeline_idle("http://x", "pid", max_seconds=0.3) is False

    def test_mixed_terminal_and_busy_returns_false(self, monkeypatch):
        """Three groups, only one busy — still must wait."""
        import tools.phase145_uat.run_session as rs
        monkeypatch.setattr(rs.httpx, "get", self._mk_fake_get({
            "fast_sync": "completed", "deep_enrichment": "completed",
            "finalize": "queued",
        }))
        assert wait_for_pipeline_idle("http://x", "pid", max_seconds=0.3) is False


# ── playwright_smoke.Api — extended timeout for rebuild (§9.3 #17) ─


class TestApiRebuildTimeout:
    """§9.3 #17 fix C — api.rebuild() / api.run_all() can take >30s to
    respond when the daemon is doing post-iter cleanup work
    (manifest writes, indexing, audit). The default Api httpx timeout was
    30s; we override per-call to give these heavy endpoints headroom while
    keeping the default short for fast endpoints (status, cancel).
    """

    def test_rebuild_uses_extended_timeout(self):
        import tools.playwright_smoke as ps

        captured = {}

        class FakeResp:
            status_code = 200
            def json(self):
                return {"success": True, "data": {}}
            def raise_for_status(self):
                pass

        class FakeHttp:
            def post(self, url, *, timeout=None, **kw):
                captured["url"] = url
                captured["timeout"] = timeout
                return FakeResp()

        api = ps.Api("http://x")
        api.http = FakeHttp()
        api.rebuild("pid")
        assert captured["url"].endswith("/projects/pid/pipeline/rebuild")
        # 30s is too tight; expect at least 90s to absorb daemon cleanup.
        assert captured["timeout"] is not None
        assert captured["timeout"] >= 90

    def test_run_all_uses_extended_timeout(self):
        """/pipeline/all is the incremental-rebuild trigger; same daemon
        cleanup characteristics as /pipeline/rebuild."""
        import tools.playwright_smoke as ps

        captured = {}

        class FakeResp:
            status_code = 200
            def json(self):
                return {"success": True, "data": {}}
            def raise_for_status(self):
                pass

        class FakeHttp:
            def post(self, url, *, timeout=None, **kw):
                captured["url"] = url
                captured["timeout"] = timeout
                return FakeResp()

        api = ps.Api("http://x")
        api.http = FakeHttp()
        api.run_all("pid")
        assert captured["url"].endswith("/projects/pid/pipeline/all")
        assert captured["timeout"] is not None
        assert captured["timeout"] >= 90


# ── §9.3 #17 scrutiny fixes — pin the post-merge gaps ──────────────


class TestHarnessPhaseSetsMatchCanonical:
    """SOT enforcement: the harness's `_TERMINAL_PHASES` and
    `_CANCELLABLE_PHASES` together must be a true partition of the
    canonical `PipelineState` enum at src/prep/services/pipeline/
    state_machine.py (Phase 25B). If the state machine adds, renames, or
    removes a phase, these tests fail loudly — preventing the silent
    drift that motivated PROPOSAL_state-machine-re-centering-v1.md.

    The harness's `_TERMINAL_PHASES` is an INTENTIONAL superset of
    canonical `TERMINAL_STATES` (it adds `idle`, which is canonically a
    starting/reset state but is "ready for next run" from the harness's
    perspective). See run_session.py docstring for the rationale.
    """

    def test_union_is_a_true_partition_of_canonical_pipeline_state(self):
        from src.prep.services.pipeline.state_machine import PipelineState

        canonical = {p.value for p in PipelineState}
        harness = _TERMINAL_PHASES | _CANCELLABLE_PHASES
        missing_from_harness = canonical - harness
        extra_in_harness = harness - canonical
        assert not missing_from_harness, (
            f"Canonical PipelineState has values the harness does not cover: "
            f"{missing_from_harness}. Add them to _TERMINAL_PHASES or "
            f"_CANCELLABLE_PHASES in tools/phase145_uat/run_session.py."
        )
        assert not extra_in_harness, (
            f"Harness has phase strings the canonical PipelineState no longer "
            f"defines: {extra_in_harness}. Remove from run_session.py."
        )

    def test_terminal_and_cancellable_are_disjoint(self):
        """The two sets must NOT overlap; if they did, the cancel-quiesce
        helper would treat a phase as both 'still active' and 'ready for
        next run', breaking the wait/cancel decision."""
        overlap = _TERMINAL_PHASES & _CANCELLABLE_PHASES
        assert not overlap, (
            f"_TERMINAL_PHASES and _CANCELLABLE_PHASES overlap on: {overlap}. "
            f"Each canonical phase must classify as exactly one of the two."
        )

    def test_canonical_terminal_states_are_subset_of_harness_terminal(self):
        """Pre-fix the comment claimed `_TERMINAL_PHASES` mirrored canonical
        TERMINAL_STATES; in fact the harness intentionally adds `idle`. Pin
        the relationship explicitly so a future "cleanup" doesn't drop the
        harness-only members back to the canonical 3.
        """
        from src.prep.services.pipeline.state_machine import TERMINAL_STATES

        canonical_terminal = {s.value for s in TERMINAL_STATES}
        assert canonical_terminal <= _TERMINAL_PHASES, (
            f"Canonical TERMINAL_STATES {canonical_terminal} must all be in "
            f"harness _TERMINAL_PHASES {_TERMINAL_PHASES}."
        )
        # Harness-only addition is `idle`, by current design. If this changes,
        # update the rationale comment in run_session.py and adjust this
        # test to match.
        harness_only = _TERMINAL_PHASES - canonical_terminal
        assert harness_only == {"idle"}, (
            f"Harness adds {harness_only} on top of canonical TERMINAL_STATES; "
            f"expected just {{'idle'}}. Update the comment or this test."
        )


class TestClipNotes:
    """Scrutiny fix #1 — pre-fix cap was inside parse_iter_result only, so
    the cancel-quiesce annotation appended in main() could push notes past
    the SCORECARD cell width budget. `_clip_notes` is the helper that
    closes the gap; main() now wraps the append.
    """

    def test_short_string_passes_through_unchanged(self):
        s = "error×1 'timed out'"
        assert _clip_notes(s) is s or _clip_notes(s) == s

    def test_empty_string_passes_through(self):
        assert _clip_notes("") == ""

    def test_truncates_to_max_len_with_ellipsis(self):
        s = "x" * (_NOTES_MAX_LEN + 50)
        clipped = _clip_notes(s)
        assert len(clipped) == _NOTES_MAX_LEN
        assert clipped.endswith("...")

    def test_idempotent_on_already_clipped(self):
        s = "x" * (_NOTES_MAX_LEN + 50)
        once = _clip_notes(s)
        twice = _clip_notes(once)
        assert once == twice


class TestSummariseEventKind:
    """Scrutiny fix #3 — pre-fix kept only events[0] detail, collapsing
    mixed-cause clusters. Now renders up to 3 distinct values with a
    `(+N more)` suffix when truncated.
    """

    def test_single_event_renders_count_and_detail(self):
        events = [{"detail": "timed out"}]
        out = _summarise_event_kind(events, "error", "detail")
        assert "error×1" in out
        assert "'timed out'" in out

    def test_multiple_events_same_detail_dedupes(self):
        events = [{"detail": "timed out"} for _ in range(4)]
        out = _summarise_event_kind(events, "error", "detail")
        assert "error×4" in out
        # 4 identical → 1 distinct → no "(+N more)" tail
        assert "more" not in out

    def test_multiple_distinct_details_rendered_with_separator(self):
        events = [
            {"detail": "timed out"},
            {"detail": "409 Conflict"},
            {"detail": "ConnectionRefused"},
        ]
        out = _summarise_event_kind(events, "error", "detail")
        assert "error×3" in out
        assert "'timed out'" in out
        assert "'409 Conflict'" in out
        assert "'ConnectionRefused'" in out

    def test_more_than_max_distinct_shows_plus_n_more(self):
        events = [
            {"detail": f"err-{i}"} for i in range(5)
        ]
        out = _summarise_event_kind(events, "error", "detail", max_distinct=3)
        assert "error×5" in out
        assert "'err-0'" in out
        assert "'err-1'" in out
        assert "'err-2'" in out
        # err-3 and err-4 not rendered but counted
        assert "(+2 more)" in out

    def test_per_detail_truncation(self):
        events = [{"detail": "X" * 200}]
        out = _summarise_event_kind(events, "error", "detail", per_detail_max_chars=20)
        # Detail should be truncated; full 200-char string shouldn't appear.
        assert "X" * 200 not in out

    def test_works_with_desync_subtype(self):
        events = [
            {"subtype": "progress_gap"},
            {"subtype": "progress_gap"},
            {"subtype": "api_running_dom_not_running"},
        ]
        out = _summarise_event_kind(events, "desync", "subtype")
        assert "desync×3" in out
        assert "'progress_gap'" in out
        assert "'api_running_dom_not_running'" in out


class TestCancelQuiesceBudget:
    """Scrutiny fix #2 — pre-fix default was 30s, too short for daemons
    in `recovering` (60-90s normal post-crash hydrate). Main loop now
    passes max_seconds=90 explicitly.
    """

    def test_main_loop_cancel_call_uses_extended_budget(self):
        """Scan run_session.py main() source for the cancel_and_quiesce
        call to verify it doesn't fall back to the 30s default. This is
        a contract test, not a runtime test, because the alternative
        (mocking the whole main loop) would be more brittle than a
        source-level pin.
        """
        import re
        from pathlib import Path
        src = Path(__file__).resolve().parent.parent / "tools/phase145_uat/run_session.py"
        text = src.read_text()
        # Match cancel_and_quiesce(...args.api_url...max_seconds=NN...)
        # across line breaks. DOTALL so `.` spans newlines; non-greedy so
        # we stop at the first matching close-paren chain.
        pattern = re.compile(
            r"cancel_and_quiesce\s*\(\s*args\.api_url\b[^()]*?max_seconds\s*=\s*([\d.]+)",
            re.DOTALL,
        )
        m = pattern.search(text)
        assert m, (
            "main() does not call cancel_and_quiesce(args.api_url, ...) with "
            "an explicit max_seconds keyword. Pre-fix it inherited the 30s "
            "default which is too tight for daemons in `recovering`."
        )
        budget = float(m.group(1))
        assert budget >= 60.0, (
            f"main()'s cancel_and_quiesce budget is {budget}s; recovering "
            f"daemons need ≥60s. Bump it in tools/phase145_uat/run_session.py."
        )


class TestIsAnyRunningStrictness:
    """Scrutiny fix #5 — playwright_smoke.is_any_running pre-fix checked
    only `phase == 'running'`, missing pausing/recovering/cancelling/
    queued/paused. The watch loop would declare 'settled' mid-transition
    and the next iter would race the unfinished work. Now matches the
    same predicate as run_session.wait_for_pipeline_idle.
    """

    def _wrap(self, phase: str) -> dict:
        return {"fast_sync": {"phase": phase}, "deep_enrichment": {}, "finalize": {}}

    def test_running_is_running(self):
        assert is_any_running(self._wrap("running")) is True

    def test_queued_is_running(self):
        """Pre-fix bug: queued passed as not-running."""
        assert is_any_running(self._wrap("queued")) is True

    def test_pausing_is_running(self):
        assert is_any_running(self._wrap("pausing")) is True

    def test_paused_is_running(self):
        """Harness POV: a paused run still holds a stage row; treat as
        in-flight so watch_until_idle keeps polling."""
        assert is_any_running(self._wrap("paused")) is True

    def test_recovering_is_running(self):
        assert is_any_running(self._wrap("recovering")) is True

    def test_cancelling_is_running(self):
        assert is_any_running(self._wrap("cancelling")) is True

    def test_idle_is_not_running(self):
        assert is_any_running(self._wrap("idle")) is False

    def test_completed_is_not_running(self):
        assert is_any_running(self._wrap("completed")) is False

    def test_cancelled_is_not_running(self):
        assert is_any_running(self._wrap("cancelled")) is False

    def test_failed_is_not_running(self):
        assert is_any_running(self._wrap("failed")) is False

    def test_empty_status_is_not_running(self):
        assert is_any_running({}) is False


class TestApiHeavyTimeoutAcrossEndpoints:
    """Scrutiny fix #4 — pre-fix only run_all + rebuild used the 120s
    per-call timeout. The other 5 daemon-side heavy endpoints
    (destroy + run_fast + run_deep + enrichment_full_reset +
    finalize_full_reset) still used the 30s class default and would
    reproduce the Op-3/Op-4 timeout cascade for --modes initial /
    rebuild-sync / rebuild-enrichment / reset-* paths.
    """

    def _mk_api(self, captured):
        import tools.playwright_smoke as ps

        class FakeResp:
            status_code = 200
            def json(self):
                return {"success": True, "data": {}}
            def raise_for_status(self):
                pass

        class FakeHttp:
            def post(self, url, *, timeout=None, **kw):
                captured.append(("post", url, timeout))
                return FakeResp()
            def delete(self, url, *, timeout=None, **kw):
                captured.append(("delete", url, timeout))
                return FakeResp()

        api = ps.Api("http://x")
        api.http = FakeHttp()
        return api

    def test_destroy_uses_heavy_timeout(self):
        captured = []
        api = self._mk_api(captured)
        api.destroy("pid")
        assert captured[-1][2] is not None and captured[-1][2] >= 90

    def test_run_fast_uses_heavy_timeout(self):
        captured = []
        api = self._mk_api(captured)
        api.run_fast("pid")
        assert captured[-1][2] is not None and captured[-1][2] >= 90

    def test_run_deep_uses_heavy_timeout(self):
        captured = []
        api = self._mk_api(captured)
        api.run_deep("pid")
        assert captured[-1][2] is not None and captured[-1][2] >= 90

    def test_enrichment_full_reset_uses_heavy_timeout(self):
        captured = []
        api = self._mk_api(captured)
        api.enrichment_full_reset("pid")
        assert captured[-1][2] is not None and captured[-1][2] >= 90

    def test_finalize_full_reset_uses_heavy_timeout(self):
        captured = []
        api = self._mk_api(captured)
        api.finalize_full_reset("pid")
        assert captured[-1][2] is not None and captured[-1][2] >= 90


# ── §9.3 second-pass audit — phase-vocabulary SOT pins ──────────────


class TestActivePipelinePhasesPinnedToCanonical:
    """Second-pass scrutiny caught that ACTIVE_PIPELINE_PHASES in
    invariants.py was UNPINNED — the first scrutiny's SOT scorecard
    claimed it was, but no test existed. Pin it now.

    Per state_machine.py:202-208, canonical `ACTIVE_STATES` is
    {QUEUED, RUNNING, PAUSING, CANCELLING, RECOVERING}. The harness's
    `ACTIVE_PIPELINE_PHASES` INTENTIONALLY diverges by:
      - EXCLUDING `queued` (no current_stage to anchor against)
      - INCLUDING `paused` (still holds a stage row, observable)
    See invariants.py docstring lines 82-103 for the full rationale.
    """

    def test_active_pipeline_phases_matches_documented_set(self):
        # Pin the exact 5-phase set. If invariants.py is edited, this
        # forces the editor to also update the rationale comment.
        assert ACTIVE_PIPELINE_PHASES == frozenset({
            "running", "pausing", "paused", "recovering", "cancelling",
        }), (
            f"ACTIVE_PIPELINE_PHASES drifted from documented set. "
            f"Current: {ACTIVE_PIPELINE_PHASES}. If this is intentional, "
            f"update invariants.py docstring AND this test together."
        )

    def test_active_diverges_from_canonical_active_states_by_swap(self):
        """The divergence vs canonical ACTIVE_STATES is deliberate:
        drop `queued` (no current_stage), add `paused` (stable snapshot).
        If a future state machine change makes one of these wrong, this
        test fires.
        """
        from src.prep.services.pipeline.state_machine import ACTIVE_STATES

        canonical_active = {s.value for s in ACTIVE_STATES}
        # In canonical but excluded from harness:
        harness_excludes_from_canonical = canonical_active - ACTIVE_PIPELINE_PHASES
        # In harness but not in canonical active:
        harness_adds_beyond_canonical = ACTIVE_PIPELINE_PHASES - canonical_active

        assert harness_excludes_from_canonical == {"queued"}, (
            f"Expected harness to exclude exactly {{'queued'}} from "
            f"canonical ACTIVE_STATES; actually excludes "
            f"{harness_excludes_from_canonical}."
        )
        assert harness_adds_beyond_canonical == {"paused"}, (
            f"Expected harness to add exactly {{'paused'}} on top of "
            f"canonical ACTIVE_STATES; actually adds "
            f"{harness_adds_beyond_canonical}."
        )


class TestNonRunningPhasesPinnedToCanonical:
    """Second-pass scrutiny caught that playwright_smoke._NON_RUNNING_PHASES
    was UNPINNED. Pin it now — must equal canonical TERMINAL_STATES plus
    `idle` (same divergence rationale as run_session._TERMINAL_PHASES).
    """

    def test_non_running_phases_match_canonical_plus_idle(self):
        from src.prep.services.pipeline.state_machine import TERMINAL_STATES

        canonical_terminal = {s.value for s in TERMINAL_STATES}
        expected = canonical_terminal | {"idle"}
        assert _NON_RUNNING_PHASES == expected, (
            f"_NON_RUNNING_PHASES drifted. Expected canonical "
            f"TERMINAL_STATES + {{'idle'}} = {expected}; got "
            f"{_NON_RUNNING_PHASES}."
        )


class TestVerdictEligiblePhases:
    """Second-pass scrutiny added _VERDICT_ELIGIBLE_PHASES so per-stage
    desync detection works during `paused` (was silently blind pre-fix).

    The set is INTENTIONALLY narrow — only `running` and `paused` have a
    stable `current_stage`. `pausing`/`cancelling`/`recovering` are
    EXCLUDED because their `current_stage` is mid-transition and emitting
    verdicts against it would produce false positives.
    """

    def test_verdict_eligible_is_exactly_running_and_paused(self):
        assert _VERDICT_ELIGIBLE_PHASES == frozenset({"running", "paused"})

    def test_verdict_eligible_is_subset_of_active(self):
        """A phase that's verdict-eligible must also be in
        ACTIVE_PIPELINE_PHASES (you can only have a verdict when there's
        an active stage). If a future change adds a verdict-eligible
        phase that's NOT active, this test catches the inconsistency.
        """
        assert _VERDICT_ELIGIBLE_PHASES <= ACTIVE_PIPELINE_PHASES, (
            f"_VERDICT_ELIGIBLE_PHASES must be a subset of "
            f"ACTIVE_PIPELINE_PHASES. Diff: "
            f"{_VERDICT_ELIGIBLE_PHASES - ACTIVE_PIPELINE_PHASES}"
        )

    def test_pausing_cancelling_recovering_intentionally_excluded(self):
        """Document the exclusion rationale via a test. If a future
        refactor adds these phases, this test fails — forcing the
        author to revisit the false-positive concern.
        """
        for transitional in ("pausing", "cancelling", "recovering"):
            assert transitional not in _VERDICT_ELIGIBLE_PHASES, (
                f"{transitional!r} has a TRANSITIONAL current_stage; "
                f"emitting verdicts would produce false positives. "
                f"See api_stage_verdict docstring."
            )


class TestGroupsConstantSingleSource:
    """Second-pass scrutiny found 4 hard-coded copies of the 3-group tuple
    across playwright_smoke.py + run_session.py. All now import from
    invariants.GROUPS. Pin the canonical set so a rename hits one place.
    """

    def test_groups_is_the_three_pipeline_top_level_groups(self):
        assert GROUPS == ("fast_sync", "deep_enrichment", "finalize")

    def test_groups_has_three_entries(self):
        # State machine has one PipelineGroupStateMachine per group;
        # changing this count requires a state-machine-side change too.
        assert len(GROUPS) == 3


class TestStageOrderPinnedToCanonical:
    """Second-pass scrutiny: the 15 pipeline stages are hand-mirrored at
    least 3 times — `src/prep/services/pipeline/stages.py` (canonical,
    Phase 25B `StageId` enum), `tools/phase145_uat/constants.py
    STAGE_ORDER`, and `packages/ui/src/components/trace/freezeGreen.ts`
    FAST_STAGE_ORDER + DEEP_STAGE_ORDER + FINALIZE_STAGE_ORDER. The TS
    side cannot import from Python; a single Python-side pin test
    catches drift in all three at once.

    Pinning the active vocabulary leaves the `augment → catalogue` alias
    (`freezeGreen.normalizeFastStage`) in place — that alias defends
    against backends that pre-date the StageId enum; documented as cruft
    in PROPOSAL §9.3 follow-up.
    """

    def test_constants_stage_order_matches_canonical_stages_py(self):
        from src.prep.services.pipeline.stages import (
            DEEP_ENRICHMENT_STAGES,
            FAST_SYNC_STAGES,
            FINALIZE_STAGES,
        )
        from tools.phase145_uat.constants import STAGE_ORDER

        canonical_ids = [
            s.value for s in (FAST_SYNC_STAGES + DEEP_ENRICHMENT_STAGES + FINALIZE_STAGES)
        ]
        harness_ids = [stage_id for stage_id, _group in STAGE_ORDER]
        assert harness_ids == canonical_ids, (
            f"tools/phase145_uat/constants.py STAGE_ORDER drifted from "
            f"canonical src/prep/services/pipeline/stages.py. "
            f"In canonical but not harness: "
            f"{set(canonical_ids) - set(harness_ids)}. "
            f"In harness but not canonical: "
            f"{set(harness_ids) - set(canonical_ids)}."
        )

    def test_freezegreen_ts_arrays_match_canonical_stages_py(self):
        """Parse the TypeScript arrays from freezeGreen.ts and assert
        they equal the canonical Python lists. Catches drift in the
        TS mirror without requiring vitest invocation from pytest.
        """
        import re
        from pathlib import Path

        from src.prep.services.pipeline.stages import (
            DEEP_ENRICHMENT_STAGES,
            FAST_SYNC_STAGES,
            FINALIZE_STAGES,
        )

        ts_path = (
            Path(__file__).resolve().parent.parent
            / "packages/ui/src/components/trace/freezeGreen.ts"
        )
        text = ts_path.read_text()

        def _parse_array(name: str) -> list[str]:
            # Match `export const NAME: ReadonlyArray<string> = [ 'a', 'b', ... ];`
            # across multiple lines. Captures the single-quoted string contents.
            pattern = re.compile(
                rf"export\s+const\s+{name}\s*:\s*ReadonlyArray<string>\s*=\s*\[(.*?)\];",
                re.DOTALL,
            )
            m = pattern.search(text)
            assert m, f"Could not find {name} export in {ts_path}"
            body = m.group(1)
            return re.findall(r"'([^']+)'", body)

        ts_fast = _parse_array("FAST_STAGE_ORDER")
        ts_deep = _parse_array("DEEP_STAGE_ORDER")
        ts_finalize = _parse_array("FINALIZE_STAGE_ORDER")

        canonical_fast = [s.value for s in FAST_SYNC_STAGES]
        canonical_deep = [s.value for s in DEEP_ENRICHMENT_STAGES]
        canonical_finalize = [s.value for s in FINALIZE_STAGES]

        assert ts_fast == canonical_fast, (
            f"freezeGreen.FAST_STAGE_ORDER drifted from canonical "
            f"FAST_SYNC_STAGES. TS: {ts_fast}. Canonical: {canonical_fast}."
        )
        assert ts_deep == canonical_deep, (
            f"freezeGreen.DEEP_STAGE_ORDER drifted from canonical "
            f"DEEP_ENRICHMENT_STAGES. TS: {ts_deep}. Canonical: {canonical_deep}."
        )
        assert ts_finalize == canonical_finalize, (
            f"freezeGreen.FINALIZE_STAGE_ORDER drifted from canonical "
            f"FINALIZE_STAGES. TS: {ts_finalize}. Canonical: {canonical_finalize}."
        )


class TestApiPhaseToCanonDeleted:
    """Second-pass scrutiny deleted the dead `API_PHASE_TO_CANON` map
    from playwright_smoke.py — it had zero call sites and documented a
    stale 7-phase vocabulary (canonical PipelineState has 10). Pin the
    deletion so it can't be silently resurrected as authoritative.
    """

    def test_api_phase_to_canon_not_importable(self):
        import tools.playwright_smoke as ps
        assert not hasattr(ps, "API_PHASE_TO_CANON"), (
            "API_PHASE_TO_CANON was deleted in §9.3 second-pass audit "
            "(zero call sites, missing 3 canonical phases). If you need "
            "a phase→canon map, base it on the full PipelineState enum, "
            "not this stale 7-entry dict."
        )


# ── §9.3 #22 PR-B coverage (subprocess + timing hardening) ────────


class TestSubprocessLifecycle:
    """B1 — run_one_iter must use Popen with start_new_session=True and
    SIGKILL the entire process group on TimeoutExpired. Two timeouts on
    a 7-iter run was leaving ~4 orphan headless chromiums (~1 GB RSS)
    surviving until reboot.
    """

    @pytest.fixture(autouse=True)
    def _snapshot_pending_pgids(self):
        """§9.3 #24 B1-RACE — several tests in this class inject fake pgids
        (77777/88888/99999/2**30) into rs._PENDING_CHILD_PGIDS. If a test
        crashes between mock setup and the production `finally` block, the
        fake pgid leaks into module-global state. At pytest exit
        `_atexit_kill_pending_children` would then call
        `os.killpg(<fake_pgid>, SIGKILL)` — `_kill_pgid_safely` swallows
        `ProcessLookupError` in the common case, but under unlikely PID
        reuse this could SIGKILL an unrelated process group.

        Snapshot + restore around every test in this class so a fixture
        teardown ALWAYS clears any leaked pgids regardless of test outcome.
        """
        import tools.phase145_uat.run_session as rs
        before = set(rs._PENDING_CHILD_PGIDS)
        try:
            yield
        finally:
            rs._PENDING_CHILD_PGIDS.clear()
            rs._PENDING_CHILD_PGIDS.update(before)

    def test_pending_pgid_set_is_module_level(self):
        import tools.phase145_uat.run_session as rs
        assert hasattr(rs, "_PENDING_CHILD_PGIDS")
        assert isinstance(rs._PENDING_CHILD_PGIDS, set)

    def test_atexit_handler_is_registered(self):
        """atexit cleanup function must be registered at import time so an
        OOM / segfault in pure-Python land still kills children. We can't
        easily inspect atexit's registry across Python versions, but we
        can assert the symbol exists + is callable + tolerates an empty
        pending set (the most common case at exit).
        """
        import tools.phase145_uat.run_session as rs
        assert callable(rs._atexit_kill_pending_children)
        # Should be a no-op when the set is empty — must not raise.
        rs._PENDING_CHILD_PGIDS.clear()
        rs._atexit_kill_pending_children()

    def test_kill_pgid_safely_swallows_process_lookup(self):
        """A pgid that already exited must not raise — kill happens during
        cleanup paths where re-raising would mask the original error.
        """
        import tools.phase145_uat.run_session as rs
        # PID 1 is init/launchd; trying to killpg it with SIGKILL fails
        # with PermissionError (or on macOS with whatever pgid 1 holds).
        # Either way, must not raise out.
        rs._kill_pgid_safely(1)
        # Bogus pgid → ProcessLookupError, also swallowed.
        rs._kill_pgid_safely(2**30)

    def test_run_one_iter_invokes_popen_with_start_new_session(self, monkeypatch, tmp_path):
        """B1 contract: Popen must be invoked with start_new_session=True
        so killpg() on TimeoutExpired reaches grandchild chromium.
        """
        import tools.phase145_uat.run_session as rs

        captured: dict[str, object] = {}

        class FakeProc:
            pid = 99999
            returncode = 0

            def communicate(self, timeout=None):  # noqa: ARG002
                return ("", "")

        def fake_popen(cmd, **kwargs):  # noqa: ARG001
            captured["cmd"] = cmd
            captured["kwargs"] = kwargs
            return FakeProc()

        def fake_getpgid(pid):
            return pid

        monkeypatch.setattr(rs.subprocess, "Popen", fake_popen)
        monkeypatch.setattr(rs.os, "getpgid", fake_getpgid)

        op = OP_BY_ID["Op-1"]
        out_root = tmp_path / "out"
        out_root.mkdir()
        rs.run_one_iter(
            op,
            project_id="pid",
            api_url="http://x",
            dashboard_url="http://y",
            out_root=out_root,
            per_iter_timeout=90,  # §9.3 #23 minimum
        )

        assert captured["kwargs"].get("start_new_session") is True, (
            "Popen must be invoked with start_new_session=True so the "
            "child's grandchildren (chromium) can be reaped via killpg "
            "on TimeoutExpired. Without it, parent SIGKILL only takes "
            "the immediate child and the browser orphans."
        )
        # pgid must be discarded from the pending set after a clean run.
        assert 99999 not in rs._PENDING_CHILD_PGIDS

    def test_pgid_present_in_pending_set_during_call(self, monkeypatch, tmp_path):
        """B1-PGID-TRACK: existing `not in _PENDING_CHILD_PGIDS` post-call
        assertions cannot distinguish 'add+discard both ran' from
        'neither ran' ─ deleting both would silently disable the atexit
        safety net. Capture set membership DURING the call so an
        empty-add regression fails loudly.
        """
        import tools.phase145_uat.run_session as rs

        observed_during_call: list[set[int]] = []

        class FakeProc:
            pid = 77777
            returncode = 0
            def communicate(self, timeout=None):  # noqa: ARG002
                observed_during_call.append(set(rs._PENDING_CHILD_PGIDS))
                return ("", "")

        monkeypatch.setattr(rs.subprocess, "Popen", lambda cmd, **kw: FakeProc())
        monkeypatch.setattr(rs.os, "getpgid", lambda pid: pid)

        op = OP_BY_ID["Op-1"]
        out_root = tmp_path / "out"
        out_root.mkdir()
        rs.run_one_iter(
            op, project_id="pid", api_url="http://x", dashboard_url="http://y",
            out_root=out_root, per_iter_timeout=90,  # §9.3 #23 minimum
        )

        assert observed_during_call == [{77777}], (
            "B1-PGID-TRACK: 77777 must be in _PENDING_CHILD_PGIDS while "
            "communicate() runs, so atexit can reach it if the parent "
            "dies mid-call. Empty observation = the `add` line was "
            "deleted and the safety net is silently disabled."
        )
        assert 77777 not in rs._PENDING_CHILD_PGIDS

    def test_run_one_iter_killpg_on_timeout(self, monkeypatch, tmp_path):
        """B1 contract: on subprocess.TimeoutExpired, the pgid is SIGKILLed
        via _kill_pgid_safely. Without this the child's chromium orphans.
        """
        import tools.phase145_uat.run_session as rs

        killed: list[int] = []

        class FakeProc:
            pid = 88888
            returncode = -9

            def __init__(self):
                self._call = 0

            def communicate(self, timeout=None):  # noqa: ARG002
                self._call += 1
                if self._call == 1:
                    raise rs.subprocess.TimeoutExpired(cmd="fake", timeout=timeout)
                return ("", "stderr after kill")

            def kill(self):
                pass

        def fake_popen(cmd, **kwargs):  # noqa: ARG001
            return FakeProc()

        def fake_getpgid(pid):
            return pid

        monkeypatch.setattr(rs.subprocess, "Popen", fake_popen)
        monkeypatch.setattr(rs.os, "getpgid", fake_getpgid)
        monkeypatch.setattr(rs, "_kill_pgid_safely", lambda pgid: killed.append(pgid))

        op = OP_BY_ID["Op-1"]
        out_root = tmp_path / "out"
        out_root.mkdir()
        run_dir, rc, stderr = rs.run_one_iter(
            op,
            project_id="pid",
            api_url="http://x",
            dashboard_url="http://y",
            out_root=out_root,
            per_iter_timeout=90,  # §9.3 #23 minimum; FakeProc raises TimeoutExpired regardless
        )

        assert run_dir is None
        assert rc == 124
        assert "TIMEOUT" in stderr
        assert killed == [88888], (
            "TimeoutExpired path must SIGKILL the whole process group via "
            "_kill_pgid_safely, not just the immediate child. Otherwise "
            "chromium grandchildren orphan."
        )
        # pgid must be removed from the pending set even on timeout path.
        assert 88888 not in rs._PENDING_CHILD_PGIDS

    # ── §9.3 #25 B1-COVERAGE — three recovery branches in run_one_iter ──

    def test_run_one_iter_returns_127_on_popen_filenotfound(self, monkeypatch, tmp_path):
        """B1-COVERAGE — when subprocess.Popen raises FileNotFoundError
        (e.g. broken sys.executable, missing playwright_smoke module),
        run_one_iter must return (None, 127, "subprocess spawn failed: …")
        rather than propagating the exception (which would crash the entire
        UAT session and lose all prior iter results).
        """
        import tools.phase145_uat.run_session as rs

        def fake_popen(cmd, **kwargs):  # noqa: ARG001
            raise FileNotFoundError("No such file or directory: 'python'")

        monkeypatch.setattr(rs.subprocess, "Popen", fake_popen)

        op = OP_BY_ID["Op-1"]
        out_root = tmp_path / "out"
        out_root.mkdir()
        run_dir, rc, stderr = rs.run_one_iter(
            op, project_id="pid", api_url="http://x", dashboard_url="http://y",
            out_root=out_root, per_iter_timeout=900,
        )

        assert run_dir is None
        assert rc == 127, "Conventional 'command not found' exit code"
        assert "subprocess spawn failed" in stderr

    def test_run_one_iter_falls_back_to_proc_pid_when_getpgid_lookups_fail(
        self, monkeypatch, tmp_path
    ):
        """B1-COVERAGE — if the child crashes between Popen and getpgid
        (rare; instant segfault before fork returns), os.getpgid raises
        ProcessLookupError. run_one_iter must fall back to proc.pid for
        kill-target purposes so the pending set still has SOME pgid to
        feed atexit.
        """
        import tools.phase145_uat.run_session as rs

        observed_during_call: list[set[int]] = []

        class FakeProc:
            pid = 42424
            returncode = 0
            def communicate(self, timeout=None):  # noqa: ARG002
                observed_during_call.append(set(rs._PENDING_CHILD_PGIDS))
                return ("", "")

        def fake_popen(cmd, **kwargs):  # noqa: ARG001
            return FakeProc()

        def fake_getpgid(pid):  # noqa: ARG001
            raise ProcessLookupError(f"no process: {pid}")

        monkeypatch.setattr(rs.subprocess, "Popen", fake_popen)
        monkeypatch.setattr(rs.os, "getpgid", fake_getpgid)

        op = OP_BY_ID["Op-1"]
        out_root = tmp_path / "out"
        out_root.mkdir()
        rs.run_one_iter(
            op, project_id="pid", api_url="http://x", dashboard_url="http://y",
            out_root=out_root, per_iter_timeout=900,
        )

        assert observed_during_call == [{42424}], (
            "When os.getpgid raises ProcessLookupError, run_one_iter must "
            "fall back to proc.pid (42424) and add it to _PENDING_CHILD_PGIDS "
            "so the atexit handler still has a kill target."
        )

    def test_run_one_iter_kills_again_when_post_kill_communicate_also_timeouts(
        self, monkeypatch, tmp_path
    ):
        """B1-COVERAGE / B1-FALLBACK — extremely rare path: parent's
        proc.communicate raises TimeoutExpired, we SIGKILL the group, try
        to drain stderr with a 5 s budget, and THAT also TimeoutExpires
        (would require the kernel to block reaping after SIGKILL). The
        contract is to call _kill_pgid_safely a SECOND time (idempotent
        group kill) rather than fall back to proc.kill() — proc.kill
        only re-SIGKILLs the already-dead immediate child and leaves
        the chromium grandchildren alive.
        """
        import tools.phase145_uat.run_session as rs

        killed: list[int] = []

        class FakeProc:
            pid = 88889
            returncode = -9
            def __init__(self):
                self._call = 0
            def communicate(self, timeout=None):
                self._call += 1
                # Both calls (initial full timeout AND post-kill 5 s drain)
                # raise TimeoutExpired to exercise the inner-except branch.
                raise rs.subprocess.TimeoutExpired(cmd="fake", timeout=timeout)
            def kill(self):
                # If production code ever falls back to proc.kill() this
                # would be observed but the killed list (group-kill) would
                # be short by one entry — the assertion below catches it.
                pass

        def fake_popen(cmd, **kwargs):  # noqa: ARG001
            return FakeProc()

        monkeypatch.setattr(rs.subprocess, "Popen", fake_popen)
        monkeypatch.setattr(rs.os, "getpgid", lambda pid: pid)
        monkeypatch.setattr(rs, "_kill_pgid_safely", lambda pgid: killed.append(pgid))

        op = OP_BY_ID["Op-1"]
        out_root = tmp_path / "out"
        out_root.mkdir()
        run_dir, rc, stderr = rs.run_one_iter(
            op, project_id="pid", api_url="http://x", dashboard_url="http://y",
            out_root=out_root, per_iter_timeout=900,
        )

        assert run_dir is None
        assert rc == 124, "TimeoutExpired still surfaces as 124 even when drain also times out"
        assert "TIMEOUT" in stderr
        assert killed == [88889, 88889], (
            "When the post-kill communicate also TimeoutExpires, "
            "_kill_pgid_safely must be invoked a SECOND time (idempotent "
            f"group kill). Got killed={killed!r}."
        )
        # pgid must STILL be removed from the pending set even after the
        # double-timeout path (the production `finally` block must run).
        assert 88889 not in rs._PENDING_CHILD_PGIDS


class TestChildWatchBudgetClamp:
    """B2 — playwright_smoke's per-mode max_seconds (60m default) must be
    clamped by the parent's --max-watch-secs flag so the child has time
    to ctx.snap(page, "timeout") and flush stderr before the parent
    SIGKILLs. Without the clamp every parent-timeout iter loses its DOM
    evidence — exactly the data §9.3 #20 needed.
    """

    def test_capped_max_seconds_is_identity_when_cap_unset(self, monkeypatch):
        import tools.playwright_smoke as ps
        monkeypatch.setattr(ps, "_MAX_WATCH_SECS_CAP", None)
        assert ps._capped_max_seconds(60 * 60) == 60 * 60
        assert ps._capped_max_seconds(30) == 30

    def test_capped_max_seconds_clamps_downward_only(self, monkeypatch):
        """If a mode requests 60s and the cap is 600s, the mode keeps its
        tighter budget. Caps are ceilings, not floors — a shorter
        intentional budget (e.g. run_reset_scoped_ui's 60s) must survive.
        """
        import tools.playwright_smoke as ps
        monkeypatch.setattr(ps, "_MAX_WATCH_SECS_CAP", 600)
        assert ps._capped_max_seconds(60 * 60) == 600  # 3600 → 600
        assert ps._capped_max_seconds(60) == 60        # 60 → 60 (unchanged)
        assert ps._capped_max_seconds(600) == 600      # equal → equal

    @pytest.mark.parametrize("bad_value", ["0", "-1", "-3600"])
    def test_max_watch_secs_cli_flag_rejects_non_positive(self, capsys, bad_value):
        """§9.3 #26 B2-CLI — production check is `if args.max_watch_secs
        <= 0`. The 0 path was already covered; negative values share the
        same branch but were unexercised. Parametrize so a future drift
        like `if args.max_watch_secs == 0` (off-by-one strictness) would
        let -1 silently pass the validation and produce a no-cap regression.
        """
        import tools.playwright_smoke as ps
        ap_args = ["--project-id", "x", "--max-watch-secs", bad_value]
        rc = ps.main(ap_args)
        assert rc == 2
        captured = capsys.readouterr()
        assert "--max-watch-secs must be > 0" in captured.err

    def test_max_watch_secs_cli_flag_sets_module_cap_on_positive(self, monkeypatch):
        """§9.3 #26 B2-CLI — *behavioral* check that a valid value actually
        installs the module-global `_MAX_WATCH_SECS_CAP`. The production
        code uses `globals()["_MAX_WATCH_SECS_CAP"] = args.max_watch_secs`,
        an indirect assignment that a refactor could silently revert to a
        plain local (which would silently disable the cap and reintroduce
        the §9.3 #22 data-loss class).

        Intercept the very next external call after cap install
        (Api.project) with a sentinel exception so we exit main()
        deterministically without requiring a live daemon. Then assert
        the cap WAS set despite the early bail.
        """
        import tools.playwright_smoke as ps

        # Reset cap to a known sentinel so we can detect the assignment.
        monkeypatch.setattr(ps, "_MAX_WATCH_SECS_CAP", None)

        class _StopAfterCap(Exception):
            pass

        def fake_project(self, project_id):  # noqa: ARG001
            # Cap is installed earlier in main(); raise here to bypass
            # the rest of main() without needing a real daemon.
            raise _StopAfterCap("stopping after cap install")

        monkeypatch.setattr(ps.Api, "project", fake_project)

        ap_args = [
            "--project-id", "x",
            "--modes", "initial",
            "--max-watch-secs", "600",
        ]
        with pytest.raises(_StopAfterCap):
            ps.main(ap_args)

        assert ps._MAX_WATCH_SECS_CAP == 600, (
            "After main() processes --max-watch-secs 600, the module-global "
            "_MAX_WATCH_SECS_CAP must equal 600 so _capped_max_seconds() "
            "actually clamps every mode's watch budget. A regression where "
            "the assignment becomes local instead of global would silently "
            "disable §9.3 #22 B2 — this behavioral pin catches that."
        )

    def test_run_one_iter_passes_max_watch_secs_to_child(self, monkeypatch, tmp_path):
        """Child cmd must include --max-watch-secs <per_iter_timeout - 30>
        so the global cap installs before any watch starts."""
        import tools.phase145_uat.run_session as rs

        captured_cmd: list[str] = []

        class FakeProc:
            pid = 1
            returncode = 0
            def communicate(self, timeout=None):  # noqa: ARG002
                return ("", "")

        def fake_popen(cmd, **kwargs):  # noqa: ARG001
            captured_cmd.extend(cmd)
            return FakeProc()

        monkeypatch.setattr(rs.subprocess, "Popen", fake_popen)
        monkeypatch.setattr(rs.os, "getpgid", lambda pid: pid)

        op = OP_BY_ID["Op-1"]
        out_root = tmp_path / "out"
        out_root.mkdir()
        rs.run_one_iter(
            op, project_id="pid", api_url="http://x", dashboard_url="http://y",
            out_root=out_root, per_iter_timeout=900,
        )

        assert "--max-watch-secs" in captured_cmd
        idx = captured_cmd.index("--max-watch-secs")
        # 900 - 30 = 870
        assert captured_cmd[idx + 1] == "870", (
            f"Child watch cap must be per_iter_timeout - 30 = 870. "
            f"Got: {captured_cmd[idx + 1]}"
        )

    def test_per_iter_timeout_below_90_raises_value_error(self, tmp_path):
        """§9.3 #23 B2-FLOOR — historical behavior was
        `max(60, per_iter_timeout - 30)` which inverts the parent/child
        SIGKILL relationship when `per_iter_timeout < 90` (parent kills
        the group at e.g. 10 s while the child still believes it has 60 s
        to snapshot). The corrected contract: raise ValueError loudly so
        the operator fixes their config rather than silently losing
        timeout-snapshot evidence.
        """
        import tools.phase145_uat.run_session as rs

        op = OP_BY_ID["Op-1"]
        out_root = tmp_path / "out"
        out_root.mkdir()
        # Exhaustively cover the inversion range plus a value just below
        # the threshold. 89 must also fail — the boundary is strict (>=).
        for bad_timeout in (10, 30, 60, 89):
            with pytest.raises(ValueError, match="per_iter_timeout"):
                rs.run_one_iter(
                    op, project_id="pid", api_url="http://x", dashboard_url="http://y",
                    out_root=out_root, per_iter_timeout=bad_timeout,
                )

    def test_child_watch_cap_at_per_iter_timeout_90_is_60s(self, monkeypatch, tmp_path):
        """§9.3 #23 B2-FLOOR boundary — 90 s is the minimum supported value
        and produces a 60 s child cap (90 - 30 = 60). Pins the boundary so
        a future drift like `if per_iter_timeout <= 90:` (off-by-one) is
        caught by this test rather than silently shrinking the floor.
        """
        import tools.phase145_uat.run_session as rs

        captured_cmd: list[str] = []

        class FakeProc:
            pid = 1
            returncode = 0
            def communicate(self, timeout=None):  # noqa: ARG002
                return ("", "")

        def fake_popen(cmd, **kwargs):  # noqa: ARG001
            captured_cmd.extend(cmd)
            return FakeProc()

        monkeypatch.setattr(rs.subprocess, "Popen", fake_popen)
        monkeypatch.setattr(rs.os, "getpgid", lambda pid: pid)

        op = OP_BY_ID["Op-1"]
        out_root = tmp_path / "out"
        out_root.mkdir()
        rs.run_one_iter(
            op, project_id="pid", api_url="http://x", dashboard_url="http://y",
            out_root=out_root, per_iter_timeout=90,
        )

        idx = captured_cmd.index("--max-watch-secs")
        assert captured_cmd[idx + 1] == "60", (
            "At the per_iter_timeout=90 boundary, child cap must be 60 "
            "(= 90 - 30). Got: " + captured_cmd[idx + 1]
        )

    # ── §9.3 #33 PR-F F6 — argparse-level --per-iter-timeout validation ──

    @pytest.mark.parametrize("bad_value", ["10", "30", "60", "89"])
    def test_main_rejects_per_iter_timeout_below_90_at_argparse(self, capsys, bad_value):
        """§9.3 #33 PR-F F6 — PR-E's ValueError in run_one_iter was
        unhandled by main(): an operator passing --per-iter-timeout 60
        would crash the entire UAT session with an unhandled traceback
        AFTER the daemon health probe. Move the floor check to argparse
        so the failure is a clean SystemExit(2) BEFORE any work begins.
        """
        import tools.phase145_uat.run_session as rs

        with pytest.raises(SystemExit) as exc_info:
            rs.main([
                "--project-id", "x",
                "--operations", "Op-1",
                "--iterations", "1",
                "--output", "/tmp/scorecard.md",
                "--per-iter-timeout", bad_value,
            ])
        assert exc_info.value.code == 2, (
            f"argparse rejection must exit 2, not propagate ValueError. "
            f"Got code={exc_info.value.code}"
        )
        captured = capsys.readouterr()
        assert "--per-iter-timeout" in captured.err
        assert "≥ 90" in captured.err or "90s" in captured.err, (
            "Error message must mention the 90s minimum so the operator knows "
            "what to change."
        )

    def test_main_rejects_non_integer_per_iter_timeout(self, capsys):
        """§9.3 #33 PR-F F6 — argparse type fn must also handle non-integer
        input (e.g. operator typo). int() raising surfaces a confusing
        builtin error; the custom type fn wraps it cleanly.
        """
        import tools.phase145_uat.run_session as rs

        with pytest.raises(SystemExit) as exc_info:
            rs.main([
                "--project-id", "x",
                "--operations", "Op-1",
                "--iterations", "1",
                "--output", "/tmp/scorecard.md",
                "--per-iter-timeout", "ninety",
            ])
        assert exc_info.value.code == 2
        captured = capsys.readouterr()
        assert "--per-iter-timeout" in captured.err
        assert "integer" in captured.err.lower()


class TestMonotonicClock:
    """B3 — watch_until_idle elapsed math must use time.monotonic(), not
    time.time(). Laptop sleep mid-iter (lid closed) or NTP step causes
    wall-clock jumps that fire false timeouts and mis-schedule
    --refresh-at-secs / --update-at-secs. Source-level pin: assert the
    function references time.monotonic() and the elapsed math uses the
    monotonic variant rather than wall.
    """

    def test_watch_until_idle_uses_monotonic_for_t0(self):
        import inspect
        import tools.playwright_smoke as ps
        src = inspect.getsource(ps.watch_until_idle)
        assert "t0_mono = time.monotonic()" in src, (
            "B3 regression: watch_until_idle must initialise t0 from "
            "time.monotonic(), not time.time(). Wall-clock breaks under "
            "laptop sleep / NTP step."
        )

    def test_watch_until_idle_separates_now_mono_from_now_wall(self):
        """now_mono drives elapsed math + next_poll; now_wall drives the
        Event timestamp so log readers can still correlate with daemon
        wall-clock logs. Both must be present.
        """
        import inspect
        import tools.playwright_smoke as ps
        src = inspect.getsource(ps.watch_until_idle)
        assert "now_mono = time.monotonic()" in src
        assert "now_wall = time.time()" in src
        # elapsed math now uses the monotonic snapshot.
        assert "elapsed = now_mono - t0_mono" in src

    def test_idle_since_and_next_poll_are_monotonic(self):
        """B3 strengthened pin: the PR claim 'next_poll / idle_since both
        monotonic' must actually hold ─ otherwise a partial revert that
        left t0_mono in place but switched next_poll back to wall would
        silently re-introduce sleep-jump bugs. Pin the specific call
        sites, not just the symbol presence.
        """
        import inspect
        import re
        import tools.playwright_smoke as ps
        src = inspect.getsource(ps.watch_until_idle)
        # next_poll must compare against and assign from now_mono.
        assert re.search(r"if\s+now_mono\s*>=\s*next_poll", src), (
            "B3 regression: `if now >= next_poll` must use now_mono. "
            "Wall-clock would mis-schedule polls under sleep/NTP."
        )
        assert re.search(r"next_poll\s*=\s*now_mono\s*\+\s*poll_interval", src), (
            "B3 regression: `next_poll = now + poll_interval` must use "
            "now_mono so the schedule advances linearly across sleep."
        )
        # idle_since assignment + compare both use now_mono.
        assert "idle_since = now_mono" in src, (
            "B3 regression: `idle_since = now` must use now_mono so the "
            "settle-window math survives wall-clock jumps."
        )
        assert "now_mono - idle_since" in src, (
            "B3 regression: `(now - idle_since) >= settle_seconds` must "
            "use now_mono - idle_since for the settle comparison."
        )

    def test_event_timestamps_in_watch_loop_use_now_wall(self):
        """B3 strengthened pin: Event(...) calls inside the watch loop
        should use now_wall (so timestamps remain correlatable to wall-
        clock daemon logs). Catch a partial revert where someone re-
        introduced Event(now, ...) and `now` is monotonic.
        """
        import inspect
        import re
        import tools.playwright_smoke as ps
        src = inspect.getsource(ps.watch_until_idle)
        # No stray `Event(now,` (must be now_wall or time.time() refetch).
        # We use a negative lookahead so `now_wall` / `now_mono` still match
        # explicitly when expected.
        stray = re.findall(r"Event\(now\s*,", src)
        assert stray == [], (
            f"B3 regression: found {len(stray)} `Event(now, ...)` calls "
            f"in watch_until_idle. Each must be `Event(now_wall, ...)` "
            f"(wall) or `Event(time.time(), ...)` (refetch). Stray usage "
            f"would produce monotonic-seconds Event timestamps that "
            f"cannot be correlated with daemon logs."
        )


class TestOp4HttpxTeardown:
    """B4 — httpx.TimeoutException / HTTPError raised by api.run_all in
    the scheduled_update path (§9.3 #20 daemon-side rebuild stall
    surfacing through Op-4) must be downgraded to a note event, not an
    error. Pre-fix this crashed scheduled_update → bubbled through
    watch_until_idle → tripped Playwright teardown → Op-4 status=ERR
    with the §9.3 #21 contextlib.py:158 traceback.
    """

    def test_scheduled_update_downgrades_httpx_timeout_to_note(self):
        """Source-level pin: the scheduled_update except block must call
        isinstance(e, (httpx.TimeoutException, httpx.HTTPError)) and
        route to a `note` event when True.
        """
        import inspect
        import tools.playwright_smoke as ps
        src = inspect.getsource(ps.watch_until_idle)
        assert "isinstance(" in src
        assert "httpx.TimeoutException" in src
        assert "httpx.HTTPError" in src
        # The new branch must produce a note, not an error_count++.
        assert "scheduled_update_transport_error" in src

    def test_main_closes_api_http_in_finally(self):
        """main() must close api.http via try/finally so a pending socket
        does not race sync_playwright()'s teardown.
        """
        import inspect
        import tools.playwright_smoke as ps
        src = inspect.getsource(ps.main)
        assert "api.http.close()" in src, (
            "B4 regression: api.http must be closed in main()'s finally "
            "block. Letting it gc during sync_playwright teardown "
            "produces §9.3 #21's contextlib.py:158 traceback."
        )
        # Must be in a finally block (not just in the happy path).
        assert "finally:" in src

    def test_httpx_downgrade_branch_does_not_increment_error_count(self):
        """B4 strengthened pin: a regression like
            elif is_httpx_transport_error:
                ctx.log(Event(..., "error", ...))
                ctx.summary.error_count += 1
        would still satisfy the original substring assertions while
        re-breaking §9.3 #20/#21. Pin the structural shape: the
        is_httpx_transport_error branch must produce a `note` event AND
        must NOT increment error_count.
        """
        import inspect
        import re
        import tools.playwright_smoke as ps
        src = inspect.getsource(ps.watch_until_idle)

        # Find the `elif is_httpx_transport_error:` block and capture
        # only lines INDENTED MORE DEEPLY than the elif itself ─ i.e.
        # the branch body, stopping at the sibling `else:` (which sits
        # at the same indent as the elif). A naive `(.*\n){1,N}` would
        # straddle into the else: branch and falsely match its
        # error_count++ usage.
        elif_match = re.search(
            r"^( *)elif\s+is_httpx_transport_error\s*:\s*\n", src, re.MULTILINE,
        )
        assert elif_match is not None, (
            "B4 regression: `elif is_httpx_transport_error:` branch "
            "missing from scheduled_update except block. The transport-"
            "error path would fall through to `else: error_count += 1` "
            "and resurrect §9.3 #21."
        )
        elif_indent = len(elif_match.group(1))
        body_lines: list[str] = []
        for line in src[elif_match.end():].splitlines():
            stripped = line.lstrip(" ")
            if not stripped:
                body_lines.append(line)
                continue
            line_indent = len(line) - len(stripped)
            if line_indent <= elif_indent:
                break
            body_lines.append(line)
        branch_body = "\n".join(body_lines)
        assert '"note"' in branch_body or "'note'" in branch_body, (
            f"B4 regression: httpx transport-error branch must log a "
            f"`note` event, not an `error`. Branch body:\n{branch_body}"
        )
        assert "error_count" not in branch_body, (
            f"B4 regression: httpx transport-error branch must NOT "
            f"increment error_count ─ that would turn a known daemon "
            f"stall into a smoke FAIL. Branch body:\n{branch_body}"
        )


# ── §9.3 #22 B5 — cancel_and_quiesce partial-failure tests ───────


class TestCancelQuiescePartialFailure:
    """B5 — per-group cancel outcomes must all surface in the notes
    string. Pre-PR-B the loop visits every target (good), but the
    notes assembly was never tested under a mixed 200/500 outcome —
    a future refactor could regress it to bail-on-first-failure
    without anyone noticing until a real partial-failure showed up
    in production.
    """

    def test_partial_failure_surfaces_per_group_status(self, monkeypatch):
        """fast_sync POST returns 200 (cancelled), deep_enrichment
        returns 500 (cancel-500). Both outcomes must appear in detail
        so a reviewer sees the partial state, not just the first event.
        """
        import tools.phase145_uat.run_session as rs

        class FakeResp:
            def __init__(self, code: int = 200, body: dict | None = None):
                self.status_code = code
                self._body = body if body is not None else {"data": {}}
            def json(self):
                return self._body

        def fake_get(url, *, timeout=None, **kw):  # noqa: ARG001
            return FakeResp(200, {"data": {
                "fast_sync": {"phase": "running"},
                "deep_enrichment": {"phase": "running"},
                "finalize": None,
            }})

        post_calls: list[str] = []
        def fake_post(url, *, json=None, timeout=None, **kw):  # noqa: ARG001
            grp = json["group"]
            post_calls.append(grp)
            if grp == "fast_sync":
                return FakeResp(200)
            return FakeResp(500, {"error": "Internal Server Error"})

        monkeypatch.setattr(rs.httpx, "get", fake_get)
        monkeypatch.setattr(rs.httpx, "post", fake_post)
        monkeypatch.setattr(rs, "wait_for_pipeline_idle", lambda *a, **k: False)

        quiesced, detail = rs.cancel_and_quiesce("http://x", "pid", max_seconds=0.5)

        # Both groups visited even though deep_enrichment 500'd.
        assert sorted(post_calls) == ["deep_enrichment", "fast_sync"]
        # Per-group outcome surfaced so the reviewer sees both.
        assert "fast_sync:cancelled" in detail
        assert "deep_enrichment:cancel-500" in detail
        # wait_for_pipeline_idle returned False → still-busy detail.
        assert quiesced is False
        assert "still busy" in detail

    def test_2xx_classification_is_status_code_only(self, monkeypatch):
        """§9.3 #27 B5-NAMING — production code branches on `r.status_code`
        and NEVER inspects the body. Old test name overpromised by
        suggesting we tolerate "unexpected schemas"; tighten by making
        the FakeResp body raise loudly if ever parsed — that way a future
        body-parsing regression like `if r.json().get("status") ==
        "cancelled":` fails this test instead of silently mis-classifying.
        """
        import tools.phase145_uat.run_session as rs

        class FakeResp:
            def __init__(self, code: int = 200):
                self.status_code = code
            def json(self):
                # §9.3 #27 B5-NAMING — if production parses the cancel
                # response body, fail loudly so the regression is visible.
                raise AssertionError(
                    "FakeResp.json() called: production cancel-classification "
                    "must rely on status_code only. If a future change inspects "
                    "the body, update both this test AND its docstring."
                )

        class FakeStatusResp:
            """Distinct response shape for the /pipeline/status GET path —
            wait_for_pipeline_idle is monkey-patched anyway, but the inline
            status-check in cancel_and_quiesce reads .json() to learn which
            groups are still active. Provide a real body here.
            """
            status_code = 200
            def json(self):
                return {"data": {
                    "fast_sync": {"phase": "running"},
                    "deep_enrichment": None,
                    "finalize": None,
                }}

        def fake_get(url, *, timeout=None, **kw):  # noqa: ARG001
            return FakeStatusResp()

        def fake_post(url, *, json=None, timeout=None, **kw):  # noqa: ARG001
            # 200 OK; body would raise AssertionError if production parsed it.
            return FakeResp(200)

        monkeypatch.setattr(rs.httpx, "get", fake_get)
        monkeypatch.setattr(rs.httpx, "post", fake_post)
        monkeypatch.setattr(rs, "wait_for_pipeline_idle", lambda *a, **k: True)

        quiesced, detail = rs.cancel_and_quiesce("http://x", "pid", max_seconds=0.5)
        assert quiesced is True
        assert "fast_sync:cancelled" in detail
        # No "cancel-err" or "cancel-200" parse error leaked through.
        assert "cancel-err" not in detail

    def test_first_group_failure_does_not_short_circuit_remaining_groups(self, monkeypatch):
        """B5-BAIL: the partial-failure test above fails the LAST group;
        a bail-on-first-failure regression (`if r.status_code != 200:
        return notes, ...`) would still pass it. Pin the opposite case:
        fast_sync (FIRST iterated) returns 500, deep_enrichment must
        still get POSTed AND its outcome must appear in detail.
        """
        import tools.phase145_uat.run_session as rs

        class FakeResp:
            def __init__(self, code: int = 200, body: dict | None = None):
                self.status_code = code
                self._body = body if body is not None else {"data": {}}
            def json(self):
                return self._body

        def fake_get(url, *, timeout=None, **kw):  # noqa: ARG001
            return FakeResp(200, {"data": {
                "fast_sync": {"phase": "running"},
                "deep_enrichment": {"phase": "running"},
                "finalize": None,
            }})

        post_calls: list[str] = []
        def fake_post(url, *, json=None, timeout=None, **kw):  # noqa: ARG001
            grp = json["group"]
            post_calls.append(grp)
            if grp == "fast_sync":
                # FIRST iterated group returns 500.
                return FakeResp(500, {"error": "Internal Server Error"})
            return FakeResp(200)

        monkeypatch.setattr(rs.httpx, "get", fake_get)
        monkeypatch.setattr(rs.httpx, "post", fake_post)
        monkeypatch.setattr(rs, "wait_for_pipeline_idle", lambda *a, **k: True)

        quiesced, detail = rs.cancel_and_quiesce("http://x", "pid", max_seconds=0.5)

        # Both targets visited despite fast_sync 500'ing first.
        assert sorted(post_calls) == ["deep_enrichment", "fast_sync"], (
            f"B5-BAIL: bail-on-first-failure regression would leave "
            f"deep_enrichment unvisited. Got post_calls={post_calls}."
        )
        assert "fast_sync:cancel-500" in detail
        assert "deep_enrichment:cancelled" in detail


# ── §9.3 #22 B6 — parse_iter_result empty-events.jsonl regression ─


class TestParseIterResultEmptyEvents:
    """B6 — pin the §9.3 #17 "bare-fail empty-notes" row class so a
    future refactor can't silently regress to fabricating notes from
    missing data or crashing on an empty events.jsonl.
    """

    def test_pass_true_with_empty_events_jsonl_produces_pass_row(self, tmp_path):
        """summary.pass=True + zero events ⇒ clean pass, empty notes.
        This is the happy-path baseline that any "surface evidence on
        fail" code path must not pollute.
        """
        op = _op("Op-1")
        run_dir = _write_smoke_output(
            tmp_path,
            mode=op.smoke_mode,
            summary={"mode": op.smoke_mode, "started_at": 1.0, "ended_at": 2.0,
                     "pass": True, "desync_count": 0, "anomaly_count": 0,
                     "invariant_failure_count": 0, "error_count": 0,
                     "stages_seen": [], "trigger_reason": "", "notes": []},
            events=[],
        )
        r = parse_iter_result(op, 1, run_dir)
        assert r.status == "pass"
        assert r.notes == ""
        assert all(r.invariants.values())

    def test_pass_false_with_empty_events_jsonl_is_bare_fail(self, tmp_path):
        """summary.pass=False + zero events ⇒ status=fail with empty
        notes. This is the §9.3 #17 row class: smoke marked it failed
        but produced no error/desync/invariant evidence to surface.
        The renderer's bare-fail trend depends on this row staying
        empty-notes so a count of "fail with no evidence" stays
        accurate. Past refactors have tried to fabricate notes here;
        this test pins the empty-string contract.
        """
        op = _op("Op-1")
        run_dir = _write_smoke_output(
            tmp_path,
            mode=op.smoke_mode,
            summary={"mode": op.smoke_mode, "started_at": 1.0, "ended_at": 2.0,
                     "pass": False, "desync_count": 0, "anomaly_count": 0,
                     "invariant_failure_count": 0, "error_count": 0,
                     "stages_seen": [], "trigger_reason": "", "notes": []},
            events=[],
        )
        r = parse_iter_result(op, 1, run_dir)
        assert r.status == "fail"
        assert r.notes == "", (
            "B6: bare-fail rows (pass=False with no error/desync/invariant "
            "events) must render with empty notes, not a fabricated string. "
            "The §9.3 #17 trend counter depends on this contract."
        )
        # Failures list also empty because no invariant_failure event.
        assert r.failures == []

    def test_pass_false_with_missing_events_file_does_not_crash(self, tmp_path):
        """A subprocess that crashed before writing events.jsonl (rare
        but observed) must not raise from parse_iter_result. Status =
        fail, notes empty (same contract as empty events.jsonl).
        """
        op = _op("Op-1")
        run_dir = tmp_path / "run_x"
        mode_dir = run_dir / op.smoke_mode
        mode_dir.mkdir(parents=True)
        (mode_dir / "summary.json").write_text(json.dumps({
            "mode": op.smoke_mode, "started_at": 1.0, "ended_at": 2.0,
            "pass": False, "desync_count": 0, "anomaly_count": 0,
            "invariant_failure_count": 0, "error_count": 0,
            "stages_seen": [], "trigger_reason": "", "notes": [],
        }))
        # No events.jsonl on disk.
        r = parse_iter_result(op, 1, run_dir)
        assert r.status == "fail"
        assert r.notes == ""


# ── §9.3 #22 B7 — _summarise_event_kind + _md_cell integration ────


class TestSummariseEventKindMdCellIntegration:
    """B7 — parse_iter_result builds the raw notes via
    `_summarise_event_kind` (+ `_clip_notes`); render_scorecard later
    wraps every cell through `_md_cell` at the markdown emit boundary.
    If a detail string contains a pipe or newline, the row must stay on
    a single line with the pipe escaped. The two helpers were
    individually tested; this pins the integration contract: notes
    survive the parse_iter_result → render_scorecard `_md_cell` wrap.
    """

    def test_pipe_in_event_detail_escaped_at_md_cell_boundary(self):
        """An error detail containing `|` (e.g. "cmd|grep failed") must
        not split the SCORECARD row. _summarise_event_kind formats it
        with surrounding quotes; _md_cell escapes the `|`. Together the
        result is a single-cell value with the pipe preserved + escaped.
        """
        from tools.phase145_uat.run_session import _md_cell, _summarise_event_kind
        events = [{"detail": "cmd|grep failed"}]
        summary = _summarise_event_kind(events, "error", "detail")
        cell = _md_cell(summary)
        # Pipe escaped (markdown-safe).
        assert "\\|" in cell
        # Bare pipe must not appear (would split the cell).
        assert "|" not in cell.replace("\\|", "")
        # Detail content preserved aside from the escape.
        assert "cmd" in cell and "grep" in cell

    def test_newline_in_event_detail_collapsed_at_md_cell_boundary(self):
        """An error detail with a newline (e.g. a Python traceback
        fragment) must collapse to ` · ` per _md_cell, not split the
        markdown row.
        """
        from tools.phase145_uat.run_session import _md_cell, _summarise_event_kind
        events = [{"detail": "Traceback\nFile foo.py line 1"}]
        summary = _summarise_event_kind(events, "error", "detail")
        cell = _md_cell(summary)
        assert "\n" not in cell
        assert " · " in cell

    def test_multiple_events_with_mixed_metacharacters(self):
        """Combined: error+desync events, mixed pipes/newlines, run
        through the full pipeline (parse_iter_result-style assembly).
        Result must be single-line + pipe-escaped + clipped to
        _NOTES_MAX_LEN.
        """
        from tools.phase145_uat.run_session import (
            _clip_notes,
            _md_cell,
            _summarise_event_kind,
        )
        error_events = [
            {"detail": "rebuild failed|bad config"},
            {"detail": "TIMEOUT\nstderr tail: stuck"},
        ]
        desync_events = [
            {"subtype": "progress_gap|api>>dom"},
        ]
        # Mirror the parse_iter_result assembly verbatim.
        parts = [
            _summarise_event_kind(error_events, "error", "detail"),
            _summarise_event_kind(desync_events, "desync", "subtype"),
        ]
        clipped = _clip_notes("; ".join(parts))
        cell = _md_cell(clipped)
        # Single-line.
        assert "\n" not in cell
        # Pipes escaped.
        assert "|" not in cell.replace("\\|", "")
        # Within the notes cap (md_cell does not change length materially).
        assert len(cell) <= _NOTES_MAX_LEN + 10  # +10 slack for `\|` escapes


class TestRetryNonPass:
    """§9.3 #6 — `--retry-non-pass` resume flag.

    The most common long-session resume case is "daemon died on iter N,
    restarted daemon, re-run the failures" — pre-fix the operator had to
    hand-edit the manifest JSON because `is_completed` treats every
    terminal status (pass/fail/error/skipped) as done. The flag drops
    non-pass results from the loaded manifest so those iters re-run,
    while plain `--resume` keeps its skip-everything-recorded semantics.
    """

    def _manifest_with(self, statuses: list[str]) -> "SessionManifest":
        m = SessionManifest(
            session_id="2026-07-22T000000Z",
            project_id="p",
            iterations=len(statuses),
            operations=["Op-1"],
            api_url="http://127.0.0.1:1",
            dashboard_url="http://127.0.0.1:1",
            out_root="out",
        )
        for i, st in enumerate(statuses, start=1):
            m.completed.append(
                IterResult(op_id="Op-1", iter_num=i, run_dir="", status=st)
            )
        return m

    def test_apply_retry_non_pass_drops_non_pass_keeps_pass(self):
        import tools.phase145_uat.run_session as rs

        m = self._manifest_with(["pass", "fail", "error", "skipped"])
        dropped = rs._apply_retry_non_pass(m)
        assert dropped == 3
        assert [r.status for r in m.completed] == ["pass"]

    def test_apply_retry_non_pass_noop_when_all_pass(self):
        import tools.phase145_uat.run_session as rs

        m = self._manifest_with(["pass", "pass"])
        dropped = rs._apply_retry_non_pass(m)
        assert dropped == 0
        assert len(m.completed) == 2

    def test_retry_non_pass_without_resume_is_cli_error(self, capsys, tmp_path):
        """Passing the flag without --resume is a misconfiguration (there
        is nothing to retry in a fresh session). Loud rc=2, not a silent
        no-op — matching the harness's WARN→fatal philosophy (Lens C #6).
        """
        import tools.phase145_uat.run_session as rs

        rc = rs.main([
            "--project-id", "x",
            "--operations", "Op-1",
            "--output", str(tmp_path / "s.md"),
            "--retry-non-pass",
        ])
        assert rc == 2
        captured = capsys.readouterr()
        assert "--retry-non-pass" in captured.err
        assert "--resume" in captured.err

    def test_resume_with_retry_flag_drops_in_memory_but_preserves_disk_on_abort(
        self, capsys, tmp_path
    ):
        """The drop happens in memory after manifest load; the on-disk
        manifest is NOT rewritten until the first new iter result lands.
        An aborted resume (daemon down → rc 3) must not have destroyed
        the recorded history.
        """
        import tools.phase145_uat.run_session as rs

        m = self._manifest_with(["pass", "fail"])
        p = tmp_path / "s.md.manifest.json"
        p.write_text(json.dumps(m.to_json()))

        rc = rs.main([
            "--project-id", "p",
            "--operations", "Op-1",
            "--output", str(tmp_path / "s.md"),
            "--resume", str(p),
            "--retry-non-pass",
            "--api-url", "http://127.0.0.1:1",
        ])
        assert rc == 3  # daemon unreachable — aborted before any iter ran
        out = capsys.readouterr().out
        assert "dropped 1 non-pass" in out
        on_disk = json.loads(p.read_text())
        assert len(on_disk["completed"]) == 2, (
            "aborted resume must not rewrite the manifest — history would "
            "be silently lost with no work done in exchange"
        )


class TestCaptureToFile:
    """§9.3 #5 — stream child stdout to a capture file.

    Pre-fix, run_one_iter sent child stdout to DEVNULL (Lens D #3 OOM
    guard) which left an unattended operator with ZERO progress signal
    during a 15-minute iter. Streaming to a file keeps memory flat while
    making `tail -f` (or an orchestrating agent's Read) work.
    """

    def _fake_popen_capturing(self, captured: dict):
        class FakeProc:
            pid = 55555
            returncode = 0

            def communicate(self, timeout=None):  # noqa: ARG002
                return ("", "")

        def fake(cmd, **kwargs):
            captured["cmd"] = cmd
            captured["kwargs"] = kwargs
            return FakeProc()

        return fake

    def test_capture_path_streams_stdout_to_file(self, monkeypatch, tmp_path):
        import tools.phase145_uat.run_session as rs

        captured: dict = {}
        monkeypatch.setattr(rs.subprocess, "Popen", self._fake_popen_capturing(captured))
        monkeypatch.setattr(rs.os, "getpgid", lambda pid: pid)
        out_root = tmp_path / "out"
        out_root.mkdir()
        cap = tmp_path / "capture" / "sess_Op-1_iter1.log"

        rs.run_one_iter(
            OP_BY_ID["Op-1"],
            project_id="p",
            api_url="http://x",
            dashboard_url="http://y",
            out_root=out_root,
            per_iter_timeout=90,
            capture_path=cap,
        )

        stdout = captured["kwargs"]["stdout"]
        assert stdout is not subprocess.DEVNULL
        assert Path(stdout.name) == cap, (
            "child stdout must stream to the caller-provided capture file"
        )
        assert stdout.closed, "capture handle must be closed after the child exits"
        assert cap.is_file(), "parent must create the capture dir + file"

    def test_default_stdout_is_devnull(self, monkeypatch, tmp_path):
        """Without capture_path the Lens D #3 DEVNULL behavior is
        preserved (RAM-flat for callers that don't want capture)."""
        import tools.phase145_uat.run_session as rs

        captured: dict = {}
        monkeypatch.setattr(rs.subprocess, "Popen", self._fake_popen_capturing(captured))
        monkeypatch.setattr(rs.os, "getpgid", lambda pid: pid)
        out_root = tmp_path / "out"
        out_root.mkdir()

        rs.run_one_iter(
            OP_BY_ID["Op-1"],
            project_id="p",
            api_url="http://x",
            dashboard_url="http://y",
            out_root=out_root,
            per_iter_timeout=90,
        )

        assert captured["kwargs"]["stdout"] is subprocess.DEVNULL

    def test_capture_handle_closed_on_timeout(self, monkeypatch, tmp_path):
        """The TimeoutExpired path (SIGKILL + drain) must also close the
        capture handle — a leaked fd per timed-out iter accumulates over
        an hours-long session."""
        import tools.phase145_uat.run_session as rs

        captured: dict = {}

        class FakeProc:
            pid = 55556
            returncode = None
            _calls = 0

            def communicate(self, timeout=None):  # noqa: ARG002
                FakeProc._calls += 1
                if FakeProc._calls == 1:
                    raise subprocess.TimeoutExpired(cmd="x", timeout=90)
                return ("", "")

        def fake(cmd, **kwargs):
            captured["kwargs"] = kwargs
            return FakeProc()

        monkeypatch.setattr(rs.subprocess, "Popen", fake)
        monkeypatch.setattr(rs.os, "getpgid", lambda pid: pid)
        monkeypatch.setattr(rs, "_kill_pgid_safely", lambda pgid: None)
        out_root = tmp_path / "out"
        out_root.mkdir()
        cap = tmp_path / "cap.log"

        run_dir, rc, _ = rs.run_one_iter(
            OP_BY_ID["Op-1"],
            project_id="p",
            api_url="http://x",
            dashboard_url="http://y",
            out_root=out_root,
            per_iter_timeout=90,
            capture_path=cap,
        )
        assert rc == 124
        assert captured["kwargs"]["stdout"].closed

    def test_main_threads_capture_path(self):
        """Structural pin — main() must pass capture_path to run_one_iter;
        a refactor that drops the pass-through silently reverts the
        operator to zero progress signal."""
        import inspect

        import tools.phase145_uat.run_session as rs

        src = inspect.getsource(rs.main)
        assert "capture_path=" in src


class TestWatchBudgetRaise:
    """Big-repo enabler — the --max-watch-secs cap becomes the
    authoritative watch budget for build/rebuild watches (it may RAISE
    the built-in 60m/30m budgets, not only clamp them), while short
    scoped-reset watches (60s) remain clamp-only.

    Pre-fix, `_capped_max_seconds` was min()-only, so a HomeColab-class
    rebuild (45-90 min) timed out at the built-in 60m regardless of
    --per-iter-timeout. Single-knob contract after this change:
    run_session's --per-iter-timeout N flows to the child as
    --max-watch-secs (N-30), which IS the watch budget for heavy modes.
    """

    def test_effective_no_cap_identity(self, monkeypatch):
        import tools.playwright_smoke as ps

        monkeypatch.setattr(ps, "_MAX_WATCH_SECS_CAP", None)
        assert ps._effective_watch_budget(3600, raisable=True) == 3600
        assert ps._effective_watch_budget(60, raisable=False) == 60

    def test_effective_raisable_uses_cap_when_higher(self, monkeypatch):
        import tools.playwright_smoke as ps

        monkeypatch.setattr(ps, "_MAX_WATCH_SECS_CAP", 7170)
        assert ps._effective_watch_budget(3600, raisable=True) == 7170, (
            "a cap ABOVE the built-in budget must raise it — big real repos "
            "(HomeColab 45-90min rebuilds) need watches beyond the 60m default"
        )

    def test_effective_raisable_clamps_when_cap_lower(self, monkeypatch):
        import tools.playwright_smoke as ps

        monkeypatch.setattr(ps, "_MAX_WATCH_SECS_CAP", 600)
        assert ps._effective_watch_budget(3600, raisable=True) == 600, (
            "B2 SIGKILL-horizon clamping must survive the raise change"
        )

    def test_effective_non_raisable_never_raises(self, monkeypatch):
        import tools.playwright_smoke as ps

        monkeypatch.setattr(ps, "_MAX_WATCH_SECS_CAP", 7170)
        assert ps._effective_watch_budget(60, raisable=False) == 60, (
            "scoped-reset watches keep their deliberate 60s budget even "
            "under a large cap"
        )
        monkeypatch.setattr(ps, "_MAX_WATCH_SECS_CAP", 30)
        assert ps._effective_watch_budget(60, raisable=False) == 30

    def test_watch_until_idle_uses_effective_budget(self):
        import inspect

        import tools.playwright_smoke as ps

        src = inspect.getsource(ps.watch_until_idle)
        assert "_effective_watch_budget(" in src
        assert "budget_raisable" in src

    def test_scoped_reset_watch_not_raisable(self):
        import inspect

        import tools.playwright_smoke as ps

        src = inspect.getsource(ps.run_reset_scoped_ui)
        assert "budget_raisable=False" in src, (
            "run_reset_scoped_ui's 60s watch must opt out of budget "
            "raising — a reset that hangs for the full raised budget "
            "would burn an hours-long session on a 60s operation"
        )


class TestPauseResumeScheduledActions:
    """Op-5 — pause/resume mid-rebuild scheduled actions.

    Closes the pause-coverage gap in the op matrix: Op-1..Op-4 exercise
    initial/incremental/rebuild/refresh/update but nothing ever drives
    the state machine through running→pausing→paused→running while the
    UI is observed. The pipeline-testing skill's P1-P6 matrix stays the
    manual/backend companion; Op-5 is its automated UI-facing slice.
    """

    # ── pure scheduler ────────────────────────────────────────────

    def test_pause_fires_only_after_threshold_and_with_target(self):
        import tools.playwright_smoke as ps

        p, r, actions = ps._advance_pause_actions(
            10.0, pause_at_secs=25.0, resume_at_secs=55.0,
            pause_fired=False, resume_fired=False, pause_target_available=True,
        )
        assert (p, r, actions) == (False, False, [])

        p, r, actions = ps._advance_pause_actions(
            30.0, pause_at_secs=25.0, resume_at_secs=55.0,
            pause_fired=False, resume_fired=False, pause_target_available=False,
        )
        assert (p, r, actions) == (False, False, []), (
            "no running group at fire time → defer to a later tick, do "
            "NOT mark fired (pausing nothing is not a pause test)"
        )

        p, r, actions = ps._advance_pause_actions(
            30.0, pause_at_secs=25.0, resume_at_secs=55.0,
            pause_fired=False, resume_fired=False, pause_target_available=True,
        )
        assert (p, r, actions) == (True, False, ["pause"])

    def test_pause_at_most_once(self):
        import tools.playwright_smoke as ps

        p, r, actions = ps._advance_pause_actions(
            60.0, pause_at_secs=25.0, resume_at_secs=None,
            pause_fired=True, resume_fired=False, pause_target_available=True,
        )
        assert actions == []
        assert p is True

    def test_resume_requires_prior_tick_pause(self):
        import tools.playwright_smoke as ps

        # Both thresholds long past, pause not yet fired: this tick may
        # only fire the pause; resume must wait for a later tick so the
        # paused state is observable for at least one poll.
        p, r, actions = ps._advance_pause_actions(
            60.0, pause_at_secs=25.0, resume_at_secs=55.0,
            pause_fired=False, resume_fired=False, pause_target_available=True,
        )
        assert actions == ["pause"]
        assert r is False

        # Next tick: pause_fired=True → resume fires. Resume does NOT
        # require a running target (the group is paused, not running).
        p2, r2, actions2 = ps._advance_pause_actions(
            62.0, pause_at_secs=25.0, resume_at_secs=55.0,
            pause_fired=True, resume_fired=False, pause_target_available=False,
        )
        assert actions2 == ["resume"]
        assert r2 is True

    def test_resume_at_most_once_and_none_never_fires(self):
        import tools.playwright_smoke as ps

        p, r, actions = ps._advance_pause_actions(
            120.0, pause_at_secs=25.0, resume_at_secs=55.0,
            pause_fired=True, resume_fired=True, pause_target_available=True,
        )
        assert actions == []

        p, r, actions = ps._advance_pause_actions(
            9999.0, pause_at_secs=None, resume_at_secs=None,
            pause_fired=False, resume_fired=False, pause_target_available=True,
        )
        assert (p, r, actions) == (False, False, [])

    # ── Api endpoint shape ────────────────────────────────────────

    def test_api_pause_resume_post_shape(self, monkeypatch):
        """Body must be {"group": <g>} per PauseRequest/ResumeGroupRequest
        (src/prep/api/routers/pipeline.py:104-120). An empty-body post
        would silently pause fast_sync (the schema default) — the exact
        wrong-target class the cancel-quiesce empty-body bug taught us.
        """
        import tools.playwright_smoke as ps

        api = ps.Api("http://x")
        calls: list[tuple] = []

        class FakeResp:
            status_code = 200

            def raise_for_status(self):
                pass

            def json(self):
                return {"success": True, "data": {}}

        record = lambda url, **kw: (calls.append((url, kw)), FakeResp())[1]  # noqa: E731
        monkeypatch.setattr(api.http, "post", record)
        # The pause POST has its own client: it runs on the background
        # thread while the watch loop polls on api.http (P1 review).
        monkeypatch.setattr(api._pause_http, "post", record)
        api.pause("pid1", "deep_enrichment")
        api.resume("pid1", "deep_enrichment")

        assert calls[0][0] == "/projects/pid1/pipeline/pause"
        assert calls[0][1].get("json") == {"group": "deep_enrichment"}
        assert calls[1][0] == "/projects/pid1/pipeline/resume"
        assert calls[1][1].get("json") == {"group": "deep_enrichment"}

    # ── CLI guards ────────────────────────────────────────────────

    def test_pause_flag_requires_rebuild_mode(self, capsys):
        import tools.playwright_smoke as ps

        rc = ps.main([
            "--project-id", "x", "--modes", "incremental",
            "--pause-at-secs", "25", "--resume-at-secs", "55",
        ])
        assert rc == 2
        assert "rebuild" in capsys.readouterr().err

    def test_resume_flag_requires_pause_flag(self, capsys):
        import tools.playwright_smoke as ps

        rc = ps.main([
            "--project-id", "x", "--modes", "rebuild",
            "--resume-at-secs", "55",
        ])
        assert rc == 2
        assert "--pause-at-secs" in capsys.readouterr().err

    def test_resume_must_be_after_pause(self, capsys):
        import tools.playwright_smoke as ps

        rc = ps.main([
            "--project-id", "x", "--modes", "rebuild",
            "--pause-at-secs", "55", "--resume-at-secs", "30",
        ])
        assert rc == 2
        err = capsys.readouterr().err
        assert "--resume-at-secs" in err

    # ── run_session Op-5 pin ──────────────────────────────────────

    def test_op5_in_operations_table(self):
        op = OP_BY_ID.get("Op-5")
        assert op is not None, "Op-5 Pause/resume mid-rebuild must exist"
        assert op.smoke_mode == "rebuild"
        assert "--pause-at-secs" in op.extra_args
        assert "--resume-at-secs" in op.extra_args
        args = dict(zip(op.extra_args[::2], op.extra_args[1::2]))
        # Must fire after the deaf-detector window (grace 15s + 2-tick
        # persistence ≈ 19s — same rationale as Op-4's 20s).
        assert float(args["--pause-at-secs"]) >= 20
        assert float(args["--resume-at-secs"]) > float(args["--pause-at-secs"])

    # ── structural pins ───────────────────────────────────────────

    def test_watch_loop_dispatches_pause_actions(self):
        import inspect

        import tools.playwright_smoke as ps

        src = inspect.getsource(ps.watch_until_idle)
        assert "_advance_pause_actions(" in src
        assert "scheduled_pause_fired" in src
        assert "scheduled_resume_fired" in src
        # Silent-cap rule: a pause that never found a running group to
        # pause must surface as a note, not vanish.
        assert "_log_unfired_pause(" in src

    def test_unfired_pause_helper_covers_both_signals(self):
        import inspect

        import tools.playwright_smoke as ps

        src = inspect.getsource(ps._log_unfired_pause)
        assert "scheduled_pause_never_fired" in src
        assert "scheduled_resume_never_fired" in src


class TestPauseOpScrutinyFixes:
    """Adversarial-verify fixes for the Op-5 drop (2026-07-22 refute pass).

    F1 (must-fix): the state-reject classifier tested `"400" in msg` —
    which matches the ':8400' port embedded in every httpx error URL, so
    every non-2xx (500s included) was demoted to an informational note
    and the error branch was unreachable. Classification must key on the
    RESPONSE status code, not substrings of a URL-bearing message.
    F2: pause/resume are synchronous heavy routes (30s worker-flush +
    checkpoint) — they need _HEAVY_POST_TIMEOUT_S like the other heavy
    endpoints, and a failed pause POST must still record the intended
    group so the resume aims at the right target.
    F3: "prior tick" was a 0.25s loop iteration, not a status poll — a
    deferred pause could resume with ZERO polls observing the paused
    state. Resume now requires >=1 successful post-pause poll.
    F4: a race-rejected pause un-latches so the scheduler retries (or
    the never-fired note surfaces); a rejected pause must not silently
    count as pause coverage.
    """

    class _FakeCtx:
        def __init__(self):
            self.events = []

            class _S:
                error_count = 0

            self.summary = _S()

        def log(self, ev):
            self.events.append(ev)

    @staticmethod
    def _http_status_error(code: int):
        import httpx

        req = httpx.Request("POST", "http://localhost:8400/projects/p/pipeline/pause")
        resp = httpx.Response(code, request=req)
        return httpx.HTTPStatusError(
            f"Error '{code}' for url 'http://localhost:8400/projects/p/pipeline/pause'",
            request=req, response=resp,
        )

    def test_classifier_500_is_error_despite_8400_in_url(self):
        import tools.playwright_smoke as ps

        ctx = self._FakeCtx()
        cls = ps._log_pause_action_failure(ctx, 0.0, "pause", "fast_sync",
                                           self._http_status_error(500))
        assert cls == "error"
        assert ctx.summary.error_count == 1, (
            "F1: a daemon 500 on /pipeline/pause is exactly the product-bug "
            "class Op-5 exists to catch — it must count as an error, not be "
            "demoted because ':8400' contains '400'"
        )

    def test_classifier_409_and_400_are_rejected_notes(self):
        import tools.playwright_smoke as ps

        for code in (409, 400):
            ctx = self._FakeCtx()
            cls = ps._log_pause_action_failure(ctx, 0.0, "pause", "deep_enrichment",
                                               self._http_status_error(code))
            assert cls == "rejected"
            assert ctx.summary.error_count == 0
            assert any(
                ev.data.get("detail") == "scheduled_pause_rejected"
                for ev in ctx.events if getattr(ev, "kind", "") == "note"
            )

    def test_classifier_timeout_is_transport_note(self):
        import httpx

        import tools.playwright_smoke as ps

        ctx = self._FakeCtx()
        cls = ps._log_pause_action_failure(ctx, 0.0, "resume", "finalize",
                                           httpx.ReadTimeout("timed out"))
        assert cls == "transport"
        assert ctx.summary.error_count == 0

    def test_api_pause_resume_use_heavy_timeout(self, monkeypatch):
        import tools.playwright_smoke as ps

        api = ps.Api("http://x")
        calls = []

        class FakeResp:
            status_code = 200

            def raise_for_status(self):
                pass

            def json(self):
                return {"success": True, "data": {}}

        record = lambda url, **kw: (calls.append(kw), FakeResp())[1]  # noqa: E731
        monkeypatch.setattr(api.http, "post", record)
        monkeypatch.setattr(api._pause_http, "post", record)
        api.pause("p", "fast_sync")
        api.resume("p", "fast_sync")
        assert calls[0].get("timeout") == ps.Api._HEAVY_POST_TIMEOUT_S
        assert calls[1].get("timeout") == ps.Api._HEAVY_POST_TIMEOUT_S

    def test_resume_requires_observed_poll_of_paused_state(self):
        import tools.playwright_smoke as ps

        # pause fired, but zero status polls have observed the paused
        # state → resume must hold (F3).
        p, r, actions = ps._advance_pause_actions(
            60.0, pause_at_secs=25.0, resume_at_secs=55.0,
            pause_fired=True, resume_fired=False,
            pause_target_available=False, polls_since_pause=0,
        )
        assert actions == []
        assert r is False
        # One observed poll → resume may fire.
        p, r, actions = ps._advance_pause_actions(
            60.0, pause_at_secs=25.0, resume_at_secs=55.0,
            pause_fired=True, resume_fired=False,
            pause_target_available=False, polls_since_pause=1,
        )
        assert actions == ["resume"]

    def test_watch_loop_counts_polls_and_unlatches_rejected_pause(self):
        import inspect

        import tools.playwright_smoke as ps

        src = inspect.getsource(ps.watch_until_idle)
        assert "polls_since_pause" in src, "F3: poll-gated resume must be wired"
        assert "pause_fired = False" in src, (
            "F4: a race-rejected pause must un-latch so the scheduler "
            "retries against the next running group (or the never-fired "
            "note surfaces at exit)"
        )

    def test_interrupt_cancel_posts_explicit_group_bodies(self):
        """F5 (pre-existing, Op-5 raises the stakes): the KeyboardInterrupt
        handler used the empty-body Api.cancel — CancelRequest defaults to
        fast_sync, so a Ctrl-C during Op-5's paused window left
        deep_enrichment/finalize paused. The handler must cancel every
        group with an explicit body."""
        import inspect

        import tools.playwright_smoke as ps

        src = inspect.getsource(ps.main)
        assert "cancel_all_groups" in src

        helper = inspect.getsource(ps.Api.cancel_all_groups)
        assert '"group"' in helper and '"reason"' in helper


class TestOrphanedBarrierDefenses:
    """Defenses against FINDING_force-from-start-rebuild-hangs-pre-
    registration-orphans-all-barrier (2026-07-22).

    An orphaned all-scope .reset_barrier silently no-ops every rebuild
    (subsumption check) while the API stays healthy — so without these
    checks a wedged project turns an overnight campaign into a
    false-pass factory: POST /rebuild appears to work, nothing runs,
    watch_until_idle's no_activity branch scores the iter as PASS.

    D1: run_session detects the orphan (barrier.active with every group
    terminal) before each iter and aborts the session with rc=4 — the
    barrier never self-clears, so continuing means every remaining iter
    is wasted.
    D2: a forced build (rebuild/initial) that produces zero activity is
    an ERROR, not a no-op pass.
    """

    def _fake_status(self, monkeypatch, payload):
        import tools.phase145_uat.run_session as rs

        class FakeResp:
            status_code = 200

            def json(self):
                return {"success": True, "data": payload}

        monkeypatch.setattr(rs.httpx, "get", lambda url, **kw: FakeResp())

    def test_orphaned_barrier_detected_when_active_and_all_terminal(self, monkeypatch):
        import tools.phase145_uat.run_session as rs

        self._fake_status(monkeypatch, {
            "barrier": {"active": True, "scope": "all", "age_seconds": 1234, "reason": "rebuild"},
            "fast_sync": {"phase": "completed"},
            "deep_enrichment": {"phase": "idle"},
            "finalize": None,
        })
        orphan = rs.orphaned_barrier_state("http://x", "pid")
        assert orphan is not None
        assert orphan["scope"] == "all"
        assert orphan["age_seconds"] == 1234

    def test_live_run_legitimately_holds_barrier(self, monkeypatch):
        import tools.phase145_uat.run_session as rs

        self._fake_status(monkeypatch, {
            "barrier": {"active": True, "scope": "all", "age_seconds": 10, "reason": "rebuild"},
            "fast_sync": {"phase": "running"},
            "deep_enrichment": {"phase": "queued"},
            "finalize": {"phase": "idle"},
        })
        assert rs.orphaned_barrier_state("http://x", "pid") is None

    def test_inactive_barrier_is_healthy(self, monkeypatch):
        import tools.phase145_uat.run_session as rs

        self._fake_status(monkeypatch, {
            "barrier": {"active": False},
            "fast_sync": {"phase": "completed"},
        })
        assert rs.orphaned_barrier_state("http://x", "pid") is None

    def test_unreachable_daemon_returns_none(self, monkeypatch):
        import tools.phase145_uat.run_session as rs

        def boom(url, **kw):
            raise OSError("connection refused")

        monkeypatch.setattr(rs.httpx, "get", boom)
        assert rs.orphaned_barrier_state("http://127.0.0.1:1", "pid") is None

    def test_main_gates_iters_on_orphaned_barrier_and_aborts_rc4(self):
        import inspect

        import tools.phase145_uat.run_session as rs

        src = inspect.getsource(rs.main)
        assert "orphaned_barrier_state(" in src, (
            "D1: every iter must be gated on the orphan check — the wedge "
            "makes rebuilds silently no-op while /health stays green"
        )
        assert "return 4" in src, (
            "D1: an orphaned barrier aborts the session with a distinct "
            "exit code (the barrier never self-clears; retrying is waste)"
        )

    def test_forced_build_no_activity_is_error(self):
        import inspect

        import tools.playwright_smoke as ps

        watch_src = inspect.getsource(ps.watch_until_idle)
        assert "expect_activity" in watch_src
        assert "no_activity_after_forced_build" in watch_src, (
            "D2: zero activity after a forced rebuild is the orphaned-"
            "barrier silent-block signature and must be an error"
        )
        assert "expect_activity=True" in inspect.getsource(ps.run_rebuild)
        assert "expect_activity=True" in inspect.getsource(ps.run_initial)
        # Incremental legitimately no-ops; it must NOT set the flag.
        assert "expect_activity" not in inspect.getsource(ps.run_incremental)


# ── M1 UAT harness follow-ups H1–H6 (SCORECARD_uat_m1_2026-10-18.md) ──
#
# Shared fakes for driving watch_until_idle without a browser or daemon:
# a fake clock (sleep advances it), a page whose DOM the fake API rewrites
# on every status poll, and an API that replays a scripted poll sequence.


class _FakeClock:
    def __init__(self) -> None:
        self.t = 1000.0

    def monotonic(self) -> float:
        return self.t

    def time(self) -> float:
        return 1_760_000_000.0 + self.t

    def sleep(self, s: float) -> None:
        self.t += s


class _FakeLocator:
    def __init__(self, n: int) -> None:
        self._n = n

    def count(self) -> int:
        return self._n


class _FakePage:
    """dom: {stage_id: {"state": str, "current": bool, "progress": int|None}}.
    testids: data-testids present on the page (barrier banner, rebuilding row)."""

    def __init__(self) -> None:
        self.dom: dict = {}
        self.testids: set = set()

    def evaluate(self, script, *args):
        if "percent_values" in script:  # invariants._scrape_rows
            return [
                {
                    "stage_id": sid,
                    "state": row["state"],
                    "has_last_run_chip": False,
                    "has_current_stage_indicator": bool(row.get("current")),
                    "text": "",
                    "percent_values": [],
                }
                for sid, row in self.dom.items()
            ]
        return {  # playwright_smoke.scrape_pipeline_dom
            sid: {"state": row["state"], "progress": row.get("progress")}
            for sid, row in self.dom.items()
        }

    def screenshot(self, **kw) -> None:
        return None

    def reload(self, **kw) -> None:
        self.dom = {}

    def locator(self, sel: str) -> _FakeLocator:
        return _FakeLocator(sum(1 for t in self.testids if f'"{t}"' in sel))


class _FakeApi:
    """Replays [(status, dom, testids)] one entry per status poll; the last
    entry repeats."""

    def __init__(self, page: _FakePage, script: list) -> None:
        self.page = page
        self.script = script
        self.i = 0
        self.clock: "_FakeClock | None" = None
        self.pause_blocks_s = 0.0  # the real pause route waits up to 30 s on the flush
        # The pause route's body. {} is an older daemon's (no `paused`);
        # since the P1 review the route reports paused / phase / paused_group.
        self.pause_result: dict = {}
        self.calls: list = []

    def status(self, pid: str) -> dict:
        status, dom, testids = self.script[min(self.i, len(self.script) - 1)]
        self.i += 1
        self.page.dom = dom
        self.page.testids = set(testids)
        return status

    def queue(self) -> dict:
        return {}

    def pause(self, pid: str, group: str) -> dict:
        # Runs as a background call (_FakeBackgroundCall): it returns
        # pause_blocks_s of fake time after it was started.
        self.calls.append(("pause", group))
        return dict(self.pause_result)

    def resume(self, pid: str, group: str) -> dict:
        self.calls.append(("resume", group))
        return {}


def _fs_status(phase: str, *, current=None, results=None, finished_at=None, barrier=None) -> dict:
    return {
        "fast_sync": {
            "phase": phase, "current_stage": current,
            "stage_results": results or {}, "finished_at": finished_at,
        },
        "deep_enrichment": {"phase": "idle"},
        "finalize": {"phase": "idle"},
        "barrier": barrier or {"active": False},
    }


def _structural_script(bad_polls: set, *, bad_row: dict, running_polls: int = 14,
                       done_polls: int = 8) -> list:
    """fast_sync runs `structural` for `running_polls` polls (2 s apart), then
    completes. On the poll indexes in `bad_polls` the structural row renders
    `bad_row` instead of the agreeing running row."""
    good = {"state": "running", "current": True}
    script = []
    for i in range(running_polls):
        row = bad_row if i in bad_polls else good
        script.append((_fs_status("running", current="structural"), {"structural": row}, ()))
    done = _fs_status("completed", results={"structural": "completed"}, finished_at=1.0)
    for _ in range(done_polls):
        script.append((done, {"structural": {"state": "complete"}}, ()))
    return script


class _FakeBackgroundCall:
    """playwright_smoke._start_background_call on the fake clock: done
    `blocks_s` of fake time after it was started; `fn` runs when its result
    is first read, so the call order stays deterministic."""

    def __init__(self, clock: _FakeClock, fn, blocks_s: float) -> None:
        self._clock, self._fn = clock, fn
        self._ready_at = clock.t + blocks_s
        self._ran = False
        self._result = None
        self._exc: BaseException | None = None

    def done(self) -> bool:
        return self._clock.t >= self._ready_at

    def result(self, timeout=None):
        if not self._ran:
            self._ran = True
            try:
                self._result = self._fn()
            except Exception as e:  # noqa: BLE001 — re-raised like a Future
                self._exc = e
        if self._exc is not None:
            raise self._exc
        return self._result


def _rebuild_barrier_script(testids: tuple) -> list:
    """`_structural_script` under a rebuild barrier (scope sync) that clears
    when fast_sync completes, with `testids` on the page while it is up."""
    rebuild = {"active": True, "reason": "rebuild", "scope": "sync"}
    out = []
    for s, dom, _ in _structural_script(set(), bad_row={}):
        up = s["fast_sync"]["phase"] == "running"
        out.append((dict(s, barrier=rebuild if up else {"active": False}), dom,
                    testids if up else ()))
    return out


def _run_watch(monkeypatch, tmp_path, script, **kw):
    import tools.playwright_smoke as ps

    clock = _FakeClock()
    monkeypatch.setattr(ps, "time", clock)
    page = _FakePage()
    api = _FakeApi(page, script)
    api.clock = clock
    api.pause_blocks_s = kw.pop("pause_blocks_s", 0.0)
    monkeypatch.setattr(ps, "_start_background_call",
                        lambda fn: _FakeBackgroundCall(clock, fn, api.pause_blocks_s))
    api.pause_result = kw.pop("pause_result", {})
    api_hook = kw.pop("api_hook", None)
    if api_hook is not None:
        api_hook(api)
    ctx = ps.RunContext(tmp_path / "rebuild", "rebuild", verbose=False)
    ok = ps.watch_until_idle(api, page, "pid", ctx, max_seconds=kw.pop("max_seconds", 120), **kw)
    events = [json.loads(line) for line in ctx.events_path.read_text().splitlines()]
    return ok, ctx, events


def _kinds(events: list, kind: str) -> list:
    return [e for e in events if e["kind"] == kind]


class TestDesyncPersistenceGateH1:
    """H1: a desync scores only when the same stage shows the same
    disagreement on 2 consecutive polls (the invariant persistence gate).
    A single-poll hit is logged as a non-failing `desync_transient`, so
    sampling skew (D2–D4) and the P2 post-completion flicker (D1, D5)
    stay countable without failing the iteration."""

    def _ctx(self, tmp_path):
        import tools.playwright_smoke as ps

        return ps.RunContext(tmp_path / "rebuild", "rebuild", verbose=False)

    @staticmethod
    def _events(ctx, kind):
        if not ctx.events_path.exists():
            return []
        rows = [json.loads(line) for line in ctx.events_path.read_text().splitlines()]
        return [r for r in rows if r["kind"] == kind]

    def _tick(self, ctx, gate, disagreement, *, stage="atlas", api_state=None,
              dom_state="running", now=0.0):
        import tools.playwright_smoke as ps

        return ps._gate_desync(
            ctx, _FakePage(), gate, stage, disagreement,
            api_state=api_state, api_progress=None,
            dom_row={"state": dom_state, "progress": 67},
            group_phase={}, now=now,
        )

    def test_gate_threshold_is_the_invariant_persistence_threshold(self):
        import inspect

        import tools.playwright_smoke as ps

        assert ps.INVARIANT_PERSISTENCE_TICKS == 2
        assert "_should_emit_invariant_failure(" in inspect.getsource(ps._PersistenceGate)

    def test_single_poll_disagreement_is_a_transient_not_a_desync(self, tmp_path):
        import tools.playwright_smoke as ps

        ctx, gate = self._ctx(tmp_path), ps._PersistenceGate()
        d1 = ("dom_claims_running_while_api_idle", "running")
        assert self._tick(ctx, gate, d1, now=1.0) is False
        assert self._tick(ctx, gate, None, now=3.0) is False
        assert ctx.summary.desync_count == 0
        assert ctx.summary.desync_transient_count == 1
        [t] = self._events(ctx, "desync_transient")
        assert (t["stage"], t["subtype"], t["ticks"]) == ("atlas", d1[0], 1)
        assert self._events(ctx, "desync") == []

    def test_two_consecutive_polls_emit_exactly_one_desync(self, tmp_path):
        import tools.playwright_smoke as ps

        ctx, gate = self._ctx(tmp_path), ps._PersistenceGate()
        d = ("api_running_dom_not_running", "idle")
        emitted = [self._tick(ctx, gate, d, api_state="running", dom_state="idle", now=t)
                   for t in (1.0, 3.0, 5.0)]
        assert emitted == [False, True, False]
        assert ctx.summary.desync_count == 1
        assert ctx.summary.desync_transient_count == 0
        [ev] = self._events(ctx, "desync")
        assert ev["subtype"] == d[0] and ev["ticks"] == 2

    def test_cleared_disagreement_clears_last_desync_sig(self, tmp_path):
        # Pre-H1 the dedup signature was never cleared, so the same
        # disagreement recurring after the stage agreed again was dropped.
        import tools.playwright_smoke as ps

        ctx, gate = self._ctx(tmp_path), ps._PersistenceGate()
        d = ("api_running_dom_not_running", "idle")
        seq = [d, d, None, d, d]
        emitted = [self._tick(ctx, gate, x, api_state="running", dom_state="idle", now=float(i))
                   for i, x in enumerate(seq)]
        assert emitted == [False, True, False, False, True]
        assert ctx.summary.desync_count == 2

    def test_one_poll_disagreements_on_different_stages_are_transients(self, tmp_path):
        # D3/D4 shape: a handoff lag on two stages in one tick, one poll each.
        import tools.playwright_smoke as ps

        ctx, gate = self._ctx(tmp_path), ps._PersistenceGate()
        d3 = ("api_complete_dom_still_running", "rebuilding")
        d4 = ("api_running_dom_not_running", "not_built")
        assert self._tick(ctx, gate, d3, stage="concepts", api_state="complete", now=1.0) is False
        assert self._tick(ctx, gate, d4, stage="audit", api_state="running", now=1.0) is False
        assert self._tick(ctx, gate, None, stage="concepts", now=3.0) is False
        assert self._tick(ctx, gate, None, stage="audit", now=3.0) is False
        assert ctx.summary.desync_count == 0
        assert [t["stage"] for t in self._events(ctx, "desync_transient")] == ["concepts", "audit"]

    def test_a_stage_disagreeing_every_poll_scores_when_the_subtype_alternates(self, tmp_path):
        # P1 review: the streak was keyed on (stage, subtype), so a stage
        # alternating DOM idle / progress gap for 10 polls scored nothing
        # (9 transients). The streak is the stage's now; a subtype change
        # is not a new incident, and the score is not repeated every poll.
        import tools.playwright_smoke as ps

        ctx, gate = self._ctx(tmp_path), ps._PersistenceGate()
        idle = ("api_running_dom_not_running", "idle")
        gap = ("progress_gap", "api=40% dom=20%")
        fired = [self._tick(ctx, gate, idle if i % 2 == 0 else gap, api_state="running",
                            now=float(i)) for i in range(10)]
        assert fired == [False, True] + [False] * 8
        assert ctx.summary.desync_count == 1
        assert ctx.summary.desync_transient_count == 0

    def test_group_phase_anomaly_single_poll_is_transient(self, tmp_path):
        # A2 (companion of D1/D5): finalize completed, atlas row spins for one poll.
        import tools.playwright_smoke as ps

        ctx, gate = self._ctx(tmp_path), ps._PersistenceGate()
        gp = {"fast_sync": {}, "deep_enrichment": {},
              "finalize": {"phase": "completed", "stage_results": {"atlas": "completed"}}}
        ps._check_group_phase_consistency({}, gp, {"atlas": {"state": "running", "progress": 67}},
                                          ctx, 1.0, gate)
        ps._check_group_phase_consistency({}, gp, {"atlas": {"state": "complete", "progress": None}},
                                          ctx, 3.0, gate)
        assert ctx.summary.anomaly_count == 0
        assert ctx.summary.anomaly_transient_count == 1
        [t] = self._events(ctx, "anomaly_transient")
        assert t["subtype"] == "group_completed_but_stage_dom_running"
        assert t["stage"] == "atlas"

    def test_group_phase_anomaly_persisting_two_polls_emits_once(self, tmp_path):
        import tools.playwright_smoke as ps

        ctx, gate = self._ctx(tmp_path), ps._PersistenceGate()
        gp = {"fast_sync": {}, "deep_enrichment": {}, "finalize": {"phase": "completed"}}
        for t in (1.0, 3.0, 5.0):
            ps._check_group_phase_consistency(
                {}, gp, {"antibodies": {"state": "rebuilding", "progress": None}}, ctx, t, gate)
        assert ctx.summary.anomaly_count == 1
        assert len(self._events(ctx, "anomaly")) == 1


class TestWatchLoopTransientVsPersistentDesyncH1:
    """End to end through watch_until_idle (fake page, API and clock): a
    one-poll disagreement leaves the iteration passing, the same
    disagreement held for 2+ polls still fails it."""

    def test_one_poll_disagreement_passes_the_iteration(self, monkeypatch, tmp_path):
        bad = {"state": "complete", "current": True}  # D2 shape: DOM ahead of a cached API sample
        ok, ctx, events = _run_watch(monkeypatch, tmp_path, _structural_script({9}, bad_row=bad))
        assert ok is True
        assert ctx.summary.desync_count == 0
        assert [e["subtype"] for e in _kinds(events, "desync_transient")] == [
            "api_running_dom_not_running"]
        assert _kinds(events, "desync") == []

    def test_persistent_disagreement_still_fails_the_iteration(self, monkeypatch, tmp_path):
        bad = {"state": "idle", "current": True}  # D7 shape held for 3 polls
        ok, ctx, events = _run_watch(monkeypatch, tmp_path,
                                     _structural_script({9, 10, 11}, bad_row=bad))
        assert ok is False
        assert ctx.summary.desync_count == 1
        [d] = _kinds(events, "desync")
        assert (d["stage"], d["subtype"]) == ("structural", "api_running_dom_not_running")
        assert d["ticks"] == 2


class TestSupersededStatusBodies:
    """P2 tidy-up: when the daemon's status build overruns the request's wait
    it serves its newest cached body, marked `snapshot_superseded` when that
    body predates a run transition. The dashboard drops such a body, so the
    DOM is ahead of it: scoring it reported the DOM as wrong."""

    def test_a_superseded_body_is_not_scored(self, monkeypatch, tmp_path):
        script = _structural_script(set(), bad_row={})
        stale = dict(_fs_status("running", current="structural"), snapshot_superseded=True)
        moved_on = {"structural": {"state": "complete"}}
        for i in (9, 10, 11):
            script[i] = (stale, moved_on, ())
        ok, ctx, events = _run_watch(monkeypatch, tmp_path, script)
        assert ok is True
        assert ctx.summary.desync_count == 0
        assert _kinds(events, "desync") == []
        assert _kinds(events, "desync_transient") == []
        notes = [e for e in _kinds(events, "note") if e.get("detail") == "status_superseded"]
        assert len(notes) == 3


class TestPausedVerdictH2:
    """H2: the current stage of a paused group has the API verdict
    `paused`, and a DOM `paused` row agrees with it. Before H2 every
    correct REFERENCE §7.2 paused row raised api_running_dom_not_running
    (D6 in SCORECARD_uat_m1_2026-10-18.md)."""

    @staticmethod
    def _gp(phase: str, current: str = "enrichment") -> dict:
        return {"fast_sync": {}, "deep_enrichment": {"phase": phase, "current_stage": current,
                                                     "progress": 100},
                "finalize": {}}

    def test_paused_groups_current_stage_verdict_is_paused(self):
        import tools.playwright_smoke as ps

        assert ps.api_stage_verdict({}, "enrichment", self._gp("paused")) == ("paused", None)

    def test_paused_groups_other_stages_keep_positional_verdicts(self):
        import tools.playwright_smoke as ps

        gp = self._gp("paused", current="clustering")
        assert ps.api_stage_verdict({}, "enrichment", gp) == ("complete", None)
        assert ps.api_stage_verdict({}, "deepening", gp) == ("pending", None)

    def test_running_groups_current_stage_is_still_running(self):
        import tools.playwright_smoke as ps

        assert ps.api_stage_verdict({}, "enrichment", self._gp("running")) == ("running", 100)

    def test_d6_paused_row_agrees_with_paused_verdict(self):
        # D6 verbatim: amber "Paused · 6 / 6 files" + Resume, the §7.2 render.
        import tools.playwright_smoke as ps

        state, progress = ps.api_stage_verdict({}, "enrichment", self._gp("paused"))
        assert ps._stage_disagreement(
            state, progress, {"state": "paused", "progress": 100}, any_running=True,
        ) is None

    @pytest.mark.parametrize("dom_state", ["rebuilding", "running", "complete", "idle"])
    def test_non_paused_row_under_paused_verdict_disagrees(self, dom_state):
        import tools.playwright_smoke as ps

        d = ps._stage_disagreement("paused", None, {"state": dom_state}, any_running=True)
        assert d == ("api_paused_dom_not_paused", dom_state)

    def test_paused_row_under_running_verdict_still_disagrees(self):
        # The resume handoff: API running again, DOM still painting paused.
        import tools.playwright_smoke as ps

        d = ps._stage_disagreement("running", 40, {"state": "paused", "progress": 40},
                                   any_running=True)
        assert d == ("api_running_dom_not_running", "paused")

    def test_op5_pause_window_scores_no_desync(self, monkeypatch, tmp_path):
        # A paused-for-30 s stage sampled every poll must not score: the
        # whole Op-5 pause window is one agreeing paused row.
        paused = {
            "fast_sync": {"phase": "paused", "current_stage": "structural", "stage_results": {}},
            "deep_enrichment": {"phase": "idle"}, "finalize": {"phase": "idle"},
            "barrier": {"active": False},
        }
        script = _structural_script(set(), bad_row={}, running_polls=6, done_polls=0)
        script += [(paused, {"structural": {"state": "paused", "current": True}}, ())] * 10
        script += _structural_script(set(), bad_row={}, running_polls=2, done_polls=8)
        ok, ctx, events = _run_watch(monkeypatch, tmp_path, script)
        assert ok is True
        assert _kinds(events, "desync") == []
        assert _kinds(events, "desync_transient") == []


class TestBarrierUiByReasonH3:
    """H3: the barrier check follows the panel's design
    (BarrierIndicator.tsx, GraphEnrichmentPipeline.tsx). A rebuild barrier
    shows the sticky RebuildingRow and hides the banner; any other
    barrier shows the banner unless a group is running. The dashboard
    learns the barrier from its 10 s /pipeline/health poll, so nothing is
    expected until the barrier has been active for longer than that.
    Pre-H3 the check wanted the banner under every barrier and fired on
    every rebuild poll (A1, 204 events)."""

    REBUILD = {"active": True, "reason": "rebuild", "scope": "all"}
    RESET = {"active": True, "reason": "full_reset", "scope": "all"}
    RUNNING = {"fast_sync": {"phase": "running"}, "deep_enrichment": {"phase": "idle"},
               "finalize": {"phase": "idle"}}
    IDLE = {"fast_sync": {"phase": "completed"}, "deep_enrichment": {"phase": "idle"},
            "finalize": {"phase": "idle"}}

    def _v(self, barrier, gp, *, row=False, banner=False, age=60.0):
        import tools.playwright_smoke as ps

        return ps._barrier_ui_verdict(barrier, gp, rebuilding_row_present=row,
                                      banner_present=banner, active_for_s=age)

    def test_grace_outlasts_the_dashboard_health_poll(self):
        import tools.playwright_smoke as ps

        assert ps.BARRIER_UI_GRACE_SECONDS > 10

    def test_inactive_barrier_expects_nothing(self):
        assert self._v({"active": False}, self.RUNNING) is None

    def test_a1_rebuild_barrier_with_rebuilding_row_and_no_banner_agrees(self):
        assert self._v(self.REBUILD, self.RUNNING, row=True, banner=False) is None

    def test_rebuild_barrier_without_rebuilding_row_disagrees_after_grace(self):
        assert self._v(self.REBUILD, self.RUNNING, row=False) == (
            "rebuild_barrier_but_rebuilding_row_absent")

    def test_rebuild_barrier_without_rebuilding_row_inside_grace_agrees(self):
        assert self._v(self.REBUILD, self.RUNNING, row=False, age=9.0) is None

    def test_other_barrier_banner_hidden_while_a_group_runs_agrees(self):
        assert self._v(self.RESET, self.RUNNING, banner=False) is None

    def test_other_barrier_banner_shown_while_a_group_runs_disagrees(self):
        assert self._v(self.RESET, self.RUNNING, banner=True) == (
            "barrier_banner_shown_while_group_running")

    def test_other_barrier_with_nothing_running_needs_the_banner(self):
        assert self._v(self.RESET, self.IDLE, banner=True) is None
        assert self._v(self.RESET, self.IDLE, banner=False) == (
            "barrier_active_but_indicator_absent")

    def test_other_barrier_while_paused_expects_nothing(self):
        # A paused group runs no worker; the panel's per-stage running flags
        # drop, so either banner state is defensible.
        paused = {**self.IDLE, "fast_sync": {"phase": "paused"}}
        assert self._v(self.RESET, paused, banner=False) is None
        assert self._v(self.RESET, paused, banner=True) is None

    def test_rebuild_run_with_rebuilding_row_logs_no_barrier_anomaly(self, monkeypatch, tmp_path):
        script = _rebuild_barrier_script(("rebuilding-row",))
        ok, ctx, events = _run_watch(monkeypatch, tmp_path, script)
        assert ok is True
        assert [e for e in events if e["kind"].startswith("anomaly")] == []

    def test_rebuild_barrier_with_nothing_running_or_paused_disagrees(self):
        # P1 review: a Pause that settled a Rebuild All between groups left
        # the barrier up with no run; the RebuildingRow showing is the bug.
        assert self._v(self.REBUILD, self.IDLE, row=True) == "rebuild_barrier_without_active_run"
        assert self._v(self.REBUILD, self.IDLE, row=False) == "rebuild_barrier_without_active_run"
        assert self._v(self.REBUILD, self.IDLE, row=True, age=9.0) is None

    def test_a_failed_runs_rebuild_barrier_names_its_cause(self):
        # P1 review, second round: STAGE_FAILED leaves the reset barrier up
        # by design (REFERENCE §6.2, M3), and a barrier an earlier
        # iteration's failed run left also scores here; triage must not read
        # either as the pause-settle orphan.
        failed = {**self.IDLE, "fast_sync": {"phase": "failed"}}
        cancelled = {**self.IDLE, "deep_enrichment": {"phase": "cancelled"}}
        assert self._v(self.REBUILD, failed, row=True) == "rebuild_barrier_after_failed_run"
        assert self._v(self.REBUILD, cancelled, row=True) == "rebuild_barrier_after_failed_run"

    def test_rebuild_barrier_over_a_paused_group_agrees(self):
        paused = {**self.IDLE, "deep_enrichment": {"phase": "paused"}}
        assert self._v(self.REBUILD, paused, row=True) is None

    def test_orphaned_rebuild_barrier_scores_an_anomaly(self, monkeypatch, tmp_path):
        script = [(dict(s, barrier=self.REBUILD), dom, ("rebuilding-row",))
                  for s, dom, _ in _structural_script(set(), bad_row={}, done_polls=12)]
        ok, ctx, events = _run_watch(monkeypatch, tmp_path, script)
        assert [a["subtype"] for a in _kinds(events, "anomaly")] == [
            "rebuild_barrier_without_active_run"]

    def test_rebuild_run_missing_rebuilding_row_scores_one_anomaly(self, monkeypatch, tmp_path):
        script = _rebuild_barrier_script(())
        ok, ctx, events = _run_watch(monkeypatch, tmp_path, script)
        anomalies = _kinds(events, "anomaly")
        assert [a["subtype"] for a in anomalies] == ["rebuild_barrier_but_rebuilding_row_absent"]
        assert ctx.summary.anomaly_count == 1
        # Not before the barrier has been up for the grace window.
        import tools.playwright_smoke as ps

        assert anomalies[0]["barrier_active_for_s"] >= ps.BARRIER_UI_GRACE_SECONDS


class TestInvariantObservabilityH4:
    """H4: I16 (and every invariant) is observable from the artifacts:
    per-invariant evaluated / vacuous / transient / emitted counters in
    summary.json, an `invariant_transient` event when a failing streak
    ends below the threshold, and a scorecard Notes line for invariants
    without a Results column."""

    def test_summary_counts_every_invariant_per_poll(self, monkeypatch, tmp_path):
        ok, ctx, events = _run_watch(monkeypatch, tmp_path, _structural_script(set(), bad_row={}))
        s = ctx.summary.to_json()
        counters = s["invariant_counters"]
        assert set(counters) == {"I1", "I2", "I3", "I13", "I14", "I15", "I16"}
        polls_after_grace = sum(1 for e in events if e["kind"] == "queue") - 8  # polls at 0..14 s
        assert s["poll_count"] == sum(1 for e in events if e["kind"] == "queue")
        for inv_id, c in counters.items():
            assert c["evaluated"] == polls_after_grace, inv_id
            assert c["transient"] == 0 and c["emitted"] == 0, inv_id
        # I16 compares nothing while fast_sync runs (no verdicts yet) and
        # one row once it completes.
        assert 0 < counters["I16"]["vacuous"] < counters["I16"]["evaluated"]

    def test_one_poll_invariant_failure_is_an_invariant_transient(self, monkeypatch, tmp_path):
        no_indicator = {"state": "running", "current": False}  # I13 for one poll
        ok, ctx, events = _run_watch(monkeypatch, tmp_path,
                                     _structural_script({9}, bad_row=no_indicator))
        assert ok is True
        [t] = _kinds(events, "invariant_transient")
        assert t["invariant_id"] == "I13" and t["ticks"] == 1
        assert ctx.summary.invariant_counters["I13"]["transient"] == 1
        assert _kinds(events, "invariant_failure") == []

    def test_persistent_invariant_failure_still_emits(self, monkeypatch, tmp_path):
        no_indicator = {"state": "running", "current": False}
        ok, ctx, events = _run_watch(monkeypatch, tmp_path,
                                     _structural_script({9, 10, 11}, bad_row=no_indicator))
        assert ok is False
        assert [e["invariant_id"] for e in _kinds(events, "invariant_failure")] == ["I13"]
        assert ctx.summary.invariant_counters["I13"]["emitted"] == 1

    def _summary(self, **extra):
        base = {"mode": "rebuild", "started_at": 1.0, "ended_at": 2.0, "pass": True,
                "desync_count": 0, "anomaly_count": 0, "invariant_failure_count": 0,
                "error_count": 0, "stages_seen": [], "trigger_reason": "", "notes": []}
        base.update(extra)
        return base

    def test_parse_iter_result_carries_counters_and_transients(self, tmp_path):
        counters = {"I16": {"evaluated": 44, "vacuous": 0, "transient": 1, "emitted": 0}}
        run_dir = _write_smoke_output(
            tmp_path, mode="rebuild",
            summary=self._summary(invariant_counters=counters, poll_count=52),
            events=[
                {"ts": 1.0, "kind": "desync_transient", "stage": "atlas",
                 "subtype": "dom_claims_running_while_api_idle", "ticks": 1},
                {"ts": 2.0, "kind": "desync_transient", "stage": "audit",
                 "subtype": "api_running_dom_not_running", "ticks": 1},
                {"ts": 3.0, "kind": "anomaly_transient",
                 "subtype": "group_completed_but_stage_dom_running", "ticks": 1},
                {"ts": 4.0, "kind": "invariant_transient", "invariant_id": "I16", "ticks": 1},
            ],
        )
        r = parse_iter_result(_op("Op-1"), 1, run_dir)
        assert r.status == "pass"
        assert r.invariant_counters == counters
        assert r.poll_count == 52
        assert r.transients == {
            "desync": {"dom_claims_running_while_api_idle": 1, "api_running_dom_not_running": 1},
            "anomaly": {"group_completed_but_stage_dom_running": 1},
            "invariant": {"I16": 1},
        }

    def test_scorecard_notes_unshipped_invariant_counters(self):
        r = IterResult(op_id="Op-1", iter_num=1, run_dir="/r", status="pass",
                       invariants=dict.fromkeys(SHIPPED_INVARIANTS, True),
                       invariant_counters={
                           "I13": {"evaluated": 44, "vacuous": 3, "transient": 0, "emitted": 0},
                           "I16": {"evaluated": 44, "vacuous": 2, "transient": 1, "emitted": 0}},
                       poll_count=52)
        md = render_scorecard(_manifest_with([r]), today="2026-10-18")
        row = next(line for line in md.splitlines() if line.startswith("| Op-1 "))
        assert "clean" in row
        assert ("I16 evaluated 44 of 52 polls (grace/recovery skipped), vacuous 2, "
                "transient 1") in row
        assert "I13 evaluated" not in row  # shipped: it has a column

    def test_scorecard_drops_the_note_once_shipped(self, monkeypatch):
        import tools.phase145_uat.run_session as rs

        monkeypatch.setattr(rs, "SHIPPED_INVARIANTS", (*rs.SHIPPED_INVARIANTS, "I16"))
        r = IterResult(op_id="Op-1", iter_num=1, run_dir="/r", status="pass",
                       invariants=dict.fromkeys(rs.SHIPPED_INVARIANTS, True),
                       invariant_counters={
                           "I16": {"evaluated": 44, "vacuous": 0, "transient": 0, "emitted": 0}},
                       poll_count=52)
        md = rs.render_scorecard(_manifest_with([r]), today="2026-10-18")
        assert "I16 evaluated" not in md

    def test_scorecard_counts_transients_on_passing_rows(self):
        r = IterResult(op_id="Op-4", iter_num=1, run_dir="/r", status="pass",
                       invariants=dict.fromkeys(SHIPPED_INVARIANTS, True),
                       transients={"desync": {"api_running_dom_not_running": 2,
                                              "dom_claims_running_while_api_idle": 1}})
        md = render_scorecard(_manifest_with([r]), today="2026-10-18")
        row = next(line for line in md.splitlines() if line.startswith("| Op-4 "))
        assert "| pass |" in row
        assert ("transient desync×3 (api_running_dom_not_running×2, "
                "dom_claims_running_while_api_idle×1)") in row

    def test_old_manifest_rows_still_load(self):
        r = IterResult.from_json({"op_id": "Op-1", "iter_num": 1, "run_dir": "/r",
                                  "status": "pass", "invariants": {}, "failures": [],
                                  "started_at": "", "ended_at": "", "notes": ""})
        assert r.invariant_counters == {} and r.transients == {} and r.poll_count == 0


class TestPayloadContextH5:
    """H5: desync and anomaly payloads carry the stage's stage_results
    entry and its group's phase / finished_at (and journal_run_id), the
    fields the M1 triage had to reconstruct from daemon logs to tell a
    post-completion flicker (D1/D5) from sampling skew."""

    GP = {
        "fast_sync": {"phase": "idle"},
        "deep_enrichment": {"phase": "idle"},
        "finalize": {"phase": "completed", "finished_at": 1760000061.4,
                     "journal_run_id": "run-7", "stage_results": {"atlas": "completed"}},
    }

    def test_stage_context_reads_the_stages_group_slot(self):
        import tools.playwright_smoke as ps

        assert ps._stage_context(self.GP, "atlas") == {
            "group": "finalize", "group_phase": "completed",
            "group_finished_at": 1760000061.4, "journal_run_id": "run-7",
            "stage_result": "completed",
        }

    def test_stage_context_tolerates_an_empty_slot(self):
        import tools.playwright_smoke as ps

        assert ps._stage_context(self.GP, "structural") == {
            "group": "fast_sync", "group_phase": "idle", "group_finished_at": None,
            "journal_run_id": None, "stage_result": None,
        }

    def test_desync_and_transient_payloads_carry_context(self, monkeypatch, tmp_path):
        bad = {"state": "idle", "current": True}
        _, _, events = _run_watch(monkeypatch, tmp_path,
                                  _structural_script({9, 10}, bad_row=bad))
        [d] = _kinds(events, "desync")
        assert d["group"] == "fast_sync" and d["group_phase"] == "running"
        assert "group_finished_at" in d and "stage_result" in d
        _, _, events = _run_watch(monkeypatch, tmp_path / "t", _structural_script({9}, bad_row=bad))
        [t] = _kinds(events, "desync_transient")
        assert t["group_phase"] == "running" and "stage_result" in t

    def test_group_phase_anomaly_payload_carries_context(self, tmp_path):
        import tools.playwright_smoke as ps

        ctx = ps.RunContext(tmp_path / "rebuild", "rebuild", verbose=False)
        gate = ps._PersistenceGate()
        for t in (1.0, 3.0):
            ps._check_group_phase_consistency(
                {}, self.GP, {"atlas": {"state": "running", "progress": 67}}, ctx, t, gate)
        [a] = [json.loads(line) for line in ctx.events_path.read_text().splitlines()
               if json.loads(line)["kind"] == "anomaly"]
        assert a["stage_result"] == "completed"
        assert a["group_finished_at"] == 1760000061.4
        assert a["journal_run_id"] == "run-7"

    def test_disk_anomaly_payload_carries_context(self, tmp_path):
        import tools.playwright_smoke as ps

        (tmp_path / "repo" / ".sourceprep").mkdir(parents=True)
        ctx = ps.RunContext(tmp_path / "rebuild", "rebuild", verbose=False)
        gp = {"fast_sync": {"phase": "running", "current_stage": "catalogue",
                            "stage_results": {"structural": "completed"}}}
        ps._check_disk_consistency(tmp_path / "repo", {}, gp, ctx, 1.0)
        [a] = [json.loads(line) for line in ctx.events_path.read_text().splitlines()]
        assert a["subtype"] == "api_complete_disk_missing_manifest"
        assert a["group_phase"] == "running" and a["stage_result"] == "completed"

    def test_barrier_anomaly_payload_carries_group_phases(self, monkeypatch, tmp_path):
        script = _rebuild_barrier_script(())
        _, _, events = _run_watch(monkeypatch, tmp_path, script)
        [a] = _kinds(events, "anomaly")
        assert a["groups"]["fast_sync"] == {"phase": "running", "finished_at": None}
        assert set(a["groups"]) == {"fast_sync", "deep_enrichment", "finalize"}


class TestOp5IterationAdvisoryH6:
    """H6: one Op-5 iteration samples one pause point, so a session with
    fewer than RECOMMENDED_MIN_ITERATIONS Op-5 iterations says so at
    start and in the scorecard header. The default --iterations (3) meets
    it; an explicit lower value is still honoured."""

    def test_op5_recommends_at_least_three_iterations(self):
        import tools.phase145_uat.run_session as rs

        assert rs.RECOMMENDED_MIN_ITERATIONS["Op-5"] >= 3

    def test_default_iterations_meet_every_recommendation(self):
        import tools.phase145_uat.run_session as rs

        assert rs._iteration_advisories(3, [op.id for op in OPERATIONS]) == []

    def test_low_iteration_count_with_op5_is_advised(self):
        import tools.phase145_uat.run_session as rs

        [note] = rs._iteration_advisories(1, ["Op-1", "Op-5"])
        assert "Op-5" in note and "1 iteration" in note and "≥3" in note

    def test_low_iteration_count_without_op5_is_not_advised(self):
        import tools.phase145_uat.run_session as rs

        assert rs._iteration_advisories(1, ["Op-1", "Op-2"]) == []

    def test_scorecard_header_carries_the_advisory(self):
        m = _manifest_with([])
        m.iterations = 1
        md = render_scorecard(m, today="2026-10-18")
        header = md.split("## Results")[0]
        assert "Op-5" in header and "≥3" in header

    def test_main_prints_the_advisory_at_session_start(self):
        import inspect

        import tools.phase145_uat.run_session as rs

        assert "_iteration_advisories(" in inspect.getsource(rs.main)


def _with_dom(script: list, rows: dict, polls) -> list:
    """Copy of `script` whose polls in `polls` render `rows` instead."""
    out = list(script)
    for i in polls:
        status, _dom, testids = out[i]
        out[i] = (status, rows, testids)
    return out


class TestGateReviewFixes:
    """Fixes from the adversarial review of H1–H6 (2026-10-18)."""

    SETTLE_POLL = 18  # _structural_script: completed from poll 14, settle 8 s later
    IDLE_LIE = {"structural": {"state": "running", "current": True}}

    def test_one_poll_hit_on_the_settle_poll_is_counted(self, monkeypatch, tmp_path):
        # Pre-fix the watch returned on the settle poll and the pending
        # streak vanished: no desync, no transient, an orphaned screenshot.
        script = _with_dom(_structural_script(set(), bad_row={}), self.IDLE_LIE,
                           [self.SETTLE_POLL])
        ok, ctx, events = _run_watch(monkeypatch, tmp_path, script)
        assert ok is True
        assert [e["subtype"] for e in _kinds(events, "desync_transient")] == [
            "dom_claims_running_while_api_idle"]

    def test_disagreement_starting_on_the_settle_poll_still_fails(self, monkeypatch, tmp_path):
        base = _structural_script(set(), bad_row={})
        script = _with_dom(base, self.IDLE_LIE, range(self.SETTLE_POLL, len(base)))
        ok, ctx, events = _run_watch(monkeypatch, tmp_path, script)
        assert ok is False
        assert [e["subtype"] for e in _kinds(events, "desync")] == [
            "dom_claims_running_while_api_idle"]

    def test_watch_timeout_flushes_pending_streaks(self, monkeypatch, tmp_path):
        # fast_sync never finishes; the last poll before the budget runs out
        # shows a one-poll lag. It must still be logged.
        good = {"structural": {"state": "running", "current": True}}
        bad = {"structural": {"state": "complete", "current": True}}
        running = _fs_status("running", current="structural")
        script = [(running, good, ())] * 15 + [(running, bad, ())] + [(running, good, ())] * 5
        ok, ctx, events = _run_watch(monkeypatch, tmp_path, script, max_seconds=31)
        assert ok is False  # the timeout itself
        assert [e["subtype"] for e in _kinds(events, "desync_transient")] == [
            "api_running_dom_not_running"]

    def test_scheduled_refresh_breaks_a_desync_streak(self, monkeypatch, tmp_path):
        # One-poll lag on the poll before an Op-3 reload and another on the
        # first poll after it are two transients, not a 2-poll desync.
        bad = {"structural": {"state": "complete", "current": True}}
        script = _with_dom(_structural_script(set(), bad_row={}), bad, [9, 10])
        script = [(s, d, (*t, "pipeline-panel")) for s, d, t in script]
        ok, ctx, events = _run_watch(monkeypatch, tmp_path, script, refresh_at_secs=19.0)
        assert ok is True
        assert _kinds(events, "desync") == []
        assert len(_kinds(events, "desync_transient")) == 2

    def test_barrier_grace_restarts_after_a_scheduled_refresh(self, monkeypatch, tmp_path):
        rebuild = {"active": True, "reason": "rebuild", "scope": "all"}
        script = []
        for i, (s, d, _t) in enumerate(_structural_script(set(), bad_row={})):
            row = () if i in (10, 11, 12) else ("rebuilding-row",)  # remount gap
            bar = rebuild if s["fast_sync"]["phase"] == "running" else {"active": False}
            script.append((dict(s, barrier=bar), d, (*row, "pipeline-panel")))
        ok, ctx, events = _run_watch(monkeypatch, tmp_path, script, refresh_at_secs=19.0)
        assert [e for e in events if e["kind"] == "anomaly"] == []

    def test_barrier_grace_restarts_when_the_reason_changes(self, monkeypatch, tmp_path):
        reset = {"active": True, "reason": "full_reset", "scope": "all"}
        rebuild = {"active": True, "reason": "rebuild", "scope": "all"}
        script = []
        for i, (s, d, _t) in enumerate(_structural_script(set(), bad_row={})):
            if i < 10:
                script.append((dict(s, barrier=reset), d, ()))  # running: banner hidden
            else:
                row = () if i in (10, 11, 12) else ("rebuilding-row",)
                bar = rebuild if s["fast_sync"]["phase"] == "running" else {"active": False}
                script.append((dict(s, barrier=bar), d, row))
        ok, ctx, events = _run_watch(monkeypatch, tmp_path, script)
        assert [e for e in events if e["kind"] == "anomaly"] == []

    def test_progress_gap_with_moving_numbers_still_scores(self, tmp_path):
        import tools.playwright_smoke as ps

        ctx = ps.RunContext(tmp_path / "rebuild", "rebuild", verbose=False)
        gate = ps._PersistenceGate()
        fired = [
            ps._gate_desync(ctx, _FakePage(), gate, "enrichment",
                            ("progress_gap", f"api={40 + i}% dom={20 + i}%"),
                            api_state="running", api_progress=40 + i,
                            dom_row={"state": "running", "progress": 20 + i},
                            group_phase={}, now=float(i))
            for i in range(3)
        ]
        assert fired == [False, True, False]

    def test_main_prints_the_op5_advisory(self, capsys, tmp_path):
        import tools.phase145_uat.run_session as rs

        rc = rs.main(["--project-id", "p", "--iterations", "1", "--operations", "Op-5",
                      "--api-url", "http://127.0.0.1:1", "--out-root", str(tmp_path / "o"),
                      "--output", str(tmp_path / "s.md")])
        assert rc == 3  # unreachable daemon, after the advisory
        assert "NOTE: Op-5 runs 1 iteration" in capsys.readouterr().out

    def test_scorecard_legend_says_desyncs_are_two_poll_gated(self):
        md = render_scorecard(_manifest_with([]), today="2026-10-18")
        legend = md.split("## Results")[0]
        assert "2 consecutive polls" in legend

    def test_scorecard_counter_note_says_what_the_denominator_is(self):
        r = IterResult(op_id="Op-1", iter_num=1, run_dir="/r", status="pass",
                       invariants=dict.fromkeys(SHIPPED_INVARIANTS, True),
                       invariant_counters={
                           "I16": {"evaluated": 44, "vacuous": 0, "transient": 0, "emitted": 0}},
                       poll_count=52)
        md = render_scorecard(_manifest_with([r]), today="2026-10-18")
        assert "I16 evaluated 44 of 52 polls (grace/recovery skipped)" in md

    def test_iter_result_ignores_unknown_manifest_keys(self):
        # A manifest written by a newer harness must still load here.
        r = IterResult.from_json({"op_id": "Op-1", "iter_num": 1, "run_dir": "/r",
                                  "status": "pass", "from_the_future": 1})
        assert r.op_id == "Op-1"


def _de_status(phase: str, current: str = "group_reasoning") -> dict:
    return {
        "fast_sync": {"phase": "completed", "stage_results": {}},
        "deep_enrichment": {"phase": phase, "current_stage": current, "stage_results": {}},
        "finalize": {"phase": "idle"},
        "barrier": {"active": False},
    }


class TestOp5LiveRunFixes:
    """Found by the live re-run on the final H1–H6 harness (Op-5,
    run_20261018T191344Z): the pause POST blocked the loop 30.6 s (the
    route waits up to 30 s on the worker flush), so the overdue resume
    fired one poll after the pause landed. The one paused poll (panel not
    yet painting paused) and the first post-resume poll (stale paused API
    sample) chained into a scored api_paused_dom_not_paused."""

    RUNNING = {"group_reasoning": {"state": "rebuilding", "current": True}}
    PAUSED = {"group_reasoning": {"state": "paused", "current": True}}

    def _script(self, *, lag_last_paused: bool) -> list:
        # Polls are 2 s apart. Pause fires at 25 s (between polls 12 and 13),
        # resume at 55 s (between polls 27 and 28).
        s = [(_de_status("running"), self.RUNNING, ())] * 13
        s += [(_de_status("paused"), self.PAUSED, ())] * 14            # polls 13-26
        s += [(_de_status("paused"),
               self.RUNNING if lag_last_paused else self.PAUSED, ())]  # poll 27
        s += [(_de_status("paused"), self.RUNNING, ())]                 # 28: stale API sample
        s += [(_de_status("running"), self.RUNNING, ())] * 4
        done = {"fast_sync": {"phase": "completed"}, "deep_enrichment": {"phase": "completed"},
                "finalize": {"phase": "idle"}, "barrier": {"active": False}}
        s += [(done, {"group_reasoning": {"state": "complete"}}, ())] * 8
        return s

    def test_a_desync_streak_does_not_straddle_a_resume(self, monkeypatch, tmp_path):
        ok, ctx, events = _run_watch(monkeypatch, tmp_path, self._script(lag_last_paused=True),
                                     pause_at_secs=25.0, resume_at_secs=55.0)
        assert [n["detail"] for n in _kinds(events, "note")
                if n["detail"].endswith("_fired")] == [
            "scheduled_pause_fired", "scheduled_resume_fired"]
        assert _kinds(events, "desync") == []
        assert [t["subtype"] for t in _kinds(events, "desync_transient")] == [
            "api_paused_dom_not_paused", "api_paused_dom_not_paused"]
        assert ok is True

    def test_a_paused_row_that_never_paints_still_fails(self, monkeypatch, tmp_path):
        # The rule is not weakened: a paused stage that keeps spinning for
        # the pause window scores.
        s = self._script(lag_last_paused=True)
        s = [(st, self.RUNNING if st["deep_enrichment"]["phase"] == "paused" else d, t)
             for st, d, t in s]
        ok, ctx, events = _run_watch(monkeypatch, tmp_path, s,
                                     pause_at_secs=25.0, resume_at_secs=55.0)
        assert ok is False
        assert [d["subtype"] for d in _kinds(events, "desync")] == ["api_paused_dom_not_paused"]

    def test_resume_waits_the_planned_window_after_a_slow_pause(self, monkeypatch, tmp_path):
        # The pause POST blocks 30 s: the planned 30 s paused window starts
        # when it returns, so the resume lands about 30 s later, not at once.
        s = [(_de_status("running"), self.RUNNING, ())] * 13
        s += [(_de_status("paused"), self.PAUSED, ())] * 30
        s += [(_de_status("running"), self.RUNNING, ())] * 4
        done = {"fast_sync": {"phase": "completed"}, "deep_enrichment": {"phase": "completed"},
                "finalize": {"phase": "idle"}, "barrier": {"active": False}}
        s += [(done, {"group_reasoning": {"state": "complete"}}, ())] * 8
        ok, ctx, events = _run_watch(monkeypatch, tmp_path, s, max_seconds=300,
                                     pause_at_secs=25.0, resume_at_secs=55.0,
                                     pause_blocks_s=30.0)
        notes = {n["detail"]: n for n in _kinds(events, "note")}
        pause_done = 25.0 + 30.0
        assert notes["scheduled_resume_fired"]["elapsed_s"] >= pause_done + 30.0 - 0.5
        assert notes["scheduled_resume_deferred"]["resume_at_s"] >= pause_done + 30.0 - 0.5


class TestPauseObservedP1Review:
    """P1 review: under P1 a Pause can settle the group COMPLETED (its last
    stage finished during the flush), and the harness scored that as a
    clean Op-5 pass: the 200 counted as a pause that fired, the
    resume-never-fired note never reached the scorecard, and the iteration
    counted as a pause sample. The pause POST also blocked the loop, so
    PAUSING was never polled."""

    REBUILD = {"active": True, "reason": "rebuild", "scope": "all"}
    RUNNING = {"knowledge": {"state": "rebuilding", "current": True}}

    def _running(self) -> dict:
        return {
            "fast_sync": {"phase": "running", "current_stage": "knowledge", "stage_results": {}},
            "deep_enrichment": {"phase": "idle"}, "finalize": {"phase": "idle"},
            "barrier": self.REBUILD,
        }

    def _settled(self, deep: dict) -> dict:
        return {
            "fast_sync": {"phase": "completed", "current_stage": None,
                          "stage_results": {"knowledge": "completed"}, "finished_at": 60.0},
            "deep_enrichment": deep, "finalize": {"phase": "idle"},
            "barrier": self.REBUILD,
        }

    def test_a_pause_that_settles_the_run_is_noted_and_observes_no_paused_window(
        self, monkeypatch, tmp_path,
    ):
        # The pre-fix product: fast_sync completes, nothing chained, the
        # scope=all barrier stays up with no run.
        s = [(self._running(), self.RUNNING, ("rebuilding-row",))] * 13
        s += [(self._settled({"phase": "idle"}), {"knowledge": {"state": "complete"}},
               ("rebuilding-row",))] * 20
        ok, ctx, events = _run_watch(monkeypatch, tmp_path, s, max_seconds=200,
                                     pause_at_secs=25.0, resume_at_secs=55.0)
        notes = {n["detail"]: n for n in _kinds(events, "note")}
        assert notes["scheduled_pause_settled"]["group"] == "fast_sync"
        assert notes["scheduled_pause_settled"]["phase"] == "completed"
        assert notes["scheduled_pause_settled"]["paused_group"] is None
        assert ctx.summary.pause_scheduled is True
        assert ctx.summary.paused_poll_count == 0
        assert [a["subtype"] for a in _kinds(events, "anomaly")] == [
            "rebuild_barrier_without_active_run"]
        # P1 review, second round: the exact P1 regression is a §6.1
        # violation, not a missed sample, so the iteration fails.
        assert [e["detail"] for e in _kinds(events, "error")] == ["pause_settled_rebuild_not_parked"]
        assert ok is False

    def test_a_pause_parked_in_the_next_group_is_a_paused_window_and_resumed_there(
        self, monkeypatch, tmp_path,
    ):
        # The fixed product: the rebuild's next group starts parked.
        parked = {"phase": "paused", "current_stage": "enrichment", "stage_results": {}}
        paused_rows = {"knowledge": {"state": "complete"},
                       "enrichment": {"state": "paused", "current": True}}
        s = [(self._running(), self.RUNNING, ("rebuilding-row",))] * 13
        s += [(self._settled(parked), paused_rows, ("rebuilding-row",))] * 20
        s += [(self._settled({"phase": "completed", "stage_results": {}}),
               {"knowledge": {"state": "complete"}}, ())] * 8
        captured: dict = {}
        ok, ctx, events = _run_watch(monkeypatch, tmp_path, s, max_seconds=200,
                                     pause_at_secs=25.0, resume_at_secs=55.0,
                                     api_hook=lambda api: captured.setdefault("api", api))
        [settled] = [n for n in _kinds(events, "note") if n["detail"] == "scheduled_pause_settled"]
        assert settled["paused_group"] == "deep_enrichment"
        assert ctx.summary.paused_poll_count > 0
        assert captured["api"].calls == [("pause", "fast_sync"), ("resume", "deep_enrichment")]

    PARKED = {"phase": "paused", "current_stage": "enrichment", "stage_results": {}}
    PAUSED_ROWS = {"knowledge": {"state": "complete"},
                   "enrichment": {"state": "paused", "current": True}}

    def _parked_script(self, *, stale_pausing: int) -> list:
        """The fixed product, with `stale_pausing` stale PAUSING bodies (the
        status cache's 2 s timeout fallback) served right after the pause
        POST returned."""
        pausing = dict(self._running())
        pausing["fast_sync"] = dict(pausing["fast_sync"], phase="pausing")
        s = [(self._running(), self.RUNNING, ("rebuilding-row",))] * 13
        s += [(pausing, self.RUNNING, ("rebuilding-row",))] * stale_pausing
        s += [(self._settled(self.PARKED), self.PAUSED_ROWS, ("rebuilding-row",))] * 20
        s += [(self._settled({"phase": "completed", "stage_results": {}}),
               {"knowledge": {"state": "complete"}}, ())] * 8
        return s

    def test_the_pause_body_reports_the_settle_over_a_stale_pausing_poll(
        self, monkeypatch, tmp_path,
    ):
        # P1 review, second round: the check after the POST ran once and
        # took "pausing" as fine; after a 2xx only a stale body says so. It
        # cleared itself, logged no settle and never retargeted: the resume
        # went to fast_sync and the parked deep enrichment was never resumed.
        captured: dict = {}
        ok, ctx, events = _run_watch(
            monkeypatch, tmp_path, self._parked_script(stale_pausing=1), max_seconds=200,
            pause_at_secs=25.0, resume_at_secs=55.0,
            pause_result={"paused": False, "group": "fast_sync", "phase": "completed",
                          "paused_group": "deep_enrichment"},
            api_hook=lambda api: captured.setdefault("api", api),
        )
        [settled] = [n for n in _kinds(events, "note") if n["detail"] == "scheduled_pause_settled"]
        assert settled["source"] == "pause_response"
        assert (settled["group"], settled["paused_group"]) == ("fast_sync", "deep_enrichment")
        assert captured["api"].calls == [("pause", "fast_sync"), ("resume", "deep_enrichment")]
        assert _kinds(events, "error") == []

    def test_without_the_field_the_check_waits_out_a_stale_pausing_poll(
        self, monkeypatch, tmp_path,
    ):
        captured: dict = {}
        ok, ctx, events = _run_watch(
            monkeypatch, tmp_path, self._parked_script(stale_pausing=2), max_seconds=200,
            pause_at_secs=25.0, resume_at_secs=55.0,
            api_hook=lambda api: captured.setdefault("api", api),
        )
        [settled] = [n for n in _kinds(events, "note") if n["detail"] == "scheduled_pause_settled"]
        assert settled["source"] == "status_poll"
        assert settled["paused_group"] == "deep_enrichment"
        assert captured["api"].calls == [("pause", "fast_sync"), ("resume", "deep_enrichment")]

    def test_a_reported_settle_that_parked_nothing_in_a_rebuild_all_fails(
        self, monkeypatch, tmp_path,
    ):
        s = [(self._running(), self.RUNNING, ("rebuilding-row",))] * 13
        s += [(self._settled({"phase": "idle"}), {"knowledge": {"state": "complete"}},
               ("rebuilding-row",))] * 20
        ok, ctx, events = _run_watch(
            monkeypatch, tmp_path, s, max_seconds=200, pause_at_secs=25.0, resume_at_secs=55.0,
            pause_result={"paused": False, "group": "fast_sync", "phase": "completed",
                          "paused_group": None},
        )
        [err] = _kinds(events, "error")
        assert err["detail"] == "pause_settled_rebuild_not_parked"
        assert (err["group"], err["paused_group"]) == ("fast_sync", None)
        assert err["barrier"] == {"active": True, "reason": "rebuild", "scope": "all"}
        assert ok is False

    def test_a_settle_outside_a_rebuild_all_is_not_a_violation(self, monkeypatch, tmp_path):
        # A plain Run's pause that settles fast_sync chains nothing, by design.
        plain = {"active": False}
        s = [(dict(self._running(), barrier=plain), self.RUNNING, ())] * 13
        s += [(dict(self._settled({"phase": "idle"}), barrier=plain),
               {"knowledge": {"state": "complete"}}, ())] * 20
        ok, ctx, events = _run_watch(
            monkeypatch, tmp_path, s, max_seconds=200, pause_at_secs=25.0, resume_at_secs=55.0,
            pause_result={"paused": False, "group": "fast_sync", "phase": "completed",
                          "paused_group": None},
        )
        assert _kinds(events, "error") == []
        assert any(n["detail"] == "scheduled_pause_settled" for n in _kinds(events, "note"))

    def test_polling_continues_while_the_pause_post_waits_out_the_flush(
        self, monkeypatch, tmp_path,
    ):
        pausing = dict(self._running(), barrier={"active": False})
        pausing["fast_sync"] = dict(pausing["fast_sync"], phase="pausing")
        paused = dict(pausing, fast_sync=dict(pausing["fast_sync"], phase="paused"))
        s = [(dict(self._running(), barrier={"active": False}), self.RUNNING, ())] * 13
        s += [(pausing, {"knowledge": {"state": "paused", "current": True}}, ())] * 10
        s += [(paused, {"knowledge": {"state": "paused", "current": True}}, ())] * 40
        ok, ctx, events = _run_watch(monkeypatch, tmp_path, s, max_seconds=200,
                                     pause_at_secs=25.0, resume_at_secs=55.0,
                                     pause_blocks_s=20.0)
        fired = next(n for n in _kinds(events, "note") if n["detail"] == "scheduled_pause_fired")
        returned = next(n for n in _kinds(events, "note")
                        if n["detail"] == "scheduled_pause_returned")
        polls_while_pending = [q for q in _kinds(events, "queue")
                               if fired["ts"] < q["ts"] < returned["ts"]]
        assert len(polls_while_pending) >= 9  # a poll every 2 s through the 20 s flush
        assert ctx.summary.pausing_poll_count >= 9
        assert ctx.summary.paused_poll_count > 0
        assert not any(n["detail"] == "scheduled_pause_settled" for n in _kinds(events, "note"))

    def test_resume_never_fires_while_the_pause_post_is_pending(self):
        import tools.playwright_smoke as ps

        _, resumed, actions = ps._advance_pause_actions(
            80.0, pause_at_secs=25.0, resume_at_secs=55.0, pause_fired=True,
            resume_fired=False, pause_target_available=False, polls_since_pause=5,
            pause_pending=True,
        )
        assert actions == [] and resumed is False

    def test_summary_carries_the_paused_window(self):
        import tools.playwright_smoke as ps

        s = ps.ModeSummary(mode="rebuild", started_at=1.0)
        assert {"pause_scheduled", "paused_poll_count", "pausing_poll_count"} <= set(s.to_json())

    # ── run_session ──

    def _summary(self, **extra):
        base = {"mode": "rebuild", "started_at": 1.0, "ended_at": 2.0, "pass": True,
                "desync_count": 0, "anomaly_count": 0, "invariant_failure_count": 0,
                "error_count": 0, "stages_seen": [], "trigger_reason": "", "notes": []}
        base.update(extra)
        return base

    @pytest.mark.parametrize("detail", [
        "scheduled_pause_settled", "scheduled_pause_never_fired",
        "scheduled_resume_never_fired", "scheduled_pause_rejected", "scheduled_resume_rejected",
    ])
    def test_parse_iter_result_notes_a_pause_without_a_paused_window(self, tmp_path, detail):
        run_dir = _write_smoke_output(
            tmp_path, mode="rebuild",
            summary=self._summary(pause_scheduled=True, paused_poll_count=0),
            events=[{"ts": 1.0, "kind": "note", "detail": detail}],
        )
        r = parse_iter_result(_op("Op-5"), 1, run_dir)
        assert r.status == "pass"
        assert "no paused window observed" in r.notes
        assert detail in r.notes
        assert r.paused_polls == 0

    def test_parse_iter_result_keeps_a_paused_iteration_clean(self, tmp_path):
        run_dir = _write_smoke_output(
            tmp_path, mode="rebuild",
            summary=self._summary(pause_scheduled=True, paused_poll_count=14),
            events=[{"ts": 1.0, "kind": "note", "detail": "scheduled_pause_returned"}],
        )
        r = parse_iter_result(_op("Op-5"), 1, run_dir)
        assert r.notes == ""
        assert r.paused_polls == 14

    def test_parse_iter_result_notes_scored_anomalies(self, tmp_path):
        run_dir = _write_smoke_output(
            tmp_path, mode="rebuild", summary=self._summary(anomaly_count=1),
            events=[{"ts": 1.0, "kind": "anomaly",
                     "subtype": "rebuild_barrier_without_active_run"}],
        )
        r = parse_iter_result(_op("Op-1"), 1, run_dir)
        assert r.status == "pass"
        assert "anomaly×1 'rebuild_barrier_without_active_run'" in r.notes

    def test_scorecard_does_not_call_a_pause_without_a_paused_window_clean(self):
        r = IterResult(op_id="Op-5", iter_num=1, run_dir="/r", status="pass",
                       invariants=dict.fromkeys(SHIPPED_INVARIANTS, True),
                       notes="no paused window observed (scheduled_pause_settled)",
                       paused_polls=0)
        md = render_scorecard(_manifest_with([r]), today="2026-10-18")
        row = next(line for line in md.splitlines() if line.startswith("| Op-5 "))
        assert "clean" not in row
        assert "no paused window observed" in row

    def test_an_iteration_without_a_paused_window_is_not_a_pause_sample(self):
        import tools.phase145_uat.run_session as rs

        rows = [IterResult(op_id="Op-5", iter_num=i, run_dir="/r", status="pass",
                           invariants=dict.fromkeys(SHIPPED_INVARIANTS, True),
                           paused_polls=polls)
                for i, polls in enumerate([12, 0, 9], start=1)]
        m = _manifest_with(rows)
        m.iterations = 3
        m.operations = ["Op-5"]
        [note] = rs._pause_sample_advisories(m)
        assert "Op-5" in note and "2 of 3" in note and "≥3" in note
        md = rs.render_scorecard(m, today="2026-10-18")
        assert "2 of 3" in md.split("## Results")[0]

    def test_the_settle_note_names_the_group_and_what_was_parked(self, tmp_path):
        run_dir = _write_smoke_output(
            tmp_path, mode="rebuild",
            summary=self._summary(pause_scheduled=True, paused_poll_count=0),
            events=[{"ts": 1.0, "kind": "note", "detail": "scheduled_pause_settled",
                     "group": "fast_sync", "paused_group": None}],
        )
        r = parse_iter_result(_op("Op-5"), 1, run_dir)
        assert "scheduled_pause_settled fast_sync→none" in r.notes

    def test_a_failed_row_keeps_its_failure_summary_beside_other_notes(self, tmp_path):
        # P1 review, second round: anomaly and pause notes filled r.notes, so
        # render_scorecard's `r.notes or _summarise_failures(...)` dropped
        # the failure summary; I16, which has no column, went unnamed.
        inv = [{"ts": 1.0, "kind": "invariant_failure", "invariant_id": i, "evidence": {}}
               for i in ("I13", "I13", "I16")]
        run_dir = _write_smoke_output(
            tmp_path, mode="rebuild",
            summary=self._summary(**{"pass": False}, anomaly_count=1, pause_scheduled=True,
                                  paused_poll_count=12),
            events=[*inv,
                    {"ts": 2.0, "kind": "anomaly", "subtype": "rebuild_barrier_without_active_run"},
                    {"ts": 3.0, "kind": "note", "detail": "scheduled_resume_rejected"}],
        )
        r = parse_iter_result(_op("Op-5"), 1, run_dir)
        assert r.status == "fail"
        assert r.notes.startswith("I13 ×2; I16 ×1; anomaly×1")
        md = render_scorecard(_manifest_with([r]), today="2026-10-18")
        row = next(line for line in md.splitlines() if line.startswith("| Op-5 "))
        assert "I13 ×2; I16 ×1" in row

    def test_the_scorecard_names_the_failures_of_a_row_recorded_without_them(self):
        r = IterResult(op_id="Op-5", iter_num=1, run_dir="/r", status="fail",
                       invariants={**dict.fromkeys(SHIPPED_INVARIANTS, True), "I13": False},
                       failures=[{"invariant_id": "I16", "count": 1, "first_evidence": {}}],
                       notes="anomaly×1 'x'")
        md = render_scorecard(_manifest_with([r]), today="2026-10-18")
        row = next(line for line in md.splitlines() if line.startswith("| Op-5 "))
        assert "I16 ×1; anomaly×1" in row

    def test_err_and_skip_rows_are_not_pause_samples(self):
        # P1 review, second round: rows with paused_polls None counted as
        # samples, ERR (missing summary) and skip (daemon down) rows too.
        import tools.phase145_uat.run_session as rs

        def row(i, status, polls=None):
            return IterResult(op_id="Op-5", iter_num=i, run_dir="/r", status=status,
                              invariants=dict.fromkeys(SHIPPED_INVARIANTS, True),
                              paused_polls=polls)

        for rows in ([row(1, "error"), row(2, "error"), row(3, "error")],
                     [row(1, "error"), row(2, "skipped"), row(3, "pass", 0)]):
            m = _manifest_with(rows)
            m.iterations = 3
            m.operations = ["Op-5"]
            [note] = rs._pause_sample_advisories(m)
            assert "0 of 3" in note

    def test_older_rows_without_the_count_still_count_as_samples(self):
        import tools.phase145_uat.run_session as rs

        rows = [IterResult(op_id="Op-5", iter_num=i, run_dir="/r", status="pass",
                           invariants=dict.fromkeys(SHIPPED_INVARIANTS, True))
                for i in (1, 2, 3)]
        m = _manifest_with(rows)
        m.iterations = 3
        m.operations = ["Op-5"]
        assert rs._pause_sample_advisories(m) == []
