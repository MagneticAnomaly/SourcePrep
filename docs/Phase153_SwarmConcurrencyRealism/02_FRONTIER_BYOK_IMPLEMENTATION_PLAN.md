# Phase 153 — Frontier BYOK Implementation & Verification

## Decision

The Ollama Cloud 1/3/10 plan limits remain unchanged. This work addresses the separate frontier BYOK defects identified during review:

- `cloud_concurrency=0` (Auto) was coerced to 1, making adaptive discovery inaccessible.
- Remaining requests per minute were incorrectly converted into a concurrent-connection cap.
- Generic OpenAI-compatible endpoints were assumed to expose direct-OpenAI headers; throughput could update the wrong provider slot.
- Concept Generate used three semantic scopes for every provider; Validate used five workers by default.
- Retries ignored Retry-After and did not reliably report the final rejected attempt.

The reference implementation `/Volumes/Thunderbolt/AI/OSS/open-claude-code/archive/open_claude_code/vendor/sdk/src/core.ts:585-658` retries 429/408/409/5xx using Retry-After or exponential backoff/jitter. Its task tool starts independent agent loops in parallel; it does not translate RPM headers into connection limits. Its v2 `core/rate-limiter.mjs` similarly uses bounded retry delays. This informed the separation between transport retries and scheduler capacity.

## Implemented behavior

### Scheduler

- Direct OpenAI/Anthropic retain predictive-header support; generic OpenAI-compatible BYOK gets a separate reactive capability.
- Auto preserves zero as the configured cap and uses adaptive `current_limit`. Fresh adaptive slots start at five, with demand-gated growth and rejection backoff.
- Explicit Custom/tier values remain hard ceilings across gate acquisition, jumpstart, additive growth, and demand recovery.
- Rate-limit remaining counts never rewrite the configured maximum. The most constrained available request/token ratio pauses growth; replenished ratios permit normal demand-gated recovery.
- Throughput reporting uses the client's resolved endpoint node rather than broadcasting across a provider prefix.
- Explicit→Auto or provider/identity changes clear stale learned state at the settings-save boundary. Ordinary Auto saves/restarts retain learned capacity.
- Ollama Cloud/local, Moonshot/Kimi-compatible, and Google keep fixed-cap scheduling. Public OpenRouter resolves to its cloud slot; loopback/private compatible endpoints remain local.
- Concept stages can query exact endpoint capacity without the graph-stage minimum-three non-swarm fallback.

### Transport

- Direct OpenAI/Anthropic/Google and generic-compatible calls share bounded retry behavior: two retries, exponential delay with jitter, Retry-After/retry-after-ms support, and a 90-second cumulative-delay bound.
- Every rejected HTTP attempt is reported once, including final exhaustion. Recovered retries do not emit a duplicate success-growth signal.
- Non-retryable errors and timeout exception behavior are preserved. The existing request-gate lease remains held across retries.

### Concept stages

- Supported cloud BYOK (Auto or Custom) uses the existing per-category Generate profile, currently 12 categories. Custom controls execution wave size, not semantic partitioning.
- Generate accepts an independent optional `max_workers`; standalone default behavior remains unchanged.
- Validate uses `min(candidate_count, capacity)` from the Concepts worker. Standalone default remains five.
- Ollama/fixed/local Concepts retain three-axis Generate. No arbitrary category partitioner was added.
- Telemetry distinguishes logical task count, requested capacity, and configured executor size.

### UI

- OpenRouter/generic-compatible endpoints expose Auto and Custom. Auto writes `plan_tier='auto', cloud_concurrency=0` and describes demand/rate-limit adaptation rather than guaranteed headers.
- Direct BYOK tier labels describe optional worker caps, not official concurrent-connection quotas. Google/Ollama controls remain unchanged.
- The user's live OpenRouter setting remains `cloud_concurrency=1`; no automatic migration or settings write was performed.

## Verification evidence

- **339 backend tests passed** across scheduler, request gate, rate-limit discovery, transport, endpoint validation, and concept suites.
- Added deterministic tests prove Auto growth 5→10→20, Custom=8 blocking a ninth request until release, exact OpenRouter slot isolation, fixed Google/Ollama rejection behavior, provider replacement, and stale-lock reset.
- Blocking mocked LLM tests measured **four actual simultaneous Generate workers across all 12 categories** and **eight simultaneous Validate workers**, exceeding the old five-worker limit when capacity permits.
- Retry tests cover immediate success, recovered/exhausted 429, retryable 5xx, non-retryable 4xx, Retry-After forms, malformed/excessive delays, and bounded attempt/delay behavior.
- Three selector tests pass for reactive Auto, explicit Custom, and unchanged Ollama behavior. Browser inspection of the real OpenRouter editor confirmed reactive Auto/Custom options; the editor was reloaded without saving, and live settings were re-read to verify Ollama=10/OpenRouter=1 unchanged.

No paid BYOK calls were made. The running daemon has not been restarted and therefore must load the changed backend before a live run. No real provider's maximum throughput is claimed from mocks; live validation remains opt-in and must specify endpoint, model, request count, and spending bound.

## Out of scope / follow-up

- No Ollama concurrency-tier or local hardware changes.
- No arbitrary concept category partitioner or public `swarm_size` rename.
- Concept timeout arguments are not true hard per-worker deadlines; cancellation/deadline semantics need a separate change.
- The existing 120-second request-gate timeout may proceed uncapped; that behavior was not changed.
- Endpoint API keys are currently exposed in the DOM of the live editor despite password input type. This is an existing security issue discovered during browser verification and should be tracked separately; no credential value is included in this document.
- Unrelated dirty-worktree console/website/pipeline changes were not reverted or committed.

## Remaining acceptance step

After the user deliberately selects Auto for a frontier BYOK endpoint and the daemon is restarted, run a separately authorized bounded smoke workload. Record configured cap, adaptive limit, actual in-flight requests, retries, and wall-clock time. Do not infer provider capacity from remaining RPM alone.
