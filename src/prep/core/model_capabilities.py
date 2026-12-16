"""Unified Model Capabilities Resolver & Runtime Learner (Phase 155A).

Single source of truth for per-(endpoint, model) capabilities:
- ``context_window``, ``effective_context``, ``max_output``
- ``is_local`` (delegated strictly to ``provider_profile.resolve_provider_profile``)
- ``reasoning`` (``none`` | ``optional`` | ``always`` + supported effort levels)
- ``structured_output`` and ``is_chat_model``
- Pricing (``price_in``, ``price_cached_in``, ``price_out`` in USD per 1M tokens)
- Org/provider rate limits (``rpm``, ``input_tpm``, ``output_tpm``, ``total_tpm``,
  ``concurrent_requests``, ``concurrent_input_tokens``)

Resolution precedence per field (first hit wins):
1. Per-model user override on endpoint (``endpoint["model_overrides"][model]``)
2. Per-model listing entry on endpoint (``endpoint["models"]``)
3. Endpoint-level override (``endpoint["context_window"]`` / ``context_length``)
4. Runtime learned limit from an HTTP 400 error (``provider_error``)
5. Legacy ``llm_config["model_context_cache"][model]`` listing fallback
6. Bundled catalog (``src/prep/data/model_capabilities_catalog.json``)
7. Unknown (``None``, source ``"unknown"``). Never defaults to 262,144.
"""
from __future__ import annotations

import functools
import logging
import re
import threading
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Optional
import json

logger = logging.getLogger(__name__)

_CATALOG_PATH = Path(__file__).resolve().parents[1] / "data" / "model_capabilities_catalog.json"

CapabilitySource = Literal[
    "override",
    "provider_error",
    "listing",
    "catalog",
    "unknown",
]
ReasoningMode = Literal["none", "optional", "always", "unknown"]

_EFFORT_ORDER = ("none", "minimal", "low", "medium", "high", "max")
_EFFORT_RANK = {name: idx for idx, name in enumerate(_EFFORT_ORDER)}

_OLLAMA_CLOUD_OUTPUT_CAP = 16_384

_lock = threading.Lock()
_runtime_context_limits: dict[tuple[str, str], int] = {}
_runtime_unsupported_params: dict[tuple[str, str], set[str]] = {}
_logged_unknown_windows: set[tuple[str, str]] = set()
_calibrated_chars_per_token: dict[str, float] = {}


@dataclass(frozen=True)
class ReasoningCapability:
    """Reasoning behaviour and accepted ``reasoning_effort`` levels."""

    mode: ReasoningMode = "unknown"
    supported_efforts: tuple[str, ...] = ()
    default_effort: str | None = None
    # The lowest effort to send. Set where the API accepts a lower one that does not work:
    # subq-savant-1.4 at ``low`` ends about one turn in four with no answer text.
    min_effort: str | None = None


@dataclass(frozen=True)
class RateLimitSpec:
    """Known rate limits for an endpoint/model pair."""

    rpm: int | None = None
    total_tpm: int | None = None
    input_tpm: int | None = None
    output_tpm: int | None = None
    concurrent_requests: int | None = None
    concurrent_input_tokens: int | None = None


@dataclass(frozen=True)
class ModelCapabilities:
    """Resolved capabilities for one ``(endpoint, model)`` target."""

    endpoint_id: str | None
    model: str
    provider: str
    is_local: bool
    context_window: int | None = None
    effective_context: int | None = None
    max_output: int | None = None
    reasoning: ReasoningCapability = field(default_factory=ReasoningCapability)
    structured_output: bool | None = None
    is_chat_model: bool = True
    accepts_temperature: bool = True
    price_in: float | None = None
    price_cached_in: float | None = None
    price_out: float | None = None
    rate_limits: RateLimitSpec = field(default_factory=RateLimitSpec)
    sources: dict[str, CapabilitySource] = field(default_factory=dict)

    @property
    def effective_window(self) -> int | None:
        """Usable context window considering optional user cap."""
        if self.effective_context and self.context_window:
            return min(self.effective_context, self.context_window)
        return self.effective_context or self.context_window

    @property
    def context_source(self) -> CapabilitySource:
        return self.sources.get("context_window", "unknown")


