# Concepts overhaul findings and prompt-architecture plan — 2026-12-08

**Document type:** Explanation and engineering handoff (root-cause record of Phase 1 plumbing/grounding fixes, candid critique of live post-Phase-1 concept quality, and implementation specification for Phase 2 prompt, centrality, and editorial curation).

## 1. Purpose and current state

Stage 13 (`concepts`) is intended to be the highest-leverage synthesis pass in SourcePrep's 15-stage pipeline: the place where raw structural graphs, module summaries, and planning documents crystallize into the 8-18 load-bearing architectural pillars, state-authority boundaries, invariants, and design tradeoffs that define how a codebase works. Both human developers browsing the Concepts panel and AI agents calling `prep()`, `prep_concepts`, `prep_search`, or triggering `antibodies` rely on this layer for system-level understanding that cannot be read off a single file.

As of 2026-12-08, work is split into two distinct phases:

1. **Phase 1 — Plumbing, grounding, retrieval, store integrity, and antibody targeting (implemented in working tree, 287 tests passing):** Fixed source-code starvation in Generate and Validate, monorepo folder-bucketing skew, automated `user_edited = 1` store poisoning, `triage_pending` destruction in Pass 4, FTS5 stopword hijacking and duplicate injection in `prep_search`, `"why..."` query short-circuiting, foreign system-concept leakage, `.md`-targeted antibodies, and 15-minute redundant Pass-1 re-seeding during single-stage regeneration (now ~55 seconds when `module_rationale` is fresher than upstream inputs).
2. **Phase 2 — Prompt mental model, graph-centrality altitude, and cross-candidate editorial curation (next up, specified in Section 6):** Even after Phase 1 eliminated broken grep assertions, release-signing boilerplate, and search hijacks, live inspection of `SourcePrep` and `Halbert` outputs shows that **the concepts themselves are still not smart enough**. Too many active concepts focus on true-but-trivial leaf files (`not-found.tsx` 404 pages, `modal_adapter.py` S3 secrets, `devGate.ts` build flags, `noop_discovery.py`), leak cryptic internal repo shorthand (`"Phase A soft cap"`, `"REAUTH-1"`), fragment one architectural mechanism across three narrow adapter notes, and miss the codebase's foundational macro pillars altogether.

### Working-tree isolation note

The repository checkout at `/Volumes/4TB-BAD/HumanAI/CoDRAG` currently contains two independent sets of uncommitted changes:
- **Concept overhaul edits (17 source files + `tests/test_concepts_overhaul.py`)** listed in Section 3.
- **Pre-existing `Phase153` concurrency, secret-scanner, embedder, and UI edits** (`content_sanitizer.py`, `secret_scan.py`, `llm_client.py`, `scheduler.py`, `embedder_factory.py`, etc.) that predate this work and must not be reverted or mixed into a Concepts-only commit without explicit review.

 The running local daemon on `http://127.0.0.1:8400` (supervised by `~/.local/share/sourceprep/launchagent/launchagent_bootstrap.sh`) has already been restarted via `SIGTERM` onto the Phase 1 code (`/health` reports `code.stale: false`). Any long-lived IDE `prep mcp` stdio client process spawned before the edits still holds an older in-memory copy of `src/prep/mcp/server.py` until that client reconnects.

---

## 2. Historical chain: why July–November patches did not solve concept quality

Reviewing prior audit documents (`docs/FEEDBACK_2026-07-11_concept_pipeline_audit.md`, `docs/Phase125b_TwoLayerConceptArchitecture/README.md`, `docs/Phase125c_QualityCheckedConceptSwarm/README.md`, `docs/CONCEPTS_PIPELINE_INVESTIGATION_2026-08-22.md`, and `docs/Phase140_Prompt-Dogfood/findings/concept-pipeline-grounding-gap.md`) alongside git history (`b639a65f5`, `5282f6e55`, `21d6a7069`) exposed why earlier fixes left Concepts feeling random and unhelpful:

1. **Two-layer split (`module_rationale` vs `concept`) starved Pass 2 and orphaned Pass 1:**
   Phase 125b separated Pass 1's ~1,500-2,000 per-module outputs (`kind="module_rationale"`) from Pass 2's cross-cutting synthesis (`kind="concept"`). Commit `5282f6e55` then restricted `concept_store.search()` and `get_for_anchors_directory()` to `kind="concept"` by default, while `load_grounding()` only passed a small slice of rationales upward. Pass 1 spent 12-18 minutes per large repo generating thousands of `module_rationale` rows and 1,700+ `concept_questions` that no search tool could query and no human UI surfaced.
2. **Incomplete August grounding patch (`21d6a7069`):**
   `load_grounding()` added `source_slices`, but took only the first 20 non-blank lines of each file (almost entirely license headers and `import` statements) and **never wired `source_slices` into `concept_validate_prompt.py` or `concept_validate_swarm.py`**. Validate workers still judged code invariants with zero source code in their prompt, causing legitimate code-anchored architecture concepts (such as hardware transport vs. gesture isolation in `PowerMateReborn`) to be rejected to `archived`, while stale planning-doc claims (`Phase06` cloud LLM license gate retired in code, `Phase125` calibration worksheets, `MARKETING_NAV_CANONICAL.md`) sailed through at `T2`.
3. **Automated Pass-2/Pass-4 updates poisoned `user_edited = 1`:**
   To protect human curation, `ConceptStore.update()` unconditionally executed `user_edited = 1`. Automated pipeline passes (`run_pass2_triage`, `run_pass4_gate`, `concept_t3_refine`) called `concept_store.update()` to change row statuses, stamping `user_edited = 1` onto 80 automated archived rows across 9 projects in `~/.local/share/sourceprep/prep_concepts.db`. Subsequent runs treated those automated rows as human-edited and refused to overwrite or clear them.
