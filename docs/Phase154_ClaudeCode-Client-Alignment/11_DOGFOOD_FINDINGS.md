# Dogfood findings

Phase 154 · reference · 2026-11-17 · [index](README.md)

Every observation the Phase 154 review made while using SourcePrep's own MCP tools, on two registered projects: open-claude-code (OCC, project id `4c7c7f1f-35c5-4ca1-92c5-db26d038de2a`) and SourcePrep itself (`f1636374-abc6-410d-99ee-822120379e79`). Defect IDs (C1-C3, H1-H2, M1-M26), fix-first numbers (#1-#15) and opportunity sections (5.1a and so on) are the canonical ones from [SUMMARY.md](SUMMARY.md). SUMMARY's section 4.4 low list carries no numbers; this document cites its items by the L1-L22 numbers that [08_DEFECTS_MEDIUM_LOW.md](08_DEFECTS_MEDIUM_LOW.md) gives them, and the items under opportunity 5.4 by the 5.4.1-5.4.6 numbers in [09_OPPORTUNITIES.md](09_OPPORTUNITIES.md). Verifier verdicts are cited as "ledger: cluster/id" from [13_VERIFICATION_LEDGER.md](13_VERIFICATION_LEDGER.md). The index-dogfood findings below are numbered DF1-DF16, and the graded probe queries DQ1-DQ19 (DQ1-DQ17 on OCC, DQ18-DQ19 on SourcePrep); both sets of numbers are local to this document. Q-numbers (Q1-Q139) are the questions in [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md).

## Sources

The findings come from five places.

- The index-dogfood reader, one of the eleven first-wave readers described in [01_METHOD.md](01_METHOD.md). It counted OCC's real module graph by script, compared it with OCC's `.sourceprep/` files, graded 19 tool calls against the source, and traced each failure to code. Its raw output is `index_dogfood` in the research input `dogfood.json`, which lived in the session scratchpad and, like the rest of the raw agent output, is not committed (see [01_METHOD.md](01_METHOD.md)).
- Dogfood notes written by the other first-wave readers (core-loop, models-cost, mcp-client, extensibility-security, archive-decompiled, release-provenance, sp-mcp-surface, sp-distribution and sp-llm; the claude-code-facts reader left none) and by the nine second-wave verifiers.
- The five `prep_observe` records saved at the end of the review, and the two saved later the same day to correct and complete them (see "Saved observations").
- The `mcp_tool_call` rows of `~/.local/share/sourceprep/audit_log.db`, read read-only with the WAL included while this document was written. The review's calls fall between 15:02 and 16:04 UTC on 2026-11-17. Times in this document are UTC unless marked local.
- Spot checks made while writing: every cited SourcePrep line re-read at HEAD (code identical to `24e7bac9`), OCC's `.sourceprep/` JSON files re-counted, the project registry (`registry.db`) and the observation store (`prep_observations.db`) read read-only, and one probe call, described under "Errors and timeouts".

## Corrections to the summary

The first draft of [SUMMARY.md](SUMMARY.md) made four statements in section 8 that the evidence in this document corrects. SUMMARY section 8 now carries all four corrections; they are kept here so the reasons stay on record, and the evidence for each is in the section named.

1. Docs over code is a scope effect in this review, not demonstrated ranking bias. SourcePrep's registry config sets `included_paths` to exactly two files, `docs/Phase136_Dogfood-fixes/README.md` and `docs/Phase145_Pipeline-UI-Reliability/README.md`. The SourcePrep CodeIndex, built 2026-11-01 16:58, holds those two files and nothing else. They are the two files every failed SourcePrep code search returned. Phase 136 Part 01 stays open on its own May evidence, but this review does not reproduce it, and observation `5a9d139d39b8` records the wrong cause (observation `b60d07cccd90` corrects it). See "SourcePrep code searches returned the same two planning docs".
2. The `clientinfo ✗` term is not shown to be a camelCase tokenisation miss. The query-terms line reports terms missing from the returned chunks, and `clientinfo` appears in neither indexed file, so the mark is correct. See "Confidence and query-terms lines".
3. The 18-29 line drift on SourcePrep symbol hits is not specific to worktrees. The SourcePrep trace graph was built 2026-11-01 15:31 from the main checkout, and the drift is the edits made since then; a main-checkout session would see the same offsets. What is specific to worktrees is that the session cannot tell which snapshot the index describes. See "Symbol search and LOCATE".
4. The first draft's "one `prep_search` returned `Error:` with an empty body" understated the problem. Sixteen SourcePrep context-mode searches failed after 35 to 91 s with `ReadTimeout` (15) or `ReadError` (1), and the agents saw them as "Connection closed", "Request timed out" or a bare "Error:". A probe made while writing this document timed out the same way while no other MCP tool call was in flight. See "Errors and timeouts".

## Telemetry for the review window

The audit log holds 145 tool calls between 15:02:07 and 16:03:34. Every one came from client name `local-agent-mode-prep (via mcp-remote 0.16.6)`, which is the client M1 says SourcePrep does not recognise. The name is the Desktop Code tab's: the review ran in Code-tab sessions, and these rows are the corroboration [03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md) cites for that identity (CC-61, CC-63). Which connection supplied the compact instructions those sessions displayed is still open (Q25; see "Client behaviour observed during the review").

| Project | `prep` | `prep_search` | `prep_impact` | `prep_observe` | `prep_projects` | Total |
|---|---|---|---|---|---|---|
| OCC | 4 | 51 | 18 | 0 | 0 | 73 |
| SourcePrep | 2 | 50 | 12 | 5 | 0 | 69 |
| No project resolved | 1 | 1 | 0 | 0 | 1 | 3 |

| Error recorded | Count | Which calls |
|---|---|---|
| `ReadTimeout` | 15 | SourcePrep `prep_search` in context mode, nothing else |
| `ReadError` | 1 | SourcePrep `prep_search` in context mode (15:11:26, 35 s) |
| `DaemonError` | 4 | OCC `prep_search` "who imports tools/registry.mjs" twice (`NODE_NOT_FOUND`, 15:13:29 and 15:24:38); OCC `prep_impact` on `scripts/validate-decompile-diff.mjs`, which exists on disk but postdates the index; OCC `prep_impact` on `docs/adr/ADR-001-nightly-verified-release-pipeline.md`, a phantom atlas hub that never existed |
| `ProjectSelectionAmbiguousError` | 2 | The main session's first `prep` call (15:02:08); a verifier's `prep_search` from worktree `wf_382effa5-567-9` (15:52:27) |

| Call class | Calls | Median | Max |
|---|---|---|---|
| SourcePrep `prep_search` that completed with more than 1,000 chars | 16 | 18.1 s | 62.9 s |
| SourcePrep `prep_search` that failed with `ReadTimeout` or `ReadError` | 16 | 67.2 s | 91.4 s |
| OCC `prep_search` that completed with more than 1,000 chars | 33 | 4.0 s | 28.4 s |
| SourcePrep `prep_impact` | 12 | 54 ms | 8.1 s |
| OCC `prep_impact` | 18 | 1.3 s | 33.1 s |

The 1,000-char cut separates context-mode answers from symbol hits, which are a few hundred chars.

Twenty-eight calls carry the `empty` flag: OCC `prep_search` 14, OCC `prep_impact` 9, SourcePrep `prep_search` 5. That count is low. `_result_is_empty` (`src/prep/mcp/server.py:4359-4366`) checks a dict `count`, four list keys (`results`, `dependents`, `observations`, `findings`) and the marker phrases at `server.py:4349-4356`. A `prep_impact` result for direction `all` or `dependencies` goes through `tool_trace_neighbors` and prints `Nodes: 1 | Edges: 0` (`server.py:1846`), which matches none of them. Seven OCC `prep_impact` results that held only the target node were therefore recorded as non-empty: `agent-loop.mjs` (153 chars, twice), `index.mjs` (128 chars, twice), `context-manager.mjs` (276 chars, the 15:28:19 call), `tools/agent.mjs` (248) and `scripts/decompile-and-diff.mjs` (169). With them included, every one of the 16 OCC `prep_impact` calls that did not error reported zero dependents or a lone node. `tools/dogfood_report.py` reads that flag, so its empty-result rate for `prep_impact` under-reports.

Two wider facts from the same log. Across the 2,217 `mcp_tool_call` rows written up to the end of the review (2026-07-20 to 16:03:34 on 2026-11-17), the most common error is `ProjectSelectionAmbiguousError`: 206 calls, 9.3% of all calls, on 47 distinct days. The next are `ReadTimeout` 16, `DaemonError` 15, `ProjectNotServedError` 14 and `ProjectNotFoundError` 11. Fifteen of those sixteen `ReadTimeout` rows are this review's (the count was taken before the probe). Earlier on the same day, a different session issued four parallel `prep_impact` calls at 05:18:44; all four ended AMBIGUOUS, and the session retried them with `project_id` nine seconds later. That is the M2 cost in practice: one wasted round of calls per session start.

The audit row records neither a client version nor a session id (`server.py:4408`; ledger: client-contract/new-3). Calls in this document were attributed to agents by matching query text against the agents' notes.

## OCC: what the index holds against what the code contains

### Ground truth

Counted by script over OCC `v2/src`, which holds 70 `.mjs` ES modules (9,963 lines).

