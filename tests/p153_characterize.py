"""Scenarios that characterize Ollama and local-server scheduling.

Not a test module. ``run_scenarios()`` drives a real ``PipelineScheduler``,
real ``LLMClient`` reporting and the real settings store through the things
an Ollama user does, and returns what the scheduler looked like after each
step. It uses only API that exists both before Phase 153 and after it, so
the same code produces:

* the expectations, when run against the commit before Phase 153
  (``tests/fixtures/p153_ollama_baseline.json``); and
* the observations ``tests/test_p153_ollama_characterization.py`` compares
  with them.

To regenerate the expectations from the base commit::

    git archive cb6a353e~1 src | tar -x -C /tmp/p153_base
    PYTHONPATH=/tmp/p153_base/src python tests/p153_characterize.py \\
        > tests/fixtures/p153_ollama_baseline.json

Run that way it initialises its own throwaway settings store and data
directory. It makes no network call: nothing here sends a request, and no
endpoint is named ``default_ollama`` (the one id the scheduler probes).
"""
from __future__ import annotations

import inspect
import json
import logging
import os
import sys
import time
from typing import Any

OLLAMA = {"id": "oll", "provider": "ollama", "url": "http://localhost:11434",
          "local_concurrency": 2, "cloud_concurrency": 10}
CLOUD_MODEL = "kimi-k2.5:cloud"
LOCAL_MODEL = "llama3:8b"


def _set_endpoints(endpoints: list[dict]) -> None:
    from prep.services.settings_store import settings
    settings.set("llm_config", {"saved_endpoints": [dict(ep) for ep in endpoints]})


def _snap(sched: Any) -> dict:
    out = {}
    for node_id, slot in sorted(sched._slots.items()):
        if node_id == "__embedding__":
            continue
        out[node_id] = {
            "max": slot.max_concurrent,
            "cur": slot.current_limit,
            "min": slot.min_limit,
            "mode": slot.mode,
            "cap": slot.dynamic_capacity,
            "ceil": slot.discovered_ceiling,
            "locked": slot.ceiling_locked_until > 0,
            "in_flight": slot.in_flight_requests,
            "history": [event["reason"] for event in slot._history],
        }
    return out


def _fresh(endpoints: list[dict]) -> Any:
    from prep.services.pipeline import scheduler as sched_mod
    _set_endpoints(endpoints)
    sched = sched_mod.PipelineScheduler()
    sched_mod.pipeline_scheduler = sched
    sched.load_from_settings()
    return sched


def _sync(sched: Any, endpoints: list[dict], previous: list[dict]) -> None:
    """Save a settings change and sync, the way the config save path does."""
    _set_endpoints(endpoints)
    params = inspect.signature(sched.sync_endpoint_concurrency).parameters
    if "previous_llm_config" in params:
        sched.sync_endpoint_concurrency(
            previous_llm_config={"saved_endpoints": previous},
        )
    else:
        sched.sync_endpoint_concurrency()


def _spaced(sched: Any) -> None:
    """As if the last backoff and recovery were long ago."""
    for slot in sched._slots.values():
        slot._last_backoff_time = 0.0
        slot._last_recovery_time = 0.0


def _binding(sched: Any) -> None:
    """As if every gate had just been observed full."""
    for slot in sched._slots.values():
        slot._gate_binding_until = time.time() + 60


def _client(endpoint: dict, model: str) -> Any:
    from prep.core.llm_client import LLMClient
    return LLMClient(endpoint["url"], model, provider=endpoint["provider"],
                     endpoint_id=endpoint["id"])


def _budgets(sched: Any, provider: str, model: str, project_id: Any = None) -> dict:
    return {
        "batch_for_provider": sched.available_batch_workers_for_provider(
            provider, model, project_id=project_id,
        ),
        "swarm": sched.full_budget_for_swarm(provider, model, project_id=project_id),
        "max_llm_budget": sched.max_llm_budget(),
    }