4. **Pass-4 confidence gate immediately destroyed Validate's `T1` (`triage_pending`) queue:**
   In `_concepts_worker`, `run_pass4_gate` ran right after `validate_concepts_swarm` with `status_filter=("seed", "triage_pending")` and `low=0.65`. Every `T1` candidate (`confidence=0.30`) that Validate intentionally placed in `triage_pending` was immediately flipped to `archived` (with `user_edited = 1`), leaving `triage_pending` permanently empty.
5. **Monorepo 2-segment bucketing drowned core code in docs and archives:**
   `docs_grounding.json` had no staleness invalidation against `atlas_markdown_links.json`, did not exclude `archive/` or `*-old/` directories, and ranked unlinked early `Phase00..Phase11` docs and operational runbooks (`SPARKLE_SETUP.md`, `CODE_SIGNING.md`, `SECURITY.md`) alongside live architecture docs. Meanwhile, grouping rationales by 2 path segments (`parts[:2]`) collapsed all 489 `src/prep/*` rationales in `SourcePrep` into a single `src/prep` bucket while treating 120 `docs/PhaseNN_*` folders as 120 separate buckets — giving `docs/Phase*` ~90% of the rationale slots and `src/prep` <2%. The same bug hit `Halbert`, collapsing 1,433 `halbert_core/halbert_core/*` rationales into 1 bucket competing equally with `sites/archive` (143 rationales).
6. **Search and MCP defects made active concepts actively harmful during `prep_search`:**
   - `ConceptStore._fts_query()` split raw natural-language queries on whitespace and joined every word (including `"and"`, `"or"`, `"is"`, `"to"`, `"for"`) with `FTS5 OR`. Searching `"embedder memory and CoreML singleton"` injected `"Offline Ed25519-signed license keys"` and `"Paperclip headless intelligence"` solely because their bodies contained `"and"`.
   - `SearchConceptsRequest` (`/concepts/search`) had `limit=3`, while `_inject_concepts()` (`/projects/{id}/context`) ALSO injected `[active concepts]` — so every `prep_search` call queried SQLite twice and rendered duplicate `[active concepts]` and `[Related concepts:]` headers.
   - `SearchIntent.RATIONALE` (`"why..."` queries) routed exclusively to `tool_concepts` whenever `count > 0`, completely suppressing vector/FTS code search.
   - `MCPServer.tool_concepts` truncated `content` mid-word at `200` characters while printing 300-character unexecuted `grep -rn ...` hypothetical shell commands as `Assertion:`.
7. **System concept leakage and `.md`-bound antibodies:**
   - `system_concept_seeder.py` called `concept_store.save(..., status="verified")` with no `kind`. Because `"verified"` is not in `VALID_STATUSES`, it clamped to `status="seed"` and `kind="module_rationale"` (invisible to `prep_concepts`), while seeding SourcePrep's internal `"Cloud LLM concurrency ceiling lock"` (`src/prep/services/pipeline/scheduler.py`) into unrelated Swift and TypeScript user repositories.
   - `antibody_derivation.py` only watched `anchors[0]` and only accepted `category in ("constraint", "architecture")`. Whenever a concept listed a `.md` doc first (or was categorized as `security` or `T3` `technical`), runtime file-modification alerts watched markdown files instead of source code or derived zero antibodies at all.

---

## 3. Phase 1 changes currently in the working tree (Reference)

All 17 modified production files and the new regression test suite (`1,635` insertions, `371` deletions; `287` passing tests across 18 test files) are summarized below.