Imports. There are 149 static `import … from` and `export … from` statements: 75 relative (internal) and 74 bare. The 74 static bare specifiers are `path` 22, `fs` 18, `os` 9, `child_process` 8, `crypto` 5, `node:fs` 2, `readline` 2, `react` 2, `ink` 2, plus `ink-text-input`, `ink-spinner`, `node:util` and `node:child_process`. (The dogfood reader's list also folded in the two dynamic bare imports, which add a ninth `child_process` and `@metaharness/router`; recounted while writing.) There are 12 dynamic `import()` calls, 10 of them relative: `index.mjs:49, 134, 136, 215, 225`; `mcp/client.mjs:91, 109, 124`; `tools/agent.mjs:65`; `tools/exit-worktree.mjs:24`. The two bare ones are `optimize/commands.mjs:130` and `optimize/router.mjs:202`. There are 6 `require()` calls.

Graph. There are 84 unique internal module-to-module edges inside `v2/src` (75 from static imports, 9 more that exist only as dynamic imports), and 124 counting `v2/test/test.mjs`, which has 38 static imports from `../src`. Twenty-two src files import at least one internal module; 62 are imported by at least one.

In-degree is flat: at most 3 within src, 4 counting the test file. The in-degree-2 list below is the recount made while writing; the dogfood reader's list left out `ui/commands.mjs`, `tools/enter-worktree.mjs` and `permissions/ssrf-check.mjs`.

- In-degree 3: `optimize/store.mjs`, `tools/cron-create.mjs`, `tools/text-encoding.mjs`, `tools/read.mjs`.
- In-degree 2: `core/agent-loop.mjs`, `tools/registry.mjs`, `permissions/checker.mjs`, `permissions/ssrf-check.mjs`, `core/session.mjs`, `core/checkpoints.mjs`, `core/cache.mjs`, `config/env.mjs`, `telemetry/index.mjs`, `optimize/cascade.mjs`, `optimize/router.mjs`, `core/providers.mjs`, `ui/commands.mjs`, `tools/enter-worktree.mjs`.

The real hubs are fan-out orchestrators, so a hub ranking built on in-degree alone would miss them.

- `tools/registry.mjs`: out-degree 25; `createToolRegistry` at `:61`. Imported by `index.mjs:26`, `tools/agent.mjs:65` (dynamic) and `test.mjs:9`.
- `index.mjs`: out-degree 18; the entry point.
- `ui/commands.mjs`: out-degree 7.
- `core/agent-loop.mjs`: out-degree 4; `createAgentLoop` at `:13`; imports `ContextManager` at `:6`. Imported by `index.mjs:25`, `tools/agent.mjs:11` and `test.mjs:14`.
- `mcp/client.mjs`: out-degree 3, with the transports loaded lazily; class `McpClient` at `:17`. Imported by `index.mjs:31` and `test.mjs:15`.
- `core/context-manager.mjs`: class `ContextManager` at `:16`. Imported by `agent-loop.mjs:6` and `test.mjs:11`.

The paths the atlas lists as hubs, checked against the tree and its history:

- `scripts/last-known-claude-version.txt` exists. It is an 8-byte version string (`2.1.326`), not a hub.
- `docs/adr/ADR-001-v2-architecture.md` exists.
- `.claude/settings.json` does not exist; the repo has no `.claude` directory. It is only mentioned in prose, at `README.md:284` and `:305`, `AGENTS.md:52` and `ADR-001:140`.
- `~/.claude/settings.json` is a home-directory path mentioned in prose (`README.md:306`, `ADR-001:139`), not a repo file.
- `docs/adr/ADR-001-nightly-verified-release-pipeline.md` has never existed in git history. The real file is `ADR-003-nightly-verified-release-pipeline.md` (added in `1681d81`). The README linked to the wrong name at lines 18 and 386 when OCC was indexed; OCC's `0f17b78` (2026-10-11) removed that link, so the phantom survives only in the stale index.

Other files. `archive/open_claude_code/cli.mjs` is 7,656,755 bytes and 195,367 lines. `assets/claude-code-0.2.9.tgz` is 12.4 MB. Two relative specifiers resolve to different files depending on the importer: `./commands.mjs` (`archive/open_claude_code/src/cli/commands.mjs` against `v2/src/ui/commands.mjs`) and `../config/env.mjs` (archive against v2).

### What the index holds

Build. OCC's `trace_manifest.json` is the structural stage manifest of run `run-8757876bee6c`: Rust engine, started 2026-08-26 00:02:11, 0.06 s, `file_errors` empty, `prep_version` "0.1.0". That version string is hard-coded in `src/prep/__init__.py:7` and never changes, so nothing marks the graph as built by an older parser (ledger: indexing/I6).

Nodes. 350 in all: 226 `section` (all from `.md`), 121 `file`, 2 `external_module` (`ext:json`, `ext:sys`) and 1 `symbol` (`main`, `scripts/format-diff-summary.py:6`). The 121 file nodes are 96 `.mjs`, 13 `.md`, 6 `.json`, 3 `.sh`, 1 `.env`, 1 `.py` and 1 `.txt`. The 96 `.mjs` nodes are 69 from `v2/src` (every file except `tools/text-encoding.mjs`, added in `cca6282` on 2026-10-11, so the index is stale), 24 from `archive/open_claude_code/src`, 2 from `scripts` and `v2/test/test.mjs`. Every `.mjs` node has `language: null` and `metadata: {}`.

Edges. 341 in all: `contains` 227, `references` 58, `links_to` 54 and `imports` 2, the two being the Python stdlib edges from `scripts/format-diff-summary.py`. No edge other than `contains` starts at any `.mjs` file, and there are no `calls` edges (ledger: completeness/N8). 94 of the 341 edges (28%; 48 `references`, 46 `links_to`) point at node ids that do not exist:

- `file:.claude/settings.json` and `file:~/.claude/settings.json`, 3 each.
- `file:docs/adr/ADR-001-nightly-verified-release-pipeline.md`, 2.
- `file:docs/adr/.mjs` and `file:node v2/test/test.mjs`, 2 each.
- 38 links such as `file:api/README.md` and `file:getting-started/README.md`, which come from `archive/open_claude_code/docs/README.md` and were resolved against the repo root. That file emits 39 `links_to` edges; only the `../LICENSE.md` link resolves.
- `file:.claude/CLAUDE.md`, 2, which is where the atlas's `CALL CHAINS` line ends.

The pipeline knew most links were bad: line 1 of `pipeline_telemetry.jsonl` reports `md_links_extracted` with `valid_link_count` 4 against `raw_mention_count` 56.

Code-chunk index. `manifest.json` was written 2026-08-26 00:06:57 with `build.mode: "empty_scope"`, `files_total: 0`, `roots: []`, `model: "unknown"` and `count: 0`. `documents.json` is `[]` and `embeddings.npy` is 128 bytes. The manifest's recorded config is the 106-glob default, which includes `**/*.mjs` and `**/*.cjs`. Because the CodeIndex has no documents, `is_loaded()` is false (`src/prep/core/index.py:170-172`), and the search router serves every query from the knowledge index instead (`src/prep/api/routers/projects/search.py:1024-1036`): 241 documents in `knowledge_documents.json`, 122 catalogue and 119 epistemic summaries, embedded with nomic-embed-text-v1.5. That fallback is why OCC's semantic answers were good, as the query grades show.

LLM stages. The LLM stages read the `.mjs` files, but nothing they found reached the graph. `trace_epistemic.jsonl` has 96 `.mjs` records, and the `v2/src` files carry 95 `cross_references`. `trace_augmented.jsonl` has correct `related_files`; for example `index.mjs` maps to agent-loop, registry, checker, settings and cli-args. None of that became graph edges. `trace_inferred_edges.jsonl` has only 6 LLM `calls` edges, all from `.sh` and `.py` files, and two of them point at `last-known-claude-version.txt`, which is why that text file became a hub (DF10).

Include globs. Three sources disagree.

- The registry project config holds the dashboard default: `**/*.md`, `**/*.py`, `**/*.ts`, `**/*.tsx`, `**/*.js`, `**/*.json`. It has no `included_paths` key, `trace.enabled` is false and `auto_rebuild.enabled` is false. The registry row was last updated 2026-09-16.
- `repo_policy.json` lists bash, markdown, md, py, sh and zsh, with `detected_languages` [python, shell] and `marker_files` [].
- The trace and index manifests record the 106-glob `config_manager` default, which includes `.mjs` and `.cjs`.

Which config each pipeline stage reads was not traced.

Exclusions. `archive/open_claude_code/cli.mjs` was correctly excluded by `max_file_bytes` 500000, `archive/open_claude_code/vendor` by `**/vendor/**`, and `rudevolution` by `vendor_scan.auto_excluded`. `.tgz` files are not in the include list, so the decompiled bundle did not pollute the index. The older attempt in `archive/open_claude_code/src` (24 `.mjs`) was indexed with the same weight as v2: `repo_policy.json` `path_roles` give both `archive/**` and `v2/**` role `other` at 0.5 confidence (DF16). `.github/` was excluded by the blanket `**/.*` default (M22).

Staleness. `atlas.json` (2026-08-26) was never regenerated. All 14 OCC pipeline logs from 2026-11-09 to 2026-11-17 (the latest is `pipeline_20261117_133337.log`) report `resume_point: all_complete` with `skip_mtime_cascade: true`, and the atlas stage reported `skipped: true` in August. The live `prep` call on 2026-11-17 still served the August atlas. The catalogue and epistemic summaries that state numbers were checked against the source and are accurate: `context-manager.mjs:11-12` (180000 tokens, 0.80 threshold), `:103` (100-char truncation), `:124` (keepRecent 6), and `agent-loop.mjs:11` (`MAX_TOOL_RECURSION_DEPTH` 50).

### Side by side

| Measure | OCC source | OCC index (built 2026-08-26) |
|---|---|---|
| `.mjs` files | 70 in `v2/src`, 1 in `v2/test`, 24 in `archive/open_claude_code/src` and 23 under `scripts/` today | 96 file nodes (69 + 1 + 24 + 2), all `language: null`, `metadata: {}` |
| Static imports | 149 (75 relative, 74 bare) | 0 from `.mjs`; 2 import edges in the whole graph, both Python stdlib |
| Dynamic `import()` / `require()` | 12 / 6 | 0 / 0 |
| Internal module edges | 84 in `v2/src`; 124 with the test file | 0 |
| Symbols | `createAgentLoop`, `McpClient`, `ContextManager`, `createToolRegistry` and the rest | 1 (`main` in a Python script) |
| Hubs | `tools/registry.mjs` (out 25), `index.mjs` (18), `ui/commands.mjs` (7), `core/agent-loop.mjs` (4), `mcp/client.mjs` (3) | A version-string `.txt`, an ADR, and three phantom paths |
| Entry point | `v2/src/index.mjs` | README and ADR files |
| Tests | `v2/test/test.mjs` | `TESTS: test/ (1 files), test.mjs/ (1 files)` |
| Dangling edges | n/a | 94 of 341 (28%) |
| Code-chunk index | the 121 files the structural stage walked (100 of them `.mjs`, `.sh` or `.py`) under the same 106-glob config | `empty_scope`, 0 files |
| Searchable corpus | n/a | 241 LLM-written summaries |
| Newest file | `tools/text-encoding.mjs` (2026-10-11) | missing |

### OCC compaction, as the dogfood reader found it

For the one mechanism examined in depth, OCC's compaction is two-tier: micro-truncation of old tool results, then a string digest of older messages built from fixed-length slices, with no model call. OCC's own code calls it auto-compaction. In mechanism it does not mirror current Claude Code, which documents compaction, automatic or `/compact`, as a summary of the conversation history and describes no cutting of tool results to their first characters (`context-window.md`, "What survives compaction"; Q17, partly answered). Whether OCC's 80% threshold matches anything upstream is open (Q47); Claude Code's per-model thresholds were not read. The reader graded OCC's fidelity here as partial. The ledger adds that the full compaction keeps the last six messages and can orphan a `tool_result` whose `tool_use` was dropped (ledger: occ-portability/new-3). [04_OCC_ARCHITECTURE_CORE.md](04_OCC_ARCHITECTURE_CORE.md) describes the loop.

## Query grades

Each call was graded against the source: good (right answer first), partial (right files with a wrong or missing part), wrong (a confident wrong answer) or empty (nothing usable). DQ1-DQ17 ran against OCC, DQ18-DQ19 against SourcePrep.

| # | Tool and query | What came back | What was expected | Grade |
|---|---|---|---|---|
| DQ1 | `prep()` with no arguments | The 2026-08-26 atlas: 121 files, 350 nodes, 341 edges, `imports: 2`. Hub files `scripts/last-known-claude-version.txt`, `ADR-001-v2-architecture.md`, `.claude/settings.json`, `~/.claude/settings.json` and `ADR-001-nightly...md`. `TESTS: test/, test.mjs/`. Entry points are README and ADR files. 15 active concepts. | A module map of `v2/src` with fan-out hubs `tools/registry.mjs` (25) and `index.mjs` (18), core modules `agent-loop.mjs` and `mcp/client.mjs`, entry point `v2/src/index.mjs`, tests in `v2/test` | wrong |
| DQ2 | `prep_search` "where is the MCP client implemented" | `v2/src/mcp/client.mjs` (0.716) plus transport-ws, transport-sse and transport-shttp, with accurate summaries (stdio/SSE/WS/SHTTP, pending-request Map, lazy transport import). No line numbers or code. An unrelated CLAUDE.md concept attached. | `mcp/client.mjs:17` class `McpClient`, lazy imports at `:91`, `:109`, `:124` | good |
| DQ3 | `prep_search` "how does context compaction work" | `context-manager.mjs` first (0.715) with accurate details: 180000 tokens, 0.80 threshold, keep 6, 100-char micro-truncation (checked at `:11-12`, `:103`, `:124`). The attached concept claims "defers expensive LLM summarization", which is false: `compact()` at `:124-166` is string truncation. Noise: `cron-create.mjs` and ADR-002. | `context-manager.mjs` `compact()` and `microCompact()`, plus `agent-loop.mjs:114-117` where auto-compaction triggers | partial |
| DQ4 | `prep_search` "who imports tools/registry.mjs" (auto TRACE) | `Error: NODE_NOT_FOUND: Node not found: file:tools/registry.mjs` | `v2/src/index.mjs:26`, `v2/src/tools/agent.mjs:65` (dynamic), `v2/test/test.mjs:9` | empty |
| DQ5 | `prep_search` "who imports v2/src/tools/registry.mjs" | "Total dependents found: 0. No dependents found — this node has no reverse dependencies." | `index.mjs`, `tools/agent.mjs`, `test/test.mjs` | wrong |
| DQ6 | `prep_search` type=symbol "createAgentLoop" | "No symbols found matching: createAgentLoop" | The exported function `createAgentLoop` at `v2/src/core/agent-loop.mjs:13` | empty |
| DQ7 | `prep_search` type=symbol "McpClient" | "No symbols found matching: McpClient" | The exported class `McpClient` at `v2/src/mcp/client.mjs:17` | empty |
| DQ8 | `prep_search` type=symbol kind=class "ContextManager" | "No symbols found matching: ContextManager" | The exported class `ContextManager` at `v2/src/core/context-manager.mjs:16` | empty |
| DQ9 | `prep_search` type=symbol "microCompact" | "No symbols found matching: microCompact" | The `ContextManager.microCompact` method in `context-manager.mjs` | empty |
| DQ10 | `prep_search` type=symbol "main" (positive control) | `main` @ `scripts/format-diff-summary.py:6` | `scripts/format-diff-summary.py:6` `main()`; confirms the symbol pipeline works when the file's language is parsed | good |
| DQ11 | `prep_impact` file_path=`v2/src/tools/registry.mjs` (dependents) | "Total dependents found: 0", "this node has no reverse dependencies" | 3 dependents: `index.mjs:26`, `tools/agent.mjs:65`, `test.mjs:9` | wrong |
| DQ12 | `prep_impact` file_path=`v2/src/core/agent-loop.mjs` direction=all | "Nodes: 1 \| Edges: 0", the file node only | Dependencies `context-manager.mjs` plus 3 other internal imports; dependents `index.mjs:25`, `tools/agent.mjs:11`, `test.mjs:14` | wrong |
| DQ13 | `prep_impact` file_path=`v2/src/index.mjs` direction=dependencies | "Nodes: 1 \| Edges: 0" | 18 internal dependencies, including `tools/registry.mjs`, `core/agent-loop.mjs`, `mcp/client.mjs` and the dynamic `ui/app.mjs` and `ui/repl.mjs` | wrong |
| DQ14 | `prep_search` "where is the main agent loop that streams model responses and executes tool calls" | `agent-loop.mjs` (0.785) with an accurate summary (`MAX_TOOL_RECURSION_DEPTH` 50, checked at `:11`; ContextManager integration; event types), plus `tools/agent.mjs`. `ask-user.mjs` is noise. | `v2/src/core/agent-loop.mjs` `createAgentLoop` | good |
| DQ15 | `prep_search` "how are MCP server tools registered into the tool registry and dispatched" | `registry.mjs` (0.750 and 0.738), `tool-search.mjs` and `read-mcp-resource.mjs`, with accurate descriptions of MCP wrapper registration and ToolSearch wiring | `tools/registry.mjs` `createToolRegistry` and its MCP registration, `tool-search.mjs`, and `index.mjs` wiring the `McpClient` | good |
| DQ16 | `prep_search` "what's in v2/src/permissions" (DISCOVER) | 5 of 6 files (checker, prompt, path-check, ssrf-check, injection-check) with accurate one-line summaries; `sandbox.mjs` missing because of the k=5 cap | All 6: checker, injection-check, path-check, prompt, sandbox, ssrf-check | partial |
| DQ17 | `prep_search` "where is the SSRF check applied before web fetch" | `web-fetch.mjs` (0.773), `ssrf-check.mjs` and `web-search.mjs`, all correct (`web-fetch.mjs:9` and `:40`, `web-search.mjs:12` and `:44`). The attached concept wrongly says SSRF runs in the permission checker before the mode switch. | `web-fetch.mjs:40` `isPrivateHost` check, `web-search.mjs:44`, `permissions/ssrf-check.mjs` | partial |
| DQ18 | `prep_search` (SourcePrep) "where is file extension to language detection for the trace parser" | 2 planning-doc chunks (the Phase 145 README hotspot table and the Phase 136 out-of-scope list). Query terms extension, language, detection and parser all marked missed. | `engine/crates/prep-walker/src/lib.rs:344` `detect_language`, `src/prep/core/trace/utils.py:35`, `src/prep/core/trace/models.py:16` | wrong |
| DQ19 | `prep_search` (SourcePrep) type=symbol "detect_language" | A phantom `_detect_language` `external_module` with an empty path, `LODExtractor._detect_language` (`lod_extractor.py:707`) and `_detect_language` (`trace/utils.py:35`) | Also the Rust `prep_walker::detect_language` (`prep-walker/src/lib.rs:344`) and `prep-engine/src/lib.rs:97`; no phantom node | partial |

Tally: good 4 (DQ2, DQ10, DQ14, DQ15), partial 4 (DQ3, DQ16, DQ17, DQ19), wrong 6 (DQ1, DQ5, DQ11, DQ12, DQ13, DQ18), empty 5 (DQ4, DQ6, DQ7, DQ8, DQ9).

The pattern has one cause per half. Semantic "where is" and "how does" questions on OCC were good because the only corpus was LLM-written summaries that name files and carry correct numbers. Their limits are that they give no line numbers or code (DQ2) and that attached concepts add false claims (DQ3, DQ17; DF15). Every structural question failed (DQ1, DQ4-DQ9, DQ11-DQ13), and all of those trace to DF1: no `.mjs` file was parsed. The positive control (DQ10) shows the symbol pipeline itself works. DQ4 fails a second way: TRACE passes the partial path straight through as a node id (DF13). DQ16 loses a file to the default k=5. DQ18 is the SourcePrep scope problem, and DQ19 shows symbol-search noise and a Rust function the SourcePrep index does not return.

## Index-dogfood findings

Severity is the dogfood reader's rating. Where a verifier re-checked the claim, the ledger verdict and its rating are given too.

| DF | Finding | Severity | Root cause | SUMMARY | Ledger |
|---|---|---|---|---|---|
| DF1 | `.mjs/.cjs/.mts/.cts` missing from the walker's language table | high | `engine/crates/prep-walker/src/lib.rs:349` | M19, #13 | indexing/I1, confirmed, medium |
| DF2 | Pipeline CodeIndex build embeds nothing for unscoped projects | high | `src/prep/services/pipeline/post_flight.py:208` | C2, #2 | indexing/I2, confirmed, critical |
| DF3 | Project include globs and repo-profile detection leave out `.mjs` | high | `src/prep/dashboard/src/hooks/useProjectManager.ts:62`; `src/prep/core/repo_profile.py:413-416` | M19 | indexing/I1 lists the tables |
| DF4 | Relative specifiers keyed globally and resolved from the first importer | high | `engine/crates/prep-graph/src/lib.rs:533`; `prep-parser/src/typescript.rs:726` | M20 | indexing/I3, confirmed, medium |
| DF5 | Dynamic `import()`, `require()` and `var` not extracted | medium | `engine/crates/prep-parser/src/typescript.rs:175-216` | none | not re-checked by a verifier |
| DF6 | Markdown `./sub/file.md` links resolve against the repo root | medium | `engine/crates/prep-parser/src/markdown.rs:357` | M21 | indexing/I4, confirmed |
| DF7 | Reference and link edges kept when the target does not exist | medium | `markdown.rs:175-220`, `:417-447` | M21 | indexing/I4, confirmed |
| DF8 | Persisted atlas never regenerated after generator fixes | medium | `src/prep/core/atlas/generator.py:1728-1753` | M23, #14 | indexing/I6, partially |
| DF9 | Unsupported languages are silent; tools report false certainty | medium | `prep-graph/src/lib.rs:1076-1078`; `server.py:1977` | none | not re-checked |
| DF10 | LLM inferred-edge fallback skips exactly the unparsed files | medium | `src/prep/core/inferred_edges.py:249-253` | none | not re-checked |
| DF11 | Test-directory detection counts file names | medium | `atlas/generator.py:2015-2018` | none | completeness/N3 confirms the symptom |
| DF12 | The extension gap repeats across about two dozen tables | medium | `src/prep/core/trace/models.py:16` and the rest | M19, #13, 5.4.1 | indexing/I1: 24 tables, 22 without |
| DF13 | TRACE intent neither resolves partial paths nor falls back | low | `server.py:1904`, `:4629-4635` | none | not re-checked |
| DF14 | `.tsx` parsed with the plain TypeScript grammar | low | `prep-parser/src/typescript.rs:28` | L20 | indexing/I8, confirmed |
| DF15 | LLM-generated concepts overclaim mechanisms | low | concept generate and validate stages | none | not re-checked |
| DF16 | Directory roles from top-level names only | low | `src/prep/core/repo_profile.py:355-363` | none | not re-checked |

Findings marked "not re-checked" had no verifier. Their code locations were re-read at HEAD while writing this document (for DF15, the OCC code the concepts misdescribe), and the line numbers below are as read there. Full defect write-ups for the IDs that SUMMARY carries are in [07_DEFECTS_CRITICAL_HIGH.md](07_DEFECTS_CRITICAL_HIGH.md) and [08_DEFECTS_MEDIUM_LOW.md](08_DEFECTS_MEDIUM_LOW.md); this section keeps the dogfood view of each.

### DF1. `.mjs`, `.cjs`, `.mts` and `.cts` are missing from the walker's language table

Severity: high (dogfood reader). The verifier confirmed the mechanism and rated it medium, on the grounds that it only bites ESM- and CJS-heavy repos and that default include globs usually exclude these files before the walker sees them (ledger: indexing/I1). SUMMARY: M19, fix-first #13.

Mechanism. `detect_language` in `engine/crates/prep-walker/src/lib.rs:344-370` maps `"ts" | "tsx"` to typescript at `:348` and `"js" | "jsx"` to javascript at `:349`. There is no arm for `mjs`, `cjs`, `mts` or `cts`, and the unit tests at `:469-479` do not cover them. `prep-graph/src/lib.rs:1021` sets each file's language from that function, the parse branch at `:1038` runs only when a language came back, and a file with no language is still counted as parsed (`:1077`). The parser already supports JavaScript: `prep-parser/src/lib.rs:189` routes `"typescript" | "javascript"` to `typescript::analyze`, `typescript.rs:17-19` loads `tree_sitter_javascript`, and `prep-parser/Cargo.toml:18` depends on tree-sitter-javascript 0.23. The walker's own default include globs (`lib.rs:58-88`) leave the four extensions out as well.

Effect. A Node ESM or CommonJS-module repo gets file nodes and nothing else: no symbols, no import edges, no impact data, no structural hubs. A Claude Code user on such a repo is told a file with three importers has "no reverse dependencies" and that a defined class does not exist. Those answers read as facts, which is worse than no answer. In OCC this covers 79% of the stack (the atlas line `STACK: .mjs 79%`).

Evidence. All 96 `.mjs` nodes in OCC's `trace_nodes.jsonl` have `language: null` and `metadata: {}`; the whole graph has 1 symbol and 2 Python stdlib import edges. The graph misses the 149 static imports, the 84 internal edges and symbols such as `createAgentLoop` (`agent-loop.mjs:13`), `McpClient` (`mcp/client.mjs:17`), `ContextManager` (`context-manager.mjs:16`) and `createToolRegistry` (`registry.mjs:61`). Queries DQ1, DQ4-DQ9 and DQ11-DQ13 fail because of it.

Fix. Map `"js" | "jsx" | "mjs" | "cjs"` to javascript and `"ts" | "tsx" | "mts" | "cts"` to typescript, with unit tests. Existing projects will not pick the change up on their own: `prep_version` is a constant "0.1.0" and the resume logic marks the structural stage complete. So stamp a parser and extension-table version into `trace_manifest.json` and force a structural re-parse when it changes (5.4.2). The verifier adds that the include-glob recommendation, the resolver extension and index-file lists, and the `.mts`/`.cts` grammar choice in `typescript.rs` must change at the same time.

### DF2. The pipeline's CodeIndex build embeds nothing for projects that never set a scope

Severity: high (dogfood reader); the verifier confirmed it and raised it to critical, because the effect is a silent wipe of the semantic index after every deep-enrichment run, not just an empty first build (ledger: indexing/I2). SUMMARY: C2, fix-first #2. Line numbers below are the verifier's corrected ones, re-read at `24e7bac9`. The verifier read `orchestrator.py` at `5864bc6e`, where the two `orchestrator.py` lines cited below are numbered one higher (`:3309` and `:5524-5526`).

Mechanism. `PostFlightActions.trigger_code_index_build` (`src/prep/services/pipeline/post_flight.py:185-226`) sets `included_paths = sorted(compute_index_membership(project_id))` at `:208`. `compute_index_membership` (`src/prep/services/project_helpers.py:692-708`) returns the union of `cfg["included_paths"]` and named-scope paths, which is an empty set when the user never set a scope, so the build receives `[]`. `src/prep/core/index.py:405-433` documents the tri-state contract (None embeds everything, `[]` embeds nothing), and `index.py:716-760` then writes an empty index with `mode="empty_scope"` over the previous one. The pipeline reaches this after every deep-enrichment group: `orchestrator.py:3308` calls `_trigger_code_index_build` at `:5523-5525`. No project-creation path writes `included_paths`.

The same failure was fixed once, on the manual build path only. `src/prep/api/routers/projects/build.py:34-58` passes None when neither the `included_paths` key nor a named scope exists, and its comment says the `[]` default "silently neutered prep_search on every freshly-imported project". `git blame` puts those lines in `5822348b` (2026-06-08, "tri-state included_paths + watcher parity"), while `post_flight.py:203-208` comes from `57706547` (2026-04-28) and was never updated. `watch.py:112` reads `cfg.get("included_paths")`, which returns None when the key is absent, but the verifier notes it ignores named scopes, so tri-state is decided three different ways today (build, watcher, and post-flight plus `scope.py:48-50`).

Effect. For a Claude Code user, `prep_search` keeps answering, so nothing looks broken. OCC was rescued by the knowledge-index fallback (`search.py:1024-1036`); a project whose knowledge index is not loaded gets `INDEX_NOT_BUILT` instead.

Evidence. OCC's `manifest.json` was written at 00:06:57.8, right after the knowledge build at 00:06:55, with `empty_scope`, `files_total: 0`, `roots: []` and `model: "unknown"`; `documents.json` is `[]`. The registry config for OCC has no `included_paths` key (confirmed again while writing).

Fix. Move `build.py`'s key-presence and named-scope logic into one helper, for example `project_helpers.resolve_included_paths(project_id, cfg)`, that returns None when the scope was never touched, and call it from `post_flight`, `build.py`, `scope.py` and `watch.py`. Have `prep` and `prep_search` say "code index empty (scope)" when `build.mode == "empty_scope"`, so the state is not silent. The SourcePrep scope finding below argues for going one step further and reporting how many files the scope covers whenever it is narrow.

Caveat. The attribution to `post_flight.py:208` is an inference from timing, `roots: []` and the missing config key. The pipeline logs that would name the CodeIndex trigger for run `run-208c07c06141` were not read, and a different caller could also have passed `included_paths=[]`.

### DF3. Project include globs and repo-profile detection leave out `.mjs`

Severity: high (dogfood reader). Not a separate SUMMARY ID; it is the include-glob half of M19. The verifier's table list for indexing/I1 includes `repo_profile.py:413-416` and `:479-481`.

Mechanism. `src/prep/dashboard/src/hooks/useProjectManager.ts:62` hard-codes the default `include_globs` as `**/*.md`, `**/*.py`, `**/*.ts`, `**/*.tsx`, `**/*.js` and `**/*.json`, and that list is persisted into the project's registry config (OCC's row holds exactly it). `post_flight.py:199` passes the config's `include_globs` to the CodeIndex build. Separately, `src/prep/core/repo_profile.py:413-416` recognises a JavaScript-family project only from a root-level `package.json` (which it records as typescript; `MARKER_FILES` at `:211`; OCC's `package.json` is in `v2/`) or from `.ts`, `.tsx`, `.js` and `.jsx` counts. So OCC's `repo_policy.json` lists `detected_languages` [python, shell] and include globs for bash, markdown, md, py, sh and zsh. `repo_profile.py:481` adds only `**/*.js` and `**/*.jsx` for javascript, and neither `EXT_TO_PRESET` (`:249`) nor `CODE_EXTS` (`:298`) contains `.mjs` or `.cjs`. Meanwhile the 106-glob default in `src/prep/services/config_manager.py:66-67`, which the trace manifest uses, does include `**/*.mjs` and `**/*.cjs`. Three sources of include globs disagree.

