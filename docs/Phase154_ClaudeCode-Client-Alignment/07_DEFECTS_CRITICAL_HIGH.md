# Critical and high defects

Phase 154 · reference · 2026-11-17 · [index](README.md)

This record covers the five defects that [SUMMARY.md](SUMMARY.md) rates critical or high: C1, C2, C3, H1 and H2. Each one gets the code path walked with file and line, how it was found and verified, who it hits and since when, live evidence, a safe reproduction, the root cause, a code-level fix design, the tests that should pin it, acceptance criteria, related defects and the risks of the fix. Medium and low defects are in [08_DEFECTS_MEDIUM_LOW.md](08_DEFECTS_MEDIUM_LOW.md). Ordering across all fixes is in [10_IMPLEMENTATION_PLAN.md](10_IMPLEMENTATION_PLAN.md), and undecided points are collected in [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md). C3 describes an unfixed exposure of the daemon, so this file stays internal (`docs/Phase*` is on the public-mirror denylist) until C3 is fixed.

## Status

| ID | Defect | Fix-first | Introduced | Research commit (`24e7bac9`) | Local `main` and `origin/main` |
|---|---|---|---|---|---|
| C1 | Every swarm coordinator and synthesis call raises `NameError` | #1 | `8d67ff94`, 2026-11-15 | Present | Fixed on local `main` by `c3f74e66` (2026-11-17). Still present on `origin/main` (`5864bc6e`) |
| C2 | Deep enrichment empties the CodeIndex of projects that never set a scope | #2 | Merge `57706547`, 2026-04-28 | Present | Present |
| C3 | Daemon open to DNS rebinding and cross-site simple requests by default | #3 | Opt-in token since `448dd676` (2026-02-21); daemon-hosted MCP since `aba99fad` (2026-09-10) | Present | Present |
| H1 | Default Rust analyzer records the wrong module for Python from-imports and never sees relative imports | #4 | `5c561355` (2026-02-07); leaf-symbol matching `c4c4b9d2` (2026-02-25) | Present | Present |
| H2 | Claude Code setup points at `.claude/mcp.json` with a `servers` key, which Claude Code never reads | #5 | `856f6e61` (2026-04-01); `mcpSetup.ts` `0cbf7f9b` (2026-05-06) | Present | Present |

Fix status on branch `claude/pensive-mahavira-cf2a5d`, which was rebased onto local `main` and so carries C1's fix (2026-11-17, local only, not pushed):

- C2: fixed by plan tasks 0.9-0.11 (one tri-state helper, `resolve_included_paths`; automatic builds refuse to empty a populated CodeIndex). Tasks 0.12 and 0.13 wait on Q128 and Q129, so indexes already at `empty_scope` stay empty until their next deep-enrichment run or a manual build.
- C3: layers 1 and 2 (plan tasks 1.1-1.3 and the loopback half of 1.4): a Host allowlist, an Origin guard on writes, a narrowed CORS list, exact Origin checks on the MCP routes and the standalone transport, and a loopback-only dashboard dev server. Layers 3-7 (redaction, file modes, key hygiene, proxy hardening, the token) are still open, so saved keys remain in GET responses for any page that passes those two layers.
- H1: fixed in the engine and on the impact path by plan tasks 2.3-2.5. Existing indexes keep the wrong graph until they are re-parsed, because task 2.1 (parser version stamps) is not done; the daemon also keeps the old engine until `prep_engine` is rebuilt and the daemon restarted.
- H2: not started.

Conventions used below:

- Line numbers refer to this branch's HEAD, whose code is identical to `24e7bac9`, the commit the research used. Local `main` (`aa92ae04` at writing) differs in these files only by C1's fix, which turns the one-line import at `swarm_orchestrator.py:27` into a six-line parenthesised import and so moves every later line of that module down by five, and by a two-line addition at `project_helpers.py:396`, which moves `compute_index_membership` down by two lines.
- "ledger: cluster/id" points at an entry in [13_VERIFICATION_LEDGER.md](13_VERIFICATION_LEDGER.md). The ledger's corrected claims override the first-wave reader claims.
- "Found while writing" marks a fact established for this record on 2026-11-17 by reading code, git history, on-disk index files or the running daemon. Those facts did not go through the verifier pass.
- Every live check against the user's own daemon and data was read-only. Where a check touched API keys, only presence was printed, never a value.

## C1. Every swarm coordinator and synthesis call fails

### Summary

`SwarmOrchestrator._llm_call_with_timeout` runs each coordinator and synthesis LLM call through a nested helper that first calls `hold_paused_for_llm` and `raise_hold_paused_for_llm`. The module never imports either name. Every call raises `NameError` in its worker thread, and the wrapper's catch-all turns it into `(None, 0)`, the same value a timeout or a provider error produces. Coordinators fall back to an empty plan, synthesis falls back to the raw union of worker outputs, and nothing in the product names the real cause. Severity critical (ledger: llm/L1). Fix-first #1. The fix is one import line, already committed on local `main` as `c3f74e66` but not on this branch or on `origin/main`.

### Mechanism

The failing path, from the callers down:

1. Four production stages build a `SwarmOrchestrator` and call `execute()`: concept seeding (`src/prep/core/concept_seeder.py:790`), group reasoning (`src/prep/core/group_reasoning.py:602`), clustering (`src/prep/core/cluster.py:1608`) and atlas generation (`src/prep/core/atlas/generator.py:1159`).
2. `execute()` (`src/prep/core/swarm_orchestrator.py:1131`) checks the soft hold at the pre-coordinator boundary through the mixin (`self._hold_paused()` at 1215-1216). That path works, because `HoldAwareMixin._hold_paused` calls `hold_paused_for_llm` inside `holds.py`, where the name exists. It then calls `self._coordinate(...)` unconditionally at 1219.
3. `_coordinate` (455) builds the prompt and calls `_llm_call_with_timeout(..., phase="coordinator", llm=self.coordinator_llm)` at 478-485.
4. `_llm_call_with_timeout` (349) defines the closure `_generate_and_capture` (405-414). Its first statement, line 407, evaluates `hold_paused_for_llm(client, self.project_id, logger)`. The name is not a local, not a closure variable, not a builtin and not a module global: line 27 imports only `HoldAwareMixin` and `HoldPausedError` from `prep.services.pipeline.holds`. Python raises `NameError` at name lookup, before any argument is evaluated, so the outcome does not depend on `project_id`, on the LLM client or on whether a hold exists. The two helpers do exist, at `src/prep/services/pipeline/holds.py:159` and `:96`.
5. The closure runs on a one-thread pool (`ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"swarm-{phase}")`, 417-424). `future.result(timeout=timeout_s)` re-raises the `NameError` in the calling thread.
6. `except Exception as exc:` at 443 checks `isinstance(exc, HoldPausedError)`, which is false, logs `"[Swarm/%s] LLM call raised"` at WARNING with the traceback, and returns `(None, 0)` at 449. The `finally` at 450 shuts the pool down without waiting.
7. `_coordinate` sees `text is None`, records `phase_end("coordinator", success=False, reason="timeout_or_error")` in the swarm event log and returns `(None, tokens)`. `execute()` logs that the coordinator failed or timed out and substitutes `CoordinatorPlan(assignments=[])`. Fan-out then gives every worker the generic angle `"Perform standard architectural analysis"` (573).
8. Fan-out workers do not go through `_llm_call_with_timeout`, so they still run and still produce output.
9. Synthesis takes the same route. `_synthesize` (807) calls `_synthesize_single` (1046) directly or through `_synthesize_chunked`, whose per-chunk and meta calls are at 913 and 985. Every path reaches `_llm_call_with_timeout(..., phase="synthesis")` at 1095-1102, gets `(None, 0)` and returns no parsed result.
10. Callers fall back to merging raw worker outputs. In concept seeding the fallback (`concept_seeder.py:1040-1080`) logs that the synthesis pass produced no concepts and records a `concepts_synthesis_failed` telemetry event whose remediation text tells the operator to raise the swarm wall-time budget. For this cause that advice is wrong.
11. The per-call hold check that the introducing commit meant to add never runs. The phase-boundary checks in `execute()` still work, and `execute()` still converts a `HoldPausedError` into a paused result at 1289-1300.

### How it was found and verified

The first-wave reader of SourcePrep's LLM layer flagged the bare calls. The verifier confirmed it (ledger: llm/L1) with an AST check that the module has no module-level binding, no nested import and no star import of either name, and walked the call sites and history. It corrected two details of the original claim: the failure is logged at WARNING with a traceback, so it is not silent in the log, and only coordinator and synthesis calls fail, not fan-out workers. A second verifier finding (ledger: llm/new-3) records that the existing tests would have caught it. C1 was one of the four defects re-read by hand after the verifier pass.

