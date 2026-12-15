"""Shared-prefix prompt cache coordination & streaming leader-warm gate.

When a multi-worker stage fans out N parallel calls over the same large repo or
subsystem prefix, worker #1 warms the provider's prompt KV cache and releases
workers #2..N as soon as the first streamed response chunk arrives (indicating
prefill finished and the KV cache prefix is live).

Safe with mock/stub ``llm.generate`` functions whose signatures do not accept
``prompt_cache_key`` or ``on_first_chunk``.
"""
from __future__ import annotations

import hashlib
import inspect
import threading
import time
from typing import Any, Callable, Optional


def make_cache_key(stage: str, project_id: str, prefix_text: str) -> str:
    """Build a deterministic stable prompt-cache key for a shared prefix."""
    digest = hashlib.sha256((prefix_text or "").encode("utf-8", errors="replace")).hexdigest()[:16]
    proj = (project_id or "default").strip() or "default"
    st = (stage or "stage").strip() or "stage"
    return f"prep:{st}:{proj}:{digest}"


def _accepted_kwargs(fn: Any) -> Optional[set[str]]:
    """Return accepted parameter names, or None when *fn* accepts **kwargs."""
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        return set()
    names: set[str] = set()
    for name, param in sig.parameters.items():
        if param.kind == inspect.Parameter.VAR_KEYWORD:
            return None
        if param.kind in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY):
            names.add(name)
    return names


def call_llm_with_cache(
    llm: Any,
    *args: Any,
    prompt_cache_key: Optional[str] = None,
    on_first_chunk: Optional[Callable[[], None]] = None,
    **kwargs: Any,
) -> Any:
    """Invoke ``llm.generate`` forwarding cache/stream hooks only if supported.

    If *on_first_chunk* is supplied and the underlying ``generate`` implementation
    does not accept ``on_first_chunk`` (e.g. a unit-test mock), it is invoked
    in a ``finally`` block after the leader call completes so waiters never stall.
    """
    gen_fn = getattr(llm, "generate")
    accepted = _accepted_kwargs(gen_fn)

    call_kwargs = dict(kwargs)
    if prompt_cache_key and (accepted is None or "prompt_cache_key" in accepted):
        call_kwargs["prompt_cache_key"] = prompt_cache_key

    forwarded_first_chunk = False
    if on_first_chunk is not None and (accepted is None or "on_first_chunk" in accepted):
        call_kwargs["on_first_chunk"] = on_first_chunk
        forwarded_first_chunk = True

    try:
        return gen_fn(*args, **call_kwargs)
    finally:
        if on_first_chunk is not None and not forwarded_first_chunk:
            try:
                on_first_chunk()
            except Exception:
                pass


class PrefixCacheGate:
    """Leader-warm barrier for parallel workers sharing an identical prefix."""

    def __init__(
        self,
        *,
        enabled: bool = True,
        warm_timeout_s: float = 90.0,
        abort_check: Optional[Callable[[], bool]] = None,
    ) -> None:
        self.enabled = bool(enabled)
        self.warm_timeout_s = max(0.0, float(warm_timeout_s))
        self.abort_check = abort_check
        self._lock = threading.Lock()
        self._leader_claimed = False
        self._warm_event = threading.Event()

    def claim_leader(self) -> bool:
        """Atomically claim leader role for the first caller when enabled."""
        if not self.enabled:
            return False
        with self._lock:
            if not self._leader_claimed:
                self._leader_claimed = True
                return True
            return False

    def mark_warm(self) -> None:
        """Signal that prefill completed (or leader finished/errored)."""
        self._warm_event.set()

    def wait_for_warm(self) -> bool:
        """Block follower workers until leader warms cache, times out, or aborts."""
        if not self.enabled:
            return True
        deadline = time.monotonic() + self.warm_timeout_s
        while not self._warm_event.is_set():
            if self.abort_check is not None:
                try:
                    if self.abort_check():
                        return False
                except Exception:
                    pass
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            self._warm_event.wait(timeout=min(0.25, remaining))
        return True
