"""Capture one finished pipeline run of a registered project.

A rebuild overwrites a project's ``.sourceprep/`` folder and its concepts, so a
run has to be saved before the next one starts. This writes everything a later
comparison needs into ``<out>/<label>/``:

* ``sourceprep_snapshot/``: a copy of the project's index folder.
* ``llm_calls.jsonl``: one row per LLM call in the run window, from the
  daemon's audit log (stage, model, prompt, completion, cached and reasoning
  tokens, cost).
* ``stage_summary.json``: those calls grouped by stage and model.
* ``concepts.json``, ``audit_findings.json``: read from the daemon, because
  they are stored outside the index folder.
* ``pipeline_status.json``: group results and the scheduler's slots.
* ``concurrency_history.json``: every change of a slot's concurrency limit the
  daemon remembers, with its reason. The daemon keeps it in memory, so capture
  before restarting it.
* ``capture.json``: label, run window, model slots, endpoint concurrency
  settings (no keys), daemon health and the code revision.

Usage::

    .venv/bin/python -m tools.pipeline_run_capture --project "Labor Ethics" --label savant-large

    # Add the call records to a folder whose snapshot was copied by hand:
    .venv/bin/python -m tools.pipeline_run_capture --project "Labor Ethics" \\
        --label LaborEthics_current-models_2026-12-15 --skip-snapshot

Compare two captures with ``.venv/bin/python -m tools.pipeline_run_compare``.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_URL = "http://127.0.0.1:8400"
# Git-ignored, so captures stay on this machine.
DEFAULT_OUT = Path(__file__).resolve().parents[1] / "tests" / "eval" / "results" / "runs"
GROUPS = ("fast_sync", "deep_enrichment", "finalize")
SLOT_KEYS = ("small_model", "large_model", "code_model", "coordinator_model")
ENDPOINT_FIELDS = (
    "id", "name", "provider", "url", "plan_tier", "cloud_concurrency", "local_concurrency",
)
# Calls are recorded when they return, which can be just after a group's
# finished_at. No second run of the same project can overlap the window.
WINDOW_PAD_SEC = 5.0
# A daemon log line (timestamp, level, logger) that reports a rate limit. Prompt
# text dumped into the same logs has no such prefix, so numbered source lines
# such as "429| ..." do not match.
RATE_LIMIT_LINE = re.compile(
    r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d\s+\w+\s+\[prep\.[\w.]+\]\s"
    r".*(?:\b429\b|rate-limit|rate limit)",
    re.IGNORECASE,
)
RATE_LIMIT_SAMPLES = 20


class CaptureError(RuntimeError):
    """The run cannot be captured as asked."""


def http_json(base_url: str, path: str, timeout: float = 30.0) -> Any:
    """GET ``path`` from the daemon and return the envelope's ``data``."""
    with urllib.request.urlopen(base_url.rstrip("/") + path, timeout=timeout) as resp:
        body = json.load(resp)
    if isinstance(body, dict) and "data" in body:
        return body["data"]
    return body


def resolve_project(projects: Iterable[dict[str, Any]], ref: str) -> dict[str, Any]:
    """Find a project by id, or by name when exactly one project has it."""
    items = list(projects)
    by_id = [p for p in items if p.get("id") == ref]
    if by_id:
        return by_id[0]
    by_name = [p for p in items if str(p.get("name", "")).lower() == ref.lower()]
    if len(by_name) == 1:
        return by_name[0]
    if not by_name:
        raise CaptureError(f"No project with id or name {ref!r}.")
    raise CaptureError(f"{len(by_name)} projects are named {ref!r}; pass the id.")


def run_window(status: dict[str, Any]) -> tuple[float, float]:
    """Return ``(since, until)`` covering the groups of the last run.

    Raises ``CaptureError`` while a group is active or paused, because a
    snapshot taken then mixes two states.
    """
    starts: list[float] = []
    ends: list[float] = []
    for name in GROUPS:
        group = status.get(name)
        if not isinstance(group, dict):
            continue
        if group.get("is_active") or group.get("is_paused") or group.get("is_queued"):
            raise CaptureError(f"Group {name} is {group.get('phase')}; wait for the run to finish.")
        if group.get("started_at"):
            starts.append(float(group["started_at"]))
        if group.get("finished_at"):
            ends.append(float(group["finished_at"]))
    if not starts or not ends:
        raise CaptureError("No finished pipeline group found; pass --since and --until.")
    return min(starts), max(ends)


