"""Continuous Prompt Budget & Batch Packing Engine (Phase 155B).

Replaces ad-hoc fixed-item batching, hardcoded 200K/262K clamps, and local
VRAM ceilings with one formula over ``ModelCapabilities``:

    window         = caps.effective_context or caps.context_window
    output_reserve = max(stage_output_tokens, 16_000 if always_reasoning else 0, int(0.05 * window))
    output_reserve = min(max_output, output_reserve)  # when max_output is known
    input_budget   = min(int(0.85 * window), window - output_reserve - 13_000)

And for batched calls:

    max_items = floor(0.8 * max_output / est_output_tokens_per_item)
"""
from __future__ import annotations

import dataclasses
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple, TypeVar

from prep.core.model_capabilities import (
    ModelCapabilities,
    chars_per_token_for_model,
    resolve_caps,
)

T = TypeVar("T")

DEFAULT_UNKNOWN_INPUT_BUDGET = 24_000
SAFETY_BUFFER_TOKENS = 13_000
ALWAYS_REASONING_MIN_OUTPUT = 16_000
MAX_INPUT_WINDOW_FRACTION = 0.85
OUTPUT_WINDOW_FRACTION = 0.05
DEFAULT_CLOUD_BATCH_MAX_OUTPUT = 65_536


@dataclass(frozen=True)
class PromptBudget:
    """Resolved input and output budgets for a single stage call."""

    window_tokens: Optional[int]
    input_budget: int
    output_reserve: int
    max_output: Optional[int]
    is_unknown_window: bool
    chars_per_token: float = 4.0

    @property
    def input_budget_chars(self) -> int:
        return int(self.input_budget * self.chars_per_token)


def compute_prompt_budget(
    caps: ModelCapabilities,
    stage_output_tokens: int,
    *,
    model: str = "",
) -> PromptBudget:
    """Compute continuous ``(input_budget, output_reserve)`` from ``caps``."""
    cpt = chars_per_token_for_model(model or caps.model)
    window = caps.effective_window
    always_floor = ALWAYS_REASONING_MIN_OUTPUT if caps.reasoning.mode == "always" else 0

    if window is None or window <= 0:
        out_res = max(int(stage_output_tokens), always_floor)
        if caps.max_output and caps.max_output > 0:
            out_res = min(caps.max_output, out_res)
        return PromptBudget(
            window_tokens=None,
            input_budget=DEFAULT_UNKNOWN_INPUT_BUDGET,
            output_reserve=max(256, out_res),
            max_output=caps.max_output,
            is_unknown_window=True,
            chars_per_token=cpt,
        )

    out_res = max(
        int(stage_output_tokens),
        always_floor,
        int(OUTPUT_WINDOW_FRACTION * window),
    )
    if caps.max_output and caps.max_output > 0:
        out_res = min(caps.max_output, out_res)

    if window <= 32_768:
        small_buf = min(SAFETY_BUFFER_TOKENS, int(0.15 * window))
        out_res = min(out_res, max(1_024, int(0.35 * window)))
        inp = min(int(MAX_INPUT_WINDOW_FRACTION * window), window - out_res - small_buf)
        inp = max(2_048, min(inp, max(2_048, window - out_res - 512)))
    else:
        inp = min(int(MAX_INPUT_WINDOW_FRACTION * window), window - out_res - SAFETY_BUFFER_TOKENS)
        inp = max(1_024, inp)

    return PromptBudget(
        window_tokens=int(window),
        input_budget=int(inp),
        output_reserve=max(256, int(out_res)),
        max_output=caps.max_output,
        is_unknown_window=False,
        chars_per_token=cpt,
    )


