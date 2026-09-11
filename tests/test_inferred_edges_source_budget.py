"""H4.2 (plan S5) — the source budget follows the model's context window.

MAX_SOURCE_CHARS = 4000 truncated *every* file to its first 4,000 characters
before sending it for edge inference, regardless of how much room the assigned
model had. On a million-token endpoint that threw away almost everything it
could have read, and the edges it could only have found past character 4,000
were simply never inferred.
"""
from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from prep.core.inferred_edges import InferredEdgesAnalyzer


def _analyzer(tmp_path: Path, *, model="m", window=None, cache=None) -> InferredEdgesAnalyzer:
    repo, idx = tmp_path / "repo", tmp_path / "idx"
    repo.mkdir(exist_ok=True)
    idx.mkdir(exist_ok=True)
    llm = MagicMock()
    llm.model, llm.provider = model, "ollama"
    kwargs = {}
    if window is not None:
        kwargs["window_tokens"] = window
    if cache is not None:
        kwargs["_ui_config"] = lambda: {"llm_config": {"model_context_cache": cache}}
    return InferredEdgesAnalyzer(index_dir=idx, repo_root=repo, llm_client=llm,
                                 batch_profile=None, **kwargs)


def test_the_floor_is_the_old_constant(tmp_path):
    """No window known: behave exactly as before."""
    a = _analyzer(tmp_path)
    assert a.max_source_chars == InferredEdgesAnalyzer.MAX_SOURCE_CHARS == 4000


def test_a_large_window_raises_the_cap(tmp_path):
    a = _analyzer(tmp_path, window=1_000_000)
    # 60% of the window, at 4 chars per token
    assert a.max_source_chars == int(1_000_000 * 4 * 0.6)


def test_a_small_window_never_drops_below_the_floor(tmp_path):
    assert _analyzer(tmp_path, window=1_000).max_source_chars == 4000
    assert _analyzer(tmp_path, window=0).max_source_chars == 4000


def test_a_nonsense_window_falls_back_to_the_floor(tmp_path):
    for bad in (-5, None):
        assert _analyzer(tmp_path, window=bad).max_source_chars == 4000


def test_the_window_is_read_from_the_persisted_cache_when_not_passed(tmp_path):
    """model_context_cache is populated when models are listed — no network here."""
    a = _analyzer(tmp_path, model="big-model", cache={"big-model": 200_000})
    assert a.max_source_chars == int(200_000 * 4 * 0.6)


def test_an_unlisted_model_gets_the_floor(tmp_path):
    a = _analyzer(tmp_path, model="not-in-cache", cache={"other": 200_000})
    assert a.max_source_chars == 4000


def test_a_broken_config_read_does_not_break_the_stage(tmp_path):
    repo, idx = tmp_path / "repo", tmp_path / "idx"
    repo.mkdir()
    idx.mkdir()
    llm = MagicMock()
    llm.model, llm.provider = "m", "ollama"

    def boom():
        raise RuntimeError("config unreadable")

    a = InferredEdgesAnalyzer(index_dir=idx, repo_root=repo, llm_client=llm,
                              batch_profile=None, _ui_config=boom)
    assert a.max_source_chars == 4000


def test_both_truncation_sites_use_the_instance_value(tmp_path):
    """The class attribute is the floor; neither prompt path may read it directly."""
    import re
    src = Path(InferredEdgesAnalyzer.__module__.replace(".", "/"))
    text = (Path(__file__).parent.parent / "src" / "prep" / "core" / "inferred_edges.py").read_text()
    # No remaining `self.MAX_SOURCE_CHARS` slicing — that would ignore the window.
    assert "source[:self.MAX_SOURCE_CHARS]" not in text
    assert len(re.findall(r"self\.max_source_chars", text)) >= 3  # init + two sites
    del src
