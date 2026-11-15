"""Regression tests for the /pipeline/status stale-while-refresh cache.

Context (2026-08-26 warp dogfood): the dashboard showed warp's fast_sync as
`paused` at `catalogue` for 20+ minutes while the journal, the queue
endpoint and the pipeline log all agreed the run was `running` and had
already finished two stages.  Both endpoints read the same
`pipeline_orchestrator._runs` dict, so the divergence was not a state-machine
bug — `/pipeline/status` was serving a cached payload built at daemon
startup and never replaced.

Two defects combined:

1. On `asyncio.wait_for(...)` timeout the endpoint returned the stale entry
   and *discarded* the in-flight build.  `run_in_executor` cannot interrupt
   a thread that already started, so the build still completed — its result
   was simply thrown away and never written to the cache.
2. The `finally` block cleared the in-flight marker on timeout, so the very
   next poll submitted *another* build.  Under a CPU-bound stage (the
   augmenter pre-pass held the GIL for ~13 min) no build ever finished
   inside the 2 s budget, so the 4-thread executor filled with duplicate
   work and the cache froze permanently.

These tests exercise `_cached_status` directly with an injectable builder.
"""
from __future__ import annotations

import asyncio

import pytest

from prep.api.routers.pipeline import (
    _cached_status,
    _reset_status_cache_for_tests,
)


@pytest.fixture(autouse=True)
def _clean_cache():
    _reset_status_cache_for_tests()
    yield
    _reset_status_cache_for_tests()


async def test_fresh_cache_is_served_without_rebuilding() -> None:
    calls = []

    async def build():
        calls.append(1)
        return {"n": len(calls)}

    first = await _cached_status("p1", build, timeout=1.0, ttl=60.0)
    second = await _cached_status("p1", build, timeout=1.0, ttl=60.0)

    assert first == {"n": 1}
    assert second == {"n": 1}
    assert len(calls) == 1


async def test_timed_out_build_still_populates_the_cache_when_it_finishes() -> None:
    """The core freeze: a slow build's result must not be thrown away."""
    calls = []

    async def slow_build():
        calls.append(1)
        await asyncio.sleep(0.25)
        return {"build": len(calls)}

    # Seed the cache so there is something stale to serve.
    await _cached_status("p1", lambda: _immediate({"build": 0}), timeout=1.0, ttl=60.0)

    # This poll times out and gets the stale payload.
    served = await _cached_status("p1", slow_build, timeout=0.05, ttl=0.0)
    assert served == {"build": 0}, "expected the stale entry while the build runs"

    # The build that timed out keeps running; when it lands it must be cached.
    await asyncio.sleep(0.4)

    later = await _cached_status("p1", slow_build, timeout=0.05, ttl=60.0)
    assert later == {"build": 1}, (
        "the timed-out build's result was discarded — the cache can never "
        "advance while builds exceed the timeout"
    )


async def test_polls_during_an_in_flight_build_do_not_stack_more_builds() -> None:
    """A slow build must not have a duplicate queued behind it on every poll."""
    calls = []

    async def slow_build():
        calls.append(1)
        await asyncio.sleep(0.3)
        return {"build": len(calls)}

    await _cached_status("p1", lambda: _immediate({"build": 0}), timeout=1.0, ttl=60.0)

    for _ in range(5):
        await _cached_status("p1", slow_build, timeout=0.02, ttl=0.0)

    await asyncio.sleep(0.5)

    assert len(calls) == 1, (
        f"{len(calls)} builds were started for 5 polls — each timed-out poll "
        "re-submitted work and saturated the status executor"
    )


async def test_first_ever_call_waits_for_the_build_instead_of_returning_nothing() -> None:
    async def build():
        await asyncio.sleep(0.01)
        return {"build": "first"}

    assert await _cached_status("cold", build, timeout=1.0, ttl=60.0) == {"build": "first"}


