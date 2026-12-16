"""Compare two captured pipeline runs of the same project.

Reads two folders written by ``tools.pipeline_run_capture`` and writes, into
``--out`` (default: the second folder):

* ``comparison.md`` and ``comparison.json``: per-stage call counts, prompt
  sizes, tokens, wall time and cost; concurrency limit changes; counts and
  reference checks on each stage's output; how far the two runs agree.
* With ``--pairs N``: ``blind_pairs.md``, the two runs' output for N files, the
  concepts and the audit summary, labelled X and Y in random order with model
  names removed, and ``blind_pairs_key.json`` saying which is which.

A reference "resolves" when it names a file, folder or symbol that the run's
own structural graph contains. Nothing here judges whether a summary is right;
the blind pairs are for that.

Usage::

    .venv/bin/python -m tools.pipeline_run_compare \\
        tests/eval/results/p155_subq_benchmark/LaborEthics_current-models_2026-12-15 \\
        tests/eval/results/p155_subq_benchmark/LaborEthics_savant-large \\
        --pairs 20
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import combinations
from pathlib import Path
from typing import Any

WINDOW_PAD_SEC = 5.0
STAGE_ORDER = (
    "structural", "inferred_edges", "catalogue", "validation", "knowledge",
    "enrichment", "group_reasoning", "clustering", "deepening", "deep_knowledge",
    "atlas", "rules", "concepts", "audit", "antibodies",
)
# `path/to/file.ext` or `path/to/file.ext:12-40` in backticks.
CITED_PATH = re.compile(r"`([\w@./-]+\.[A-Za-z0-9]{1,8})(?::\d+(?:-\d+)?)?`")
# What follows the file part of a reference: "::symbol", "#anchor", ":12".
REF_TAIL = re.compile(r"(?:::|#|:\d).*$")
BLIND_FILE_FIELDS = (
    "extended_summary", "subsystem", "architecture_layer", "domain_tags",
    "cross_references", "decision_chains", "staleness_risk",
)
BLIND_CONCEPT_FIELDS = ("title", "category", "content", "assertion", "anchors")
BLIND_REPORTS = ("AUDIT_SUMMARY.md",)


class CompareError(RuntimeError):
    """A capture folder cannot be read."""


@dataclass
class RepoIndex:
    """The files, folders and symbols in a run's structural graph."""

    files: set[str] = field(default_factory=set)
    dirs: set[str] = field(default_factory=set)
    basenames: set[str] = field(default_factory=set)
    symbols: set[str] = field(default_factory=set)

    @classmethod
    def from_nodes(cls, nodes: Iterable[dict[str, Any]]) -> RepoIndex:
        index = cls()
        for node in nodes:
            if node.get("kind") == "file":
                path = str(node.get("file_path") or "")
                if not path:
                    continue
                index.files.add(path)
                index.basenames.add(path.rsplit("/", 1)[-1])
                parts = path.split("/")[:-1]
                for depth in range(1, len(parts) + 1):
                    index.dirs.add("/".join(parts[:depth]))
            elif node.get("name"):
                index.symbols.add(str(node["name"]))
        return index

    def resolves(self, target: Any) -> bool:
        """True when ``target`` names a file, folder or symbol in the graph."""
        ref = str(target or "").strip().strip("`")
        if ref.startswith("file:"):
            ref = ref[len("file:"):]
        if ref.startswith("./"):
            ref = ref[2:]
        if not ref:
            return False
        if ref in self.files or ref in self.symbols or ref.rstrip("/") in self.dirs:
            return True
        head = REF_TAIL.sub("", ref)
        if head in self.files or ("/" not in head and head in self.basenames):
            return True
        tail = re.split(r"::|#|\.", ref)[-1]
        return bool(tail) and tail in self.symbols


