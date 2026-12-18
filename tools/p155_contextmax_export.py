#!/usr/bin/env python3
"""Export verified SubQ Phase 155 captures and repo scope metrics for the Contextmax showcase.

Reads frozen benchmark captures under ``tests/eval/results/p155_subq_benchmark/``,
computes SourcePrep's own self-indexable codebase scope and continuous prompt
budgets across 128K / 1M / 4M windows, strips private machine paths or secret-like
tokens, and writes ``websites/contextmax/data/showcase_data.json``.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from prep.core.model_capabilities import ModelCapabilities, ReasoningCapability  # noqa: E402
from prep.core.prompt_budget import compute_prompt_budget  # noqa: E402

DEFAULT_BENCHMARK_DIR = REPO_ROOT / "tests" / "eval" / "results" / "p155_subq_benchmark"
DEFAULT_FROZEN_SUBQ = DEFAULT_BENCHMARK_DIR / "LaborEthicsFrozen_subq-large_2026-12-16"
DEFAULT_FROZEN_BASELINE = DEFAULT_BENCHMARK_DIR / "LaborEthicsFrozen_current-models_2026-12-16"
DEFAULT_OUT = REPO_ROOT / "websites" / "contextmax" / "data" / "showcase_data.json"
DEFAULT_MARKETING_OUT = (
    REPO_ROOT / "websites" / "apps" / "marketing" / "src" / "config" / "contextmaxData.json"
)

TEXT_EXTENSIONS = {
    ".py", ".pyi", ".rs", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs",
    ".md", ".json", ".toml", ".yaml", ".yml", ".css", ".html", ".sh", ".sql",
}

EXCLUDED_PREFIXES = (
    "docs/Phase",
    "docs/superpowers",
    "docs/archive",
    "tests/",
    "archive/",
    "results/",
    "overnight_results/",
    "websites/MagneticAnomaly/",
    "websites/LLC-Docs/",
    "websites/trash/",
    "websites/contextmax/",
    ".impeccable/",
    ".agents/",
    ".claude/",
    ".cursor/",
)

EXCLUDED_FILENAMES = {
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "Cargo.lock",
    "contextmaxData.json",
    "SOURCEPREP.md",
}

_ABS_PATH_RE = re.compile(r"/(?:Users|Volumes|home)/[^\s\"'`)\]]+")
_SECRET_RE = re.compile(r"\b(?:sk-(?:proj-|ant-|or-)?[A-Za-z0-9_-]{16,}|subq_(?:live|test|key)_[A-Za-z0-9_-]{12,}|Bearer\s+[A-Za-z0-9._-]{16,})")


def sanitize_text(value: str) -> str:
    """Strip local machine paths and token-shaped strings from exported text."""
    if not value:
        return ""
    cleaned = _ABS_PATH_RE.sub("<local-repo>", value)
    cleaned = _SECRET_RE.sub("<redacted>", cleaned)
    return cleaned


def repair_pre_utf8_fix_mojibake(value: str) -> str:
    """Repair Latin-1 decoded UTF-8 text from captures recorded before commit 0c75e0c1."""
    if not value:
        return ""
    try:
        repaired = value.encode("latin-1").decode("utf-8")
        return repaired
    except (UnicodeEncodeError, UnicodeDecodeError):
        return value


def _sanitize_obj(obj: Any) -> Any:
    if isinstance(obj, str):
        return sanitize_text(obj)
    if isinstance(obj, list):
        return [_sanitize_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {str(k): _sanitize_obj(v) for k, v in obj.items()}
    return obj


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def compute_sourceprep_scope() -> dict[str, Any]:
    """Compute exact file/byte/token scope of SourcePrep's live codebase."""
    res = subprocess.run(
        ["git", "ls-files"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    tracked = [line.strip() for line in res.stdout.splitlines() if line.strip()]

    buckets: dict[str, dict[str, int]] = {}
    core_files = 0
    core_bytes = 0
    full_live_files = 0
    full_live_bytes = 0

    for rel in tracked:
        if any(rel.startswith(pref) for pref in EXCLUDED_PREFIXES):
            continue
        name = Path(rel).name
        if name in EXCLUDED_FILENAMES or name.endswith(".min.js") or name.endswith(".min.css"):
            continue
        ext = Path(rel).suffix.lower()
        if ext not in TEXT_EXTENSIONS and name not in ("Makefile", "Dockerfile"):
            continue
        full_path = REPO_ROOT / rel
        if not full_path.is_file():
            continue
        size = full_path.stat().st_size
        if size > 400_000:
            continue

        top = rel.split("/", 1)[0] if "/" in rel else "_root"
        bucket = "docs_core" if top == "docs" else top
        entry = buckets.setdefault(bucket, {"files": 0, "bytes": 0})
        entry["files"] += 1
        entry["bytes"] += size

        full_live_files += 1
        full_live_bytes += size
        if bucket != "websites":
            core_files += 1
            core_bytes += size

    bucket_rows = []
    for name, stats in sorted(buckets.items(), key=lambda kv: -kv[1]["bytes"]):
        est_tok = round(stats["bytes"] / 3.8)
        bucket_rows.append(
            {
                "bucket": name,
                "files": stats["files"],
                "bytes": stats["bytes"],
                "megabytes": round(stats["bytes"] / 1_000_000, 2),
                "est_tokens": est_tok,
                "est_millions": round(est_tok / 1_000_000, 2),
                "included_in_core": name != "websites",
            }
        )

    core_est_tokens = round(core_bytes / 3.8)
    full_est_tokens = round(full_live_bytes / 3.8)

    ladder = []
    for label, window, model_note, reasoning_mode in (
        ("128K Standard", 131_072, "Typical RAG / small-window ceiling", "none"),
        ("1M Frontier", 1_048_576, "Dense 1M transformer window", "optional"),
        ("4M SubQ Savant", 4_194_304, "SubQ Savant 1.4 sparse attention", "always"),
    ):
        caps = ModelCapabilities(
            endpoint_id="ladder",
            model=label,
            provider="openai-compatible",
            is_local=False,
            context_window=window,
            max_output=65_536,
            reasoning=ReasoningCapability(mode=reasoning_mode, supported_efforts=("low", "high")),
            structured_output=True,
            is_chat_model=True,
        )
        budget = compute_prompt_budget(caps, 8192)
        calls_core = math.ceil(core_est_tokens / budget.input_budget)
        calls_full = math.ceil(full_est_tokens / budget.input_budget)
        augmenter_mode = (
            "Full files (4,000 lines) + 64K shared repo tree"
            if window >= 1_000_000
            else (
                "600 lines + 20K repo tree"
                if window >= 250_000
                else "Truncated (first 30 + last 20 lines, no repo tree)"
            )
        )
        ladder.append(
            {
                "label": label,
                "model_note": model_note,
                "context_window": window,
                "input_budget": budget.input_budget,
                "output_reserve": budget.output_reserve,
                "core_passes_needed": calls_core,
                "full_live_passes_needed": calls_full,
                "fits_single_pass_core": calls_core == 1,
                "fits_single_pass_full": calls_full == 1,
                "augmenter_visibility": augmenter_mode,
                "group_max_size": 120 if window >= 2_000_000 else (60 if window >= 900_000 else 15),
                "group_summary_chars": 1500 if window >= 900_000 else 200,
            }
        )

    return {
        "core_scope": {
            "description": "src/, packages/, docs/ (excluding historical Phase/superpowers logs), tools/, public/, root manifests",
            "files": core_files,
            "bytes": core_bytes,
            "megabytes": round(core_bytes / 1_000_000, 2),
            "est_tokens": core_est_tokens,
            "est_millions": round(core_est_tokens / 1_000_000, 2),
        },
        "full_live_scope": {
            "description": "Core scope plus websites/ (marketing, docs, support, payments)",
            "files": full_live_files,
            "bytes": full_live_bytes,
            "megabytes": round(full_live_bytes / 1_000_000, 2),
            "est_tokens": full_est_tokens,
            "est_millions": round(full_est_tokens / 1_000_000, 2),
        },
        "buckets": bucket_rows,
        "window_ladder": ladder,
    }


def _count_subq_requests_over(cap_dir: Path, threshold: int) -> int | None:
    """Count the capture's SubQ requests whose prompt was larger than *threshold* tokens."""
    calls_path = cap_dir / "llm_calls.jsonl"
    if not calls_path.is_file():
        return None
    count = 0
    with calls_path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            row = json.loads(line)
            is_subq = "subq" in str(row.get("model") or "").lower()
            if is_subq and int(row.get("prompt_tokens") or 0) > threshold:
                count += 1
    return count


def _files_indexed(cap_dir: Path) -> int | None:
    """Return the file count the capture's atlas recorded, if the snapshot has one."""
    atlas_path = cap_dir / "sourceprep_snapshot" / "atlas.json"
    if not atlas_path.is_file():
        return None
    value = _read_json(atlas_path).get("file_count")
    return value if isinstance(value, int) else None


def _summarize_capture(cap_dir: Path) -> dict[str, Any]:
    capture = _read_json(cap_dir / "capture.json")
    stages_raw = _read_json(cap_dir / "stage_summary.json")

    stage_rows = []
    subq_totals = {
        "calls": 0,
        "prompt_tokens": 0,
        "cached_tokens": 0,
        "completion_tokens": 0,
        "reasoning_tokens": 0,
        "cost_usd": 0.0,
    }
    all_totals = {
        "calls": 0,
        "prompt_tokens": 0,
        "cached_tokens": 0,
        "completion_tokens": 0,
        "reasoning_tokens": 0,
        "cost_usd": 0.0,
    }

    for row in stages_raw:
        pt = int(row.get("prompt_tokens") or 0)
        ct = int(row.get("cached_tokens") or 0)
        ot = int(row.get("completion_tokens") or 0)
        rt = int(row.get("reasoning_tokens") or 0)
        cost = float(row.get("cost_usd") or 0.0)
        calls = int(row.get("calls") or 0)
        model = str(row.get("model") or "")
        is_subq = "subq" in model.lower()

        all_totals["calls"] += calls
        all_totals["prompt_tokens"] += pt
        all_totals["cached_tokens"] += ct
        all_totals["completion_tokens"] += ot
        all_totals["reasoning_tokens"] += rt
        all_totals["cost_usd"] += cost

        if is_subq:
            subq_totals["calls"] += calls
            subq_totals["prompt_tokens"] += pt
            subq_totals["cached_tokens"] += ct
            subq_totals["completion_tokens"] += ot
            subq_totals["reasoning_tokens"] += rt
            subq_totals["cost_usd"] += cost

        stage_rows.append(
            {
                "stage": row.get("stage"),
                "model": model,
                "is_subq": is_subq,
                "calls": calls,
                "prompt_tokens": pt,
                "cached_tokens": ct,
                "uncached_tokens": max(0, pt - ct),
                "cache_hit_pct": round((ct / pt) * 100, 1) if pt else 0.0,
                "completion_tokens": ot,
                "reasoning_tokens": rt,
                "visible_output_tokens": max(0, ot - rt),
                "max_prompt_tokens": int(row.get("max_prompt_tokens") or 0),
                "cost_usd": round(cost, 4),
                "span_seconds": round(float(row.get("span_seconds") or 0.0), 1),
            }
        )

    subq_pt = subq_totals["prompt_tokens"]
    subq_totals["cache_hit_pct"] = round((subq_totals["cached_tokens"] / subq_pt) * 100, 1) if subq_pt else 0.0
    subq_totals["cost_usd"] = round(subq_totals["cost_usd"], 4)
    all_totals["cost_usd"] = round(all_totals["cost_usd"], 4)
    subq_totals["largest_request_tokens"] = max(
        (row["max_prompt_tokens"] for row in stage_rows if row["is_subq"]), default=0
    )
    subq_totals["requests_over_128k"] = _count_subq_requests_over(cap_dir, 131_072)
    subq_totals["requests_over_256k"] = _count_subq_requests_over(cap_dir, 262_144)
    subq_totals["requests_over_1m"] = _count_subq_requests_over(cap_dir, 1_048_576)

    return {
        "label": capture.get("label"),
        "project_name": (capture.get("project") or {}).get("name"),
        "wall_minutes": (capture.get("window") or {}).get("minutes"),
        "files_indexed": _files_indexed(cap_dir),
        "rate_limit_429_count": (capture.get("rate_limit_log") or {}).get("count", 0),
        "zero_output_stages": capture.get("zero_output_stages") or [],
        "slots": ((capture.get("config") or {}).get("slots")) or {},
        "subq_totals": subq_totals,
        "all_totals": all_totals,
        "stages": stage_rows,
    }


# Counts made by reading each run's four written audit reports against the frozen source
# copy (commit ab8b64c3). A capture alone cannot reproduce them, so they are recorded here
# by capture label. Method and limits: "256K control result" in
# docs/Phase155_UltraLongContextScaling/15_CONTEXTMAX_COMPETITION_PLAN_2026-12-17.md.
# The first 4M run predates the audit_source_bundle event, so its file count is the
# estimate from the same document.
_REPORT_CHECKS: dict[str, dict[str, int]] = {
    "SourcePrepFrozen_subq-256k_2026-12-18": {
        "file_lengths_correct": 6,
        "file_lengths_from_a_cut": 3,
        "line_numbers_cited": 17,
    },
    "SourcePrepFrozen_subq-1m_2026-12-18": {
        "file_lengths_correct": 4,
        "file_lengths_from_a_cut": 1,
        "line_numbers_cited": 13,
    },
    "SourcePrepFrozen_subq-large_2026-12-17": {
        "file_lengths_correct": 7,
        "file_lengths_from_a_cut": 9,
        "line_numbers_cited": 1,
        "audit_files_estimate": 680,
        "audit_files_indexed": 1071,
        "audit_max_chars_per_file": 30_000,
    },
    "SourcePrepFrozen_subq-whole_2026-12-18": {
        "file_lengths_correct": 35,
        "file_lengths_from_a_cut": 0,
        "line_numbers_cited": 0,
    },
}

_GAP_ID_RE = re.compile(r"GAP-(\d+)")
_WRITTEN_AUDIT_REPORTS = (
    "AUDIT_SUMMARY.md",
    "ARCHITECTURE_ANALYSIS.md",
    "GAP_ANALYSIS.md",
    "TECH_DEBT_REPORT.md",
)


def _audit_source_bundle(cap_dir: Path) -> dict[str, Any]:
    """Return what the run's audit recorded about the source it sent, or an empty dict.

    The telemetry file accumulates across builds of one project, so the last event is the
    captured run's.
    """
    path = cap_dir / "sourceprep_snapshot" / "pipeline_telemetry.jsonl"
    if not path.is_file():
        return {}
    last: Any = None
    with path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, dict) and row.get("event") == "audit_source_bundle":
                last = row.get("payload")
    return last if isinstance(last, dict) else {}


def _window_run(cap_dir: Path, *, key: str, label: str, listed_window: int) -> dict[str, Any]:
    """Summarize one build of the frozen snapshot for the window comparison table."""
    summary = _summarize_capture(cap_dir)
    totals = summary["subq_totals"]
    checks = _REPORT_CHECKS.get(str(summary.get("label")), {})
    bundle = _audit_source_bundle(cap_dir)
    window = int(bundle.get("window_tokens") or listed_window)

    audit_tokens = max(
        (row["max_prompt_tokens"] for row in summary["stages"] if row["is_subq"] and row["stage"] == "audit"),
        default=0,
    )

    report_chars = 0
    gaps_listed = 0
    audit_dir = cap_dir / "sourceprep_snapshot" / "audit"
    for name in _WRITTEN_AUDIT_REPORTS:
        report = audit_dir / name
        if not report.is_file():
            continue
        text = report.read_text(encoding="utf-8", errors="replace")
        report_chars += len(text)
        if name == "GAP_ANALYSIS.md":
            gaps_listed = len(set(_GAP_ID_RE.findall(text)))

    return {
        "key": key,
        "label": label,
        "capture": summary.get("label"),
        "window_tokens": window,
        "capped": window < listed_window,
        "wall_minutes": summary.get("wall_minutes"),
        "savant_calls": totals["calls"],
        "savant_prompt_tokens": totals["prompt_tokens"],
        "savant_cached_tokens": totals["cached_tokens"],
        "savant_cache_hit_pct": totals["cache_hit_pct"],
        "largest_request_tokens": totals["largest_request_tokens"],
        "requests_over_256k": totals["requests_over_256k"],
        "requests_over_1m": totals["requests_over_1m"],
        "audit_request_tokens": audit_tokens,
        "audit_window_share_pct": round((audit_tokens / window) * 100, 1) if window else None,
        "audit_mode": bundle.get("mode") or "priority",
        "audit_files_included": bundle.get("files_included"),
        "audit_files_estimate": checks.get("audit_files_estimate"),
        "audit_files_indexed": bundle.get("files_indexed") or checks.get("audit_files_indexed"),
        "audit_source_chars": bundle.get("source_chars"),
        "audit_max_chars_per_file": (
            bundle.get("max_chars_per_file") or checks.get("audit_max_chars_per_file")
        ),
        "gaps_listed": gaps_listed,
        "audit_report_chars": report_chars,
        "file_lengths_correct": checks.get("file_lengths_correct"),
        "file_lengths_from_a_cut": checks.get("file_lengths_from_a_cut"),
        "line_numbers_cited": checks.get("line_numbers_cited"),
    }


def _extract_artifacts(cap_dir: Path, *, is_flagship: bool = False) -> dict[str, Any]:
    snap = cap_dir / "sourceprep_snapshot"
    atlas_raw = _read_json(snap / "atlas.json")
    concepts_raw = _read_json(cap_dir / "concepts.json")
    findings_raw = _read_json(cap_dir / "audit_findings.json")

    def _clean(text: Any) -> str:
        raw = str(text or "")
        return raw if is_flagship else repair_pre_utf8_fix_mojibake(raw)

    atlas_text = _clean(atlas_raw.get("content"))

    concepts_list = []
    for c in concepts_raw.get("concepts") or []:
        if c.get("status") != "active":
            continue
        anchors = []
        for a in (c.get("anchors") or [])[:6]:
            if isinstance(a, str):
                anchors.append({"file": a, "line_start": None, "line_end": None, "symbol": ""})
            elif isinstance(a, dict):
                anchors.append(
                    {
                        "file": a.get("file_path") or a.get("file") or "",
                        "line_start": a.get("line_start") or a.get("start_line"),
                        "line_end": a.get("line_end") or a.get("end_line"),
                        "symbol": a.get("symbol") or "",
                    }
                )
        concepts_list.append(
            {
                "title": _clean(c.get("title")),
                "category": c.get("category") or "architecture",
                "confidence": c.get("confidence"),
                "content": _clean(c.get("content"))[:420],
                "anchors": anchors,
                "anchor_count": len(c.get("anchors") or []),
            }
        )

    all_findings = findings_raw.get("findings") or []
    # The sample leaves out large_files findings. When a file node has no size the analyzer
    # falls back to line count x 40 and states the result as the file's byte size, which is
    # wrong for the files it lists first. They still count in the totals.
    preferred = [
        f for f in all_findings
        if f.get("severity") in ("critical", "high", "warning")
        and f.get("analyzer") != "large_files"
    ]
    findings_sample = []
    for f in preferred[:12]:
        findings_sample.append(
            {
                "severity": f.get("severity"),
                "analyzer": f.get("analyzer"),
                "category": f.get("category"),
                "title": _clean(f.get("title")),
                "description": _clean(f.get("description"))[:320],
                "file_paths": (f.get("file_paths") or [])[:5],
            }
        )

    file_count = atlas_raw.get("file_count")
    if is_flagship:
        file_label = f"{file_count:,}-file " if isinstance(file_count, int) else ""
        note = (
            f"Artifacts below were compiled by SubQ Savant 1.4 during the 4M-window build "
            f"of the frozen {file_label}SourcePrep repository."
        )
    else:
        note = (
            "Artifacts below were compiled by SubQ Savant 1.4 on the frozen 108-file Labor Ethics snapshot "
            "(display mojibake from the pre-0c75e0c1 stream capture normalized for readability)."
        )

    return {
        "note": note,
        "atlas": {
            "file_count": file_count,
            "module_count": atlas_raw.get("module_count"),
            "char_count": atlas_raw.get("char_count"),
            "segments": atlas_raw.get("segment_ids") or [],
            "content": atlas_text,
        },
        "concepts": concepts_list[:8],
        "active_concept_count": len(concepts_list),
        "audit": {
            "severity_counts": findings_raw.get("severity_counts") or {},
            "total_finding_count": findings_raw.get("total_finding_count"),
            "findings": findings_sample,
        },
    }


def _extract_blind_eval(cap_dir: Path) -> dict[str, Any]:
    scores = _read_json(cap_dir / "blind_judgment" / "scores.json")
    totals = scores.get("totals") or {}
    r1 = totals.get("reviewer_1") or {}
    r2 = totals.get("reviewer_2") or {}
    agreement = scores.get("agreement") or {}

    subq_key = "LaborEthicsFrozen_subq-large_2026-12-16"
    base_key = "LaborEthicsFrozen_current-models_2026-12-16"

    def _pct(num: int, den: int) -> float:
        return round((num / den) * 100, 1) if den else 0.0

    r1_subq_wrong = int((r1.get("wrong") or {}).get(subq_key, 0))
    r1_subq_chk = int((r1.get("checked") or {}).get(subq_key, 0))
    r1_base_wrong = int((r1.get("wrong") or {}).get(base_key, 0))
    r1_base_chk = int((r1.get("checked") or {}).get(base_key, 0))

    r2_subq_wrong = int((r2.get("wrong") or {}).get(subq_key, 0))
    r2_subq_chk = int((r2.get("checked") or {}).get(subq_key, 0))
    r2_base_wrong = int((r2.get("wrong") or {}).get(base_key, 0))
    r2_base_chk = int((r2.get("checked") or {}).get(base_key, 0))

    return {
        "total_items": 22,
        "total_statements_checked": r1_subq_chk + r1_base_chk + r2_subq_chk + r2_base_chk,
        "agreement_overall": f"{(agreement.get('overall') or {}).get('same', 0)} of {(agreement.get('overall') or {}).get('of', 22)}",
        "reviewer_1": {
            "model": "claude-fable-5-2",
            "overall_subq": (r1.get("overall") or {}).get(subq_key, 0),
            "overall_baseline": (r1.get("overall") or {}).get(base_key, 0),
            "overall_equal": (r1.get("overall") or {}).get("equal", 0),
            "subq_wrong_rate_pct": _pct(r1_subq_wrong, r1_subq_chk),
            "baseline_wrong_rate_pct": _pct(r1_base_wrong, r1_base_chk),
            "subq_checked": r1_subq_chk,
            "baseline_checked": r1_base_chk,
        },
        "reviewer_2": {
            "model": "claude-opus-5-5",
            "overall_subq": (r2.get("overall") or {}).get(subq_key, 0),
            "overall_baseline": (r2.get("overall") or {}).get(base_key, 0),
            "overall_equal": (r2.get("overall") or {}).get("equal", 0),
            "subq_wrong_rate_pct": _pct(r2_subq_wrong, r2_subq_chk),
            "baseline_wrong_rate_pct": _pct(r2_base_wrong, r2_base_chk),
            "subq_checked": r2_subq_chk,
            "baseline_checked": r2_base_chk,
        },
        "confound_disclosure": (
            "Deepening rewrote 60 of 108 rows in the SubQ capture vs 20 of 108 in the baseline capture. "
            "Where both rows came from the same stage (8 of 20 sampled files), reviewers split closely "
            "(baseline 3, SubQ 3-4, equal 1-2). Controlled same-stage and >1M window runs isolate model effect."
        ),
        "fixes_triggered": [
            {
                "commit": "0c75e0c1",
                "title": "Byte-level UTF-8 SSE stream decoding",
                "detail": "Split OpenAI-compatible SSE bodies on byte lines before UTF-8 decoding, eliminating Latin-1 mojibake and dropped U+0085/U+2028 chunks.",
            },
            {
                "commit": "6dc3be6e",
                "title": "Source-faithful input sanitizer",
                "detail": "Removed NFKC folding on code/doc prompts that silently rewrote ellipsis regexes into `...` while keeping invisible-character stripping and anomaly alerts.",
            },
            {
                "commit": "d29af7b9",
                "title": "Test and import relation labels",
                "detail": "Added directional `imports`, `tests`, and `tested_by` labels to both single-file and batched code enrichment prompts.",
            },
            {
                "commit": "543e7a9a",
                "title": "Single-file cut-answer retry",
                "detail": "Tracked `max_chars` and `repetition` stream cuts and retried once with doubled token and character headroom instead of saving truncated rows.",
            },
            {
                "commit": "a7607336",
                "title": "Window-scaled group reasoning cap",
                "detail": "Scaled `group_reasoning` character caps up to 96K chars for >=250K windows and added cut-answer retry without altering 32K/local behavior.",
            },
        ],
    }


def _build_mcp_previews(artifacts: dict[str, Any], *, is_flagship: bool = False) -> list[dict[str, Any]]:
    concepts = artifacts.get("concepts") or [{}]
    findings = artifacts.get("audit", {}).get("findings") or []
    if is_flagship:
        concept_query = "pipeline stages"
        query_terms = concept_query.split()
        matched_concept = next(
            (
                c for c in concepts
                if all(
                    term in f"{c.get('title', '')} {c.get('content', '')}".lower()
                    for term in query_terms
                )
            ),
            concepts[0],
        )
        concepts_latency = "Local SQLite FTS5 + vector lookup (zero LLM tokens)"
        audit_latency = "Local trace graph + audit index read (zero LLM tokens)"
    else:
        concept_query = "region pack validation"
        matched_concept = concepts[0]
        concepts_latency = "Local FTS5 + vector lookup (95.0% verified file anchors)"
        audit_latency = "Local trace graph + audit index read (97.8% cited-path existence)"

    return [
        {
            "tool": "prep()",
            "latency_note": "Local index read (zero LLM tokens)",
            "description": "Returns workspace map, module boundaries, hub files, and index counts compiled during the 4M build.",
            "payload": {
                "file_count": artifacts["atlas"].get("file_count"),
                "module_count": artifacts["atlas"].get("module_count"),
                "active_concepts": artifacts.get("active_concept_count", len(concepts)),
                "audit_findings": artifacts["audit"].get("total_finding_count"),
                "segments": artifacts["atlas"].get("segments"),
                "atlas_excerpt": (artifacts["atlas"].get("content") or "")[:480] + "...",
            },
        },
        {
            "tool": f"prep_concepts(query='{concept_query}')",
            "latency_note": concepts_latency,
            "description": "Returns architectural rules and design rationale anchored to files in the repository.",
            "payload": {
                "title": matched_concept.get("title", ""),
                "category": matched_concept.get("category", "architecture"),
                "confidence": matched_concept.get("confidence", 0.9),
                "anchors": matched_concept.get("anchors", []),
                "rationale": matched_concept.get("content", ""),
            },
        },
        {
            "tool": "prep_audit(action='scan', max_findings=3)",
            "latency_note": audit_latency,
            "description": "Surfaces coupling hotspots, import cycles, and size findings ready for fixes.",
            "payload": {
                "total_finding_count": artifacts["audit"].get("total_finding_count"),
                "severity_counts": artifacts["audit"].get("severity_counts", {}),
                "findings": findings[:3],
            },
        },
    ]


def build_showcase_data(
    *,
    frozen_subq_dir: Path,
    frozen_baseline_dir: Path,
    flagship_subq_dir: Path | None = None,
    flagship_capped_dir: Path | None = None,
    flagship_priority_dir: Path | None = None,
    control_1m_dir: Path | None = None,
    control_256k_dir: Path | None = None,
) -> dict[str, Any]:
    scope = compute_sourceprep_scope()
    subq_summary = _summarize_capture(frozen_subq_dir)
    base_summary = _summarize_capture(frozen_baseline_dir)
    comp = _read_json(frozen_subq_dir / "comparison.json")
    has_flagship = bool(flagship_subq_dir and flagship_subq_dir.exists())
    artifacts_dir = flagship_subq_dir if has_flagship else frozen_subq_dir
    artifacts = _extract_artifacts(artifacts_dir, is_flagship=has_flagship)
    blind_eval = _extract_blind_eval(frozen_subq_dir)

    outputs = comp.get("outputs") or [{}, {}]
    base_out = outputs[0] if len(outputs) > 0 else {}
    subq_out = outputs[1] if len(outputs) > 1 else {}

    flagship: dict[str, Any]
    if flagship_subq_dir and flagship_subq_dir.exists():
        flagship_subq = _summarize_capture(flagship_subq_dir)
        flagship_capped = (
            _summarize_capture(flagship_capped_dir)
            if flagship_capped_dir and flagship_capped_dir.exists()
            else None
        )
        # The same frozen snapshot built at each window setting. The flagship is the first
        # column, so a narrow screen shows it without scrolling; the rest go largest first.
        listed_window = 4_194_304
        window_runs = [
            _window_run(cap, key=key, label=label, listed_window=listed_window)
            for key, label, cap in (
                ("4m_whole", "4M, whole codebase", flagship_subq_dir),
                ("4m_priority", "4M, selected files", flagship_priority_dir),
                ("1m", "1M cap", control_1m_dir),
                ("256k", "256K cap", control_256k_dir),
            )
            if cap is not None and cap.exists()
        ]
        flagship = {
            "status": "complete",
            "subq_run": flagship_subq,
            "capped_run": flagship_capped,
            "window_runs": window_runs if len(window_runs) > 1 else [],
        }
    else:
        flagship = {
            "status": "pending_run",
            "target_repo": "MagneticAnomaly/SourcePrep (frozen live code + core docs)",
            "target_est_tokens": scope["core_scope"]["est_tokens"],
            "target_files": scope["core_scope"]["files"],
            "note": (
                "Pending live 3.0M SourcePrep self-index run and 128K-capped control. "
                "Re-run tools/p155_contextmax_export.py with --flagship-subq and --flagship-capped once captured."
            ),
        }

    payload = {
        "meta": {
            "competition": "Subquadratic Contextmaxxing Competition",
            "competition_url": "https://subq.ai/contextmax",
            "model_id": "subq-savant-1.4",
            "context_window": 4_194_304,
            "max_output": 65_536,
            "rate_limits": {
                "concurrent_requests": 10,
                "concurrent_input_tokens": 5_000_000,
                "input_tpm": 5_000_000,
                "output_tpm": 500_000,
                "rpm": 250,
            },
            "pricing_per_1m": {
                "input": 0.10,
                "cached_input": 0.01,
                "output": 0.50,
            },
        },
        "sourceprep_scope": scope,
        "frozen_benchmark": {
            "repo_label": "Labor Ethics (frozen 108-file snapshot, ~0.8M tokens)",
            "files": 108,
            "subq_run": subq_summary,
            "baseline_run": base_summary,
            "grounding_comparison": {
                "enrichment_rows": f"{subq_out.get('enrichment_files', 108)} / 108",
                "enrichment_summary_chars_subq": subq_out.get("enrichment_summary_chars_mean"),
                "enrichment_summary_chars_baseline": base_out.get("enrichment_summary_chars_mean"),
                "enrichment_cross_refs_subq": subq_out.get("enrichment_cross_refs"),
                "enrichment_cross_refs_baseline": base_out.get("enrichment_cross_refs"),
                "modules_subq": subq_out.get("modules"),
                "modules_baseline": base_out.get("modules"),
                "audit_cited_path_accuracy_subq_pct": subq_out.get("audit_cited_paths_exist_pct", 97.8),
                "audit_cited_path_accuracy_baseline_pct": base_out.get("audit_cited_paths_exist_pct", 92.1),
                "concept_anchor_resolved_pct_subq": subq_out.get("concept_anchors_resolved_pct", 95.0),
                "concept_anchor_resolved_pct_baseline": base_out.get("concept_anchors_resolved_pct", 95.2),
                "antibodies_subq": subq_out.get("antibodies", 36),
                "antibodies_baseline": base_out.get("antibodies", 28),
            },
        },
        "flagship": flagship,
        "artifacts": artifacts,
        "blind_eval": blind_eval,
        "mcp_previews": _build_mcp_previews(artifacts, is_flagship=has_flagship),
    }

    sanitized = _sanitize_obj(payload)
    serialized = json.dumps(sanitized, indent=2)
    if _ABS_PATH_RE.search(serialized) or _SECRET_RE.search(serialized):
        raise RuntimeError("Sanitization check failed: private path or secret token leaked into export")
    return sanitized


# Left out of the written JSON at any depth. Neither page shows a cost or a 128K figure,
# and the static page serves this file beside it, so the file carries neither.
_UNPUBLISHED_KEYS = frozenset({"cost_usd", "requests_over_128k", "window_ladder"})


def _published(obj: Any) -> Any:
    """Return ``obj`` without the keys in ``_UNPUBLISHED_KEYS``."""
    if isinstance(obj, dict):
        return {k: _published(v) for k, v in obj.items() if k not in _UNPUBLISHED_KEYS}
    if isinstance(obj, list):
        return [_published(v) for v in obj]
    return obj


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frozen-subq", type=Path, default=DEFAULT_FROZEN_SUBQ)
    parser.add_argument("--frozen-baseline", type=Path, default=DEFAULT_FROZEN_BASELINE)
    parser.add_argument("--flagship-subq", type=Path, default=None)
    parser.add_argument("--flagship-capped", type=Path, default=None)
    parser.add_argument(
        "--flagship-priority",
        type=Path,
        default=None,
        help="Capture of the earlier 4M build whose audit sent a priority selection of files.",
    )
    parser.add_argument(
        "--control-1m",
        type=Path,
        default=None,
        help="Capture of the same snapshot built with the window capped at 1,048,576 tokens.",
    )
    parser.add_argument(
        "--control-256k",
        type=Path,
        default=None,
        help="Capture of the same snapshot built with the window capped at 262,144 tokens.",
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument(
        "--marketing-out",
        type=Path,
        default=DEFAULT_MARKETING_OUT,
        help="Also sync exported JSON into websites/apps/marketing/src/config/contextmaxData.json.",
    )
    parser.add_argument(
        "--no-marketing-out",
        action="store_true",
        help="Skip syncing to websites/apps/marketing.",
    )
    parser.add_argument(
        "--sourceprep-scope-report",
        action="store_true",
        help="Print live SourcePrep repo scope and window ladder summary to stdout.",
    )
    args = parser.parse_args()

    data = build_showcase_data(
        frozen_subq_dir=args.frozen_subq,
        frozen_baseline_dir=args.frozen_baseline,
        flagship_subq_dir=args.flagship_subq,
        flagship_capped_dir=args.flagship_capped,
        flagship_priority_dir=args.flagship_priority,
        control_1m_dir=args.control_1m,
        control_256k_dir=args.control_256k,
    )

    if args.sourceprep_scope_report:
        scope = data["sourceprep_scope"]
        print("SourcePrep Core Scope:", json.dumps(scope["core_scope"], indent=2))
        print("SourcePrep Full Live Scope:", json.dumps(scope["full_live_scope"], indent=2))
        print("Window Ladder:", json.dumps(scope["window_ladder"], indent=2))

    serialized = json.dumps(_published(data), indent=2) + "\n"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(serialized, encoding="utf-8")
    print(f"Wrote {args.out.relative_to(REPO_ROOT)} ({args.out.stat().st_size:,} bytes)")

    if not args.no_marketing_out and args.marketing_out is not None:
        args.marketing_out.parent.mkdir(parents=True, exist_ok=True)
        args.marketing_out.write_text(serialized, encoding="utf-8")
        print(
            f"Wrote {args.marketing_out.relative_to(REPO_ROOT)} "
            f"({args.marketing_out.stat().st_size:,} bytes)"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
