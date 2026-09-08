# HANDOFF (Sonnet): Archeology UI, project settings, small pipeline fixes, tests

**Read first:** `.handoff/PLAN-ARCHEOLOGY-IMPLEMENTATION-2026-09-08.md` §0 and §2. Depends on the Opus packet's O4 (endpoints) and O6 (presets) for S1 and S4; S2, S3, S5, S6 can start now. UI tests: `cd packages/ui && npm run test -- archeology`. Python tests: `.venv/bin/pytest`. Never render vendor model names or prices (A1): show the endpoint's display name, window, and a computed estimate only.

Copy the patterns in `packages/ui/src/components/architecture/` (`ArchitectureDiagramDetail.tsx`, `DiagramSidebar.tsx`, `DependencyEdge.tsx`, `EntryPointNode.tsx`) for anything graph-shaped. `@xyflow/react` 12 and `elkjs` are already dependencies; do not add Mermaid.

---

## S1. `ArcheologyPreflightModal.tsx`

**Files:** create `packages/ui/src/components/archeology/ArcheologyPreflightModal.tsx`, `packages/ui/src/components/archeology/__tests__/ArcheologyPreflightModal.test.tsx`.

Props:
```ts
export interface PreflightData {
  clusters: { cluster_id: string; name: string; file_count: number; prompt_tokens: number; output_tokens: number; parts_needed: number }[];
  largest_prompt_tokens: number; total_input_tokens: number; total_output_tokens: number;
  window_tokens: number | null; fits: boolean; reason: string;
  endpoint: { id: string; display_name: string; context_window: number | null } | null;
  gate: { allowed: boolean; tier: string };
  // Added 2026-09-08 with the model-locality gate. `required` is true when the
  // project set admin_policy.model.require_local_models; `satisfied` is false
  // when an assigned archeology endpoint cannot be proven to run on this
  // machine. `fits` is already false in that case and `reason` says so, but
  // the modal must show `detail` — otherwise Authorize is disabled with no
  // explanation the user can act on.
  locality: { required: boolean; satisfied: boolean; detail: string; tasks: string[] };
}
export interface ArcheologyPreflightModalProps {
  open: boolean; data: PreflightData | null; loading: boolean;
  onClose(): void;
  onAuthorize(args: { origin: string; token_ceiling: number; resolution: number; window_tokens?: number }): void;
}
```
Behaviour: (1) lists clusters with token estimates and flags `parts_needed !== 1` rows; (2) shows the largest single prompt and the totals; (3) when `window_tokens` is null shows a numeric "context window" input and disables Authorize until filled; (4) requires a non-empty "origin of this code" text and a checked acknowledgement before Authorize enables (A10); (5) `token_ceiling` defaults to `Math.ceil(total_input_tokens * 1.5)`; (6) when `gate.allowed` is false shows the upgrade path and disables Authorize; (7) when `fits` is false shows `reason` and disables Authorize — and when
`locality.satisfied` is false additionally shows `locality.detail`, which names
the endpoint that cannot be proven local, since that is the one refusal the
user can fix without changing the run's shape; (8) Authorize button label is "Authorize and launch archeology", never a price unless `endpoint` carries a price table (then append the computed figure).

Tests (Vitest + Testing Library): authorize disabled until origin + acknowledgement; disabled when `fits` false; window input appears when `window_tokens` is null and enables authorize once filled; oversize rows carry `data-oversize="true"`; a project with `locality.required && !locality.satisfied` renders `locality.detail` and keeps Authorize disabled.

- [ ] Commit: `feat(ui): archeology pre-flight modal`.

## S2. `archeology` status prop and the 3-wave view

**Files:** modify `packages/ui/src/components/trace/GraphEnrichmentPipeline.tsx` (props at `:49`), `packages/ui/src/types.ts`; test in `packages/ui/src/components/trace/__tests__/`.

Add to `types.ts`:
```ts
export interface ArcheologyClusterStatus { cluster_id: string; name: string; state: 'pending'|'running'|'complete'|'failed'|'cancelled'; tokens_in: number; tokens_out: number; transitions_found: number; workarounds_found: number; }
export interface ArcheologyStatus { enabled: boolean; snapshot_complete: boolean; stale: boolean; cluster_count: number; clusters: ArcheologyClusterStatus[]; protocol_count: number; reflexion: { convergences: number; divergences: number; absences: number; convergence_rate: number } | null; manifest: Record<string, unknown> | null; }
```
This matches the `archeology` block the status endpoint already emits. Add `archeology?: ArcheologyStatus` to `GraphEnrichmentPipelineProps`. When `archeology?.enabled` is true render the 3-wave view instead of the stage list: Wave 1 "Structural decomposition" (complete when `cluster_count > 0`), Wave 2 grid of cluster cards (state, tokens in/out, transitions, workarounds), Wave 3 "Reflexion and synthesis" (convergence rate, divergences, protocol count, and a "stale, built from an earlier tree" chip when `stale`). Never fold archeology into an existing prop (C2).

