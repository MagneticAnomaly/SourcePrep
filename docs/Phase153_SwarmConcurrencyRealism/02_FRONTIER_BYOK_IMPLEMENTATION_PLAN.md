# Phase 153 — Frontier BYOK concurrency: what was built

This document describes the code on `feat/p153-frontier-byok`. It replaces the draft's own account (`cb6a353e`), which an independent review found wrong in ten places. The review's findings, and the test that pins each, are in the last section.

## Rules

1. **Ollama is done.** Ollama Cloud (a fixed plan ceiling, never lowered by a rejection, snapped by a plan change) and local Ollama behave exactly as on the commit before the draft, in every path. The Ollama tier table is unchanged.
2. **Cloud concurrency is discovered, never hard-coded from plan tiers.** No worker count in the code stands in for a provider's capacity.
3. **One adaptive strategy** for every cloud endpoint that is not Ollama Cloud, with an optional user ceiling. A new OpenAI-compatible provider needs no code and no table entry.
4. **No settings migration.** A saved `cloud_concurrency > 0` stays a hard ceiling. `0` means Auto.

## A. One authority for provider behaviour

### The table

`src/prep/data/concurrency_limits.json` (served at `GET /llm/plan-limits`) says, per entry, how capacity is decided:

| `capacity_model` | Meaning | Entries |
|---|---|---|
| `fixed_plan` | The provider queues over-limit requests, so the plan the user picked is the ceiling and no response can teach a better one. | `ollama_cloud` only |
| `adaptive` | The provider rejects over-limit requests, so capacity is discovered from demand and rejections, under an optional user ceiling. | every other cloud entry, including `google_gemini` and `moonshot_kimi` |
| `local` | A server on this machine or network. Capacity is `local_concurrency`. | `ollama_local`, `local_server` |

Each entry may carry `match` rules: provider ids and, optionally, host suffixes. A rule that names the host wins over one that names only the provider. An endpoint no rule names is classified by its host: a local host gets `default_local_provider` (`local_server`), anything else `default_cloud_provider` (`openai_compatible`, adaptive).

Entries for known hosts (OpenRouter, DashScope, DeepSeek, Groq, Mistral, xAI, Together, Moonshot) exist for a label and for optional tier presets offered as ceilings. They never change behaviour. `tiers[].concurrent` is a ceiling the user may choose, never a value the scheduler assumes.

`auto_detect` is kept for older readers. For a cloud entry it equals `capacity_model == "adaptive"`; the UI reads `capacity_model`.

### The resolver

`src/prep/services/pipeline/provider_profile.py`:

```python
resolve_provider_profile(endpoint, *, slot_is_cloud=None)
    -> ProviderProfile(table_key, is_cloud, capacity_model, label)
```

It is pure: no settings I/O, no DNS, a cached table load. It is the only place that maps an endpoint to behaviour. `slot_is_cloud` asks about one scheduler slot of the endpoint, which matters for Ollama: the `cloud:` slot of a localhost Ollama endpoint carries Ollama Cloud traffic and resolves to `ollama_cloud`.

A host is local unless it is clearly public: no host, loopback / private / link-local / CGNAT (`100.64.0.0/10`) addresses in IPv4 and IPv6 (IPv4-mapped included), single-label names (`gpu-box`), and the names and suffixes listed under `local_hosts` in the table (`localhost`, `host.docker.internal`, `*.localhost`, `*.local`, `*.lan`, `*.internal`, `*.home.arpa`, `*.ts.net`). Scheme-less URLs and IPv6 literals are parsed.

The dashboard has the same matcher (`packages/ui/src/components/llm/providerProfile.ts`). Both are asserted against `tests/fixtures/provider_profile_cases.json` over the real table, so they cannot drift.

### Call sites converted