Effect. Even with DF2 fixed, a code index built from the registry list would embed no `.mjs` file, and the repo profile would describe OCC as a Python and shell project.

Caveat. OCC's August CodeIndex manifest records the 106-glob config, not the registry's six globs, and the registry row was last updated on 2026-09-16, so which list the August build actually used is not settled. The claim that the code index would still miss `.mjs` after the DF2 fix rests on `post_flight.py:199` reading the registry list as it stands today.

Fix. Make the backend default from `config_manager` the single source of include globs, and have the dashboard fetch it instead of hard-coding a list. In `repo_profile`, count `.mjs`, `.cjs`, `.mts` and `.cts`, and look for `package.json` up to depth 2 so monorepos and `v2/`-style layouts are detected. Add a contract test that every include source is a superset of the canonical extension list.

### DF4. Relative import specifiers are keyed globally and resolved from the first importer only

Severity: high (dogfood reader); the verifier confirmed it at medium (ledger: indexing/I3). SUMMARY: M20.

Mechanism. For every import, `engine/crates/prep-parser/src/typescript.rs:726` (and `:234` for `export … from`) emits the node id `stable_external_module_id(module)`, which is `ext:` plus the raw specifier (`prep-parser/src/lib.rs:163-165`). So `./utils` from every directory shares one node. In `prep-graph`, `resolve_imports` collects every importer of that node but resolves the path relative to the first one only (`engine/crates/prep-graph/src/lib.rs:533`, `ext_importers.get(ext_id).and_then(|v| v.first())`), then rewrites every edge that targets the node to that single file (the rewrite map is filled at `:545` and applied at `:565-584`). If the first importer's resolution fails, every importer stays unresolved. The Python fallback analyzer resolves per file and is correct (`js_analyzer.py:63-79`), but it is not the default engine.