@dataclass
class Run:
    """One captured run, loaded."""

    path: Path
    label: str
    meta: dict[str, Any]
    summary: list[dict[str, Any]]
    index: RepoIndex
    augmented: dict[str, dict[str, Any]]
    epistemic: dict[str, dict[str, Any]]
    edges: set[tuple[str, str, str]]
    groups: list[dict[str, Any]]
    modules: list[dict[str, Any]]
    concepts: list[dict[str, Any]]
    reports: dict[str, str]
    atlas: dict[str, Any]
    knowledge_docs: int
    timings: dict[str, float]
    limit_changes: dict[str, list[dict[str, Any]]]


# ── loading ──────────────────────────────────────────────────────


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.is_file():
        return rows
    with path.open("r", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                rows.append(row)
    return rows


def read_json(path: Path, default: Any) -> Any:
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(errors="replace"))
    except ValueError:
        return default


def stage_timings(snapshot: Path, since: float | None, until: float | None) -> dict[str, float]:
    """Seconds each stage took, from the ``stage_end`` events in the run's logs."""
    out: dict[str, float] = {}
    logs = snapshot / "logs"
    if not logs.is_dir():
        return out
    for log in sorted(logs.glob("*.log")):
        with log.open("r", errors="replace") as fh:
            for line in fh:
                if not line.startswith('{"ts"'):
                    continue
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if event.get("event") != "stage_end":
                    continue
                result = (event.get("data") or {}).get("result")
                timing = result.get("_stage_timing") if isinstance(result, dict) else None
                if not isinstance(timing, dict) or timing.get("elapsed") is None:
                    continue
                started = timing.get("started_at")
                if since is not None and until is not None and started is not None:
                    if not since - WINDOW_PAD_SEC <= float(started) <= until + WINDOW_PAD_SEC:
                        continue
                out[str(event.get("stage"))] = float(timing["elapsed"])
    return out


def limit_changes(
    history: Any, since: float | None, until: float | None,
) -> dict[str, list[dict[str, Any]]]:
    """Concurrency limit changes inside the run window, per scheduler node."""
    nodes = history.get("history") if isinstance(history, dict) else None
    out: dict[str, list[dict[str, Any]]] = {}
    if not isinstance(nodes, dict):
        return out
    for node_id, events in nodes.items():
        kept = []
        for event in events or []:
            ts = event.get("ts")
            if since is not None and until is not None and ts is not None:
                if not since - WINDOW_PAD_SEC <= float(ts) <= until + WINDOW_PAD_SEC:
                    continue
            kept.append(event)
        if kept:
            out[str(node_id)] = kept
    return out


def load_run(path: Path) -> Run:
    path = Path(path)
    snapshot = path / "sourceprep_snapshot"
    if not snapshot.is_dir():
        raise CompareError(f"{path} has no sourceprep_snapshot folder")
    meta = read_json(path / "capture.json", {})
    window = meta.get("window") or {}
    since, until = window.get("since"), window.get("until")
    concepts_payload = read_json(path / "concepts.json", {})
    concepts = concepts_payload.get("concepts") if isinstance(concepts_payload, dict) else None
    reports: dict[str, str] = {}
    audit_dir = snapshot / "audit"
    if audit_dir.is_dir():
        for report in sorted(audit_dir.glob("*.md")):
            reports[report.name] = report.read_text(errors="replace")
    knowledge = read_json(snapshot / "knowledge_documents.json", [])
    return Run(
        path=path,
        label=str(meta.get("label") or path.name),
        meta=meta,
        summary=read_json(path / "stage_summary.json", []),
        index=RepoIndex.from_nodes(read_jsonl(snapshot / "trace_nodes.jsonl")),
        augmented={
            str(r.get("node_id")): r for r in read_jsonl(snapshot / "trace_augmented.jsonl")
        },
        epistemic={
            str(r.get("node_id")): r for r in read_jsonl(snapshot / "trace_epistemic.jsonl")
        },
        edges={
            (str(r.get("source")), str(r.get("target")), str(r.get("kind")))
            for r in read_jsonl(snapshot / "trace_inferred_edges.jsonl")
        },
        groups=read_jsonl(snapshot / "trace_group_reasoning.jsonl"),
        modules=read_jsonl(snapshot / "trace_modules.jsonl"),
        concepts=[c for c in (concepts or []) if isinstance(c, dict)],
        reports=reports,
        atlas=read_json(snapshot / "atlas.json", {}),
        knowledge_docs=len(knowledge) if isinstance(knowledge, list) else 0,
        timings=stage_timings(snapshot, since, until),
        limit_changes=limit_changes(
            read_json(path / "concurrency_history.json", {}), since, until,
        ),
    )