| Where | Before | Now |
|---|---|---|
| `scheduler.py` | `CLOUD_PROVIDERS`, `_is_cloud_endpoint`, `_provider_supports_{auto,reactive,adaptive}_detect`, URL sniffing for Moonshot | the slot's cached `capacity_model`; `_configure_endpoint` and `resolve_node_for_model` ask the resolver |
| `scheduler.py` prefix fallbacks (`record_throughput_for_provider`, `available_batch_workers_for_provider`, `full_budget_for_swarm` without a project) | `provider in CLOUD_PROVIDERS`, so `openai-compatible` meant "local" and OpenRouter was handed a local Ollama slot's budget | slots configured from an endpoint of that provider; an optional `endpoint_id` picks an adaptive endpoint exactly |
| `api/routers/system.py` | `_PROVIDER_TO_LIMITS_KEY`, `_resolve_ollama_provider_key` | `_validate_endpoint_concurrency` warns only for `fixed_plan` |
| `api/routers/compute.py` reset button | `_provider_supports_auto_detect` | `capacity_model`; an adaptive slot restarts discovery |
| `workers/__init__.py` | `frontier_byok` provider set, `.endswith(":cloud")` | `_concepts_fanout` reads the capacity model of the client's slot |
| `llm_client.py` | `CLOUD_PROVIDERS`, `_CLOUD_PROVIDERS`, a DNS lookup on the request path | the resolver; hosts are classified, never resolved |
| `discovery/__init__.py` | adapter picked by provider key | adapter picked by the header family present in the response |
| UI `EndpointManager.tsx` | `PROVIDER_TO_TABLE_KEY`, `PROVIDER_NEEDS_CLOUD_PLAN` | `providerProfile.ts`, driven by the table's `match` rules |

Left alone: `core/batch_profiles.py`, `core/model_awareness.py`, `is_cloud_model_via_ollama`, every Ollama code path.

### One slot definition

`ComputeSlot.supports_auto_detect` and `reactive_auto_detect` are gone. A slot has `capacity_model` (`"fixed_plan"`, `"adaptive"`, `"local"`, or `None` for a slot nobody configured from an endpoint), cached by `configure_node`, plus `saw_predictive_headers`. No hot path reads settings.

`dynamic_capacity`:

- local slot: `min(max_concurrent, current_limit)`;
- adaptive: `current_limit`, under `max_concurrent` when the user set a ceiling;
- any other cloud slot: `max_concurrent`.

A `cloud:` node with no saved endpoint is adaptive.

## B. Adaptive discovery

Runs for `capacity_model == "adaptive"` only. Everything else runs the AIMD it ran before (`_record_legacy_for_slot`), which is how rule 1 is kept.

The HTTP layer tells the scheduler what each request's end means, as one of four outcomes (`prep.core.cloud_retry.response_outcome`, from the status code and headers alone, with no per-provider error tables):

| Outcome | Responses | Effect on an adaptive slot |
|---|---|---|
| `success` | 2xx | counts toward growth, if requests are waiting |
| `rate_limited` | 429; 402, 503 or 529 that carry `Retry-After` / `retry-after-ms` | may lower the limit and teach a ceiling |
| `transient` | 408, any other 5xx, a timeout | pauses growth for 30 s; never lowers the limit |
| `neutral` | every other 4xx | nothing |

A caller that passes only the old `is_429_or_timeout=True` is read as `transient`.

### Growth

The limit grows only when all of these hold:

1. **Requests are waiting at the gate now** (`slot.waiting_requests > 0`). A success with nobody queued counts for nothing. The 60-second "was binding" stamp that the draft and Phase 119 keyed growth on is not demand: one binding moment followed by 700 one-at-a-time successes took the draft's limit from 5 to 640.
2. A **full round** of `current_limit` such successes has accumulated since the last step or failure.
3. Growth is not paused, and the slot is not at a held ceiling or the user's ceiling.

One step adds `max(1, current_limit // 8)`, and the result never exceeds `ceil(1.25 × peak in-flight since the last step)`.

**Why this step.** Providers punish fast ramps (Anthropic acceleration limits, OpenAI `slow_down`, DashScope burst limits), and on OpenAI and Kimi a rejected probe still spends quota. Doubling (the Phase 82 jumpstart) reaches 40 from 5 in three rounds, far inside any ramp window. An eighth per round takes 20 rounds, some 337 requests, which is minutes of real work for a stage that has that much to do and never for one that does not. The step is proportional so a large limit is not stuck at +1, and at least 1 so a small one moves. The 1.25 bound is a second guard: with a request waiting, in-flight equals the limit, so it never binds in normal operation, and it stops any path that would let the limit run ahead of load that was really there.