Effect. Edges are silently wired to the wrong file. Collisions concentrate on common basenames (`types`, `utils`, `index`, `client`), which are the files impact analysis most needs to get right. A Claude Code user asking what depends on `src/a/utils.ts` can be shown the importers of `src/b/utils.ts`.

Evidence. OCC has 2 collisions among 136 distinct relative specifiers: `./commands.mjs` (`archive/open_claude_code/src/cli/app.mjs:9` against `v2/src/ui/app.mjs:26` and `ui/repl.mjs:9`) and `../config/env.mjs` (`archive/.../cli/app.mjs:12` against `v2/src/ui/commands.mjs:11`). Once `.mjs` parses, one side of each will point at the wrong file. The verifier measured the effect on SourcePrep's own graph (built 2026-11-01): 39 mis-wired relative JS/TS edges against 1,527 correct ones, including `./types` 11 times, and `packages/ui/src/components/dashboard/index.ts` importing `./IndexStats` wired to a Storybook preview file under `docs/Phase13_Storybook/`.

Fix. Resolve relative specifiers per edge, using each edge's own source directory, either at parse time (`typescript.rs` has the file path) or in `resolve_imports`; or key the external node by importer directory plus specifier. Add a regression test in which two directories each import `./utils` and each resolves to its own sibling.

### DF5. Dynamic `import()`, `require()` and `var` declarations are not extracted

Severity: medium (dogfood reader). Not in SUMMARY's defect list and not re-checked by a verifier. Spot check while writing: `typescript.rs` contains no `require` handling, and its only `call_expression` walk (`:766`, `:849-859`) emits same-file `calls` edges.

Mechanism. `extract_top_level` in `engine/crates/prep-parser/src/typescript.rs:175-216` handles function, generator, class, interface, type-alias and enum declarations, `import_statement` (`:199`), `export_statement` (`:202`) and `lexical_declaration` (`:210`). It does not look at `call_expression` nodes whose callee is the `import` keyword or `require`, and it ignores `variable_declaration` (`var`).

Effect. Lazily loaded modules look like orphans. In OCC that is whole branches: the three MCP transports, the UI and the optimize subsystem. After the DF1 fix, about 9 of the 84 internal edges would still be missing.

Evidence. OCC `v2/src` has 12 dynamic `import()` calls, 10 internal: `mcp/client.mjs:91, 109, 124` (transport-sse, transport-ws, transport-shttp), `index.mjs:215, 225` (`ui/app.mjs`, `ui/repl.mjs`), `index.mjs:49, 134` (optimize), `tools/agent.mjs:65` (`registry.mjs`) and `tools/exit-worktree.mjs:24`. It also has 6 `require()` calls. Both counts were re-confirmed by grep while writing.

Fix. After the top-level pass, walk all `call_expression` nodes whose callee is `import` or `require` and whose first argument is a string literal, and emit `imports` edges with `metadata.dynamic = true`. Treat `variable_declaration` like `lexical_declaration`.

### DF6. Markdown `./sub/file.md` links resolve against the repo root, and a unit test locks it in

Severity: medium. The verifier confirmed it (ledger: indexing/I4). SUMMARY: M21.

Mechanism. `extract_md_links` pushes `normalize_path(&path)` at `engine/crates/prep-parser/src/markdown.rs:357`, and `normalize_path` (`:450-456`) strips a leading `./` before `resolve_path` runs. `resolve_path` (`:462-477`) treats any reference that contains `/` and does not start with `./` or `../` as repo-root-relative, so `./getting-started/README.md` written in `docs/README.md` becomes `getting-started/README.md`. Only bare filenames and explicit `../` links resolve against the linking file's directory. The test at `:592` asserts that `./docs/API.md` normalises to `docs/API.md`, and the verifier adds the test at `:755` that passes `src/main.py` through unchanged; no test covers `./sub/x.md` from a subdirectory.

Effect. Real doc-to-doc edges are lost, and phantom file ids are created in their place, which feed DF7.

Evidence. In OCC, `archive/open_claude_code/docs/README.md` emits 39 `links_to` edges, and 38 of them point at ids such as `file:api/README.md`, `file:getting-started/README.md` and `file:components/rendering.md`, none of which are nodes; only its `../LICENSE.md` link resolves. The same target is resolved correctly from `components/terminal.md:265`, which has no subdirectory prefix. On SourcePrep's own graph, the verifier found 59 dangling `links_to` edges that would resolve if joined to the linking file's directory, for example `docs/MCP_ONBOARDING.md` to `Phase50_MCP-interfacing/MCP_CONFIGS.md`.

Fix. Resolve against the file's directory before stripping `./`. For paths with no prefix, try the file-relative path first, then the repo-root path, and keep whichever exists in the walked file set. Keep the repo-root reading only for backtick references. Update the tests at `:592` and `:755`.

### DF7. Reference and link edges are emitted to targets that do not exist

Severity: medium. The verifier confirmed it (ledger: indexing/I4). SUMMARY: M21, and opportunity 5.4.3.

Mechanism. The edge loops in `engine/crates/prep-parser/src/markdown.rs:175-220` emit `references` and `links_to` edges with no check that the target exists, and nothing in `prep-graph`'s `build_trace` drops them (`add_edge` at `lib.rs:277-288` and `write_jsonl` at `:778-804` keep them), unlike the Python builder's sanitizer (`builder.py:332-334`). `looks_like_file_path` (`markdown.rs:417-447`) accepts `` `.mjs` `` (resolved to `docs/adr/.mjs`), `` `node v2/test/test.mjs` `` (spaces are allowed when a `/` is present) and `~/.claude/settings.json` (home-directory paths).

Effect. Phantom paths become atlas hubs and call-chain endpoints, and agents follow them. During the review one agent ran `prep_impact` on the phantom hub `docs/adr/ADR-001-nightly-verified-release-pipeline.md` at 15:14:06 and got a `DaemonError`. Phantom edges also inflate edge counts and add noise to impact results.

Evidence. 94 of OCC's 341 edges (28%) are dangling. The atlas's `HUB FILES` line shows `.claude/settings.json`, `~/.claude/settings.json` and the dead README link `docs/adr/ADR-001-nightly-verified-release-pipeline.md` (README edge lines 18 and 386), and `CALL CHAINS` ends at the non-existent `.claude/CLAUDE.md`. The pipeline had the information: `md_links_extracted` reported 4 valid links against 56 raw mentions. On SourcePrep's own graph the verifier found 14,839 of 20,065 `references` edges and 154 of 934 `links_to` edges with no target node.

Fix. In `build_trace`, after `resolve_imports`, drop edges whose target is not a file node, or downgrade them to kind `mentions` with `metadata.unresolved = true` and exclude them from degree counts, call chains and impact. Tighten `looks_like_file_path` to reject a leading `~` or `/`, any whitespace, an empty stem (`.mjs`) and glob characters. Report broken doc links as an audit finding instead of graph structure.

### DF8. A persisted atlas is never regenerated after generator fixes

Severity: medium. The verifier rated the freshness claim partially confirmed: the tool responses carry no freshness signal and the atlas check has no generator version, but the daemon does compute staleness and exposes it through the `prep://{id}/health` resource (ledger: indexing/I6, indexing/new-2). SUMMARY: M23, fix-first #14; Phase 136 Part 06 tracks the MCP side.

Mechanism. `is_stale()` in `src/prep/core/atlas/generator.py:1728-1753` checks only that the atlas exists, the changeset's added, modified and deleted lists, and the consumed run id (the run-id check is the Phase 136 Part 11 fix). There is no generator or code version. The atlas worker skips regeneration when `is_stale()` is false (`src/prep/services/pipeline/workers/__init__.py:1279`).

Effect. A fix to how the atlas is computed never reaches projects that are already indexed. The live `prep` call is the first thing a Claude Code session sees, and for OCC it still lists phantom hubs and `TESTS: test.mjs/`.

Evidence. The fix that keeps `references`, `links_to` and doc-suffix edges out of hub in-degree (`generator.py:1910-1962`) landed in `12c6f697` (2026-09-07) and `c17bae50` (2026-09-08), after OCC's atlas was generated on 2026-08-26. OCC's `pipeline_20261117_133337.log` reports `resume_point: all_complete` with `skip_mtime_cascade: true`, and the live `prep` call on 2026-11-17 returned the August atlas.

Fix. Write a `generator_version` (a constant bumped on behaviour changes, or a hash of the atlas module) into `atlas.json` and the role atlases, and treat a mismatch as stale. Do the same for `trace_manifest.json` with a parser-table version, so walker and parser fixes reach existing projects. The verifier also notes that the `/context` atlas metadata hard-codes `"stale": False` (`search.py:261`, `:282`) and that the server-mode `tool_status` and `tool_hi` freshness logic is never dispatched (ledger: indexing/new-2).

### DF9. Unsupported languages are handled silently, and impact and symbol tools report false certainty

Severity: medium. No SUMMARY ID; it is the reporting side of M19 and of the 5.1f and 5.1h output work.

Mechanism. `engine/crates/prep-graph/src/lib.rs:1076-1078` counts a file with no detected language as parsed. `ManifestCounts` has no counter for unsupported files, and OCC's `trace_manifest` reports `file_errors: []`. The atlas prints `STACK: .mjs 79%` next to `EDGE TYPES: ... imports: 2` without connecting the two. In the MCP layer, `tool_impact` falls through to "No dependents found — this node has no reverse dependencies." (`src/prep/mcp/server.py:1977`) for a node whose language is null, and symbol search returns "No symbols found matching: …" (`server.py:1785`) with no hint that the file type is not parsed.

Effect. The agent has no way to tell "this file has no dependents" from "SourcePrep cannot see this file's dependencies". In Claude Code the cost is a wrong edit decision: a file with three importers is presented as safe to change.

Evidence. DQ5 and DQ11 on `registry.mjs` (3 real importers), DQ6-DQ9 on defined symbols, and the research agents' same results on `cache.mjs`, `providers.mjs`, `checker.mjs` and `context-manager.mjs` (see "Structural tools on OCC").

Fix. Add `files_unsupported_by_ext` to the trace manifest. Add an atlas line such as `UNPARSED: .mjs 96 files (no symbol/import graph)`. In `tool_impact` and symbol search, when the target file's language is null or the project's dominant extension is unparsed, say "dependency data unavailable: .mjs not parsed" instead of claiming zero dependents.

### DF10. The LLM edge-inference fallback skips exactly the unparsed files, and correct LLM-found relations are discarded

Severity: medium. No SUMMARY ID. Spot-checked at HEAD.

Mechanism. `src/prep/core/inferred_edges.py:249-253` keeps only file nodes whose language is not None and not markdown, so all 96 `.mjs` files were excluded from the stage whose purpose is to fill structural gaps. `trace_inferred_manifest.json` shows `total_items: 6`, all `.sh` and `.py`.

Effect. The relations the LLM stages did find never reach `prep_impact`. The six inferred edges that did run made `scripts/last-known-claude-version.txt` a hub: two `calls` edges from `.sh` files point at it.

Evidence. `trace_augmented.jsonl` already has correct `related_files` (`index.mjs` to agent-loop, registry, checker, settings and cli-args; `registry.mjs` to read, edit, write, bash and glob), and `trace_epistemic.jsonl` has 95 `cross_references` from `v2/src` `.mjs` files (for example registry to `./bash.mjs` and `./tool-search.mjs`). None of them are graph edges.

Fix. Include code-like files with language None (judged by extension) in inferred-edge generation. Alternatively, convert augmenter `related_files` into low-confidence `inferred:imports` edges marked `metadata.inferred = true`, and prefer AST edges when both exist.

### DF11. Test-directory detection counts file names, which produces `TESTS: test.mjs/`

Severity: medium. No SUMMARY ID. The ledger confirms the symptom in OCC's `AGENT_CONTEXT.md` (ledger: completeness/N3); the mechanism was spot-checked at HEAD.

Mechanism. The test-directory counter in `src/prep/core/atlas/generator.py:2012-2019` iterates every part of `fp.split("/")`, including the basename, and counts any part that starts with "test" (`:2015-2018`). `archive/open_claude_code/src/wasm/test.mjs` is therefore counted as a directory called `test.mjs`. It also keys by the bare part (`test`) rather than the directory path (`v2/test`).

Effect. The atlas tells the agent where tests live, and here it names a file as a directory and loses the path of the real test directory.

Evidence. OCC's atlas prints `TESTS: test/ (1 files), test.mjs/ (1 files)`.