# ── measures ─────────────────────────────────────────────────────


def stage_mechanics(run: Run) -> dict[str, dict[str, Any]]:
    """Per stage: calls, tokens, largest prompt, cost, models and wall seconds."""
    out: dict[str, dict[str, Any]] = {}
    for row in run.summary:
        stage = str(row.get("stage"))
        acc = out.setdefault(stage, {
            "calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "cached_tokens": 0,
            "reasoning_tokens": 0, "max_prompt_tokens": 0, "cost_usd": 0.0,
            "calls_without_cost": 0, "models": [],
        })
        for key in ("calls", "prompt_tokens", "completion_tokens", "cached_tokens",
                    "reasoning_tokens", "calls_without_cost"):
            acc[key] += int(row.get(key) or 0)
        acc["cost_usd"] += float(row.get("cost_usd") or 0.0)
        acc["max_prompt_tokens"] = max(
            acc["max_prompt_tokens"], int(row.get("max_prompt_tokens") or 0),
        )
        if row.get("model") and row["model"] not in acc["models"]:
            acc["models"].append(row["model"])
    for stage, seconds in run.timings.items():
        out.setdefault(stage, {})["seconds"] = round(seconds, 1)
    return out


def _mean(values: Iterable[float]) -> float | None:
    items = list(values)
    return round(sum(items) / len(items), 1) if items else None


def _pct(part: int, whole: int) -> float | None:
    return round(100.0 * part / whole, 1) if whole else None


def _resolved(index: RepoIndex, refs: Iterable[Any]) -> tuple[int, int]:
    items = [r for r in refs if r]
    return len(items), sum(1 for r in items if index.resolves(r))


def output_measures(run: Run) -> dict[str, Any]:
    """Counts and reference checks on what each stage wrote."""
    index = run.index
    files = len(index.files)
    related_total, related_ok = _resolved(
        index, (ref for r in run.augmented.values() for ref in (r.get("related_files") or [])),
    )
    cross_total, cross_ok = _resolved(
        index,
        (
            (x.get("target") if isinstance(x, dict) else x)
            for r in run.epistemic.values() for x in (r.get("cross_references") or [])
        ),
    )
    blast_total, blast_ok = _resolved(
        index, (ref for g in run.groups for ref in (g.get("blast_radius") or [])),
    )
    anchor_total, anchor_ok = _resolved(
        index, (ref for c in run.concepts for ref in (c.get("anchors") or [])),
    )
    cited_total, cited_ok = _resolved(
        index, (m for text in run.reports.values() for m in CITED_PATH.findall(text)),
    )
    module_files = {f for m in run.modules for f in (m.get("member_files") or [])}
    epistemic = list(run.epistemic.values())
    catalogued_files = sum(1 for node_id in run.augmented if node_id.startswith("file:"))
    passes = Counter(int(r.get("pass_number") or 0) for r in epistemic)
    return {
        "files_in_graph": files,
        "catalogue_rows": len(run.augmented),
        "catalogue_files": catalogued_files,
        "catalogue_file_coverage_pct": _pct(catalogued_files, files),
        "catalogue_summary_chars_mean": _mean(
            len(str(r.get("summary") or "")) for r in run.augmented.values()
        ),
        "catalogue_related_refs": related_total,
        "catalogue_related_resolved_pct": _pct(related_ok, related_total),
        "inferred_edges": len(run.edges),
        "enrichment_files": len(epistemic),
        "enrichment_coverage_pct": _pct(len(epistemic), files),
        "enrichment_summary_chars_mean": _mean(
            len(str(r.get("extended_summary") or "")) for r in epistemic
        ),
        "enrichment_cross_refs": cross_total,
        "enrichment_cross_refs_resolved_pct": _pct(cross_ok, cross_total),
        "enrichment_decisions_per_file": _mean(
            len(r.get("decision_chains") or []) for r in epistemic
        ),
        "enrichment_rows_by_pass_number": ", ".join(
            f"pass {n}: {count}" for n, count in sorted(passes.items())
        ) or None,
        "group_reasoning_rows": len(run.groups),
        "group_insight_chars_mean": _mean(
            len(str(g.get("architectural_insight") or "")) for g in run.groups
        ),
        "group_blast_refs": blast_total,
        "group_blast_resolved_pct": _pct(blast_ok, blast_total),
        "modules": len(run.modules),
        "module_files_covered": len(module_files),
        "module_single_file": sum(
            1 for m in run.modules if len(m.get("member_files") or []) == 1
        ),
        "module_summary_chars_mean": _mean(
            len(str(m.get("summary") or "")) for m in run.modules
        ),
        "concepts": len(run.concepts),
        "concepts_active": sum(1 for c in run.concepts if c.get("status") == "active"),
        "concept_anchors": anchor_total,
        "concept_anchors_resolved_pct": _pct(anchor_ok, anchor_total),
        "audit_reports": len(run.reports),
        "audit_report_chars": sum(len(t) for t in run.reports.values()),
        "audit_cited_paths": cited_total,
        "audit_cited_resolved_pct": _pct(cited_ok, cited_total),
        "atlas_chars": int(run.atlas.get("char_count") or 0),
        "knowledge_documents": run.knowledge_docs,
    }