# ── Catalog loading & lookup ─────────────────────────────────────────


@functools.lru_cache(maxsize=1)
def load_capabilities_catalog() -> dict[str, Any]:
    """Read ``model_capabilities_catalog.json`` once per process."""
    try:
        data = json.loads(_CATALOG_PATH.read_text(encoding="utf-8"))
    except Exception as exc:
        logger.warning("model_capabilities: cannot read %s: %s", _CATALOG_PATH, exc)
        return {}
    return data if isinstance(data, dict) else {}


def _normalize_model_key(model: str) -> str:
    m = (model or "").strip().lower()
    if "/" in m:
        # e.g. "anthropic/claude-4.6-sonnet" or "models/gemini-2.5-pro"
        m = m.split("/")[-1]
    if m.endswith(":cloud"):
        m = m[:-6]
    return m.strip()


def _catalog_entry(model: str) -> dict[str, Any] | None:
    catalog = load_capabilities_catalog()
    models = catalog.get("models") or {}
    aliases = catalog.get("aliases") or {}
    raw = (model or "").strip().lower()
    norm = _normalize_model_key(model)

    for candidate in (raw, norm):
        if not candidate:
            continue
        if candidate in aliases:
            target = str(aliases[candidate]).lower()
            if target in models and isinstance(models[target], dict):
                return models[target]
        if candidate in models and isinstance(models[candidate], dict):
            return models[candidate]

    # Longest matching prefix wins; catalog prefixes are also ordered most-specific first.
    prefixes = catalog.get("prefixes") or []
    best_ref: str | None = None
    best_len = -1
    for item in prefixes:
        if not isinstance(item, dict):
            continue
        pref = str(item.get("prefix") or "").lower()
        ref = str(item.get("ref") or "").lower()
        if pref and ref and norm.startswith(pref) and len(pref) > best_len:
            best_len = len(pref)
            best_ref = ref
    if best_ref and best_ref in models and isinstance(models[best_ref], dict):
        return models[best_ref]
    return None


# ── Helpers for normalization ────────────────────────────────────────


def _pos_int(val: Any) -> int | None:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)) and val > 0:
        return int(val)
    if isinstance(val, str):
        s = val.strip()
        if s.isdigit() and int(s) > 0:
            return int(s)
    return None


def _nonneg_int(val: Any) -> int | None:
    if isinstance(val, bool) or val is None:
        return None
    if isinstance(val, (int, float)) and val >= 0:
        return int(val)
    if isinstance(val, str):
        s = val.strip()
        if s.isdigit():
            return int(s)
    return None


def _pos_float(val: Any) -> float | None:
    if isinstance(val, bool) or val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if f >= 0.0 else None


def normalize_price_per_1m(raw: Any) -> float | None:
    """Convert numeric per-1M pricing OR OpenRouter per-token string pricing to USD per 1M.

    OpenRouter encodes ``pricing.prompt`` as strings like ``"0.000003"`` ($/token)
    which equal ``$3.00 / 1M`` when multiplied by ``1_000_000``. Values given as
    numeric floats >= 0.005 (or from our catalog / per-1M fields) are already USD/1M.
    """
    if isinstance(raw, str):
        val = _pos_float(raw)
        if val is None:
            return None
        # OpenRouter per-token strings are <= 0.001 even for $1000/1M models.
        return round(val * 1_000_000.0, 6) if 0 < val < 0.01 else round(val, 6)
    val = _pos_float(raw)
    if val is None:
        return None
    if 0 < val < 0.001:
        return round(val * 1_000_000.0, 6)
    return round(val, 6)


def raise_to_min_effort(effort: str | None, min_effort: str | None) -> str | None:
    """Return ``effort``, or ``min_effort`` when ``effort`` ranks below it.

    An effort this module cannot rank (``xhigh``) is returned unchanged.
    """
    if not effort or not min_effort:
        return effort
    rank, floor = _EFFORT_RANK.get(effort), _EFFORT_RANK.get(min_effort)
    if rank is None or floor is None:
        return effort
    return min_effort if rank < floor else effort


