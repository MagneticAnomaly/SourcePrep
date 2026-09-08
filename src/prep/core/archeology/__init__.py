"""Deep Codebase Archeology — reverse-engineering build path (Plan 2026-09-08).

Not one of the 15 pipeline stages (addendum A3). Triggered only by an
explicit authorization endpoint and run as its own build slot. File names
below are the single source of truth and match ``ARCHEOLOGY_OUTPUTS`` in
``services/pipeline/stages.py``.
"""
from __future__ import annotations

BLUEPRINTS_FILE = "trace_subsystem_blueprints.jsonl"
PROTOCOLS_FILE = "trace_protocols.jsonl"
REFLEXION_FILE = "reflexion_audit.json"
MANIFEST_FILE = "trace_archeology_manifest.json"

DEFAULT_RESOLUTION = 0.8

TASK_SUBSYSTEM = "archeology.subsystem"
TASK_PROTOCOL = "archeology.protocol"
TASK_REDTEAM = "archeology.redteam"
