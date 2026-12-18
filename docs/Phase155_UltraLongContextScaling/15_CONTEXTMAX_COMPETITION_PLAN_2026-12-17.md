# Contextmaxxing competition plan and benchmark design

Date: 2026-12-17, 08:45 EST
Follows: [`14_BLIND_PAIR_JUDGMENT_2026-12-16.md`](14_BLIND_PAIR_JUDGMENT_2026-12-16.md)
Target: `https://subq.ai/contextmax`

This document records the competition rules, SourcePrep's positioning thesis, our verified SubQ benchmark evidence to date, the flagship >1M self-indexing benchmark design, the standalone showcase specification, and the remaining execution schedule before the deadline.

## 1. Competition rules, prizes and deadline

* Submission deadline: Friday, December 18, 2026 at 11:59 PM PT (Saturday, December 19, 2026 at 2:59 AM EST). Winners are notified the week of December 21, 2026.
* Total prize pool: $40,000 across five categories, each split evenly between cash and SubQ API credits: Grand Prize ($20,000), Best Coding Application ($5,000), Best Document Intelligence ($5,000), Best Agent Workflow ($5,000), and Most Viral ($5,000).
* Judging criteria (Subquadratic product, research and engineering staff): Use of Long Context (projects that would work just as well on a small-context model will not win), Technical Execution, Usefulness, and Originality.
* Mandatory submission steps: keep the code in a public repository with a `README.md` explaining how SubQ Savant is used; publish a post on X from a public account with a demo video or screenshots, a link to the repository, `@subquadratic`, `#BuiltWithSavant`, and `#contest`; and submit the official entry form at `subq.ai/contextmax`.
* Multi-model policy: other models may run alongside SubQ Savant as long as Savant handles the core long-context work.

## 2. Core positioning: compile once at 4M, query forever over MCP

Most entries built around a 4M-token model follow a chat-wrapper pattern: stuff a repository into a single prompt on every turn and ask a question. That pattern burns millions of input tokens per query and hits Subquadratic's concurrency physics directly: at 3M input tokens per request, the 5M concurrent input-token ceiling allows only one in-flight call at a time.

SourcePrep uses SubQ Savant's 4M window (`subq-savant-1.4`) as a whole-repository epistemic compiler:

* One 15-stage pipeline pass combines Rust tree-sitter structural indexing and local ONNX embeddings with SubQ Savant's 4M reasoning pass across files, clusters, concepts, Atlas, and structural audit.
* The compiled result is persisted locally as a graph of grounded summaries, cross-file dependencies, verified concept anchors, architectural audit findings, and immune-system antibodies.
* Coding agents (Claude Code, Cursor, OpenAI Codex, VS Code, Windsurf, Antigravity) query that compiled graph in milliseconds over MCP (`prep`, `prep_search`, `prep_impact`, `prep_audit`, `prep_concepts`) instead of re-sending megabytes of source code on every turn.

SourcePrep also implements SubQ-specific systems engineering already verified in this phase: continuous window-scaled prompt budgeting (`src/prep/core/prompt_budget.py`), 2D scheduler pacing against SubQ's 10 concurrent requests, 5M concurrent input tokens, and 5M input TPM limits (`src/prep/services/pipeline/scheduler.py`), and shared-prefix leader-warm gating (`src/prep/core/prefix_gate.py`).

## 3. Verified data inventory (0.8M frozen Labor Ethics run)

From [`13_FROZEN_COPY_PAIR_RESULTS_2026-12-16.md`](13_FROZEN_COPY_PAIR_RESULTS_2026-12-16.md), [`14_BLIND_PAIR_JUDGMENT_2026-12-16.md`](14_BLIND_PAIR_JUDGMENT_2026-12-16.md), and `tests/eval/results/p155_subq_benchmark/LaborEthicsFrozen_subq-large_2026-12-16/`:

### Mechanics, caching and cost