def _jaccard(a: set[Any], b: set[Any]) -> float | None:
    union = a | b
    return round(len(a & b) / len(union), 3) if union else None


def _co_members(modules: Iterable[dict[str, Any]]) -> set[tuple[str, str]]:
    pairs: set[tuple[str, str]] = set()
    for module in modules:
        members = sorted({str(f) for f in (module.get("member_files") or [])})
        pairs.update(combinations(members, 2))
    return pairs


def _same_value(
    a: dict[str, dict[str, Any]], b: dict[str, dict[str, Any]], key: str,
) -> float | None:
    shared = [n for n in a if n in b]
    if not shared:
        return None
    same = sum(1 for n in shared if a[n].get(key) == b[n].get(key))
    return round(same / len(shared), 3)


def agreement(a: Run, b: Run) -> dict[str, Any]:
    """How far two runs agree. 1.0 is identical, 0.0 is disjoint."""
    shared = [n for n in a.augmented if n in b.augmented]
    related = [
        _jaccard(
            set(a.augmented[n].get("related_files") or []),
            set(b.augmented[n].get("related_files") or []),
        )
        for n in shared
    ]
    return {
        "catalogue_role_same": _same_value(a.augmented, b.augmented, "role"),
        "catalogue_related_files_jaccard_mean": _mean(
            [j for j in related if j is not None]
        ),
        "inferred_edges_jaccard": _jaccard(a.edges, b.edges),
        "enrichment_architecture_layer_same": _same_value(
            a.epistemic, b.epistemic, "architecture_layer",
        ),
        "module_co_membership_jaccard": _jaccard(_co_members(a.modules), _co_members(b.modules)),
        "enrichment_only_in_first": sorted(set(a.epistemic) - set(b.epistemic)),
        "enrichment_only_in_second": sorted(set(b.epistemic) - set(a.epistemic)),
    }


def _file_hashes(run: Run) -> dict[str, str]:
    manifest = read_json(run.path / "sourceprep_snapshot" / "trace_manifest.json", {})
    hashes = manifest.get("file_hashes") if isinstance(manifest, dict) else None
    return {str(k): str(v) for k, v in hashes.items()} if isinstance(hashes, dict) else {}