def _plan_and_traffic(plan: int, local_c: int) -> dict:
    """One Ollama endpoint: routing, then failures and successes for a
    cloud-proxied model and for a local one."""
    ep = dict(OLLAMA, cloud_concurrency=plan, local_concurrency=local_c)
    sched = _fresh([ep])
    out: dict = {"initial": _snap(sched)}
    out["stage_node_cloud_model"] = sched.resolve_node_for_model("ollama", CLOUD_MODEL, "oll")
    out["stage_node_local_model"] = sched.resolve_node_for_model("ollama", LOCAL_MODEL, "oll")
    cloud, local = _client(ep, CLOUD_MODEL), _client(ep, LOCAL_MODEL)
    out["gate_node_cloud_model"] = cloud._resolve_scheduler_node_id()
    out["gate_node_local_model"] = local._resolve_scheduler_node_id()
    out["budgets_cloud_model"] = _budgets(sched, "ollama", CLOUD_MODEL)
    out["budgets_local_model"] = _budgets(sched, "ollama", LOCAL_MODEL)

    # The gate: fill the cloud slot, then one more.
    tokens = []
    while True:
        token = sched.acquire_request("cloud:oll", timeout=0)
        if token is None:
            break
        tokens.append(token)
    out["gate_admitted"] = len(tokens)
    out["gate_full"] = _snap(sched)["cloud:oll"]

    # Rejections with the slot full never lower a plan.
    for _ in range(5):
        _spaced(sched)
        cloud._record_throughput(is_429_or_timeout=True)
    out["after_5_rejections_cloud_model"] = _snap(sched)
    for token in tokens:
        sched.release_request(token)

    for _ in range(40):
        _binding(sched)
        cloud._record_throughput(queue_time_ms=5.0)
    out["after_40_successes_cloud_model"] = _snap(sched)

    # A local model's failures and successes move the local slot.
    for _ in range(3):
        _spaced(sched)
        local._record_throughput(is_429_or_timeout=True)
    out["after_3_timeouts_local_model"] = _snap(sched)
    for _ in range(12):
        _binding(sched)
        local._record_throughput(queue_time_ms=5.0)
    out["after_12_successes_local_model"] = _snap(sched)
    out["budgets_after_cloud_model"] = _budgets(sched, "ollama", CLOUD_MODEL)
    out["budgets_after_local_model"] = _budgets(sched, "ollama", LOCAL_MODEL)
    return out


def _settings_changes() -> dict:
    """Plan changes snap; URL edits and local changes do what they did."""
    ep = dict(OLLAMA)
    sched = _fresh([ep])
    cloud = _client(ep, CLOUD_MODEL)
    for _ in range(40):
        _binding(sched)
        cloud._record_throughput(queue_time_ms=5.0)
    out: dict = {"start": _snap(sched)}
    steps = [
        ("plan_10_to_3", {"cloud_concurrency": 3}),
        ("url_edit", {"url": "http://127.0.0.1:11434"}),
        ("plan_3_to_1", {"cloud_concurrency": 1}),
        ("plan_1_to_10_and_url_edit", {"cloud_concurrency": 10,
                                        "url": "http://localhost:11434"}),
        ("local_2_to_4", {"local_concurrency": 4}),
        ("local_4_to_1", {"local_concurrency": 1}),
        ("api_key_added", {"api_key": "sk-not-a-real-key"}),
        ("same_again", {}),
    ]
    for name, change in steps:
        previous, ep = ep, dict(ep, **change)
        _sync(sched, [ep], [previous])
        out[name] = _snap(sched)
    return out


def _stage_level() -> dict:
    """Stage slots, budgets with an active project, and demand recovery."""
    from prep.services.pipeline.stages import StageId
    sched = _fresh([dict(OLLAMA, local_concurrency=4)])
    out: dict = {}
    out["acquire_cloud"] = sched.acquire("proj-a", StageId.CONCEPTS, "cloud:oll")
    out["budgets_cloud_project"] = _budgets(sched, "ollama", CLOUD_MODEL, "proj-a")
    out["workers_cloud_project"] = sched.available_batch_workers(
        "cloud:oll", project_id="proj-a",
    )
    sched.release("proj-a", StageId.CONCEPTS, "cloud:oll")

    local = sched._slots["local:oll"]
    local.current_limit = 2                      # backed off earlier
    _spaced(sched)
    _binding(sched)
    out["acquire_local"] = sched.acquire("proj-b", StageId.CONCEPTS, "local:oll")
    out["after_local_acquire_recovery"] = _snap(sched)
    out["budgets_local_project"] = _budgets(sched, "ollama", LOCAL_MODEL, "proj-b")
    sched.release("proj-b", StageId.CONCEPTS, "local:oll")
    out["status_keys"] = sorted(
        key for key in sched.status()["nodes"]["cloud:oll"]
        if key in ("max_concurrent", "dynamic_capacity", "current_load", "aimd_mode",
                   "current_limit", "in_flight_requests", "discovered_ceiling",
                   "locked_until", "state", "active", "queued")
    )
    out["status_cloud"] = {
        key: sched.status()["nodes"]["cloud:oll"][key]
        for key in ("max_concurrent", "dynamic_capacity", "aimd_mode",
                    "current_limit", "discovered_ceiling", "locked_until")
    }
    return out


def _reset_button() -> dict:
    from prep.api.routers import compute as compute_router
    sched = _fresh([dict(OLLAMA)])
    cloud = _client(OLLAMA, CLOUD_MODEL)
    local = _client(OLLAMA, LOCAL_MODEL)
    for _ in range(40):
        _binding(sched)
        cloud._record_throughput(queue_time_ms=5.0)
    _spaced(sched)
    local._record_throughput(is_429_or_timeout=True)
    out: dict = {"before": _snap(sched)}
    out["clear_cloud"] = compute_router.clear_concurrency_lock("cloud:oll")
    out["clear_local"] = compute_router.clear_concurrency_lock("local:oll")
    out["after"] = _snap(sched)
    return out