async def test_cold_start_timeout_returns_none_rather_than_raising() -> None:
    async def never():
        await asyncio.sleep(5)
        return {"build": "never"}

    assert await _cached_status("cold", never, timeout=0.02, ttl=60.0) is None


async def test_a_failing_build_leaves_the_previous_entry_intact() -> None:
    await _cached_status("p1", lambda: _immediate({"build": "good"}), timeout=1.0, ttl=60.0)

    async def boom():
        raise RuntimeError("disk gone")

    served = await _cached_status("p1", boom, timeout=1.0, ttl=0.0)

    assert served == {"build": "good"}
    # And the failure must not wedge the in-flight marker.
    later = await _cached_status("p1", lambda: _immediate({"build": "recovered"}),
                                 timeout=1.0, ttl=0.0)
    assert later == {"build": "recovered"}


async def test_a_failing_build_with_nothing_cached_surfaces_the_error() -> None:
    """A failure with no fallback must reach the caller, not become a success.

    Serving stale data through a transient failure is deliberate, but only
    when there IS stale data. With an empty cache the endpoint used to fall
    through to its "still building" stub, which turned a real error -- a
    request for a project that does not exist -- into a 200 that also claimed
    a run was in progress.
    """
    async def boom():
        raise RuntimeError("no such project")

    with pytest.raises(RuntimeError, match="no such project"):
        await _cached_status("never-cached", boom, timeout=1.0, ttl=60.0)


async def test_a_failing_build_does_not_poison_the_next_attempt() -> None:
    async def boom():
        raise RuntimeError("transient")

    with pytest.raises(RuntimeError):
        await _cached_status("recovers", boom, timeout=1.0, ttl=60.0)

    assert await _cached_status(
        "recovers", lambda: _immediate({"build": "ok"}), timeout=1.0, ttl=60.0
    ) == {"build": "ok"}


async def test_projects_do_not_share_a_cache_slot() -> None:
    await _cached_status("a", lambda: _immediate({"p": "a"}), timeout=1.0, ttl=60.0)
    await _cached_status("b", lambda: _immediate({"p": "b"}), timeout=1.0, ttl=60.0)

    assert await _cached_status("a", lambda: _immediate({"p": "?"}),
                                timeout=1.0, ttl=60.0) == {"p": "a"}
    assert await _cached_status("b", lambda: _immediate({"p": "?"}),
                                timeout=1.0, ttl=60.0) == {"p": "b"}


async def test_an_entry_from_another_version_is_not_served_as_fresh() -> None:
    """Phase 145 P2: an entry built before a run transition is not fresh after it."""
    await _cached_status("p1", lambda: _immediate({"v": 1}), timeout=1.0, ttl=60.0, version="v1")

    served = await _cached_status(
        "p1", lambda: _immediate({"v": 2}), timeout=1.0, ttl=60.0, version="v2",
    )

    assert served == {"v": 2}
    # And the new entry is fresh for its own version.
    assert await _cached_status(
        "p1", lambda: _immediate({"v": 3}), timeout=1.0, ttl=60.0, version="v2",
    ) == {"v": 2}


async def test_a_build_started_before_a_transition_is_not_joined_after_it() -> None:
    """Phase 145 P2 (D1): the completion refresh must not take the result of
    a build that read the run before it completed. It waits for that build to
    finish (one build per project at a time) and gets its own."""
    release = asyncio.Event()

    async def pre_completion_build():
        await release.wait()
        return {"phase": "running"}

    # A poll starts a build while the run is still running, and times out.
    assert await _cached_status(
        "p1", pre_completion_build, timeout=0.01, ttl=0.0, version="running",
    ) is None

    # The run completes; the completion refresh arrives with the new version.
    refresh = asyncio.ensure_future(_cached_status(
        "p1", lambda: _immediate({"phase": "completed"}), timeout=1.0, ttl=0.0,
        version="completed",
    ))
    await asyncio.sleep(0.02)
    release.set()
    assert await refresh == {"phase": "completed"}


