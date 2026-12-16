"""Tests for ``tools/pipeline_run_capture.py`` and ``tools/pipeline_run_compare.py``.

The audit log rows are written with the daemon's own ``AuditLog`` so the
capture reads the format the daemon produces, not a hand-built copy of it.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from prep.core.audit_log import AuditLog
from tools import pipeline_run_capture as run_capture
from tools import pipeline_run_compare as run_compare

PROJECT_ID = "11111111-2222-3333-4444-555555555555"
RUN_START = 1_000_000.0
RUN_END = RUN_START + 600.0


# ── fixtures ─────────────────────────────────────────────────────


def _jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text("".join(json.dumps(r) + "\n" for r in rows))


def _write_index(root: Path, *, model: str, summary: str, extra_ref: str) -> Path:
    """A small index folder: two files, one symbol, one module, one report."""
    root.mkdir(parents=True)
    _jsonl(root / "trace_nodes.jsonl", [
        {"id": "file:src/app.py", "kind": "file", "name": "app.py", "file_path": "src/app.py"},
        {"id": "file:src/db.py", "kind": "file", "name": "db.py", "file_path": "src/db.py"},
        {"id": "sym:connect@src/db.py:3", "kind": "symbol", "name": "connect"},
    ])
    _jsonl(root / "trace_augmented.jsonl", [
        {"node_id": "file:src/app.py", "role": "entry", "summary": "Starts the app.",
         "related_files": ["src/db.py"], "model": "small-model"},
        {"node_id": "file:src/db.py", "role": "core", "summary": "Opens the database.",
         "related_files": ["src/app.py", "src/missing.py"], "model": "small-model"},
        {"node_id": "sym:connect@src/db.py:3", "role": "core", "summary": "Connects."},
    ])
    _jsonl(root / "trace_epistemic.jsonl", [
        {"node_id": "file:src/app.py", "model": model, "pass_number": 2,
         "extended_summary": summary, "architecture_layer": "entry",
         "cross_references": [{"target": "src/db.py::connect"}, {"target": extra_ref}],
         "decision_chains": [{"decision": f"Chosen by {model}"}]},
        {"node_id": "file:src/db.py", "model": model, "pass_number": 3,
         "extended_summary": "Database access.", "architecture_layer": "data",
         "cross_references": [], "decision_chains": []},
    ])
    _jsonl(root / "trace_inferred_edges.jsonl", [
        {"source": "file:src/app.py", "target": "file:src/db.py", "kind": "calls"},
    ])
    _jsonl(root / "trace_group_reasoning.jsonl", [
        {"group_id": "g1", "architectural_insight": "App depends on db.",
         "blast_radius": ["src/app.py", "src/db.py"]},
    ])
    _jsonl(root / "trace_modules.jsonl", [
        {"module_id": "m1", "summary": "Everything.",
         "member_files": ["src/app.py", "src/db.py"]},
    ])
    (root / "audit").mkdir()
    (root / "audit" / "AUDIT_SUMMARY.md").write_text(
        f"Written by {model}. See `src/app.py:10` and `src/ghost.py`.\n"
    )
    (root / "audit" / "GAP_ANALYSIS.md").write_text("Gaps in `src/db.py`.\n")
    (root / "atlas.json").write_text(json.dumps({"char_count": 42}))
    (root / "knowledge_documents.json").write_text("[{}, {}]")
    (root / "logs").mkdir()
    (root / "logs" / "pipeline_1.log").write_text(
        json.dumps({
            "ts": "x", "event": "stage_end", "stage": "enrichment",
            "data": {"result": {"_stage_timing": {"started_at": RUN_START + 5, "elapsed": 12.34}}},
        }) + "\n"
        + json.dumps({
            "ts": "x", "event": "stage_end", "stage": "audit",
            "data": {"result": {"_stage_timing": {"started_at": RUN_START - 9000, "elapsed": 99}}},
        }) + "\n"
        + "2026-12-15 18:20:07 INFO  [prep.core.llm_client] Cloud request "
          "rate-limit retry cap exhausted (429); waiting 2.00s\n"
        + "  429|   els.authStatusBox.dataset.tone = tone;\n"
        + "// is billed and rate-limited against. A service account already belongs.\n"
    )
    return root


def _write_capture(dest: Path, label: str, *, model: str, summary: str, extra_ref: str) -> Path:
    """A capture folder as ``run_capture`` writes it, without a daemon."""
    _write_index(dest / "sourceprep_snapshot", model=model, summary=summary, extra_ref=extra_ref)
    (dest / "capture.json").write_text(json.dumps({
        "label": label, "note": "", "project": {"name": "Demo"},
        "window": {"since": RUN_START, "until": RUN_END, "minutes": 10.0},
        "llm_calls": 3, "code_revision": "abcdef1234",
        "rate_limit_log": {"count": 1, "samples": []},
        "stage_results": {"deep_enrichment": {"enrichment": "completed"},
                          "finalize": {"atlas": "skipped"}},
        "zero_output_stages": [],
        "config": {"slots": {"large_model": {"model": model}}},
    }))
    (dest / "stage_summary.json").write_text(json.dumps([
        {"stage": "enrichment", "model": model, "calls": 2, "prompt_tokens": 3000,
         "completion_tokens": 400, "cached_tokens": 100, "reasoning_tokens": 50,
         "max_prompt_tokens": 2000, "cost_usd": 0.5, "calls_without_cost": 0},
        {"stage": "enrichment", "model": "coordinator-model", "calls": 1, "prompt_tokens": 500,
         "completion_tokens": 60, "cached_tokens": 0, "reasoning_tokens": 0,
         "max_prompt_tokens": 500, "cost_usd": 0.0, "calls_without_cost": 1},
    ]))
    (dest / "concepts.json").write_text(json.dumps({"count": 1, "concepts": [
        {"title": "Db is the only store", "status": "active", "content": f"Per {model}.",
         "anchors": ["src/db.py", "src/nowhere.py"]},
    ]}))
    (dest / "concurrency_history.json").write_text(json.dumps({"history": {
        "cloud:ep_1": [
            {"ts": RUN_START + 10, "before": 5, "after": 10, "reason": "jumpstart"},
            {"ts": RUN_START + 90, "before": 10, "after": 5, "reason": "backoff"},
            {"ts": RUN_START - 5000, "before": 1, "after": 5, "reason": "catalog_seed"},
        ],
        "cloud:idle": [],
    }}))
    return dest


@pytest.fixture
def two_captures(tmp_path: Path) -> tuple[Path, Path]:
    first = _write_capture(
        tmp_path / "first", "first", model="model-alpha",
        summary="Entry point of the app.", extra_ref="src/app.py",
    )
    second = _write_capture(
        tmp_path / "second", "second", model="model-beta",
        summary="Entry point; wires the database in.", extra_ref="src/invented.py",
    )
    return first, second


@pytest.fixture
def audit_db(tmp_path: Path) -> Path:
    """An audit log written by the daemon's own writer, with calls in and out of the run."""
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    audit = AuditLog()
    audit.init(data_dir / "audit_log.db")
    for stage, prompt, completion in (("enrichment", 1000, 100), ("enrichment", 3000, 200),
                                      ("audit", 500, 50)):
        audit.record_token_usage(
            "subquadratic", "model-alpha", prompt + completion, stage=stage,
            project_id=PROJECT_ID, prompt_tokens=prompt, completion_tokens=completion,
            cached_tokens=10, reasoning_tokens=20, cost_usd=0.25,
        )
    audit.record_token_usage(
        "ollama", "other-model", 99, stage="enrichment", project_id="another-project",
        prompt_tokens=90, completion_tokens=9,
    )
    audit.record_token_usage(
        "ollama", "model-alpha", 77, stage="catalogue", project_id=PROJECT_ID,
        prompt_tokens=70, completion_tokens=7,
    )
    # Rows are stamped with the time of writing; move them onto the test's run window,
    # leaving the last row (an earlier run of the same project) outside it.
    conn = sqlite3.connect(data_dir / "audit_log.db")
    ids = [r[0] for r in conn.execute("SELECT id FROM audit_log ORDER BY id")]
    for offset, row_id in enumerate(ids[:-1]):
        conn.execute("UPDATE audit_log SET timestamp = ? WHERE id = ?",
                     (RUN_START + 10 * (offset + 1), row_id))
    conn.execute("UPDATE audit_log SET timestamp = ? WHERE id = ?", (RUN_START - 5000, ids[-1]))
    conn.commit()
    conn.close()
    return data_dir


