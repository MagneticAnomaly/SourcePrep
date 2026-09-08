"""Deep Codebase Archeology — reverse-engineering pipeline (Plan 2026-09-08).

A separate build path (alongside ``scope_orchestrator.py``) that transforms
raw source and structural call graphs into verified mental models, formal
state machines, wire protocols, and decompiled logic rationales.

Archeology is NOT one of the 15 pipeline stages (addendum A3). It is
triggered only by an explicit authorization endpoint and runs as its own
``BuildType.ARCHEOLOGY`` slot. The 15-stage matrix stays untouched.

Key design rules from the plan addenda:

* **Cluster identity is ``Cluster.cluster_id``** (addendum E3, C5). The
  blueprint jsonl, the checkpoint key, the status payload, and the panel
  all use ``cluster_id`` verbatim. Never derive a second id from the name.
* **Structural clustering is the unit of work** (addendum A5, C5).
  ``build_clusters_structural()`` is the canonical entry point — pure
  edge-weight Louvain, ``seed=42``, no LLM tags. ``build_clusters_leiden()``
  depends on enriched domain tags and must not be the input.
* **Outputs survive both reset scopes** (addendum B3). The four archeology
  files are in ``ARCHEOLOGY_OUTPUTS`` and unioned into ``build_keep_set()``
  for every scope.
"""
from __future__ import annotations

# Output file names — single source of truth for the archeology build path.
# These match the ``ARCHEOLOGY_OUTPUTS`` spec in
# ``services/pipeline/stages.py``.
BLUEPRINTS_FILE = "trace_subsystem_blueprints.jsonl"
PROTOCOLS_FILE = "trace_protocols.jsonl"
REFLEXION_FILE = "reflexion_audit.json"
MANIFEST_FILE = "trace_archeology_manifest.json"

# Default Louvain resolution for structural clustering (addendum D5).
# Lower = larger clusters. The modal exposes this as an advanced control.
DEFAULT_RESOLUTION = 0.8

# Task ids for LLM slot resolution (addendum B2, D1, E2).
# These map to the ``frontier_archeology`` slot via ``TASK_TO_SLOT``.
TASK_SUBSYSTEM = "archeology.subsystem"
TASK_PROTOCOL = "archeology.protocol"
TASK_REDTEAM = "archeology.redteam"