| File | Phase 1 changes implemented |
| :--- | :--- |
| `src/prep/core/docs_grounding.py` | Added `archive`, `archived`, `deprecated`, `legacy`, `old`, `vendor`, `third_party`, `.runprep` to `EXCLUDED_DIRS`; multiplied unlinked operational ceremony docs (`CODE_SIGNING`, `SPARKLE_SETUP`, `CHANGELOG`, `CONTRIBUTING`, `RELEASE`, etc.) by `0.45`; applied `0.35` recency decay to unlinked `Phase\d+` directories older than `max_phase - 20` when `max_phase >= 25`. |
| `src/prep/core/concept_synthesizer.py` | Added `clean_anchor_path()`, `is_doc_anchor_path()` (covering `.md`/`.rst`/`.txt` and non-code `docs/`/`documentation/` paths), `is_archived_or_fixture_anchor()`, `order_code_anchors_first()`, `_code_subsystem_bucket()` (`src/<pkg>/<subsys>`, `src/<pkg>/services/<subsys>`, `<pkg>/<pkg>/<subsys>`), and `extract_meaningful_code_slice()` (up to 45 lines / 2,200 chars of docstrings, type/function declarations, and focus-term windows, capping imports at 3 lines). Updated `load_grounding()` to load `module_summaries` from `trace_modules.jsonl`, drop foreign/archived/stale-phase doc-only rationales, cluster `module_rationale`, reserve ~86% of `rationale_top_n` for code-anchored rationales via `sqrt`-weighted subsystem round-robin, and load 40 meaningful source slices. Removed SourcePrep-specific few-shot claims from `SYNTH_SYSTEM_PROMPT`, banned release-hygiene boilerplate, and required concise declarative code invariants instead of `grep -rn` commands. |
| `src/prep/core/concept_generate_prompt.py` | Added `CODE MODULES & ARCHITECTURE` block to `build_generate_user_prompt` and ordered up to 24 `source_slices` (1,500 chars each) starting with the worker's in-scope rationale anchors. |
| `src/prep/core/concept_generate_dedup.py` | Added `force_rebuild` and `atlas_markdown_links.json` mtime staleness check to `load_or_build_docs_grounding()`. Upgraded `dedupe_swarm_outputs()` with anchor cleaning, plural-stemmed cross-worker paraphrase merging, single-file duplicate cap (at most 1 single-anchor candidate per file), code-anchor unioning (`_merge_cluster_anchors`), and structural category preservation (`_CATEGORY_PRIORITY` preserving `constraint`/`architecture`/`security` when merged with `technical`/`domain`/`pattern`). |
| `src/prep/core/concept_generate_swarm.py` | Bumped `_GEN_PROMPT_REVISION = 5` and forwarded `force_rebuild=(force or revision_changed)` into `load_or_build_docs_grounding()` so prompt revisions automatically refresh cached `docs_grounding.json`. |
| `src/prep/core/concept_validate_prompt.py` | Added `related_source_excerpts` and `source_verification` (`DETERMINISTIC SOURCE VERIFICATION`) sections to `build_validate_user_prompt`; tightened `T2` and `REJECT` rules so general OS/platform notes in research docs cannot validate unimplemented code mechanisms. |
| `src/prep/core/concept_validate_swarm.py` | Merged full store `module_rationale` rows with `grounding.rationale_clusters` so Validate never starves on anchors outside Generate's top-200 sample; added `_extract_candidate_identifiers()` and `_verify_candidate_against_source()` (checking anchor existence and identifier match counts on disk); added deterministic archiver `_is_release_ceremony_boilerplate()` (archived snapshots, signing/Sparkle/`SECURITY.md` checklists, exact-pin trivia, doc-only `PhaseNN` process/epistemic meta-docs); added `_falsification_refutes_positive_claim()` downgrading `T2/T3 -> T1` when Validate's own falsification asserts absence (`contains no`, `without any ... field/mechanism`, `no source-code artifact`) or semicolon-joined bypasses (`calls ... directly without invoking`); added `_clean_assertion_text()` and `replace_existing=True` (`concept_store.clear_generated`). |
| `src/prep/core/concept_promotion_pipeline.py` | Passed `mark_user_edited=False` on all 5 automated `concept_store.update()` calls in Pass 2 and Pass 4. |
| `src/prep/core/concept_t3_refine.py` | Passed `mark_user_edited=False` on automated Pass-3 refinement `concept_store.update()`. |
| `src/prep/services/pipeline/workers/__init__.py` | Used 3-axis Generate fan-out unless BYOK frontier provider + `>= 120` rationales; checked `_rationale_fingerprint(project_id)` against `STAGE_INPUT_FILES[StageId.CONCEPTS]` mtimes so single-stage regeneration skips 14-minute Pass-1 re-seeding when `module_rationale` is already fresh while still forcing Pass 2 + Pass 3 (~55s); passed `status_filter="seed"` to post-Validate `run_pass4_gate` so `T1` `triage_pending` verdicts survive; called `antibody_store.clear_derived(project_id)` before `save_many` in `_antibodies_worker`. |
| `src/prep/services/concept_store.py` | Added `mark_user_edited: bool = True` to `update()`; added `clear_generated()` (preserving `user_edited = 1` and `provenance = 'system'`); rewrote `_fts_query()` and `search()` with expanded `_QUERY_STOPWORDS`, `_META_CONCEPT_STEMS` domain-token precision floor, plural/gerund stem matching, and `tags` + `anchors` matching. Also unpoisoned the 80 automated Pass-4 `user_edited = 1` archived rows in `~/.local/share/sourceprep/prep_concepts.db`. |
| `src/prep/api/routers/concepts.py` | Added `kind: Optional[str] = "concept"` to `SearchConceptsRequest` and `/concepts/search`. |
| `src/prep/api/routers/projects/search.py` | Expanded `_inject_concepts()` to 420-char sentence-bounded excerpts with `[anchors: ...]`. |
| `src/prep/mcp/server.py` | Skipped redundant `/concepts/search` `[Related concepts:]` injection when `/context` already supplied `[active concepts]`; blended `SearchIntent.RATIONALE` (`"why..."` queries) with `[module rationale]` (`kind="module_rationale"`) plus full `tool_search` code/doc results; expanded `tool_concepts` markdown rendering to 800-char sentence-bounded prose and hid raw `grep` wrappers. |
| `src/prep/core/system_concept_seeder.py` | Saved system concepts with `status="active", kind="concept", provenance="system"`, restricted seeding to projects whose root actually contains the concept's `src/prep/...` anchor files, and purged leaked copies from non-SourcePrep projects. |
| `src/prep/core/antibody_derivation.py` | Changed `_select_code_anchors()` to return strictly non-doc code/config paths (zero `.md`-watching antibodies); derived antibodies across up to 3 code anchors per concept for `constraint`, `architecture`, `security`, and `T3` (`confidence >= 0.90`) code-verified invariants with assertions; cleaned `grep` strings from alert messages. |
| `src/prep/services/antibody_store.py` | Added `clear_derived(project_id)` to remove stale concept-derived antibodies while preserving manual antibodies (`source_concept_id == ''`). |
| `tests/test_concepts_overhaul.py` | Added 16 regression tests covering all Phase 1 behaviors. Full verification command: `.venv/bin/pytest tests/test_concepts_overhaul.py tests/test_concepts_pipeline_investigation_fixes.py tests/test_concept_promotion_pipeline.py tests/test_pass4_gate_concept_layer.py tests/test_concept_validate_prompt.py tests/test_concept_validate_swarm.py tests/test_concept_generate_prompt.py tests/test_concept_generate_swarm.py tests/test_concept_generate_dedup.py tests/test_concept_generate_grounding.py tests/test_concept_synthesizer.py tests/test_concept_clustering.py tests/test_concept_store_v2.py tests/test_concept_store_save_many.py tests/test_concept_store_directory.py tests/test_antibodies.py tests/test_phase129_dev_leak_regression.py tests/test_intent.py -q` (`287 passed`). |

### Phase 1 empirical verification summary across four live repositories