async def test_a_superseded_build_does_not_replace_the_newer_entry() -> None:
    release = asyncio.Event()

    async def pre_completion_build():
        await release.wait()
        return {"phase": "running"}

    await _cached_status("p1", pre_completion_build, timeout=0.01, ttl=0.0, version="running")
    refresh = asyncio.ensure_future(_cached_status(
        "p1", lambda: _immediate({"phase": "completed"}), timeout=1.0, ttl=0.0,
        version="completed",
    ))
    release.set()
    await refresh

    # The stale-while-refresh fallback serves whatever is cached; it must be
    # the newer build's result, not the one that started first.
    async def never():
        await asyncio.sleep(5)

    assert await _cached_status(
        "p1", never, timeout=0.01, ttl=0.0, version="later",
    ) == {"phase": "completed"}


async def test_builds_for_a_project_never_overlap() -> None:
    """Phase 145 P2 tidy-up: a transition while a build runs queues one build
    behind it; more transitions join that one instead of stacking builds on
    the shared 4-thread status executor (the 2026-08-26 freeze, per
    transition instead of per poll)."""
    release = asyncio.Event()
    running = 0
    peak = 0
    calls = 0

    async def build():
        nonlocal running, peak, calls
        calls += 1
        running += 1
        peak = max(peak, running)
        await release.wait()
        running -= 1
        return {"build": calls}

    for version in ("v1", "v2", "v3", "v4"):
        await _cached_status("p1", build, timeout=0.01, ttl=0.0, version=version)
    assert calls == 1
    release.set()
    await asyncio.sleep(0.05)

    assert (calls, peak) == (2, 1)


async def test_a_queued_build_reads_the_state_when_it_starts() -> None:
    # A build queued behind another must tag its entry with the version it
    # read when it actually started, so the entry is never older than its tag.
    release = asyncio.Event()
    state = {"version": "v2"}

    async def slow():
        await release.wait()
        return {"build": "first"}

    await _cached_status("p1", slow, timeout=0.01, ttl=0.0, version="v1")
    queued = asyncio.ensure_future(_cached_status(
        "p1", lambda: _immediate({"build": "second"}), timeout=1.0, ttl=60.0,
        version="v2", version_fn=lambda: state["version"],
    ))
    await asyncio.sleep(0)
    state["version"] = "v3"
    release.set()
    assert await queued == {"build": "second"}

    # Fresh for v3, the version it read; not for v2.
    assert await _cached_status(
        "p1", lambda: _immediate({"build": "third"}), timeout=1.0, ttl=60.0, version="v3",
    ) == {"build": "second"}


async def test_a_fallback_from_another_version_is_marked_superseded() -> None:
    """Phase 145 P2 tidy-up: on a timeout the newest entry is still served,
    but one built for an older version is marked, so the dashboard can drop
    it. The client guard only orders views of runs it holds, so a pre-start
    body (an empty slot) got through."""
    await _cached_status("p1", lambda: _immediate({"v": 1}), timeout=1.0, ttl=60.0, version="v1")

    async def never():
        await asyncio.sleep(5)

    def mark(payload):
        return {**payload, "superseded": True}

    assert await _cached_status(
        "p1", never, timeout=0.01, ttl=0.0, version="v2", on_superseded=mark,
    ) == {"v": 1, "superseded": True}


async def test_a_fallback_for_the_same_version_is_not_marked() -> None:
    await _cached_status("p1", lambda: _immediate({"v": 1}), timeout=1.0, ttl=60.0, version="v1")

    async def never():
        await asyncio.sleep(5)

    assert await _cached_status(
        "p1", never, timeout=0.01, ttl=0.0, version="v1",
        on_superseded=lambda p: {**p, "superseded": True},
    ) == {"v": 1}