def input_difference(a: Run, b: Run) -> dict[str, Any] | None:
    """How the files the two runs started from differ, or ``None`` when a capture cannot say.

    The structural stage writes a content hash per file into ``trace_manifest.json`` when a
    run starts. ``project_revision`` in ``capture.json`` is read after the run, so in a
    project edited during a run it lists changes the run never read.
    """
    first, second = _file_hashes(a), _file_hashes(b)
    if not first or not second:
        return None
    shared = first.keys() & second.keys()
    return {
        "files": [len(first), len(second)],
        "same": sum(1 for name in shared if first[name] == second[name]),
        "changed": sorted(name for name in shared if first[name] != second[name]),
        "only_first": sorted(first.keys() - second.keys()),
        "only_second": sorted(second.keys() - first.keys()),
    }


def compare(a: Run, b: Run) -> dict[str, Any]:
    return {
        "runs": [_run_header(a), _run_header(b)],
        "inputs": input_difference(a, b),
        "mechanics": [stage_mechanics(a), stage_mechanics(b)],
        "limit_changes": [a.limit_changes, b.limit_changes],
        "outputs": [output_measures(a), output_measures(b)],
        "agreement": agreement(a, b),
    }


def _run_header(run: Run) -> dict[str, Any]:
    meta = run.meta
    slots = ((meta.get("config") or {}).get("slots")) or {}
    return {
        "label": run.label,
        "note": meta.get("note") or "",
        "project": (meta.get("project") or {}).get("name"),
        "minutes": (meta.get("window") or {}).get("minutes"),
        "llm_calls": meta.get("llm_calls"),
        "code_revision": meta.get("code_revision"),
        "source_revision": meta.get("source_revision"),
        "project_revision": meta.get("project_revision"),
        "slots": {k: (v or {}).get("model") for k, v in slots.items()},
        "stage_results": meta.get("stage_results"),
        "zero_output_stages": meta.get("zero_output_stages"),
        "rate_limit_log_lines": (meta.get("rate_limit_log") or {}).get("count"),
    }


# ── blind pairs ──────────────────────────────────────────────────


def _strip_model(value: Any, names: set[str]) -> Any:
    """Remove model names from text so a reader cannot tell the runs apart."""
    if isinstance(value, str):
        for name in names:
            value = value.replace(name, "[model]")
        return value
    if isinstance(value, list):
        return [_strip_model(v, names) for v in value]
    if isinstance(value, dict):
        return {k: _strip_model(v, names) for k, v in value.items() if k != "model"}
    return value


def blind_pairs(
    a: Run, b: Run, count: int, seed: int, all_reports: bool = False,
) -> tuple[str, dict[str, Any]]:
    """Build the blind reading sheet and its key.

    The sheet holds ``count`` files that both runs enriched, the concepts, and
    the audit summary (every audit report with ``all_reports``).
    """
    rng = random.Random(seed)
    names = {
        str(m) for run in (a, b) for row in run.summary for m in [row.get("model")] if m
    }
    shared = sorted(n for n in a.epistemic if n in b.epistemic)
    picked = sorted(rng.sample(shared, min(count, len(shared))))
    key: dict[str, Any] = {"seed": seed, "first": a.label, "second": b.label, "items": {}}
    lines = [
        "# Blind pairs",
        "",
        "Each item shows two outputs for the same input, labelled X and Y. Which run",
        "produced which is in blind_pairs_key.json. Read the source first, then say",
        "which output is more accurate and more useful, or that they are equal.",
        "",
    ]

    def add(item_id: str, title: str, first: Any, second: Any) -> None:
        flip = rng.random() < 0.5
        key["items"][item_id] = {"X": b.label if flip else a.label,
                                 "Y": a.label if flip else b.label}
        x, y = (second, first) if flip else (first, second)
        lines.extend([f"## {item_id}: {title}", ""])
        for tag, body in (("X", x), ("Y", y)):
            text = body if isinstance(body, str) else json.dumps(body, indent=2, default=str)
            fence = "```json" if not isinstance(body, str) else "```markdown"
            lines.extend([f"### Output {tag}", "", fence, text, "```", ""])

    for number, node_id in enumerate(picked, 1):
        add(
            f"F{number:02d}", node_id.removeprefix("file:"),
            _strip_model({k: a.epistemic[node_id].get(k) for k in BLIND_FILE_FIELDS}, names),
            _strip_model({k: b.epistemic[node_id].get(k) for k in BLIND_FILE_FIELDS}, names),
        )
    add(
        "C01", "concepts",
        _strip_model([{k: c.get(k) for k in BLIND_CONCEPT_FIELDS} for c in a.concepts], names),
        _strip_model([{k: c.get(k) for k in BLIND_CONCEPT_FIELDS} for c in b.concepts], names),
    )
    reports = sorted(
        name for name in set(a.reports) & set(b.reports)
        if all_reports or name in BLIND_REPORTS
    )
    for number, name in enumerate(reports, 1):
        add(
            f"A{number:02d}", f"audit report {name}",
            _strip_model(a.reports[name], names), _strip_model(b.reports[name], names),
        )
    return "\n".join(lines) + "\n", key


