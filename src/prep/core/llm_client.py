"""
LLM Client for Prep.

Universal multi-provider LLM client and response parsing utilities.
Extracted from augmenter.py (Refactor 2, GAP-1) to eliminate false
dependency chains — every LLM-consuming module was forced to import
from augmenter.py just to access the client.

Providers: ollama, openai, openai-compatible, anthropic, google.
"""
from __future__ import annotations

import json
import contextlib
import logging
import re
import time
from collections import Counter, deque
from typing import Any, Callable, Dict, Iterator, List, Mapping, Optional, Tuple

logger = logging.getLogger(__name__)


# ── Cloud rate-limit detection ────────────────────────────────────────

class CloudRateLimitError(Exception):
    """Raised when a cloud LLM endpoint returns HTTP 429 (rate limit exceeded).

    The pipeline orchestrator catches this to gracefully pause the pipeline
    instead of failing the entire run.  The user can resume later or switch
    to a local model.

    Attributes:
        retry_after: Seconds to wait before retrying (from Retry-After header), or None.
        model: The model tag that was rate-limited.
        endpoint: The endpoint URL.
    """

    def __init__(self, message: str, *, retry_after: Optional[int] = None,
                 model: str = "", endpoint: str = ""):
        super().__init__(message)
        self.retry_after = retry_after
        self.model = model
        self.endpoint = endpoint


def _is_cloud_model(model: str) -> bool:
    """Return True if the model tag indicates a cloud-hosted model."""
    return ":cloud" in model.lower()


def _is_cloud_endpoint(llm: "LLMClient") -> bool:
    """Return True if the LLMClient targets a cloud-hosted endpoint.

    Either the model tag says so (``kimi-k2.5:cloud``, a cloud model
    proxied through Ollama) or the endpoint's provider profile is an
    adaptive cloud one: OpenAI, Anthropic, Google, or any public
    OpenAI-compatible host.  Used by swarm callers to set shorter
    timeouts for sequential cloud processing.
    """
    if _is_cloud_model(str(llm.model)):
        return True
    provider = getattr(llm, "provider", None)
    url = getattr(llm, "endpoint_url", None)
    if not isinstance(provider, str):
        return False
    try:
        from prep.services.pipeline.provider_profile import resolve_provider_profile
        profile = resolve_provider_profile(
            {"provider": provider, "url": url if isinstance(url, str) else ""},
        )
    except Exception:  # pragma: no cover — import guard
        return False
    return profile.capacity_model == "adaptive"


class LLMRequestAborted(RuntimeError):
    """An LLM call gave up while waiting, because its caller asked it to.

    Raised from a wait at the request gate or between retries when the
    client's ``abort_check`` reports that the pipeline was cancelled or
    soft-held. Nothing was sent after the abort was seen.
    """


class RequestGateTimeoutError(RuntimeError):
    """Raised when a strict adaptive request gate wait cannot be satisfied
    within its caller bound or because the compute node was removed."""


class LLMOutputTruncatedError(RuntimeError):
    """Raised when a response hit the output/length ceiling with empty content."""

    def __init__(
        self,
        message: str,
        *,
        finish_reason: str = "length",
        output_reserve: int = 0,
        completion_tokens: int = 0,
        reasoning_tokens: int = 0,
        model: str = "",
        provider: str = "",
    ) -> None:
        super().__init__(message)
        self.finish_reason = finish_reason
        self.output_reserve = output_reserve
        self.completion_tokens = completion_tokens
        self.reasoning_tokens = reasoning_tokens
        self.model = model
        self.provider = provider


_LOW_EFFORT_SLOTS = ("small", "code")
_HIGH_EFFORT_SLOTS = ("large", "coordinator", "frontier_archeology", "frontier_archeology_coordinator")


def _reasoning_effort_for(
    caps: Any,
    *,
    think: bool | None,
    slot: str | None,
    explicit: str | None,
) -> str | None:
    """The reasoning effort to request for one call, or None for the provider's default.

    An explicit effort wins. Otherwise ``think`` decides, then the model slot: the small
    and code slots ask for low effort, the large, coordinator and frontier slots for high.
    ``think=False`` asks for "none"; for a model that cannot stop reasoning the clamp
    turns that into the lowest effort it supports. The result is never below the model's
    ``min_effort``.
    """
    from prep.core.model_capabilities import clamp_reasoning_effort, raise_to_min_effort

    floor = getattr(caps.reasoning, "min_effort", None)

    desired = explicit.strip().lower() if explicit else None
    supported = caps.reasoning.supported_efforts
    if desired is None and caps.reasoning.mode in ("always", "optional") and supported:
        if think is False:
            desired = "none"
        elif think is True:
            desired = "high"
        elif slot in _LOW_EFFORT_SLOTS:
            desired = "low"
        elif slot in _HIGH_EFFORT_SLOTS:
            desired = "high"
    if not desired:
        return None
    if supported:
        return raise_to_min_effort(clamp_reasoning_effort(desired, supported), floor)
    if explicit and desired != "none":
        return raise_to_min_effort(desired, floor)
    return None


def _normalize_openai_v1_base(endpoint_url: str) -> str:
    """Ensure ``endpoint_url`` ends with ``/v1`` without duplicating ``/v1/v1``."""
    base = (endpoint_url or "").strip().rstrip("/")
    if not base:
        return base
    if re.search(r"/v1(?:/|$)", base):
        return base
    return f"{base}/v1"


@contextlib.contextmanager
def thread_abort_scope(llm: Any, check: Callable[[], bool]) -> Iterator[None]:
    """Give the calls this thread makes on ``llm`` an extra reason to abort.

    A fan-out that gives up on its stragglers (a total timeout) uses this
    so a worker still waiting at the request gate stops there instead of
    sending a request whose answer nobody will read. Scoped to the calling
    thread: other threads, and later stages sharing the client, are not
    affected. A no-op for anything that is not an ``LLMClient``.
    """
    local = getattr(llm, "_thread_local", None)
    if not isinstance(llm, LLMClient) or local is None:
        yield
        return
    previous = getattr(local, "abort_check", None)
    local.abort_check = check
    try:
        yield
    finally:
        local.abort_check = previous


class _GateLease:
    """The request-gate lease one ``generate()`` call holds on one thread.

    ``token`` is replaced when a retry gives the lease up for its wait and
    takes a new one; it is None while no lease is held.
    """

    __slots__ = ("node_id", "token", "strict", "estimated_input_tokens", "model")

    def __init__(
        self,
        node_id: str,
        token: Any,
        strict: bool,
        estimated_input_tokens: int = 0,
        model: Optional[str] = None,
    ) -> None:
        self.node_id = node_id
        self.token = token
        self.strict = strict
        self.estimated_input_tokens = estimated_input_tokens
        self.model = model


# ── Output safety guards ──────────────────────────────────────────────

# A streamed answer is left once it holds this many whitespace characters in a row.
# A model writing JSON may put any amount of whitespace between two tokens, and one that
# starts doing so goes on to its output token limit. The deepest indentation in an answer
# this pipeline asks for is tens of characters.
STREAM_WHITESPACE_RUN_LIMIT = 1_000

# How a response says its answer stopped before the model was done: the output token limit
# as OpenAI-compatible servers, Anthropic and Gemini name it, and the client's own stop on
# a run of whitespace.
# "max_chars" and "repetition" are the client's own: the output monitor ended the answer.
_CUT_FINISH_REASONS = frozenset({
    "length", "max_tokens", "MAX_TOKENS", "whitespace_run", "max_chars", "repetition",
})


def _connection_was_dropped(exc: BaseException) -> bool:
    """True when ``exc`` says an open connection was closed under a request.

    That is what a request sent on a kept-alive connection gets when the server closed
    the connection while it sat idle. Failing to open a connection (a refused connect, a
    name that does not resolve) is not this.
    """
    import http.client

    seen: set[int] = set()
    stack: list[Any] = [exc]
    while stack:
        item = stack.pop()
        if not isinstance(item, BaseException) or id(item) in seen:
            continue
        seen.add(id(item))
        if isinstance(item, (http.client.RemoteDisconnected, ConnectionResetError, BrokenPipeError)):
            return True
        stack.extend(item.args)
        stack.extend((item.__cause__, item.__context__, getattr(item, "reason", None)))
    return False


def answer_was_cut(meta: Mapping[str, Any]) -> bool:
    """True when ``LLMClient.last_response_meta`` describes an answer that was cut short."""
    return str(meta.get("finish_reason") or "") in _CUT_FINISH_REASONS


def _log_answer_cut_at_limit(model: str, limit: int, output_tokens: int, reasoning_tokens: int, text: str) -> None:
    """Say that an answer with text stopped at the output token limit.

    The trailing whitespace count tells a run of whitespace from an answer that was only
    longer than the limit.
    """
    logger.warning(
        "Answer from %s was cut at the output limit of %d tokens (%d output tokens, %d of them "
        "reasoning; %d characters of answer, the last %d of them whitespace)",
        model, limit, output_tokens, reasoning_tokens, len(text), len(text) - len(text.rstrip()),
    )


class OutputMonitor:
    """Monitors streaming LLM output for degenerate patterns.

    Designed to catch repetition loops (e.g., a model repeating the same
    8-line block 73 times) and runaway output length.  Integrated into
    the streaming response loop in :meth:`LLMClient.generate`.
    """

    def __init__(self, max_chars: int = 0):
        self.max_chars = max_chars  # 0 = unlimited
        self.buffer = ""
        # Why feed() said to stop: "max_chars" or "repetition". Empty while it has not.
        self.stopped_for = ""
        self._check_interval = 500  # chars between repetition checks
        self._last_check_len = 0

    def feed(self, chunk: str) -> tuple:
        """Feed a new chunk of streamed output.

        Returns:
            (should_abort: bool, reason: str)
        """
        self.buffer += chunk
        buf_len = len(self.buffer)

        # Guard 1: Absolute length limit
        if self.max_chars and buf_len > self.max_chars:
            self.stopped_for = "max_chars"
            return True, f"Output exceeded max_chars ({self.max_chars})"

        # Guard 2: Repetition detection (check every _check_interval chars)
        if buf_len - self._last_check_len >= self._check_interval:
            self._last_check_len = buf_len
            abort, reason = self._check_repetition()
            if abort:
                self.stopped_for = "repetition"
                return True, reason

        return False, ""

    def _check_repetition(self) -> tuple:
        """Detect repetition loops in accumulated output."""
        lines = [l.strip() for l in self.buffer.split("\n") if len(l.strip()) > 40]
        if len(lines) < 12:
            return False, ""
        counts = Counter(lines)
        top_line, top_count = counts.most_common(1)[0]
        # If any single line appears > 4 times AND makes up > 25% of
        # substantial lines, it's almost certainly a loop.
        if top_count > 4 and top_count / len(lines) > 0.25:
            return True, f"Repetition loop detected ({top_count} repeats)"
        return False, ""

    def truncate_to_good_content(self) -> str:
        """If a loop was detected, return the content before the first repeat."""
        lines = self.buffer.split("\n")
        seen = {}
        for i, line in enumerate(lines):
            stripped = line.strip()
            if len(stripped) > 40:
                if stripped in seen:
                    # Return everything up to the line before this repeat
                    return "\n".join(lines[:i]).rstrip()
                seen[stripped] = i
        return self.buffer


# Default max_chars limits per Prep task type.  Used by the pipeline
# to cap output length and prevent runaway generation.
TASK_MAX_CHARS = {
    "atlas_small": 15_000,
    "atlas_large": 80_000,
    "audit": 15_000,
    "group_reasoning": 8_000,
    "augmentation": 2_000,
    # One file's enrichment answer. deepseek-v4-pro's answers for Labor Ethics stop near
    # 9,400 characters only because 2,048 output tokens end there; the SubQ model's answer
    # for one long document passes 12,000. The enricher asks again with twice this cap.
    "epistemic": 12_000,
}