def clamp_reasoning_effort(desired: str, supported: Sequence[str]) -> str | None:
    """Clamp ``desired`` to the nearest value in ``supported``.

    Never emits ``"none"`` unless ``"none"`` is explicitly present in ``supported``.
    Returns ``None`` if ``supported`` is empty or ``desired`` is empty.
    """
    want = (desired or "").strip().lower()
    if not want or not supported:
        return None
    clean_supported = [str(s).strip().lower() for s in supported if str(s).strip()]
    if not clean_supported:
        return None
    if want in clean_supported:
        return want
    want_rank = _EFFORT_RANK.get(want)
    if want_rank is None:
        return clean_supported[0]
    best = clean_supported[0]
    best_dist = 999
    for candidate in clean_supported:
        if candidate == "none" and want != "none":
            continue
        rank = _EFFORT_RANK.get(candidate)
        if rank is None:
            continue
        # Prefer conservative (lower) effort on tie when clamping "none" -> "low".
        dist = abs(rank - want_rank)
        if dist < best_dist:
            best_dist = dist
            best = candidate
    return best


# ── Runtime error parsing & cache ────────────────────────────────────


def _runtime_key(endpoint_key: str | None, model: str) -> tuple[str, str]:
    return (str(endpoint_key or "").strip().lower(), (model or "").strip().lower())


def record_provider_context_limit(
    endpoint_key: str | None, model: str, limit: int,
) -> None:
    """Cache an authoritative max context window extracted from a provider HTTP 400."""
    if not model or limit <= 0:
        return
    with _lock:
        _runtime_context_limits[_runtime_key(endpoint_key, model)] = int(limit)


def get_runtime_context_limit(endpoint_key: str | None, model: str) -> int | None:
    with _lock:
        exact = _runtime_context_limits.get(_runtime_key(endpoint_key, model))
        if exact is not None:
            return exact
        if endpoint_key:
            return _runtime_context_limits.get(_runtime_key("", model))
        return None


def record_unsupported_parameter(
    endpoint_key: str | None, model: str, param_name: str,
) -> None:
    """Remember that ``(endpoint_key, model)`` rejected ``param_name`` with HTTP 400."""
    if not param_name:
        return
    key = _runtime_key(endpoint_key, model)
    with _lock:
        bucket = _runtime_unsupported_params.setdefault(key, set())
        bucket.add(param_name.strip().lower())


def is_parameter_unsupported(
    endpoint_key: str | None, model: str, param_name: str,
) -> bool:
    param = (param_name or "").strip().lower()
    if not param:
        return False
    with _lock:
        if param in _runtime_unsupported_params.get(_runtime_key(endpoint_key, model), ()):
            return True
        if endpoint_key:
            return param in _runtime_unsupported_params.get(_runtime_key("", model), ())
        return False


def clear_runtime_overrides() -> None:
    """Reset runtime learned parameters, limits, token ratios, and warning dedupe (tests)."""
    with _lock:
        _runtime_context_limits.clear()
        _runtime_unsupported_params.clear()
        _logged_unknown_windows.clear()
        _calibrated_chars_per_token.clear()


_CTX_ERROR_PATTERNS = (
    re.compile(r"maximum\s+context\s+(?:length|window)\s*(?:is|of|:)?\s*(\d[\d,]*)", re.IGNORECASE),
    re.compile(r"context_length_exceeded[^.\n]*?(?:limit|max(?:imum)?)\s*(?:is|of|:)?\s*(\d[\d,]*)", re.IGNORECASE),
    re.compile(r"exceeds?\s+(?:the\s+)?(?:model'?s?\s+)?(?:max(?:imum)?\s+)?context\s+(?:length|window|limit)\s*(?:of\s*)?(\d[\d,]*)", re.IGNORECASE),
)


def parse_context_limit_from_error(body_text: str) -> int | None:
    """Extract numeric context limit from a provider HTTP 400 error body, if present."""
    if not body_text:
        return None
    for pat in _CTX_ERROR_PATTERNS:
        m = pat.search(body_text)
        if m:
            raw = m.group(1).replace(",", "")
            if raw.isdigit() and int(raw) >= 1024:
                return int(raw)
    return None