Numbers that shape the dynamics, none of which is a belief about a provider's capacity:

| Constant | Value | What it is |
|---|---|---|
| `_ADAPTIVE_INITIAL_LIMIT` | 5 | where discovery starts with nothing learned (the Phase 82 seed), or the user's ceiling if lower |
| `_SWARM_FLOOR` | 3 | F-28: swarm fan-out needs three workers; no decrease or learned ceiling goes below it, or below a smaller user ceiling |
| `_GROWTH_DIVISOR` | 8 | one step is an eighth of the limit |
| `_DEMAND_HEADROOM` | 1.25 | bound on the limit relative to peak in-flight |
| `_EVIDENCE_UTILIZATION` | 0.5 | see below |
| `_DECREASE_DIVISOR` | 5 | a decrease takes a fifth off the in-flight count |
| `_GROWTH_PAUSE_S` | 30 | no growth after any failure |
| `_CEILING_HOLD_S` / `_CEILING_HOLD_MAX_S` | 60 / 1800 | first hold of a learned ceiling; holds double per confirmation up to the maximum |

### Failures

A failure is judged against what was in flight when it happened.

- **`transient`**: growth pauses for 30 s. The limit does not move and no ceiling is learned.
- **`rate_limited` with fewer than half the limit in flight**: the same. The provider has taken twice as many at once before, so it is refusing for another reason (a per-minute or token budget, or spend), and the retry layer's backoff is the response. One timeout with one request in flight took the draft's Auto limit from 40 to 1 and locked it for 24 hours, persisted across restart.
- **`rate_limited` with at least half the limit in flight**: the limit becomes the in-flight count less a fifth, not below the floor. That value is recorded as `discovered_ceiling` and held for 60 s. Rejections in the same two seconds are one event.

After the hold, growth resumes under the same demand rule; the first step above the ceiling is logged as `demand_recovery`. A full clean round above it clears the ceiling. A rejection while it is still recorded confirms it and doubles the next hold (60 s, 2 min, 4 min, … 30 min). No single event holds for more than a minute, and nothing holds for hours.

### A user ceiling