# ── run_capture ──────────────────────────────────────────────────


def test_resolve_project_by_id_and_unique_name() -> None:
    projects = [{"id": "a", "name": "Demo"}, {"id": "b", "name": "Other"},
                {"id": "c", "name": "other"}]
    assert run_capture.resolve_project(projects, "b")["id"] == "b"
    assert run_capture.resolve_project(projects, "demo")["id"] == "a"
    with pytest.raises(run_capture.CaptureError, match="2 projects"):
        run_capture.resolve_project(projects, "Other")
    with pytest.raises(run_capture.CaptureError, match="No project"):
        run_capture.resolve_project(projects, "absent")


def test_run_window_spans_the_groups_and_refuses_a_live_run() -> None:
    status = {
        "fast_sync": {"started_at": 100.0, "finished_at": 190.0},
        "deep_enrichment": {"started_at": 200.0, "finished_at": 600.0},
        "finalize": {"started_at": 610.0, "finished_at": 900.0},
        "scheduler": {"nodes": {}},
    }
    assert run_capture.run_window(status) == (100.0, 900.0)

    status["finalize"] = {"started_at": 610.0, "is_active": True, "phase": "running"}
    with pytest.raises(run_capture.CaptureError, match="finalize is running"):
        run_capture.run_window(status)
    with pytest.raises(run_capture.CaptureError, match="No finished"):
        run_capture.run_window({"fast_sync": {}})