_UNSUPPORTED_PARAM_HINTS = (
    "unsupported",
    "unknown parameter",
    "unrecognized request argument",
    "extra_forbidden",
    "not permitted",
    "not supported",
    "invalid parameter",
    "does not support",
    "use 'max_completion_tokens'",
    'use "max_completion_tokens"',
)


# A 400 that names one of these is answered by leaving the parameter out, whatever the
# wording of the error: the provider's own default applies. Providers reject a value
# ("may only be set to 1") as often as the parameter itself, so the hint words above are
# not required for these.
_DROPPED_WHEN_NAMED = frozenset({"temperature"})


def parse_unsupported_param_from_error(
    body_text: str,
    sent_params: Iterable[str],
) -> str | None:
    """Identify an optional request parameter rejected in an HTTP 400 body."""
    if not body_text:
        return None
    lower = body_text.lower()
    # Hint words, or a JSON {"error": {"param": "..."}} field (unsupported_value,
    # invalid_request_error).
    hinted = any(hint in lower for hint in _UNSUPPORTED_PARAM_HINTS) or "param" in lower

    candidates = [str(p) for p in sent_params if str(p) in (
        "reasoning_effort",
        "prompt_cache_key",
        "stream_options",
        "response_format",
        "max_tokens",
        "max_completion_tokens",
        "temperature",
    )]
    if not hinted:
        candidates = [p for p in candidates if p in _DROPPED_WHEN_NAMED]
    if not candidates:
        return None

    # First check structured JSON error field "param" if body is JSON.
    try:
        parsed = json.loads(body_text)
        if isinstance(parsed, dict):
            err = parsed.get("error") if isinstance(parsed.get("error"), dict) else parsed
            err_param = str(err.get("param") or "").strip().lower()
            if err_param in candidates:
                return err_param
    except Exception:
        pass

    for param in candidates:
        # Match quoted or word-boundary occurrence of the exact parameter name.
        if re.search(rf"(?<![a-z0-9_]){re.escape(param)}(?![a-z0-9_])", lower):
            return param
    return None


# ── Token estimation & ratio calibration ─────────────────────────────


def record_token_ratio(model: str, chars: int, prompt_tokens: int) -> None:
    """Update per-model chars-per-token EMA from an actual API ``prompt_tokens`` usage."""
    if not model or chars < 500 or prompt_tokens <= 0:
        return
    observed = chars / float(prompt_tokens)
    clamped = max(2.0, min(6.0, observed))
    key = _normalize_model_key(model)
    with _lock:
        prev = _calibrated_chars_per_token.get(key, 4.0)
        _calibrated_chars_per_token[key] = 0.7 * prev + 0.3 * clamped


def chars_per_token_for_model(model: str = "") -> float:
    key = _normalize_model_key(model)
    if not key:
        return 4.0
    with _lock:
        return _calibrated_chars_per_token.get(key, 4.0)


def estimate_tokens(text: str, model: str = "") -> int:
    """Single shared token estimator using per-model calibrated chars/token (default 4.0)."""
    if not text:
        return 0
    cpt = chars_per_token_for_model(model)
    return max(1, int(len(text) / cpt))


# ── Locality + capability resolution ─────────────────────────────────


def _load_ui_config_safe() -> Mapping[str, Any]:
    try:
        from prep.server import _load_ui_config
        cfg = _load_ui_config()
        return cfg if isinstance(cfg, Mapping) else {}
    except Exception:
        return {}


def _find_endpoint(
    ui_cfg: Mapping[str, Any],
    endpoint_id: str | None,
) -> Mapping[str, Any] | None:
    if not endpoint_id:
        return None
    llm_cfg = ui_cfg.get("llm_config")
    if not isinstance(llm_cfg, Mapping):
        return None
    for ep in llm_cfg.get("saved_endpoints") or ():
        if isinstance(ep, Mapping) and ep.get("id") == endpoint_id:
            return ep
    return None


def _find_listed_model(endpoint: Mapping[str, Any] | None, model: str) -> Mapping[str, Any] | None:
    if not endpoint or not model:
        return None
    for entry in endpoint.get("models") or ():
        if not isinstance(entry, Mapping):
            continue
        name = str(entry.get("name") or entry.get("model") or entry.get("id") or "")
        if name == model:
            return entry
    return None


