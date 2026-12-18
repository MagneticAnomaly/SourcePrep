"""Phase 155P: on a window of 1M tokens or more the audit sends every indexed file whole."""
from __future__ import annotations

import json
from pathlib import Path

from prep.core.audit.models import AuditContext, AuditResult, Finding
from prep.core.audit.synthesizer import (
    PRIORITY_SOURCE_MAX_CHARS_PER_FILE,
    WHOLE_SOURCE_CHARS_PER_TOKEN,
    AuditSynthesizer,
)
from prep.core.prompt_budget import PromptBudget
from prep.core.source_bundle import build_budgeted_source_bundle

TAIL = "TAIL_OF_THE_LARGE_FILE"


def _budget(window: int, input_budget: int) -> PromptBudget:
    return PromptBudget(
        window_tokens=window, input_budget=input_budget, output_reserve=8_192,
        max_output=65_536, is_unknown_window=False, chars_per_token=4.0,
    )


def _project(tmp_path: Path) -> tuple[AuditContext, AuditResult]:
    """A project with a hub that has a finding, a file longer than the per-file cut, a
    file nothing points at, a file that is not text, and an indexed file that is gone."""
    root = tmp_path / "repo"
    (root / "src").mkdir(parents=True)
    (root / "docs").mkdir()
    (root / "src" / "hub.py").write_text("def hub():\n    return 1\n", encoding="utf-8")
    large = "x = 1\n" * ((PRIORITY_SOURCE_MAX_CHARS_PER_FILE // 6) + 2_000) + f"{TAIL} = True\n"
    assert len(large) > PRIORITY_SOURCE_MAX_CHARS_PER_FILE
    (root / "src" / "large.py").write_text(large, encoding="utf-8")
    (root / "docs" / "orphan.md").write_text("# Orphan\nNothing imports this.\n", encoding="utf-8")
    (root / "src" / "blob.bin").write_bytes(b"\x00\x01\x02binary")
    paths = ["src/hub.py", "src/large.py", "docs/orphan.md", "src/blob.bin", "src/gone.py"]
    idx = tmp_path / "idx"
    idx.mkdir()
    ctx = AuditContext(
        nodes={f"file:{p}": {"kind": "file", "file_path": p} for p in paths},
        edges=[{"source": "file:src/large.py", "target": "file:src/hub.py", "kind": "imports"}],
        modules=[], atlas={"content": "ATLAS"}, project_root=root, index_dir=idx,
    )
    result = AuditResult(findings=[Finding(
        analyzer="tech_debt", severity="critical", category="quality", title="Fix hub",
        description="Desc", file_paths=["src/hub.py"],
    )])
    return ctx, result


def test_every_indexed_file_goes_whole_when_the_codebase_fits(tmp_path: Path) -> None:
    ctx, result = _project(tmp_path)
    synth = AuditSynthesizer(None, project_name="P")
    prefix = synth._build_shared_audit_prefix(result, ctx, None, _budget(4_194_304, 3_565_158))

    assert "SOURCE CODE EVIDENCE (all 3 indexed files, complete, without line numbers):" in prefix
    assert f"{TAIL} = True" in prefix, "the large file must not be cut"
    assert "=== docs/orphan.md" in prefix, "a file that is no hub, hotspot or finding is sent too"
    assert "    1| " not in prefix, "whole files go without line numbers"
    assert "def hub():\n    return 1" in prefix

    info = synth.source_bundle_info
    assert info["mode"] == "whole"
    assert info["line_numbered"] is False and info["max_chars_per_file"] is None
    assert (info["files_included"], info["files_indexed"]) == (3, 5)
    assert info["files_left_out"] == ["src/blob.bin", "src/gone.py"]
    assert info["prefix_chars"] == len(prefix)
    assert info["source_chars"] > PRIORITY_SOURCE_MAX_CHARS_PER_FILE

    again = AuditSynthesizer(None, project_name="P")._build_shared_audit_prefix(
        result, ctx, None, _budget(4_194_304, 3_565_158),
    )
    assert again == prefix, "the same files must give the same prefix, or the prefix cache misses"


def test_priority_selection_is_kept_when_the_codebase_does_not_fit(tmp_path: Path) -> None:
    ctx, result = _project(tmp_path)
    synth = AuditSynthesizer(None, project_name="P")
    # Room for the whole codebase is input_budget * WHOLE_SOURCE_CHARS_PER_TOKEN characters
    # less the rest of the prefix; 9,000 tokens is under the large file alone.
    small = _budget(1_048_576, 9_000)
    assert small.input_budget * WHOLE_SOURCE_CHARS_PER_TOKEN < PRIORITY_SOURCE_MAX_CHARS_PER_FILE + 12_000
    prefix = synth._build_shared_audit_prefix(result, ctx, None, small)

    assert "SOURCE CODE EVIDENCE (line-numbered hubs, hotspots & critical findings):" in prefix
    assert "    1| def hub():" in prefix
    assert TAIL not in prefix
    info = synth.source_bundle_info
    assert info["mode"] == "priority" and info["line_numbered"] is True
    assert info["max_chars_per_file"] == PRIORITY_SOURCE_MAX_CHARS_PER_FILE
    assert info["files_included"] >= 1


def test_a_window_under_1m_keeps_the_priority_selection(tmp_path: Path) -> None:
    ctx, result = _project(tmp_path)
    synth = AuditSynthesizer(None, project_name="P")
    prefix = synth._build_shared_audit_prefix(result, ctx, None, _budget(400_000, 340_000))

    assert "SOURCE CODE EVIDENCE (line-numbered hubs, hotspots & critical findings):" in prefix
    assert TAIL not in prefix, "the per-file cut still applies under 1M"
    assert synth.source_bundle_info["mode"] == "priority"


def test_no_source_section_under_250k(tmp_path: Path) -> None:
    ctx, result = _project(tmp_path)
    synth = AuditSynthesizer(None, project_name="P")
    prefix = synth._build_shared_audit_prefix(result, ctx, None, _budget(131_072, 100_000))

    assert "SOURCE CODE EVIDENCE" not in prefix
    assert synth.source_bundle_info["mode"] == "none"
    assert synth.source_bundle_info["files_included"] == 0


def test_source_bundle_keeps_a_file_whole_without_a_per_file_cap(tmp_path: Path) -> None:
    (tmp_path / "big.py").write_text("y = 2\n" * 9_000 + "END = 1\n", encoding="utf-8")
    cut, _ = build_budgeted_source_bundle(tmp_path, ["big.py"], max_total_chars=10**9)
    whole, inc = build_budgeted_source_bundle(
        tmp_path, ["big.py"], max_total_chars=10**9, max_chars_per_file=None, line_numbered=False,
    )
    assert "END = 1" not in cut, "the default cut is 40,000 characters"
    assert whole.endswith("END = 1\n") and inc == ["big.py"]
    assert whole.startswith("=== big.py (9001 lines) ===\ny = 2\n")


def test_synthesize_all_records_what_the_source_section_holds(tmp_path: Path) -> None:
    ctx, result = _project(tmp_path)

    class _Savant:
        provider = "openai-compatible"
        model = "subq-savant-1.4"
        endpoint_id = None
        endpoint_url = "https://api.subq.ai/v1"

        def __init__(self) -> None:
            self.prompts: list[str] = []

        def generate(self, prompt: str = "", **_kw: object) -> tuple[str, int]:
            self.prompts.append(prompt)
            return "## Report\nBody", 10

    llm = _Savant()
    synth = AuditSynthesizer(llm, project_name="P", project_id="proj-1")
    synth.synthesize_all(result, ctx, concurrency=1)

    assert llm.prompts and all(f"{TAIL} = True" in p for p in llm.prompts)
    log = Path(ctx.index_dir) / "pipeline_telemetry.jsonl"
    events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows = [e for e in events if e.get("event") == "audit_source_bundle"]
    assert len(rows) == 1
    payload = rows[0]["payload"]
    assert payload["mode"] == "whole"
    assert (payload["files_included"], payload["files_indexed"]) == (3, 5)
    assert payload["files_left_out"] == ["src/blob.bin", "src/gone.py"]