def test_read_llm_calls_keeps_only_this_project_and_window(audit_db: Path) -> None:
    calls = run_capture.read_llm_calls(
        audit_db / "audit_log.db", PROJECT_ID, RUN_START, RUN_END,
    )
    assert [(c["stage"], c["prompt_tokens"]) for c in calls] == [
        ("enrichment", 1000), ("enrichment", 3000), ("audit", 500),
    ]
    assert calls[0]["cached_tokens"] == 10
    assert calls[0]["reasoning_tokens"] == 20
    assert calls[0]["cost_usd"] == 0.25


def test_summarize_calls_groups_by_stage_and_model() -> None:
    calls = [
        {"ts": 1.0, "stage": "enrichment", "model": "m", "prompt_tokens": 1000,
         "completion_tokens": 100, "cached_tokens": 0, "reasoning_tokens": 5, "cost_usd": 0.1},
        {"ts": 9.0, "stage": "enrichment", "model": "m", "prompt_tokens": 3000,
         "completion_tokens": 200, "cached_tokens": 50, "reasoning_tokens": 5, "cost_usd": None},
        {"ts": 4.0, "stage": "audit", "model": "m", "prompt_tokens": 10,
         "completion_tokens": 1, "cached_tokens": 0, "reasoning_tokens": 0, "cost_usd": None},
    ]
    enrichment, audit = run_capture.summarize_calls(calls)
    assert enrichment["stage"] == "enrichment"
    assert enrichment["calls"] == 2
    assert enrichment["prompt_tokens"] == 4000
    assert enrichment["max_prompt_tokens"] == 3000
    assert enrichment["cached_tokens"] == 50
    assert enrichment["cost_usd"] == 0.1
    assert enrichment["calls_without_cost"] == 1
    assert enrichment["span_seconds"] == 8.0
    assert audit["calls_without_cost"] == 1


def test_rate_limit_log_lines_ignores_prompt_text(tmp_path: Path) -> None:
    index = _write_index(tmp_path / "idx", model="m", summary="s", extra_ref="src/app.py")
    found = run_capture.rate_limit_log_lines(index)
    assert found["count"] == 1
    assert "rate-limit retry cap exhausted (429)" in found["samples"][0]


def test_rate_limit_log_lines_counts_only_the_run_window(tmp_path: Path) -> None:
    """The index keeps the logs of earlier runs; their lines are not this run's."""
    logs = tmp_path / "idx" / "logs"
    logs.mkdir(parents=True)
    line = "{stamp} WARNING [prep.core.llm_client] Cloud request rate-limited HTTP 429; waiting 5.38s\n"
    (logs / "pipeline_earlier.log").write_text(line.format(stamp="2026-12-15 21:15:24"))
    (logs / "pipeline_this_run.log").write_text(
        line.format(stamp="2026-12-15 23:30:00") + line.format(stamp="2026-12-16 00:30:00")
    )
    since = datetime(2026, 12, 15, 23, 18, 42).timestamp()
    until = datetime(2026, 12, 16, 0, 20, 38).timestamp()

    found = run_capture.rate_limit_log_lines(tmp_path / "idx", since=since, until=until)

    assert found["count"] == 1
    assert found["samples"][0].startswith("2026-12-15 23:30:00")