def _client_caps(
    llm_client: Any,
    *,
    window_tokens: Optional[int] = None,
    ui_config: Optional[Mapping[str, Any]] = None,
) -> ModelCapabilities:
    endpoint_id = getattr(llm_client, "endpoint_id", None)
    model = str(getattr(llm_client, "model", "") or "")
    provider = str(getattr(llm_client, "provider", "") or "")
    endpoint_url = str(getattr(llm_client, "endpoint_url", "") or "")
    caps = resolve_caps(
        endpoint_id if isinstance(endpoint_id, str) else None,
        model,
        provider=provider if isinstance(provider, str) else "",
        endpoint_url=endpoint_url if isinstance(endpoint_url, str) else "",
        ui_config=ui_config,
    )
    if window_tokens is not None and window_tokens > 0:
        caps = dataclasses.replace(
            caps,
            context_window=int(window_tokens),
            effective_context=None,
        )
    return caps


def budget_for_client(
    llm_client: Any,
    stage_output_tokens: int,
    *,
    window_tokens: Optional[int] = None,
    ui_config: Optional[Mapping[str, Any]] = None,
) -> PromptBudget:
    """Resolve ``PromptBudget`` for an ``LLMClient`` or mock client."""
    caps = _client_caps(llm_client, window_tokens=window_tokens, ui_config=ui_config)
    return compute_prompt_budget(caps, stage_output_tokens)


def output_bounded_max_items(
    caps: ModelCapabilities,
    est_output_tokens_per_item: int,
    *,
    fallback_items: int = 1,
    hard_cap: Optional[int] = None,
) -> int:
    """Bound items per batched call by ``0.8 * usable_output / per_item_output``.

    When ``caps.reasoning.mode == "always"``, reasoning tokens consume the
    same output allocation before visible JSON begins, so we reserve
    ``ALWAYS_REASONING_MIN_OUTPUT`` (preserving at least 4,096 usable tokens)
    before sizing the batch item count.
    """
    if caps.max_output and caps.max_output > 0 and est_output_tokens_per_item > 0:
        effective_max = float(caps.max_output)
        if caps.reasoning.mode == "always":
            reasoning_reserve = min(ALWAYS_REASONING_MIN_OUTPUT, max(0, caps.max_output - 4_096))
            effective_max = max(1.0, float(caps.max_output - reasoning_reserve))
        n = max(1, math.floor(0.8 * effective_max / est_output_tokens_per_item))
        if hard_cap is not None and hard_cap > 0:
            n = min(n, hard_cap)
        return n
    return max(1, int(fallback_items))


def clamp_batch_num_predict(
    base_num_predict: int,
    caps: ModelCapabilities,
    *,
    per_item_tokens: int = 450,
    item_count: int = 1,
) -> int:
    """Scale ``num_predict`` with batch size while clamping to model ``max_output``.

    Prevents HTTP 400 errors such as ``num_predict = 2048 * 100 + 500 = 205,300``
    while adding ``ALWAYS_REASONING_MIN_OUTPUT`` headroom for always-reasoning models.
    """
    if item_count <= 1:
        desired = int(base_num_predict)
    else:
        desired = max(int(base_num_predict), int(per_item_tokens) * int(item_count) + 500)
    if caps.reasoning.mode == "always":
        desired = desired + ALWAYS_REASONING_MIN_OUTPUT
    return max(512, min(desired, batch_output_ceiling(base_num_predict, caps)))


def batch_output_ceiling(base_num_predict: int, caps: ModelCapabilities) -> int:
    """Largest ``num_predict`` a batched call may ask of this model.

    For a request whose first answer was cut at the estimate
    ``clamp_batch_num_predict`` gives: the second ask is not cut at an estimate again.
    """
    if caps.max_output and caps.max_output > 0:
        return int(caps.max_output)
    if not caps.is_local:
        return DEFAULT_CLOUD_BATCH_MAX_OUTPUT
    return max(32_768, int(base_num_predict))