* Frozen copy scope: 108 files (~0.8M tokens), identical SHA-256 content hashes across baseline (`deepseek-v4-pro:cloud`) and SubQ (`subq-savant-1.4`) runs in `large_model`, with `glm-5.3-flash:cloud` in `small` and `coordinator` and `kimi-k2.7-code:cloud` in `code`.
* SubQ recorded usage: 148 SubQ calls (plus 3 streams stopped at character caps with no usage record), 9,726,281 input tokens, 4,823,808 cached input tokens (49.6% cache hit rate overall), 453,362 output tokens (287,645 reasoning tokens), and $0.7652 ($0.77) recorded cost.
* Stage cache-read rates from `llm_calls.jsonl`: `clustering` hit 76.2% cached input (2,359,424 of 3,097,525 tokens across 56 calls), `audit` hit 75.0% (1,958,400 of 2,612,013 tokens across 4 calls), `concepts` hit 30.2% (314,368 of 1,039,510 tokens across 21 calls), and `atlas` hit 19.3% (188,544 of 979,334 tokens across 7 calls).
* Completeness and grounding: 108/108 files enriched, 52/52 modules synthesized, 12 active concepts saved with 95.0% anchor resolution (60 anchors), 36 antibodies derived, 4,383-character Atlas, and 97.8% audit cited-path existence (634 cited paths, vs 92.1% for the baseline). Wall time was 81.7 minutes (vs 14.2 minutes baseline).

### Blinded evaluation and fixes discovered

* Two blinded reviewers (`claude-fable-5-2` and `claude-opus-5-5`, X/Y swapped) checked 1,478 statements across 22 items (20 files, concepts, audit summary) against the raw source files, agreeing on 21 of 22 items.
* Overall preference: 15 of 22 for SubQ (16 of 22 for Reviewer 2), 5 for baseline, 1 to 2 equal. Wrong-statement rate was 4.1% to 5.4% on the SubQ run vs 8.4% to 9.9% on the baseline.
* Confounding factor recorded honestly in `14_BLIND_PAIR_JUDGMENT_2026-12-16.md`: `deepening` rewrote 60 of 108 rows on the SubQ run vs 20 of 108 on the baseline, and reviewers strongly preferred rewritten rows over enrichment-only rows.
* Four pipeline defects exposed by the blind review were fixed immediately after scoring: Latin-1 SSE stream decoding (`0c75e0c1`), NFKC input folding mutating regexes (`6dc3be6e`), missing `imports`/`tests`/`tested_by` relation labels (`d29af7b9`), and silent single-file truncation (`543e7a9a`).

## 4. Gaps to close before submission