def _is_local_target(
    provider: str,
    endpoint_url: str,
    model: str,
    endpoint: Mapping[str, Any] | None,
) -> bool:
    if isinstance(endpoint, Mapping) and "remote" in endpoint and endpoint["remote"] is not None:
        return not bool(endpoint["remote"])
    if ":cloud" in (model or "").lower():
        return False
    eff_provider = (provider or "").strip().lower()
    if not eff_provider and not endpoint_url:
        return True
    try:
        from prep.services.pipeline.provider_profile import resolve_provider_profile
        profile = resolve_provider_profile({"provider": eff_provider or "ollama", "url": endpoint_url})
        return profile.capacity_model == "local"
    except Exception:
        return eff_provider in ("ollama", "lm-studio")


def _extract_listing_window(listed: Mapping[str, Any]) -> int | None:
    for key in ("context_tokens", "context_window", "context_length", "max_context_length", "input_token_limit", "inputTokenLimit"):
        val = _pos_int(listed.get(key))
        if val is not None:
            return val
    top = listed.get("top_provider")
    if isinstance(top, Mapping):
        val = _pos_int(top.get("context_length"))
        if val is not None:
            return val
    return None


def _extract_listing_max_output(listed: Mapping[str, Any]) -> int | None:
    for key in ("max_output_tokens", "max_output", "output_limit", "outputTokenLimit", "max_completion_tokens"):
        val = _nonneg_int(listed.get(key))
        if val is not None:
            return val
    top = listed.get("top_provider")
    if isinstance(top, Mapping):
        val = _nonneg_int(top.get("max_completion_tokens"))
        if val is not None:
            return val
    return None


def _extract_pricing(mapping: Mapping[str, Any]) -> tuple[float | None, float | None, float | None]:
    p_in = normalize_price_per_1m(mapping.get("price_in"))
    p_cached = normalize_price_per_1m(mapping.get("price_cached_in"))
    p_out = normalize_price_per_1m(mapping.get("price_out"))
    pricing = mapping.get("pricing")
    if isinstance(pricing, Mapping):
        if p_in is None:
            p_in = normalize_price_per_1m(pricing.get("prompt") if "prompt" in pricing else pricing.get("input"))
        if p_cached is None:
            p_cached = normalize_price_per_1m(pricing.get("input_cache_read") if "input_cache_read" in pricing else pricing.get("cached_input"))
        if p_out is None:
            p_out = normalize_price_per_1m(pricing.get("completion") if "completion" in pricing else pricing.get("output"))
    return p_in, p_cached, p_out