def pack_batches_by_budget(
    items: Sequence[T],
    item_tokens_fn: Callable[[T], int],
    *,
    input_budget: int,
    fixed_overhead_tokens: int = 1_500,
    max_items: int = 50,
) -> List[List[T]]:
    """Greedily pack items into batches within both token budget and ``max_items``.

    Guarantees forward progress: a single item exceeding ``usable`` forms its
    own 1-item batch cleanly without stalling or looping.
    """
    usable = max(1_024, int(input_budget) - max(0, int(fixed_overhead_tokens)))
    cap = max(1, int(max_items))
    batches: List[List[T]] = []
    current: List[T] = []
    cur_tokens = 0

    for item in items:
        toks = max(1, int(item_tokens_fn(item)))
        if current and (len(current) >= cap or cur_tokens + toks > usable):
            batches.append(current)
            current = []
            cur_tokens = 0
        current.append(item)
        cur_tokens += toks
        if toks >= usable:
            batches.append(current)
            current = []
            cur_tokens = 0

    if current:
        batches.append(current)
    return batches


def allocate_section_budgets(
    input_budget: int,
    sections: Sequence[Tuple[str, float, int]],
    *,
    chars_per_token: float = 4.0,
) -> Dict[str, int]:
    """Allocate character budgets across ordered ``(name, share, floor_chars)`` sections.

    Every section receives at least ``floor_chars``; surplus above total floors is
    distributed proportionally by ``share`` so the total never exceeds
    ``input_budget * chars_per_token`` unless the floors themselves exceed it.
    """
    total_chars = max(0, int(input_budget * chars_per_token))
    floor_sum = sum(max(0, int(floor_c)) for _n, _s, floor_c in sections)
    surplus = max(0, total_chars - floor_sum)
    share_sum = sum(max(0.0, float(s)) for _n, s, _f in sections)
    out: Dict[str, int] = {}
    for name, share, floor_c in sections:
        f_val = max(0, int(floor_c))
        if surplus > 0 and share_sum > 0 and share > 0:
            extra = int(surplus * (float(share) / share_sum))
        else:
            extra = 0
        out[name] = f_val + extra
    return out


def calls_for_corpus(corpus_tokens: int, input_budget: int) -> int:
    """Continuous call count formula: ``ceil(corpus_tokens / input_budget)``."""
    return max(1, math.ceil(max(0, int(corpus_tokens)) / max(1, int(input_budget))))


def match_batch_results_by_id(
    items: Sequence[Mapping[str, Any]],
    parsed_items: Sequence[Any],
    *,
    id_key: str = "id",
    path_key: str = "file_path",
) -> List[Optional[Dict[str, Any]]]:
    """Align parsed batch outputs back to ``items`` by 1-based ID, path, then index.

    Prevents silent metadata cross-contamination when an LLM omits an item from
    the middle of a batch response.
    """
    out: List[Optional[Dict[str, Any]]] = [None] * len(items)
    if not parsed_items:
        return out

    def _extract_path(row: Mapping[str, Any]) -> str:
        for key in (path_key, "file_path", "file", "path"):
            val = row.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
        return ""

    by_id: Dict[int, Dict[str, Any]] = {}
    by_path: Dict[str, Dict[str, Any]] = {}
    for entry in parsed_items:
        if not isinstance(entry, dict):
            continue
        raw_id = entry.get(id_key)
        if isinstance(raw_id, (int, float)) and not isinstance(raw_id, bool):
            by_id.setdefault(int(raw_id), entry)
        elif isinstance(raw_id, str) and raw_id.strip().isdigit():
            by_id.setdefault(int(raw_id.strip()), entry)
        p = _extract_path(entry)
        if p:
            by_path.setdefault(p, entry)

    if by_id:
        for idx, item in enumerate(items):
            if (idx + 1) in by_id:
                out[idx] = by_id[idx + 1]
            else:
                ip = _extract_path(item)
                if ip and ip in by_path:
                    out[idx] = by_path[ip]
        return out

    if by_path:
        for idx, item in enumerate(items):
            ip = _extract_path(item)
            if ip and ip in by_path:
                out[idx] = by_path[ip]
        return out

    for idx in range(min(len(items), len(parsed_items))):
        entry = parsed_items[idx]
        if isinstance(entry, dict):
            out[idx] = entry
    return out