`max_concurrent = N > 0` bounds `current_limit` itself, in the starting seed, growth, hydration from the store, and what is persisted. Capacity is `min(N, current_limit)`, so a Custom ceiling on any adaptive endpoint really backs off under itself. (Under Custom 8 the draft's jumpstart reached `current_limit` 10 and persisted 10; on an OpenAI-compatible endpoint with Custom 20 it lowered `current_limit` on 429s and went on handing out 20.)

### Persistence and the lock

The scheduler lock covers the in-memory update only. Persisting what an adaptive slot learned is SQLite I/O and runs after the lock is released (`_flush_store_ops`). The draft's comment said no I/O happened under the lock while `_persist_cloud_ceiling` wrote to SQLite there.

On restart an adaptive slot resumes from the persisted limit, inside today's bounds: not under the floor, not over the user's ceiling, and with any hold cut to 30 minutes (records written earlier carry 24-hour locks, some at a ceiling of 1).

### Predictive headers

`x-ratelimit-*` and `anthropic-ratelimit-*` are read when a response carries them, whoever sent it. A reading at or above 0.7 saturation skips growth. They are a bonus: Gemini and OpenRouter send none and discover the same way.

## C. The lock in the legacy report path

`record_throughput_for_provider` without a node released `self._lock` in a `finally` without having acquired it. Every Ollama call raised `RuntimeError: cannot release un-acquired lock` after mutating the slot unlocked, the client swallowed it at debug level, and a caller that already held the RLock had its own hold released. It now takes the lock with `with`. Blocking is safe: the lock has been an RLock since F-74 and the capacity broadcast runs after it is released. The client logs a failed report at WARNING.

## D. Ollama exactly as before

- An Ollama or local-server client reports as it did: to every slot of its class (`cloud:` for a cloud-proxied model, `local:` otherwise), now skipping adaptive slots. The draft reported only to `cloud:<endpoint>`, so a local model's timeouts never reached `local:`.
- Fixed-plan and local slots run the unchanged AIMD.
- Concepts pools are 3 (Generate) and 5 (Validate) for anything that is not an adaptive cloud endpoint.
- A URL edit on an Ollama endpoint resets nothing and logs nothing.

`tests/p153_characterize.py` runs 21 scenarios (plans 1/3/10 × local 1/4, settings changes, stage-level budgets, the reset button, Ollama Cloud direct, LM Studio, ten local OpenAI-compatible URL forms) against any tree. Its output on the commit before the draft is `tests/fixtures/p153_ollama_baseline.json`; `tests/test_p153_ollama_characterization.py` requires today's output to equal it. On the draft 188 values differed.

Two deliberate differences in mixed configurations, neither visible with Ollama alone: an Ollama client's outcome no longer moves another provider's adaptive slot, and another provider's client no longer moves Ollama's.

## E. The Concepts stage

On an adaptive endpoint Generate runs one worker per category (12) and Validate one per candidate, all submitted at once, on up to `_CONCEPTS_MAX_THREADS = 32` threads. That number is a resource guard, not a concurrency belief: the per-request gate decides how many of those threads have a request in flight, and the queue behind the gate is the demand that drives discovery. The draft sized each pool from one read of capacity; a pool no wider than the gate never queues at it, so Auto never moved.

For that to hold, **the gate of an adaptive slot is strict**: a call waits for a lease for as long as it takes, or until its abort check fires. It no longer proceeds "uncapped" after 120 s, which would break a user ceiling and draw the rejections the limit exists to avoid. Every other slot keeps the 120 s timeout.

Generate and Validate each used `as_completed(timeout=…)` inside `with ThreadPoolExecutor`. On a timeout the block's exit ran every queued call to completion and then the timeout was raised: each call was paid for and every result discarded, and since Generate hands candidates to Validate unsaved, all of them were lost. Both now keep what finished, cancel what had not started, and stop workers still waiting at the gate. Candidates Validate never reached (a timeout or an abort) are not saved, since they have no verdict, and the Generate freshness manifest is dropped so the next run generates and validates again.

## F. Retries

`CloudRetryPolicy`, used by the OpenAI, OpenAI-compatible, Anthropic, Azure and Gemini transports:

- Retryable: 408, 429, any 5xx (529 included), and 402 only when it carries a retry hint. `x-should-retry: false` wins. 409 is not retried.
- Two retries. The wait is the server's hint (`retry-after-ms`, then `Retry-After` as seconds or an HTTP date; a date without a zone is UTC; negative, non-finite and unparseable values count as absent) plus up to 25 % jitter, or exponential backoff with jitter from 5 s.
- One wait is capped at 30 s and their sum at 90 s. A server that asks for longer is not retried: a retry sent early is refused again and spends quota.
- **The wait does not hold the request-gate lease.** It is released before the wait and taken again before the retry.
- **The wait is abortable.** It is taken in 0.25 s slices and stops when `LLMClient.abort_check` returns True, raising `LLMRequestAborted`. The Concepts worker binds `abort_check` to the run's cancellation token and the soft-hold on its (project, endpoint).
- Every rejected attempt is reported to the scheduler once, with its outcome. A request that succeeds after a retry reports no success.

Azure and Gemini now retry and report like the others; Gemini previously reported nothing, so its slot could neither grow nor back off.

## G. What a settings change resets

Each slot remembers a fingerprint of the endpoint it was configured from (provider, URL, a hash of the API key). The comparison happens in `configure_node`, so every path that applies settings sees a change: the global-config save, `/settings` saves, and `/compute/sync`.

An adaptive slot forgets what it learned when the user moves from a ceiling to Auto, or when the provider, URL or API key changes. It keeps it across Auto→Auto saves, a rename, a ceiling change (clamped under a lower one) and a restart.

A URL edit that moves an OpenAI-compatible endpoint between a public and a local host retires the slot it no longer has. A busy slot is flagged, stops being offered to new callers, and is removed when its last stage releases.

## H. Tests

- Live tests are opt-in: `tests/test_swarm_stress.py::TestLiveCloud` needs `PREP_LIVE_TESTS=1`, and without it Ollama is not even probed.
- `tests/test_p153_hygiene.py` fails if `scheduler.py`, `llm_client.py`, `workers/__init__.py` or `system.py` groups provider ids again.
- An explicit ceiling of 1 has its own coverage; the draft had moved about twenty tests from `max_concurrent=1` to `0`.
- `tests/test_concurrency_history.py::test_demand_recovery_appends_event` passed before the draft and failed on it. The test was rewritten, not the code: it configured a ceiling of 1, poked the limit to 5 and expected the stamp-based recovery to reach 6, which is the state and the path rule 4 and finding 1 remove.

## Review findings and what pins them

| # | Finding | Pinned by |
|---|---|---|
| 1 | Growth ran ahead of real load | `test_p153_adaptive_dynamics.py`: `test_one_binding_moment_then_single_flight_does_not_grow`, `test_auto_never_exceeds_demonstrated_load_under_random_traffic`, `test_oversubscribed_pool_discovers_and_capacity_sized_pool_does_not` |
| 2 | One failure pinned and locked Auto | same file: `test_one_failure_with_one_request_in_flight_changes_nothing`, `test_a_single_event_is_held_for_a_minute_and_then_recovers_under_demand` |
| 3 | Self-hosted compatible endpoints classified as cloud | `test_provider_profile.py` (shared fixture), `test_p153_scheduler_paths.py::test_self_hosted_compatible_endpoint_is_scheduled_as_local`, the characterization |
| 4 | A non-retryable 4xx counted as success | `test_p153_adaptive_dynamics.py::test_non_rate_limit_4xx_does_not_grow_the_limit` |
| 5 | Custom ceiling ignored on compatible endpoints; reset pinned Auto at 1 | `test_custom_ceiling_backs_off_under_itself`, `test_p153_scheduler_paths.py::test_reset_button_restarts_adaptive_discovery` |
| 6 | Ollama behaviour changed | `test_p153_ollama_characterization.py`, `test_phase153_concept_capacity.py::test_ollama_and_local_endpoints_keep_three_and_five` |
| 7 | Lock released without being taken | `test_p153_scheduler_paths.py::test_report_without_a_node_takes_the_lock_it_releases`, `…does_not_release_a_callers_hold` |
| 8 | Retry wait held the lease and could not be aborted | `test_p153_retries_and_gate.py`, `test_cloud_retry.py` |
| 9 | Concepts pool sized from one capacity read | `test_phase153_concept_capacity.py` |
| 10 | Prefix paths treated compatible as local | `test_p153_scheduler_paths.py::test_provider_fallback_gives_a_compatible_cloud_endpoint_its_own_budget` |
| 11 | Resets missed on some save paths and on key change | `test_p153_scheduler_paths.py::test_learned_state_resets_exactly_when_it_stops_applying` |
| 12 | Test hygiene | `test_p153_hygiene.py`, `test_concurrency_history.py` |
| 13 | Custom ceiling exceeded by `current_limit` and persistence | `test_custom_ceiling_is_never_exceeded_by_growth`, `test_custom_ceiling_holds_under_random_traffic` |

## Not done

- **Other swarm stages size their pool from capacity.** Group reasoning, clustering, atlas and audit ask the scheduler for a budget and start that many workers, so on a single-endpoint setup they never queue at the gate and never drive discovery; only the Concepts stage does. With more than one endpoint, stages that size from `_get_llm_concurrency` (the largest slot's capacity) can queue at a smaller endpoint's gate. Giving those stages a demand signal is a change to `SwarmOrchestrator` sizing and was not in this phase.
- **`abort_check` is bound for the Concepts stage only.** Other stages' retry waits are bounded (30 s each, 90 s in total) and no longer hold a lease, but do not stop early on cancel.
- **Persistent low-utilization rejections do not lower the limit.** *(Superseded by Repair Round 2 below: low-utilization 429 rejections now lower the limit to `in_flight` down to adaptive floor 1.)*
- No live provider call was made. Behaviour against real providers is unverified; a bounded smoke run on one Auto endpoint, after a daemon restart, is the remaining acceptance step.
- Endpoint API keys are present in the DOM of the endpoint editor despite the password input type. Found by the draft during browser verification; not addressed here.

---

## Repair Round 2 (Dec 2026)

Implemented and verified to close Blockers 1–4 and Minors 5–13 prior to merging onto `main`:

- **Adaptive floor = 1 & low-utilization backoff (Blocker 1):** `_compute_min_limit` returns `1` for `capacity_model == "adaptive"` (preserving `_SWARM_FLOOR = 3` for non-adaptive cloud/local slots; swarm stages naturally fall back to non-swarm pools below 3). In `_adaptive_rate_limited`, removed the `_EVIDENCE_UTILIZATION` skip: when `in_flight < limit * 0.5`, the limit drops to `max(min_limit, min(limit - 1, in_flight))`, sets `discovered_ceiling`, and starts a hold; continued rejections reduce multiplicatively down to `1`.
- **Endpoint-wide 429 pacing (Blocker 1):** Added `ComputeSlot.pacing_until` and `PipelineScheduler.pace_slot(node_id, delay_s)` (`capacity_model == "adaptive"`). On `RATE_LIMITED` retries, `LLMClient` calls `pace_slot` *before* releasing the request lease so concurrent workers behind the gate do not immediately stampede into `429` during `Retry-After` / backoff.
- **Retry bounds (Blocker 1):** Split `CloudRetryPolicy` into transient (`max_retries = 2`, `max_total_delay = 90.0` s) vs rate-limit (`max_rate_limit_delay = 180.0` s elapsed budget when default `max_total_delay == 90.0`, safety attempt cap `max_rate_limit_retries = max(24, max_retries * 12)` so `Retry-After: 0` cannot busy-loop, single-wait cap `max_delay = 75.0` s covering full 60 s per-minute windows + 25% jitter). `RetryDecision` now exposes `outcome`.
- **Algorithm versioning & downward convergence (Blocker 2):** Added `ADAPTIVE_ALGO_VERSION = 2` (`concurrency_store.py` schema + `ALTER TABLE` migration). Unversioned/older learned records are ignored and deleted when hydrating an adaptive slot. `_adaptive_success` tracks `slot._round_completions` over `converge_round = max(1, min(slot.current_limit, max(slot.peak_in_flight * 2, 20)))` and converges an oversized `current_limit` down toward `max(5, ceil(peak_in_flight * 1.25))` (`reason="demand_converge"`).
- **Concepts abort semantics & resume (Blocker 3):** `LLMClient` consults `_abort_requested()` before first dispatch on strict adaptive slots. `WorkerFactory._concepts_worker` checks `_raise_if_aborted()` around Pass 1/2/3/3.5 and in exception handling, converting soft-holds, user pauses, cancels, and `LLMRequestAborted` into `HoldPausedError`, `PipelinePausedError`, or `PipelineCancelledError` and invalidating the Generate manifest (`invalidate_generate_manifest`). Resume keeps already-validated SQLite candidates while re-running unvalidated seeds + Generate/Validate.
- **Hold exponent bound (Blocker 4):** Clamped `ceiling_confirmations <= _MAX_CEILING_CONFIRMATIONS` (`16`) and `exp = min(ceiling_confirmations - 1, _MAX_HOLD_EXPONENT)` (`10`), eliminating `OverflowError` while holding `<= _CEILING_HOLD_MAX_S` (`1800` s).
- **Explicit tier start & local endpoint fidelity (Minors 5–6):** `_adaptive_initial_limit(max_concurrent)` returns `max_concurrent` when `max_concurrent > 0` (`Auto` `0` stays `5`). `ComputeSlot.dynamic_capacity` for `capacity_model == "local"` on `cloud:` twins uses `min(max(1, max_concurrent), max(1, current_limit))` to match `02a71c45` identically across `cloud_concurrency=8, 10, 16`.
- **Host parity, strict gate, queue/UI polish (Minors 7–10):** Added `.fritz.box`, `.home`, `.corp`, `.intranet`, `.localdomain`, `//host`, and shared shorthand/hex/octal + invalid-numeric IPv4 parsing across `provider_profile.py` and `providerProfile.ts`. Strict adaptive waits wake cleanly on `remove_node()` (`slot.retired = True`), and non-hook callers time out cleanly at `_STRICT_CALLER_TIMEOUT_S = 180.0` s raising `RequestGateTimeoutError`. `queue.py` accesses `_scheduler_mod.pipeline_scheduler` dynamically, and `ConcurrencyHealth.tsx` handles all 6 new history reasons (`demand_converge`, `growth_paused`, `user_ceiling`, `config_reset`, `auto_transition`, `user_tier_set`).