# ── report ───────────────────────────────────────────────────────


def _num(value: Any) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:,.1f}" if abs(value) >= 10 else f"{value:g}"
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


def _cost(stage: dict[str, Any]) -> str:
    calls = stage.get("calls") or 0
    if not calls:
        return "n/a"
    if stage.get("calls_without_cost") == calls:
        return "not recorded"
    return f"${stage.get('cost_usd', 0.0):.4f}"


def _ordered_stages(*mechanics: dict[str, dict[str, Any]]) -> list[str]:
    seen = {s for m in mechanics for s, row in m.items() if row.get("calls")}
    ordered = [s for s in STAGE_ORDER if s in seen]
    return ordered + sorted(seen - set(ordered))


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    align = [":---"] + ["---:"] * (len(header) - 1)
    out = ["| " + " | ".join(header) + " |", "| " + " | ".join(align) + " |"]
    out.extend("| " + " | ".join(row) + " |" for row in rows)
    return out


def _limit_lines(changes: dict[str, list[dict[str, Any]]]) -> list[str]:
    if not changes:
        return ["* No limit change recorded in the run window."]
    out = []
    for node_id, events in sorted(changes.items()):
        reasons = Counter(str(e.get("reason")) for e in events)
        lowered = sum(1 for e in events if (e.get("after") or 0) < (e.get("before") or 0))
        limits = [e.get("after") for e in events if e.get("after") is not None]
        out.append(
            f"* `{node_id}`: {len(events)} changes, {lowered} lowered the limit, "
            f"highest limit {max(limits) if limits else 'n/a'}; reasons "
            + ", ".join(f"{r} x{n}" for r, n in reasons.most_common())
        )
    return out


def _code_of(run: dict[str, Any]) -> str:
    """Which code a run was made on, as far as its capture knows."""
    source = run.get("source_revision") or {}
    if source.get("commit"):
        dirty = " with uncommitted changes" if source.get("uncommitted_changes") else ""
        return f"source `{str(source['commit'])[:8]}`{dirty}"
    head = run.get("code_revision")
    if head:
        return f"source not recorded (`{str(head)[:8]}` was HEAD when the capture was written)"
    return "source not recorded"


def _project_state(run: dict[str, Any]) -> str:
    """The project commit a run's capture recorded and what differed from it, or ``""``."""
    revision = run.get("project_revision") or {}
    if not revision.get("commit"):
        return ""
    state = f"`{str(revision['commit'])[:8]}`"
    count = int(revision.get("changed_count") or 0)
    if count:
        names = [str(line)[3:] for line in (revision.get("changed") or [])[:5]]
        more = f" and {count - len(names)} more" if count > len(names) else ""
        state += f" with {count} file{'s' if count != 1 else ''} changed ({', '.join(names)}{more})"
    return state