1. No >1M-token benchmark run yet (highest priority for Judging Pillar #1): Labor Ethics (~0.8M tokens) fits inside a 1M model. We need a controlled run on a public 2M to 3.5M codebase that exceeds 128K, 200K and 1M context ceilings, paired with a window-capped control run on the same frozen files.
2. Two targeted SubQ pipeline fixes before the flagship run: scale `TASK_MAX_CHARS["group_reasoning"]` (currently 8,000, which cut off single-pass whole-repo group reasoning on SubQ) and retry on cut answers; tighten batched `cross_references` field discipline (where 19 of 48 enrichment-pass SubQ rows emitted no cross-references).
3. Public repository readiness (deferred until code and showcase are complete): `main` is currently 127 commits ahead of `origin/main` (`MagneticAnomaly/SourcePrep`) and has not been audited or pushed yet. Pushing publicly and updating `README.md` with SubQ Savant setup instructions happen only after the code fixes and showcase data are complete.

### Status of gap 2 (2026-12-17)

Both fixes are in the code and unit-tested. The flagship run of 2026-12-17 was their first against a live model. It completed, and it exercised neither retry: no group answer was cut, and no batched answer came back without cross references. The wider fan-out limits are what kept group reasoning from failing. "Arm A result" in §5 has the figures. The 128K control run of the same day exercised neither retry either.

Group reasoning (`src/prep/core/group_reasoning.py`, `tests/test_p155o_group_reasoning_max_chars.py`):

* From a 250K window up, a group's request gets the window's output reserve and a cap of 96,000 characters, in place of 8,192 tokens and 8,000 characters. On `subq-savant-1.4` that is 65,536 tokens. A smaller window, or one that is not known, keeps the old limits (commit `a7607336`).
* An answer that was cut is asked for once more with twice the tokens and characters, inside the model's output limit and the 96,000 ceiling. On SubQ the first request is already at both, so the second is the same request again. A stored row keeps about 18,000 characters at most, so an answer cut at 96,000 ran away, and more room would let it run further.
* The first answer is kept when the second request fails, comes back empty, or is cut at a shorter length. A cut answer still parses to a row, which is what the stage saved before.
* The swarm fan-out waits 2,400 seconds for the next group on a large window, where it waited 180, and allows the whole fan-out 3,600 seconds at least, where it allowed 900. It aborts when either runs out, and group reasoning then raises and the stage fails. A SubQ group request took 38 to 94 seconds to reach the old cap of 8,000 characters. At the slower rate an answer that runs to 96,000 streams for about 19 minutes, and a group asked twice for 38 with no completion in between. The first version of this fix waited 600 seconds and left the total at 900; both were raised before the flagship run (commit `fc705917`).
* A request that stops streaming is still ended by the client after 600 seconds. How fast the SubQ model writes a long answer has not been measured, so these two limits are sized from the 8,000-character figures. The flagship run did not measure it either: its longest group answer was 14,580 characters.
* The flagship run needed the two limits for a reason they were not sized for. One request, for a group of 5 files and 5,645 prompt tokens, took 1,454 seconds to answer, and the other 81 groups had finished 1,387 seconds before it. The client logged nothing for that request in between, so whether it streamed slowly or waited is not known. Nothing limits how long one group's request may take short of the fan-out's own limits, so the stage waited 23 minutes for it.

Cross references in batched enrichment: the cause was not the prompt wording. Two answers of the frozen SubQ run left `cross_references` and other optional fields out of every row, which the answer schema allowed. The schema now requires every field, and a batched answer that comes back without cross references is asked for once more. [`14_BLIND_PAIR_JUDGMENT_2026-12-16.md`](14_BLIND_PAIR_JUDGMENT_2026-12-16.md) has the evidence under "A batched answer can leave fields out of every row".

## 5. Flagship >1M benchmark design (SourcePrep self-index)

SourcePrep's own live codebase provides an ideal public, multi-language >1M test target because every judge can inspect cited files and line numbers directly on GitHub once pushed.

### Measured scope of SourcePrep's indexed files

From `.sourceprep/trace_manifest.json` (2,424 total files today, ~8.24M tokens including historical phase docs):

| Directory bucket | Files | Size (MB) | Est. tokens (~3.8 chars/tok) | Include in flagship scope? |
| :--- | ---: | ---: | ---: | :--- |
| `src/` (Python + Rust engine) | 447 | 7.14 | ~1.88M | Yes |
| `packages/` (UI, VSCode, plugin) | 485 | 3.14 | ~0.83M | Yes |
| `docs/core` (architecture, API, CLI, guides) | 59 | 0.75 | ~0.20M | Yes |
| `websites/` (marketing, docs, support, payments) | 125 | 0.70 | ~0.18M | Optional (brings total to ~3.2M) |
| `tools/` + `_root` + `public/` | 45 | 0.47 | ~0.12M | Yes (`tools/` + `_root`) |
| `docs/Phase*` + `docs/superpowers` | 1,230 | 19.11 | ~5.03M | Exclude (historical logs/plans) |

Core scope (`src/` + `packages/` + `docs/core` + `tools/` + `_root`) totals roughly 1,040 files and ~3.0M tokens, sitting inside Savant's 4.19M window with headroom for output reserves and prompt framing.

### Controlled comparison protocol

* Snapshot a frozen copy of SourcePrep at the benchmark commit (excluding `docs/Phase*`, `docs/superpowers`, `tests/`, `archive/`, and `.impeccable/`) so input hashes stay immutable.
* Arm A (4M SubQ): `subq-savant-1.4` (`https://api.subq.ai/v1`) in `large_model` (4,194,304 context window), `glm-5.3-flash:cloud` or `deepseek-v4.1-flash:cloud` in `small`, `kimi-k2.7-code:cloud` in `code`.
* Arm B (128K-capped control): cap `effective_context` to 131,072 on the same frozen files so `prompt_budget.py` activates traditional chunked/truncated behavior (`augmenter.py` line limits, chunked synthesis, reduced group/bundle sizes).
* Evidence to capture from both runs: stage-by-stage call counts, peak prompt tokens, prefix cache-read ratio, 2D token-gate pacing, wall time, USD cost, cross-package dependency recall, audit findings citing cross-package edges or stale core docs, and concept anchor verification rate.

### Arm A result (2026-12-17)

The capture is `tests/eval/results/p155_subq_benchmark/SourcePrepFrozen_subq-large_2026-12-17` (git-ignored). The frozen copy is commit `ab8b64c3` with `src/`, `packages/`, `tools/`, `docs/` without the phase docs, and the root files: 1,076 files indexed, 12.20 MB. Its checksums are in `frozen_input/` beside the capture. The daemon ran the pipeline code of `fc705917`. Arm B's result follows this section.

* All 15 stages completed in 210.2 minutes. Enrichment took about 113 of them and group reasoning 28.
* The run made 2,100 model requests, 680 of them to `subq-savant-1.4`: 43.7M prompt tokens, 26.3M of those read from cache, 2.05M output tokens, $3.03.
* The largest request was the audit's at 2,343,604 tokens, sent 4 times, 3 of them read from cache. No request reached the ~3.0M estimated above. What the audit request holds has not been compared with the file list.
* Group reasoning ran 82 groups, the 4 largest of 120 files each, with prompts of 350,000 to 372,000 characters. 7 answers were longer than the old cap of 8,000 characters, the longest 14,580, and none was cut. The fan-out took 1,654 seconds because of the one slow request described under "Status of gap 2". The first version's limits (600 seconds for the next group, 984 in all for 82 groups) would have aborted it and failed the stage. The coordinator's answer did not parse, so the groups ran with the default assignments.
* Enrichment wrote 1,068 rows, 1,052 of them with a cross reference (99%). The frozen Labor Ethics SubQ run of 2026-12-16 had 87 of 108, and run 6 before it 103 of 104, so this run does not show what the stricter schema changed. Two batches of 50 files were cut at 46,500 output tokens, with rows for 0 and for 37 of the 50, and the files left out were asked for again.
* In clustering, 24 SubQ answers ended with no text after 190 to 310 reasoning tokens. 19 were asked again, and 5 clusters failed with no answer either time. One HTTP 429 lowered the SubQ limit from 10 to 8; it was back at 10 within three minutes.
* What the four model-written audit reports cite is counted under "Arm B result and comparison", with one method for both runs. It replaces the earlier count of 153 paths, which left out paths written without their leading folders.

### Arm B result and comparison (2026-12-17)

The capture is `tests/eval/results/p155_subq_benchmark/SourcePrepFrozen_subq-128k_2026-12-17` (git-ignored), and `SourcePrepFrozen_compare_128k-vs-full_2026-12-17/comparison.md` beside it is the output of `tools/pipeline_run_compare.py` for the two runs. Arm B ran on the same frozen copy and the same daemon code as Arm A, with `model_overrides["subq-savant-1.4"].effective_context` set to 131,072 on the Subquadratic endpoint. It started from Arm A's leftover index under the rebuild barrier, and the comparison tool confirms that both runs' structural stages recorded the same content hashes for all 1,076 files. After the capture the cap was removed and Deep reasoning set back to `deepseek-v4-pro:cloud`.

What the cap limited:

* Every SubQ prompt in Arm B was under the cap. The largest was 94,694 tokens. Arm A sent 33 SubQ requests over 131,072 tokens.
* The batch profile was not capped. It reads the model's listed window, so enrichment still planned batches of up to 50 files. Only the token packing follows the cap.
* The other slots were not capped. Fast sync's requests on `kimi-k2.7-code:cloud` and `glm-5.3-flash:cloud` ran up to 207K and 230K tokens in both runs.
* The cap also lowers some output limits and switches the pipeline to its small-window paths. Concept synthesis was limited to 16,000 output tokens, where Arm A's concept stage has an answer of 16,875. Each audit report was limited to 15,000 characters, where Arm A's run to 40,420. Concept seeding sent one request per module. Arm B therefore measures SourcePrep as it runs for a 128K model, which differs from Arm A in more than prompt size.

| Measure | Arm B (128K cap) | Arm A (4M window) |
| :--- | ---: | ---: |
| Wall time, minutes | 104.3 | 210.2 |
| Requests, all models | 2,321 | 2,100 |
| SubQ requests | 902 | 680 |
| SubQ prompt tokens | 3.51M | 43.7M |
| SubQ prompt tokens read from cache | 0.27M | 26.3M |
| SubQ output tokens | 1.97M | 2.05M |
| SubQ cost | $1.31 | $3.03 |
| Largest SubQ prompt, tokens | 94,694 | 2,343,604 |
| Enrichment, minutes | 41 | 113 |
| Enrichment rows with a cross reference | 1,043 of 1,068 | 1,052 of 1,068 |
| Enrichment cross references, share that resolve | 3,419, 93.7% | 3,998, 95.2% |
| Groups reasoned over | 115 | 82 |
| Largest group prompt, tokens | 3,071 | 97,434 |
| Group blast-radius references, share that resolve | 962, 71.3% | 704, 64.9% |
| Modules | 248 | 258 |
| Module rationale entries | 25 | 255 |
| Concepts, active | 15, 13 | 22, 18 |
| Concept anchors | 59 | 106 |
| Atlas, characters | 1,884 | 4,844 |
| Audit prompt, tokens | about 30,000 | 2,343,604 |
| Four written audit reports, characters | 54,338 | 92,609 |
| Distinct file paths those reports cite | 89 | 226 |
| ... exact path in the frozen copy | 72 | 143 |
| ... tail of a real path | 14 | 50 |
| ... not found | 3 | 33 |
| Distinct code names those reports cite | 9 | 185 |
| ... found in the frozen source | 7 | 172 |

Arm B's SubQ totals are slightly low. Three of its four audit requests, each with a prompt of about 123,000 characters, have no `llm_api_call` row. Those are the three whose streams the output monitor cut. The one that ran to its end is recorded.

What differed:

* The audit is where the window changed what the model saw. Arm A's four reports were written from a 2.34M-token prompt that holds the source. Rebuilding that prompt's source section from the run's snapshot with `build_budgeted_source_bundle` gives 615 files and 7,130,081 characters, chosen from 824 priority paths (hotspots, files with critical or warning findings, the top 200 hubs), each file cut at 30,000 characters; the prompt itself was not stored. Arm B's were written from about 30,000 tokens of structural findings and summaries, with no source: the audit builds a source section only for a window of 250,000 tokens or more (`core/audit/synthesizer.py`). Arm B's architecture, gap and tech-debt reports were each cut at 15,000 characters, and its gap analysis stops mid-sentence inside the inventory, with no priority ranking and no diagrams. Arm A's gap analysis lists 39 gaps, ranks them and draws seven dependency diagrams.
* Arm A's reports name code. They cite 185 distinct functions, classes and variables against Arm B's 9. Of Arm A's 13 names that are not in the source, the 8 read in context are names the report proposes, for new classes, accessors or settings (`SlotRegistry`, `holds_snapshot()`, `workspaceContains`). Its 33 paths that were not found have not been classified one by one. They include two placeholders, a phase doc left out of the copy and build outputs.
* Four of Arm A's gap findings were checked against the frozen source, and all four hold. `api/routers/_llm_helpers.py` and `services/pipeline/_model_resolution.py` are the same 58 lines apart from the docstring, and nothing imports the first (GAP-22). `_validate_s3_endpoint` and `_check_secrets_permissions` in `services/remote_sync.py` are defined and never called, and `is_safe_url` in `api/routers/llm.py` returns `True` when the DNS lookup fails (GAP-36). `a2a_handler` in `api/routers/opportunities.py` builds a new `A2AHandler` on every request (GAP-37). In `api/routers/roadmap.py`, `create_node`, `delete_node`, `reorder_nodes` and `answer_question` do not take the per-project lock that `update_node` takes (GAP-38). Arm B's gap analysis restates the structural analyzers' findings: import cycles, import counts between modules and duplicate-file scores.
* Concept seeding took different paths. Arm A packed 258 modules into 9 requests and seeded 255 module rationale entries. Arm B sent one request per module, 248 in all, and its synthesis kept 25. In Arm B one synthesis answer in the next pass was cut at 16,000 output tokens, 14,792 of them reasoning, and 3 entries were salvaged from it, so its 21 candidates against Arm A's 52 are not only an effect of smaller prompts.
* Group reasoning at 128K ran 115 groups under the usual limits (180 seconds for the next group, 1,380 in all) and finished in 308 seconds with every group answered. No request was slow this time.
* Neither run exercised the group-answer retry or the cross-reference retry. Arm B did exercise two older ones: a batch of 50 files came back with rows for 5 and the other 45 were asked for again, and one deepening answer was cut at 12,009 characters and asked for again with a larger limit.
* In Arm B's clustering, 25 SubQ answers ended with no text after 173 to 327 reasoning tokens. 22 were asked again and 3 clusters failed, against 24, 19 and 5 in Arm A. Two HTTP 429s each lowered the SubQ limit from 10 to 8.

Limits of the comparison:

* Each arm ran once. Stages that never use SubQ still differ between the runs: inferred edges are 198 and 250 with a Jaccard overlap of 0.224, and Arm B lost three batches of that stage (126 items) to 120-second read timeouts on the local Ollama endpoint. Module co-membership overlaps at 0.285. A difference in a downstream count is therefore not evidence about the window by itself.
* The comparison tool's counts point both ways. Arm B resolves more of its blast-radius references and more of the paths across all five audit files (98.5% against 93.3%, dominated by the generated component inventory). Arm A resolves more of its enrichment cross references and has more concepts, anchors and atlas text.
* No blind judgment of the two runs' outputs has been made, as doc 14 made for Labor Ethics.

## 6. Standalone showcase page specification (`websites/contextmax/`)

The initial submission centerpiece will live as a standalone, zero-dependency static web application in `websites/contextmax/` (`index.html`, `styles.css`, `app.js`, `data/showcase_data.json`), styled in SourcePrep's Broadsheet editorial aesthetic (warm archival paper ground, crisp serif display and monospace telemetry, accessible interactive controls, no fabricated figures).

A deterministic exporter (`tools/p155_contextmax_export.py`) generates `websites/contextmax/data/showcase_data.json` directly from capture folders under `tests/eval/results/p155_subq_benchmark/`, stripping absolute machine paths and secrets. The showcase opens with verified data from the 0.8M frozen Labor Ethics captures and SourcePrep's measured ~3.0M repo scope, and reserves structured slots (`--flagship-subq`, `--flagship-capped`) that populate automatically once the SourcePrep 3M self-index runs finish.

Required showcase sections:

1. Masthead and thesis ("Compile once at 4M, query forever over MCP") with verified KPI cards.
2. Interactive Window Ladder plate (128K vs 1M vs 4M prompt-budget mechanics and cross-repo findings comparison).
3. Stage-by-stage SubQ telemetry and 2D scheduler pacing plate (input vs cached tokens, reasoning vs visible output, concurrency and cost).
4. Interactive Artifact Explorer (Codebase Atlas, Verified Concepts with file anchors, Structural Audit Findings, and sample MCP tool responses).
5. Engineering honesty and blind evaluation plate (1,478 fact-checked statements, deepening-pass confound disclosed, five real pipeline bugs caught and fixed).
6. Reproducible SubQ API configuration and submission links footer.

## 7. Execution schedule (through Friday Dec 18, 11:59 PM PT)

1. Sprint 1 (Thu morning, active): land this plan doc, implement the `group_reasoning` cap scaling + cut-answer retry and batched `cross_references` prompt fix, build `tools/p155_contextmax_export.py`, and build the standalone `websites/contextmax/` showcase populated with verified data.
2. Sprint 2 (Thu afternoon/evening): restart the daemon on the fixed code, run the flagship 3.0M SourcePrep self-index on `subq-savant-1.4` and the 128K-capped control, inspect real cross-repo findings, and regenerate `showcase_data.json` with live 3M vs 128K metrics.
3. Sprint 3 (Fri morning/afternoon): polish showcase copy and visuals against the 3M findings, update `README.md` with SubQ Savant setup and benchmark summary, audit repository hygiene, and push public `MagneticAnomaly/SourcePrep`.
4. Sprint 4 (Fri evening, target 8:00 PM EST / 5:00 PM PT): record a 60 to 90 second demo video showing the live 4M build, compiled Atlas/Audit/Concepts, and instant MCP queries in a coding agent; deploy the standalone page; post on X tagging `@subquadratic` with `#BuiltWithSavant` and `#contest`; submit the form at `subq.ai/contextmax`.
