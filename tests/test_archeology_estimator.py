"""Estimator: per-cluster tokens, fit check, unknown window refusal (F3)."""
from __future__ import annotations

from prep.core.archeology.estimator import (
    DEFAULT_CHARS_PER_TOKEN, chars_per_token_from_run, estimate_cluster,
    estimate_run, tokens_for_chars,
)

SIZES = {"a.py": 40_000, "b.py": 40_000, "c.py": 400_000, "n.py": 100_000}


def test_tokens_include_safety_margin() -> None:
    assert tokens_for_chars(4_000) == 1_150


def test_cluster_estimate_adds_boundary_and_overhead() -> None:
    ce = estimate_cluster("c1", ["a.py", "b.py"], SIZES, neighbour_files=["n.py"])
    assert ce.source_chars == 80_000
    assert ce.boundary_chars == 20_000          # 20% of the neighbour
    assert ce.prompt_tokens == tokens_for_chars(80_000 + 20_000 + 6_000)
    assert ce.output_tokens >= 4_000


def test_run_refused_while_window_unknown() -> None:
    est = estimate_run({"c1": ["a.py"]}, SIZES, window_tokens=None)
    assert est.fits is False and est.reason == "window_unknown"


def test_run_fits_and_reports_largest_and_totals() -> None:
    est = estimate_run({"c1": ["a.py"], "c2": ["b.py"]}, SIZES, window_tokens=1_000_000)
    assert est.fits is True
    assert est.largest_prompt_tokens == est.clusters[0].prompt_tokens
    assert est.total_input_tokens == sum(c.prompt_tokens for c in est.clusters)
    assert est.oversize == []


def test_oversize_cluster_gets_parts_needed_and_refuses() -> None:
    est = estimate_run({"big": ["c.py"], "small": ["a.py"]}, SIZES, window_tokens=60_000)
    big = next(c for c in est.clusters if c.cluster_id == "big")
    assert est.fits is False and est.oversize == ["big"]
    assert big.parts_needed >= 2


def test_calibration_ratio() -> None:
    assert chars_per_token_from_run(400_000, 100_000) == 4.0
    assert chars_per_token_from_run(0, 0) == DEFAULT_CHARS_PER_TOKEN