Fix. Iterate `parts[:-1]` only, key by `"/".join(parts[:i+1])`, and classify test files separately by basename pattern (`test_*.py`, `*.test.ts`, `*.spec.*`, `test.mjs`).

### DF12. The same extension gap repeats across about two dozen tables, with no canonical registry

Severity: medium. SUMMARY: M19, fix-first #13 ("derive every extension table from one registry"), and opportunity 5.4.1. The dogfood reader estimated about 15 tables; the verifier counted 24, of which 22 cover none of `.mjs`, `.cjs`, `.mts` or `.cts`. The two that cover any (`config_manager.py:66-67` and `atlas/markdown_links.py:56`) cover only `.mjs` and `.cjs`; no table covers `.mts` or `.cts` (ledger: indexing/I1 lists every one).

Mechanism. Each subsystem keeps its own extension list. The dogfood reader's examples: `src/prep/core/trace/models.py:16` (`TYPESCRIPT_EXTENSIONS = {.ts, .tsx, .js, .jsx}`); `trace/utils.py:35-40` (the Python fallback `_detect_language`, also used by `lod_extractor.py:707`); `trace/analyzers/js_analyzer.py:231` (resolution extensions); `prep-graph/src/lib.rs:340-341` (path-alias resolver) and `:515-522` (import resolver extensions and index files, with no `.mjs`, `.cjs` or `index.mjs`, so an extensionless `./foo` pointing at `foo.mjs` cannot resolve); `prep-graph/src/lod.rs:163` (`is_slash_lang`, comment stripping for LOD); `content_class.py:41`; `index.py:1359` (source-extension ranking boost); `todo_scanner.py:59`; `trace/coverage.py:70`; `atlas/role_projection.py:55`; `augmenter.py:784`; `mcp/tool_hi.py:135`; `api/routers/architecture.py:193`. One more is outside the verifier's list: `atlas/generator.py:1994-1997` `_ENTRY_NAMES` has `index.ts` and `index.js` but not `index.mjs` or `cli.mjs`, which is why OCC's `ENTRY POINTS` are README and ADR files.

Effect. Fixing the walker alone leaves `.mjs` files unresolvable as import targets, unboosted in ranking, uncounted in coverage and absent from entry points. Each table drifts on its own.

Fix. Define one canonical extension-to-language map, ideally the Rust one already exported to Python as `prep_engine.detect_language` (`engine/crates/prep-engine/src/lib.rs:97`, registered at `:893`), and derive every Python and Rust table from it. Add a parametrised test that each table covers `.mjs`, `.cjs`, `.mts` and `.cts`.

### DF13. TRACE intent does not resolve partial paths and does not fall back on a miss

Severity: low. No SUMMARY ID. Spot-checked at HEAD.

Mechanism. When `prep_search` classifies a query as TRACE, it passes the query remainder to `tool_impact` as `file_path` if it contains `/` and as a symbol id otherwise (`src/prep/mcp/server.py:4629-4635`). `tool_impact` builds `file:{file_path}` with no suffix matching (`server.py:1904`). The daemon raises `NODE_NOT_FOUND` (`src/prep/api/routers/trace_routes/query.py:538-540`), and that error is what the agent receives.

Effect. "Who imports tools/registry.mjs" is the natural way to ask, and it fails outright. The agent has to know the repo-relative path.

Evidence. DQ4 returned `NODE_NOT_FOUND: Node not found: file:tools/registry.mjs`, twice in the audit log (15:13:29 and 15:24:38).

Fix. Before building the node id, suffix-match the given path against file nodes: use a unique match, and list the candidates when there are several. When nothing matches, fall back to semantic search instead of returning an error.

### DF14. `.tsx` files are parsed with the plain TypeScript grammar

Severity: low. The verifier confirmed it (ledger: indexing/I8). SUMMARY: L20.

Mechanism. `engine/crates/prep-parser/src/typescript.rs:28` selects `get_ts_language()`, which is `LANGUAGE_TYPESCRIPT` (`:13-15`), for any path ending in `.tsx`. tree-sitter-typescript 0.23.2 exports `LANGUAGE_TSX` separately, and nothing in `engine/crates` uses it. JSX should produce ERROR nodes under the TypeScript grammar, and parse errors are silent because `analyze` still returns `Ok`.

Evidence and measured impact. OCC has no `.tsx`, so the dogfood reader inferred the effect from the code. The verifier measured it on SourcePrep's own graph: 83 of 478 `.tsx` files have zero symbols against 64 of 175 `.ts` files, so `.tsx` symbol yield is not visibly worse. The likely cost is `calls` edges inside JSX more than top-level symbols or imports.

Fix. Use `LANGUAGE_TSX` for `.tsx`, `LANGUAGE_TYPESCRIPT` for `.ts`, `.mts` and `.cts`, and the JavaScript grammar for `.js`, `.jsx`, `.mjs` and `.cjs`. Add a fixture test with JSX followed by an export.

### DF15. LLM-generated concepts overclaim mechanisms the code does not implement

Severity: low (dogfood reader). No SUMMARY ID; it is an instance of the "claims without evidence" anti-pattern in SUMMARY section 6. Root cause not located beyond the concept generate and validate stages; `validate_swarm` activated 15 of 23 concepts according to OCC's `pipeline_telemetry.jsonl`.

Mechanism. As the dogfood reader read it, concepts are generated from summaries and docstrings, and the validator does not require evidence lines for each mechanism a concept names; the root cause was not located in code. The MCP layer's `[Related concepts:]` block comes from `/concepts/search`, which returns concepts of any non-archived status, seeds and triage items included (ledger: mcp-output/O4), so weakly related concepts reach unrelated queries.

Effect. A Claude Code agent reads concepts as curated rationale, weighted above search hits. A false concept is more persuasive than a bad search result, and the agents did act on them (see "Summaries and concepts that state things the code does not do").

Evidence.

- "Two-tier compaction defers expensive LLM summarization until cheap local truncation is exhausted", returned for "how does context compaction work". OCC's `v2/src/core/context-manager.mjs:124-166` `compact()` builds a string digest from slices of 200, 100 and 80 chars, capped at 2,000, and makes no model call. Outside the class its only callers are `agent-loop.mjs:117` and `ui/commands.mjs:59`; inside, `addMessage` calls it at `:182`.
- "Security checks run unconditionally before permission mode dispatch … injection scanning, path validation, and SSRF checks". `permissions/checker.mjs:18-35` runs only `checkInjection` and `validatePath` before the mode switch; SSRF is enforced inside the tools (`web-fetch.mjs:40`, `web-search.mjs:44`).
- "CLAUDE.md files are walked parent-to-root" shows up as related on unrelated queries (MCP client, SSRF).

Fix. Require the validator to quote anchor-file evidence lines for every mechanism a concept claims, and reject or downgrade the claim when the quoted lines do not contain the named call (for example, no LLM or provider call inside `compact()`). Raise the relevance threshold for related concepts and limit them to active concepts, as the verifier also proposes for the duplicated concept blocks (ledger: mcp-output/O4).

### DF16. Directory roles are assigned from top-level names only

Severity: low. No SUMMARY ID. Spot-checked at HEAD. Related to the external-repo handling in 5.2e only loosely.

Mechanism. `classify_dir_name` in `src/prep/core/repo_profile.py:355-363` returns `("other", 0.5)` for any name not in the doc, test or code name lists.

Effect. In OCC, the live implementation (`v2/**`) is down-weighted exactly like the archive (`archive/**`): both are `other` at 0.5, and `role_weights` give `other` 0.8 against `code` 1.0. The older attempt in `archive/open_claude_code/src` (24 `.mjs`) is indexed with equal standing, which is what causes the two specifier collisions in DF4 and the archive noise in several searches.

Fix. Classify each directory by the share of code extensions it contains, using the canonical table from DF12. During `vendor_scan`, propose `archive/`, `legacy/` and `old/` directories as `other` or excluded.

## Research-agent notes, grouped

The notes below come from the first-wave readers named in "Sources" and from the second-wave verifiers. Duplicates are merged; each item names the agents that reported it.

### Structural tools on OCC returned nothing

Seen by core-loop, models-cost, extensibility-security and release-provenance, and in the graded queries.

- `prep_impact` on `v2/src/core/cache.mjs` (dependents) reported 0. Its importers are `index.mjs:36`, `ui/commands.mjs:10` and `test.mjs:18`. (core-loop)
- `prep_impact` on `v2/src/core/context-manager.mjs` (all) returned 1 node and 0 edges; `agent-loop.mjs:6` imports it. (core-loop)
- `prep_impact` on `v2/src/core/providers.mjs` (dependents) reported 0; `agent-loop.mjs:8` and `ui/commands.mjs:12` import from it. The same call on `rate-limiter.mjs` also gave 0, which is right for production code but only by accident: the import from `test.mjs:1433` is not counted either. (models-cost)
- `prep_impact` on `v2/src/permissions/checker.mjs` (dependents) reported 0; it is imported by `index.mjs:27`, `tools/agent.mjs:12` and `test.mjs:10`. `prep_impact` on `v2/src/tools/agent.mjs` (all) returned 1 node and 0 edges, though it statically imports `agent-loop.mjs` and `checker.mjs`. (extensibility-security)
- `prep_impact` on `scripts/decompile-and-diff.mjs` (all) returned 1 node and 0 edges; the file imports `./upstream-source.mjs` (line 12) and is imported by `scripts/test/decompiler.test.mjs:10`. (release-provenance)
- Searches for `RateLimiter` and "where is RateLimiter used" came back empty four times (15:11:31, 15:12:10, 15:19:02, 15:19:08 in the audit log). The occ-portability verifier later suggested testing whether `prep_search` would have found that `RateLimiter` is unwired faster than grep; with no `.mjs` symbols, it could not have.

Two agents traced the cause independently: extensibility-security found 2 `imports` edges out of 341 for a roughly 10K-line ESM codebase and pointed at the walker's `ts/tsx/js/jsx`-only table and the default include globs; core-loop reached the same line. Both add that the wording "no reverse dependencies" is misleading and should say the file's language is not parsed. That is DF1 and DF9, M19.

### Summaries and concepts that state things the code does not do

Two different causes produce wrong text. Some summaries trust docstrings and intent over wiring; others are simply stale (the next group). The agents traced the mismatches in this group to how the text was written rather than to later edits of the files.

- The compaction concept claims LLM summarization; full compaction is mechanical truncation with no model call (`context-manager.mjs:137-166`). (core-loop; DQ3; DF15)
- The `cache.mjs` summary says it "Implements prompt caching for the Anthropic API", but `PromptCache` is never on the request path: `callAnthropic` builds its request body at `agent-loop.mjs:315-326` without it. The cache is constructed in `index.mjs:108`, attached to the loop state as `_promptCache` at `index.mjs:163` and read back only for stats in `ui/commands.mjs:406` (which builds its own instance at `:17`). core-loop suggested an "unwired, no importers on the hot path" signal to catch this class.
- The self-optimize cascade summaries say `escalate()` is provided "for the agent loop" and that it escalates "only when predicted success falls below the bar". `agent-loop.mjs` only calls `decide()` (`:93-104`); `escalate()` is never called. The trace expansion did not surface that call site. The auto-concept "Outcome recording creates empirical feedback loop" takes "empirical" at face value, though the success signal is only "the API did not throw". `cascade.mjs` is tagged with the domain "monetization", which is wrong. An agent relying on this would believe failure escalation exists. (models-cost)
- The concept "MCP client connections skip graceful cleanup on exit" is contradicted by `index.mjs:167-178`, which disconnects clients on SIGINT and SIGTERM, and `client.mjs:201-220`, which sends shutdown, then SIGTERM, then SIGKILL. (mcp-client, sp-distribution) The audit log shows an agent then searched "why does the MCP client skip graceful shutdown on exit" (15:14:26), so the false concept generated work.
- The SourcePrep concept "Prep … never owns UI real estate inside Paperclip" is contradicted by the Paperclip plugin manifest (`packages/paperclip-plugin-prep/src/manifest.ts:27-29`, `:124-150`), which requests the dashboard-widget, detail-tab and page UI capabilities and registers UI slots. (sp-distribution)
- The SSRF concept places the check in the permission checker; it is in the tools. (DQ17; DF15)
- Irrelevant concepts are attached to unrelated queries: "CLAUDE.md files are walked parent-to-root" on MCP-client and SSRF queries, "Two-tier compaction" on an MCP-naming query (archive-decompiled), compaction and recovery-state concepts on a hooks query (extensibility-security), and license-gating concepts on an LLM-concurrency query (sp-llm).
- The "clean-room" concept was relevant to the provenance question but restated OCC's claim without any caveat. (release-provenance) [02_PROVENANCE.md](02_PROVENANCE.md) explains why the claim does not hold.
- File summaries describe intent rather than the current function bodies and do not flag dead code. Grep and direct reads were needed for everything decisive: the unwired modules (`PluginLoader`, `AgentTeams`, `Sandbox`, `promptPermission`), the raw MCP tool-name registration and the hook contract. (extensibility-security)

core-loop's summary of OCC holds for the whole review: semantic file retrieval was useful and fast, structural tools were useless for this ESM codebase, LLM-written concepts and summaries overstated unwired features, and reading the code was needed to grade quality in every case.

### Stale index, confident answers, no signal

OCC was indexed on 2026-08-26 and pulled on 2026-10-04 and 2026-11-17. SUMMARY: M23, fix-first #14; Phase 136 Part 06; observation `10a214222bc7`.

