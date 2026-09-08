# Model-Locality Gate

**Status:** implemented on `feat/host-llm-locality`
**Applies to:** projects whose indexed content must not leave the machine
**Related:** `.handoff/HANDOFF-HALBERT-FEEDBACK-SYNTHESIS-2026-09-07.md` (Addendum v2 §2, §2a)

---

## What problem this solves

A host-scope project indexes a machine's own configuration tree. Its content
is the machine's own state, so it must not be sent to a vendor.

Provider name cannot answer whether a call stays on the machine. Two ways a
call leaves while looking local:

1. **Cloud-tagged models.** An Ollama model tagged `:cloud` is proxied to the
   vendor at inference time. The daemon still answers on `localhost:11434`, so
   every URL-based and provider-based check passes.
2. **Remote endpoints.** A provider named `ollama` can point at another host.
   `is_provider_allowed`'s own docstring notes this and does nothing about it.

Before this gate, `_LOCAL_PROVIDERS` contained `ollama`, so both cases were
treated as local and bypassed the model policy entirely.

This was not hypothetical. The host project's token telemetry recorded 85
calls to a cloud-tagged model across enrichment, clustering and atlas tasks,
with staged host files present in the enriched corpus.

## The rule

A target is local only when **all three** hold:

| Condition | Why |
|---|---|
| Provider is a known on-device runtime | A vendor API is never local |
| No tag segment equals `cloud` | `:cloud` is a vendor proxy |
| Endpoint host is loopback | A local provider can point elsewhere |

Anything unknown or missing returns "not local", so a gap fails closed.
A loopback endpoint is **necessary, never sufficient** — locality is never
inferred from the URL alone.

## How a project opts in

Write `.sourceprep/team_config.json` in the project root:

```json
{
  "format_version": 1,
  "admin_policy": {
    "model": {
      "require_local_models": true
    }
  }
}
```

Default is `false`. Projects that do not set it are completely unaffected.

## What the gate does

**Before a build starts.** `run_deep_enrichment` and `run_finalize` refuse to
start while any configured slot cannot be proven local, and log every
offending slot by name. The check is once-per-group rather than per-call
because the LLM stages fan out across worker threads: a run that trips on call
30 of 85 has already sent 29 payloads.

Three entries reach a model without passing through those two methods, so they
are gated as well:

| Entry | Why it needs its own gate |
|---|---|
| `_start_group` | `run_single_stage` runs a finalize stage under its own group identity, and `run_deepening_only` calls `_start_group` directly |
| `resume_paused` | resume does not pass through `_start_group` |
| `swap_model` | it pauses and resumes precisely so workers pick up a changed LLM config, which would otherwise move a restricted project onto a cloud model mid-run (covered via `resume_paused`) |

`fast_sync` is deliberately not gated. Its LLM stages are profile-gated off
for `system_config` scopes and embedding runs locally, so a restricted project
can still index and embed its tree while cloud slots stay configured for other
projects.

**Per call.** `LLMClient(require_local_models=True)` refuses as the first
statement of `generate()`, before sanitization, audit and transport. It sits
outside any `try/except` on purpose: the surrounding DLP block swallows every
exception, which would defeat a gate placed inside it.

**Embedding is included** in the preflight. Embedding a config file sends its
text to whoever serves the embedding model.

## Scope and limits

- The gate governs **which model** may be called, not **what is sent**.
  SourcePrep still has no secret detection on the embedding path; a credential
  in a staged file is embedded verbatim and returned by `prep_search`. The
  staging filter remains the credential boundary.
- Opt-in is per project. A daemon-wide default is not implemented.
- Only the build pipeline is gated. An MCP tool or API route that calls a
  model directly for a restricted project is not covered; such callers should
  pass `LLMClient(require_local_models=True)`.
- `_LOCAL_PROVIDERS` is shared with the existing policy helpers, so adding a
  runtime there widens both.

## API

```python
from prep.core.model_locality import (
    CloudModelBlockedError,     # raised on refusal
    is_local_model_target,      # bool: provider + model + endpoint
    assert_local_model_target,  # raises unless provably local
    enforce_model_locality,     # policy-aware; no-op unless opted in
    find_nonlocal_slot_targets, # preflight over the daemon llm_config
)
```

## Tests

| File | Covers |
|---|---|
| `tests/test_model_locality_gate.py` | the locality rule, the raiser, policy parsing, `LLMClient` refusal |
| `tests/test_model_locality_preflight.py` | slot scanning, embedding, disabled slots, unresolvable endpoints |
| `tests/test_orchestrator_locality_gate.py` | group refusal, fail-closed behavior, and the real on-disk opt-in file |