def resolve_caps(
    endpoint_id: str | None,
    model: str,
    *,
    provider: str = "",
    endpoint_url: str = "",
    endpoint: Mapping[str, Any] | None = None,
    ui_config: Mapping[str, Any] | None = None,
) -> ModelCapabilities:
    """Resolve unified capabilities for ``(endpoint_id, model)``."""
    cfg = ui_config if ui_config is not None else _load_ui_config_safe()
    ep = endpoint if endpoint is not None else _find_endpoint(cfg, endpoint_id)

    eff_provider = (provider or (str(ep.get("provider") or "") if isinstance(ep, Mapping) else "")).strip().lower()
    eff_url = (endpoint_url or (str(ep.get("url") or ep.get("base_url") or "") if isinstance(ep, Mapping) else "")).strip()
    is_local = _is_local_target(eff_provider, eff_url, model, ep)

    sources: dict[str, CapabilitySource] = {}
    override_entry: Mapping[str, Any] = {}
    if isinstance(ep, Mapping):
        mo = ep.get("model_overrides")
        if isinstance(mo, Mapping) and isinstance(mo.get(model), Mapping):
            override_entry = mo[model]
    listed = _find_listed_model(ep, model) or {}
    cat = _catalog_entry(model) or {}

    # 1) context_window
    context_window: int | None = None
    ctx_source: CapabilitySource = "unknown"
    if (w := _pos_int(override_entry.get("context_window") or override_entry.get("context_length") or override_entry.get("context_tokens"))) is not None:
        context_window, ctx_source = w, "override"
    elif (w := _extract_listing_window(listed)) is not None:
        context_window, ctx_source = w, "listing"
    elif isinstance(ep, Mapping) and (w := _pos_int(ep.get("context_window") or ep.get("context_length") or ep.get("context_tokens"))) is not None:
        context_window, ctx_source = w, "override"
    elif (w := get_runtime_context_limit(endpoint_id or eff_url, model)) is not None:
        context_window, ctx_source = w, "provider_error"
    else:
        llm_cfg = cfg.get("llm_config") if isinstance(cfg, Mapping) else {}
        cache = llm_cfg.get("model_context_cache") if isinstance(llm_cfg, Mapping) else {}
        if isinstance(cache, Mapping) and (w := _pos_int(cache.get(model))) is not None:
            context_window, ctx_source = w, "listing"
        elif (w := _pos_int(cat.get("context_window"))) is not None:
            context_window, ctx_source = w, "catalog"
    sources["context_window"] = ctx_source

    if context_window is None and model:
        log_key = (str(endpoint_id or eff_url or eff_provider), model.lower())
        with _lock:
            already = log_key in _logged_unknown_windows
            if not already:
                _logged_unknown_windows.add(log_key)
        if not already:
            logger.info(
                "Context window unknown for (%s, %s) — stages will use conservative floors",
                endpoint_id or eff_provider or "default", model,
            )

    # 2) effective_context (optional user cap)
    effective_context = _pos_int(override_entry.get("effective_context"))
    if effective_context is None and isinstance(ep, Mapping):
        effective_context = _pos_int(ep.get("effective_context"))
    if effective_context is not None:
        sources["effective_context"] = "override"

    # 3) max_output
    max_output: int | None = None
    out_source: CapabilitySource = "unknown"
    if (mo_out := _nonneg_int(override_entry.get("max_output") or override_entry.get("max_output_tokens"))) is not None:
        max_output, out_source = mo_out, "override"
    elif (li_out := _extract_listing_max_output(listed)) is not None:
        max_output, out_source = li_out, "listing"
    elif (ca_out := _nonneg_int(cat.get("max_output"))) is not None:
        max_output, out_source = ca_out, "catalog"

    # Ollama Cloud server-side hard 16K cap unless disabled in advanced settings.
    if eff_provider == "ollama" and ":cloud" in (model or "").lower() and out_source != "override":
        enforce_safety = True
        try:
            from prep.server import get_advanced_llm_settings
            enforce_safety = bool(get_advanced_llm_settings().get("enforce_cloud_token_safety", True))
        except Exception:
            pass
        if enforce_safety and (max_output is None or max_output > _OLLAMA_CLOUD_OUTPUT_CAP):
            max_output = _OLLAMA_CLOUD_OUTPUT_CAP
            if out_source == "unknown":
                out_source = "catalog"
    sources["max_output"] = out_source

    # 4) reasoning
    reasoning = ReasoningCapability()
    r_source: CapabilitySource = "unknown"
    raw_r = override_entry.get("reasoning") or listed.get("reasoning") or cat.get("reasoning")
    if override_entry.get("reasoning"):
        r_source = "override"
    elif listed.get("reasoning"):
        r_source = "listing"
    elif cat.get("reasoning"):
        r_source = "catalog"
    if isinstance(raw_r, Mapping):
        mode = str(raw_r.get("mode") or "unknown").lower()
        if mode not in ("none", "optional", "always", "unknown"):
            mode = "unknown"
        efforts = tuple(str(e).lower() for e in (raw_r.get("supported_efforts") or ()) if str(e).strip())
        default_eff = str(raw_r.get("default_effort")).lower() if raw_r.get("default_effort") else None
        min_eff = str(raw_r.get("min_effort")).lower() if raw_r.get("min_effort") else None
        reasoning = ReasoningCapability(
            mode=mode,  # type: ignore[arg-type]
            supported_efforts=efforts,
            default_effort=default_eff,
            min_effort=min_eff,
        )
    sources["reasoning"] = r_source

    # 5) structured_output + is_chat_model
    structured_output: bool | None = None
    if "structured_output" in override_entry:
        structured_output = bool(override_entry["structured_output"])
        sources["structured_output"] = "override"
    elif isinstance(listed.get("supported_parameters"), Sequence) and not isinstance(listed.get("supported_parameters"), str):
        params_lower = {str(p).lower() for p in listed["supported_parameters"]}
        structured_output = "structured_outputs" in params_lower or "response_format" in params_lower
        sources["structured_output"] = "listing"
    elif "structured_output" in listed:
        structured_output = bool(listed["structured_output"])
        sources["structured_output"] = "listing"
    elif "structured_output" in cat:
        structured_output = bool(cat["structured_output"])
        sources["structured_output"] = "catalog"
    else:
        sources["structured_output"] = "unknown"

    is_chat_model = True
    if "is_chat_model" in override_entry:
        is_chat_model = bool(override_entry["is_chat_model"])
    elif "is_chat_model" in listed:
        is_chat_model = bool(listed["is_chat_model"])
    elif "is_chat_model" in cat:
        is_chat_model = bool(cat["is_chat_model"])

    accepts_temperature = True
    for known in (override_entry, listed, cat):
        if "accepts_temperature" in known:
            accepts_temperature = bool(known["accepts_temperature"])
            break

    # 6) pricing
    explicit_local = (
        is_local
        and (
            eff_provider in ("ollama", "lm-studio")
            or bool(eff_url)
            or ep is not None
        )
    )
    if explicit_local:
        price_in, price_cached_in, price_out = 0.0, 0.0, 0.0
        sources["pricing"] = "override" if ep is not None else "catalog"
    else:
        o_in, o_cached, o_out_p = _extract_pricing(override_entry)
        l_in, l_cached, l_out_p = _extract_pricing(listed)
        c_in, c_cached, c_out_p = _extract_pricing(cat)
        price_in = o_in if o_in is not None else (l_in if l_in is not None else c_in)
        price_cached_in = o_cached if o_cached is not None else (l_cached if l_cached is not None else c_cached)
        price_out = o_out_p if o_out_p is not None else (l_out_p if l_out_p is not None else c_out_p)
        if o_in is not None or o_out_p is not None:
            sources["pricing"] = "override"
        elif l_in is not None or l_out_p is not None:
            sources["pricing"] = "listing"
        elif c_in is not None or c_out_p is not None:
            sources["pricing"] = "catalog"
        else:
            sources["pricing"] = "unknown"

    # 7) rate_limits
    rl_src: Mapping[str, Any] = {}
    if isinstance(override_entry.get("rate_limits"), Mapping):
        rl_src = override_entry["rate_limits"]
        sources["rate_limits"] = "override"
    elif isinstance(listed.get("rate_limits"), Mapping):
        rl_src = listed["rate_limits"]
        sources["rate_limits"] = "listing"
    elif isinstance(ep, Mapping) and isinstance(ep.get("rate_limits"), Mapping):
        rl_src = ep["rate_limits"]
        sources["rate_limits"] = "override"
    elif isinstance(cat.get("rate_limits"), Mapping):
        rl_src = cat["rate_limits"]
        sources["rate_limits"] = "catalog"
    else:
        sources["rate_limits"] = "unknown"

    rate_limits = RateLimitSpec(
        rpm=_pos_int(rl_src.get("rpm")),
        total_tpm=_pos_int(rl_src.get("total_tpm")),
        input_tpm=_pos_int(rl_src.get("input_tpm")),
        output_tpm=_pos_int(rl_src.get("output_tpm")),
        concurrent_requests=_pos_int(rl_src.get("concurrent_requests")),
        concurrent_input_tokens=_pos_int(rl_src.get("concurrent_input_tokens")),
    )

    return ModelCapabilities(
        endpoint_id=endpoint_id,
        model=model,
        provider=eff_provider,
        is_local=is_local,
        context_window=context_window,
        effective_context=effective_context,
        max_output=max_output,
        reasoning=reasoning,
        structured_output=structured_output,
        is_chat_model=is_chat_model,
        accepts_temperature=accepts_temperature,
        price_in=price_in,
        price_cached_in=price_cached_in,
        price_out=price_out,
        rate_limits=rate_limits,
        sources=sources,
    )