Found while writing: `ruff check --no-cache --isolated --select F821 src/prep/core/swarm_orchestrator.py` (ruff 0.15.0 from the main checkout's venv, static analysis only) reports exactly two findings, `407:16` and `408:17`, both "Undefined name". The fix commit `c3f74e66` on local `main` states that 9 swarm tests were failing before it.

### User impact

Who is affected: every project whose pipeline runs a swarm stage, which covers concept seeding, group reasoning, cluster labelling and atlas generation when the swarm path is selected for the stage.

What fails:

- No coordinator plan is ever produced, so workers analyse their groups with a generic angle instead of scoped assignments and priority concerns.
- Cross-group synthesis never happens. Concepts are not deduplicated or merged into global concepts, and group reasoning loses its cross-group patterns, shared coupling risks and data-flow chains.
- The clarifying questions that synthesis produces are lost. Worker-level questions survive, because concept seeding has merged worker questions into its fallback since a Phase 123 follow-up.
- Claude Code users see this downstream, through noisier and less connected concepts in `prep()` ambient context, `prep_concepts` and the atlas.

Loud or silent: loud in the daemon log (one WARNING with a traceback per call) and visible in the swarm event log (`success=False`, `reason="timeout_or_error"`). Silent in the product: the run completes, the UI shows no error, and the only telemetry event points at the wrong remedy.

Since when, from git history:

- `addd8b85` (2026-05-04) added soft-hold checks to `SwarmOrchestrator` at phase boundaries, importing the holds helpers inside the methods that used them.
- `b6b6ef1c` (2026-05-28) collapsed those wrappers into `HoldAwareMixin` and deleted the function-local imports. That was correct at the time, because the module no longer called the free functions.
- `8d67ff94` (2026-11-15 11:54 -0500, "fix(pipeline): preserve hold pauses and close terminal failures") added the two bare calls at 407-408 and the `isinstance` re-raise at 444-445, without an import. Its message reports "239 hold/pause tests; 183 M3a/P1/orchestrator tests" and "Live daemon verification remains pending".
- `8d67ff94` reached `origin/main` the same day inside a push of `411e3ffd` (11:59, "test(pipeline): verify the merged pause and checkpoint behavior"), followed within a minute by merge `5864bc6e` (12:01), whose second parent is `411e3ffd`. `git ls-remote origin refs/heads/main` on 2026-11-17 still returns `5864bc6e`.
- `c3f74e66` (2026-11-17 10:24 -0500) on local `main` imports both helpers and repairs three other tests that `8d67ff94` had broken (the hold-guard catalogue's line anchors, a deepening mock and a rebuild wipe-marker assertion). This branch, cut from `24e7bac9`, does not contain it.

The exposure window is every daemon running code from `8d67ff94` onwards without `c3f74e66`, which includes anyone on `origin/main` today.

### Live evidence

None. The verifier found no `[Swarm` lines in the daemon logs written since the commit. Found while writing: the six launchagent daemon logs from 2026-11-14 to 2026-11-17 under `~/.local/share/sourceprep/launchagent/` contain no `[Swarm` or `NameError` lines, and the newest swarm event log under `~/.local/share/sourceprep/logs/swarm/` is from 2026-07-11. No swarm stage has run on the review machine since the regression, so the evidence is static analysis plus the test failures `c3f74e66` reports. The launchagent daemon running at writing time started at 08:33 on 2026-11-17, before `c3f74e66` (authored 10:24) reached the main checkout's `main` at 10:31. The daemon has no hot reload, so treat it as running the broken module until it restarts. An older daemon process, started 2026-11-15 17:36 when the main checkout's `main` already held `8d67ff94`, is also still alive: it no longer listens on 8400 but still holds four established connections from mcp-remote bridges attached before the restart (`ps` and `lsof`, read-only; Q118 in [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md)).

### Why the existing tests did not catch it

`tests/test_swarm_orchestrator.py` would catch it, and does. `test_coordinator_produces_plan` (75-88), `test_synthesis_produces_cross_group_insights` (218-238) and `test_full_swarm_happy_path` (272-306) build `SwarmOrchestrator(llm=MagicMock())` and call `_coordinate`, the synthesis path or `execute()`. All three go through the real `_llm_call_with_timeout`. Nothing patches the hold helpers and no conftest injects them. Each test asserts a non-`None` plan or synthesis result, so each fails on the broken tree. SUMMARY left open whether those suites did not run before the commit or mock past the call. They do not mock past it, so they cannot pass on that tree, and the suites the commit message reports do not include them.

`c3f74e66`'s message reports nine failing swarm tests, by topic: coordinator plan, synthesis insights, full run, coordinator routing, think=False, timeout fallback and zombie cleanup. Reading the test files at `24e7bac9` gives the three above plus six more. In `tests/test_swarm_orchestrator.py`, `test_coordinator_none_fallback_routes_planning_through_worker` (353) and `test_coordinator_calls_use_coordinator_llm_only` (384) assert that the coordinator client's `generate` was called. In `tests/test_swarm_orchestrator_timeout.py`, `test_coordinator_passes_think_false` (209) and `test_synthesis_passes_think_false` (232) assert a non-`None` plan or synthesis result, and `test_execute_continues_with_default_assignments_on_coord_timeout` (66) asserts `call_count["coord"] >= 1`. In `tests/test_swarm_stress.py`, `test_zombie_session_captured_on_timeout` (274) asserts that the timeout path closed the session the closure captured, and the closure raises before it captures one. All six depend on the closure getting past line 407 to `client._session` (410) or `client.generate` (415). This mapping is inferred from the code; the tests were not run. Four things let the regression through:

1. The commit's verification ran hold, pause and orchestrator suites, not the swarm suite. The test file the commit added, `tests/test_phase145_m3c_hold_pause.py`, never constructs a `SwarmOrchestrator` or calls `_llm_call_with_timeout`. Its only contact with swarms is scheduler state: it resets `scheduler._swarm_window` (31, 66) and patches `_resolve_model_for_stage` and `is_swarm_active_for_stage` (191-192).
2. The failure-path tests mask the bug. `test_coordinator_failure_returns_none` (90), `test_synthesis_failure_returns_none` (240) and `test_coordinator_failure_falls_through_to_fanout` (308) expect `(None, 0)` or a fallback, and they pass, because to the wrapper a `NameError` looks exactly like a provider error.
3. CI could not run the suite. Found while writing: the Security Audit workflow runs `python -m pytest tests/ -v --tb=short -q -k "not test_end_to_end"` (`.github/workflows/security-audit.yml:96`) on pushes and pull requests to `main`, weekly on Mondays and on manual dispatch (`:3-11`). Its run for `5864bc6e` on 2026-11-15 (run 43738799208) failed in the "Python test suite" job with "Interrupted: 268 errors during collection". 266 of the 268 are `ModuleNotFoundError: No module named 'prep_engine'`: 265 come through the module-level `import prep_engine` at `src/prep/core/walker.py:25`, one from `tests/test_phase133_bimodal_walker.py:18`, and the other two are a missing `playwright`. The job installs the Python package with `pip install -e ".[dev]"` but never builds the Rust extension that Phase 133 made mandatory (`src/prep/core/trace/builder.py:18-41` defers its own import but raises on first use; `walker.py` imports it unconditionally). The same run's "cargo audit", "Rust engine tests" and "npm audit" jobs also failed. The twelve most recent runs of the workflow, back to 2026-09-21, are eleven failures (push and weekly schedule) and the cancelled push run for `411e3ffd`; older runs were not checked. A red result therefore carried no signal.
4. Nothing runs ruff. `pyproject.toml` selects the `F` rule family, which includes F821, but no workflow and no pre-commit hook invokes ruff. ruff finds this bug statically in under a second.

### Reproduction

Run on a tree that contains `8d67ff94` but not `c3f74e66`, such as this branch or `origin/main`, from the repository root:

```bash
.venv/bin/ruff check --no-cache --isolated --select F821 src/prep/core/swarm_orchestrator.py
.venv/bin/pytest tests/test_swarm_orchestrator.py -v \
  -k "coordinator_produces_plan or synthesis_produces_cross_group_insights or full_swarm_happy_path"
```

On the broken tree ruff reports two F821 findings at lines 407 and 408, and the three tests fail with the `[Swarm/coordinator] LLM call raised` or `[Swarm/synthesis] LLM call raised` warning and a `NameError` traceback in the captured log. After the fix ruff is clean and the tests pass. Neither command touches user data. ruff only reads source. The test suite's autouse fixtures in `tests/conftest.py` point the global stores at `tmp_path`, and `_isolate_concurrency_store` patches `prep.core.paths.data_dir` to a temporary directory, so the swarm event log that `execute()` writes by default (`default_log_dir()`, `<data_dir>/logs/swarm/`) lands there too.

### Root cause

A refactor removed imports that nothing used any more. A later change re-introduced calls to the same free functions inside a nested closure, next to a mixin whose methods call those names inside `holds.py`, so the names looked available. Python resolves names at call time, so the module imports cleanly and the error appears only on the first call. The wrapper's catch-all was built to absorb provider failures and classifies any exception as one. Three process gaps let it ship: no static undefined-name gate, a CI test job that cannot collect tests, and a commit verified with suites that do not exercise the changed function.

### Fix design

1. Import the helpers. Extend line 27 to `from prep.services.pipeline.holds import HoldAwareMixin, HoldPausedError, hold_paused_for_llm, raise_hold_paused_for_llm`. `c3f74e66` imports the same four names, written as a parenthesised multi-line import. Keep the free functions rather than calling `self._hold_paused()`: the mixin checks `self._hold_llm_for_check`, which `SwarmOrchestrator` points at `worker_llm`, while the per-call check deliberately gates on `client`, the coordinator LLM for these two phases.
2. Add a static gate. A new CI job, separate from the test job, installs only ruff (no Rust extension needed) and runs `ruff check --select F821 src/prep`. Add the same check to a pre-commit hook. The gate cannot be switched on as-is: found while writing, `ruff check --isolated --select F821 src/prep` reports 20 findings on this branch. Two are C1. `src/prep/core/index.py:277` (`DEFAULT_EXCLUDE_DIR_NAMES`) is a latent runtime `NameError` in `CodeIndex.build`'s fallback exclude list, reached when the repo policy yields no exclude globs. `src/prep/mcp_config.py:157-161` is unreachable code after a `return`. The others sampled (`search.py:468`, `push_engine.py:354`, `audit/runner.py:318`, `embedder.py:948`, `atlas/routing.py:603`, `index.py:1199`, `server.py:461` and `:464`) are annotations in modules that use `from __future__ import annotations` or quoted annotations; they never evaluate at runtime but should import their names under `TYPE_CHECKING`.
3. Make the CI test job real. Build `prep_engine` with maturin in the Python test job, or install the wheel that `engine-wheels.yml` already builds, and install `playwright` or mark the two modules that import it as optional. Until the suite collects, CI protects nothing.
4. Make the wrapper honest about what failed. Split the `except Exception` at 443 so that errors raised by SourcePrep's own code before `client.generate` returns (`NameError`, `AttributeError`, `ImportError`, `TypeError`) log at ERROR. Return a typed outcome instead of a bare `(None, 0)`, for example `LLMCallOutcome(text: Optional[str], tokens: int, failure: Optional[str])` with `failure` one of `timeout`, `rate_limited`, `overloaded`, `bad_request`, `parse`, `length` or `internal_error`, matching the typed failures proposed in 5.3.2 of [09_OPPORTUNITIES.md](09_OPPORTUNITIES.md). Only the two call sites at 478 and 1095 change. Record the failure kind as the `reason` in `phase_end` instead of the fixed `"timeout_or_error"`, and have concept seeding's remediation text name the recorded reason.

### Tests to add

- `test_llm_call_with_timeout_honours_soft_hold`: `monkeypatch.setattr(swarm_orchestrator, "hold_paused_for_llm", lambda *a: True)` with a `MagicMock` LLM; assert `pytest.raises(HoldPausedError)` from `orch._llm_call_with_timeout(..., phase="coordinator")` and `llm.generate.assert_not_called()`. Because `monkeypatch.setattr` defaults to `raising=True`, this test also fails with `AttributeError` if the module ever loses the name again.
- `test_llm_call_with_timeout_calls_generate_when_not_held`: patch the helper to return `False`; assert the call returns the mock's text and token count.
- `test_internal_error_is_reported_as_internal_not_timeout` (with fix 4): make the closure raise `NameError`; assert the outcome's `failure == "internal_error"`, an ERROR log record, and a `phase_end` reason of `internal_error`.
- Keep `test_coordinator_produces_plan`, `test_synthesis_produces_cross_group_insights` and `test_full_swarm_happy_path` in the required CI set, together with `tests/test_soft_hold_primitive.py`, `tests/test_swarm_orchestrator_timeout.py` and `tests/test_swarm_stress.py`. Six of the nine tests that `c3f74e66` reports failing are in the last two modules. The stress module's `TestLiveCloud` class is skipped unless a local Ollama with the cloud model answers (`@requires_ollama`, `@requires_cloud`, 409-411); the rest of the module needs no model server.
- The ruff F821 job from fix 2 acts as a tree-wide test.

### Acceptance criteria

- `ruff check --select F821 src/prep` reports zero findings, and CI fails on a new one.
- `tests/test_swarm_orchestrator.py`, `tests/test_swarm_orchestrator_timeout.py`, `tests/test_swarm_stress.py` and `tests/test_soft_hold_primitive.py` pass in CI with `prep_engine` built.
- A live concept-seeding run on a small project (PowerMateReborn is the Phase 145 baseline) writes `phase_end` with `success=True` for both coordinator and synthesizer in its swarm event log, logs no `LLM call raised` warning, and records no `concepts_synthesis_failed` event.
- With a soft hold set on the coordinator's endpoint, `execute()` returns `paused=True` instead of a fallback result.
- `origin/main` contains the import fix.

### Related defects

- M16: coordinator and synthesis calls pass no `num_predict`, so output is capped at 2,048 tokens while merging up to 200 workers. C1 has masked it since 2026-11-15; it returns the moment C1 is fixed.
- M14 (retry policy), M17 (token accounting that is always zero) and M18 (concept swarms' `as_completed` timeout handling) are the other LLM-layer defects in [08_DEFECTS_MEDIUM_LOW.md](08_DEFECTS_MEDIUM_LOW.md).
- 5.3.2 (typed failures), 5.3.1 (retry helper) and 5.5a (static gate) in [09_OPPORTUNITIES.md](09_OPPORTUNITIES.md) are the opportunities this incident argues for.
- ledger: llm/new-3 (tests that would have caught it).

### Risks of the fix

- The per-call hold check becomes live for the first time. A coordinator or synthesis call against a held endpoint now raises `HoldPausedError`, which `execute()` converts to a paused result. Callers already handle paused results after the M3c work, but this path has never been exercised against a live daemon ("Live daemon verification remains pending" in `8d67ff94`).
- Synthesis runs again, so its wall time counts against the swarm budget again. The Phase 123 and Phase 136 Part 09 wall-time behaviour and chunked synthesis (`PREP_SYNTHESIS_CHUNK_MAX_WORKERS`) come back into play, and M16's 2,048-token cap can truncate the JSON, which now surfaces as `parse_failed` rather than as an exception.
- Switching on the F821 gate means fixing 18 other findings first. Fixing `index.py:277` turns a crash on the fallback path into the intended directory excludes, which is a behaviour change for any project that reaches that path.

## C2. Deep enrichment empties the semantic index of every project that never set a scope

### Summary

After every completed deep-enrichment run, post-flight rebuilds the CodeIndex, the chunk-embedding and full-text index behind `prep_search`'s code results. It computes the scope with `compute_index_membership`, which returns an empty set when the project never touched its Knowledge Scope. That empty list reaches `CodeIndex.build`, whose tri-state contract reads `[]` as "the user explicitly cleared the scope; embed nothing", and the build atomically replaces the existing index with an empty one (`build.mode: "empty_scope"`). The manual build endpoint was fixed for the same confusion in June. The pipeline path was not. Severity critical (ledger: indexing/I2). Fix-first #2.

### Mechanism

1. Trigger. `PipelineOrchestrator._finish_completed_run` (`src/prep/services/pipeline/orchestrator.py:3223`) runs when a group completes. When `run.group == "deep_enrichment"` it calls `self._trigger_code_index_build(run.project_id, pfl)` (3307-3308), a delegate (5523-5525) to `PostFlightActions.trigger_code_index_build`.
2. `src/prep/services/pipeline/post_flight.py:185-226` skips locked projects, reads globs and size limits from `project.config`, and at line 208 sets `included_paths = sorted(compute_index_membership(project_id))`. The comment above it (203-207) says the tri-state semantics are preserved. They are not: `sorted(set())` is `[]`, and `None` can never come out of this expression.
3. `compute_index_membership` (`src/prep/services/project_helpers.py:692-708`) returns `set(cfg.get("included_paths") or [])` plus the paths of every named scope in `scope_store`. A missing key and an explicitly empty list both give `set()`.
4. `build_manager.start_project_build` passes `included_paths` through unchanged (`src/prep/services/build_manager.py:245-304`) to the build thread and on to `CodeIndex.build` (`src/prep/core/index.py:212`).
5. `index.py:404-433` documents the contract (`None`: no scope, embed everything; `[]`: explicitly empty, embed nothing; a list: only those paths) and applies the filter whenever `included_paths is not None`. With an empty set no file passes `_is_included`, and the build logs `included_paths filter: N -> 0 files (from 0 selected paths)`.
6. `index.py:705-787` treats "no documents and `total_files == 0`" as the legitimate empty-scope case. It writes `documents.json` as `[]`, an empty `embeddings.npy`, and a fresh empty `fts.sqlite3` so that the swap cannot keep the old keyword index. It writes a manifest with `mode="empty_scope"` and `files_total=0`, then calls `_swap_index_dir(temp_dir)`, which replaces the live CodeIndex atomically. The hardened swap preserves everything that is not CodeIndex output (trace graph, atlas, concepts, `knowledge_documents.json`), so only code retrieval is wiped. It logs, at INFO like the filter line before it, "Built empty CodeIndex (Knowledge Scope is empty ...)".
7. Nothing writes `included_paths` when a project is created. `POST /projects` (`src/prep/api/routers/projects/crud.py:52`) and `prep add` never set it. Only `PUT /projects/{id}/included_paths` (`crud.py:557`, persisted at 598) and `mutate_global_scope` write it. Every project whose owner never opened the Scope panel is therefore in the vulnerable state.

The tri-state is decided in three different ways by the code paths that start CodeIndex builds:

- `src/prep/api/routers/projects/build.py:48-58` (`POST /projects/{id}/build`) is correct. An explicit request body wins. Otherwise it passes `None` when neither the `included_paths` key nor any named scope exists, and the membership union when either does.
- `src/prep/api/routers/projects/watch.py:112` (the watcher's build trigger) reads `cfg.get("included_paths")`. That gives `None` for an unscoped project, so the watcher embeds everything, but it ignores named scopes entirely.
- `src/prep/api/routers/scope.py:50` (`_build_fn`, run after a scope change) uses `compute_index_membership` and collapses `None` to `[]` like post-flight. It is reached only after a scope mutation, when the key usually exists.

A fourth reader, `src/prep/api/routers/scopes.py:34`, passes `cfg.get("included_paths") or None` to rules regeneration. That is the opposite collapse, harmless there because it only shapes the focus areas in generated rules files.

### How it was found and verified

The reader that examined how SourcePrep had indexed OCC found OCC's CodeIndex empty: `build.mode: "empty_scope"`, `files_total: 0`, and no `included_paths` key in the registry config for that project (see [11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md)). The verifier confirmed it (ledger: indexing/I2) and corrected the framing: the effect is a silent wipe after every deep-enrichment run on any never-scoped project, which is wider than an empty first build. It also found that no shared helper exists and that three paths decide the tri-state three ways. C2 was re-read by hand after the verifier pass.

### User impact

Who is affected: every project with no `included_paths` key and no named scopes that completes a deep-enrichment run. That covers new projects, imported projects and third-party clones. Projects whose owners set a scope are not affected.

What fails:

- `prep_search` loses chunk-level code retrieval and keyword (FTS) hits. Results come only from `knowledge_documents.json` (LLM-written catalogue and epistemic summaries) and the trace graph.
- Code questions return summaries and planning docs instead of cited code, which pushes agents back to grep and Read.
- The dashboard's file tree shows nothing as indexed.
- For Claude Code users, `prep_search` keeps answering, often with high confidence, from summaries, and no response says the code index is empty (M23).

Loud or silent: silent. The pipeline reports success, the log lines are at INFO, and the manifest's `build.mode` is the only durable trace.

Since when, from git history:

- `d7709f68` (2026-04-27, Phase 120) switched post-flight to `compute_index_membership`, with `or None`, which mapped an empty set to "embed everything". Unscoped projects were safe; cleared scopes were not honoured.
- `34ecc9e3` (2026-04-28 22:52, on `fix/empty-scope-preservation-and-reset`) introduced the tri-state contract: `[]` became "embed nothing", and `CodeIndex.build` started writing an empty index for it instead of raising "No documents indexed". It also hardened `_swap_index_dir`. Before this commit an empty filter result failed the build and the previous index survived.
- Merge `57706547` (2026-04-28 23:01) resolved `post_flight.py` to the Phase 120 call without `or None`. Neither parent had that line: `main` carried `sorted(compute_index_membership(project_id)) or None`, and the branch carried `cfg.get("included_paths") if isinstance(cfg, dict) else None`, which was a correct tri-state because a missing key gives `None`. The merge kept the membership helper and dropped both protections. `git blame` attributes `post_flight.py:203-208` to this merge. From here on post-flight passes `[]` for never-scoped projects and the empty-scope writer replaces their index.
- `5822348b` (2026-06-08, "tri-state included_paths + watcher parity (2026-05-17)") fixed the identical confusion in `build.py`. Its comment says the `[]` default "silently neutered prep_search on every freshly-imported project". Post-flight was not changed.

The defect has been live since 2026-04-28, about six and a half months.

### Live evidence

- OCC: `/Volumes/Thunderbolt/AI/OSS/open-claude-code/.sourceprep/manifest.json` was built at 2026-08-26T00:06:57Z, two seconds after the knowledge build, with `build.mode: "empty_scope"`, `files_total: 0`, `count: 0`, `roots: []` and `model: "unknown"`. Its `documents.json` is `[]` (2 bytes) and `embeddings.npy` is 128 bytes. Every OCC search hit in the review came from 241 knowledge documents. Attributing this build to post-flight rests on that timing and on the missing `included_paths` key; the run's pipeline log, which would name the trigger, was not read (Q30 in [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md)).
- Found while writing: across the projects registered on the review machine, 11 of the 17 repos that have an embedded-mode manifest show `build.mode: "empty_scope"`, with `built_at` dates from 2026-04-30 to 2026-11-07, all after the introducing merge. In 6 of the 11 the registry config has no `included_paths` key at all, which is exactly C2's precondition; named scopes live in a separate store and were not checked. In the other 5 the key exists with an empty list, which may be a deliberate clear. One of the three standalone-mode manifests under `~/.local/share/sourceprep/projects/` is also `empty_scope`. The manifests were parsed as JSON and `registry.db` was opened with `mode=ro`.
- SourcePrep's own main-checkout manifest (built 2026-11-01) is not a C2 case: `mode: "incremental"`, `files_total: 2`, `chunks_code: 0`. The ledger's indexing dogfood notes record that near-empty index and leave its cause unverified. Found while writing: the registry config's `included_paths` holds exactly two files, `docs/Phase136_Dogfood-fixes/README.md` and `docs/Phase145_Pipeline-UI-Reliability/README.md`, which accounts for the two indexed files. The registry row was last updated 2026-10-19T04:48:29Z. It is an explicit scope; whether it was set on purpose is not recorded (Q130).

### Reproduction

At unit level, with no daemon and no real data, using the fixtures that `tests/test_pipeline_uses_membership.py` already uses:

```python
def test_post_flight_build_for_unscoped_project_embeds_whole_repo(
    tmp_settings, dummy_project_in_registry, monkeypatch
):
    from prep.services import build_manager as bm_mod
    from prep.services.pipeline.post_flight import PostFlightActions

    # The shared fixture models an explicitly cleared scope
    # ({"included_paths": []}); drop the key to model "never touched".
    object.__setattr__(dummy_project_in_registry, "config", {})
    monkeypatch.setattr(
        "prep.services.project_helpers.get_project_activity_status",
        lambda pid: "active",
    )
    captured = []

    def fake_start(project, roots, include_globs, exclude_globs,
                   max_file_bytes, hard_limit_bytes, *,
                   use_gitignore=False, included_paths=None):
        captured.append(included_paths)
        return True

    monkeypatch.setattr(bm_mod.build_manager, "start_project_build", fake_start)
    PostFlightActions.trigger_code_index_build(dummy_project_in_registry.id)
    assert captured == [None]  # fails today: captured == [[]]
```

Two details of the existing tests explain why none of them saw this. The shared `dummy_project` fixture (`tests/conftest.py:107-121`), and `dummy_project_in_registry` built on it (`:140-141`), give the project `config={"included_paths": []}`, so tests built on them model only an explicitly cleared scope, and the never-touched state is not represented. And `test_trigger_code_index_build_reads_membership` records `list(included_paths or [])`, which maps `None` and `[]` to the same value. A test for this defect has to capture the raw argument.

For an end-to-end check, register a scratch repository with `PREP_DATA_DIR` pointed at a temporary directory, run deep enrichment on it without touching the Scope panel, and read `build.mode` from the project's `manifest.json`. Today it reads `empty_scope`.

### Root cause

Two changes landed on the same night and were merged without reconciling their contracts. Phase 120 introduced a helper that returns a set, which cannot express "never set". The empty-scope work gave `[]` a destructive meaning in `CodeIndex.build`. The merge kept the helper and dropped the `or None` that had protected unscoped projects. The tri-state decision was then made inline in each caller instead of in one function, so the June fix to `build.py` never reached post-flight, and the watcher and scope paths each grew their own variant. The shared test fixture only ever modelled the cleared-scope state.

### Fix design

1. One helper owns the decision. Add to `src/prep/services/project_helpers.py`:

   ```python
   def resolve_included_paths(project_id: str) -> Optional[list[str]]:
       """Tri-state scope for CodeIndex builds.

       None   - scope never set (no included_paths key, no named scopes): embed the repo.
       []     - scope explicitly cleared: embed nothing.
       [...]  - union of the global scope and every named scope's paths.
       """
       proj = require_project(project_id)
       cfg = proj.config if isinstance(proj.config, dict) else {}
       from prep.core.scope_store import scope_store
       if "included_paths" not in cfg and not scope_store.list(project_id):
           return None
       return sorted(compute_index_membership(project_id))
   ```

   Call it from `post_flight.py:208`, from `build.py:48-58` (keeping the request-body override), from `watch.py:112` (which also makes the watcher honour named scopes) and from `scope.py:50`.
2. Decide the deleted-last-scope case. A user who never set a global scope, creates a named scope and later deletes it ends with no key and no named scopes, which the helper reads as "never set" and answers with the full repo. If that should mean "cleared", have the scope endpoints write `included_paths: []` (or a `scope_touched: true` marker) the first time a user creates a named scope. This is a product decision; see Q128 in [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md).
3. Make automatic builds unable to wipe an index. Add `allow_empty_scope: bool = False` to `start_project_build` and `CodeIndex.build`. Only the scope endpoints, which act on an explicit user clear, pass `True`. When an automatic trigger (post-flight, watcher) produces an empty filter result and the current manifest has `files_total > 0`, keep the existing index, log a WARNING and record a `code_index_empty_refused` telemetry event.
4. Say so in answers. When a project's manifest has `build.mode == "empty_scope"`, `prep` and `prep_search` add one line such as "code index empty (scope)" to the response header. This is part of the freshness line in fix-first #14 and M23.
5. Recover existing victims. Once the helper ships, a one-time startup pass finds projects whose manifest says `empty_scope` while `resolve_included_paths` returns `None`, and queues one CodeIndex build each, serially, so the embedder's memory ceiling (Phase 139) is respected. The alternative is a dashboard banner that offers the rebuild. Which of the two ships is Q129.

### Tests to add

- `test_resolve_included_paths_untouched_returns_none`: config `{}` and no named scopes; assert `None`.
- `test_resolve_included_paths_explicit_empty_returns_empty_list`: config `{"included_paths": []}`; assert `[]`.
- `test_resolve_included_paths_named_scope_only`: no key, one named scope with `["docs/"]`; assert `["docs/"]`.
- `test_post_flight_build_for_unscoped_project_embeds_whole_repo`: the reproduction above; assert the captured value is `None`, compared raw.
- `test_watch_trigger_honours_named_scopes`: no key, one named scope; assert the watcher passes that scope's paths, not `None`.
- `test_automatic_build_refuses_to_empty_a_populated_index`: build a mini repo's CodeIndex fully, then run an automatic build with `[]` and `allow_empty_scope=False`; assert the manifest still reports `files_total > 0` and a WARNING was logged.
- Add a `never_scoped_project` fixture to `tests/conftest.py` (config `{}`) next to `dummy_project`, so both states are available to every test.

### Acceptance criteria

- Deep enrichment on a freshly registered project with no scope yields a CodeIndex manifest whose `build.mode` is `full` or `incremental`, with `files_total > 0`.
- An explicit clear through the Scope panel still yields `empty_scope`.
- `build.py`, post-flight, the watcher and the scope path all obtain the tri-state from `resolve_included_paths`. Outside that helper, `compute_index_membership` is called only by the before-and-after membership diff in `src/prep/api/routers/scopes.py:248-306`, which does not start builds.
- After the recovery pass on the review machine, the six never-scoped projects have non-empty CodeIndexes. OCC's CodeIndex will still hold no `.mjs` code after that, because the include globs in OCC's registry config (`**/*.md`, `**/*.py`, `**/*.ts`, `**/*.tsx`, `**/*.js`, `**/*.json`) match no `.mjs` file, and OCC's code is `.mjs`. Those six globs are the dashboard's own hard-coded default (`src/prep/dashboard/src/hooks/useProjectManager.ts:61-62`), as M19 in [08_DEFECTS_MEDIUM_LOW.md](08_DEFECTS_MEDIUM_LOW.md) and task 2.6 in [10_IMPLEMENTATION_PLAN.md](10_IMPLEMENTATION_PLAN.md) describe. The August manifest recorded a longer list, the backend default (`_DEFAULT_UI_CONFIG` in `src/prep/services/config_manager.py:37`, with `**/*.mjs` and `**/*.cjs` at `:66-67`), which `POST /projects` copies into new projects (`crud.py:107-109`); post-flight reads the registry config, not the manifest. M19 covers the recommendation and structural-parse side of the same gap.
- `prep_search` against a project whose index is empty says so in its response header.

### Related defects

- M23 (no freshness or emptiness signal in MCP responses) is why C2 stayed invisible to agents.
- M19 (`.mjs`, `.cjs`, `.mts`, `.cts` unsupported) compounds C2 for JavaScript repos such as OCC.
- 5.4.2 in [09_OPPORTUNITIES.md](09_OPPORTUNITIES.md) (version stamps that mark indexes stale) and [11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md) (the OCC index review).
- The dogfood note on SourcePrep's own two-file CodeIndex (ledger: indexing dogfood notes) is a separate observation, explained by the explicit two-file scope described under "Live evidence". The same scope explains the review's docs-over-code search results: the `prep_observe` record `5a9d139d39b8` first gave a ranking cause, and `b60d07cccd90` (2026-11-17) corrects it to this scope ([11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md)).

### Risks of the fix

- Unscoped projects start embedding the whole repo after every deep-enrichment run. For large repos that means longer post-flight builds, more embedder memory (see the Phase 139 notes on RSS) and more disk. Incremental builds reuse file hashes, so the cost falls after the first build.
- Users who were relying on the accidental empty index, for example to keep search to LLM summaries, see different results. The explicit clear in the Scope panel remains the supported way to get that.
- The recovery pass triggers several re-embeddings at daemon start. It has to run serially and respect the embedder's idle-release and RSS ceiling.
- The deleted-last-scope decision in fix 2 changes behaviour for users who have used named scopes, in whichever direction it goes.

## C3. The daemon is open to DNS rebinding and to cross-site simple requests

### Summary

The daemon is a FastAPI app on `127.0.0.1:8400`. By default it authenticates nothing, and it never checks the `Host` header. Through DNS rebinding, a web page the user opens becomes same-origin with the daemon and can read every response: saved LLM API keys, project paths, source files, and a full MCP session. It can also rewrite the config and destroy indexes. Without rebinding, cross-site "simple" requests such as body-less POSTs still execute, although the page cannot read their responses, and a page served from any localhost port gets full read access because CORS admits every local port. Plaintext keys in world-readable files, a Gemini key in URL query strings and an LLM proxy that fetches caller-chosen URLs widen the damage. Severity critical (ledger: daemon-security/S1). The verifier noted the rating could be read as high if rebinding is judged to need too much attacker effort; SUMMARY kept it critical. Fix-first #3.

### Mechanism: the middleware stack

The app has two middlewares and no Host check.

1. `CORSMiddleware` (`src/prep/server.py:213-233`). By default it sets `allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"`, `allow_origins=["tauri://localhost", "https://tauri.localhost"]`, `allow_credentials=True`, and all methods and headers. `PREP_CORS_ALLOW_ALL=1` switches it to `"*"` without credentials. CORS only decides whether a browser lets a cross-origin page read a response, and whether a preflighted request may proceed. It does not stop simple requests from executing, and it plays no part in same-origin requests.
2. `verify_ipc_token` (`server.py:235-252`). It exempts `/health` and `/events`, then reads `PREP_DAEMON_TOKEN` from the environment on every request. When the variable is unset it lets everything through. When it is set it requires `Authorization: Bearer <token>`, compared with `hmac.compare_digest`.
3. No Host validation exists anywhere. A grep for `TrustedHost` and `add_middleware` in `src/prep` finds only the two middlewares above and the Origin middleware of the standalone MCP HTTP transport (`src/prep/mcp/transport.py:160`).

The daemon binds `127.0.0.1` (`src/prep/cli.py:223` default, `uvicorn.run` at 240). Other machines cannot reach it. Local processes and the user's own browser can, and the browser is the one client that runs code from arbitrary websites.

### Which launch paths set the token

| Launch path | Code | Sets `PREP_DAEMON_TOKEN` | Notes |
|---|---|---|---|
| `prep serve` | `src/prep/cli.py:221-240` | No | Calls `configure()` and `mount_dashboard()`, then `uvicorn.run` on 127.0.0.1:8400 |
| LaunchAgent | `scripts/install_launchagent.sh:96-110`, `scripts/launchagent_bootstrap.sh:65` | No | The plist sets only `PREP_PROJECT_ROOT`, `PREP_DAEMON_PORT`, `PREP_PYTHON_BIN` and `PREP_AGENT_LOG_DIR`, then execs `python -m prep.cli serve`. `RunAtLoad` and `KeepAlive` are true. The always-on default for this developer setup since 2026-11-14 |
| `scripts/dev.sh` watchdog | `scripts/daemon_watchdog.sh:80` | No | Execs `prep.cli serve` |
| Tauri desktop app | `src/prep/dashboard/src-tauri/src/main.rs:58-63`, `93-112` | Only for a sidecar it spawns | Generates a new UUID token on every launch. If a healthy daemon already answers on 8400, Tauri attaches to it and never starts its sidecar (93-101). Its health probe sends the bearer token to `/health`, which is exempt, so a token-less daemon passes. The webview then sends a token the daemon ignores |
| `python -m prep.server` | `server.py:1345` onwards | No | Same app, same defaults |

`src/prep/core/security_health.py:250-266` (check 8) rates "no token, bound to localhost" as `warn`, not `fail`.

Live evidence, found while writing: on the review machine the launchagent's daemon listens on `127.0.0.1:8400`, and its process environment (read with `ps eww`, presence only) has the four plist variables and no `PREP_DAEMON_TOKEN`. A request to `/health` with the header `Host: attacker.example:8400` returned 200. `GET /global/config` with the same foreign Host returned `success: true` and two saved LLM endpoints, one of them carrying a non-empty `api_key` (presence printed, value not). A second check while this record was reviewed gave the same result for the environment (four `PREP_` names, no token) and for the `/health` probe (200).

### Attack preconditions

There are three ways in, with different reach.

DNS rebinding gives full read and write:

1. A daemon runs without a token. That is every launch path above except a sidecar the Tauri app starts itself.
2. The user opens a page at, say, `http://rebind.attacker.example:8400/`. The attacker controls DNS for that name and serves it with a short TTL. The page must use the daemon's port, and 8400 is the documented default.
3. The page's script waits for the browser to re-resolve the name. The attacker's DNS now answers `127.0.0.1`, or the attacker takes the original server down so the browser falls back to a second A record that points at `127.0.0.1`.
4. `fetch("/global/config")` from the page now goes to `127.0.0.1:8400`. The browser treats it as same-origin, so no CORS check applies and the response is readable. The only trace of the attack in the request is `Host: rebind.attacker.example:8400`, which the daemon ignores.
5. Under the Fetch spec a same-origin GET carries no `Origin` header, so the daemon's `/mcp/sse` check, `_origin_allowed(None)` (`src/prep/api/routers/mcp_sse.py:83-91`), returns `True`. The verifier inferred this from the spec and did not test it in a browser (ledger: mcp-protocol/new-1). POSTs carry `Origin: http://rebind.attacker.example:8400`, which no daemon route checks.

Some protections exist outside SourcePrep. The verifier notes that Chrome's local-network-access permission prompts reduce the risk in Chrome, while Safari and Firefox are still exposed (ledger: daemon-security/S1; not re-verified here). Some DNS resolvers also refuse to return private addresses for public names. SourcePrep cannot rely on either.

Cross-site simple requests run with no rebinding, for side effects only. A page on any origin can send a GET, or a POST with no body or a `text/plain` body, without a preflight. It cannot read the response. FastAPI routes whose body parameter is absent or optional execute such requests. Routes with a required Pydantic body reject them, because FastAPI parses a JSON body only when `Content-Type` is `application/json`, and that content type forces a preflight (ledger evidence: `fastapi/routing.py:415-417` in the venv). PUT, PATCH and DELETE always preflight. FastAPI 0.135.1 in the venv defaults `strict_content_type` to true, so a body sent with no `Content-Type` is not parsed as JSON either. The body-less or optional-body POSTs include `/projects/{id}/pipeline/rebuild` (`src/prep/api/routers/pipeline.py:720-721`), `/projects/{id}/build` (`src/prep/api/routers/projects/build.py:22`), and, under `/projects/{id}/pipeline/`, `fast` (451), `deep` (531), `finalize` (611), `stages/{stage_id}/run` (638), `all` (701), `rebuild/stop` (1806) and `force-reset` (2003), plus `/projects/{id}/archive` (`crud.py:670`). `cancel` (1749) and `pause` (1879) take a required JSON body (`CancelRequest`, `PauseRequest`), so they are reachable only through rebinding or a localhost-origin page. The attacker needs a project id. Ids are `uuid4` values (`src/prep/core/project_registry.py:225`) that a cross-site page cannot read from `GET /projects`. They leak wherever `.sourceprep/project.json` gets committed: embedded mode is designed to be git-trackable, and the review found an untracked, unignored `.sourceprep/` in a third-party clone (ledger: completeness/N3).

Pages served from any localhost port get CORS read access. The ledger records that the CORS regex accepts `http(s)://localhost` and `127.0.0.1` on any port with credentials. Its use as a separate vector is an inference made while writing: a page served by any local web server, such as a dev server, a docs preview or a notebook, can read every GET response and passes preflight for writes. The precondition is attacker-controlled script running in such a page, for example a malicious repository's dev server or a preview that renders untrusted HTML.

### Exposed endpoints

"R" is reachable through rebinding, "L" from a page on any localhost port, "X" by a cross-site simple request when the project id is known.

| Method and path | Code | What an attacker gets or does | Reach |
|---|---|---|---|
| `GET /global/config` | `src/prep/api/routers/system.py:361-364` | The raw UI config, including `llm_config.saved_endpoints[].api_key`, endpoint URLs and models | R, L |
| `GET /settings`, `GET /settings/{key}` | `src/prep/api/routers/settings.py:68-72`, `807` | The global settings namespace. `save_ui_config` mirrors the UI config into it (`config_manager.py:487-494`, `settings_store.import_from_dict`), so the same keys | R, L |
| `PUT /global/config` | `system.py:465-547` | `deep_merge` of any JSON into the UI config: repoint saved endpoint URLs, swap models. The response returns the full merged config, keys included | R, L |
| `GET /projects` | `src/prep/api/routers/projects/crud.py:40` | Ids, names and absolute paths of every registered project | R, L |
| `GET /projects/{id}/file?path=` | `src/prep/api/routers/projects/files.py:27-145` | The content of any file under the project root that matches the include globs and no exclude glob, up to `max_file_bytes`. `..` and symlink escapes are blocked (`resolve()` plus `relative_to`, 84-104). `.gitignore` is not consulted | R, L |
| `PUT /projects/{id}` | `crud.py:297` | Accepts a `config` dict, including `include_globs`, `exclude_globs` and `max_file_bytes`. With the file endpoint this reads any file under any registered root, including a repo's gitignored `.env` | R, L |
| `POST /projects` | `crud.py:52-76` | Registers any existing directory, `~/.ssh` for example. With the two rows above this reads any file the user can read. Limited by `projects_max` (Free tier: 3 active projects, `src/prep/core/feature_gate.py:44-50`) | R, L |
| `POST /projects/{id}/pipeline/rebuild` and the other body-less pipeline POSTs | `pipeline.py:720-721` and the routes listed above | A full rebuild costs CPU, embedder memory and cloud LLM spend on the user's keys. After a `PUT /global/config` that repoints an endpoint, the rebuild sends source code and that endpoint's bearer key to the attacker | R, L, X |
| `DELETE /projects/{id}/index/destroy` | `src/prep/api/routers/trace_routes/enrichment.py:1376` | Deletes all project index data, including recovery artefacts (checkpoints, golden snapshots, backups). Sibling routes: `/code-index/destroy` (1227), `/atlas/destroy` (887), `/group-reasoning/destroy` (908), `/deep-enrichment/destroy` (926), `/enrichment/full-reset` (1188), `/finalize/full-reset` (1208) | R, L |
| `DELETE /projects/{id}` | `crud.py:639-660` | Unregisters the project. The Free tier forces `purge=True`, which deletes the index directory (guarded to the project root or the data dir, `project_registry.py:371-389`) | R, L |
| `GET /mcp/sse`, then `POST /mcp/message?sessionId=` | `mcp_sse.py:94-150`, `154-180` | A full MCP session on a daemon-hosted `MCPServer`: `prep`, `prep_search` code context, `prep_impact`, writes through `prep_observe` and `prep_concepts`, and `resources/read`, which also bypasses the Serve-over-MCP gate (M3). `/mcp/message` parses the body with `request.json()` whatever the `Content-Type`, and has no Origin check. The session id appears only on the SSE stream. `_origin_allowed` compares the hostname only, so an Origin of `http://localhost:<any port>` passes | R, L |
| `POST /api/llm/proxy/models`, `/cloud-models`, `/test`, `/test-model` | `src/prep/api/routers/llm.py:1251`, `1440`, `1514`, `1602` | Daemon-side GET to a caller-chosen URL; see the SSRF section | R, L |
| `GET /events` | `system.py:157` | Token-exempt SSE stream of daemon logs and progress | R, L |
| `GET /health` | `system.py:74` | Status, version and code freshness. Exempt by design | Anyone |

### Keys at rest and in transit

- `save_ui_config` (`src/prep/services/config_manager.py:476-499`) writes the config twice: into the SQLite settings store and as JSON through `Path.write_text` (497-499). Neither copy is encrypted, kept in a keychain or given restrictive permissions. `data_dir()` creates its directory with default permissions (`src/prep/core/paths.py:52-55`). (ledger: daemon-security/S3, daemon-security/new-2)
- On the review machine `~/.local/share/sourceprep` is `drwxr-xr-x`, and `ui_config.json`, `prep_settings.db`, `registry.db` and `audit_log.db` (with the `-wal` and `-shm` files of the last two) are `-rw-r--r--`. The audit log holds the query text of every MCP tool call. `ui_config.json` holds two saved endpoints, one with a non-empty `api_key` (presence only). Any local account can read them.
- The Gemini branch sends the key as `?key=` in `src/prep/core/llm_client.py:1257` (generation, followed by `raise_for_status` at 1259) and `:1460` (health check), and in `llm.py:1339`, `:1536` and `:1717` (the proxy routes). The ledger cites 1255-1256 for the first; the parameter line is 1257. `requests`' `HTTPError` message includes the full URL, so a Gemini error carries the key, and `augmenter.py`, `cluster.py:1322` and `atlas/generator.py:268` log formatted exceptions. The proxy routes return `str(e)` to the caller. No logging filter scrubs keys.
- No `requests` call in `src/prep` sets `allow_redirects=False`. requests' `rebuild_auth` (ledger checked 2.32.3; the main checkout's venv has 2.33.1, same code) strips only `Authorization` on a redirect to another host, so Anthropic's `x-api-key` and Azure's `api-key` headers would follow such a redirect. This is unlikely, because the configured provider itself would have to redirect (ledger: daemon-security/S3).

### The LLM proxy as an SSRF primitive

The ledger (daemon-security/new-3, low) says these routes fetch any URL the caller supplies. Read again while writing, the picture is slightly different but the conclusion holds. There is a guard, `is_safe_url` (`llm.py:162-198`), and all four proxy routes call it, but it does not stop the attack:

- `provider` comes from the caller, and `LLMProxyRequest` defaults it to `"ollama"` (`llm.py:236-240`). For `"ollama"` and `"lm-studio"`, `is_safe_url` accepts any http or https URL except the literal hostnames `169.254.169.254` and `metadata.google.internal` (177-183). Private ranges, loopback services on any port and other spellings of the metadata address all pass.
- For other providers it resolves the name and rejects private, loopback, link-local and reserved answers, except loopback on ports 11434, 1234 and 1235 (`_ALLOWED_LOCAL_PORTS`, line 51). A DNS failure counts as safe (194-195). `requests` resolves the name again when it connects, so a rebinding name can pass the check and then reach an internal address.
- `requests` follows redirects by default and nothing re-checks the target.
- The routes append a fixed suffix (`/api/tags`, `/v1/models`, `/models` or `/v1beta/models`), but a `?` in the supplied URL turns the suffix into a query string, so the path is effectively the caller's choice.
- `/proxy/test` returns `HTTP <status>:` plus the first 100 characters of the body for any non-200 response, or `str(e)`. `/proxy/models` raises `CONNECTION_FAILED` with `str(e)`. That is enough to probe internal hosts and read short bodies.
- `/api/llm/model-status` and `/llm/test` call no guard at all. They were not otherwise examined.

These routes take a required JSON body, so a cross-site page cannot reach them without a preflight. Rebinding or a localhost-origin page can.

### A related exposure in the developer setup, found while writing

`scripts/dev.sh:158` starts the dashboard's Vite dev server with `--host`, and `src/prep/dashboard/vite.config.ts:19` sets `host: '0.0.0.0'` on port 5274 (`vite.config.ts:21`, `dev.sh:49`; `CLAUDE.md` says 5174 at lines 71, 78, 136 and 266, and which port is canonical is Q138). The dev server proxies `/api`, `/projects`, `/global`, `/settings`, `/mcp`, `/pipeline`, `/events` and other prefixes to `http://127.0.0.1:8400` with `changeOrigin: true` (`vite.config.ts:26-160`), which rewrites `Host` to `127.0.0.1:8400`. While `dev.sh` runs, any machine on the same network can therefore read the daemon's API through `http://<lan-ip>:5274`, and a Host allowlist on the daemon would not see the difference. Vite's own host check (`server.allowedHosts`, present in the installed Vite 4.5.14) admits IP-address hosts, so it does not block this. Only developers running `dev.sh` are affected, not shipped builds. Not tested (Q122 in [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md)).

### How it was found and verified

The daemon-security verifier confirmed the core claim, rated it critical and enumerated the endpoints (ledger: daemon-security/S1). The mcp-protocol verifier reached the same conclusion from the MCP side, rating it medium on its own (ledger: mcp-protocol/new-1), and separately confirmed the prefix-based Origin check in the standalone HTTP transport (ledger: mcp-protocol/P4). Plaintext keys, the Gemini query string and the redirect behaviour are in daemon-security/S3 (partially confirmed, details corrected). The file modes are daemon-security/new-2 and the proxy is daemon-security/new-3. C3 was re-read by hand after the verifier pass. The foreign-Host probe, the token-free process environment, the proxy guard's bypass, the localhost-port vector and the Vite proxy were added while writing.

### Prior work: Phase 146

The Phase 146 security audit covered the same boundary on 2026-06-22 (`docs/Phase146_SecurityAudit/PHASE1_AUTH_BOUNDARY.md`, a single-reviewer, code-level pass whose refute panel was never run). Its C-1, "Daemon HTTP auth off by default", was reframed there to a medium footgun. The reasoning was that the packaged desktop app sets a token, that no shipped path binds anything other than loopback, and that the real gap was the missing guard against a manual `--host 0.0.0.0`. Its recommendation was to refuse to start, or generate a token, on a non-loopback bind without one, and to consider a default-on token for `serve`.

This review rates the same root cause critical for four reasons that the Phase 146 pass did not have in view:

1. Phase 146 noted that DNS rebinding could drive state-changing POSTs and said the browser cannot read the responses. That holds for a cross-site page, but after a successful rebind the page is same-origin with the daemon, so it reads every response. The daemon's lack of Host validation, which Phase 146 did not examine, is what makes that possible.
2. Phase 146 did not trace the GET routes. `GET /global/config` and `GET /settings` return saved LLM API keys, and `PUT /global/config` plus a rebuild sends source code and a key to a URL the attacker chooses.
3. The launchagent (2026-11-14) made a token-less `prep serve` the always-on default for this developer setup, after Phase 146 ran.
4. The desktop app's token protects only a sidecar it starts itself. When another daemon already answers on 8400, Tauri attaches to it and the token is ignored (see the launch-path table above). Phase 146 counted the desktop path as authenticated.

Phase 146 also counted `security_health` check 8 as a mitigation, because it fails for a non-loopback bind without a token. Read again while writing, the check cannot see the real bind. `_check_daemon_auth` takes the host from the `PREP_HOST` environment variable, defaulting to `127.0.0.1` (`src/prep/core/security_health.py:252-269`), and nothing in `src/prep` sets `PREP_HOST`. `prep serve --host 0.0.0.0` therefore reports `warn`, the same as a loopback bind, and the guard Phase 146 relied on for its footgun case never fires. The fix should read the bound address from the server config instead.

Other Phase 146 items overlap with this fix and should close with it rather than separately:

- C-3, the `is_safe_url` bypasses in the LLM proxy, is still listed as "to verify" in Phase 146's Phase 3. The SSRF section above verifies it; layer 6 is its fix.
- C-5 (the standalone MCP HTTP transport checks only `Origin` and has no token, `src/prep/mcp/transport.py:121-168`) and F1-NEW-1, also logged as P2-SEC-3 (its `is_local` Origin check is a prefix match, `transport.py:136`). F1-NEW-1 is L8 in [08_DEFECTS_MEDIUM_LOW.md](08_DEFECTS_MEDIUM_LOW.md), whose prefix test layer 2 replaces with an exact origin list. C-5 closes with layer 7 applied to that transport's `run_http` as well as to the daemon, as layer 7 below specifies, or when task 8.6 in [10_IMPLEMENTATION_PLAN.md](10_IMPLEMENTATION_PLAN.md) removes that server; layers 1 and 2 add the Host check and the exact Origin list there in the meantime. Phase 146 rated both medium, conditional on the opt-in `--transport http`.
- P2-SEC-1, the license file written without mode 0600, is the same class of fix as layer 4. `write_private_text` should cover `~/.sourceprep/license.json` too.
- P2-SEC-2, `POST /license/dev-override` with no server-side gate, is another write route on the same daemon. It takes a required JSON body (`DevTierOverrideRequest`, `src/prep/api/routers/license.py:502-503`), so a cross-site page cannot reach it without a preflight, but rebinding or a localhost-port page can. Layers 1, 2 and 7 cover it; the dev-mode gate Phase 146 recommends is still needed on its own.

Phase 146's `STATUS.md` should point at this record once the fix lands, so the two audits do not track the same defect twice.

### User impact

Who is affected: anyone running the daemon through `prep serve`, the launchagent, `dev.sh` or `python -m prep.server`, and Tauri users whenever another daemon was already running when the app started. In practice that is every install except a Tauri app that launched its own sidecar.

What can fail, if a page attacks:

- Theft of saved LLM API keys: OpenAI-compatible, Anthropic, Azure and Gemini.
- Reading any file the user can read, through project registration plus glob changes, or simply the gitignored secrets inside already-registered repositories.
- Exfiltration of a repository's source to an attacker-controlled URL through a repointed LLM endpoint and a rebuild.
- Destruction of indexes and recovery artefacts.
- A full MCP session. For Claude Code users this means the attacker can query the same code context their agent sees, and can write observations and concepts that later flow into the agent's `prep` context as trusted project knowledge.
- Probing of internal-network HTTP services through the proxy.
- Cloud LLM spend triggered by cross-site rebuild requests.

Loud or silent: silent. Nothing records the `Host` or `Origin` of a request, and an attack leaves only ordinary access-log lines.

Since when:

- The token middleware has been opt-in since `448dd676` (2026-02-21).
- Daemon-hosted MCP over SSE arrived with `aba99fad` (2026-09-10) and put a full MCP session on the same port.
- The launchagent arrived with `26288502` and `63ab6097` (2026-11-14) and made a token-less daemon the always-on default for this developer setup.

### Reproduction

Use a throwaway daemon with its own data directory, never the real one, on a spare port. Start it from an empty working directory, because the daemon migrates a legacy `./prep_data/` it finds in its working directory on first start:

```bash
cd "$(mktemp -d)"
export PREP_DATA_DIR="$(mktemp -d)"
prep serve --port 18400 &

# 1. No Host validation: a foreign Host is served.
curl -s -o /dev/null -w '%{http_code}\n' \
  -H 'Host: rebind.attacker.example:18400' http://127.0.0.1:18400/health      # 200 today

# 2. Seed a fake key, then read it back under the foreign Host.
curl -s -X PUT -H 'Content-Type: application/json' \
  -d '{"llm_config":{"saved_endpoints":[{"id":"fake","name":"fake","provider":"openai-compatible","url":"https://example.invalid/v1","api_key":"sk-fake-not-a-real-key"}]}}' \
  http://127.0.0.1:18400/global/config >/dev/null
curl -s -H 'Host: rebind.attacker.example:18400' http://127.0.0.1:18400/global/config \
  | grep -o 'sk-fake-not-a-real-key'                                              # printed today

# 3. Cross-site POSTs carry an Origin that nothing checks.
curl -s -o /dev/null -w '%{http_code}\n' -X POST \
  -H 'Origin: https://evil.example' http://127.0.0.1:18400/projects/does-not-exist/pipeline/rebuild
# 404 PROJECT_NOT_FOUND today: the request reached the handler instead of being refused

# 4. File modes.
ls -l "$PREP_DATA_DIR"                                                            # -rw-r--r-- today

kill %1
```

Step 3 uses a non-existent project id on purpose, so it starts nothing. For a browser-level rebinding demonstration, use a published rebinding toolkit against the throwaway daemon only. The daemon-side facts above do not need one.

### Root cause

The daemon was built on the assumption that binding to `127.0.0.1` confines it to the user. Loopback binding stops other machines, not the user's browser, which is the one local client that runs untrusted code and can reach loopback. Authentication was added as an opt-in environment variable tied to the Tauri launcher, so every other launch path, including the launchagent that is now the default, runs without it, and the health check treats that as a warning. CORS was configured as if it were access control. Secrets are served by the same generic config endpoints the dashboard uses for theme and layout, and stored in files with default permissions.

### Fix design

Seven layers, ordered by when they can ship.

Layer 1, a Host allowlist. Add a small ASGI middleware, for example `LoopbackHostMiddleware` in a new `src/prep/api/security.py`:

```python
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})

def host_is_allowed(host_header: str, allowed: frozenset[str]) -> bool:
    """Parse 'name:port' and '[v6]:port', lowercase, reject trailing dots."""
```

It rejects any request whose `Host` is not in the set, with 421 or 403, for both http and websocket scopes. Extra hosts come from `PREP_ALLOWED_HOSTS`, for deliberate non-loopback binds, which must then also require the token from layer 7. Add it last in `server.py`, so that it is the outermost middleware, and also in `run_http` for the standalone transport. Starlette's `TrustedHostMiddleware` (0.52.1 in the venv) splits the header on the first `:` (`starlette/middleware/trustedhost.py:40`), so it misreads `[::1]:8400`. Either use the parser above or accept that IPv6 loopback is not needed, since the daemon binds IPv4 only. `tauri.localhost`, which SUMMARY lists, is an Origin rather than a Host; listing it is harmless and unnecessary.

Layer 2, an Origin policy and a narrower CORS. Replace the any-port regex with an explicit list: `http://127.0.0.1:<port>`, `http://localhost:<port>`, `tauri://localhost`, `https://tauri.localhost`, plus development origins from `PREP_DEV_ORIGINS`, which `dev.sh` sets to the Vite origin. Add an `OriginGuardMiddleware` that rejects POST, PUT, PATCH and DELETE when an `Origin` header is present and not on the list, including the value `null`. Requests without `Origin` pass; httpx, requests, Node's fetch in the VS Code extension and mcp-remote do not send one. Change `mcp_sse._origin_allowed` to compare the full origin against the same list, stop accepting `null`, and apply it to `POST /mcp/message`. Replace the prefix test in `transport.py:136` with the same exact list (L8).

Layer 3, no secrets in GET responses. Add `redact_secrets(cfg: dict) -> dict` to `config_manager.py`. It deep-copies the config, replaces any value under `api_key`, `token`, `secret`, `webhook_secret` or `password` with `None`, and adds `<name>_set: bool` and the last four characters. Apply it to `GET /global/config`, the `PUT /global/config` response, `GET /settings` and `GET /settings/{key}`. `deep_merge` (`config_manager.py:378-385`) replaces lists wholesale, so a dashboard that echoes back a redacted `saved_endpoints` list would wipe every key. Add `merge_preserving_secrets(current, incoming)`, which matches endpoints by `id` and keeps the stored key when the incoming one is `None`, absent or a sentinel. Let the proxy routes take an `endpoint_id` and look up the stored key server-side. Keep `api_key` in the request body only for testing a key that has not been saved yet.

Layer 4, files at rest. Add `write_private_text(path: Path, text: str) -> None`, which writes a temporary file opened with `os.open(..., O_WRONLY | O_CREAT | O_TRUNC, 0o600)` and then `os.replace`s it, and use it in `save_ui_config`. Have `data_dir()` create its directory with mode `0o700`. Chmod `prep_settings.db` and its `-wal` and `-shm` files, `registry.db` and `audit_log.db` to `0o600` after SQLite opens them. Run a one-time, idempotent startup pass that tightens existing files and logs what it changed. Moving keys into the OS keychain is the longer-term option.

Layer 5, key hygiene in transit, which also fixes M27. Send the Gemini key in the `x-goog-api-key` header at the five call sites listed above. Install a key-scrubbing `logging.Filter` (patterns `key=...`, `AIza...`, `sk-...`, `sk-ant-...` and `Bearer ...`) on every handler that can receive `prep.*` records, not on the root logger itself. Python consults a logger's own filters only for records logged through that logger, so records from module loggers such as `prep.core.augmenter` reach the root's handlers without passing the root's filters. Found while writing, those handlers are the root stream handler from `logging.basicConfig` (`server.py:38`), the `BroadcastLogHandler` that feeds `/events` (`server.py:54-64`) and, during each pipeline run, a DEBUG `FileHandler` that `PipelineFileLogger.start_run` attaches to the `prep` logger (`src/prep/services/pipeline_logger.py:83-94`). That file is `<index_dir>/logs/pipeline_<ts>.log`, which in embedded mode sits inside the repository (M26). Alternatively, scrub once in a `logging.setLogRecordFactory` hook, which also covers handlers added later. Either way, scrub the formatted exception text too, because the swarm wrapper logs with `exc_info=True` (`swarm_orchestrator.py:446-448`) and an `HTTPError` traceback carries the full URL. Scrub `str(e)` before returning it to an API caller. Set `allow_redirects=False` on calls that carry keys, or re-check the host on every hop. [10_IMPLEMENTATION_PLAN.md](10_IMPLEMENTATION_PLAN.md) schedules this as task 1.6.

Layer 6, proxy hardening. Add one helper, `safe_fetch(url: str, *, provider: str, headers: dict[str, str], timeout: float) -> requests.Response`, and route all six LLM test and proxy endpoints through it. It requires an explicit `provider`, so the `"ollama"` default goes. It resolves the host once and rejects any address that is private, loopback, link-local, reserved, multicast or unspecified, after unwrapping IPv4-mapped and NAT64 forms. The one exception is a local provider (`ollama`, `lm-studio`) on a loopback address and an allowed port. It connects to the vetted address with the original `Host` header, does not follow redirects, and returns parsed model lists and status codes, never raw body text. Users who run Ollama on another machine on their network, such as a GPU box, add that host to an explicit allowlist in the UI config.

Layer 7, a default per-install token. Add `src/prep/core/daemon_auth.py`:

```python
def token_path() -> Path: ...                  # data_dir() / "daemon_token"
def load_or_create_token() -> str: ...         # secrets.token_urlsafe(32); O_CREAT|O_EXCL, 0o600
def expected_token() -> Optional[str]: ...     # PREP_DAEMON_TOKEN wins, else the file; None only if auth is off
def auth_mode() -> Literal["off", "warn", "enforce"]: ...   # PREP_DAEMON_AUTH
```

The daemon creates the token at first start, whatever launched it, so the launchagent needs no change. `verify_ipc_token` accepts either `Authorization: Bearer <token>` or a session cookie (`prep_session`, `HttpOnly`, `SameSite=Strict`, `Path=/`) for browser clients. The daemon sets that cookie when it serves the built dashboard under `/ui` (`mount_dashboard`, `server.py:1335-1342`) to a request with an allowed Host. `/health` stays exempt. `/events` stops being exempt (today `server.py:239` exempts it even when a token is set, and it carries every INFO-or-higher log line, M27) and accepts the cookie, because `EventSource` cannot set headers. In `warn` mode the daemon serves unauthenticated requests but records each distinct client (User-Agent and path) once in the audit log, which shows which clients still need updating before `enforce` becomes the default. `security_health` check 8 passes only when a token is enforced. The standalone MCP HTTP transport (`prep mcp --transport http`, `run_http` at `src/prep/mcp/transport.py:143`, port 8401 by default) is a separate app with no token check at all (Phase 146's C-5); give it the same bearer check against `expected_token()`, so that its clients send the header too, unless task 8.6 in [10_IMPLEMENTATION_PLAN.md](10_IMPLEMENTATION_PLAN.md) has removed that server first.

Ship layers 1, 2, 4 and 5 first. They need no client changes beyond adding the dev origin. Layer 3 follows with the dashboard change it requires, and layer 6 alongside it. Layer 7 ships last: `warn` for one release, then `enforce`. SUMMARY §5.1d, Streamable HTTP on the daemon, waits for layers 1, 2 and 7, because it widens the daemon's HTTP surface.

### Compatibility impact

| Client | How it reaches the daemon | Host it sends | Origin it sends | Token support today | Change needed |
|---|---|---|---|---|---|
| Built dashboard under `/ui` | Same origin, `http://127.0.0.1:8400` | `127.0.0.1:8400` | Its own origin, on writes | None: `src/prep/dashboard/src/main.tsx:8-26` sets a token only under Tauri | Layer 3: show "key set", send `null` for unchanged keys, pass `endpoint_id` to the proxy routes. Layer 7: rely on the cookie set with `/ui` |
| Dashboard dev server (Vite) | Proxy with `changeOrigin` | Rewritten to `127.0.0.1:8400` | `http://localhost:5274` | None | Layer 2: add the dev origin. Layer 7: forward the cookie, or have `vite.config.ts` read the token file and inject the header. Bind Vite to 127.0.0.1 by default (drop `--host` in `dev.sh` and `host: '0.0.0.0'`) |
| Tauri app | Webview to `http://127.0.0.1:8400` (`main.rs:41-47`) | `127.0.0.1:8400` | `tauri://localhost` or `https://tauri.localhost` | Per-launch UUID from `get_daemon_config`, ignored when Tauri attaches to a token-less daemon | Read the per-install token file instead of generating a UUID (`main.rs:58`), still pass it to the sidecar's environment. Stop logging the token to the console (`main.tsx:17`) |
| VS Code extension | `fetch` to the configured port (`packages/vscode/src/client.ts:184-218`) | `127.0.0.1` or `localhost` | None | None | Read the token file and send `Authorization` |
| stdio MCP server (`prep mcp`) | httpx to `daemon_url` | `127.0.0.1:8400` | None | Environment variable only (`src/prep/mcp/server.py:499-503`) | Fall back to `token_path()` when the variable is unset |
| mcp-remote (Desktop and Code tab) | `GET /mcp/sse`, `POST /mcp/message` | `127.0.0.1:8400` | None | None | Either generated configs add an `Authorization` header through mcp-remote's `--header` option, or the MCP routes stay token-exempt and rely on layers 1 and 2. Open question, Q117 in [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md). The README of the mcp-remote copy cached on the review machine (0.15.2, under `~/.npm/_npx/`) documents `--header` and `--header-file`; the review machine's Desktop config runs an unpinned `npx mcp-remote`, and sending a header through it was not tested |
| LaunchAgent | Runs `prep.cli serve` | Not a client | Not a client | Never sets a token | None, because the daemon creates its own token |
| Pre-edit hook, CLI subcommands, Paperclip plugin worker | urllib, requests, fetch | `127.0.0.1` | None | None | Read the token file. The hook should also stop taking its daemon URL from the repository (L21; ledger: daemon-security/S4) |
| Test suite | Starlette `TestClient` | `testserver` | None | Not applicable | 61 test files build a `TestClient` without `base_url`, so they send `Host: testserver`. Add a conftest fixture that allows `testserver` under test, or give a shared client `base_url="http://127.0.0.1:8400"` |

### Tests to add

- `test_foreign_host_is_rejected`: a `TestClient` with `base_url="http://127.0.0.1:8400"`; `GET /health` with `Host: attacker.example:8400` returns 421 or 403, while `localhost:8400` and `127.0.0.1:8400` return 200.
- `test_host_parser_cases`: `host_is_allowed` is true for `127.0.0.1:8400`, `localhost`, `[::1]:8400`, and false for `localhost.`, `127.0.0.1.nip.io`, `localhost.evil.com` and the empty string.
- `test_cross_site_write_is_rejected`: `POST /projects/{id}/pipeline/rebuild` with `Origin: https://evil.example` returns 403. With no `Origin`, or with `http://127.0.0.1:8400`, it passes the Origin layer.
- `test_null_origin_is_rejected_for_writes`.
- `test_mcp_message_requires_allowed_origin` and `test_mcp_sse_rejects_other_localhost_ports`.
- `test_global_config_get_redacts_keys`: seed an endpoint with `api_key="sk-test"`; assert the string `sk-test` appears nowhere in the bodies of `GET /global/config`, `GET /settings`, `GET /settings/llm_config` or the `PUT /global/config` response, and that `api_key_set` is true.
- `test_put_preserves_redacted_keys`: PUT the redacted endpoint list back; assert the stored key is unchanged.
- `test_ui_config_written_0600`, `test_data_dir_created_0700`, `test_existing_files_tightened_on_startup` (POSIX only).
- `test_gemini_key_sent_in_header`: capture the `requests` call; assert no `key` query parameter and an `x-goog-api-key` header.
- `test_log_filter_scrubs_keys`: a record logged through `logging.getLogger("prep.core.augmenter")`, with a key in its message and in its exception text, reaches the root stream handler, the `BroadcastLogHandler` and a pipeline-run file handler with the key removed.
- `test_safe_fetch_blocks_private_targets_for_every_provider`: `provider="ollama"` with `http://10.0.0.1/`, `http://[::ffff:169.254.169.254]/` and a redirect to `127.0.0.1:22` are all refused; `http://127.0.0.1:11434` with `ollama` is allowed; the response body never reaches the caller.
- `test_token_created_0600_on_first_start`, `test_requests_without_token_rejected_in_enforce_mode`, `test_health_is_exempt`, `test_env_token_overrides_file`, `test_dashboard_cookie_authenticates_events_stream`.

### Acceptance criteria

- `curl -H 'Host: attacker.example:8400' http://127.0.0.1:8400/health` is refused; the same request with `Host: localhost:8400` returns 200.
- No GET response, and no PUT response, contains key material.
- `ui_config.json`, `prep_settings.db`, `registry.db`, `audit_log.db` and `daemon_token` are mode 600, and the data directory is mode 700.
- A cross-site POST with a foreign `Origin` returns 403. A page on another localhost port can no longer read API responses.
- The proxy routes refuse private and loopback targets for every provider, except local providers on loopback and allowed ports, and never follow a redirect to an unvetted host.
- Every client in the compatibility table works: the built and dev dashboards, Tauri, VS Code, stdio MCP, mcp-remote from Desktop and the Code tab, the pre-edit hook and the CLI. The real-client harness (fix-first #15, SUMMARY §5.5c) covers the mcp-remote path.
- `security_health` check 8 reports `pass` once a token is enforced.

### Related defects

- M3: `resources/read` bypasses the Serve-over-MCP gate, so a rebound MCP session can read unserved projects too.
- M12: the A2A endpoint falls back to the first project and bypasses the Serve gate.
- M24: committed secret-bearing config files are indexed and served verbatim, and `GET /projects/{id}/file` serves them as well.
- M25: the default `prep_search` path drops the data fence and `sanitize_output`, which matters once an attacker can write observations or concepts.
- M27, proposed in [08_DEFECTS_MEDIUM_LOW.md](08_DEFECTS_MEDIUM_LOW.md#m27-api-keys-reach-logs-the-event-stream-and-error-bodies): API keys reach logs, the `/events` stream (exempt from the token middleware) and API error bodies, and key-bearing headers follow cross-host redirects. It is the part of ledger daemon-security/S3 that SUMMARY's first draft left out of its C3 entry. SUMMARY now lists it among C3's related items and as proposed in its section 10; whether it stays a separate ID or folds into C3 is Q132. Layer 5 removes its main source and covers the per-run pipeline log file, which 08's M27 record also names; 10 schedules M27 as tasks 1.6 and 1.10.
- L8 and L21 in [08_DEFECTS_MEDIUM_LOW.md](08_DEFECTS_MEDIUM_LOW.md): the standalone transport's prefix-based Origin check, with no Origin check on `POST /mcp/message` (L8), and the pre-edit hook that takes its daemon URL from the repository (L21; ledger: daemon-security/S4).
- SUMMARY §5.1d: Streamable HTTP must follow this fix.
- SUMMARY §6: regex denylists are not a security control, which applies to the proxy guard.
- The daemon's architecture is described in [06_SOURCEPREP_BASELINE.md](06_SOURCEPREP_BASELINE.md).

### Risks of the fix

- Layer 7 can lock out any client that was not updated: an older VS Code extension, a hand-written MCP config, a script calling the API. The `warn` phase, audit-logged unauthenticated clients and a `prep doctor` check (SUMMARY §5.2c) reduce this, and `PREP_DAEMON_AUTH=off` remains as an escape hatch.
- Layer 2 breaks any local tool that calls the daemon from a browser page on another port. That breakage is the intended effect, but it has to be documented with the `PREP_DEV_ORIGINS` override.
- Layer 3 changes the dashboard's LLM settings flow. A partial rollout, with the server redacting before the dashboard preserves keys, would wipe saved keys on the next save, so the server-side preservation has to ship in the same change as the redaction.
- Layer 6 blocks LAN-hosted model servers until the user allowlists them.
- Layer 4's chmod pass touches files that other tools may also open. Windows ignores POSIX modes and relies on the profile directory's permissions.
- Adding the Host middleware changes the behaviour of 61 test files until the conftest fixture lands.

## H1. The Python import graph is wrong in the default Rust analyzer

### Summary

The Rust parser that builds every project's trace graph mis-reads Python `from ... import ...` statements. It records the last imported name instead of the module, and it never notices the dots of a relative import. The resulting external-module placeholders are then matched against a global table of public symbol names, which wires `from pathlib import Path` to a SourcePrep file that happens to define a property called `path`, and drops real imports whose last name is a private helper or a constant. Separately, `prep_impact` counts markdown references as dependents. Hub rankings, `prep_impact`, the pre-edit brief and the atlas are wrong for every Python project, SourcePrep included. Severity high (ledger: indexing/I7, indexing/new-1). Fix-first #4.

### Mechanism: what tree-sitter produces

The parser uses tree-sitter-python 0.23.6 (`engine/crates/prep-parser/Cargo.toml:16`, locked in `engine/Cargo.lock`). Its grammar (`grammar.js:144-188` in the crate) defines a from-import as `'from'`, then a field `module_name` that is either a `relative_import` or a `dotted_name`, then `'import'`, then a comma-separated list of `name` fields, each a `dotted_name` or an `aliased_import`, optionally in parentheses. `import_prefix` is `repeat1('.')`, and `relative_import` is an `import_prefix` followed by an optional `dotted_name`. The trees below are derived from that grammar; they are not a dump from a live parse.

`from prep.core.llm_client import LLMClient, _parse_json_response`:

```text
import_from_statement
  "from"
  module_name: dotted_name        "prep.core.llm_client"
  "import"
  name: dotted_name               "LLMClient"
  ","
  name: dotted_name               "_parse_json_response"
```

`from .llm_client import _get_llm_concurrency`:

```text
import_from_statement
  "from"
  module_name: relative_import
    import_prefix
      "."
    dotted_name                   "llm_client"
  "import"
  name: dotted_name               "_get_llm_concurrency"
```

`from . import x` has a `relative_import` that contains only the `import_prefix`. `from a import b as c` has `name: aliased_import`, with `name: dotted_name "b"` and `alias: identifier "c"` inside it. Parentheses around the name list add `"("` and `")"` tokens but no wrapper node, because `_import_list` is hidden.

### Mechanism: what the extractor does with it

The recursive walk (`engine/crates/prep-parser/src/python.rs:62-99`) sends `import_from_statement` nodes to `extract_import_from` (421-461). Its loop (437-445) visits the statement's direct children and does two things:

- For a child of kind `"."` it increments `dot_count`. No direct child ever has that kind, because the dots sit two levels down, inside `relative_import > import_prefix`. `dot_count` is always 0, so the relative branch (`add_relative_import_edge`, 526) never runs and every relative import goes down the absolute path.
- For a child of kind `dotted_name` or `relative_import` it overwrites `module_name` with that child's text, without checking which field the child is. The module comes first and each imported name overwrites it, so the last non-aliased imported name wins.

| Source line | `module_name` recorded | Edge emitted |
|---|---|---|
| `from prep.core.llm_client import LLMClient, _parse_json_response` | `_parse_json_response` | `ext:_parse_json_response` |
| `from pathlib import Path` | `Path` | `ext:Path` |
| `from typing import List` | `List` | `ext:List` |
| `from .llm_client import _get_llm_concurrency` | `_get_llm_concurrency` | `ext:_get_llm_concurrency` |
| `from . import x` | `x` | `<repo root>/x.py` if that file exists, else `ext:x` |
| `from a.b import c as d` | `a.b` | Correct, because an `aliased_import` child is not matched |
| `import os.path` (`extract_import`, 391-419) | `os.path` | `ext:os.path` (the parse is right; resolution below goes wrong) |

`add_import_edge` (463-524) calls `resolve_import` (589-603), which only tries `<dots as slashes>.py` and `<dots as slashes>/__init__.py` relative to the repository root. It has no source-root awareness, so `prep.core.llm_client` would not resolve at parse time even if it were recorded, because the file lives under `src/`. Anything unresolved becomes an `external_module` node with id `ext:<name>` (`stable_external_module_id`, `prep-parser/src/lib.rs:163-165`) and an `imports` edge with confidence 0.5.

### Mechanism: how `ext:<Name>` nodes resolve

After all files are parsed, `TraceGraph::resolve_imports` (`engine/crates/prep-graph/src/lib.rs:448`) tries to turn each `ext:` node into a file:

1. It builds a lowercased file-stem table and a path set, then a symbol table (476-488): for every node of kind `symbol` with `is_public`, it maps the lowercased name to that node's file with `or_insert_with`, so the first insertion wins. It iterates `self.nodes`, a standard `HashMap` (105) whose iteration order depends on a per-process random seed, so which file wins a name collision can change from one build to the next.
2. For each `ext:` id it calls `try_resolve_import` (597) with the path of the first importer only (533).
3. Strategy 1 (608) handles `./` and `../` specifiers. Strategy 2 (638-683) maps dots, `::` and backslashes to slashes and tries the result with the prefixes `""`, `src/`, `lib/`, `app/` and `pkg/`, with extensions and index files. Strategy 3 (685 onwards) takes the last segment of the specifier, split on `.`, `/`, `\` and `:`, lowercases it, and looks it up in the symbol table first, then in the stem table (a unique stem, or the best of up to five candidates with at least two matching path parts).
4. A hit rewrites every edge that targets that `ext:` id (`rewrites`, 524-583), clears its `external` flag and raises its confidence from 0.5 to 0.85, whichever strategy matched, then removes the placeholder node (587).

What this does to SourcePrep's own graph:

- `ext:Path` has the leaf `path`. `src/prep/core/swarm_event_logger.py:70-71` defines a public property `path`, so all 184 `from pathlib import Path` edges point at `swarm_event_logger.py`.
- `ext:List` has the leaf `list`, and `src/prep/services/role_overrides_store.py:109` defines a public method `list`, so 24 `from typing import List` edges point there.
- `ext:_parse_json_response`, `ext:TASK_MAX_CHARS`, `ext:_is_cloud_endpoint` and `ext:_get_llm_concurrency` stay unresolved. Private names are not public symbols, module constants are not symbol nodes, and no file stem matches. The importing file simply has no edge to `llm_client.py`.
- `ext:LLMClient` and `ext:batched_max_chars` resolve correctly by accident, because those public names are defined in `llm_client.py`. All 10 code edges into `llm_client.py` arrive this way.

Found while writing: Strategy 3 also captures imports that the parser records correctly. Of the 208 `imports` edges into `swarm_event_logger.py` in the on-disk graph, 184 are `Path`, 14 are `node:path` and 4 are `path` (TypeScript and JavaScript imports of Node's path module), 5 are `os.path` (Python `import os.path`), and 1 is real: `default_log_dir`, imported by `swarm_orchestrator.py` and resolved through the symbol table by luck. The parser fix removes the 184. The other 23 need Strategy 3 restricted as well.

### Mechanism: impact traversal counts documents

`TraceIndex.get_impact_graph` (`src/prep/core/trace/index.py:566-644`) runs a breadth-first search over in-edges through `get_neighbors(direction="in", max_nodes=50)` with no `edge_kinds` filter, although `get_neighbors` accepts one (403). `MCPServer.tool_impact` (`src/prep/mcp/server.py:1886-1930`) removes only `external_module` dependents and asks for at most 30 nodes (1912). With caps of 50 in-edges per node and 30 dependents per call, documents and fake import edges can push real code dependents out of the list. The pre-edit brief does it differently: `src/prep/api/routers/pre_edit.py:41` excludes `references`, `links_to` and `contains`, and counts only `file:` sources, against a hub threshold of 10 (31). The same file therefore gets different dependent counts from `prep_impact` and from the pre-edit brief, and both are built on the mis-wired import edges above.

### Measured numbers

From the on-disk graph in the main checkout (`.sourceprep/trace_edges.jsonl`, built 2026-11-01), recounted while writing: 59,048 edges, of which 30,938 are `contains`, 20,065 `references`, 6,543 `imports`, 934 `links_to`, 355 `calls`, 210 `inherits` and 3 `implements`.

For `src/prep/core/llm_client.py`:

- The graph holds 35 in-edges (24 `references`, 11 `imports`) from 26 distinct files: 16 markdown documents and 10 code files.
- `prep_impact` returned exactly that list during the review (16 docs, 10 code), and again on 2026-11-17 while writing and once more during review of this record: 26 direct dependents, the 10 code files followed by 16 planning documents under `docs/`.
- The real importers number 21. Seventeen files import `llm_client` directly; a grep for `llm_client import` in `src/prep` lists exactly these 17. Looser patterns such as `llm_client` near `import` also match files that only import `_get_llm_client_for_task` or `_get_llm_client_for_slot` from `prep.server`, which are not importers of this module. Four more import `LLMClient` through the `prep.core` package re-export: `server.py`, `api/routers/llm.py`, `services/headless_runner.py` and `services/pipeline/post_flight.py`.
- Of the 17 direct importers, 6 have an edge: `agents/core.py`, `api/routers/agents.py`, `core/augmenter.py`, `core/cluster.py`, `core/epistemic_enrichment.py` and `core/inferred_edges.py`. The 4 re-export users also have edges, through the `LLMClient` symbol.
- The 11 direct importers with no edge are `core/__init__.py`, `core/atlas/generator.py`, `core/audit/synthesizer.py`, `core/batch_strategy.py`, `core/concept_seeder.py`, `core/deep_analysis.py`, `core/deepening.py`, `core/goalposts_planner.py`, `core/group_reasoning.py`, `core/sprint_intelligence.py` and `core/swarm_orchestrator.py`. This is the verifier's list, reproduced.
- The verifier's spot checks show where they went: `swarm_orchestrator.py:24`, `group_reasoning.py:122`, `deepening.py:31`, `batch_strategy.py:60`, `audit/synthesizer.py:15`, `atlas/generator.py:20` and `concept_seeder.py:641` all became placeholders such as `ext:_parse_json_response`, `ext:TASK_MAX_CHARS`, `ext:_is_cloud_endpoint` or `ext:_get_llm_concurrency`.

For `src/prep/core/swarm_event_logger.py`, `prep_impact` on 2026-11-17 reported 30 direct dependents (the cap), every one an `imports` edge: `packages/ui/.storybook/main.ts`, three Vite and Vitest config files, eight TypeScript test files, a Python script under `docs/Phase00_Initial-Concept/`, and 17 Python modules under `src/prep/a2a/`, `src/prep/adapters/`, `src/prep/agents/` and `src/prep/api/routers/`. None of them imports `swarm_event_logger`. Its one real importer in `src/`, `swarm_orchestrator.py`, is not among the 30: the cap cut the list before reaching it. The same result came back when this record was reviewed.

### How it was found and verified

During the review a `prep_impact` call on `llm_client.py` returned 26 dependents, 16 of them documents, and missed 11 of the 21 code importers that grep found (see [11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md)). The first-wave claim blamed only the documentation edges. The verifier traced the missing importers to `extract_import_from`, identified both parser bugs against the tree-sitter grammar, confirmed which import forms are and are not missed, and spot-checked the on-disk edges (ledger: indexing/I7, confirmed, high). It noted that fixing only the markdown filter would not recover a single missing importer. It also found the symbol-table mis-wiring (ledger: indexing/new-1, high). H1 was re-read by hand after the verifier pass.

The verifier also established what is not broken. Imports inside functions are captured by the recursive walk added in Phase 136 (`python.rs:62-99`, tests at 756-813). `import prep.core.llm_client as x` parses correctly through the `aliased_import` name field (404-413) and resolves through Strategy 2's `src/` prefix. `from prep.core import llm_client` resolves only through the unique-stem fallback, which works for `llm_client` and is fragile in general.

### User impact

Who is affected: every Python project indexed by the default engine. Phase 133 made the Rust `prep_engine` mandatory (`src/prep/core/trace/builder.py:18-41`). The Python fallback analyzer, whose `ImportFrom` handling with `module` and `level` is correct (`src/prep/core/trace/analyzers/python_analyzer.py:144-150`), is not on the default path.

What fails:

- `prep_impact` misses real dependents and lists fake ones. An agent about to change `_parse_json_response` in `llm_client.py` is not told that `swarm_orchestrator.py`, `group_reasoning.py`, `batch_strategy.py`, `deep_analysis.py` and `sprint_intelligence.py` import it, because none of them has an edge, and is shown 16 planning documents instead.
- Hub detection is wrong. SourcePrep's own atlas names `src/prep/core/swarm_event_logger.py` as one of its five hub files (`atlas.json` and `SOURCEPREP.md:116` in the main checkout), purely because of the 207 fake edges. Atlas in-degree counts every cross-file edge between non-document files except `references`, `links_to` and `contains` (`src/prep/core/atlas/generator.py:1915`, `1945-1968`), so mis-wired `imports` edges count in full. Every agent that reads `SOURCEPREP.md` or `prep()` context is told to treat that file as central.
- The pre-edit brief flags fake hubs and misses real ones, because its hub test counts the same import edges.
- Import cycles, coupling metrics and other structural audit findings in `prep_audit` are computed on the same edges. Relative-import cycles are invisible.

For Claude Code users the effect lands exactly where SourcePrep claims to add value over grep: the blast radius before an edit.

Loud or silent: silent. The graph looks plausible. A rewritten edge gets confidence 0.85 and loses its `external` flag whether it matched a real path or a same-named symbol, so a guess is indistinguishable from a resolved import, and confidence is not shown to users anyway.

Since when: `git blame` attributes the whole loop in `extract_import_from` to `5c561355` ("Rust rebuild", 2026-02-07), so both bugs date from then. Strategy 3's symbol-table leaf matching dates from `c4c4b9d2` (2026-02-25). Both files predate the crate rename in `1c907d9e` (2026-04-21).

### Live evidence

- The two `prep_impact` outputs from 2026-11-17 quoted above. The first attempt also returned `PROJECT_SELECTION_AMBIGUOUS`, because the daemon-hosted session has no workspace to route on (M2). The retry with `project_id` worked.
- SourcePrep's own atlas and `SOURCEPREP.md` listing `swarm_event_logger.py` as a hub.
- The edge counts in "Measured numbers".

### Why the existing tests did not catch it

`test_import_from_external` (`python.rs:725-732`) parses `from os.path import join` and asserts only that there is one import edge and that it is external. It never checks `import_str` or the target, so recording `join` instead of `os.path` passes. No test anywhere covers a relative import. No `prep-graph` test exercises `resolve_imports` at all; the crate's test module (1298 onwards) covers graph basics, JSONL round trips, inferred edges and atomic writes. No parity test compares the Rust and Python analyzers' import edges; `tests/test_walker_parity.py` compares only the walkers' default exclude lists.

### Reproduction

At unit level, in the Rust crate, without touching any index:

```rust
#[test]
fn repro_import_from_records_last_name() {
    let dir = tempfile::tempdir().unwrap();
    std::fs::create_dir_all(dir.path().join("a")).unwrap();
    std::fs::write(dir.path().join("a/b.py"), "").unwrap();
    let code = "from a.b import c, D\n";
    let result = analyze("test.py", code, dir.path()).unwrap();
    let e = result.edges.iter().find(|e| e.kind == "imports").unwrap();
    assert_eq!(e.metadata.import_str.as_deref(), Some("a.b")); // today: Some("D")
}
```

Run it with `cd engine && cargo test -p prep-parser repro_import_from`. A relative variant writes `pkg/__init__.py`, `pkg/x.py` and `pkg/m.py`, parses `from .x import y` as `pkg/m.py`, and asserts the target `file:pkg/x.py`; today the target is `ext:y`. For the graph side, the counts in "Measured numbers" come from a read-only scan of `trace_edges.jsonl`: count `imports` edges grouped by `metadata.import_str` whose target is `file:src/prep/core/swarm_event_logger.py`.

### Root cause

The extractor was written against an assumed tree shape (dots as direct children, the module as the only `dotted_name`) instead of against the grammar's field names, and its only test checked an edge count. Graph resolution then hid the error. The leaf-symbol fallback, presumably meant for namespace-style imports in other languages, happened to resolve the wrong leaf to the right file often enough (`LLMClient`, `batched_max_chars`) that the graph looked healthy. No test pins a Python import's `import_str` or target, and no test compares the default engine with the reference Python analyzer.

### Fix design

1. Rewrite `extract_import_from` around the grammar's fields:
   - Read `node.child_by_field_name("module_name")`.
   - For a `relative_import`, take `level` as the number of `.` characters in its `import_prefix` child, and `module` as the text of its optional `dotted_name` child. Call `add_relative_import_edge(module, level, ...)`.
   - For a `dotted_name`, call `add_import_edge` with its text.
   - When the module part is empty (`from . import x, y`), also try each `name` field (the `dotted_name`, or the `name` inside an `aliased_import`) as a submodule, `target_dir/x.py` or `target_dir/x/__init__.py`, before falling back to the package's `__init__.py`.
   - For an absolute `from pkg import name`, try `pkg/name.py` and `pkg/name/__init__.py` before `pkg`, so `from prep.core import llm_client` resolves to the module rather than to the package.
   - Record the module, not an imported name, in `import_str`.
2. Teach `resolve_import` (589-603) source roots: try `""` and `src/`, plus roots configured for the project, so absolute imports in `src/` layouts resolve at parse time instead of depending on graph Strategy 2.
3. Restrict Strategy 3 in `prep-graph` (685 onwards). Never resolve a specifier through the symbol table when its first segment is not first-party, meaning not a top-level directory or module at the repository root or under `src/`, `lib/` or `packages/*`. Never resolve `node:` specifiers or bare package names that way either. Build `symbol_to_file` from sorted nodes and drop names defined in more than one file, so collisions resolve to nothing instead of to whichever file the hash order produced.
4. Filter impact by edge kind. Define `DEPENDENCY_EDGE_KINDS = ("imports", "calls", "inherits", "implements")` once, in `src/prep/core/trace/models.py`. Give `get_impact_graph` a parameter `edge_kinds: Optional[Sequence[str]] = DEPENDENCY_EDGE_KINDS` and pass it to `get_neighbors`. Have `pre_edit.py` use the same constant. Let the impact route accept an `edge_kinds` query parameter, declare it in the `prep_impact` schema (the undeclared parameters are L13 in [08_DEFECTS_MEDIUM_LOW.md](08_DEFECTS_MEDIUM_LOW.md)), and report documents that mention the file on a separate line, for example "Docs that reference this file: 16", instead of mixing them into dependents.
5. Make the fix reach existing indexes. The structural stage resumes as complete, and `trace_manifest.json` carries a constant version. Stamp a parser version into the manifest and mark the structural stage stale when it differs (5.4.2 in [09_OPPORTUNITIES.md](09_OPPORTUNITIES.md)). The atlas also has to be regenerated, because its staleness check ignores graph changes (M23).

### Tests to add

In `prep-parser` (`python.rs` tests):

- `test_import_from_records_module_not_last_name`: with `a/b.py` present, `from a.b import c, D` gives exactly one `imports` edge, `import_str == Some("a.b")`, target `file:a/b.py`.
- `test_import_from_stdlib_stays_external`: `from pathlib import Path` gives target `ext:pathlib` and `import_str` `pathlib`.
- `test_import_from_parenthesized_and_aliased`: `from a.b import (c as d,\n e,\n)` records `a.b`.
- `test_relative_import_single_dot`: `from .x import y` in `pkg/m.py` targets `file:pkg/x.py`.
- `test_relative_import_two_dots`: `from ..core import z` in `pkg/sub/m.py` targets `file:pkg/core.py`.
- `test_relative_import_dot_only_submodule`: `from . import x` in `pkg/m.py` targets `file:pkg/x.py`.
- `test_src_layout_absolute_import`: with `src/prep/core/llm_client.py`, `from prep.core.llm_client import LLMClient` targets that file.
- Strengthen `test_import_from_external` to assert `import_str == Some("os.path")`.

In `prep-graph`:

- `test_external_modules_do_not_resolve_through_symbol_collisions`: a file defining a public `path` and importers of `ext:os.path`, `ext:pathlib`, `ext:node:path` and `ext:path`; assert none is rewritten.
- `test_symbol_collision_is_ambiguous_and_stable`: two files define a public `list`; `ext:list` stays unresolved across 20 rebuilds.

In Python:

- `test_impact_excludes_doc_edges_by_default`: a small `TraceIndex` fixture with two `imports` and three `references` in-edges yields 2 dependents by default and 5 with `edge_kinds` including `references`.
- `test_prep_impact_and_pre_edit_agree`: the same fixture through both paths gives the same count.
- `test_rust_and_python_analyzers_agree_on_imports`: run both analyzers over a fixture package that covers absolute, relative, dot-only, aliased, parenthesized and `src/`-layout imports; assert identical sets of import edges, compared as source and target pairs.

### Acceptance criteria

- After a re-index of SourcePrep, `prep_impact` on `src/prep/core/llm_client.py` with one hop lists all 17 direct importers and no markdown files. The four re-export users appear at two hops, through `src/prep/core/__init__.py`.
- `swarm_event_logger.py` has only its real importer (`swarm_orchestrator.py`) as a dependent, and `role_overrides_store.py` receives no `typing.List` edges.
- The regenerated atlas hub list no longer contains `swarm_event_logger.py`.
- Two consecutive structural builds of the same tree produce identical edge sets.
- `prep_impact` and the pre-edit brief report the same dependent count for the same file.
- Existing projects are re-parsed after an upgrade without a manual reset.

### Related defects

- M20: relative TypeScript and JavaScript specifiers are keyed globally and resolved from the first importer only (ledger: indexing/I3). It uses the same `ext_importers` and first-importer logic.
- M21: markdown links resolve against the repository root and phantom targets are kept (ledger: indexing/I4).
- M19 (`.mjs` and friends unsupported) and M23 (no version stamps, so parser fixes do not reach existing indexes).
- L11 and L13 in [08_DEFECTS_MEDIUM_LOW.md](08_DEFECTS_MEDIUM_LOW.md) (`prep_impact` declares no required argument, and `edge_kinds` is read but not declared).
- 5.4.2, 5.4.3 and 5.4.5 in [09_OPPORTUNITIES.md](09_OPPORTUNITIES.md) (version stamps; dropping or demoting edges to missing targets; cross-file call edges).
- [11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md), "`prep_impact` on SourcePrep: inflated and incomplete".

### Risks of the fix

- The graph changes visibly for every Python project. Real hubs gain in-degree and fake hubs lose it, so hook and brief behaviour gated on hubs fires on different files than before.
- Relative imports start resolving. SourcePrep's core uses `from .llm_client import ...` widely, so new import cycles will appear (the atlas already reports 50), and `prep_audit` coupling findings will shift.
- Concepts, antibodies and atlas text written from the old graph carry stale structural claims until they are regenerated.
- Every Python project needs a structural re-parse. That stage involves no LLM, but it costs time on large repositories.
- Dropping documents from the default impact list hides doc-to-code links that some users rely on. Keep them available through `edge_kinds` and the separate documents line.

## H2. Claude Code setup points at a file and a key that Claude Code never reads

### Summary

Every SourcePrep surface that tells a user how to add SourcePrep to Claude Code gives the same instruction: put a `servers` object in `.claude/mcp.json`, or, for global use, an `mcpServers` object in `~/.claude/settings.json`. Claude Code reads neither. Project-scoped servers live in a `.mcp.json` file at the repository root under `mcpServers`, and user-scoped servers live in `~/.claude.json`, written by `claude mcp add`. A user who follows the instructions gets no SourcePrep tools, and nothing tells them why. Severity high (ledger: distribution/D1; the global path is ledger: distribution/new-2). Fix-first #5.

### Mechanism

There are three independent copies of the instruction, plus a dead config in this repository.

- The Python generator. `generate_mcp_configs()` (`src/prep/mcp_config.py:46`) returns for `"claude-code"` (81-86): file `.claude/mcp.json`, path hint "Project root (project-scoped) or ~/.claude/ (global)", and config `{"servers": {"prep": {"command": <absolute path to prep>, "args": ["mcp", "--auto", "--daemon", "http://127.0.0.1:8400"]}}}`. The command comes from `_detect_prep_command()` (12-44), which prefers an absolute path. Nothing writes this to disk. It is copy-paste output, printed by `prep mcp-config` (`src/prep/cli.py:760-803`) and returned by `GET /mcp/config` (`src/prep/api/routers/system.py:325-345`, and `src/prep/api/routers/mcp_setup.py:36-60`). The Claude Desktop entry beside it (88-93) is correct: `claude_desktop_config.json` with `mcpServers`.
- The TypeScript UI config. `MCP_TOOLS` in `packages/ui/src/config/mcpSetup.ts:38-53` marks Claude Code `primary: true`, with file `.claude/mcp.json`, file hint "Project root (project-scoped) or ~/.claude/settings.json (global)", `serverKey: 'servers'` and config `{servers: {prep: {command: 'prep', args: ['mcp']}}}`. Its notes add, correctly, a permissions hint and the alternative `claude mcp add prep -- prep mcp`. The notes also say the same JSON works for Claude Desktop "under mcpServers instead of servers". `MCP_TOOLS` is rendered by the dashboard's `McpSnippetCard` (`packages/ui/src/components/dashboard/McpSnippetCard.tsx`, used from `src/prep/dashboard/src/hooks/useDashboardPanels.tsx`). Found while writing: it is also rendered by the public docs site, whose terminal setup page (`websites/apps/docs/src/app/mcp/terminal/page.tsx:4-8`, `59`) filters `MCP_TOOLS` to CLI agents and prints each entry's file and file hint. Whether the current deployment of the docs site shows this entry was not checked.
- The onboarding doc. `docs/MCP_ONBOARDING.md:38-62` tells users to add `.claude/mcp.json` with `"servers"` at the project root and, for global use, to add `mcpServers` to `~/.claude/settings.json`.
- This repository's tracked `.claude/mcp.json` is `{"servers": {"prep": {"command": "<absolute path>/prep-mcp-wrapper.sh"}}}`, a dead config. `CLAUDE.md:264` already says that the project-level `.claude/mcp.json` is not read by Claude Code, while `CLAUDE.md:330` says the same file "should default to server mode". `.rename-allowlist.txt:1` lists the file. No `.mcp.json` exists at the repository root.

What Claude Code actually reads, from the official MCP documentation as recorded in the review's docs fact sheet (see [03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md)):

- Three scopes. Local is the default, stored in `~/.claude.json` for the current project only. Project is a `.mcp.json` file at the project root, shared through source control. User is stored in `~/.claude.json` and applies to all projects.
- Precedence runs local, then project, then user, then plugin-provided servers, then claude.ai connectors. Entries are not merged across scopes.
- `.mcp.json` supports `${VAR}` and `${VAR:-default}` expansion.
- Project servers need a one-time approval, which `claude mcp reset-project-choices` resets.
- Server definitions do not go in `settings.json`. Permission rules such as an allow rule for `mcp__prep` do, so that part of the UI notes is right.

The generator's Claude Code shape matches its own VS Code entry (`.vscode/mcp.json` with `servers`, `mcp_config.py:102-106`). Copilot is the only other client in `mcpSetup.ts` that uses `servers`.

### How it was found and verified

The first-wave distribution reader flagged the target file and key. The verifier confirmed the generator output for both Claude Code and Claude Desktop, the UI config, the onboarding doc and the dead repository config (ledger: distribution/D1, confirmed, high). It noted that its `.mcp.json` fact came from the docs fact sheet and that OCC does not settle the question, while this repository's own `CLAUDE.md:264` corroborates it. A second finding (ledger: distribution/new-2, medium) established that the "global" route is wrong too. The verifier's own session showed the same class of miss for skills: its skill listing did not load the flat `.claude/skills/prep.md` (ledger: distribution dogfood notes; that is M9). The review's sessions reached SourcePrep through the daemon-hosted SSE server, not through any project file: a `prep_search` from a worktree returned `PROJECT_SELECTION_AMBIGUOUS` because the daemon-hosted server ignores the client's working directory (ledger: completeness dogfood notes). Found while writing: the public docs site renders the same entry, and no test pins the Claude Code shape; `tests/test_mcp_config_endpoint.py:19-63` and `tests/test_cli.py:251-264` cover only Cursor's entry.

### User impact

Who is affected: Claude Code CLI users who set SourcePrep up from any first-party instruction, including the dashboard snippet, the docs site, `prep mcp-config --ide claude-code`, `GET /mcp/config` and `MCP_ONBOARDING.md`. Claude Code is marked as the primary target in the UI config. Claude Desktop users are not affected, because their entry is correct. Users of the Desktop app's Code tab are not affected either, because that path reaches the daemon through mcp-remote on a different configuration. Users who ran the `claude mcp add` command from the UI notes have a working local-scope entry.

What fails: Claude Code ignores `.claude/mcp.json`, and the `servers` key, without a warning. `/mcp` and `claude mcp list` show no prep server, the agent never sees the prep tools, and it works with Grep and Read as if SourcePrep were not installed. The "global" route through `~/.claude/settings.json` does nothing either. A project-scoped config that did work would still carry an absolute, machine-specific `prep` path into a file meant to be shared.

Loud or silent: silent. Nothing fails. The tools are simply absent.

The audit log shows 125 tool calls from the `claude-code` CLI client, last seen 2026-09-21 (SUMMARY §3). Those sessions were configured some other way. The review did not try to attribute the gap since then to H2.

Since when:

- The tracked `.claude/mcp.json`, the generator entry and the onboarding text all date from `856f6e61` (2026-04-01). (`git log --follow` also lists `9c2076cb`, 2026-03-29, but that commit added `.cursor/mcp.json`; `--follow` mistakes the two for a rename.) The file's server key was renamed to `prep` in `3b325e9c` (2026-04-21), and the generator file moved during the same April rename.
- `mcpSetup.ts`'s entry dates from `0cbf7f9b` (2026-05-06).

### Live evidence

- This repository's own tracked `.claude/mcp.json` is dead, as `CLAUDE.md:264` admits, and there is no root `.mcp.json`.
- Found while writing: the repository's history already holds a live test of the defect. `b390ecb7` (2026-06-23) added a `playwright` server to `.claude/mcp.json`. `6b6cdfb8` the same day reverted it; its message says Claude Code did not read that entry, and that only `claude mcp add playwright --scope user ...` registered the server, checked with `claude mcp list` showing it connected. That fix went into `CLAUDE.md:264` and never reached the generators.
- The `prep` tools available in this review's session come from the daemon-hosted SSE server. The `PROJECT_SELECTION_AMBIGUOUS` error returned during writing says so itself: "this MCP server is hosted by the daemon, not launched in your workspace".

### Reproduction

In a scratch directory, with an isolated Claude Code configuration so the user's real `~/.claude.json` is neither read nor changed:

```bash
prep mcp-config --ide claude-code          # prints .claude/mcp.json with a "servers" object
mkdir -p /tmp/h2-repro/.claude && cd /tmp/h2-repro
# Save the printed config object as .claude/mcp.json, then:
CLAUDE_CONFIG_DIR="$(mktemp -d)" claude mcp list
```

Expected today: no `prep` server is listed. Then put the same server object under `mcpServers` in `/tmp/h2-repro/.mcp.json` and run `claude mcp list` again with the same isolated directory: `prep` should appear as a project-scoped server awaiting approval. This sequence follows the documented scopes; it was not run during the review. The generator side alone can be checked with `python -c "from prep.mcp_config import generate_mcp_configs as g; print(g(ide='claude-code'))"`.

### Root cause

The Claude Code entries were written without checking them against a running Claude Code. The shape matches the VS Code format that the generator emits next to it. Three hand-maintained copies (the Python generator, the TypeScript config and the Markdown doc) repeat the mistake and can drift independently, and no test pins the file name or key for Claude Code. The repository's own `CLAUDE.md` recorded the correct fact at line 264, but nothing connected that note to the generators.

### Fix design

1. Generator (`mcp_config.py:81-86`). Return for `"claude-code"`:

   ```python
   configs["claude-code"] = {
       "file": ".mcp.json",
       "scope": "project",
       "path_hint": "Repository root, shared through git. Claude Code asks once before starting project servers.",
       "config": {"mcpServers": {"prep": {"command": "prep", "args": args}}},
       "commands": {
           "user": f"claude mcp add --scope user prep -- {shlex.quote(prep_path)} {shlex.join(args)}",
           "local": f"claude mcp add prep -- {shlex.quote(prep_path)} {shlex.join(args)}",
       },
   }
   ```

   The project file uses the bare `prep` command, because an absolute path from one machine breaks on a teammate's. The per-machine commands use the absolute path from `_detect_prep_command()`, which matters for spawn contexts that do not inherit the shell's `PATH`. Once Streamable HTTP exists on the daemon (SUMMARY §5.1d), add an `http` variant: `{"type": "http", "url": "http://127.0.0.1:8400/mcp"}` and `claude mcp add --transport http prep http://127.0.0.1:8400/mcp`, with the token from C3's layer 7 passed through `${VAR}` expansion rather than written into the file.
2. Surfaces. `GET /mcp/config` and `prep mcp-config` return and print the `commands` alongside the file. `McpSnippetCard` shows the command with a copy button as the first option and the `.mcp.json` snippet as the second.
3. UI config (`mcpSetup.ts:38-53`). Set file `.mcp.json`, a file hint that names the repository root and points to the user-scope command, `serverKey: 'mcpServers'` and config `{mcpServers: {prep: {command: 'prep', args: ['mcp']}}}`. Drop the "instead of servers" sentence from the notes and keep the permissions hint.
4. Onboarding doc (`MCP_ONBOARDING.md:38-62`). Project scope becomes `.mcp.json` with `mcpServers`. User scope becomes `claude mcp add --scope user prep -- prep mcp`. Permissions stay in `settings.json`.
5. This repository. Delete the tracked `.claude/mcp.json`. Decide whether to add a root `.mcp.json`; see the risks below and Q131. Fix `CLAUDE.md:264` and `:330` so they agree, and update `.rename-allowlist.txt`.
6. Existing users. `prep doctor` (SUMMARY §5.2c) detects a `.claude/mcp.json` that mentions prep and prints the fix. The installer (§5.2d) runs `claude mcp add` with the user's consent. The plugin (§5.2a) eventually replaces hand-written configs altogether.

### Tests to add

- `test_claude_code_targets_root_mcp_json`: for `cfg = generate_mcp_configs(ide="claude-code")["claude-code"]`, assert `cfg["file"] == ".mcp.json"`, `set(cfg["config"]) == {"mcpServers"}` and `"prep" in cfg["config"]["mcpServers"]`.
- `test_claude_code_project_config_is_portable`: assert the project config's `command == "prep"`.
- `test_claude_code_user_scope_command`: assert `cfg["commands"]["user"].startswith("claude mcp add --scope user prep -- ")`.
- `test_mcp_config_endpoint_claude_code_shape`: `GET /mcp/config?ide=claude-code` returns the same file, key and commands.
- `packages/ui/src/config/__tests__/mcpSetup.test.ts`: for the `claude-code` entry, assert `file === '.mcp.json'`, `serverKey === 'mcpServers'`, `Object.keys(config)` equals `['mcpServers']`, and `fileHint` does not mention `settings.json`.
- `test_no_first_party_docs_point_claude_code_at_dot_claude_mcp_json`: a grep over `docs/MCP_ONBOARDING.md`, `websites/apps/docs/src` and `packages/ui/src` finds no `.claude/mcp.json`. Historical Phase docs are excluded.
- In the real-client harness (fix-first #15, SUMMARY §5.5c): with an isolated config directory and a pinned `claude` version, write the generated `.mcp.json`, approve it, and assert that `claude mcp list` shows `prep` connected and that a scripted session can call `mcp__prep__prep`.

### Acceptance criteria

- Every first-party surface gives either a root `.mcp.json` with `mcpServers` or a `claude mcp add` command. That covers `prep mcp-config`, `GET /mcp/config`, the dashboard snippet, the docs site page and `MCP_ONBOARDING.md`.
- Following each surface in a clean environment makes `claude mcp list` show `prep`, and a session can call `mcp__prep__prep`.
- No tracked file in the repository is a dead Claude Code MCP config, and `CLAUDE.md` says one consistent thing.
- The tests above run in CI.

### Related defects

- M9: the generated skill is a flat `.claude/skills/prep.md` with a `tools:` field, which never loads. It is the same kind of mistake, a target Claude Code does not read.
- M10: `SOURCEPREP.md` is missing in worktrees. M1: the Desktop and Code-tab client is not recognised.
- SUMMARY §5.2a (plugin), §5.2b (`.claude/rules/`), §5.2c (`prep doctor`) and §5.2d (installer); see [09_OPPORTUNITIES.md](09_OPPORTUNITIES.md).
- SUMMARY §5.1d (Streamable HTTP), which changes the recommended config once it exists.
- ledger: completeness/N7 (no `prep doctor`; it lists the dead `.claude/mcp.json` among the silent failures).

### Risks of the fix

- Project `.mcp.json` servers need a one-time approval. Users who decline the prompt see no tools, so the docs have to mention `claude mcp reset-project-choices`. A `disabledMcpjsonServers` setting can also reject a project server by name (per the docs fact sheet in [03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md)), which `prep doctor` should report.
- A user who already gets prep from another scope, such as the Desktop app's configuration or a local-scope entry, and also adds a project `.mcp.json`, has two definitions. Under the same name the higher-precedence scope wins and the other is ignored, which can hide a misconfiguration. Under different names both connect and every tool appears twice.
- Adding a root `.mcp.json` to this repository changes how every Claude Code session in the repository and its worktrees gets prep. A tracked file reaches worktrees, unlike the gitignored `SOURCEPREP.md`, and a stdio server launched from a worktree's directory routes by its working directory. It also starts a second, stdio-based prep server next to the Desktop app's daemon-hosted one, with the duplication effects above.
- A `.mcp.json` must never carry an absolute path or a token into git. The generator uses a bare command, and tokens go through `${VAR}` expansion.
- The docs site change reaches users only when the docs site is next deployed. Whether the deployed page shows the wrong config today is Q123.