def test_rate_limit_log_lines_without_a_window_counts_every_line(tmp_path: Path) -> None:
    logs = tmp_path / "idx" / "logs"
    logs.mkdir(parents=True)
    line = "{stamp} WARNING [prep.core.llm_client] Cloud request rate-limited HTTP 429; waiting 5.38s\n"
    (logs / "pipeline_a.log").write_text(
        line.format(stamp="2026-12-15 21:15:24") + line.format(stamp="2026-12-15 23:30:00")
    )

    assert run_capture.rate_limit_log_lines(tmp_path / "idx")["count"] == 2


def test_safe_config_drops_credentials() -> None:
    config = {"llm_config": {
        "assignment_mode": "structured",
        "large_model": {"endpoint_id": "ep_1", "model": "big", "enabled": True},
        "saved_endpoints": [{
            "id": "ep_1", "name": "Cloud", "provider": "openai", "url": "https://x",
            "plan_tier": "custom", "cloud_concurrency": 10, "api_key": "not-a-real-key",
            "headers": {"Authorization": "Bearer not-a-real-key"},
        }],
    }}
    safe = run_capture.safe_config(config)
    assert "not-a-real-key" not in json.dumps(safe)
    assert safe["slots"]["large_model"]["model"] == "big"
    assert safe["endpoints"][0]["cloud_concurrency"] == 10


def _capture_args(tmp_path: Path, data_dir: Path, **overrides: Any) -> argparse.Namespace:
    values = {
        "project": "Demo", "label": "run-a", "out": str(tmp_path / "out"),
        "url": "http://daemon.invalid", "data_dir": str(data_dir),
        "since": None, "until": None, "skip_snapshot": False, "note": "a note",
    }
    values.update(overrides)
    return argparse.Namespace(**values)


def _fake_daemon(repo: Path) -> dict[str, Any]:
    return {
        "/projects": {"projects": [
            {"id": PROJECT_ID, "name": "Demo", "path": str(repo), "mode": "embedded"},
        ]},
        f"/projects/{PROJECT_ID}/pipeline/status": {
            "fast_sync": {"started_at": RUN_START, "finished_at": RUN_START + 60,
                          "stage_results": {"catalogue": "completed"}},
            "finalize": {"started_at": RUN_START + 300, "finished_at": RUN_END,
                         "stage_results": {"atlas": "skipped"}},
            "zero_output_stages": [],
        },
        f"/projects/{PROJECT_ID}/concepts": {"count": 0, "concepts": []},
        f"/projects/{PROJECT_ID}/audit/findings": {"finding_count": 0, "findings": []},
        "/compute/concurrency/history": {"history": {}},
        "/global/config": {"llm_config": {"saved_endpoints": [{"id": "e", "api_key": "not-a-real-key-2"}]}},
    }