1. **`PowerMateReborn` (`6955793f-d824-4e1c-8cb6-417a08bd6669`, 24 files after adding `**/*.swift` and excluding `**/.runprep/**` + `**/.sourceprep/**`):**
   Went from `5` active concepts (including `SPARKLE_SETUP.md` key-hygiene boilerplate and raw `grep` strings, while rejecting hardware transport vs. gesture isolation) to **`9` active `.swift`-anchored concepts** (`2` T3 + `7` T2: dynamic `dlopen`/`dlsym` resolution of private `DisplayServices`/`IOAVService`, centralized USB raw-state vs. BLE firmware-timed gesture normalization in `PowerMateManager`, `pthread_sigmask` + `DispatchSourceSignal` async-signal deadlock avoidance, exit gamma restoration, `CustomModeEngine` singleton separation, tiered audio fallback, cached DDC VCP writes, template menu-bar icons, isolated unit-tested BLE protocol decoder), **`2` `triage_pending`**, **`10` archived boilerplate/refuted claims** (catching `Package.swift` `from: "2.5.0"` vs. `.exact("2.5.0")` and fixed-screen `OSDOverlay` coordinates), and **`8` active `.swift`-watching antibodies**.
2. **`Haloysius` (`d4171fe2-5c5d-40b2-85b8-366ae0e58d98`, 536 module rationales):**
   Went from `11` active (`0` T3) and `0` antibodies to **`20` active concepts** (`4` T3 + `16` T2: authority-free `disagreement` metering, subtractive optional-import `None` degradation, physical per-persona storage isolation, `recall_fence.py` self-reingestion prevention, regex-only `directives.py` guard stacking, write-time provenance enforcement, salted `eventlog.py` commitments, fail-early `no-model-defaults` policy, language-neutral conformance vectors), **`5` `triage_pending`**, and **`42` code-watching antibodies** (`0` `.md`-targeted).
3. **`Halbert` (`aaa78a44-239a-40ab-b27d-1dfff69f1fe7`, 2,000 module rationales, 830 modules):**
   Went from `12` active (including 2 `sites/archive/web-v2` marketing archive concepts and `.handoff`/`ownerFixtures` anchors) and `0` antibodies to **`17` active concepts** across `continuity`, `packages/design-system`, `vision`, `persona`, `model`, `rag`, `tools`, `backup`, `federation`, and `security` (`0` `sites/archive` concepts), **`2` `triage_pending`**, and **`14` code-watching antibodies** (`0` `.md`-targeted).
4. **`SourcePrep` (`f1636374-abc6-410d-99ee-822120379e79`, 2,000 module rationales, 764 modules):**
   Ran incremental Stages 1-12 + full Stage 13 + fast 55s Pass 2+3 regeneration, producing **`16` active code-anchored concepts**, **`9` `triage_pending`**, **`12` archived**, and **`48` code-watching antibodies** (`0` `.md`-targeted), with clean `prep_search` precision.

---

## 4. Candid critique of current post-Phase-1 output: why it is still not good enough

Small and medium focused codebases (`PowerMateReborn`, `Haloysius`) now look fairly strong because almost every module in a 15-to-80-file repo sits close to the core domain. **On a sprawling 2,400-file monorepo like `SourcePrep`, however, the active concepts still fail the "smartest pass in the pipeline" test.**

Here are all 16 active `SourcePrep` concepts currently in `prep_concepts.db`, graded candidly from the perspective of a senior engineer or founder reading the Concepts panel:

### Verbatim current 16 active `SourcePrep` concepts

| # | Current active title | Anchors | Honest grade |
| :--- | :--- | :--- | :--- |
| 1 | `Cloud LLM concurrency ceiling lock` | `scheduler.py`, `concurrency_store.py`, `compute.py` | **Good** (system-seeded, clear operational rule). |
| 2 | `Shared bounded ThreadPoolExecutor replaces per-stage pool creation to prevent thread accumulation` | `thread_pool.py`, `scheduler.py` | **Good**, though narrow (one piece of the concurrency story). |
| 3 | `Audit analyzers are pure graph traversals to keep the LLM synthesizer deterministic` | `circular_deps.py`, `dead_code.py`, `hub_bottlenecks.py` | **Good** — real two-tier AutoAudit design principle. |
| 4 | `Offline Ed25519 validation decouples license enforcement from vendor API availability` | `licensing.py`, `lemon_squeezy.py`, `routers/license.py` | **Good** — clear product/architecture tradeoff. |
| 5 | `Model-locality gates enforce that each LLM call only sees the source bundle for its own cluster` | `subsystem_worker.py`, `bundle.py`, `coordinator.py` | **Decent**, though framed narrowly around `archeology/`. |
| 6 | `DOM-vs-API truth comparison catches UI state drift without coupling tests to implementation` | `tools/playwright_smoke.py`, `tools/phase145_uat/invariants.py` | **Borderline** — useful testing invariant, but about a test harness rather than core product runtime. |
| 7 | `Panel registry separates dashboard metadata from component implementation to allow runtime reordering` | `panelRegistry.ts`, `BuildCard.tsx`, `IndexStats.tsx` | **Mediocre** — standard React registry pattern, not a defining system insight. |
| 8 | `Checkpoint snapshots are taken BEFORE destructive stages rather than after successful ones` | `pipeline_checkpoint.py`, `pipeline_journal.py` | **Mediocre** — obvious backup ordering, and Validate noted call-site ordering is not enforced in `pipeline_checkpoint.py`. |
| 9 | `Concept synthesis, clustering, and dedup are separate pipeline stages to keep the LLM call surface auditable` | `concept_synthesizer.py`, `concept_clustering.py`, `concept_generate_dedup.py` | **Too narrow** — describes 3 internal helper files of Stage 13, not SourcePrep as a system. |
| 10 | `Header parsing is split into provider-specific adapters to isolate rate-limit semantics` | `discovery/base.py`, `openai_discovery.py`, `anthropic_discovery.py` | **Fragmented micro-detail** — adapter pattern boilerplate; belongs merged into one concurrency-discovery concept. |
| 11 | `The no-op discovery adapter preserves the Phase A soft cap as a safety bound when provider rate-limit headers are absent` | `noop_discovery.py`, `discovery/base.py` | **Bad (jargon + micro-trivia)** — `"Phase A soft cap"` is unintelligible to anyone without that PR's history, and `noop_discovery.py` is a 30-line fallback class. |
| 12 | `Reflexion verification compares LLM edge-form claims against the physical parser edge graph` | `reflexion_verifier.py`, `archeology/models.py` | **Too specific** — describes one helper class inside `archeology/`. |
| 13 | `The health aggregator is read-only to prevent dashboard queries from competing with pipeline journal writes` | `pipeline/health.py`, `pipeline_journal.py` | **Too specific** — saying a `collect_*` read function doesn't write to the journal is minor module hygiene. |
| 14 | `Dev-only settings pages are gated at build time rather than runtime to prevent shipping developer toggles` | `devGate.ts`, `DevToggles.tsx`, `DeepAnalysis.tsx` | **Bad (UI flag trivia)** — `import.meta.env.DEV` gating on two settings tabs is not a core concept of SourcePrep. |
| 15 | `S3 credentials are injected as Modal secrets rather than baked into the GHCR image to keep the image reusable` | `public/sourceprep-deploy/modal/modal_adapter.py` | **Bad (peripheral deploy trivia)** — standard container secret hygiene in an auxiliary deploy script. |
| 16 | `Each web app owns its 404 page to preserve site-specific navigation context` | `websites/apps/*/src/app/not-found.tsx` | **Terrible (leaf trivia)** — four `not-found.tsx` 404 pages taking one of 16 top-level concept slots in an AI code-intelligence engine. |