async def test_a_failed_build_falls_back_marked_when_the_entry_is_older() -> None:
    await _cached_status("p1", lambda: _immediate({"v": 1}), timeout=1.0, ttl=60.0, version="v1")

    async def boom():
        raise RuntimeError("disk gone")

    assert await _cached_status(
        "p1", boom, timeout=1.0, ttl=0.0, version="v2",
        on_superseded=lambda p: {**p, "superseded": True},
    ) == {"v": 1, "superseded": True}


def _mark(payload):
    return {**payload, "superseded": True}


async def test_a_build_whose_version_moved_while_it_ran_is_marked_superseded() -> None:
    """Phase 145 review: a build that finishes inside the wait was served as
    it came, even when the next group STARTed after its snapshot (a dispatch,
    or a park by a system pause's settle). Unmarked, the dashboard applied it
    and emptied the slot SSE had already filled."""
    state = {"version": "v1"}

    async def build():
        # The transition lands after the build read the runs.
        state["version"] = "v2"
        return {"v": 1}

    assert await _cached_status(
        "p1", build, timeout=1.0, ttl=0.0, version="v1",
        version_fn=lambda: state["version"], on_superseded=_mark,
    ) == {"v": 1, "superseded": True}


async def test_a_joined_build_whose_version_moved_while_it_ran_is_marked_superseded() -> None:
    release = asyncio.Event()
    state = {"version": "v1"}

    async def build():
        await release.wait()
        return {"v": 1}

    async def not_joined():
        raise AssertionError("the poll started a build instead of joining")

    first = asyncio.ensure_future(_cached_status(
        "p1", build, timeout=1.0, ttl=0.0, version="v1",
        version_fn=lambda: state["version"], on_superseded=_mark,
    ))
    await asyncio.sleep(0.01)
    joined = asyncio.ensure_future(_cached_status(
        "p1", not_joined, timeout=1.0, ttl=0.0, version="v1",
        version_fn=lambda: state["version"], on_superseded=_mark,
    ))
    await asyncio.sleep(0.01)
    state["version"] = "v2"
    release.set()

    assert await joined == {"v": 1, "superseded": True}
    assert await first == {"v": 1, "superseded": True}


async def test_a_build_is_not_marked_for_the_version_it_read_itself() -> None:
    # A queued build reads the state when it starts, so its result is current
    # for a newer version than the request's: served unmarked.
    release = asyncio.Event()
    state = {"version": "v2"}

    async def slow():
        await release.wait()
        return {"build": "first"}

    await _cached_status("p1", slow, timeout=0.01, ttl=0.0, version="v1")
    queued = asyncio.ensure_future(_cached_status(
        "p1", lambda: _immediate({"build": "second"}), timeout=1.0, ttl=0.0,
        version="v2", version_fn=lambda: state["version"], on_superseded=_mark,
    ))
    await asyncio.sleep(0)
    state["version"] = "v3"
    release.set()

    assert await queued == {"build": "second"}


async def test_a_fallback_is_marked_when_the_version_moves_during_the_wait() -> None:
    # The entry was current when the request arrived, and the build for it
    # overran the wait while a transition landed: it is the past by now.
    state = {"version": "v1"}
    await _cached_status("p1", lambda: _immediate({"v": 1}), timeout=1.0, ttl=60.0, version="v1")

    async def hung():
        state["version"] = "v2"
        await asyncio.sleep(5)

    assert await _cached_status(
        "p1", hung, timeout=0.01, ttl=0.0, version="v1",
        version_fn=lambda: state["version"], on_superseded=_mark,
    ) == {"v": 1, "superseded": True}


async def test_polls_of_the_same_version_still_share_one_build() -> None:
    calls = []

    async def slow_build():
        calls.append(1)
        await asyncio.sleep(0.2)
        return {"build": len(calls)}

    for _ in range(5):
        await _cached_status("p1", slow_build, timeout=0.01, ttl=0.0, version="v1")
    await asyncio.sleep(0.3)

    assert len(calls) == 1


async def _immediate(value):
    return value