- [ ] Test: with `archeology.enabled` the stage rows are absent and one card per cluster renders; the stale chip renders when `stale` is true.

## S3. `SubsystemBlueprintsPanel.tsx` and registry entry

**Files:** create `packages/ui/src/components/archeology/SubsystemBlueprintsPanel.tsx`, `StateNode.tsx`, `TransitionEdge.tsx`; modify `packages/ui/src/config/panelRegistry.ts`.

Registry entry (category must be `'context'`, `PanelCategory` has no `'architecture'`):
```ts
{ id: 'subsystem-blueprints', title: 'Subsystem Blueprints',
  description: 'State machines, wire protocols, Reflexion divergence matrix, and workaround rationales from the archeology snapshot.',
  icon: Network, minHeight: 6, defaultHeight: 8, category: 'context', closeable: true, resizable: true, fullWidth: true }
```
Data: fetch the blueprint lines and audit through the existing project file endpoints used by the Architecture panel. Four tabs: **State machines** (one React Flow graph per cluster from `state_machine` 5-tuples: nodes = states, edges = `event [guard] / action`, click a transition → sidebar shows the tuple and its evidence `file:line`), **Protocols** (table from `trace_protocols.jsonl` with `verdict` chip), **Reflexion matrix** (clusters × clusters; cell = count of verified claims between them; `divergent_edges` highlighted; colours from the shared tokens, no hardcoded hex), **Workarounds** (searchable list of `where / what / why` with evidence). Every claim shows its verdict chip: verified, plausible, absent, unchecked.

- [ ] Tests: renders four tabs; a transition click shows its evidence; verdict chips carry `data-verdict`.

## S4. Project settings and the rebuild shape

**Files:** modify `src/prep/dashboard/src/hooks/useProjectManager.ts` (`auto_rebuild` at `:51`, `:224`, `:499`), `src/prep/api/routers/projects/crud.py` (`:104`–`:117`), `src/prep/api/routers/projects/watch.py`.

- Add `pipeline_mode: 'production' | 'reverse_engineer'` (default `'production'`) to project creation and settings. The key is `pipeline_mode`; `mode` already means index location (B7).
- crud: when `pipeline_mode === 'reverse_engineer'` force `auto_rebuild.enabled = false` on create and reject an update that sets it true (`400`). watch: refuse to schedule for that mode (B6).
- Rebuild dialog: a "shape" choice `standard | frontier` that reads `llm_config.active_preset` (O6) and calls the presets endpoint before a **full** rebuild; incremental runs never show it (H3).
- Header badge when `archeology.snapshot_complete`: "Archeology snapshot" plus "stale" when `stale` (derived from status, no UI state, B4).

- [ ] Python tests in `tests/test_projects_crud_*.py` style: create with reverse_engineer → `auto_rebuild.enabled` false; update enabling it → 400.

## S5. Small pipeline fixes

- **H4.2** `src/prep/core/inferred_edges.py:158` `MAX_SOURCE_CHARS = 4000` truncates every file to its first 4,000 chars at `:299` and `:540`. Replace with an instance value: `self.max_source_chars = max(4000, int((window_tokens or 0) * 4 * 0.6))` where `window_tokens` comes from the resolved client's endpoint window (the `_query_context_window` helper at `api/routers/llm.py:268` for local endpoints; the endpoint record otherwise). Keep 4,000 as the floor.
- **H4.4** Surface the run report: the group-reasoning engine logs `groups total / to analyze / reused` and the swarm decision. Add `group_reasoning: { total, analyzed, reused, swarm: boolean }` to the stage's manifest and show it in the pipeline status row.

- [ ] Tests: a fake client with a 1M window raises the cap; the manifest carries the four fields.

## S6. Tests for the concurrent session's changes, and the example repo

- `tests/test_stage_outputs_registry.py`: both `build_keep_set("enrichment")` and `build_keep_set("finalize")` contain the four archeology files.
- `tests/test_phase145_provenance_preserves_hash_algo.py` style: `compute_stage_provenance(pid, "archeology")` reads `trace_archeology_manifest.json`.
- `tests/test_disabled_stages.py`: `pipeline_mode=reverse_engineer` gates `deepening, antibodies, audit, rules` and leaves `inferred_edges` on.
- `tests/test_pipeline_profiles.py`: a project whose config has `pipeline_mode: reverse_engineer` resolves unscoped files to `reverse_engineer`; explicit scopes still win.
- Example repo `/Volumes/Thunderbolt/AI/OSS/open-claude-code`: document in the project's config `exclude_globs`: `archive/open_claude_code/cli.mjs`, `assets/**`, `**/vendor/**`, `**/*.map` (H5).

- [ ] Commit each test file separately.