### Meanwhile, look at the foundational `SourcePrep` pillars that are completely missing

A senior engineer joining `SourcePrep` needs to grasp five macro architectural concepts on Day 1. **Zero of these five appeared in the 16 active concepts above:**

1. **Three-tier, 15-stage progressive pipeline (`fast_sync` -> `deep_enrichment` -> `finalize`):**
   Stages 1-5 (`structural`, `inferred_edges`, `catalogue`, `validation`, `knowledge`) run deterministic AST/graph extraction and initial embeddings in seconds so search and impact analysis work immediately; Stages 6-10 run asynchronous LLM epistemic enrichment and module synthesis; Stages 11-15 synthesize repo-wide Atlas, Rules, Concepts, AutoAudit, and Antibodies.
2. **Canonical Stage-1 `Changeset` drives incremental invalidation:**
   Stage 1 computes one atomic `changeset.json` (`added`, `modified`, `deleted` files) injected into downstream workers so stages share one invalidation boundary rather than independently hashing files on disk.
3. **Dual-index hybrid retrieval (`CodeIndex` + `KnowledgeIndex`) composed with orthogonal Scopes, Roles, and LOD:**
   SourcePrep maintains both a literal/prose chunk index (`CodeIndex`) and an enriched symbol/module graph index (`KnowledgeIndex`), and composes three orthogonal axes at query time — trace graph, role projection, and named file scopes — with token-budgeted Level-of-Detail (`LOD`) assembly.
4. **Daemon-centric state and model ownership with thin client surfaces:**
   The long-lived FastAPI daemon (`server.py`, port `8400`) is the sole owner of SQLite stores, the LLM concurrency scheduler, and the process-wide singleton CoreML `NativeEmbedder` (`InferenceSession`), while the CLI, React dashboard, VS Code extension, and `prep mcp` stdio server act as thin HTTP clients/proxies to prevent CoreML memory duplication and SQLite lock contention.
5. **Hybrid Rust deterministic engine + Python LLM swarm orchestration:**
   CPU- and graph-intensive work (tree-sitter AST parsing, inferred edges, graph validation, rule generation, antibody evaluation) runs on deterministic Rust/CPU queues (`QueueType.RUST`), while Python coordinates adaptive-concurrency LLM fan-out swarms and HTTP/MCP APIs.

### Auxiliary UX visibility note

Even for the improvements already achieved in Phase 1, 17 other registered projects in `~/.local/share/sourceprep/prep_concepts.db` (`DebateHaus`, `Halley`, `HomeColab`, `SkyPath`, `Applivation-Android`, etc.) still hold pre-overhaul rows from May–November until Stage 13 is re-run on them. Browsing those projects in the dashboard today will still display old pre-overhaul output.

---

## 5. Root-cause diagnosis: why the current prompt and pipeline architecture produce micro-trivia

Four structural flaws in Pass 1 -> Pass 2 -> Pass 3 explain every bad output in Section 4:

### 5.1 `SYNTH_SYSTEM_PROMPT` optimizes for "hostile-reviewer falsifiability" instead of architectural altitude

`SYNTH_SYSTEM_PROMPT` (`src/prep/core/concept_synthesizer.py:581-747`) was written during Phase 125 around confidence calibration (`ordinal ECE`) and hostile-reviewer falsification:
- Every candidate must quote 1-3 spans, populate `counter_evidence`, write a 1-sentence `falsification` code invariant (`<= 180 chars`), and survive a hostile-reviewer downgrade scan.
- **Perverse incentive:** What claims are easiest to prove beyond doubt from a 45-line code slice with zero counter-examples? **Tiny, self-contained leaf facts** (`"All four not-found.tsx files render distinct links"`, `"modal_adapter.py passes modal.Secret.from_name('prep-s3-creds')"`, `"devGate.ts checks import.meta.env.DEV"`).
- Conversely, a macro architectural truth spanning 15 files (`fast_sync -> deep_enrichment -> finalize` across `stages.py`, `orchestrator.py`, `workers/__init__.py`, and `search.py`) cannot be proven from a single 45-line slice without risking a hostile-reviewer downgrade. Under this prompt, the model systematically avoids big-picture synthesis and retreats into pedantic 1-to-2-file trivia.

### 5.2 Generate is fed a bottom-up microscope view with a truncated 3K-char Atlas and zero graph centrality