def read_llm_calls(
    db_path: Path, project_id: str, since: float, until: float,
) -> list[dict[str, Any]]:
    """Read the run's ``llm_api_call`` rows from the audit log, oldest first."""
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        rows = conn.execute(
            "SELECT timestamp, details FROM audit_log "
            "WHERE event_type = 'llm_api_call' AND project_id = ? "
            "AND timestamp >= ? AND timestamp <= ? ORDER BY timestamp",
            (project_id, since, until),
        ).fetchall()
    finally:
        conn.close()
    calls: list[dict[str, Any]] = []
    for ts, raw in rows:
        try:
            details = json.loads(raw) if raw else {}
        except (TypeError, ValueError):
            continue
        if not isinstance(details, dict):
            continue
        calls.append({
            "ts": float(ts),
            "stage": str(details.get("stage") or "unknown"),
            "provider": str(details.get("provider") or ""),
            "model": str(details.get("model") or ""),
            "prompt_tokens": int(details.get("prompt_tokens") or 0),
            "completion_tokens": int(details.get("completion_tokens") or 0),
            "cached_tokens": int(details.get("cached_tokens") or 0),
            "reasoning_tokens": int(details.get("reasoning_tokens") or 0),
            "cost_usd": details.get("cost_usd"),
        })
    return calls


