"""M2: stage verdict writes are locked and represented in S1 history."""
from __future__ import annotations

from unittest.mock import patch

from prep.services.pipeline.state_machine import Event, PipelineGroupStateMachine, PipelineState


def test_recorded_writes_have_history_and_keep_index_semantics():
    sm = PipelineGroupStateMachine("p", "finalize", ["atlas", "rules"])
    sm.transition(Event.START)
    before = len(sm.history)
    assert sm.mark_stage_skipped("atlas", advance=True)
    assert sm.current_stage_index == 1
    assert sm.mark_user_stopped("rules")
    assert sm.current_stage_index == 1
    records = sm.history[before:]
    assert len(records) == 2
    assert all(r.event == Event.STAGE_RECORDED for r in records)
    assert sm.stage_results == {"atlas": "skipped", "rules": "user_stopped"}


def test_resume_frontier_is_recorded_before_journal_writes():
    sm = PipelineGroupStateMachine("p", "deep_enrichment", ["enrichment", "group_reasoning"])
    sm.transition(Event.START)
    sm.mark_prior_stages_completed(1)
    assert sm.stage_results == {"enrichment": "completed"}
    assert sm.current_stage_index == 0
    assert any(r.detail == "enrichment=completed" for r in sm.history)


def test_recover_restore_records_history_and_clears_error():
    sm = PipelineGroupStateMachine("p", "finalize", ["atlas"])
    sm.transition(Event.START)
    sm.transition(Event.STAGE_FAILED, detail="bad atlas")
    before = len(sm.history)
    assert sm.record_restored_from_backup("atlas")
    assert sm.stage_results["atlas"] == "restored_from_backup"
    assert sm.stage_errors == {}
    assert sm.history[before:][0].event == Event.STAGE_RECORDED


def test_unknown_stage_is_rejected():
    sm = PipelineGroupStateMachine("p", "finalize", ["atlas"])
    assert not sm.mark_stage_skipped("not-in-run")
    assert sm.history == []


def test_hold_pause_write_does_not_change_terminal_state():
    sm = PipelineGroupStateMachine("p", "deep_enrichment", ["enrichment"])
    sm.transition(Event.START)
    sm.transition(Event.PAUSE)
    sm.transition(Event.STAGE_FLUSHED)
    assert sm.mark_stage_skipped("enrichment")
    assert sm.state == PipelineState.PAUSED