Look at what `build_generate_user_prompt()` (`src/prep/core/concept_generate_prompt.py:152-270`) actually puts in front of each Generate worker:
1. **`atlas_summary` is truncated at `3,000` characters** (`concept_synthesizer.py:314`). On `SourcePrep` or `Halbert`, 3,000 characters is barely the introductory overview; all 11 per-segment Atlas documents and Stage 14's `ARCHITECTURE_ANALYSIS` are discarded.
2. **`module_summaries` takes the first `30` unsorted lines of `trace_modules.jsonl`** (`concept_generate_prompt.py:198`) out of 764 modules — an arbitrary 4% sample in JSONL write order, completely ignoring module size or graph centrality.
3. **Pass-1 `module_rationale` rows carry no graph-centrality signal (`in_degree` / cross-subsystem fan-in):**
   Pass 1 (`concept_seeder.py`) visits one module cluster (2-4 files) per worker and emits local rationales. When `load_grounding()` samples across folders (`websites/apps`, `public/sourceprep-deploy`, `src/prep/core`, `src/prep/services/pipeline`), a Pass-1 row about `not-found.tsx` (`in_degree = 0`, imported by nothing in the repo) is presented to Generate at the exact same weight as `pipeline/orchestrator.py` or `mcp/server.py` (imported across dozens of modules).

### 5.3 Validate checks *"Is this true in that file?"* — never *"Is this important enough to be a project concept?"*

`VALIDATE_SYSTEM_PROMPT` (`src/prep/core/concept_validate_prompt.py:49-139`) evaluates one candidate per LLM call and grades only **factual support** (`T3` / `T2` / `T1` / `REJECT`).
- Because `websites/apps/*/not-found.tsx` really does have four custom 404 files, and `devGate.ts` really does check `import.meta.env.DEV`, Validate confirms both facts in `DETERMINISTIC SOURCE VERIFICATION` and awards `T2 -> status='active'`.
- Nowhere does Validate ask: *"If a senior engineer only gets 15 concepts to understand this entire 2,400-file system, does a 404 page or a dev-settings flag belong at the project-concept altitude, or is it a leaf detail that belongs in file/module docs?"*

### 5.4 Siloed category fan-out with no cross-candidate Editorial Curation pass

In Pass 2 (`concept_generate_swarm.py`), 3 parallel workers (`intent`, `rules`, `implementation`) generate candidates independently without seeing each other's drafts. `dedupe_swarm_outputs()` only collapses items with high anchor/token overlap, and Pass 3 validates each survivor in isolation.
- **No holistic synthesis:** Nothing ever looks at the full list of 20-30 validated survivors together to notice that four separate items (`Cloud LLM concurrency ceiling lock`, `Shared bounded ThreadPoolExecutor`, `Header parsing provider adapters`, `No-op discovery Phase A soft cap`) are fragments of **one** cohesive concurrency-control architecture that should be consolidated into 1-2 crisp concepts.
- **No editorial voice / jargon scrubber:** Internal historical labels copied from docstrings and phase notes (`"Phase A soft cap"`, `"Phase 25B"`, `"REAUTH-1"`, `"MEM-03"`) pass straight into user-facing titles instead of being rewritten into plain, self-contained engineering English.

---

## 6. Phase 2 implementation plan: making Concepts the smartest pass in the pipeline

With single-stage Pass 2+3 regeneration now running in ~55 seconds on `SourcePrep` and `Halbert` (and ~30 seconds on `PowerMateReborn`), we can implement and dogfood the prompt and synthesis redesign in rapid iterations.

```mermaid
flowchart TD
    Upstream["Upstream Artifacts<br/>• Full Root + Segment Atlases<br/>• trace_edges.jsonl Centrality (in_degree + cross-subsystem fan-in)<br/>• Top-Centrality trace_modules.jsonl<br/>• Hub Source Code Slices + Filtered Module Rationales"] --> P2["Pass 2: Generate Swarm (3 Architectural Lenses)<br/>Staff-Engineer Mental Model Prompt<br/>(Spine, State Authority, Load-Bearing Invariants, Tradeoffs)"]
    P2 --> Dedup["Deterministic Paraphrase & Anchor Dedup"]
    Dedup --> P3["Pass 3: Validate Swarm (Dual-Axis Gate)<br/>Axis 1: Factual Support (VERIFIED_CODE / VERIFIED_DESIGN / PARTIAL / REFUTED)<br/>Axis 2: System Altitude (core_pillar / subsystem_rule / leaf_detail)"]
    P3 -->|Drop REFUTED + demote leaf_detail| P35["Pass 3.5: Editorial Curator & Consolidator (Single Whole-Board LLM Call)<br/>• Merges fragmented micro-concepts into cohesive pillars<br/>• Strips internal Phase/ticket jargon into plain English<br/>• Ranks & caps to top 8-18 concepts by repo complexity"]
    P35 --> Store[(prep_concepts.db<br/>active + triage_pending)]
    Store --> Consumers["Consumers<br/>• Dashboard Concepts UI<br/>• prep() & prep_concepts MCP<br/>• prep_search [active concepts]<br/>• Stage 15 Code Antibodies"]
```

### Workstream A — Macro architecture + trace-graph centrality in `load_grounding()`

**Target files:** `src/prep/core/concept_synthesizer.py`, `src/prep/core/concept_generate_prompt.py`

1. **Compute structural centrality from `trace_edges.jsonl` and `trace_nodes.jsonl`:**
   - Add `compute_file_centrality(idx_dir: Path) -> dict[str, FileCentrality]` returning, for each repo-relative file:
     - `in_degree`: number of distinct incoming file-to-file import/call/type edges.
     - `importing_subsystems`: count of distinct `_code_subsystem_bucket()` subsystems importing this file (separates true cross-cutting hubs like `stages.py`, `orchestrator.py`, `concept_store.py`, `mcp/server.py`, `changeset.py` from files only imported by their own sibling test).
     - `out_degree`: outgoing structural dependencies (identifies top-level orchestrators/entrypoints like `server.py`, `cli.py`, `workers/__init__.py`, `App.tsx`, `main.swift` that have high `out_degree` even when `in_degree` is low).