def summarize_calls(calls: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Group calls by stage and model, in order of first call."""
    groups: dict[tuple[str, str], dict[str, Any]] = {}
    for call in calls:
        key = (call["stage"], call["model"])
        row = groups.get(key)
        if row is None:
            row = groups[key] = {
                "stage": call["stage"], "model": call["model"], "calls": 0,
                "prompt_tokens": 0, "completion_tokens": 0, "cached_tokens": 0,
                "reasoning_tokens": 0, "max_prompt_tokens": 0,
                "cost_usd": 0.0, "calls_without_cost": 0,
                "first_ts": call["ts"], "last_ts": call["ts"],
            }
        row["calls"] += 1
        for field in ("prompt_tokens", "completion_tokens", "cached_tokens", "reasoning_tokens"):
            row[field] += call[field]
        row["max_prompt_tokens"] = max(row["max_prompt_tokens"], call["prompt_tokens"])
        if call["cost_usd"] is None:
            row["calls_without_cost"] += 1
        else:
            row["cost_usd"] += float(call["cost_usd"])
        row["first_ts"] = min(row["first_ts"], call["ts"])
        row["last_ts"] = max(row["last_ts"], call["ts"])
    out = sorted(groups.values(), key=lambda r: r["first_ts"])
    for row in out:
        row["span_seconds"] = round(row["last_ts"] - row["first_ts"], 1)
        row["cost_usd"] = round(row["cost_usd"], 6)
    return out


def _log_line_epoch(line: str) -> float | None:
    """Epoch seconds of a log line's leading ``YYYY-MM-DD HH:MM:SS`` stamp.

    The daemon writes these stamps in the machine's local time.
    """
    try:
        return datetime.strptime(line[:19], "%Y-%m-%d %H:%M:%S").timestamp()
    except ValueError:
        return None


def rate_limit_log_lines(
    snapshot_dir: Path, *, since: float | None = None, until: float | None = None,
) -> dict[str, Any]:
    """Count the snapshot's log lines that report a rate limit, with samples.

    The index folder keeps the logs of earlier runs. With ``since`` and
    ``until`` (epoch seconds) only lines stamped inside that window, padded
    by ``WINDOW_PAD_SEC``, are counted.
    """
    count = 0
    samples: list[str] = []
    logs = snapshot_dir / "logs"
    lo = None if since is None or until is None else since - WINDOW_PAD_SEC
    hi = None if since is None or until is None else until + WINDOW_PAD_SEC
    if logs.is_dir():
        for log in sorted(logs.glob("*.log")):
            try:
                with log.open("r", errors="replace") as fh:
                    for line in fh:
                        if RATE_LIMIT_LINE.match(line):
                            if lo is not None and hi is not None:
                                stamp = _log_line_epoch(line)
                                if stamp is None or not (lo <= stamp <= hi):
                                    continue
                            count += 1
                            if len(samples) < RATE_LIMIT_SAMPLES:
                                samples.append(line.strip()[:240])
            except OSError:
                continue
    return {"count": count, "samples": samples}


def index_dir_for(project: dict[str, Any], data_dir: Path) -> Path:
    """Where the project's index lives: embedded in the repo, or in the data dir."""
    if project.get("mode") == "standalone":
        return data_dir / "projects" / str(project["id"])
    return Path(str(project["path"])) / ".sourceprep"


def safe_config(config: dict[str, Any]) -> dict[str, Any]:
    """Model slots and endpoint concurrency settings, without any credential."""
    llm = config.get("llm_config") or {}
    slots = {
        key: {f: (llm.get(key) or {}).get(f) for f in ("endpoint_id", "model", "enabled")}
        for key in SLOT_KEYS
    }
    endpoints = [
        {f: ep.get(f) for f in ENDPOINT_FIELDS}
        for ep in (llm.get("saved_endpoints") or [])
        if isinstance(ep, dict)
    ]
    return {
        "assignment_mode": llm.get("assignment_mode"),
        "slots": slots,
        "endpoints": endpoints,
    }


def git_head(repo_root: Path) -> str | None:
    try:
        out = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
            capture_output=True, text=True, timeout=10, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None


def _git_out(repo_root: Path, *args: str) -> str | None:
    """What a git command printed, or ``None`` when it failed or ``repo_root`` is no repository."""
    try:
        out = subprocess.run(
            ["git", "-C", str(repo_root), *args],
            capture_output=True, text=True, timeout=10, check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout if out.returncode == 0 else None


def source_revision(repo_root: Path, source: str = "src/prep") -> dict[str, Any]:
    """The last commit that changed the daemon's source, and whether the tree differs from it.

    ``HEAD`` moves with every commit to the repository, a website commit by another
    session included. A daemon that is not stale runs this commit's source, plus the
    uncommitted changes when there are any.
    """
    commit = (_git_out(repo_root, "log", "-1", "--format=%H", "--", source) or "").strip()
    status = _git_out(repo_root, "status", "--porcelain", "--", source) if commit else None
    return {"commit": commit or None, "uncommitted_changes": bool((status or "").strip())}


def project_revision(project_root: Path, limit: int = 20) -> dict[str, Any]:
    """The project's commit and the paths that differ from it, read when the capture is written.

    Two runs compare like for like only when they read the same files. The capture is
    written after the run ends, so a change made to the project during the run shows
    here as if the whole run had read it.
    """
    commit = (_git_out(project_root, "rev-parse", "HEAD") or "").strip()
    status = _git_out(project_root, "status", "--porcelain") if commit else None
    changed = sorted((line for line in (status or "").splitlines() if line.strip()), key=lambda line: line[3:])
    return {"commit": commit or None, "changed_count": len(changed), "changed": changed[:limit]}


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, default=str) + "\n")


def _try(fetch: Any, default: Any = None) -> Any:
    try:
        return fetch()
    except Exception as exc:  # a missing optional route must not lose the capture
        return {"error": str(exc)} if default is None else default