- "How does the nightly pipeline detect a new upstream Claude Code release and gate publication" returned ADR-003 twice, `last-known-claude-version.txt`, `check-claude-release.sh` and the README with "retrieval confidence: high, top score 0.81". The neighbourhood was right, but the summaries were wrong against the files on disk: they said the script parses JSON with grep and cut (it uses python3 at line 40), that the version file holds 2.1.243 (it holds 2.1.326), and served a constraint concept "AI analysis is optional" (`nightly.yml:92` makes it mandatory). (release-provenance)
- The hooks-engine summary claims six events including PrePrompt and PostResponse, context passed "exclusively via environment variables", and fail-open behaviour. The current `hooks/engine.mjs` uses JSON on stdin, supports `onFailure: block` (fail-closed) and an exit-2 veto, and has no PrePrompt or PostResponse (`engine.mjs:1-6`, `:136-157`). No staleness marker was shown. (extensibility-security; release-provenance saw the same "fail-open" summary)
- "Upstream behavioral contracts derived from public changelog …" missed ADR-006 and `scripts/test/upstream-*.test.mjs`, all added after the index date, at "medium" confidence. (release-provenance)
- `prep_impact` on `scripts/validate-decompile-diff.mjs` returned `NODE_NOT_FOUND` for a file that exists on disk. The expected answer was either a result or "exists on disk, not in index". (release-provenance; audit 15:13:43)
- `v2/src/tools/text-encoding.mjs` is missing from the index, and the August atlas is still served (DF8).

Mechanism. The MCP response header carries only `[project: name]` (`server.py:4951-4977`). Freshness exists daemon-side (`/projects/{id}/status`) and reaches clients only through the `prep://{id}/health` resource, which Claude Code does not read ambiently (ledger: indexing/I6). OCC's `auto_rebuild.enabled` is false, so edits do not trigger rebuilds, and the November runs that did happen resumed at `all_complete` without re-parsing (DF8). Neither path told the agent the index was old.

Open point. The OCC files on disk all have mtime 2026-11-17 09:58 local, later than the last pipeline run (13:33 UTC, 08:33 local), so whether the November `all_complete` runs saw the current tree cannot be told from the files.

### CI workflows are not indexed

`.github/workflows/nightly.yml`, the authoritative file for the release question, is not in OCC's index at all. The manifest's exclude globs include `**/.*`, which drops `.github/`. The indexed top-level counts were v2 73, archive 37, scripts 7, docs 3 and README 1. (release-provenance) The verifier confirmed that `**/.*` is a default in every Python path, is re-added on every policy load so deleting it does not stick, and that a second gate exists: the recommended include globs never add `*.yml` or `*.yaml` (ledger: indexing/I5). SUMMARY: M22; opportunity 5.4.4.

### SourcePrep code searches returned the same two planning docs

Seen by core-loop, mcp-client, release-provenance, sp-mcp-surface, sp-distribution and sp-llm, and in DQ18. Every SourcePrep context-mode code question that came back returned chunks from `docs/Phase145_Pipeline-UI-Reliability/README.md` and `docs/Phase136_Dogfood-fixes/README.md` and no code. The one other file reported was a chunk of `docs/Phase82_CloudPipelineConcurrency/01_Latency_Aware_Discovery.md` on sp-llm's concurrency question.

| Query (abridged) | Expected | Agent |
|---|---|---|
| per-client context char budgets and the `[project: …]` header | `server.py:161` `_CLIENT_BUDGETS`, `:4966` `project_label` | core-loop |
| MCP initialize handshake, instructions, capabilities, protocolVersion, serverInfo | `server.py` `handle_initialize` (`:3390`) and `_build_instructions` (`:224`) | mcp-client |
| per-client context budgets and client detection from MCP initialize clientInfo | `server.py:161` and `:3433` | release-provenance |
| MCP tools/call isError response handling | `handle_tools_call` (`server.py:4430-5003`) | sp-mcp-surface |
| how the daemon-hosted SSE session determines the client's project without cwd | `api/routers/mcp_sse.py:68-80`, `server.py:795-964` | sp-distribution |
| cloud LLM concurrency discovery with latency-aware probing (got the Phase 145 README and the Phase 82 discovery doc) | the AIMD code in `scheduler.py` and `llm_client.py` | sp-llm |
| where the Retry-After header is parsed for 429 responses | nothing (it is parsed nowhere), with an honest low-confidence not-found | sp-llm |
| file extension to language detection for the trace parser | `prep-walker/src/lib.rs:344`, `trace/utils.py:35`, `trace/models.py:16` | DQ18 |

The agents attributed this to the known docs-over-code ranking bias (Phase 136 Part 01), and so did SUMMARY's first draft and observation `5a9d139d39b8`. The evidence points elsewhere; SUMMARY section 8 and observation `b60d07cccd90` now give the scope cause below.

Mechanism. SourcePrep's registry config holds `included_paths: ["docs/Phase136_Dogfood-fixes/README.md", "docs/Phase145_Pipeline-UI-Reliability/README.md"]`. The SourcePrep CodeIndex `manifest.json` (built 2026-11-01 16:58) lists exactly those two files in `file_hashes`, with `files_total: 2`, `count: 80`, `files_code: 0` and `chunks_code: 0`; `documents.json` has 69 chunks from the Phase 145 README and 11 from the Phase 136 README. The indexing verifier noticed the 2-file CodeIndex and suspected a user scope selection without checking it (the ledger's indexing dogfood notes). The CodeIndex can only return chunks from those two files. Anything else has to come from trace expansion or from the knowledge-index supplement in `search.py:1431-1459`, which adds at most 3 knowledge chunks (k=3, `min_score` 0.30) when the CodeIndex has fewer than 100 chunks; in the trace-expansion path the supplement is appended after the CodeIndex chunks and before LOD compression applies `max_chars` (`search.py:1484-1494`). The Phase 82 chunk sp-llm saw is in both the knowledge index and the trace graph, so it came through one of those two routes. No agent reported a chunk labelled `knowledge-enriched`, and whether the supplement usually survives LOD compression was not checked (Q120). Because the key is present, the C2 fix would not change this: the scope was set, not defaulted. When or by what action it was set is not known; the registry row was last updated 2026-10-19 (Q130).

This also explains why OCC's semantic search was better than SourcePrep's in this review. OCC's CodeIndex is empty, so every OCC search took the full knowledge-index fallback over 241 summaries. SourcePrep's CodeIndex is loaded with 80 doc chunks, so its searches ran against those.

Effect. For a Claude Code session in this repo, every natural-language code question to `prep_search` returns two planning docs, and the response gives no sign that the index covers two files. Agents gave up and used grep, which is the failure the product exists to prevent. The "medium" confidence label made it worse (next group).

What remains true. Phase 136 Part 01 was specced from a 2026-05-12 session, whose index scope this review did not check, and is still open with no implementation (there is no `planning_doc` role in `index.py` and no `tests/test_search_role_priors.py`). This review neither confirms nor refutes it. The product gap this review does show is the missing scope signal: `prep_search` should say when the code index is empty or covers only N files, the same report DF2 asks for on `empty_scope`.

### Symbol search and LOCATE

Symbol search on bare identifiers worked well and fast on SourcePrep:

- `handle_initialize` found `MCPServer.handle_initialize` and the `DirectMCPServer` twin at `mcp_direct.py:403` (mcp-client, release-provenance; 615 ms at 15:15:05).
- `pre_edit_brief` returned `src/prep/api/routers/pre_edit.py:136` with its docstring while context mode was failing (extensibility-security; 79 ms).
- `record_throughput_for_provider` found `PipelineScheduler.record_throughput_for_provider` with a useful docstring excerpt (models-cost, sp-llm).
- `_resolve_project_id_unchecked`, `handle_resources_read`, `CloudRateLimitError` and `detect_language` (sp-mcp-surface, completeness, DQ19).
- `_write_claude_hooks` correctly returned "No symbols found", an honest negative; a pointer to the Phase 77 plan where it was designed would have helped (sp-distribution).

Multi-word input failed whenever the agent pinned the mode:

- `intent='locate'` with "SwarmOrchestrator worker budget wall time synthesis chunking checkpoint resume" returned "No symbols found matching: <the whole sentence>", although `SwarmOrchestrator` is at `src/prep/core/swarm_orchestrator.py:216`. (core-loop)
- `intent='locate'` with "AIMD record_throughput_for_provider multiplicative decrease jumpstart dynamic_capacity": "No symbols found". (sp-llm)
- `type='symbol'` with "record_throughput_for_provider discovery adapter": "No symbols found"; the bare token alone hit at once. (models-cost)
- `intent=locate` with "handle_resources_read resolve project id from prep:// URI …": "No symbols found"; `type=symbol` with the bare name found it. (completeness)

Mechanism. This is Phase 136 Part 04 working as designed. Part 04 (shipped 2026-05-18, `9c80a83a`) retries a zero-hit LOCATE query through semantic search when the cleaned query has three or more tokens, but skips the retry when the caller passed `type=symbol` or any `intent` (`server.py:4582-4589`). The agents pinned `intent=locate` because the tool description invites an override "when auto-detection gets it wrong", and then got nothing.

Fix suggested by the agents. In symbol mode, extract identifier-shaped tokens (snake_case, CamelCase) from a multi-word query and search those, or fall back to the best-matching token; when an explicit LOCATE misses, return the semantic result labelled as a fallback rather than nothing.

Line numbers drift. Symbol hits reported `handle_initialize` at `server.py:3361` (it is at `:3390`), `_resolve_project_id_unchecked` at `:766` (`:795`), `record_throughput_for_provider` at `scheduler.py:965` (`:983`) and `handle_resources_read` at `:3535` (`:3564`): offsets of 18 to 29 lines. The SourcePrep trace graph was built on 2026-11-01 15:31 from the main checkout, and the offsets are the edits since: at `a060b6a4` (2026-10-29), the last commit before that build, all four definitions sit exactly at the indexed lines (`server.py:3361`, `:766`, `:3535`; `scheduler.py:965`). A worktree session has no way to tell that the index describes another snapshot. (mcp-client, sp-llm, sp-mcp-surface, completeness; observation `10a214222bc7`)

Noise. A docs section heading came back as a "symbol" (mcp-client). A phantom `_detect_language` `external_module` with an empty path came back for "detect_language", and the Rust `prep_walker::detect_language` did not (DQ19). Checked while writing: the main checkout's `trace_nodes.jsonl` (built 2026-11-01, 33,631 nodes) has no node under `engine/` and no `.rs` file, although its `repo_policy.json` lists `**/*.rs` among 11 include globs, so SourcePrep's Rust sources are not in its own graph. The structural stage did not use that list: the main checkout's `trace_manifest.json` (run `run-880fe0df4341`, 2026-11-01 15:31) records the registry's six-glob include list, which has no `*.rs`, and none of its 2,343 file hashes is under `engine/` (Q33, answered while the doc set was checked). The `_resolve_project_id_unchecked` docstring preview was cut mid-word ("signals f"). (sp-mcp-surface)

### `prep_impact` on SourcePrep: inflated and incomplete

SUMMARY: H1, fix-first #4; observation `750f8ce0ce28`.

- `src/prep/core/llm_client.py` (dependents): 26 dependents, 16 of them docs and 10 code. Grep finds 21 code importers; 11 were missing, including `swarm_orchestrator.py` (top-level import at line 24), `group_reasoning.py`, `concept_seeder.py`, `atlas/generator.py`, `audit/synthesizer.py`, `deepening.py`, `batch_strategy.py` and `core/__init__.py`. (sp-llm)
- `src/prep/mcp/server.py`: 30 direct dependents, 7 real code importers (`mcp_sse.py`, `cli.py`, `security_health.py`, `mcp/__init__.py`, `tool_hi.py`, `transport.py`, `mcp_server.py`) and 23 markdown docs counted through `references` edges. `tests/test_mcp_server.py` was not listed. (archive-decompiled, sp-mcp-surface)
- `src/prep/core/rules_generator.py`: 30 direct dependents, 6 code (`scopes.py`, `cli.py`, `core/__init__.py`, `orchestrator.py`, `post_flight.py`, `workers/__init__.py`) and 24 docs. The blast radius looks five times its real size. (sp-distribution)
- `src/prep/mcp/transport.py` (all): 6 neighbours with no direction or edge-type labels, so dependents and dependencies cannot be told apart, and the link to `core/antibodies.py` is unexplained. It did not mention `src/prep/api/routers/mcp_sse.py`, which duplicates the SSE session and keepalive logic, a semantic twin with no import edge. Moderately useful. (mcp-client)

Mechanism, from the verifier (ledger: indexing/I7, indexing/new-1). Two causes. First, `get_impact_graph` (`src/prep/core/trace/index.py:566-644`) walks every in-edge with no edge-kind filter, while `pre_edit.py:41` deliberately excludes `references`, `links_to` and `contains` as non-dependencies; the MCP call caps dependents at 30 and `get_neighbors` caps in-edges at 50, so docs crowd out code. Second, the Rust Python analyzer's `extract_import_from` (`engine/crates/prep-parser/src/python.rs:421-461`) takes the module name from the last `dotted_name` child, so `from M import a, b` records `b`, and it counts dots among direct children although tree-sitter puts them inside `relative_import > import_prefix`, so relative imports are never detected. The resulting `ext:<Name>` nodes resolve through a global public-symbol table, which is how 184 `from pathlib import Path` edges land on `swarm_event_logger.py`. Fixing only the doc filter would not recover the 11 missing importers.

The missing `tests/test_mcp_server.py` has a third, separate cause found while writing. SourcePrep's own registry config lists `tests`, `tests/**`, `scripts` and `scripts/**` under `trace.ignore_patterns`, and the SourcePrep trace graph has no `file:tests/` or `file:scripts/` nodes at all. That miss is a project setting rather than a parser bug, but `prep_impact` does not say that test importers are out of scope, so an agent reads the list as complete.

