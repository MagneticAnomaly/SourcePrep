#!/usr/bin/env python3
"""Roll up dogfood feedback across every registered SourcePrep project.

Two sources, both under data_dir() (honours $PREP_DATA_DIR):

  audit_log.db          per-call telemetry written by the MCP server
                        (tool, project, query, empty flag, error, latency)
  prep_observations.db  agent-saved observations with the `dogfood:` prefix

Usage:
    .venv/bin/python tools/dogfood_report.py             # last 7 days, text
    .venv/bin/python tools/dogfood_report.py --days 30
    .venv/bin/python tools/dogfood_report.py --json      # machine-readable
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from prep.core.dogfood_report import build_report, render_text
from prep.core.paths import data_dir


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--days", type=int, default=7, help="window length in days (default 7)")
    parser.add_argument("--json", action="store_true", help="emit JSON instead of text")
    parser.add_argument(
        "--data-dir", type=Path, default=None, help="override the daemon data directory"
    )
    args = parser.parse_args()

    report = build_report(args.data_dir or data_dir(), days=args.days)
    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(render_text(report), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