def _other_local_shapes() -> dict:
    """Ollama Cloud direct, LM Studio, and local OpenAI-compatible servers."""
    from prep.api.routers.system import _validate_endpoint_concurrency
    out: dict = {}

    direct = {"id": "olc", "provider": "ollama", "url": "https://ollama.com",
              "local_concurrency": 1, "cloud_concurrency": 3}
    sched = _fresh([direct])
    out["ollama_com"] = {
        "slots": _snap(sched),
        "stage_node_cloud_model": sched.resolve_node_for_model("ollama", CLOUD_MODEL, "olc"),
        "stage_node_plain_model": sched.resolve_node_for_model("ollama", "gpt-oss:120b", "olc"),
        "warns_without_plan": bool(_validate_endpoint_concurrency(
            {"provider": "ollama", "url": "https://ollama.com", "cloud_concurrency": 0})),
        "warns_with_plan": bool(_validate_endpoint_concurrency(
            {"provider": "ollama", "url": "https://ollama.com", "plan_tier": "pro",
             "cloud_concurrency": 3})),
        "warns_localhost": bool(_validate_endpoint_concurrency(
            {"provider": "ollama", "url": "http://localhost:11434"})),
    }

    lms = {"id": "lms", "provider": "lm-studio", "url": "http://localhost:1234",
           "local_concurrency": 2, "cloud_concurrency": 0}
    sched = _fresh([lms])
    client = _client(lms, "qwen-local")
    entry: dict = {
        "slots": _snap(sched),
        "stage_node": sched.resolve_node_for_model("lm-studio", "qwen-local", "lms"),
        "gate_node": client._resolve_scheduler_node_id(),
    }
    _spaced(sched)
    client._record_throughput(is_429_or_timeout=True)
    entry["after_timeout"] = _snap(sched)
    out["lm_studio"] = entry

    for url in ("http://localhost:1234/v1", "http://127.0.0.1:1234/v1",
                "http://192.168.1.20:8000/v1", "http://gpu-box.lan:8000/v1",
                "http://gpu-box:8000/v1", "http://host.docker.internal:1234/v1",
                "http://100.64.1.2:8000/v1", "http://studio.local:1234/v1",
                "http://box.tailnet-1234.ts.net:8000/v1", "http://[::1]:1234/v1"):
        compat = {"id": "lan", "provider": "openai-compatible", "url": url,
                  "local_concurrency": 2, "cloud_concurrency": 0}
        sched = _fresh([compat])
        client = _client(compat, "m")
        entry = {
            "slots": _snap(sched),
            "stage_node": sched.resolve_node_for_model("openai-compatible", "m", "lan"),
            "gate_node": client._resolve_scheduler_node_id(),
            "budgets": _budgets(sched, "openai-compatible", "m"),
        }
        _spaced(sched)
        client._record_throughput(is_429_or_timeout=True)
        entry["after_timeout"] = _snap(sched)
        out[f"compatible {url}"] = entry

    for cloud_c in (8, 10, 16):
        compat_c = {"id": "lan", "provider": "openai-compatible",
                    "url": "http://localhost:1234/v1",
                    "local_concurrency": 2, "cloud_concurrency": cloud_c}
        sched = _fresh([compat_c])
        client = _client(compat_c, "m")
        out[f"compatible cloud_c={cloud_c}"] = {
            "slots": _snap(sched),
            "stage_node": sched.resolve_node_for_model("openai-compatible", "m", "lan"),
            "gate_node": client._resolve_scheduler_node_id(),
            "budgets": _budgets(sched, "openai-compatible", "m"),
        }
        lms_c = {"id": "lms", "provider": "lm-studio",
                 "url": "http://localhost:1234",
                 "local_concurrency": 2, "cloud_concurrency": cloud_c}
        sched = _fresh([lms_c])
        client = _client(lms_c, "qwen-local")
        out[f"lm_studio cloud_c={cloud_c}"] = {
            "slots": _snap(sched),
            "stage_node": sched.resolve_node_for_model("lm-studio", "qwen-local", "lms"),
            "gate_node": client._resolve_scheduler_node_id(),
        }
    return out


def run_scenarios() -> dict:
    """Run every scenario. Restores the module-level scheduler afterwards."""
    from prep.services.pipeline import scheduler as sched_mod
    original = sched_mod.pipeline_scheduler
    previous_level = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        out: dict = {}
        for plan in (1, 3, 10):
            for local_c in (1, 4):
                out[f"ollama plan={plan} local={local_c}"] = _plan_and_traffic(plan, local_c)
        out["settings changes"] = _settings_changes()
        out["stage level"] = _stage_level()
        out["reset button"] = _reset_button()
        out.update(_other_local_shapes())
        return out
    finally:
        logging.disable(previous_level)
        sched_mod.pipeline_scheduler = original


if __name__ == "__main__":
    import tempfile
    from pathlib import Path

    scratch = Path(tempfile.mkdtemp(prefix="p153_characterize_"))
    os.environ["PREP_DATA_DIR"] = str(scratch)
    from prep.services.settings_store import settings
    settings.init(scratch / "settings.sqlite")
    json.dump(run_scenarios(), sys.stdout, indent=1, sort_keys=True, default=str)
    sys.stdout.write("\n")