def _project_states_line(first: dict[str, Any], second: dict[str, Any]) -> str | None:
    """A sentence for the report when the two runs did not read the same project files."""
    states = [_project_state(first), _project_state(second)]
    if all(states):
        same = first["project_revision"] == second["project_revision"]
        return None if same else (
            f"The two runs read different states of the project: {states[0]} and {states[1]}. "
            "Their inputs differ, so their outputs are not like for like."
        )
    which = "Neither capture records" if not any(states) else (
        f"The {'first' if not states[0] else 'second'} capture does not record"
    )
    return f"{which} the state of the project, so the captures do not show whether the two runs read the same files."


def _named(names: list[str], limit: int = 5) -> str:
    shown = ", ".join(names[:limit])
    return f"{shown} and {len(names) - limit} more" if len(names) > limit else shown


def _inputs_line(inputs: dict[str, Any]) -> str:
    """A sentence on whether the two runs started from the same files, by content hash."""
    changed, only_first, only_second = inputs["changed"], inputs["only_first"], inputs["only_second"]
    if not (changed or only_first or only_second):
        count = inputs["files"][0]
        return (
            f"Both runs started from the same {count} file{'s' if count != 1 else ''}: "
            "the content hashes their structural stages recorded match."
        )
    parts = []
    if changed:
        shared = inputs["same"] + len(changed)
        parts.append(
            f"{len(changed)} of the {shared} files in both runs "
            f"{'has' if len(changed) == 1 else 'have'} different content ({_named(changed)})"
        )
    for names, which in ((only_first, "first"), (only_second, "second")):
        if names:
            parts.append(f"{len(names)} {'is' if len(names) == 1 else 'are'} only in the {which} run ({_named(names)})")
    return (
        "The two runs did not start from the same files, by the content hashes their "
        f"structural stages recorded: {'; '.join(parts)}. "
        "Their inputs differ, so their outputs are not like for like."
    )


