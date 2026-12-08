# Universal-core Waves 1, 2, and 3 completion and review record (2026-12-08)

## Scope completed

All Wave 1, Wave 2, and Wave 3 universal-core lifts from `HANDOFF-TO-SOURCEPREP-2026-12-08.md` (Priorities `1A`, `1B`, `2A`, `2B`, `2C`, `2D`, `3A`, `3B`, `3C`, and `3D`) plus full-stack Phase 152 project relink (`T1` through `T5`) are implemented, wired into production call paths, attributed in `NOTICE`, and verified across Python, TypeScript, and Rust.

## Wave 2 inventory (`H1 Daemon Shell` and `H3 Content Intake`)

* `src/prep/api/disconnect.py` and `src/prep/api/admission.py` + `src/prep/server.py` + `src/prep/api/routers/projects/search.py` + `src/prep/api/routers/compute.py`:
  * Pure-ASGI `ClientDisconnectMiddleware` (outside `BaseHTTPMiddleware`, inside `OriginGuardMiddleware` and `LoopbackHostMiddleware`, bounded 2-message queue) trips `RequestCancellationToken` on `http.disconnect`.
  * Cooperative disconnect checkpoints wired into `/projects/{id}/search` and `/projects/{id}/context`.
  * Per-lane `AdmissionMiddleware` and `admit_for()` isolate `/health`, `/events`, `/mcp`, and `/status` from `read_query` and `heavy_mutation` lanes (`503` + `Retry-After` on saturation, disconnect abandonment, and live telemetry on `GET /compute/admission`).
* `src/prep/core/config_trust.py` + `src/prep/core/team_config.py` + `src/prep/api/routers/projects/crud.py` + `src/prep/cli.py`:
  * `.sourceprep/team_config.json` reads now pass through `fs_confined.read_confined_regular_text` (refusing symlinks and FIFOs).
  * Canonical SHA-256 digest trust store (`trusted_configs.json` with exclusive SQLite sidecar lock and `0600` atomic writes) gates `locked_endpoints`, `allowed_s3_endpoints`, `hooks`, out-of-tree paths, and HTTPS/metadata relaxations in `load_admin_policy()` while leaving restrictive DLP controls active.
  * Exposed over REST (`GET /config-trust`, `GET/DELETE /projects/{id}/config-trust`, `POST /projects/{id}/config-trust/approve`) and CLI (`prep trust list|status|approve|revoke`).
* Full-stack Phase 152 project relink (`project_registry.py`, `project_helpers.py`, `server.py`, `crud.py`, `cli.py`, `packages/ui`, and `src/prep/dashboard`):
  * Removed boot-time `prune_orphans()`, added live `path_exists`, added pointer-verified `set_path()` with `included_paths` prefix remapping, wired `PUT /projects/{id}` and `prep relink`, added the `Link2Off` row indicator, and added the accessible `Location` relink section in `ProjectOperationsPanel`.

## Wave 3 inventory (`H2 Compute Fabric` and `H6 Knowledge Stores` + Seam `S2`)

* `src/prep/core/epistemic_adjudication.py`, `src/prep/core/concept_conflicts.py`, and `src/prep/core/audit/structural.py`:
  * Ontology-neutral System-1 cross-checked triage (`triage_assertion`) and small-model batch adjudication (`adjudicate_assertions`) with short synthetic IDs (`F1`, `O1`), verbatim subject echo (`about` vs `existing_about`), Python-precomputed temporal marks (`stated_after`), self-edge suppression, and Seam `S2` profiles (`CODE_CONCEPT_PROFILE` and `PROSE_CLAIM_PROFILE`).
  * Wired into `concept_conflicts.adjudicate_conflicts()` (handling `LLMClient.generate` `(text, tokens)` tuples) and `structural.run_structural_audit()`.
* `src/prep/core/claude_cli_env.py` and `src/prep/core/llm_client.py`:
  * Hook-free `CLAUDE_CONFIG_DIR` isolation (`CLAUDE_SECURESTORAGE_CONFIG_DIR=""` for host keychain OAuth vs `CLAUDE_CODE_OAUTH_TOKEN` for explicit setup tokens, `cwd` pinned to isolated dir, `--setting-sources ""`), wired into `LLMClient` (`provider="claude-cli"`).
* `src/prep/core/lease_gate.py` and `src/prep/services/build_manager.py` (`Priority 3D`):
  * Apache-2.0 `SingleOwnerWorker` (shielding embedded native store calls from mid-flight `asyncio.CancelledError` corruption) and non-reentrant `LeaseGate`.
  * Enforced cache-retire-before-event-publish ordering across `_project_knowledge_build_worker`, `_project_trace_build_worker`, `clear_project`, and `clear_all_indexes`.

## Post-implementation review defects caught and fixed

1. `concept_conflicts.py`: `LLMClient.generate()` returns `(text, tokens)`; unpacked tuple so semantic adjudication receives raw JSON text instead of a stringified tuple.
2. `crud.py` (`POST /projects/{id}/config-trust/approve`): switched from `Path.is_file()` (which follows symlinks) to `_read_confined_team_config_json()` so symlinked or malformed local configs fail with `400 VALIDATION_ERROR` instead of recording an empty-snapshot approval.
3. `crud.py` (`PUT /projects/{id}` relink): restored active file watchers on `old_path` whenever `set_path()` rejects (`409 UNVERIFIED` / `POINTER_MISMATCH` / `PATH_IN_USE`), preventing a cancelled relink attempt from killing live file watching.
4. `disconnect.py`: bounded `ClientDisconnectMiddleware` body pump queue at `maxsize=2` so multi-megabyte chunked bodies cannot buffer unbounded memory while waiting in `AdmissionMiddleware`.
5. `epistemic_adjudication.py`: changed `candidates_by_probe` to covariant `Mapping[str, Sequence[EpistemicItem]]` for strict `mypy` compatibility and filtered out `existing_real_id == probe_real_id` self-edges.
6. `llm_client.py`: bypassed URL hostname DNS probing in `_resolve_scheduler_node_id()` for `"claude-cli"` when no explicit `endpoint_id` is configured.
7. `ProjectOperationsPanel.sections.tsx`: corrected `Button` `variant="primary"` to `variant="default"` (`TS2322`) and linked single-ID `aria-describedby` dynamically only while an error is shown.

## Remaining gate (Wave 4)

* Execute Seam `S1` (data-driven `StageId` registry in `src/prep/services/pipeline/stages.py`, closing `GAP-10`) after `epistemolog.ie` clears its D6 validation experiment.