def batched_max_chars(task: str, batch_size: int) -> int:
    """Compute max_chars for a batched LLM response.

    The base TASK_MAX_CHARS values are per-item limits.  Batched responses
    contain N items in a JSON array, so the output scales roughly linearly.
    We add a fixed overhead for the JSON wrapper and some headroom.

    Returns 0 (unlimited) if the base task has no limit.
    """
    base = TASK_MAX_CHARS.get(task, 0)
    if base == 0 or batch_size <= 1:
        return base
    return base * batch_size + 500  # +500 for JSON wrapper overhead


def _parse_confidence(raw: Any, default: float = 0.5) -> float:
    """Safely parse a confidence value from LLM output.

    Handles common LLM quirks like returning ``": 0.85"`` or ``"~0.9"``
    instead of a bare number.
    """
    if isinstance(raw, (int, float)):
        return max(0.0, min(1.0, float(raw)))
    if not isinstance(raw, str):
        return default
    # Strip leading non-numeric characters (colon, tilde, spaces, etc.)
    s = raw.strip()
    # Remove common prefixes: ": ", "~ ", "≈ ", etc.
    while s and s[0] not in '0123456789.-':
        s = s[1:]
    s = s.strip()
    if not s:
        return default
    try:
        return max(0.0, min(1.0, float(s)))
    except (ValueError, TypeError):
        return default


def _get_llm_concurrency(stage: str = "fast") -> int:
    """Return the fan-out concurrency for an LLM stage.

    Phase 82 completion (2026-04-20): the budget is sourced from the AIMD
    scheduler's discovered ``dynamic_capacity`` across non-embedding slots,
    then clamped to the shared LLM thread pool's ``max_workers``. This
    matches ``get_batch_concurrency`` and keeps every LLM fan-out path
    (augmenter, inferred_edges, epistemic, catalogue, group_reasoning,
    atlas, audit, cluster non-batched, deepening, etc.) converging on a
    single scheduler-driven budget.

    The stored ``pipeline_config.llm_concurrency_{fast,code,deep}`` values
    are honored as an explicit *upper* cap — users who set them to limit
    VRAM pressure still get that cap. Unset / default-1 no longer caps the
    budget; AIMD's discovery drives it.

    Returns:
        int in ``[1, llm_pool.max_workers]``.

    Args:
        stage: "fast" / "code" / "deep" — selects which per-stage override
            applies as an upper cap.
    """
    try:
        from prep.services.pipeline.scheduler import pipeline_scheduler
        from prep.services.pipeline.thread_pool import llm_pool

        # AIMD-discovered budget across non-embedding scheduler slots.
        # Stages run against a single provider at a time, so the budget
        # the stage will actually see is the max across currently-active
        # LLM slots (typically one). The helper takes the scheduler's
        # RLock so concurrent configure_node calls don't race us.
        scheduler_budget = pipeline_scheduler.max_llm_budget()

        # Honor explicit per-stage caps when set above the default of 1.
        # A stored "1" is almost always the legacy/mock default (Phase 82
        # predated this mechanism), not a deliberate VRAM cap — ignore it
        # so AIMD can float the budget up.
        explicit_cap = llm_pool.max_workers
        try:
            from prep.services.settings_store import settings
            config = settings.get("pipeline_config") or {}
            if stage == "deep":
                key = "llm_concurrency_deep"
            elif stage == "code":
                key = "llm_concurrency_code"
            else:
                key = "llm_concurrency_fast"
            value = config.get(key)
            if not value and stage == "code":
                value = config.get("llm_concurrency_fast")
            if not value:
                value = config.get("llm_concurrency")
            if value and int(value) > 1:
                explicit_cap = int(value)
        except Exception:
            pass

        return max(1, min(llm_pool.max_workers, explicit_cap, scheduler_budget))
    except Exception:
        return 1


def _strip_think_tags(text: str) -> str:
    """Strip LLM thinking tokens from all model families.

    Handles:
    - Qwen3/3.5: <think>reasoning...</think>
    - DeepSeek-R1: <think>reasoning...</think>
    - Unclosed <think> tags (model output truncated mid-thought)
    - Nested or repeated think blocks
    - <output> wrapper tags some models add around the answer
    """
    # Strip closed <think>...</think> blocks (greedy within each block)
    text = re.sub(r'<think>.*?</think>\s*', '', text, flags=re.DOTALL)
    # Strip unclosed <think> (model started thinking but output was truncated)
    text = re.sub(r'<think>.*', '', text, flags=re.DOTALL)
    # Strip <output>...</output> wrapper some models add
    text = re.sub(r'</?output>\s*', '', text, flags=re.DOTALL)
    return text.strip()


def _repair_truncated_json(fragment: str) -> Optional[Dict[str, Any]]:
    """Try to recover a dict from a truncated JSON fragment.

    Strategy: progressively strip trailing incomplete content and try
    closing the string / object.  Handles truncation mid-key, mid-value,
    and mid-array (e.g. related_files list cut off).
    """
    # Strategy 1: try closing with various suffixes (handles mid-string/array truncation)
    for suffix in ('"]}', '"] }', ']}', '}', '"}', '" }', '"}}', '0}', 'null}'):
        try:
            return json.loads(fragment + suffix)
        except json.JSONDecodeError:
            continue

    # Strategy 2: progressively strip back to comma boundaries and try closing.
    # Try multiple commas from end→start because the last comma may be inside
    # a string value or array element, not a top-level object separator.
    pos = len(fragment)
    attempts = 0
    while attempts < 30:
        pos = fragment.rfind(",", 0, pos)
        if pos <= 0:
            break
        truncated = fragment[:pos]
        for suffix in ("}", '"]}', ']}', '"}'):
            try:
                return json.loads(truncated + suffix)
            except json.JSONDecodeError:
                continue
        attempts += 1

    return None


def _provider_error_code(response: Any) -> str:
    """The provider's own code for an error response, such as ``rate_limit_exceeded``."""
    try:
        body = json.loads(getattr(response, "text", "") or "")
    except (TypeError, ValueError):
        return ""
    error = body.get("error") if isinstance(body, dict) else None
    if not isinstance(error, dict):
        return ""
    return str(error.get("code") or error.get("type") or "")


def _event_stream_text(raw_line: bytes) -> str:
    """One line of an event stream as text.

    An event stream is UTF-8 by its specification. ``requests`` reads one whose header names no
    charset as ISO-8859-1, which garbles every non-ASCII character. Callers split the body into
    lines as bytes and decode after: ``str.splitlines()`` also breaks at U+0085, U+2028 and
    U+2029, which JSON allows inside a string, and a chunk cut there no longer parses.
    """
    return raw_line.decode("utf-8", errors="replace")


def _closing_ollama_line(lines: list[str]) -> dict[str, Any]:
    """The ``done`` line of an Ollama NDJSON body, which carries the token counts; {} if absent."""
    for raw in reversed(lines):
        if not raw.strip():
            continue
        try:
            chunk = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(chunk, dict) and chunk.get("done"):
            return chunk
    return {}


def _close_truncated_json(fragment: str) -> dict[str, Any] | None:
    """Close a JSON object that was cut part way through, keeping its complete members.

    Walks the fragment once, tracking strings and open brackets, and notes each comma
    that separates two members. Three closings are tried, the one that keeps most first:

    1. The fragment as it stands, when it ends outside a string (only the closing
       brackets are missing).
    2. A string value of the outer object that was still being written, kept as far as
       it got. A half-written string inside a nested entry is not kept.
    3. The fragment up to its last separating comma. Cutting there and closing the
       brackets open at that point gives valid JSON, so an entry that was not finished
       is dropped and every earlier one stays.
    """
    stack: list[str] = []
    cuts: deque[tuple[int, str]] = deque(maxlen=40)
    in_string = False
    escape = False
    for pos, ch in enumerate(fragment):
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            stack.append("}")
        elif ch == "[":
            stack.append("]")
        elif ch in "}]":
            if stack:
                stack.pop()
        elif ch == "," and stack:
            cuts.append((pos, "".join(reversed(stack))))
    closers_at_end = "".join(reversed(stack))
    candidates: list[str] = []
    if not in_string:
        candidates.append(fragment + closers_at_end)
    elif len(stack) == 1 and not escape:
        candidates.append(fragment + '"' + closers_at_end)
    candidates.extend(fragment[:pos] + closers for pos, closers in reversed(cuts))
    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        return parsed if isinstance(parsed, dict) else None
    return None


def _is_unclosed_json(fragment: str) -> bool:
    """True when the bracket that opens ``fragment`` is never closed."""
    depth = 0
    in_string = False
    escape = False
    for ch in fragment:
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch in "{[":
            depth += 1
        elif ch in "}]":
            depth -= 1
            if depth <= 0:
                return False
    return depth > 0 or in_string


def _parse_json_response(text: str) -> Optional[Dict[str, Any]]:
    """Best-effort JSON extraction from LLM response.

    Handles think tags, markdown code fences, truncated JSON,
    thinking-model preambles (kimi-k2.5, DeepSeek-R1), and various
    model output quirks.

    Strategy (most specific → most aggressive):
    1. Strip XML think tags
    2. Direct parse
    3. Markdown code block extraction
    4. First { ... last } substring
    5. Backward brace-matching (for thinking models with { in preamble)
    6. Truncated JSON repair
    """
    # Step 0: Strip think tags BEFORE any parsing attempts
    text = _strip_think_tags(text)
    text = text.strip()
    if not text:
        return None
    # Try direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # Try extracting JSON from markdown code block
    if "```" in text:
        for block in text.split("```"):
            block = block.strip()
            if block.startswith("json"):
                block = block[4:].strip()
            try:
                return json.loads(block)
            except json.JSONDecodeError:
                continue
    # Try finding first { ... last }
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            pass

    # An answer that opens with an object and never closes it was cut off, by an output
    # cap or the token limit. Backward brace-matching below would return its last complete
    # nested object, which has none of the answer's fields, so close the outer object first.
    if start >= 0 and text[:start].strip().lower() in ("", "```", "```json") and _is_unclosed_json(text[start:]):
        closed = _close_truncated_json(text[start:]) or _repair_truncated_json(text[start:])
        if closed is not None:
            return closed

    # Step 5: Backward brace-matching — for thinking models (kimi-k2.5)
    # that emit natural language containing { before the actual JSON.
    # Walk backward from the last } to find the matching { via depth counting.
    if end >= 0:
        depth = 0
        in_string = False
        escape = False
        for i in range(end, -1, -1):
            ch = text[i]
            if escape:
                escape = False
                continue
            if ch == '\\':
                escape = True
                continue
            if ch == '"' and not escape:
                in_string = not in_string
                continue
            if in_string:
                continue
            if ch == '}':
                depth += 1
            elif ch == '{':
                depth -= 1
                if depth == 0:
                    candidate = text[i : end + 1]
                    try:
                        return json.loads(candidate)
                    except json.JSONDecodeError:
                        # This { wasn't the right one, keep scanning backward
                        depth = 1  # Reset to look for next outer {
                        continue

    # Step 6: Truncated JSON repair
    if start >= 0:
        fragment = text[start:]
        repaired = _repair_truncated_json(fragment)
        if repaired is not None:
            return repaired
    return None


# Phase 82 follow-up: per-request AIMD gate timeout.  If the scheduler
# can't issue us a slot within this window, we proceed uncapped — a
# blocked pipeline is worse than briefly exceeding current_limit.  AIMD
# will catch real overload via 429/5xx signals.
_REQUEST_GATE_TIMEOUT_S = 120.0
# Non-pipeline callers (chat/agent calls with no abort_check) still obey the
# strict adaptive gate, bounded by this wait before raising
# RequestGateTimeoutError instead of proceeding uncapped.
_STRICT_CALLER_TIMEOUT_S = 180.0