def test_capture_writes_a_folder_the_comparison_can_load(
    tmp_path: Path, audit_db: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = tmp_path / "repo"
    _write_index(repo / ".sourceprep", model="model-alpha", summary="s", extra_ref="src/app.py")
    routes = _fake_daemon(repo)

    def fake_http_json(base_url: str, path: str, timeout: float = 30.0) -> Any:
        if path not in routes:
            raise OSError(f"no route {path}")
        return routes[path]

    monkeypatch.setattr(run_capture, "http_json", fake_http_json)
    monkeypatch.setattr(run_capture, "_health", lambda base: {"status": "ok"})

    dest = run_capture.capture(_capture_args(tmp_path, audit_db))

    meta = json.loads((dest / "capture.json").read_text())
    assert meta["llm_calls"] == 3
    assert meta["window"] == {"since": RUN_START, "until": RUN_END, "minutes": 10.0}
    assert meta["note"] == "a note"
    assert meta["stage_results"]["finalize"] == {"atlas": "skipped"}
    assert "not-a-real-key-2" not in (dest / "capture.json").read_text()
    assert (dest / "sourceprep_snapshot" / "trace_nodes.jsonl").is_file()
    # A route the daemon does not serve is recorded as an error, not a lost capture.
    assert "error" in json.loads((dest / "concepts_stats.json").read_text())

    summary = json.loads((dest / "stage_summary.json").read_text())
    assert {(r["stage"], r["calls"]) for r in summary} == {("enrichment", 2), ("audit", 1)}

    run = run_compare.load_run(dest)
    assert run.label == "run-a"
    assert run.timings == {"enrichment": 12.34}
    assert run_compare.stage_mechanics(run)["enrichment"]["prompt_tokens"] == 4000

    with pytest.raises(run_capture.CaptureError, match="exists"):
        run_capture.capture(_capture_args(tmp_path, audit_db))


# ── run_compare ──────────────────────────────────────────────────


def test_repo_index_resolves_files_folders_and_symbols() -> None:
    index = run_compare.RepoIndex.from_nodes([
        {"kind": "file", "file_path": "src/pkg/app.py"},
        {"kind": "symbol", "name": "connect"},
    ])
    for ref in ("src/pkg/app.py", "file:src/pkg/app.py", "./src/pkg/app.py", "src/pkg/",
                "src", "app.py", "src/pkg/app.py:12", "src/pkg/app.py::connect",
                "connect", "db.connect"):
        assert index.resolves(ref), ref
    for ref in ("src/pkg/other.py", "other.py", "lib", "", None, "missing_symbol"):
        assert not index.resolves(ref), ref


def test_load_run_filters_timings_and_limit_changes_to_the_window(
    two_captures: tuple[Path, Path],
) -> None:
    run = run_compare.load_run(two_captures[0])
    assert run.timings == {"enrichment": 12.34}
    assert [e["reason"] for e in run.limit_changes["cloud:ep_1"]] == ["jumpstart", "backoff"]
    assert "cloud:idle" not in run.limit_changes

    with pytest.raises(run_compare.CompareError):
        run_compare.load_run(two_captures[0] / "sourceprep_snapshot")


def test_output_measures_count_resolved_references(two_captures: tuple[Path, Path]) -> None:
    first, second = (run_compare.load_run(p) for p in two_captures)
    a, b = run_compare.output_measures(first), run_compare.output_measures(second)

    assert a["files_in_graph"] == 2
    assert a["catalogue_rows"] == 3
    assert a["catalogue_files"] == 2
    assert a["catalogue_file_coverage_pct"] == 100.0
    assert a["catalogue_related_refs"] == 3
    assert a["catalogue_related_resolved_pct"] == 66.7
    assert a["enrichment_rows_by_pass_number"] == "pass 2: 1, pass 3: 1"
    assert a["concept_anchors_resolved_pct"] == 50.0
    assert a["audit_cited_paths"] == 3
    assert a["audit_cited_resolved_pct"] == 66.7
    assert a["knowledge_documents"] == 2
    # The second run cites a file that is not in the graph.
    assert a["enrichment_cross_refs_resolved_pct"] == 100.0
    assert b["enrichment_cross_refs_resolved_pct"] == 50.0


def test_stage_mechanics_merges_models_within_a_stage(two_captures: tuple[Path, Path]) -> None:
    stage = run_compare.stage_mechanics(run_compare.load_run(two_captures[0]))["enrichment"]
    assert stage["calls"] == 3
    assert stage["prompt_tokens"] == 3500
    assert stage["max_prompt_tokens"] == 2000
    assert stage["models"] == ["model-alpha", "coordinator-model"]
    assert stage["seconds"] == 12.3


def test_agreement_is_one_for_a_run_against_itself(two_captures: tuple[Path, Path]) -> None:
    run = run_compare.load_run(two_captures[0])
    same = run_compare.agreement(run, run)
    assert same["catalogue_role_same"] == 1.0
    assert same["inferred_edges_jaccard"] == 1.0
    assert same["module_co_membership_jaccard"] == 1.0
    assert same["enrichment_only_in_first"] == []


def test_agreement_reports_what_only_one_run_enriched(two_captures: tuple[Path, Path]) -> None:
    first, second = (run_compare.load_run(p) for p in two_captures)
    del second.epistemic["file:src/db.py"]
    second.edges.add(("file:src/db.py", "file:src/app.py", "imports"))
    result = run_compare.agreement(first, second)
    assert result["enrichment_only_in_first"] == ["file:src/db.py"]
    assert result["inferred_edges_jaccard"] == 0.5


def test_report_has_both_runs_and_the_lowered_limit(
    two_captures: tuple[Path, Path], tmp_path: Path,
) -> None:
    out = tmp_path / "report"
    code = run_compare.main([str(two_captures[0]), str(two_captures[1]), "--out", str(out)])
    assert code == 0
    text = (out / "comparison.md").read_text()
    assert "# Run comparison: first and second" in text
    assert "| enrichment | 3 | 3 | 3,500 | 3,500 | 2,000 | 2,000 |" in text
    assert "`cloud:ep_1`: 2 changes, 1 lowered the limit, highest limit 10" in text
    assert 'stages not completed {"atlas": "skipped"}' in text
    assert "model-alpha, coordinator-model and model-beta, coordinator-model" in text
    result = json.loads((out / "comparison.json").read_text())
    assert result["outputs"][1]["enrichment_cross_refs_resolved_pct"] == 50.0
    assert not (out / "blind_pairs.md").exists()


def test_blind_pairs_hide_the_models_and_keep_a_key(two_captures: tuple[Path, Path]) -> None:
    first, second = (run_compare.load_run(p) for p in two_captures)
    sheet, key = run_compare.blind_pairs(first, second, count=5, seed=7)

    assert "model-alpha" not in sheet
    assert "model-beta" not in sheet
    assert set(key["items"]) == {"F01", "F02", "C01", "A01"}
    for labels in key["items"].values():
        assert {labels["X"], labels["Y"]} == {"first", "second"}
    assert "GAP_ANALYSIS" not in sheet
    assert run_compare.blind_pairs(first, second, count=5, seed=7) == (sheet, key)

    all_reports, all_key = run_compare.blind_pairs(
        first, second, count=5, seed=7, all_reports=True,
    )
    assert "GAP_ANALYSIS" in all_reports
    assert "A02" in all_key["items"]


def test_capture_is_recent_enough_to_be_this_test() -> None:
    """Guard against the fixture window drifting onto real time."""
    assert RUN_END < time.time()


# ── which code a run was made on ─────────────────────────


def _git(repo: Path, *args: str) -> str:
    import subprocess

    out = subprocess.run(
        ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "-c", "commit.gpgsign=false", *args],
        capture_output=True, text=True, check=True,
    )
    return out.stdout.strip()


