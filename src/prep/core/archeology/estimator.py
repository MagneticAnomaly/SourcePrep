"""Pre-flight size and fit estimator (Plan 2026-09-08, task F3). Deterministic.

No tokenizer dependency exists in SourcePrep (addendum D3), so this uses a
chars-per-token heuristic with a safety margin, labelled as an estimate.
The first real run records actual usage, and ``chars_per_token_from_run``
turns that into the ratio for the next run.

The unit of work is the structural cluster (addendum C5). The fit check is
per cluster against the assigned endpoint's window (A7): the run is refused
while the window is unknown (F1).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional

DEFAULT_CHARS_PER_TOKEN = 4.0
SAFETY_MARGIN = 1.15
OUTPUT_RATIO = 0.08          # expected completion tokens as a share of input
MIN_OUTPUT_TOKENS = 4_000
PROMPT_OVERHEAD_CHARS = 6_000  # rendered template without the source bundle
BOUNDARY_RATIO = 0.2         # share of a neighbour's source that is interface surface


def tokens_for_chars(chars: int, chars_per_token: float = DEFAULT_CHARS_PER_TOKEN) -> int:
    return int(math.ceil(chars / chars_per_token * SAFETY_MARGIN))


def chars_per_token_from_run(total_chars: int, total_tokens_in: int) -> float:
    """Calibration ratio from a completed run; falls back to the default."""
    if total_chars <= 0 or total_tokens_in <= 0:
        return DEFAULT_CHARS_PER_TOKEN
    return round(total_chars / total_tokens_in, 3)


@dataclass
class ClusterEstimate:
    cluster_id: str
    file_count: int
    source_chars: int
    boundary_chars: int
    prompt_tokens: int
    output_tokens: int
    parts_needed: int = 1     # >1 means the cluster must be split to fit


@dataclass
class RunEstimate:
    clusters: List[ClusterEstimate] = field(default_factory=list)
    window_tokens: Optional[int] = None
    largest_prompt_tokens: int = 0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    oversize: List[str] = field(default_factory=list)
    fits: bool = False
    reason: str = ""


def estimate_cluster(
    cluster_id: str,
    files: List[str],
    file_sizes: Dict[str, int],
    neighbour_files: Optional[List[str]] = None,
    *,
    chars_per_token: float = DEFAULT_CHARS_PER_TOKEN,
    overhead_chars: int = PROMPT_OVERHEAD_CHARS,
    boundary_ratio: float = BOUNDARY_RATIO,
) -> ClusterEstimate:
    source = sum(file_sizes.get(f, 0) for f in files)
    neighbour_source = sum(file_sizes.get(f, 0) for f in (neighbour_files or []))
    boundary = min(int(neighbour_source * boundary_ratio), source)
    prompt = tokens_for_chars(source + boundary + overhead_chars, chars_per_token)
    output = max(MIN_OUTPUT_TOKENS, int(prompt * OUTPUT_RATIO))
    return ClusterEstimate(cluster_id, len(files), source, boundary, prompt, output)


def estimate_run(
    clusters: Dict[str, List[str]],
    file_sizes: Dict[str, int],
    window_tokens: Optional[int],
    neighbours: Optional[Dict[str, List[str]]] = None,
    *,
    chars_per_token: float = DEFAULT_CHARS_PER_TOKEN,
) -> RunEstimate:
    """Estimate every cluster and decide whether the run fits the window.

    ``clusters`` maps cluster_id -> member file paths (``Cluster.cluster_id``
    and ``member_node_ids`` reduced to paths). ``neighbours`` maps
    cluster_id -> file paths of adjacent clusters (boundary surface).
    """
    est = RunEstimate(window_tokens=window_tokens)
    for cid in sorted(clusters):
        ce = estimate_cluster(
            cid, clusters[cid], file_sizes,
            (neighbours or {}).get(cid), chars_per_token=chars_per_token,
        )
        if window_tokens:
            budget = window_tokens - ce.output_tokens
            if budget <= 0:
                ce.parts_needed = 0
            elif ce.prompt_tokens > budget:
                ce.parts_needed = int(math.ceil(ce.prompt_tokens / budget))
            if ce.parts_needed != 1:
                est.oversize.append(cid)
        est.clusters.append(ce)
        est.largest_prompt_tokens = max(est.largest_prompt_tokens, ce.prompt_tokens)
        est.total_input_tokens += ce.prompt_tokens
        est.total_output_tokens += ce.output_tokens
    if not window_tokens:
        est.fits, est.reason = False, "window_unknown"
    elif est.oversize:
        est.fits, est.reason = False, f"{len(est.oversize)} cluster(s) exceed the window; split first"
    else:
        est.fits, est.reason = True, "ok"
    return est