2. **Feed full macro Atlas context instead of a 3K-char truncation:**
   - Expand `atlas_summary` budget from `3,000` chars to `12,000` chars of root `atlas.json` content, plus compact architecture summaries from per-segment Atlas files (if `atlas_segments_manifest.json` exists) so every worker sees the complete system map before reading any module detail.
3. **Rank `module_summaries`, `rationale_clusters`, and `source_slices` by centrality and filter `in_degree == 0` peripheral leaves:**
   - Sort `g.module_summaries` by `(cross_subsystem_importers, total_in_degree + entrypoint_out_degree, code_file_count)` descending and pass the top `40` hub modules (with centrality badges, e.g. `[hub: imported across 7 subsystems, 14 files]`) into `build_generate_user_prompt`.
   - Filter out `module_rationale` rows whose anchors all have `in_degree == 0` AND `out_degree <= 2` (isolated leaf pages like `not-found.tsx`, standalone deploy wrappers like `modal_adapter.py`, dev-toggle pages like `DevToggles.tsx`) from seeding Pass-2 cross-cutting concepts. Those rows remain intact in `prep_concepts.db` as `kind="module_rationale"` for local file/rationale queries, where they belong.
   - Ensure at least half of `g.source_slices` are allocated to the top central hub and orchestrator files (`stages.py`, `orchestrator.py`, `changeset.py`, `server.py`, `mcp/server.py`, `search.py`, etc.) rather than peripheral files.

### Workstream B — Rewrite `SYNTH_SYSTEM_PROMPT` around a Staff-Engineer Day-1 Mental Model

**Target files:** `src/prep/core/concept_synthesizer.py`, `src/prep/core/concept_generate_grounding.py`, `src/prep/core/concept_generate_prompt.py`

1. **Reframe what a Concept is (altitude first, verification second):**
   Replace the Phase 125b hostile-reviewer / micro-falsification opening of `SYNTH_SYSTEM_PROMPT` with a clear architectural mission:
   - *"Imagine onboarding a staff engineer who must modify this codebase safely today and only has time to read 10-15 concepts. Each concept must explain a load-bearing pillar of how the system actually works across subsystems — NOT a local implementation detail of one helper class or page."*
   - Structure candidate discovery around four high-value lenses:
     1. **Execution & Pipeline Spine:** How work, requests, or data flow across major stages/processes, and why the stages or processes are split that way (e.g., fast synchronous paths vs. background enrichment; daemon vs. thin clients; native/Rust vs. higher-level orchestration).
     2. **Source of Truth & State Authority:** Which store, state machine, ledger, or artifact owns canonical truth (for invalidation, permissions, UI state, or persistence), and which layers are read-only projections, caches, or masks.
     3. **Cross-Cutting Invariants & Failure Boundaries:** Non-obvious rules spanning multiple modules where a naive edit causes deadlocks, memory blowups, protocol corruption, policy bypasses, or stale state.
     4. **Deliberate System Tradeoffs:** Major architectural choices where the system consciously traded one property for another (and what constraints that choice imposes on future code).
2. **Add the Leaf-Trivia Ban ("The Deletion Test"):**
   - *"Apply the Deletion Test before emitting any candidate: if deleting or rewriting the anchored file(s) would only affect one isolated UI page (e.g. a 404 page or settings tab), one auxiliary deployment/CI wrapper, one provider fallback shim, or one test helper without altering how the rest of the system operates, DO NOT emit it. Local details belong in `module_rationale`, never here."*
3. **Add the Plain-English / Zero-Internal-Jargon Rule:**
   - *"Write for an intelligent engineer reading cold with zero knowledge of this team's commit history. NEVER include internal phase numbers (`Phase 145`, `Phase A`, `Phase 25B`), internal ticket/rule codes (`MEM-03`, `REAUTH-1`), or unexplained project slang in `title` or `refined_content`. Translate historical notes into timeless engineering prose: state clearly (1) what the architectural rule or design is, (2) why the system works that way, and (3) which core modules embody it and what breaks if violated."*
4. **Keep concrete `anchors` and `falsification` (`code_evidence`) without punishing macro architecture:**
   - Require `>= 2` real code anchors from central modules and a concise 1-sentence `falsification` naming the concrete classes, state machines, stage definitions, or API boundaries that implement the pillar across those files — explicitly permitting multi-file structural evidence (`"StageId and pipeline_orchestrator partition 15 stages into fast_sync, deep_enrichment, and finalize groups"`) rather than demanding single-file negative grep tricks.

### Workstream C — Add `altitude` axis (`core_pillar` | `subsystem_rule` | `leaf_detail`) to Validate

**Target files:** `src/prep/core/concept_validate_prompt.py`, `src/prep/core/concept_validate_swarm.py`

1. **Extend `ValidationVerdict` JSON schema with `altitude`:**
   ```json
   {
     "counter_evidence": "...",
     "falsification": "...",
     "altitude": "core_pillar" | "subsystem_rule" | "leaf_detail",
     "rationale": "...",
     "verdict": "T3" | "T2" | "T1" | "REJECT"
   }
   ```
   - `core_pillar`: Defines system-wide execution flow, process/daemon topology, primary data/index architecture, state authority, or a cross-subsystem security/concurrency contract.
   - `subsystem_rule`: Governs a major multi-file subsystem (`continuity`, `design-system`, `pipeline/scheduler`, `AutoAudit`) with non-obvious action-shaping consequences.
   - `leaf_detail`: True in code, but scoped to a single helper class, isolated UI page/404 route, build/dev flag, deploy secret wrapper, or standard framework idiom.
2. **Pass anchor centrality stats into `DETERMINISTIC SOURCE VERIFICATION`:**
   - Show Validate the exact graph centrality of each candidate's anchors (`e.g. not-found.tsx: in_degree=0, importing_subsystems=0 [LEAF]` vs `orchestrator.py: in_degree=29, importing_subsystems=5 [CORE HUB]`) so Validate has objective structural proof of whether a candidate sits at the core or periphery.