@pytest.fixture()
def source_repo(tmp_path: Path) -> tuple[Path, str]:
    """A repository whose newest commit does not touch the daemon's source."""
    repo = tmp_path / "repo"
    (repo / "src" / "prep").mkdir(parents=True)
    (repo / "websites").mkdir()
    _git(repo, "init", "-q")
    (repo / "src" / "prep" / "client.py").write_text("LIMIT = 1\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "source")
    source_commit = _git(repo, "rev-parse", "HEAD")
    (repo / "websites" / "page.html").write_text("<p>hello</p>\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "website")
    return repo, source_commit


def test_source_revision_is_the_last_commit_that_changed_the_source(source_repo: tuple[Path, str]) -> None:
    repo, source_commit = source_repo

    revision = run_capture.source_revision(repo)

    assert revision == {"commit": source_commit, "uncommitted_changes": False}
    assert run_capture.git_head(repo) != source_commit


def test_source_revision_says_when_the_source_has_uncommitted_changes(source_repo: tuple[Path, str]) -> None:
    repo, source_commit = source_repo
    (repo / "src" / "prep" / "client.py").write_text("LIMIT = 2\n")

    assert run_capture.source_revision(repo) == {"commit": source_commit, "uncommitted_changes": True}


def test_an_uncommitted_change_outside_the_source_does_not_count(source_repo: tuple[Path, str]) -> None:
    repo, source_commit = source_repo
    (repo / "websites" / "page.html").write_text("<p>changed</p>\n")

    assert run_capture.source_revision(repo) == {"commit": source_commit, "uncommitted_changes": False}


def test_source_revision_outside_a_repository_is_unknown(tmp_path: Path) -> None:
    assert run_capture.source_revision(tmp_path) == {"commit": None, "uncommitted_changes": False}


def _report_for(two_captures: tuple[Path, Path], first_meta: dict[str, Any]) -> str:
    first, second = two_captures
    meta = json.loads((first / "capture.json").read_text())
    meta.update(first_meta)
    (first / "capture.json").write_text(json.dumps(meta))
    result = run_compare.compare(run_compare.load_run(first), run_compare.load_run(second))
    return run_compare.render(result)


def test_report_names_the_source_commit_of_a_run(two_captures: tuple[Path, Path]) -> None:
    report = _report_for(two_captures, {
        "code_revision": "ffffffff00", "source_revision": {"commit": "1234567890ab", "uncommitted_changes": False},
    })

    assert "source `12345678`" in report
    assert "ffffffff" not in report


def test_report_says_when_the_source_had_uncommitted_changes(two_captures: tuple[Path, Path]) -> None:
    report = _report_for(two_captures, {
        "source_revision": {"commit": "1234567890ab", "uncommitted_changes": True},
    })

    assert "source `12345678` with uncommitted changes" in report


def test_report_on_an_older_capture_says_its_revision_is_head_at_capture(two_captures: tuple[Path, Path]) -> None:
    report = _report_for(two_captures, {"code_revision": "abcdef1234"})

    assert "`abcdef12` was HEAD when the capture was written" in report


# ── which state of the project a run read ────────────────


def test_project_revision_is_head_and_lists_what_differs_from_it(source_repo: tuple[Path, str]) -> None:
    repo, _source_commit = source_repo
    head = _git(repo, "rev-parse", "HEAD")
    (repo / "websites" / "page.html").write_text("<p>changed</p>\n")
    (repo / "notes.txt").write_text("new\n")

    assert run_capture.project_revision(repo) == {
        "commit": head, "changed_count": 2, "changed": ["?? notes.txt", " M websites/page.html"],
    }


def test_project_revision_of_a_clean_tree_lists_nothing(source_repo: tuple[Path, str]) -> None:
    repo, _source_commit = source_repo

    assert run_capture.project_revision(repo) == {
        "commit": _git(repo, "rev-parse", "HEAD"), "changed_count": 0, "changed": [],
    }


def test_project_revision_lists_at_most_twenty_paths(source_repo: tuple[Path, str]) -> None:
    repo, _source_commit = source_repo
    for n in range(25):
        (repo / f"new_{n:02d}.txt").write_text("x\n")

    revision = run_capture.project_revision(repo)

    assert revision["changed_count"] == 25
    assert len(revision["changed"]) == 20


def test_project_revision_of_a_folder_that_is_no_repository_is_unknown(tmp_path: Path) -> None:
    assert run_capture.project_revision(tmp_path) == {"commit": None, "changed_count": 0, "changed": []}


def test_capture_records_the_state_of_the_project(
    tmp_path: Path, audit_db: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = tmp_path / "repo"
    _write_index(repo / ".sourceprep", model="model-alpha", summary="s", extra_ref="src/app.py")
    _git(repo, "init", "-q")
    (repo / ".gitignore").write_text(".sourceprep/\n")
    (repo / "app.py").write_text("x = 1\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "first")
    routes = _fake_daemon(repo)
    monkeypatch.setattr(run_capture, "http_json", lambda base_url, path, timeout=30.0: routes[path])
    monkeypatch.setattr(run_capture, "_health", lambda base: {"status": "ok"})

    dest = run_capture.capture(_capture_args(tmp_path, audit_db))

    meta = json.loads((dest / "capture.json").read_text())
    assert meta["project_revision"] == {
        "commit": _git(repo, "rev-parse", "HEAD"), "changed_count": 0, "changed": [],
    }


def _report_with_projects(two_captures: tuple[Path, Path], first: Any, second: Any) -> str:
    for path, revision in zip(two_captures, (first, second), strict=True):
        meta = json.loads((path / "capture.json").read_text())
        if revision is not None:
            meta["project_revision"] = revision
        (path / "capture.json").write_text(json.dumps(meta))
    runs = [run_compare.load_run(p) for p in two_captures]
    return run_compare.render(run_compare.compare(*runs))


def test_report_names_the_project_commit_of_each_run(two_captures: tuple[Path, Path]) -> None:
    same = {"commit": "aaaaaaaa1111", "changed_count": 0, "changed": []}

    report = _report_with_projects(two_captures, same, same)

    assert report.count("project Demo at `aaaaaaaa`") == 2
    assert "different states of the project" not in report


def test_report_says_when_the_runs_read_different_commits_of_the_project(two_captures: tuple[Path, Path]) -> None:
    report = _report_with_projects(
        two_captures,
        {"commit": "aaaaaaaa1111", "changed_count": 0, "changed": []},
        {"commit": "bbbbbbbb2222", "changed_count": 0, "changed": []},
    )

    assert "The two runs read different states of the project: `aaaaaaaa` and `bbbbbbbb`." in report


def test_report_counts_the_files_that_differed_from_the_commit(two_captures: tuple[Path, Path]) -> None:
    report = _report_with_projects(
        two_captures,
        {"commit": "aaaaaaaa1111", "changed_count": 0, "changed": []},
        {"commit": "aaaaaaaa1111", "changed_count": 2, "changed": [" M AGENTS.md", "?? notes.txt"]},
    )

    assert "project Demo at `aaaaaaaa` with 2 files changed (AGENTS.md, notes.txt)" in report
    assert "The two runs read different states of the project" in report


def test_report_on_captures_with_no_project_state_says_so_once(two_captures: tuple[Path, Path]) -> None:
    report = _report_with_projects(two_captures, None, {"commit": "bbbbbbbb2222", "changed_count": 0, "changed": []})

    assert "project Demo, " in report
    assert "The first capture does not record the state of the project" in report


# ── the files each run started from ──────────────────────────────


def _report_with_hashes(
    two_captures: tuple[Path, Path], first: dict[str, str] | None, second: dict[str, str] | None,
) -> tuple[str, dict[str, Any]]:
    """Give each capture the file hashes its structural stage would have written, then compare."""
    for path, hashes in zip(two_captures, (first, second), strict=True):
        if hashes is not None:
            (path / "sourceprep_snapshot" / "trace_manifest.json").write_text(
                json.dumps({"hash_algo": "blake3-128", "file_hashes": hashes}),
            )
    result = run_compare.compare(*[run_compare.load_run(p) for p in two_captures])
    return run_compare.render(result), result


def test_report_says_when_both_runs_started_from_the_same_files(two_captures: tuple[Path, Path]) -> None:
    hashes = {"src/app.py": "a1", "src/db.py": "b2", "README.md": "c3"}

    report, result = _report_with_hashes(two_captures, hashes, dict(hashes))

    assert "Both runs started from the same 3 files" in report
    assert "not like for like" not in report
    assert result["inputs"] == {"files": [3, 3], "same": 3, "changed": [], "only_first": [], "only_second": []}


def test_report_counts_the_files_whose_content_differs(two_captures: tuple[Path, Path]) -> None:
    report, result = _report_with_hashes(
        two_captures,
        {"src/app.py": "a1", "src/db.py": "b2", "README.md": "c3", "old.py": "d4"},
        {"src/app.py": "a1", "src/db.py": "XX", "README.md": "YY", "new.py": "e5", "newer.py": "f6"},
    )

    assert result["inputs"] == {
        "files": [4, 5], "same": 1, "changed": ["README.md", "src/db.py"],
        "only_first": ["old.py"], "only_second": ["new.py", "newer.py"],
    }
    assert "The two runs did not start from the same files" in report
    assert "2 of the 3 files in both runs have different content (README.md, src/db.py)" in report
    assert "1 is only in the first run (old.py)" in report
    assert "2 are only in the second run (new.py, newer.py)" in report
    assert "Their inputs differ, so their outputs are not like for like." in report


def test_report_names_five_changed_files_and_counts_the_rest(two_captures: tuple[Path, Path]) -> None:
    first = {f"src/f{i}.py": "same" for i in range(9)}
    second = dict.fromkeys(first, "other")

    report, _result = _report_with_hashes(two_captures, first, second)

    assert "9 of the 9 files in both runs have different content (src/f0.py, src/f1.py, src/f2.py, src/f3.py, src/f4.py and 4 more)" in report


def test_the_file_hashes_overrule_the_project_state_read_after_the_run(two_captures: tuple[Path, Path]) -> None:
    # project_revision is read when the capture is written. A project edited while a run
    # was in flight shows changed paths there that the run never read.
    for path, count in zip(two_captures, (0, 30), strict=True):
        meta = json.loads((path / "capture.json").read_text())
        meta["project_revision"] = {"commit": "aaaaaaaa1111", "changed_count": count, "changed": [" M x.py"] * min(count, 20)}
        (path / "capture.json").write_text(json.dumps(meta))
    hashes = {"src/app.py": "a1"}

    report, _result = _report_with_hashes(two_captures, hashes, dict(hashes))

    assert "Both runs started from the same 1 file:" in report
    assert "read different states of the project" not in report
    assert "with 30 files changed (x.py, x.py, x.py, x.py, x.py and 25 more) when the capture was written" in report


def test_without_file_hashes_the_report_falls_back_to_the_project_state(two_captures: tuple[Path, Path]) -> None:
    report, result = _report_with_hashes(two_captures, {"src/app.py": "a1"}, None)

    assert result["inputs"] is None
    assert "Neither capture records the state of the project" in report
