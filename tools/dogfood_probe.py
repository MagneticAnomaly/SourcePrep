#!/usr/bin/env python3
"""Run the fixed dogfood probe set against every registered SourcePrep project.

Five probes per project through the daemon API: ambient context, hub files,
symbol locate on the top hub, impact on the top hub, semantic search about
it.  Results are recorded as dogfood_probe audit rows so
tools/dogfood_report.py shows the latest scorecard per project.

Usage:
    .venv/bin/python tools/dogfood_probe.py                     # every project
    .venv/bin/python tools/dogfood_probe.py -p SourcePrep -p Halbert
    .venv/bin/python tools/dogfood_probe.py --no-record         # do not write audit rows
    .venv/bin/python tools/dogfood_probe.py --json

Exit status is 1 when any probe failed.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict

from prep.core.dogfood_probe import (
    DaemonError,
    HttpDaemonClient,
    list_projects,
    probe_project,
    record_scores,
    render_score,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--daemon", default="http://127.0.0.1:8400", help="daemon base URL")
    parser.add_argument(
        "-p", "--project", action="append", default=[], help="project name or id (repeatable)"
    )
    parser.add_argument("--timeout", type=float, default=60.0, help="seconds per request")
    parser.add_argument("--no-record", action="store_true", help="do not write dogfood_probe rows")
    parser.add_argument("--json", action="store_true", help="emit JSON instead of text")
    args = parser.parse_args()

    client = HttpDaemonClient(args.daemon, timeout=args.timeout)
    try:
        projects = list_projects(client)
    except DaemonError as e:
        print(f"cannot list projects from {args.daemon}: {e}", file=sys.stderr)
        return 2

    wanted = set(args.project)
    selected = [
        p for p in projects if not wanted or p.get("id") in wanted or p.get("name") in wanted
    ]
    if not selected:
        print("no matching projects", file=sys.stderr)
        return 2

    scores = []
    for p in selected:
        score = probe_project(client, p["id"], p.get("name") or p["id"][:8])
        scores.append(score)
        if not args.json:
            print(render_score(score), flush=True)
    client.close()

    if not args.no_record:
        record_scores(scores)
    if args.json:
        print(
            json.dumps(
                [
                    {
                        "project_id": s.project_id,
                        "project_name": s.project_name,
                        "passed": s.passed,
                        "failed": s.failed,
                        "skipped": s.skipped,
                        "results": [asdict(r) for r in s.results],
                    }
                    for s in scores
                ],
                indent=2,
            )
        )
    return 1 if any(s.failed for s in scores) else 0


if __name__ == "__main__":
    raise SystemExit(main())