3. **Deterministic altitude gating in `validate_concepts_swarm()`:**
   - Candidates with `altitude == "leaf_detail"` are never promoted to `status="active"`: archive them (`status="archived"`) even when `verdict` is `T2`, preventing factually true leaf trivia from occupying active concept slots.

### Workstream D — Add Pass 3.5: Whole-Board Editorial Curator & Consolidator

**Target files:** new `src/prep/core/concept_editorial_curator.py`, wired into `src/prep/services/pipeline/workers/__init__.py` between `validate_concepts_swarm` (Pass 3) and `run_pass4_gate` (Pass 4).

1. **Why a single post-Validate curator call changes everything:**
   Validate runs N isolated per-candidate workers (`save=False` when chaining into Pass 3.5). Once Validate filters out hallucinations (`REJECT`), unverified guesses (`T1 -> triage_pending`), and leaf trivia (`leaf_detail -> archived`), we are left with ~15-35 verified `T2`/`T3` survivors. That entire survivor list (~15K-25K chars) plus the root Atlas overview easily fits inside **one single LLM call** (`curate_validated_concepts`).
2. **Responsibilities of `curate_validated_concepts()`:**
   - **Consolidate fragmented siblings:** Merge 2-4 micro-concepts that describe facets of the same mechanism (for example, merging AIMD ceiling persistence + provider rate-limit header adapters + no-op soft-cap fallback + shared `llm_pool` into 1-2 cohesive concurrency-architecture concepts while unioning their verified code anchors and keeping the highest validated tier).
   - **Editorial clarity rewrite (strictly grounded to the validated facts):** Strip any surviving internal phase numbers (`Phase NN`, `Phase A`), ticket codes, or awkward academic phrasing from titles and bodies. Enforce a consistent, high-signal structure:
     - **Title (`<= 85 chars`):** Clear, jargon-free architectural statement (understandable cold).
     - **Body (`2-4 sentences`):** Sentence 1 states the architectural mechanism/boundary; Sentence 2 explains *why* that design or tradeoff exists; Sentence 3 states what an engineer or agent modifying those modules must preserve.
   - **Importance ranking & target budget:** Order concepts from most foundational (`core_pillar`) to specialized (`subsystem_rule`), capping `active` concepts to an intentional budget (`6-10` for small repos `< 50` files; `12-18` for large repos) and demoting excess lower-ranked subsystem items to `triage_pending` rather than padding `active` to 30+.
   - **Preserve `provenance="system"` and `user_edited=1` concepts untouched**, while letting the curator see system concepts in its context so it does not emit redundant duplicates of `"Cloud LLM concurrency ceiling lock"`.
   - **Fail-open safety:** If the single curator LLM call times out or fails JSON parsing, fall back cleanly to Validate's uncurated `save_dicts` so Stage 13 never loses validated output.

### Workstream E — Re-evaluating Pass 1 (`concept_seeder.py`) cost and role

Once Workstreams A–D are verified:
- Evaluate whether Pass 1 (`seed_concepts_swarm`, 800 LLM calls / 14 minutes on large repos) still needs to run on every module during initial builds, or whether `trace_modules.jsonl` (Stage 8 `clustering` summaries) + `trace_epistemic.jsonl` (Stage 6/9 enrichment) already capture 90% of per-module rationale — allowing Pass 1 either to filter `MIN_SWARM_MODULE_FILES >= 3` / skip `in_degree == 0` doc/leaf clusters (cutting Pass-1 runtime by 60-70%) and stop emitting orphan `concept_questions` (`questions_created`) until an interactive question workflow actually exists.

---

## 7. Concrete dogfooding scorecard and verification protocol for the next session

When implementing Phase 2, do not judge success merely by unit-test counts or tier distributions. Run the fast ~55-second Pass 2+3+3.5 regeneration on `PowerMateReborn`, `SourcePrep`, and `Halbert`, print **every single active concept title and paragraph verbatim**, and check against these six acceptance criteria:

1. **Foundational pillar recall on `SourcePrep` (zero prompt hardcoding):**
   Without mentioning any SourcePrep-specific architecture in prompts, at least **4 of the 5** core `SourcePrep` pillars in Section 4 (`3-group / 15-stage pipeline split`, `Stage-1 Changeset invalidation`, `Dual CodeIndex + KnowledgeIndex retrieval with orthogonal Scopes/Roles`, `Daemon-owned SQLite/scheduler/singleton embedder + thin MCP/CLI clients`, `Hybrid Rust deterministic core + Python LLM swarms`) emerge naturally in the active set.
2. **Zero leaf-file trivia in `active`:**
   Zero active concepts on `SourcePrep` about `not-found.tsx`, `modal_adapter.py`, `devGate.ts`, `SECURITY.md`, or `Phase 145`/`Phase 154` doc conventions; zero active concepts on `Halbert` from `sites/archive/` or single-route UI boilerplate.
3. **Zero cryptic internal phase/ticket jargon in titles:**
   Zero active concept titles matching `Phase \d+`, `Phase [A-Z]`, `MEM-\d+`, `REAUTH-\d+`, or similar internal PR shorthand across `SourcePrep`, `Halbert`, `Haloysius`, and `PowerMateReborn`.
4. **Consolidation over fragmentation:**
   At most 1-2 cohesive active concepts per subsystem mechanism (no 3-4 overlapping concurrency-adapter or menu-bar-icon variations).
5. **Cold readability test:**
   Every active concept title + 2-4 sentence body reads like clear, senior-engineer architecture documentation that makes complete sense on first read without opening another doc to decode terminology.
6. **Batch refresh of remaining served projects (once scorecard passes):**
   After `PowerMateReborn`, `SourcePrep`, and `Halbert` pass Criteria 1-5, run fast Pass 2+3+3.5 regeneration + Stage 15 `antibodies` across the user's other active served projects (`Halley`, `DebateHaus`, `HomeColab`, `Applivation-Android`, etc.) so every project visible in the dashboard reflects the new Concepts engine.