def capture(args: argparse.Namespace) -> Path:
    base = args.url
    data_dir = Path(args.data_dir).expanduser()
    project = resolve_project(_as_list(http_json(base, "/projects")), args.project)
    pid = str(project["id"])
    status = http_json(base, f"/projects/{pid}/pipeline/status")

    if args.since is not None and args.until is not None:
        since, until = float(args.since), float(args.until)
    else:
        since, until = run_window(status)

    dest = Path(args.out).expanduser() / args.label
    snapshot = dest / "sourceprep_snapshot"
    if args.skip_snapshot:
        if not snapshot.is_dir():
            raise CaptureError(f"--skip-snapshot needs an existing {snapshot}")
    else:
        if dest.exists():
            raise CaptureError(f"{dest} exists; pick another --label.")
        source = index_dir_for(project, data_dir)
        if not source.is_dir():
            raise CaptureError(f"No index folder at {source}")
        dest.mkdir(parents=True)
        shutil.copytree(source, snapshot, symlinks=True)

    calls = read_llm_calls(
        data_dir / "audit_log.db", pid, since - WINDOW_PAD_SEC, until + WINDOW_PAD_SEC,
    )
    with (dest / "llm_calls.jsonl").open("w") as fh:
        for call in calls:
            fh.write(json.dumps(call) + "\n")
    summary = summarize_calls(calls)
    _write_json(dest / "stage_summary.json", summary)
    _write_json(dest / "pipeline_status.json", status)
    _write_json(dest / "concepts.json", _try(lambda: http_json(base, f"/projects/{pid}/concepts")))
    _write_json(
        dest / "concepts_stats.json",
        _try(lambda: http_json(base, f"/projects/{pid}/concepts/stats")),
    )
    _write_json(
        dest / "audit_findings.json",
        _try(lambda: http_json(base, f"/projects/{pid}/audit/findings")),
    )

    _write_json(
        dest / "concurrency_history.json",
        _try(lambda: http_json(base, "/compute/concurrency/history")),
    )

    config = _try(lambda: http_json(base, "/global/config"), default={})
    meta = {
        "label": args.label,
        "note": args.note,
        "captured_at": time.time(),
        "project": {k: project.get(k) for k in ("id", "name", "path", "mode")},
        "window": {"since": since, "until": until, "minutes": round((until - since) / 60, 1)},
        "llm_calls": len(calls),
        "rate_limit_log": rate_limit_log_lines(snapshot, since=since, until=until),
        "stage_results": {
            name: (status.get(name) or {}).get("stage_results")
            for name in GROUPS if isinstance(status.get(name), dict)
        },
        "zero_output_stages": status.get("zero_output_stages"),
        "config": safe_config(config if isinstance(config, dict) else {}),
        "daemon_health": _try(lambda: _health(base)),
        "code_revision": git_head(Path(__file__).resolve().parents[1]),
        "source_revision": source_revision(Path(__file__).resolve().parents[1]),
        "project_revision": project_revision(Path(str(project.get("path") or ""))),
    }
    _write_json(dest / "capture.json", meta)
    return dest


def _health(base: str) -> Any:
    with urllib.request.urlopen(base.rstrip("/") + "/health", timeout=10) as resp:
        return json.load(resp)


def _as_list(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, dict):
        payload = payload.get("projects", [])
    return [p for p in (payload or []) if isinstance(p, dict)]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--project", required=True, help="Project id or name")
    parser.add_argument("--label", required=True, help="Folder name for this capture")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="Parent folder for captures")
    parser.add_argument("--url", default=DEFAULT_URL, help="Daemon URL")
    parser.add_argument(
        "--data-dir",
        default=os.environ.get("PREP_DATA_DIR", "~/.local/share/sourceprep"),
        help="Daemon data folder (holds audit_log.db)",
    )
    parser.add_argument("--since", type=float, help="Run window start, epoch seconds")
    parser.add_argument("--until", type=float, help="Run window end, epoch seconds")
    parser.add_argument("--note", default="", help="Free text stored in capture.json")
    parser.add_argument(
        "--skip-snapshot", action="store_true",
        help="Write the records into a folder whose sourceprep_snapshot already exists",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        dest = capture(args)
    except CaptureError as exc:
        print(f"capture failed: {exc}", file=sys.stderr)
        return 2
    meta = json.loads((dest / "capture.json").read_text())
    print(f"captured {meta['llm_calls']} LLM calls over {meta['window']['minutes']} min -> {dest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