class LLMClient:
    """
    Minimal LLM client for augmentation calls.
    Supports: ollama, openai, openai-compatible, anthropic, google.
    """

    # Ollama cloud queues requests beyond the concurrency limit (Free=1,
    # Pro=3, Max=10).  429 means the queue is full — a short wait for the
    # current request to finish is usually enough.  Two retries covers
    # both paid (queue drains fast) and free (queue drains slower) tiers.
    _MAX_429_RETRIES = 2

    def __init__(
        self,
        endpoint_url: str,
        model: str,
        provider: str = "ollama",
        api_key: Optional[str] = None,
        timeout: float = 60.0,
        always_on: bool = False,
        debug_mode: bool = False,
        endpoint_id: Optional[str] = None,
        require_local_models: bool = False,
    ):
        self.endpoint_url = endpoint_url.rstrip("/")
        self.model = model
        self.provider = provider
        self.api_key = api_key
        self.timeout = timeout
        self.always_on = always_on
        self.debug_mode = debug_mode
        # Locality gate for host-scope projects: when True, generate() refuses
        # any target whose on-machine execution cannot be proven, before the
        # prompt is built or sent.  See prep.core.model_locality.
        self.require_local_models = require_local_models
        # Phase 119+ correctness fix: endpoint_id ties this client to its
        # specific scheduler slot (cloud:{endpoint_id} or local:{endpoint_id})
        # so AIMD gating, telemetry, and capacity discovery all converge on
        # the right node — particularly critical for openai-compatible
        # endpoints (OpenRouter, Together, Groq, Fireworks) where a single
        # provider name spans both cloud and local URLs.  Without this,
        # _resolve_scheduler_node_id falls back to first-prefix-match and
        # routes calls to whichever cloud/local slot was registered first
        # (typically the Ollama default), masking the real endpoint's
        # AIMD state and saturating the wrong gate.
        self.endpoint_id = endpoint_id
        # Optional ``() -> bool`` a pipeline stage sets on its client: True
        # once the run was cancelled or this (project, endpoint) was
        # soft-held. Consulted wherever a call waits rather than works: at
        # the request gate of an adaptive endpoint and between retries.
        self.abort_check: Callable[[], bool] | None = None

        # F-59: thread-local Sessions for concurrent swarm workers.
        #
        # The original global Session approach deadlocked because:
        # 1. pool_maxsize=10 (default) with 10 workers + 1 zombie = 11 requests
        # 2. Even with pool_maxsize=20 + pool_block=False, the shared Session
        #    exhibited blocking under concurrent use
        #
        # Fix: use thread-local Sessions. Each worker thread gets its own
        # Session (and its own connection pool) via threading.local().
        # No contention possible since each thread owns its connection.
        import threading as _threading
        self._thread_local = _threading.local()

    @property
    def _session(self):
        """Thread-local requests.Session — each thread gets its own."""
        import requests as _requests
        s = getattr(self._thread_local, 'session', None)
        if s is None:
            s = _requests.Session()
            self._thread_local.session = s
        return s


    @property
    def last_response_meta(self) -> Dict[str, Any]:
        """Metadata captured from the most recent ``generate()`` call on this thread."""
        meta = getattr(self._thread_local, "last_response_meta", None)
        return dict(meta) if isinstance(meta, dict) else {}

    def _record_telemetry(
        self,
        prompt_tokens: int,
        completion_tokens: int,
        total_tokens: int,
        *,
        cached_tokens: int = 0,
        reasoning_tokens: int = 0,
    ) -> Optional[float]:
        """Record token usage + cost if a telemetry context is active."""
        cost_usd: Optional[float] = None
        try:
            from prep.core.cost_estimation import estimate_cost_detailed
            est = estimate_cost_detailed(
                prompt_tokens,
                completion_tokens,
                cached_tokens=cached_tokens,
                reasoning_tokens=reasoning_tokens,
                model=self.model,
                provider=self.provider,
                endpoint_id=self.endpoint_id,
                endpoint_url=self.endpoint_url,
            )
            if est.get("pricing_found"):
                cost_usd = est.get("estimated_cost_usd")
        except Exception:
            pass

        try:
            store = getattr(self, "_telemetry_store", None)
            if store is None:
                from prep.services.token_telemetry import telemetry
                store = self._telemetry_store = telemetry
            store.record_usage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                model=self.model,
                provider=self.provider,
                cached_tokens=cached_tokens,
                reasoning_tokens=reasoning_tokens,
                endpoint_id=self.endpoint_id or "",
                cost_usd=cost_usd,
            )
        except Exception as e:
            logger.debug("Failed to record token telemetry: %s", e)

        try:
            from prep.core.audit_log import get_audit_log
            from prep.services.token_telemetry import get_active_telemetry_context
            ctx = get_active_telemetry_context()
            if total_tokens > 0 and ctx:
                get_audit_log().record_token_usage(
                    provider=self.provider,
                    model=self.model,
                    tokens=total_tokens,
                    stage=ctx.get("task_id", ""),
                    project_id=ctx.get("project_id"),
                    endpoint_url=self.endpoint_url,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    cached_tokens=cached_tokens,
                    reasoning_tokens=reasoning_tokens,
                    cost_usd=cost_usd,
                )
        except Exception:
            pass

        try:
            from prep.services.pipeline_budget import budget as _pipeline_budget
            from prep.services.token_telemetry import get_active_telemetry_context
            _ctx = get_active_telemetry_context()
            _pid = (_ctx or {}).get("project_id")
            if total_tokens > 0 and _pid:
                _pipeline_budget.record_usage(_pid, int(total_tokens))
        except Exception:
            pass

        return cost_usd

    def _track_active(self, action: str) -> None:
        """Track active LLM requests for AI Gateway telemetry."""
        try:
            store = getattr(self, '_telemetry_store', None)
            if store is None:
                from prep.services.token_telemetry import telemetry
                store = self._telemetry_store = telemetry
            
            if action == "start":
                # Determine model slot based on task if available, but
                # for generic AI Gateway display, generic tracking works.
                store.track_active_request(self.model, self.provider, getattr(self, '_model_slot', None))
            elif action == "stop":
                store.untrack_active_request()
        except Exception as e:
            logger.debug("Failed to track active request: %s", e)

    def _record_throughput(
        self,
        queue_time_ms: float = 0.0,
        rate_limit_remaining: Optional[int] = None,
        is_429_or_timeout: bool = False,
        headers: Optional[Dict[str, str]] = None,
        status: Optional[int] = None,
        outcome: str | None = None,
    ) -> None:
        """Tell the PipelineScheduler how this request ended.

        The scheduler decides where the report goes. A client on an
        adaptive cloud endpoint reports to its own node, with ``outcome``
        (see ``prep.core.cloud_retry.response_outcome``) and the response
        headers. Every other client (Ollama, a local server) reports as
        it did before Phase 153: to every slot of its class, chosen by
        provider and model.
        """
        try:
            from prep.services.pipeline.scheduler import pipeline_scheduler
            extra: dict[str, Any] = {}
            if outcome is not None:
                extra["outcome"] = outcome
            pipeline_scheduler.record_throughput_for_provider(
                self.provider,
                self.model,
                queue_time_ms=queue_time_ms,
                rate_limit_remaining=rate_limit_remaining,
                is_429_or_timeout=is_429_or_timeout,
                headers=headers,
                status=status,
                node_id=self._resolve_scheduler_node_id(),
                **extra,
            )
        except Exception as e:
            # A report that fails is a scheduler bug, not noise: until
            # Phase 153 one was raised on every Ollama call and hidden here.
            logger.warning(
                "Failed to report throughput to scheduler: %s", e, exc_info=True,
            )

    def _resolve_scheduler_node_id(self) -> Optional[str]:
        """Resolve the PipelineScheduler node_id this client should gate on.

        Resolution order:
          1. **By endpoint_id** — exact match on ``cloud:{ep}`` or
             ``local:{ep}``.  Required for openai-compatible endpoints
             (OpenRouter, Together, Groq) where a generic provider name
             can mean either cloud or local depending on the URL.
          2. **By provider profile** — the first slot of the class the
             endpoint's profile (provider and URL host) names, or the
             cloud class for a cloud model proxied through Ollama.
             Catches LLMClient constructions that didn't get an
             endpoint_id. The host is classified, never resolved: no DNS.

        Returns None if no matching slot exists (gate is skipped).
        """
        try:
            from prep.services.pipeline.provider_profile import resolve_provider_profile
            from prep.services.pipeline.scheduler import pipeline_scheduler
        except Exception:  # pragma: no cover — import guard
            return None

        slots = dict(pipeline_scheduler._slots)

        def _live(nid: str) -> bool:
            slot = slots.get(nid)
            return slot is not None and not getattr(slot, "retired", False)

        # 1) endpoint_id-based exact match — preferred.  Try cloud first
        # because the gating capacity that matters lives on the cloud slot
        # for endpoints that have both.
        if self.endpoint_id:
            cloud_id = f"cloud:{self.endpoint_id}"
            local_id = f"local:{self.endpoint_id}"
            if _live(cloud_id):
                return cloud_id
            if _live(local_id):
                return local_id

        # Subprocess CLI providers without an explicit endpoint_id do not map to
        # HTTP host slots and must not trigger DNS resolution on synthetic URIs.
        if self.provider in ("claude-cli", "claude_cli", "claude-code"):
            return None

        # 2) Class from the provider profile.
        is_cloud = False
        try:
            is_cloud = resolve_provider_profile(
                {"provider": self.provider, "url": self.endpoint_url},
            ).is_cloud
        except Exception:
            pass

        if not is_cloud and self.model:
            try:
                from prep.core.batch_profiles import is_cloud_model_via_ollama
                if is_cloud_model_via_ollama(self.provider, self.model):
                    is_cloud = True
            except ImportError:
                pass

        prefix = "cloud:" if is_cloud else "local:"
        candidates = [nid for nid in slots if nid.startswith(prefix) and _live(nid)]
        # A slot configured from an endpoint of this client's provider
        # before any other slot of the class: an Ollama call must not gate
        # on, or report to, another provider's endpoint.
        for nid in candidates:
            if getattr(slots[nid], "provider", None) == self.provider:
                return nid
        # Otherwise the first slot of the class, as before, except that an
        # adaptive slot belonging to a different provider's endpoint is
        # never borrowed: its gate does not time out, and its limit is that
        # endpoint's to learn.
        for nid in candidates:
            slot = slots[nid]
            if (
                getattr(slot, "capacity_model", None) == "adaptive"
                and getattr(slot, "provider", None) is not None
            ):
                continue
            return nid
        return None

    def _abort_requested(self) -> bool:
        """True when the stage (``abort_check``) or the calling thread's
        own scope (``thread_abort_scope``) says to stop waiting."""
        for check in (
            self.abort_check,
            getattr(self._thread_local, "abort_check", None),
        ):
            if check is None:
                continue
            try:
                if check():
                    return True
            except Exception:
                logger.debug(
                    "abort_check raised; treating as not aborted", exc_info=True,
                )
        return False

    def _has_abort_hook(self) -> bool:
        return (
            self.abort_check is not None
            or getattr(self._thread_local, "abort_check", None) is not None
        )

    def _acquire_gate_token(
        self,
        node_id: str,
        strict: bool,
        *,
        estimated_input_tokens: int = 0,
        model: Optional[str] = None,
    ) -> Any:
        """Take a request-gate lease outside ``generate()``'s own (a retry
        taking its lease back). Raises LLMRequestAborted on abort and
        RequestGateTimeoutError if a strict gate cannot be acquired."""
        from prep.services.pipeline.scheduler import pipeline_scheduler
        if strict:
            if self._abort_requested():
                raise LLMRequestAborted(
                    f"aborted while waiting for the request gate on {node_id}"
                )
            has_hook = self._has_abort_hook()
            token = pipeline_scheduler.acquire_request(
                node_id,
                timeout=None if has_hook else _STRICT_CALLER_TIMEOUT_S,
                abort=self._abort_requested if has_hook else None,
                estimated_input_tokens=estimated_input_tokens,
                model=model,
            )
            if token is None:
                if self._abort_requested():
                    raise LLMRequestAborted(
                        f"aborted while waiting for the request gate on {node_id}"
                    )
                raise RequestGateTimeoutError(
                    f"timed out or node removed waiting for request gate on {node_id}"
                )
            return token
        return pipeline_scheduler.acquire_request(
            node_id, timeout=_REQUEST_GATE_TIMEOUT_S,
        )

    def generate(
        self,
        prompt: str,
        system: Optional[str] = None,
        num_predict: int = 2048,
        json_mode: bool = True,
        temperature: float = 0.1,
        response_schema: Optional[Dict[str, Any]] = None,
        think: Optional[bool] = None,
        max_chars: int = 0,
        num_ctx: Optional[int] = None,
        reasoning_effort: Optional[str] = None,
        prompt_cache_key: Optional[str] = None,
        stream: Optional[bool] = None,
        on_first_chunk: Optional[Callable[[], None]] = None,
    ) -> Tuple[str, int]:
        # Track active only while a request is truly in flight. Tracking
        # before the gate inflated AI Gateway's "active" count by including
        # threads blocked waiting for AIMD capacity, not real HTTP calls.
        node_id = self._resolve_scheduler_node_id()
        est_input_tokens = 0
        try:
            from prep.core.model_capabilities import estimate_tokens
            combined = f"{system}\n{prompt}" if system else prompt
            est_input_tokens = estimate_tokens(combined, self.model)
        except Exception:
            est_input_tokens = max(1, (len(prompt) + len(system or "")) // 4) if prompt else 0

        fired_first_chunk = False

        def _once_first_chunk() -> None:
            nonlocal fired_first_chunk
            if not fired_first_chunk:
                fired_first_chunk = True
                if on_first_chunk is not None:
                    on_first_chunk()

        chunk_cb = _once_first_chunk if on_first_chunk is not None else None

        if node_id is None:
            self._track_active("start")
            try:
                return self._generate_asking_again(
                    prompt=prompt, system=system, num_predict=num_predict,
                    json_mode=json_mode, temperature=temperature,
                    response_schema=response_schema, think=think,
                    max_chars=max_chars, num_ctx=num_ctx,
                    reasoning_effort=reasoning_effort,
                    prompt_cache_key=prompt_cache_key,
                    stream=stream,
                    on_first_chunk=chunk_cb,
                )
            finally:
                if chunk_cb is not None and not fired_first_chunk:
                    try:
                        chunk_cb()
                    except Exception:
                        pass
                self._track_active("stop")

        from prep.services.pipeline.scheduler import pipeline_scheduler
        # An adaptive endpoint's gate is strict: pipeline calls wait until
        # capacity opens or abort_check fires; non-pipeline callers wait up
        # to _STRICT_CALLER_TIMEOUT_S and raise RequestGateTimeoutError
        # instead of proceeding uncapped. Every other endpoint keeps the
        # 120 s timeout and proceeds uncapped, as before.
        strict = pipeline_scheduler.slot_capacity_model(node_id) == "adaptive"
        if strict:
            try:
                from prep.core.model_capabilities import resolve_caps
                caps = resolve_caps(
                    self.endpoint_id, self.model,
                    provider=self.provider, endpoint_url=self.endpoint_url,
                )
                pipeline_scheduler.seed_adaptive_initial_limit(
                    node_id, caps.rate_limits.concurrent_requests,
                )
                pipeline_scheduler.configure_node_token_limits(
                    node_id,
                    max_concurrent_input_tokens=caps.rate_limits.concurrent_input_tokens,
                    input_tpm_limit=caps.rate_limits.input_tpm,
                    model=self.model,
                    overwrite=True,
                )
            except Exception:
                pass
            if self._abort_requested():
                raise LLMRequestAborted(
                    f"aborted before dispatching request on {node_id}"
                )
            has_hook = self._has_abort_hook()
            gate = pipeline_scheduler.acquire_request_ctx(
                node_id,
                timeout=None if has_hook else _STRICT_CALLER_TIMEOUT_S,
                abort=self._abort_requested if has_hook else None,
                estimated_input_tokens=est_input_tokens,
                model=self.model,
            )
        else:
            gate = pipeline_scheduler.acquire_request_ctx(
                node_id, timeout=_REQUEST_GATE_TIMEOUT_S,
            )
        with gate as token:
            if token is None:
                if strict:
                    if self._abort_requested():
                        raise LLMRequestAborted(
                            f"aborted while waiting for the request gate on {node_id}"
                        )
                    raise RequestGateTimeoutError(
                        f"timed out or node removed waiting for request gate on {node_id}"
                    )
                slot = pipeline_scheduler._slots.get(node_id)
                if slot is not None:
                    logger.warning(
                        "LLM request gate: timed out waiting on %s "
                        "(effective_capacity=%d, in_flight=%d). Proceeding uncapped.",
                        node_id, slot.dynamic_capacity, slot.in_flight_requests,
                    )
                else:
                    logger.warning(
                        "LLM request gate: timed out waiting on %s "
                        "(slot no longer present). Proceeding uncapped.",
                        node_id,
                    )
            # A retry gives the lease up for its wait and takes a new one;
            # the lease on this thread is whichever it holds now.
            lease = _GateLease(node_id, token, strict, est_input_tokens, model=self.model)
            self._thread_local.gate_lease = lease
            self._track_active("start")
            try:
                return self._generate_asking_again(
                    prompt=prompt, system=system, num_predict=num_predict,
                    json_mode=json_mode, temperature=temperature,
                    response_schema=response_schema, think=think,
                    max_chars=max_chars, num_ctx=num_ctx,
                    reasoning_effort=reasoning_effort,
                    prompt_cache_key=prompt_cache_key,
                    stream=stream,
                    on_first_chunk=chunk_cb,
                )
            finally:
                if chunk_cb is not None and not fired_first_chunk:
                    try:
                        chunk_cb()
                    except Exception:
                        pass
                self._track_active("stop")
                self._thread_local.gate_lease = None
                if lease.token is not token:
                    pipeline_scheduler.release_request(lease.token)

    def _cloud_request_with_retries(
        self,
        request: Callable[[], Any],
        *,
        allow_400: bool = False,
    ) -> Any:
        """Execute an HTTP request with bounded, reported retries.

        Returns ``(response, retried)``. Response parsing stays in the
        provider-specific caller.
        """
        import requests

        from prep.core.cloud_retry import (
            RATE_LIMITED,
            TRANSIENT,
            CloudRetryPolicy,
            response_outcome,
            server_retry_delay,
        )

        policy = CloudRetryPolicy(max_retries=self._MAX_429_RETRIES)
        sent_again_after_drop = False
        while True:
            sent_at = time.monotonic()
            try:
                response = request()
            except requests.exceptions.Timeout:
                self._record_throughput(is_429_or_timeout=True, outcome=TRANSIENT)
                raise
            except requests.exceptions.ConnectionError as exc:
                if sent_again_after_drop or not _connection_was_dropped(exc) or self._abort_requested():
                    raise
                sent_again_after_drop = True
                logger.warning(
                    "%s closed the connection %.1fs after a request was sent, without a "
                    "response (%s); sending it once more on a new connection",
                    self.model, time.monotonic() - sent_at, type(exc).__name__,
                )
                # The other idle connections of this thread's pool are as old as the one that failed.
                self._session.close()
                continue
            decision = policy.after_response(response)
            lease = getattr(self._thread_local, "gate_lease", None)
            if response.status_code >= 400:
                headers = dict(response.headers)
                outcome = response_outcome(response.status_code, headers)
                self._record_throughput(
                    is_429_or_timeout=outcome in (RATE_LIMITED, TRANSIENT),
                    headers=headers,
                    status=response.status_code,
                    outcome=outcome,
                )
                if outcome == RATE_LIMITED and lease is not None:
                    hint = server_retry_delay(headers)
                    pace_s = (
                        decision.delay
                        if decision.retry
                        else min(
                            hint if hint is not None else policy.base_delay,
                            policy.max_delay,
                        )
                    )
                    from prep.services.pipeline.scheduler import pipeline_scheduler
                    pipeline_scheduler.pace_slot(lease.node_id, pace_s)
            if not decision.retry:
                if allow_400 and response.status_code == 400:
                    return response, policy.attempted_retries > 0
                response.raise_for_status()
                return response, policy.attempted_retries > 0

            code = _provider_error_code(response)
            logger.info(
                "Cloud request %s%s; waiting %.2fs",
                decision.reason, f" (code {code})" if code else "", decision.delay,
            )
            if hasattr(response, "close"):
                try:
                    response.close()
                except Exception:
                    pass
            if lease is not None and lease.token is not None:
                from prep.services.pipeline.scheduler import pipeline_scheduler
                pipeline_scheduler.release_request(
                    lease.token,
                    refund_tpm=(response.status_code == 429),
                )
                lease.token = None
            if not policy.sleep(decision.delay, abort=self._abort_requested):
                raise LLMRequestAborted(
                    f"aborted before retrying a request that got HTTP "
                    f"{response.status_code}"
                )
            if self._abort_requested():
                raise LLMRequestAborted(
                    f"aborted before retrying a request that got HTTP "
                    f"{response.status_code}"
                )
            if lease is not None:
                lease.token = self._acquire_gate_token(
                    lease.node_id,
                    lease.strict,
                    estimated_input_tokens=lease.estimated_input_tokens,
                    model=lease.model,
                )

    def _generate_asking_again(self, **request: Any) -> tuple[str, int]:
        """Send the request, and once more when the model's turn ended with no answer text.

        ``subq-savant-1.4`` ended 9 of 60 module-synthesis turns that way at ``high`` effort:
        HTTP 200, ``finish_reason: stop``, reasoning tokens and no content. The answer is
        sampled, so the same request goes out again. Each request records its own usage.
        """
        self._thread_local.answerless_turn = False
        text, tokens = self._generate_internal(**request)
        if not getattr(self._thread_local, "answerless_turn", False):
            return text, tokens
        self._thread_local.answerless_turn = False
        logger.warning("Asking %s again after a turn with no answer text", self.model)
        again_text, again_tokens = self._generate_internal(**request)
        return again_text, tokens + again_tokens

    def _generate_internal(
        self,
        prompt: str,
        system: Optional[str] = None,
        num_predict: int = 2048,
        json_mode: bool = True,
        temperature: float = 0.1,
        response_schema: Optional[Dict[str, Any]] = None,
        think: Optional[bool] = None,
        max_chars: int = 0,
        num_ctx: Optional[int] = None,
        reasoning_effort: Optional[str] = None,
        prompt_cache_key: Optional[str] = None,
        stream: Optional[bool] = None,
        on_first_chunk: Optional[Callable[[], None]] = None,
    ) -> Tuple[str, int]:
        """
        Call the LLM and return (response_text, tokens_used).
        Raises on network/parse errors.

        Args:
            json_mode: If True (default), request JSON output from Ollama.
                       Set False for free-form prose (e.g. Atlas generation).
            temperature: Sampling temperature. Lower = more deterministic.
            response_schema: Optional JSON schema dict for guaranteed structured output 
                             (supported by OpenAI and Google).
            max_chars: If > 0, abort generation and truncate if output exceeds
                       this many characters.  Also enables repetition-loop
                       detection via :class:`OutputMonitor`.  Use
                       :data:`TASK_MAX_CHARS` for per-task defaults.
        """
        import requests

        # ── Locality gate: refuse cloud inference for restricted projects ──
        # Runs before sanitization, audit and transport so a blocked call
        # never reaches the wire.  Raises CloudModelBlockedError; no
        # try/except, because swallowing this would defeat the gate.
        if self.require_local_models:
            from prep.core.model_locality import assert_local_model_target

            assert_local_model_target(
                self.provider, self.model, endpoint_url=self.endpoint_url
            )

        # ── CORE security: sanitize input before ANY LLM call ──────
        # These are always-on, zero-quality-impact protections that run
        # for all tiers. They strip invisible Unicode (Rules File Backdoor)
        # and report text in look-alike letters (EchoLeak CVE-2025-32711).
        # Visible characters go out as written: folding them changes code.
        try:
            from prep.core.content_sanitizer import sanitize_llm_input, validate_llm_output
            prompt = sanitize_llm_input(prompt)
            if system:
                system = sanitize_llm_input(system)
        except ImportError:
            pass  # content_sanitizer not available — skip gracefully

        # ── ENTERPRISE: DLP secret redaction (only when admin_policy configures it) ──
        # This is quality-impacting by design — IT makes a conscious tradeoff.
        try:
            from prep.server import _load_ui_config
            ui_cfg = _load_ui_config()
            admin_policy_raw = ui_cfg.get("_admin_policy_cache")
            if not admin_policy_raw:
                # Try loading from active project
                active_id = None
                try:
                    from prep.services.settings_store import settings
                    active_id = settings.get("active_project")
                except Exception:
                    pass
                if active_id:
                    try:
                        proj_root = None
                        try:
                            from prep.services.settings_store import settings as _s
                            proj_root = _s.project_get(active_id, "root_path")
                        except Exception:
                            pass
                        if proj_root:
                            from pathlib import Path
                            from prep.core.team_config import load_admin_policy
                            _policy = load_admin_policy(Path(proj_root))
                            if _policy.data.redact_patterns:
                                from prep.core.content_sanitizer import redact_secrets_in_content
                                prompt = redact_secrets_in_content(prompt, _policy.data.redact_patterns)
                    except Exception:
                        pass
        except Exception:
            pass  # Enterprise DLP not available — skip gracefully

        # ── Audit trail: record LLM call metadata ──────────────────
        try:
            from prep.core.audit_log import get_audit_log
            get_audit_log().record(
                event_type="llm_call",
                severity="info",
                message=f"LLM call: {self.provider}/{self.model}",
                metadata={
                    "provider": self.provider,
                    "model": self.model,
                    "endpoint": self.endpoint_url,
                    "num_predict": num_predict,
                    "prompt_chars": len(prompt),
                },
            )
        except Exception:
            pass

        if self.provider == "lm-studio":
            text, tokens = self._generate_lmstudio(
                prompt, system=system, num_predict=num_predict,
                json_mode=json_mode, temperature=temperature,
                response_schema=response_schema, think=think,
                max_chars=max_chars, num_ctx=num_ctx,
            )
            # CORE: validate output for suspicious patterns
            try:
                text, _warnings = validate_llm_output(text)
            except Exception:
                pass
            return text, tokens

        if self.provider in ("claude-cli", "claude_cli", "claude-code"):
            text, tokens = self._generate_claude_cli(
                prompt,
                system=system,
                json_mode=json_mode,
                max_chars=max_chars,
            )
            try:
                text, _warnings = validate_llm_output(text)
            except Exception:
                pass
            return text, tokens

        effective_provider = self.provider

        if effective_provider == "ollama":
            self._thread_local.last_response_meta = {}
            # When thinking is enabled, Ollama counts thinking tokens AND
            # response tokens against num_predict.  Scale the budget so the
            # model has room for both the reasoning trace and the answer.
            effective_num_predict = num_predict
            if think:
                # Scale budget for thinking overhead, but cap to prevent runaway
                # generation on small prompts (e.g., a 500-token audit prompt with
                # np=16384 would otherwise get 49K budget, causing 30+ min of
                # thinking for no benefit).  The cap is configurable via the
                # Advanced Settings "Max Thinking Budget" slider (Phase 112).
                try:
                    from prep.server import get_advanced_llm_settings
                    max_budget = get_advanced_llm_settings().get(
                        "max_thinking_budget", 24576,
                    )
                except Exception:
                    max_budget = 24576
                effective_num_predict = min(
                    max(num_predict * 3, num_predict + 8192),
                    max(num_predict, max_budget),
                )
            options: Dict[str, Any] = {
                "temperature": temperature,
                "num_predict": effective_num_predict,
                "top_k": 20,
                "top_p": 0.95,
                "repeat_penalty": 1.15,
                "repeat_last_n": 256,
            }
            if num_ctx is not None:
                options["num_ctx"] = num_ctx
            payload: Dict[str, Any] = {
                "model": self.model,
                "prompt": prompt,
                "stream": False,   # F-59 part 5: must match requests stream=False
                "options": options,
            }
            # Pass think=True/False to enable/disable reasoning mode.
            # When enabled, the model emits a separate thinking trace before
            # the answer; effective_num_predict above already accounts for
            # the extra token budget this requires.
            if think is not None:
                payload["think"] = think
            if json_mode and not response_schema:
                payload["format"] = "json"
            elif response_schema:
                # OpenAI structured outputs format (Ollama supports this for some models)
                payload["format"] = response_schema
            if system:
                payload["system"] = system

            url = f"{self.endpoint_url}/api/generate"
            
            if self.debug_mode:
                logger.info(f"\n[DEBUG_LLM] Request (ollama): POST {url}")
                logger.info(f"[DEBUG_LLM] Model: {self.model}, Budget: {effective_num_predict}")
                logger.info(f"[DEBUG_LLM] Prompt:\n{prompt}\n")
            
            t0 = time.monotonic()
            
            # F-59 part 4: use stream=False for cloud-proxied models.
            #
            # Cloud models (kimi-k2.5:cloud etc.) proxy through Ollama Cloud
            # which buffers the entire response and sends it as one batch —
            # NOT token-by-token NDJSON streaming.  With stream=True,
            # resp.iter_lines() hangs indefinitely after the response body
            # is received because the chunked-transfer decoder waits for
            # more chunks that never arrive.  The connection shows as
            # TIME_WAIT (TCP FIN sent) but iter_lines() doesn't see EOF.
            #
            # stream=False tells requests to buffer the full response body
            # before returning, then we split into NDJSON lines ourselves.
            # This is safe for all Ollama models since the response format
            # (NDJSON with a final {"done":true} line) is the same either
            # way — we just parse it from a string instead of a socket.
            #
            # The read timeout (self.timeout) still applies to stream=False:
            # requests will raise Timeout if no data arrives within the
            # timeout period.  For local models that genuinely stream
            # token-by-token, this means the timeout is per the ENTIRE
            # response (not per-token), which is acceptable since we set
            # timeout=60s and most responses complete in <30s.
            #
            # Retry on 429 (Too Many Requests) with exponential backoff.
            # F-59 rework: Use subprocess curl for cloud-proxied models.
            # requests.post() blocks indefinitely in daemon build threads
            # for cloud models (works fine standalone, works fine via curl).
            # Root cause unknown — suspected interaction between requests/
            # urllib3 and uvicorn's thread pool. curl returns in 8-18s for
            # the same calls that hang forever with requests.
            #
            # For local models, requests.post() works fine — keep it.
            _is_cloud_model = ":cloud" in self.model.lower()
            # F-74: The "cloud model hang" was caused by _record_throughput()
            # deadlocking on pipeline_scheduler._lock, NOT by requests.post().
            # With the non-blocking lock fix, requests.post() works fine for
            # all models including cloud-proxied ones.
            _resp = None
            for _attempt in range(self._MAX_429_RETRIES + 1):
                try:
                    _resp = self._session.post(url, json=payload, timeout=(30, self.timeout), stream=False)
                    if _resp.status_code != 429:
                        break
                    _resp.close()
                except requests.exceptions.Timeout:
                    self._record_throughput(is_429_or_timeout=True)
                    raise

                if _attempt < self._MAX_429_RETRIES:
                    self._record_throughput(is_429_or_timeout=True)
                    _wait = 5 * (_attempt + 1)  # 5s, 10s
                    logger.info(
                        "429 rate-limited by %s — retry %d/%d in %ds",
                        self.model, _attempt + 1, self._MAX_429_RETRIES, _wait,
                    )
                    time.sleep(_wait)
            resp = _resp
            if resp.status_code >= 500:
                # 5xx → signal MD before raise_for_status() exits the function.
                self._record_throughput(is_429_or_timeout=True)
            resp.raise_for_status()
            # Parse the complete NDJSON response body.
            # Each line is a JSON object; the final one has "done": true.
            monitor = OutputMonitor(max_chars=max_chars) if max_chars else None
            text_parts = []
            thinking_parts = []
            tokens = 0
            total_exec_ms = 0.0
            server_total_ms = 0.0
            aborted = False
            abort_reason = ""
            done_reason = ""
            output_tokens = 0
            body_lines = resp.text.splitlines()
            for line_no, raw_line in enumerate(body_lines):
                if not raw_line.strip():
                    continue
                try:
                    chunk = json.loads(raw_line)
                except json.JSONDecodeError:
                    continue
                resp_chunk = chunk.get("response", "")
                text_parts.append(resp_chunk)
                thinking_parts.append(chunk.get("thinking", ""))
                if monitor and resp_chunk:
                    should_abort, reason = monitor.feed(resp_chunk)
                    if should_abort:
                        aborted = True
                        abort_reason = reason
                        logger.warning("OutputMonitor aborted: %s", reason)
                        # The whole body is in hand, so the call's usage still gets
                        # recorded: it is in the closing line, which may be this one.
                        if not chunk.get("done"):
                            chunk = _closing_ollama_line(body_lines[line_no + 1:])
                        if not chunk.get("done"):
                            break
                if chunk.get("done"):
                    # "length" when the answer stopped at num_predict, "stop" when the model ended it.
                    done_reason = str(chunk.get("done_reason") or "")
                    eval_count = chunk.get("eval_count", 0)
                    output_tokens = int(eval_count or 0)
                    prompt_eval_count = chunk.get("prompt_eval_count", 0)
                    eval_duration_ns = chunk.get("eval_duration", 0)
                    prompt_eval_duration_ns = chunk.get("prompt_eval_duration", 0)
                    load_duration_ns = chunk.get("load_duration", 0)
                    total_duration_ns = chunk.get("total_duration", 0)
                    total_exec_ms = (eval_duration_ns + prompt_eval_duration_ns + load_duration_ns) / 1000000.0
                    server_total_ms = total_duration_ns / 1000000.0
                    tokens = eval_count + prompt_eval_count
                    self._record_telemetry(prompt_eval_count, eval_count, tokens)
                    break
            resp.close()
            logger.info("[F-59 curl] Parsing complete: %d text parts, %d tokens, aborted=%s", len(text_parts), tokens, aborted)

            t1 = time.monotonic()
            wall_time_ms = (t1 - t0) * 1000.0
            # Use Ollama's server-reported total_duration (excludes network RTT) to
            # derive the AIMD congestion signal. Client wall time would conflate
            # network latency with server-side queueing, causing Ollama Cloud
            # requests to trigger spurious backoffs on every call.
            reference_ms = server_total_ms if server_total_ms > 0 else wall_time_ms
            queue_time_ms = max(0.0, reference_ms - total_exec_ms)
            self._record_throughput(queue_time_ms=queue_time_ms)
            
            text = "".join(text_parts)
            thinking = "".join(thinking_parts)
            if done_reason == "length" and text.strip():
                # Ollama counts thinking and answer together and does not say how many were thinking.
                _log_answer_cut_at_limit(self.model, int(effective_num_predict or 0), output_tokens, 0, text)
            # If aborted due to repetition, truncate to the good content
            if aborted and monitor:
                whole = len(text)
                text = monitor.truncate_to_good_content()
                logger.info("Truncated output from %d to %d chars (%s)",
                            len(monitor.buffer), len(text), abort_reason)
                if len(text) < whole:
                    # The answer came whole, so passing the character cap alone cuts nothing.
                    done_reason = monitor.stopped_for
            self._thread_local.last_response_meta = {
                "finish_reason": done_reason,
                "completion_tokens": output_tokens,
                "model": self.model,
                "provider": self.provider,
                "endpoint_id": self.endpoint_id,
            }
            # Ollama's new engine (Sept 2025+) puts thinking model output
            # in a separate "thinking" field.  For qwen3.5, deepseek-r1,
            # and other reasoning models, the JSON answer may land in
            # "thinking" while "response" is empty.  Concatenate both so
            # _parse_json_response / _strip_think_tags can handle it.
            if thinking and not text:
                # Model put everything in thinking field
                text = thinking
            elif thinking and text:
                # Model has both thinking and response — wrap thinking in
                # tags so _strip_think_tags can remove it cleanly.
                text = f"<think>{thinking}</think>{text}"
                
            if self.debug_mode:
                t1 = time.monotonic()
                logger.info(f"[DEBUG_LLM] Response (ollama):")
                logger.info(f"[DEBUG_LLM] Time: {t1 - t0:.2f}s, Tokens: {tokens}, Tok/s: {tokens / (t1 - t0) if t1 > t0 else 0:.1f}")
                logger.info(f"[DEBUG_LLM] Body:\n{text}\n")
                
            # CORE: validate output for suspicious patterns
            try:
                from prep.core.content_sanitizer import validate_llm_output
                text, _warnings = validate_llm_output(text)
            except Exception:
                pass
            return text, tokens

        elif effective_provider in ("openai", "openai-compatible"):
            from prep.core.model_capabilities import (
                is_parameter_unsupported,
                parse_context_limit_from_error,
                parse_unsupported_param_from_error,
                record_provider_context_limit,
                record_token_ratio,
                record_unsupported_parameter,
                resolve_caps,
            )

            self._thread_local.last_response_meta = {}
            caps = resolve_caps(
                self.endpoint_id, self.model,
                provider=self.provider, endpoint_url=self.endpoint_url,
            )
            ep_key = self.endpoint_id or self.endpoint_url

            messages = []
            if system:
                messages.append({"role": "system", "content": system})
            messages.append({"role": "user", "content": prompt})

            payload: Dict[str, Any] = {
                "model": self.model,
                "messages": messages,
            }
            if caps.accepts_temperature and not is_parameter_unsupported(ep_key, self.model, "temperature"):
                payload["temperature"] = temperature

            effective_max_tokens = int(num_predict or 0)
            if caps.reasoning.mode == "always" and effective_max_tokens > 0:
                effective_max_tokens = max(effective_max_tokens, 16_000)
            if caps.max_output is not None and caps.max_output > 0 and effective_max_tokens > 0:
                effective_max_tokens = min(effective_max_tokens, caps.max_output)
            if effective_max_tokens > 0:
                if is_parameter_unsupported(ep_key, self.model, "max_tokens"):
                    if not is_parameter_unsupported(ep_key, self.model, "max_completion_tokens"):
                        payload["max_completion_tokens"] = effective_max_tokens
                else:
                    payload["max_tokens"] = effective_max_tokens

            if response_schema and not is_parameter_unsupported(ep_key, self.model, "response_format"):
                payload["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "structured_response",
                        "schema": response_schema,
                        "strict": True,
                    },
                }
            elif json_mode and not is_parameter_unsupported(ep_key, self.model, "response_format"):
                payload["response_format"] = {"type": "json_object"}

            if not is_parameter_unsupported(ep_key, self.model, "reasoning_effort"):
                effort = _reasoning_effort_for(
                    caps, think=think, slot=getattr(self, "_model_slot", None), explicit=reasoning_effort,
                )
                if effort:
                    payload["reasoning_effort"] = effort

            headers: Dict[str, str] = {
                "Content-Type": "application/json",
            }
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
            if prompt_cache_key and not is_parameter_unsupported(ep_key, self.model, "prompt_cache_key"):
                payload["prompt_cache_key"] = prompt_cache_key
                headers["x-session-id"] = prompt_cache_key

            prompt_chars = len(prompt) + len(system or "")
            est_tokens = max(1, prompt_chars // 4)
            use_stream = (
                bool(stream)
                if stream is not None
                else (on_first_chunk is not None or max_chars > 0 or prompt_chars >= 100_000)
            )
            if use_stream:
                payload["stream"] = True
                if not is_parameter_unsupported(ep_key, self.model, "stream_options"):
                    payload["stream_options"] = {"include_usage": True}

            base = _normalize_openai_v1_base(self.endpoint_url)
            url = f"{base}/chat/completions"

            max_read = 900.0 if use_stream else 1200.0
            read_timeout = max(float(self.timeout), min(max_read, 120.0 + (est_tokens / 100_000.0) * 15.0))
            req_timeout: Any = (30.0, read_timeout) if use_stream else (read_timeout if float(self.timeout) != 60.0 or prompt_chars >= 100_000 else self.timeout)

            def _send_openai() -> Any:
                if use_stream:
                    return self._session.post(
                        url, json=payload, headers=headers, timeout=req_timeout, stream=True,
                    )
                return self._session.post(
                    url, json=payload, headers=headers, timeout=req_timeout,
                )

            t0 = time.monotonic()
            rate_limit_remaining = None
            resp, retried = self._cloud_request_with_retries(_send_openai, allow_400=True)
            for _strip_attempt in range(3):
                if resp.status_code != 400:
                    break
                body_text = ""
                try:
                    raw_text = getattr(resp, "text", None)
                    body_text = raw_text if isinstance(raw_text, str) else json.dumps(resp.json())
                except Exception:
                    body_text = ""
                ctx_limit = parse_context_limit_from_error(body_text)
                if ctx_limit is not None:
                    record_provider_context_limit(ep_key, self.model, ctx_limit)
                    resp.raise_for_status()
                bad_param = parse_unsupported_param_from_error(body_text, payload.keys())
                if not bad_param:
                    resp.raise_for_status()
                record_unsupported_parameter(ep_key, self.model, bad_param)
                if bad_param == "max_tokens" and not is_parameter_unsupported(ep_key, self.model, "max_completion_tokens"):
                    payload["max_completion_tokens"] = payload.pop("max_tokens")
                else:
                    payload.pop(bad_param, None)
                    if bad_param == "prompt_cache_key":
                        headers.pop("x-session-id", None)
                if hasattr(resp, "close"):
                    try:
                        resp.close()
                    except Exception:
                        pass
                resp, retry_again = self._cloud_request_with_retries(
                    _send_openai, allow_400=(_strip_attempt < 2),
                )
                retried = retried or retry_again
            if resp.status_code == 400:
                resp.raise_for_status()

            srem = resp.headers.get("x-ratelimit-remaining-requests")
            if srem and srem.isdigit():
                rate_limit_remaining = int(srem)

            if not retried:
                self._record_throughput(
                    rate_limit_remaining=rate_limit_remaining,
                    headers=dict(resp.headers), status=resp.status_code,
                )

            content_type = ""
            raw_headers = getattr(resp, "headers", None) or {}
            if hasattr(raw_headers, "items"):
                for hk, hv in raw_headers.items():
                    if str(hk).lower() == "content-type":
                        content_type = str(hv or "").lower()
                        break
            finish_reason: Optional[str] = None
            usage: Dict[str, Any] = {}
            streamed_actual = False

            if use_stream and "text/event-stream" in content_type and hasattr(resp, "iter_lines"):
                streamed_actual = True
                monitor = OutputMonitor(max_chars=max_chars) if max_chars else None
                text_parts: List[str] = []
                aborted_loop = False
                abort_reason = ""
                chunk_hook_fired = False
                whitespace_run = 0
                try:
                    for raw_line in resp.iter_lines():
                        if self._abort_requested():
                            raise LLMRequestAborted("aborted during streamed response")
                        if not raw_line:
                            continue
                        line = _event_stream_text(raw_line).strip()
                        if line.startswith("data:"):
                            line = line[5:].strip()
                        if not line or line == "[DONE]":
                            continue
                        try:
                            chunk = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if not isinstance(chunk, dict):
                            continue
                        if isinstance(chunk.get("usage"), dict):
                            usage = chunk["usage"]
                        choices = chunk.get("choices") or []
                        if choices and isinstance(choices[0], dict):
                            c0 = choices[0]
                            if c0.get("finish_reason"):
                                finish_reason = str(c0["finish_reason"])
                            delta = c0.get("delta") or {}
                            if isinstance(delta, dict):
                                piece = delta.get("content") or ""
                                reason_piece = delta.get("reasoning_content") or delta.get("reasoning") or ""
                                if not chunk_hook_fired and (piece or reason_piece):
                                    chunk_hook_fired = True
                                    if on_first_chunk is not None:
                                        try:
                                            on_first_chunk()
                                        except Exception:
                                            logger.debug("on_first_chunk failed", exc_info=True)
                                if piece:
                                    piece = str(piece)
                                    text_parts.append(piece)
                                    tail = len(piece) - len(piece.rstrip())
                                    whitespace_run = whitespace_run + tail if tail == len(piece) else tail
                                    if whitespace_run >= STREAM_WHITESPACE_RUN_LIMIT:
                                        break
                                    if monitor:
                                        should_abort, reason = monitor.feed(piece)
                                        if should_abort:
                                            aborted_loop = True
                                            abort_reason = reason
                                            logger.warning("OutputMonitor aborted: %s", reason)
                                            break
                finally:
                    if hasattr(resp, "close"):
                        try:
                            resp.close()
                        except Exception:
                            pass
                text = "".join(text_parts)
                if whitespace_run >= STREAM_WHITESPACE_RUN_LIMIT:
                    # The stream was left before its finish reason and its usage chunk.
                    text = text.rstrip()
                    finish_reason = "whitespace_run"
                    logger.warning(
                        "Left the stream from %s after %d whitespace characters in a row; "
                        "%d characters of answer came before them",
                        self.model, whitespace_run, len(text),
                    )
                elif aborted_loop and monitor:
                    # The stream was left before its finish reason and its usage chunk.
                    text = monitor.truncate_to_good_content()
                    finish_reason = monitor.stopped_for
                    logger.info("Truncated streamed output (%s)", abort_reason)
            else:
                data = resp.json()
                choice = (data.get("choices") or [{}])[0]
                msg = choice.get("message") or {}
                raw_content = msg.get("content")
                text = "" if raw_content is None else str(raw_content)
                finish_reason = choice.get("finish_reason")
                usage = data.get("usage") or {}
                if on_first_chunk is not None and (text or msg.get("reasoning_content") or msg.get("reasoning")):
                    try:
                        on_first_chunk()
                    except Exception:
                        logger.debug("on_first_chunk failed", exc_info=True)

            prompt_toks = int(usage.get("prompt_tokens", 0) or 0)
            comp_toks = int(usage.get("completion_tokens", 0) or 0)
            prompt_details = usage.get("prompt_tokens_details") or {}
            comp_details = usage.get("completion_tokens_details") or {}
            cached_toks = int(prompt_details.get("cached_tokens", 0) or 0) if isinstance(prompt_details, dict) else 0
            reasoning_toks = int(comp_details.get("reasoning_tokens", 0) or 0) if isinstance(comp_details, dict) else 0
            tokens = prompt_toks + comp_toks

            if prompt_toks > 0:
                record_token_ratio(self.model, prompt_chars, prompt_toks)
                lease = getattr(self._thread_local, "gate_lease", None)
                if lease is not None and lease.token is not None:
                    try:
                        from prep.services.pipeline.scheduler import pipeline_scheduler
                        pipeline_scheduler.reconcile_input_tokens(lease.token, prompt_toks)
                    except Exception:
                        pass

            cost_usd = self._record_telemetry(
                prompt_toks, comp_toks, tokens,
                cached_tokens=cached_toks, reasoning_tokens=reasoning_toks,
            )
            self._thread_local.last_response_meta = {
                "finish_reason": finish_reason,
                "prompt_tokens": prompt_toks,
                "completion_tokens": comp_toks,
                "cached_tokens": cached_toks,
                "reasoning_tokens": reasoning_toks,
                "total_tokens": tokens,
                "model": self.model,
                "provider": self.provider,
                "endpoint_id": self.endpoint_id,
                "streamed": streamed_actual,
                "cost_usd": cost_usd,
            }

            if finish_reason == "stop" and reasoning_toks > 0 and not text.strip():
                self._thread_local.answerless_turn = True
                logger.warning(
                    "Model %s ended its turn with no answer text after %d reasoning tokens "
                    "(reasoning_effort=%s)",
                    self.model, reasoning_toks, payload.get("reasoning_effort"),
                )
            elif streamed_actual and finish_reason is None and not usage and not text.strip():
                # The server closed the stream before any answer. A stream the
                # client cut at its cap also has no finish reason and no usage,
                # but it has text.
                self._thread_local.answerless_turn = True
                logger.warning(
                    "Stream from %s ended with no answer text, no finish reason and no usage",
                    self.model,
                )
            elif finish_reason == "whitespace_run" and not text:
                self._thread_local.answerless_turn = True

            if finish_reason == "length" and text.strip():
                _log_answer_cut_at_limit(self.model, effective_max_tokens, comp_toks, reasoning_toks, text)

            if finish_reason == "length" and not text.strip():
                raise LLMOutputTruncatedError(
                    f"Model {self.model} hit finish_reason='length' with empty content "
                    f"(output_reserve={effective_max_tokens}, completion_tokens={comp_toks}, "
                    f"reasoning_tokens={reasoning_toks}). Increase output reserve.",
                    finish_reason=str(finish_reason),
                    output_reserve=effective_max_tokens,
                    completion_tokens=comp_toks,
                    reasoning_tokens=reasoning_toks,
                    model=self.model,
                    provider=self.provider,
                )

            # CORE: validate output
            try:
                from prep.core.content_sanitizer import validate_llm_output
                text, _warnings = validate_llm_output(text)
            except Exception:
                pass
            return text, tokens
        
        elif effective_provider == "anthropic":
            from prep.core.model_capabilities import (
                is_parameter_unsupported,
                parse_unsupported_param_from_error,
                record_unsupported_parameter,
                resolve_caps,
            )
            from prep.core.prompt_budget import ALWAYS_REASONING_MIN_OUTPUT

            self._thread_local.last_response_meta = {}
            caps = resolve_caps(
                self.endpoint_id, self.model,
                provider=self.provider, endpoint_url=self.endpoint_url,
            )
            ep_key = self.endpoint_id or self.endpoint_url
            messages = []
            messages.append({"role": "user", "content": prompt})

            # Thinking tokens count against max_tokens, and this branch never switches
            # thinking off: Claude Opus 5.5 and Sonnet 5.5 reject ``thinking: disabled``.
            max_tokens = int(num_predict or 0)
            if caps.reasoning.mode == "always":
                max_tokens = max(max_tokens, ALWAYS_REASONING_MIN_OUTPUT)
            if caps.max_output:
                max_tokens = min(max_tokens, caps.max_output)

            payload: Dict[str, Any] = {
                "model": self.model,
                "messages": messages,
                "max_tokens": max_tokens,
            }
            # The Claude 5 models answer a sampling parameter with a 400.
            if caps.accepts_temperature and not is_parameter_unsupported(ep_key, self.model, "temperature"):
                payload["temperature"] = temperature
            # ``output_config.effort`` is an error on Claude Sonnet 4.5 and Haiku 4.5, so it
            # goes only to the models catalogued as always reasoning.
            if caps.reasoning.mode == "always":
                effort = _reasoning_effort_for(
                    caps, think=think, slot=getattr(self, "_model_slot", None), explicit=reasoning_effort,
                )
                if effort:
                    payload["output_config"] = {"effort": effort}
            if system:
                if prompt_cache_key:
                    payload["system"] = [{
                        "type": "text",
                        "text": system,
                        "cache_control": {"type": "ephemeral"},
                    }]
                else:
                    payload["system"] = system

            headers = {
                "Content-Type": "application/json",
                "anthropic-version": "2023-06-01",
            }
            if self.api_key:
                headers["x-api-key"] = self.api_key

            url = f"{self.endpoint_url}/v1/messages"
            t0 = time.monotonic()
            _resp = None
            rate_limit_remaining = None

            def _send_anthropic() -> Any:
                return self._session.post(
                    url, json=payload, headers=headers, timeout=self.timeout,
                )

            resp, retried = self._cloud_request_with_retries(_send_anthropic, allow_400=True)
            if resp.status_code == 400:
                raw_text = getattr(resp, "text", None)
                rejected = parse_unsupported_param_from_error(
                    raw_text if isinstance(raw_text, str) else "",
                    [name for name in payload if name == "temperature"],
                )
                if rejected is None:
                    resp.raise_for_status()
                else:
                    record_unsupported_parameter(ep_key, self.model, rejected)
                    payload.pop(rejected, None)
                    if hasattr(resp, "close"):
                        try:
                            resp.close()
                        except Exception:
                            pass
                    resp, retry_again = self._cloud_request_with_retries(_send_anthropic)
                    retried = retried or retry_again
            srem = resp.headers.get("anthropic-ratelimit-requests-remaining")
            if srem and srem.isdigit():
                rate_limit_remaining = int(srem)

            t1 = time.monotonic()
            wall_time_ms = (t1 - t0) * 1000.0
            # Phase 119 Phase B: success-path headers feed the discovery layer.
            if not retried:
                self._record_throughput(
                    rate_limit_remaining=rate_limit_remaining,
                    headers=dict(resp.headers), status=resp.status_code,
                )
            data = resp.json()

            # Anthropic returns content as a list of blocks
            content_blocks = data.get("content", [])
            text = "".join(b.get("text", "") for b in content_blocks if b.get("type") == "text")
            stop_reason = data.get("stop_reason")
            usage = data.get("usage", {})
            cached_toks = int(usage.get("cache_read_input_tokens", 0) or 0)
            cache_write_toks = int(usage.get("cache_creation_input_tokens", 0) or 0)
            # ``input_tokens`` counts only the input after the last cache breakpoint.
            input_toks = int(usage.get("input_tokens", 0) or 0) + cached_toks + cache_write_toks
            # ``output_tokens`` includes thinking; the details field breaks it out.
            output_toks = int(usage.get("output_tokens", 0) or 0)
            output_details = usage.get("output_tokens_details")
            reasoning_toks = (
                int(output_details.get("thinking_tokens", 0) or 0)
                if isinstance(output_details, dict) else 0
            )
            tokens = input_toks + output_toks
            cost_usd = self._record_telemetry(
                input_toks, output_toks, tokens,
                cached_tokens=cached_toks, reasoning_tokens=reasoning_toks,
            )
            self._thread_local.last_response_meta = {
                "finish_reason": stop_reason,
                "prompt_tokens": input_toks,
                "completion_tokens": output_toks,
                "cached_tokens": cached_toks,
                "reasoning_tokens": reasoning_toks,
                "total_tokens": tokens,
                "model": self.model,
                "provider": self.provider,
                "endpoint_id": self.endpoint_id,
                "streamed": False,
                "cost_usd": cost_usd,
            }
            if stop_reason == "max_tokens" and text.strip():
                _log_answer_cut_at_limit(self.model, max_tokens, output_toks, reasoning_toks, text)
            if stop_reason == "max_tokens" and not text.strip():
                raise LLMOutputTruncatedError(
                    f"Model {self.model} hit stop_reason='max_tokens' with empty content "
                    f"(output_reserve={max_tokens}). Increase output reserve.",
                    finish_reason=str(stop_reason),
                    output_reserve=max_tokens,
                    completion_tokens=output_toks,
                    model=self.model,
                    provider=self.provider,
                )
            
            # CORE: validate output
            try:
                from prep.core.content_sanitizer import validate_llm_output
                text, _warnings = validate_llm_output(text)
            except Exception:
                pass
            return text, tokens

        elif effective_provider == "azure-openai":
            # Azure OpenAI uses deployment-based URLs and api-key header
            messages = []
            if system:
                messages.append({"role": "system", "content": system})
            messages.append({"role": "user", "content": prompt})

            payload = {
                "messages": messages,
                "temperature": temperature,
                "max_tokens": num_predict,
            }
            if response_schema:
                payload["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {
                        "name": "structured_response",
                        "schema": response_schema,
                        "strict": True,
                    },
                }

            headers = {"Content-Type": "application/json"}
            if self.api_key:
                headers["api-key"] = self.api_key

            # Azure uses: https://<resource>.openai.azure.com/openai/deployments/<deployment>/chat/completions?api-version=...
            url = f"{self.endpoint_url}/openai/deployments/{self.model}/chat/completions"
            params = {"api-version": "2024-02-01"}

            resp, retried = self._cloud_request_with_retries(
                lambda: self._session.post(
                    url, json=payload, headers=headers, params=params,
                    timeout=self.timeout,
                )
            )
            if not retried:
                self._record_throughput(
                    headers=dict(resp.headers), status=resp.status_code,
                )
            data = resp.json()

            choice = data.get("choices", [{}])[0]
            text = choice.get("message", {}).get("content", "")
            usage = data.get("usage", {})
            prompt_toks = usage.get("prompt_tokens", 0)
            comp_toks = usage.get("completion_tokens", 0)
            tokens = prompt_toks + comp_toks
            self._record_telemetry(prompt_toks, comp_toks, tokens)
            
            # CORE: validate output
            try:
                from prep.core.content_sanitizer import validate_llm_output
                text, _warnings = validate_llm_output(text)
            except Exception:
                pass
            return text, tokens

        elif effective_provider == "google":
            self._thread_local.last_response_meta = {}
            # Google Gemini API — uses systemInstruction for system prompts
            contents = [{"role": "user", "parts": [{"text": prompt}]}]

            generation_config = {
                "temperature": temperature,
                "maxOutputTokens": num_predict,
            }
            
            if response_schema:
                generation_config["responseMimeType"] = "application/json"
                generation_config["responseSchema"] = response_schema
            elif json_mode:
                generation_config["responseMimeType"] = "application/json"

            payload: Dict[str, Any] = {
                "contents": contents,
                "generationConfig": generation_config,
            }
            if system:
                payload["systemInstruction"] = {"parts": [{"text": system}]}

            url = f"{self.endpoint_url}/v1beta/models/{self.model}:generateContent"
            params = {"key": self.api_key} if self.api_key else {}
            resp, retried = self._cloud_request_with_retries(
                lambda: self._session.post(
                    url, json=payload, params=params, timeout=self.timeout,
                )
            )
            if not retried:
                self._record_throughput(
                    headers=dict(resp.headers), status=resp.status_code,
                )
            data = resp.json()

            candidates = data.get("candidates", [{}])
            parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
            text = "".join(p.get("text", "") for p in parts)
            finish_reason = candidates[0].get("finishReason") if candidates else None
            usage = data.get("usageMetadata", {})
            prompt_toks = int(usage.get("promptTokenCount", 0) or 0)
            comp_toks = int(usage.get("candidatesTokenCount", 0) or 0)
            cached_toks = int(usage.get("cachedContentTokenCount", 0) or 0)
            reasoning_toks = int(usage.get("thoughtsTokenCount", 0) or 0)
            tokens = prompt_toks + comp_toks
            cost_usd = self._record_telemetry(
                prompt_toks, comp_toks, tokens,
                cached_tokens=cached_toks, reasoning_tokens=reasoning_toks,
            )
            self._thread_local.last_response_meta = {
                "finish_reason": finish_reason,
                "prompt_tokens": prompt_toks,
                "completion_tokens": comp_toks,
                "cached_tokens": cached_toks,
                "reasoning_tokens": reasoning_toks,
                "total_tokens": tokens,
                "model": self.model,
                "provider": self.provider,
                "endpoint_id": self.endpoint_id,
                "streamed": False,
                "cost_usd": cost_usd,
            }
            if finish_reason == "MAX_TOKENS" and text.strip():
                _log_answer_cut_at_limit(self.model, int(num_predict or 0), comp_toks, reasoning_toks, text)
            if finish_reason == "MAX_TOKENS" and not text.strip():
                raise LLMOutputTruncatedError(
                    f"Model {self.model} hit finishReason='MAX_TOKENS' with empty content "
                    f"(output_reserve={num_predict}, thoughtsTokenCount={reasoning_toks}). "
                    "Increase output reserve.",
                    finish_reason=str(finish_reason),
                    output_reserve=num_predict,
                    completion_tokens=comp_toks,
                    reasoning_tokens=reasoning_toks,
                    model=self.model,
                    provider=self.provider,
                )
            # CORE: validate output
            try:
                from prep.core.content_sanitizer import validate_llm_output
                text, _warnings = validate_llm_output(text)
            except Exception:
                pass
            return text, tokens

        else:
            raise ValueError(f"Unsupported LLM provider: {self.provider}")


    def _generate_lmstudio(
        self,
        prompt: str,
        system: Optional[str] = None,
        num_predict: int = 2048,
        json_mode: bool = True,
        temperature: float = 0.1,
        response_schema: Optional[Dict[str, Any]] = None,
        think: Optional[bool] = None,
        max_chars: int = 0,
        num_ctx: Optional[int] = None,
    ) -> Tuple[str, int]:
        """Generate text using LM Studio's native /api/v1/chat endpoint.

        This gives us per-request control over context_length,
        max_output_tokens, and reasoning mode — features not available
        through the OpenAI-compatible /v1/chat/completions path.

        Streams via SSE: message.delta for text, reasoning.delta for
        thinking, chat.end for final stats.
        """
        import requests
        from prep.core.model_readiness import _lmstudio_api_base

        base = _lmstudio_api_base(self.endpoint_url)
        url = f"{base}/chat"

        # Native API uses "input" — string for simple, array for system+user
        if system:
            input_val: Any = [
                {"type": "message", "role": "system", "content": system},
                {"type": "message", "role": "user", "content": prompt},
            ]
        else:
            input_val = prompt

        payload: Dict[str, Any] = {
            "model": self.model,
            "input": input_val,
            "temperature": temperature,
            "stream": False,   # F-59 part 5: must match requests stream=False
            "max_output_tokens": num_predict,
        }

        # Per-request context window — key advantage over OpenAI-compat path
        if num_ctx is not None:
            payload["context_length"] = num_ctx

        # Reasoning mode: "off" | "low" | "medium" | "high" | "on"
        if think is not None:
            payload["reasoning"] = "on" if think else "off"

        # System prompt (simple string form when input is a plain string)
        if system and isinstance(input_val, str):
            payload["system_prompt"] = system

        # F-59 part 4: stream=False to avoid iter_lines() hang (same fix
        # as the Ollama path above — cloud-proxied models don't stream).
        resp = self._session.post(url, json=payload, timeout=(30, self.timeout), stream=False)
        if resp.status_code == 400:
            try:
                err_body = resp.text[:500]
            except Exception:
                err_body = "(could not read body)"
            logger.error(
                "LM Studio native API 400 for model=%s url=%s: %s",
                self.model, url, err_body,
            )
        resp.raise_for_status()

        # Parse SSE response body (no longer streaming)
        monitor = OutputMonitor(max_chars=max_chars) if max_chars else None
        text_parts: list = []
        thinking_parts: list = []
        tokens = 0
        prompt_toks = 0
        comp_toks = 0
        aborted = False
        abort_reason = ""

        for raw_line in resp.content.splitlines():
            if not raw_line:
                continue
            # SSE lines are prefixed with "data: "
            line = _event_stream_text(raw_line)
            if line.startswith("data: "):
                line = line[6:]
            if not line or line == "[DONE]":
                continue

            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue

            event_type = event.get("type", "")

            if event_type == "message.delta":
                content = event.get("content", "")
                text_parts.append(content)
                if monitor and content:
                    should_abort, reason = monitor.feed(content)
                    if should_abort:
                        aborted = True
                        abort_reason = reason
                        logger.warning("OutputMonitor aborted: %s", reason)
                        break

            elif event_type == "reasoning.delta":
                thinking_parts.append(event.get("content", ""))

            elif event_type == "chat.end":
                result = event.get("result", {})
                stats = result.get("stats", {})
                prompt_toks = stats.get("input_tokens", 0)
                comp_toks = stats.get("total_output_tokens", 0)
                tokens = prompt_toks + comp_toks
                # If we didn't get streaming deltas, extract from final result
                if not text_parts:
                    for item in result.get("output", []):
                        if item.get("type") == "message":
                            text_parts.append(item.get("content", ""))
                        elif item.get("type") == "reasoning":
                            thinking_parts.append(item.get("content", ""))
                break

            elif event_type == "error":
                error_info = event.get("error", {})
                raise RuntimeError(
                    f"LM Studio error: {error_info.get('message', 'unknown')} "
                    f"(type={error_info.get('type', '?')})"
                )

        resp.close()
        text = "".join(text_parts)
        thinking = "".join(thinking_parts)

        # Handle repetition abort
        if aborted and monitor:
            text = monitor.truncate_to_good_content()
            logger.info("Truncated output from %d to %d chars (%s)",
                        len(monitor.buffer), len(text), abort_reason)

        # Merge thinking + response (same logic as Ollama path)
        if thinking and not text:
            text = thinking
        elif thinking and text:
            text = f"<think>{thinking}</think>{text}"

        # Record LM Studio token usage
        if tokens > 0:
            self._record_telemetry(prompt_toks, comp_toks, tokens)

        return text, tokens

    def is_available(self) -> bool:
        """Check if the endpoint is reachable."""
        import requests
        try:
            if self.provider == "lm-studio":
                from prep.core.model_readiness import lmstudio_server_reachable
                return lmstudio_server_reachable(self.endpoint_url)
            elif self.provider == "ollama":
                resp = self._session.get(f"{self.endpoint_url}/api/tags", timeout=5)
                return resp.status_code == 200
            elif self.provider in ("openai", "openai-compatible"):
                headers = {}
                if self.api_key:
                    headers["Authorization"] = f"Bearer {self.api_key}"
                base = _normalize_openai_v1_base(self.endpoint_url)
                resp = self._session.get(f"{base}/models", headers=headers, timeout=5)
                return resp.status_code == 200
            elif self.provider == "anthropic":
                headers = {"anthropic-version": "2023-06-01"}
                if self.api_key:
                    headers["x-api-key"] = self.api_key
                base = _normalize_openai_v1_base(self.endpoint_url)
                resp = self._session.get(f"{base}/models", headers=headers, timeout=5)
                return resp.status_code == 200
            elif self.provider == "google":
                params = {"key": self.api_key} if self.api_key else {}
                resp = self._session.get(f"{self.endpoint_url}/v1beta/models", params=params, timeout=5)
                return resp.status_code == 200
            elif self.provider == "azure-openai":
                headers = {}
                if self.api_key:
                    headers["api-key"] = self.api_key
                url = f"{self.endpoint_url}/openai/deployments?api-version=2024-02-01"
                resp = self._session.get(url, headers=headers, timeout=5)
                return resp.status_code == 200
            elif self.provider in ("claude-cli", "claude_cli", "claude-code"):
                import shutil

                return shutil.which("claude") is not None
            return False
        except Exception:
            return False

    def _generate_claude_cli(
        self,
        prompt: str,
        *,
        system: Optional[str] = None,
        json_mode: bool = True,
        max_chars: int = 0,
    ) -> Tuple[str, int]:
        """Invokes the ``claude`` CLI in an isolated hook-free subprocess environment."""
        import json as _json
        import shutil
        import subprocess

        from prep.core.claude_cli_env import isolated_claude_subprocess_kwargs

        binary = shutil.which("claude")
        if binary is None:
            raise RuntimeError("Claude CLI ('claude') is not installed or not on PATH")

        iso = isolated_claude_subprocess_kwargs(oauth_token=self.api_key or None)
        cmd: list[str] = [
            binary,
            "-p",
            "--output-format",
            "json",
            "--no-session-persistence",
            "--setting-sources",
            "",
        ]
        if self.model and self.model not in ("default", "claude-cli"):
            cmd.extend(["--model", self.model])
        effective_system = system or ""
        if json_mode:
            json_directive = "Respond with valid JSON only, without markdown prose."
            effective_system = f"{effective_system}\n\n{json_directive}".strip()
        if effective_system:
            cmd.extend(["--system-prompt", effective_system])

        effective_prompt = prompt
        proc = subprocess.run(
            cmd,
            input=effective_prompt,
            text=True,
            capture_output=True,
            cwd=iso["cwd"],
            env=iso["env"],
            timeout=self.timeout,
            check=False,
        )
        if proc.returncode != 0:
            stderr_tail = (proc.stderr or proc.stdout or "").strip()[:400]
            raise RuntimeError(f"claude CLI exited with status {proc.returncode}: {stderr_tail}")

        raw_out = (proc.stdout or "").strip()
        text = raw_out
        tokens = (len(effective_prompt) + len(raw_out)) // 4
        try:
            parsed = _json.loads(raw_out)
            if isinstance(parsed, dict):
                if isinstance(parsed.get("result"), str):
                    text = parsed["result"]
                usage = parsed.get("usage")
                if isinstance(usage, dict):
                    inp = (
                        int(usage.get("input_tokens") or 0)
                        + int(usage.get("cache_read_input_tokens") or 0)
                        + int(usage.get("cache_creation_input_tokens") or 0)
                    )
                    out_tok = int(usage.get("output_tokens") or 0)
                    if inp + out_tok > 0:
                        tokens = inp + out_tok
        except (_json.JSONDecodeError, TypeError, ValueError):
            pass

        return text, tokens

    def unload(self) -> bool:
        """Unload the model from VRAM to free memory.

        For Ollama: sends a generate request with keep_alive=0.
        For LM Studio: uses the native /api/v1/models/unload endpoint.
        For cloud providers: no-op (no VRAM management needed).

        Returns True if the unload request was accepted."""
        import requests
        
        if self.always_on:
            logger.info("Skipping unload for %s (always_on=True)", self.model)
            return True

        if self.provider == "lm-studio":
            from prep.core.model_readiness import lmstudio_unload
            return lmstudio_unload(self.endpoint_url, self.model)

        if self.provider != "ollama":
            return True  # No-op for cloud providers

        try:
            resp = self._session.post(
                f"{self.endpoint_url}/api/generate",
                json={
                    "model": self.model,
                    "prompt": "",
                    "keep_alive": 0,
                    "stream": False,
                },
                timeout=10,
            )
            if resp.status_code == 200:
                logger.info("Unloaded model %s from VRAM", self.model)
                return True
            logger.warning("Unload request for %s returned %d", self.model, resp.status_code)
            return False
        except Exception as e:
            logger.warning("Failed to unload model %s: %s", self.model, e)
            return False