### Project routing and session state

- `PROJECT_SELECTION_AMBIGUOUS` from inside a registered worktree. The main session's first `prep` call (15:02:08) and a verifier's `prep_search` from `.claude/worktrees/wf_382effa5-567-9` (15:52:27) both failed. The daemon-hosted SSE session has no cwd, and the server never sends `roots/list`, so it has nothing to route on. Claude Code answers `roots/list` with its launch directory and any added directories (Q77); whether mcp-remote relays that request on the Desktop path is Q24. The main session's error listed 23 projects (observation `adf028811227`; the registry holds 23). The verifier's listed the ids and paths of 15 projects marked off, which is how an agent can find the ids that the M3 `resources/read` bypass needs (ledger: completeness/N1). SUMMARY: M2, M3, fix-first #7 and #10, opportunities 5.1a and 5.1b; ledger: distribution/new-1, client-contract/new-2, completeness/N9.
- The `[tip: Call prep (no args)…]` footer appeared on `prep_search` and `prep_impact` after `prep` had been called, including calls that passed `project_id` (sp-mcp-surface, sp-distribution). The verifier found three causes (ledger: mcp-output/O5): the flag `_prep_called` is set only when `prep` returns (`server.py:4537`), so parallel calls in the same turn race it; every `GET /mcp/sse` creates a new `MCPServer`, so any mcp-remote reconnect resets the flag; and a `prep` call that raised never sets it. The audit log has no session id, so which cause applied cannot be attributed from telemetry (mcp-output verifier). SUMMARY: L10.
- The `[project: SourcePrep]` header appeared correctly on every successful call. (sp-mcp-surface)

### Errors and timeouts

Notes. core-loop saw `Error: Connection closed` once on a SourcePrep swarm wall-time question. models-cost saw it on two different SourcePrep context-mode queries about `llm_client` 429 handling. extensibility-security saw `Request timed out`, then `Connection closed` on a k=3 retry. archive-decompiled saw `Connection closed`, then a bare `Error:` with an empty message, and compared it to Claude Code 0.2.9's "Error calling tool X: undefined". sp-mcp-surface saw a bare `Error:` with an empty body on a project-selection question. core-loop and models-cost judged the failure transient because later calls worked; sp-mcp-surface asked for it to be reproduced against the daemon log. archive-decompiled fell back to grep on `server.py`, and extensibility-security called context search on SourcePrep unusable for the session.

Telemetry. The audit log shows 16 failures in the review window, all SourcePrep `prep_search` calls in context mode: 15 `ReadTimeout` and 1 `ReadError`, after 35 to 91 s (median 67 s). SourcePrep context searches that did complete took a median of 18.1 s and up to 62.9 s, against 4.0 s and 28.4 s for OCC. `prep_impact` on SourcePrep stayed fast (median 54 ms). Bare-identifier symbol searches took 78 ms to about 3 s, except two `record_throughput_for_provider` lookups issued while timeouts were in progress, which took 9.3 s and 34.1 s.

Probe. While writing this document, one SourcePrep context-mode `prep_search` (intent explain, k=5, `max_chars` 4000) was issued at about 17:36:25, with no other tool call in the audit log since 16:03:34. The client reported "Request timed out"; the audit row, written at completion and stamped 17:37:30, records `ReadTimeout` after 65.0 s. So the slowness does not depend on the review's parallel tool calls. The daemon log has no per-line timestamps, so background pipeline work at that moment cannot be ruled out.

Timing. The MCP server's httpx client times out after 30 s (`server.py:395`), and the request helper retries once after a `ReadTimeout` (`server.py:470-531`), so a slow `/context` call takes about 60 s to fail (ledger: mcp-protocol/P6). Ten of the 16 failures took 60 to 81 s. The other six took 35 to 51 s or 91 s, which two plain 30 s read timeouts do not explain; they were not traced.

Mechanism of the empty message (ledger: mcp-protocol/P8; SUMMARY: L5). An `httpx.ReadTimeout` on the retried attempt carries an empty `str()`, because anyio raises a bare `TimeoutError` that httpcore and httpx re-wrap with its empty text. `handle_request` maps the exception to JSON-RPC -32603 with `message: str(e)` (`server.py:5053-5058`), so after two 30 s timeouts the client receives an internal error with an empty message. The verifier did not check which client shows that as "Error:". The ledger also notes that the request helper retries every HTTP method after a `ReadTimeout`, including writes (ledger: mcp-protocol/P6; SUMMARY: L7).

Not established. Why SourcePrep context searches are slow at all. The SourcePrep CodeIndex holds 80 chunks, so the time is spent elsewhere; plausible candidates are knowledge routing over the 6.9 MB `knowledge_documents.json` and trace expansion over the 21.8 MB `trace_edges.jsonl`, but no profile was taken (Q119). SUMMARY 5.1e (progress notifications and an internal deadline of about 45 s) and 5.1h (error text that survives careless clients) are the user-facing mitigations.

### Confidence and query-terms lines

- The confidence label overstates relevance. sp-llm got "medium" (0.61) on irrelevant planning docs for the Retry-After question, whose true answer is "nowhere". archive-decompiled got "high" (0.735) when no chunk answered the question. release-provenance got "high" (0.81) on stale summaries. Mechanism: the label is the mean of the returned chunks' scores, bucketed at fixed thresholds, "high" above 0.7 and "medium" above 0.4, while the number printed beside it is the top score (`server.py:1141-1148`). Neither number says whether any chunk answers the question: in this review, irrelevant or non-answering results showed top scores of 0.61 and 0.735. The label also ignores scope size, term coverage and index age.
- The query-terms line is a useful diagnostic (release-provenance) but is easy to misread. It is computed against the content and paths of the returned chunks only (`index.py:1702-1716`; `search.py:1562-1575`), so `✗` means "not in what came back", not "not in the index". That is why `clientinfo ✗` was correct for the two-doc scope, and why `_CLIENT_BUDGETS` being a literal identifier in `server.py` did not matter (core-loop).
- Front-matter crowds the answer. core-loop measured about 1.2K chars of preamble before the first chunk, with two concepts repeated in both `[Related concepts:]` and `[active concepts]`; sp-mcp-surface saw the same duplication. core-loop's point is that in an OCC-style loop only the first 80 to 100 chars of an old tool result survive compaction, so nothing actionable would remain (core-loop cites `server.py:1166-1191` and `api/routers/projects/search.py:97-144` for the two blocks). The verifier estimated 150 to about 2,000 chars before the first citation from the caps on each block, and placed the second block in the daemon's search router (`_inject_concepts`), not `index.py` (ledger: mcp-output/O4). SUMMARY: L9; opportunity 5.1f.
- Duplicate chunks waste slots. One OCC search returned `tool-search.mjs` and `read-mcp-resource.mjs` twice each (a summary chunk plus a "Role" chunk), using four of the five k=5 slots, and missed the real answer, `mcp/client.mjs:169-183` `callTool` and `agent-loop.mjs:258-263`. (mcp-client) DQ16 lost `sandbox.mjs` to the same cap.

### Client behaviour observed during the review