def render(result: dict[str, Any]) -> str:
    first, second = result["runs"]
    mech_a, mech_b = result["mechanics"]
    out_a, out_b = result["outputs"]
    lines = [f"# Run comparison: {first['label']} and {second['label']}", ""]
    for tag, run in (("First", first), ("Second", second)):
        slots = ", ".join(f"{k.removesuffix('_model')} {v}" for k, v in run["slots"].items())
        lines.append(
            f"{tag} run: `{run['label']}`, project {run['project']}"
            f"{' at ' + _project_state(run) + ' when the capture was written' if _project_state(run) else ''}, "
            f"{_num(run['minutes'])} minutes, {_num(run['llm_calls'])} LLM calls, "
            f"{_code_of(run)}. Slots: {slots or 'not recorded'}."
            + (f" Note: {run['note']}" if run["note"] else "")
        )
        lines.append("")
    inputs = result.get("inputs")
    project_states = _inputs_line(inputs) if inputs else _project_states_line(first, second)
    if project_states:
        lines.extend([project_states, ""])

    stages = _ordered_stages(mech_a, mech_b)
    lines.extend(["## Calls and prompts", ""])
    rows, totals = [], [0] * 6
    for stage in stages:
        a, b = mech_a.get(stage, {}), mech_b.get(stage, {})
        cells = [a.get("calls", 0), b.get("calls", 0), a.get("prompt_tokens", 0),
                 b.get("prompt_tokens", 0), a.get("max_prompt_tokens", 0),
                 b.get("max_prompt_tokens", 0)]
        for i in (0, 1, 2, 3):
            totals[i] += cells[i]
        totals[4], totals[5] = max(totals[4], cells[4]), max(totals[5], cells[5])
        rows.append([stage] + [_num(c) for c in cells])
    rows.append(["all stages"] + [_num(t) for t in totals])
    lines.extend(_table(
        ["Stage", "Calls, first", "Calls, second", "Input tokens, first",
         "Input tokens, second", "Largest prompt, first", "Largest prompt, second"], rows,
    ))
    lines.extend(["", "## Output, time and cost", ""])
    rows = []
    for stage in stages:
        a, b = mech_a.get(stage, {}), mech_b.get(stage, {})
        rows.append([
            stage, _num(a.get("completion_tokens", 0)), _num(b.get("completion_tokens", 0)),
            _num(a.get("reasoning_tokens", 0)), _num(b.get("reasoning_tokens", 0)),
            _num(a.get("cached_tokens", 0)), _num(b.get("cached_tokens", 0)),
            _num(a.get("seconds")), _num(b.get("seconds")), _cost(a), _cost(b),
        ])
    lines.extend(_table(
        ["Stage", "Output tokens, first", "Output tokens, second", "Reasoning, first",
         "Reasoning, second", "Cached input, first", "Cached input, second",
         "Seconds, first", "Seconds, second", "Cost, first", "Cost, second"], rows,
    ))
    lines.extend(["", "Models per stage:", ""])
    for stage in stages:
        a, b = mech_a.get(stage, {}), mech_b.get(stage, {})
        lines.append(
            f"* {stage}: {', '.join(a.get('models') or ['none'])} and "
            f"{', '.join(b.get('models') or ['none'])}"
        )

    lines.extend(["", "## Stage results and rate limits", ""])
    for tag, run, changes in (("First", first, result["limit_changes"][0]),
                              ("Second", second, result["limit_changes"][1])):
        not_done = {
            stage: value
            for group in (run["stage_results"] or {}).values() if isinstance(group, dict)
            for stage, value in group.items() if value not in ("completed", "done", "success")
        }
        lines.append(
            f"{tag} run: stages not completed {json.dumps(not_done) if not_done else 'none'}; "
            f"stages with zero output {run['zero_output_stages'] or 'none'}; "
            f"log lines reporting a rate limit {_num(run['rate_limit_log_lines'])}."
        )
        lines.append("")
        lines.extend(_limit_lines(changes))
        lines.append("")

    lines.extend(["## Outputs", ""])
    lines.extend(_table(
        ["Measure", "First", "Second"],
        [[key, _num(out_a.get(key)), _num(out_b.get(key))] for key in out_a],
    ))
    agree = result["agreement"]
    lines.extend(["", "## Agreement between the runs", "",
                  "1 means identical, 0 means nothing in common.", ""])
    for key, value in agree.items():
        if isinstance(value, list):
            shown = ", ".join(f"`{v}`" for v in value[:20]) or "none"
            more = f" and {len(value) - 20} more" if len(value) > 20 else ""
            lines.append(f"* {key}: {shown}{more}")
        else:
            lines.append(f"* {key}: {_num(value)}")
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("first", type=Path, help="Capture folder of the baseline run")
    parser.add_argument("second", type=Path, help="Capture folder of the run to compare")
    parser.add_argument("--out", type=Path, help="Where to write (default: the second folder)")
    parser.add_argument("--pairs", type=int, default=0, help="Files to put in the blind sheet")
    parser.add_argument("--seed", type=int, default=155, help="Seed for the blind sample")
    parser.add_argument(
        "--all-reports", action="store_true",
        help="Put every audit report in the blind sheet, not only the summary",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        first, second = load_run(args.first), load_run(args.second)
    except CompareError as exc:
        print(f"compare failed: {exc}", file=sys.stderr)
        return 2
    out = args.out or args.second
    out.mkdir(parents=True, exist_ok=True)
    result = compare(first, second)
    (out / "comparison.json").write_text(json.dumps(result, indent=2, default=str) + "\n")
    (out / "comparison.md").write_text(render(result))
    print(f"wrote {out / 'comparison.md'}")
    if args.pairs > 0:
        sheet, key = blind_pairs(first, second, args.pairs, args.seed, args.all_reports)
        (out / "blind_pairs.md").write_text(sheet)
        (out / "blind_pairs_key.json").write_text(json.dumps(key, indent=2) + "\n")
        print(f"wrote {out / 'blind_pairs.md'} ({len(key['items'])} items)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