- MCP tools are deferred. In every session that left a note, all `mcp__prep__*` tools were names only until a ToolSearch `select:` call loaded their schemas. The server `instructions` string was injected into the system context up front, as the 269-char compact variant (`server.py:238-244`). The instructions are therefore the only SourcePrep text the model sees before schemas load, and they carry no loading hint and name only `prep` and `prep_projects`. (mcp-client, release-provenance, sp-distribution, sp-mcp-surface, mcp-output verifier; also this document's session) SUMMARY: fix-first #8, opportunity 5.1c; [03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md).
- The instructions variant and the tool-call identity disagree. The compact variant is served only when `clientInfo.name` contains "claude" or "gemini" (`server.py:233-236`), so the connection that supplied instructions matched "claude". Yet all 145 tool calls in the window, and this document's probe, are recorded under `local-agent-mode-prep (via mcp-remote 0.16.6)`, which matches neither and gets the 24K default budget (M1). So the instructions came from a different connection. [03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md) (CC-63) names two candidates: the paired `claude-ai (via mcp-remote 0.16.6)` connection, a second identity that comes through the Desktop app's own `prep` entry and has made no tool calls, and the user-scope stdio `prep` server, every one of whose logged connections that day was `claude-code` 2.1.325. Neither was confirmed, and that is what stays open in Q25.
- Tool schemas arrive rewritten. sp-mcp-surface saw `"type": "number"` for `max_chars`, `k` and `max_hops` in ToolSearch-loaded schemas, while `mcp_tools.py` declares `"integer"` (ledger: mcp-output/O6 confirms the source types). Re-observed while writing this document: the loaded `prep_search` and `prep_impact` schemas also carry `"$schema": "http://json-schema.org/draft-07/schema#"`, which `src/prep` never emits, and the `prep_impact` schema has no `required` key at all, where `mcp_tools.py:224` declares `"required": []`. Checked again for this review: the loaded `prep` schema also lacks `required` (`mcp_tools.py:91` declares `[]`), while `prep_search` keeps `"required": ["query"]`, so the layer drops empty `required` arrays. Some layer between the daemon and the model re-serialises the schemas; which one is unknown.
- Skills. The session's skill list contained `prep` from the user-level directory-form `SKILL.md` installed by the Paperclip skill installer, plus three project directory skills, and did not contain the repo's flat `.claude/skills/prep.md`. (sp-distribution, distribution verifier) SUMMARY: M9, fix-first #9; ledger: completeness/N4.

### Side effects on an indexed third-party repo

SourcePrep had written `AGENTS.md`, `.cursor/` and `.sourceprep/` into the OCC checkout and appended to its tracked `.gitignore`; `git status` shows them untracked or modified. Fine on one machine, but indexing modifies a third-party repo's working tree. (release-provenance) The verifier confirmed the details: the appended `.gitignore` lines 196-197 make every indexed repo show a modified `.gitignore`; `AGENTS.md` carries the pre-Phase-151 "ALWAYS call prep" block, which Claude Code v2.1.277+ loads as OCC's entire project instructions because OCC has no `CLAUDE.md`; a `.cursor/rules/prep.mdc` was created for a repo with no Cursor setup; and 5.7 MB of `.sourceprep/` is neither tracked nor ignored, so `git add -A` would commit it (ledger: completeness/N2, completeness/N3). SUMMARY: M26; opportunity 5.2e.

### Large and generated files

`archive/open_claude_code/cli.mjs`, the real decompiled client, is excluded by `max_file_bytes` (7.6 MB), which is the right call. But nothing tells the agent so. archive-decompiled asked how the client builds tool names and calls `tools/call`, got five v2 chunks at medium confidence (0.71) and nothing from the archive, and expected either archive hits or a note that the named file is outside the index. A follow-up query that named `cli.mjs` came back "high" (0.735) with no chunk answering it; v2 has no `mcp__` prefixing at all (`v2/src/tools/registry.mjs:96-107`). The agent mined the bundle with grep and sed. archive-decompiled's suggestion: index large generated or bundled files at symbol or string level, or say explicitly when a named file is excluded. No SUMMARY ID; it is the same silence DF9 describes for unparsed languages.

### Other retrieval misses

- OCC, "where is model pricing and cost tracking computed per API call": `rate-limiter.mjs`, `cache.mjs` and two `archive/` files at "medium" (top 0.61). It missed the pricing code: the `/cost` handler at `ui/commands.mjs:75-95`, `estimateCostUsd` at `optimize/store.mjs:167-170`, the price ladder at `optimize/router.mjs:26-30` and `ui/app.mjs:46-55`. The archive results are noise for a question about v2, the DF16 weighting problem again. (models-cost)
- OCC, "where are MCP server instructions from initialize injected into the system prompt": `client.mjs`, `index.mjs`, `read-mcp-resource.mjs` and `transport-sse.mjs`. Reasonable files for a feature OCC does not have, but nothing said it is not implemented, and the false "skip graceful cleanup" concept came attached. (sp-distribution)
- SourcePrep, `prep(task="review the agent-facing distribution surface …")`: "Relevant files" correctly named `rules_generator.py`, `mcp/server.py` and `a2a/__init__.py`, but "Modules in scope (role: Software Architect)" listed only a docs corpus ("Pipeline Reliability Evidence Corpus") and a README hub with in-degree 0, where the module holding `rules_generator.py`, `mcp_config.py` and `mcp_sse.py` was expected. (sp-distribution)

### Second-wave verifier notes

Eight of the nine verifiers did not call SourcePrep tools: mcp-protocol, mcp-output, distribution, llm, indexing, daemon-security, client-contract and occ-portability. Their rules were read-only, every tool call writes an audit row, and `prep_observe` save is a write. Their dogfood notes are therefore about telemetry and evidence, not tool quality.

- mcp-output read `audit_log.db` with `immutable=1`. The `result_chars` telemetry was decisive for the output-size claim: 2,114 rows, `prep` at most 12,654 chars, `prep_search` at most 7,522. An immutable read skips the WAL, so its data ended at the last checkpoint (2026-11-17 10:13 local); this document's read includes the WAL and sees 2,217 rows.
- client-contract noted that the table is named `audit_log`, not `events`, that rows are keyed by `event_type`, and that the client name is a JSON key inside `details`. Being read-only, it saved nothing and suggested the parent save two of its findings with `prep_observe(category="bug")` as `dogfood:` observations.
- llm found no `[Swarm` lines in the daemon logs since `8d67ff94` (`launchagent/daemon_20261115_223638.log`, `daemon_20261117_133329.log`), so the C1 `NameError` has no live occurrence yet and its evidence is static.
- indexing read the main checkout's `.sourceprep/*.jsonl` (built 2026-11-01) against source lines at `5864bc6e`, and flagged the 2-file SourcePrep CodeIndex. Its note calls `5864bc6e` the same commit as this branch, which is wrong: `5864bc6e` is two commits before this branch's base `24e7bac9`, and the two differ in four pipeline modules (`api/routers/pipeline.py`, `services/pipeline/orchestrator.py`, `recovery.py` and `state_machine.py`), two test files and three planning docs (`git diff --stat 5864bc6e 24e7bac9`). Of the files this document cites, only `orchestrator.py` changed; its line numbers here are as read at `24e7bac9`, one less than at `5864bc6e` (DF2).
- occ-portability noted that OCC carries its own `.sourceprep/`, so it is registered, and proposed testing whether `prep_search` would have found the unwired `RateLimiter` and the SSRF redirect gap faster than grep. The audit log answers the first: `RateLimiter` searches came back empty.
- completeness did call tools and reported the AMBIGUOUS error, the LOCATE miss and the line drift above. It found nothing more to take from the remaining OCC areas: web-fetch, todo-write and telemetry are stubs or generic; cron-create and the scheduler add nothing the daemon lacks; checkpoints live under `.claude/`, which `prep-walker` excludes (`engine/crates/prep-walker/src/lib.rs:143`); enter and exit-worktree are covered; send-message and teams are served by the shared `prep_observe` store; and `session.mjs` does not match real Claude Code's layout. The bash guard refused `git -C` on the OCC repo, so tracked status was checked by parsing OCC's index file read-only, and the exact `.gitignore` diff could not be extracted because the object is packed.

## Saved observations

Five `dogfood:` observations were saved through `prep_observe` at the end of the review, and two more at 19:10 UTC the same day, while the doc set was checked. All seven are on the SourcePrep project (where the defective code lives), category `bug`, visibility `shared`, not stale. `tools/dogfood_report.py` sweeps every registered project's store for the prefix. Contents were read back read-only from `prep_observations.db` for this document. The audit log shows the later pair cost one extra call: the first save attempt, at 19:10:08, resolved no project and ended in `ProjectSelectionAmbiguousError` (M2). Each of the seven saves returned 11,175 chars (Q121).

| Id | Anchor file | Saved (UTC) | What it records | Supports |
|---|---|---|---|---|
| `0b29a91f9247` | `engine/crates/prep-walker/src/lib.rs` | 16:03:19 | OCC indexed with no code structure (about 70 ESM modules, `imports: 2`, phantom hubs, `TESTS: test.mjs/`, empty symbol search, `registry.mjs` with no dependents); root cause in `detect_language` and the default include globs; 22 of 24 extension tables share the gap; OCC's `empty_scope` CodeIndex from `post_flight.py:208` | M19, C2, M21; #2, #13; DF1, DF2, DF7, DF11, DF12 |
| `750f8ce0ce28` | `engine/crates/prep-parser/src/python.rs` | 16:03:23 | `prep_impact` on `llm_client.py`: 26 dependents, 16 of them doc edges, 11 of 21 code importers missing; both `extract_import_from` bugs; 184 `Path` edges on `swarm_event_logger.py`; no edge-kind filter in `get_impact_graph` | H1; #4 |
| `10a214222bc7` | `src/prep/mcp/server.py` | 16:03:26 | Stale OCC index answering at "high" 0.81 with false summaries; `NODE_NOT_FOUND` for a newer file; no freshness in the header; atlas staleness ignores generator version; SourcePrep symbol hits 18-29 lines off | M23; #14; DF8; Phase 136 Part 06 |
| `adf028811227` | `src/prep/mcp/server.py` | 16:03:30 | `PROJECT_SELECTION_AMBIGUOUS` listing 23 projects from a registered worktree; no cwd and no `roots/list`; `local-agent-mode-prep` is 685 of 1,026 named calls and matches no budget key; `claude-code` last seen 2026-09-21; tip-footer race | M1, M2, L10; #6, #7; 5.1a, 5.1b |
| `5a9d139d39b8` | `src/prep/core/index.py` | 16:03:34 | SourcePrep code questions returning planning docs (four examples); Retry-After at "medium" 0.61; `clientinfo ✗` as a possible camelCase miss; multi-term LOCATE returning nothing; what worked (`handle_initialize`, OCC's `client.mjs`) | Filed against Phase 136 Part 01; corrected by `b60d07cccd90`; see below |
| `2601997d7f5e` | `src/prep/mcp/server.py` | 19:10:13 | SourcePrep context-mode `prep_search` timeouts: 16 failures in the window (15 `ReadTimeout`, 1 `ReadError`) after 35-91 s, the 65 s probe, the 30 s timeout plus one retry, the empty -32603 message, six failures that do not fit the pattern, and completed-search latency against OCC's | L5; Q39, Q119; "Errors and timeouts" |
| `b60d07cccd90` | `src/prep/mcp/server.py` | 19:10:17 | Correction to `5a9d139d39b8`: the docs-over-code results come from the two-file `included_paths` scope, and nothing in `prep` or `prep_search` says the code index covers two planning docs; who set the scope is unknown. Separately, `_result_is_empty` misses `prep_impact` results such as `Nodes: 1 \| Edges: 0` | Q130; "SourcePrep code searches returned the same two planning docs"; "Telemetry for the review window" |

Four of the first five need amending; this document does not write to the store. One correction has since been saved as a new observation; the four originals are unchanged in the store.

- `0b29a91f9247` and `adf028811227` point to `docs/CLAUDE_CODE_CLIENT_REVIEW_2026-11-17.md`. This phase renamed that file to `docs/Phase154_ClaudeCode-Client-Alignment/SUMMARY.md`, so both pointers dangle.
- `5a9d139d39b8` names the wrong cause and the wrong anchor. The planning-doc results come from SourcePrep's two-file `included_paths` scope, not from ranking in `index.py`; `clientinfo ✗` is correct for that scope; and the multi-term LOCATE misses are Part 04's explicit-intent exclusion. `b60d07cccd90` records the scope cause and the missing scope-coverage signal, anchored to `src/prep/mcp/server.py`; it does not mention the LOCATE point, and `5a9d139d39b8` itself is not marked stale.
- `10a214222bc7` attributes the line drift to the worktree. The drift is the edits since the 2026-11-01 build.

The two findings from this document that had no observation now have one: the SourcePrep context-search latency (16 timeouts in the window, reproduced at 65 s with no other MCP call in flight) is `2601997d7f5e`, and the `_result_is_empty` gap that hides empty `prep_impact` results from `dogfood_report.py` is the second part of `b60d07cccd90`.

## What worked well

- Symbol search on bare identifiers. `where is handle_initialize` was routed to LOCATE and returned the exact method in both server modes plus the Phase 77 section that discusses it, in well under a second. `pre_edit_brief`, `CloudRateLimitError`, `record_throughput_for_provider`, `_resolve_project_id_unchecked` and `handle_resources_read` were found the same way. Symbol mode stayed reliable while context mode was timing out.
- OCC "where is X" and "how does X work" questions. The right file ranked first for the MCP client (0.716), the agent loop (0.785), tool registration (0.750), the SSRF check (0.773), context compaction (`context-manager.mjs`, 0.715 for DQ3 and 0.74 for core-loop's threshold question) and the hook engine (0.73), and the self-optimize cascade files came back at high confidence (0.75). Every number checked in the summaries matched the source: 180000 tokens, the 0.80 threshold, 100-char truncation, keepRecent 6 and `MAX_TOOL_RECURSION_DEPTH` 50.
- The OCC README summary noticed on its own that the test counts disagree (991 against 903+ against 1,581) and that the ADR parity claims conflict, and the related-concepts block surfaced the clean-room concept for the provenance question.
- The positive control (DQ10) showed the symbol pipeline is sound wherever a language is parsed.
- Exclusions kept the 7.6 MB decompiled bundle, the vendored SDK and ripgrep, `rudevolution` and the `.tgz` out of the index.
- `prep_impact` on `server.py` listed seven real code importers among the doc edges (it missed `tests/test_mcp_server.py`), and the `[project: …]` header was right on every successful call.
- `_write_claude_hooks` returned an honest "No symbols found" for a function that does not exist.
- The dogfood telemetry loop worked. The `mcp_tool_call` rows settled the output-size question and the client table in SUMMARY section 3, and they are what made the timeout and AMBIGUOUS counts in this document possible.

## Already tracked elsewhere

Statuses are as recorded in `docs/Phase136_Dogfood-fixes/README.md`, last changed 2026-05-18 (`18a3226c`), and checked against the code at HEAD.

| Item | Path | Status | Relation to this review |
|---|---|---|---|
| Phase 136 Part 01, file-role split for search ranking | `docs/Phase136_Dogfood-fixes/Part01_FileRoleSplitForSearch/README.md` | Open. Spec ready since 2026-05-13 (triggered by a 2026-05-12 session in which an agent got planning docs three times and fell back to grep). Not implemented: no `planning_doc` role in `index.py`, no `tests/test_search_role_priors.py`. | SUMMARY's first draft and observation `5a9d139d39b8` attributed the docs-over-code results to it. This review's results are explained by the SourcePrep scope instead, so they are not new evidence for Part 01; SUMMARY section 8 and observation `b60d07cccd90` now say so. |
| Phase 136 Part 06, staleness indicator on MCP responses | `docs/Phase136_Dogfood-fixes/Part06_StalenessIndicator/README.md` | Open since the phase was planned on 2026-05-17; the README is a stub awaiting an implementation plan. Origin: Phase 82 FIX-9. No freshness envelope exists in `src/prep/mcp/`. | M23 and fix-first #14; the stale-OCC notes and observation `10a214222bc7`. Part 06 proposes a `_freshness` JSON envelope; SUMMARY proposes one header line, which survives text-only clients. |
| Phase 136 Part 04, LOCATE to EXPLAIN auto-fallback | `docs/Phase136_Dogfood-fixes/Part04_SearchIntentClassifier/README.md` | Shipped 2026-05-18 (`9c80a83a`), with 5 regression tests in `tests/test_prep_search_locate_fallback.py`. | Explains the multi-word LOCATE misses: the fallback deliberately skips `type=symbol` and pinned `intent`. |
| Phase 136 Part 11, atlas stale immediately after rebuild | `docs/Phase136_Dogfood-fixes/Part11_AtlasStaleAfterRebuild/README.md` | Shipped 2026-05-18 according to the phase README table; the Part's own README still says "Stub / awaiting implementation plan". The consumed-run-id check is in `generator.py:1749-1752`. | DF8 asks for a generator version on top of that check. |
| Phase 136 Part 02, Rust parser captures indented imports | `docs/Phase136_Dogfood-fixes/Part02_PrepImpactBimodalNode/` | Shipped 2026-05-18 (`e16023c8`). | The predecessor of H1. It fixed imports inside function bodies (the verifier confirms those are captured); the module-name and relative-dot bugs in `extract_import_from` remain. |

## Open questions

These come from the dogfood reader and from writing this document. [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md) holds the review-wide list.

- Which caller produced OCC's empty CodeIndex. The attribution to `post_flight.py:208` is by inference; the pipeline logs for `run-208c07c06141` were not read, and another caller could have passed `included_paths=[]` (Q30).
- Which include-glob config each pipeline stage reads. The structural stage used the 106-glob `config_manager` default while the registry holds the six-glob dashboard default and `repo_policy.json` a third set (Q31).
- Whether the November `all_complete` runs saw OCC's current tree. The files' mtimes (09:58 local on 2026-11-17) are later than the last run (08:33 local), and `auto_rebuild.enabled` is false (Q36).
- Why SourcePrep's `engine/` Rust sources are missing from its own trace graph, which has no `engine/` node and no `.rs` file although `repo_policy.json` includes `**/*.rs`. Answered while the doc set was checked: the structural stage used the registry's six-glob include list, which has no `*.rs` (Q33).
- How many symbols and edges the TypeScript grammar loses on real `.tsx` files beyond the verifier's zero-symbol count (Q35).
- Whether explicit-extension specifiers such as `./tools/registry.mjs` resolve once `.mjs` is enabled. They should, through the exact `path_set` match at `prep-graph/src/lib.rs:617-619`, if `.mjs` file nodes are in `path_set`; no build was run to confirm (Q34).
- Which of OCC's compaction claims mirror current Claude Code (Q47). The mechanism does not: Claude Code documents compaction as a summary of the conversation (Q17, partly answered), while OCC's string digest makes no model call. OCC's 80% threshold against Claude Code's per-model thresholds is still open.
- Who set SourcePrep's `included_paths` to the two planning READMEs, and when. The registry row was last updated 2026-10-19 and the CodeIndex built 2026-11-01 (Q130).
- Whether the knowledge-index supplement in `search.py:1431-1459`, which should add up to three knowledge chunks when the CodeIndex has fewer than 100 chunks, survives LOD compression. No agent reported a `knowledge-enriched` chunk, and the one off-scope chunk (sp-llm's Phase 82 doc) could equally have come from trace expansion (Q120).
- Why SourcePrep context-mode searches take about 9 to 91 s when the CodeIndex holds 80 chunks (Q119).
- Which layer rewrites tool schemas (integer to number, an added `$schema`, a dropped `required`) between the daemon and the model (Q40).
- Which connection supplied the compact instructions, given that every tool call is recorded under `local-agent-mode-prep`, whose name gets the verbose ones (Q25).
- Why every `prep_observe` save on the SourcePrep project, the review's five and the two later ones included, returned exactly 11,175 chars, when a save confirmation needs a few hundred (Q121).
