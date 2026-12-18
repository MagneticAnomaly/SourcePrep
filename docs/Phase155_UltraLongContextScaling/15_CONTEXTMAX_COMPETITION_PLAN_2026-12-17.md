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
* The largest request was the audit's at 2,343,604 tokens, sent 4 times, 3 of them read from cache. No request reached the ~3.0M estimated above. What the audit request held is estimated under "Arm B result and comparison".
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

* The audit is where the window changed what the model saw. Arm A's four reports were written from a 2.34M-token prompt that holds the source. The prompt itself was not stored, so what it held is an estimate: about 680 of the 824 priority files (hotspots, files with critical or warning findings, the top 200 hubs), line-numbered and each cut at 30,000 characters, about 7.6M characters in all. The source section's size follows the client's running estimate of characters per token, which the daemon adjusts after every request, so it cannot be rebuilt exactly. The estimate comes from Savant's own token counts, taken on 2026-12-17 with a 64-token output limit: the rest of the prompt is 208,428 tokens, and two samples of the priority files run 3.57 and 3.54 characters per token, which leaves about 7.6M characters for the recorded 2,343,604 tokens. An earlier version of this section gave 615 files and 7,130,081 characters. That rebuild assumed 4.0 characters per token and measures about 2.21M tokens, short of the recorded count. Arm B's were written from about 30,000 tokens of structural findings and summaries, with no source: the audit builds a source section only for a window of 250,000 tokens or more (`core/audit/synthesizer.py`). Arm B's architecture, gap and tech-debt reports were each cut at 15,000 characters, and its gap analysis stops mid-sentence inside the inventory, with no priority ranking and no diagrams. Arm A's gap analysis lists 39 gaps, ranks them and draws seven dependency diagrams.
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

### Arm C result: the whole codebase in the audit request (2026-12-18)

The capture is `tests/eval/results/p155_subq_benchmark/SourcePrepFrozen_subq-whole_2026-12-18` (git-ignored), and `SourcePrepFrozen_compare_priority-vs-whole_2026-12-18/comparison.md` beside it compares it with Arm A. Arm C ran on the same frozen copy with the full 4,194,304 window and no model overrides. The comparison tool confirms that both runs' structural stages recorded the same content hashes for all 1,076 files, and both indexed the same 1,071.

What changed in the code: Arm A's audit sent a priority selection of files, line-numbered and each cut at 30,000 characters. From a window of 1M tokens up, the audit now sends every indexed file whole and without line numbers when the prompt fits the input budget at 3.8 characters per token, and keeps the priority selection when it does not (`WHOLE_SOURCE_MIN_WINDOW` and `_whole_codebase_bundle` in `core/audit/synthesizer.py`, `tests/test_p155p_audit_whole_codebase.py`). Each run now records what its audit sent, as an `audit_source_bundle` event in `pipeline_telemetry.jsonl`. The daemon ran the pipeline code of `70b13a52` plus this change, which was not committed at the time.

Why without line numbers: the copy does not fit with them. Savant's own token counts on this codebase, taken on 2026-12-17 with a 64-token output limit:

| Text | Characters per token |
| :--- | ---: |
| The audit prompt without its source section (851,055 characters) | 4.08 |
| Source without line numbers (89 files) | 3.98 |
| The same 89 files with line numbers | 3.53 |
| Two samples of the priority files with line numbers (77 and 103 files) | 3.57, 3.54 |

Line-numbered, the 1,071 files are 14,204,049 characters, about 4.0M tokens, and with the rest of the prompt about 4.2M, more than the window. Without line numbers they are 12,087,122 characters. Arm A's four reports cited a line number once in 92,000 characters, so the reports lose little.

* All 15 stages completed in 158.1 minutes. Enrichment took 60 of them against 108 in Arm A, with the same 33 requests and the same 4.25M prompt tokens, so that difference is how fast the provider answered.
* The run made 2,149 model requests, 729 of them to `subq-savant-1.4`: 51.0M prompt tokens, 33.0M of those read from cache, 2.01M output tokens, $3.14.
* The audit recorded mode `whole`: 1,071 of 1,071 indexed files, none left out, 12,087,122 characters of source in a prompt of 12,994,090 characters. Its four requests were 3,224,908 to 3,224,974 prompt tokens, 76.9% of the window. The first was not cached and the other three each read 3,224,704 tokens from cache. The four spanned 12.1 minutes and cost $0.45, against 4.1 minutes and $0.33 in Arm A.
* A request with the same prompt built offline, sent before the run with a 64-token output limit, measured 3,210,962 tokens and returned its first byte after 25 seconds.
* Outside the audit the largest request was the atlas's, 794,583 tokens. 10 SubQ requests were over 262,144 tokens and 4 over 1,048,576, the same counts as Arm A.

| Measure | Arm A (priority selection) | Arm C (whole codebase) |
| :--- | ---: | ---: |
| Audit prompt, tokens | 2,343,604 | 3,224,974 |
| Files whose source the audit prompt held | about 680, each cut at 30,000 characters | 1,071, whole |
| Four written audit reports, characters | 92,609 | 107,686 |
| Gap analysis, characters | 40,420 | 61,864 |
| Gaps the gap analysis lists | 39 | 66 |
| Tech-debt report, characters | 19,970 | 9,568 |
| Indexed files the four reports cite | 161 | 196 |

The last row counts backticked names that resolve to exactly one indexed file by full path, path tail or file name. It is a stricter count than the one under "Arm B result and comparison", which took every path-like string.

Five of Arm C's gap findings were checked against the frozen source. Three hold in full and two in part:

* GAP-53 holds. In `core/stage_manifest.py`, `to_dict` writes `group_reasoning` and `from_dict` never reads it.
* GAP-54 holds for the three stores checked. The module docstrings of `services/concept_store.py`, `observation_store.py` and `antibody_store.py` each say the store uses the shared `prep_settings.db`, and each opens its own file (`prep_concepts.db`, `prep_observations.db`, `prep_antibodies.db`).
* GAP-61 holds on every item checked. `docs/CLI.md` is 762 lines and `cli.py` 2,287, as the report says. The doc has `pip install prep`, `.runprep/` and `~/.local/share/runprep`, and it has no entry for `prune`, `relink`, `trust`, `sync-headless` or `rules-regenerate`, which `cli.py` defines. Arm A's gap analysis already had this one (its GAP-32).
* GAP-55 holds in part. `core/audit_log.py` sets `journal_mode=WAL`, and the docstring of `services/pipeline/concurrency_store.py` says WAL is unreliable on USB, as quoted. The report says every other store uses `DELETE`; `core/project_registry.py` also sets WAL, which it missed.
* GAP-64 holds in part. The project tree in `README.md` lists `core/registry.py`, `core/code-graph.py`, `core/llm.py`, `api/projects.py`, `api/search.py` and `api/code-graph.py`, none of which exist. The report also says the README names `~/.local/share/runprep` and `~/.runprep/`. It does not; those names are in `docs/CLI.md`.

Arm A's reports do not mention the subjects of GAP-53, GAP-54 or GAP-55.

Limits:

* Each arm ran once, and the runs differ in stages the change does not touch: modules are 258 and 295 with a co-membership overlap of 0.302, inferred edges 250 and 359 with an overlap of 0.24, concepts 22 and 19. The longer gap analysis is therefore not shown to come from the wider source section.
* The checked findings do not show what the wider source section added (corrected 2026-12-18 after the 1M control). Before its source section, the audit prompt carries up to ten tech-debt items per module that the enrichment stage wrote from reading each file whole (`core/audit/analyzers/tech_debt.py`), and enrichment works the same way at any window. Arm C's prompt, rebuilt offline from its capture, carries the facts behind GAP-53, GAP-55 and two of GAP-54's three stores in that section. The enrichment stage of all three runs recorded GAP-53 and GAP-55 (table under "1M control result"). Arm A's rebuilt prompt carries neither: which ten items a module shows depends on how that run clustered the files. `core/stage_manifest.py` (GAP-53) is not on the priority list, the files behind GAP-54 and GAP-55 are at positions 488 to 632 of it, and `README.md` and `docs/CLI.md` are at 4 and 12.
* GAP-61 to GAP-63 say they repeat "the docs audit". A handoff of that audit is in the copy (`docs/handoffs/2026-12-17-docs-site-audit-methodology-handoff.md`), so those three restate a record the model was given.
* The frozen folder was not put back to its checksum list before this run, as it was before Arm B. `AGENTS.md` and `CLAUDE.md` held the managed blocks a run writes at its start, and Arm B's `SOURCEPREP.md` was present. `SOURCEPREP.md` is not indexed, and the indexed file set is the same in all three runs.
* No blind judgment of the reports has been made.

### 1M control result (2026-12-18)

The capture is `tests/eval/results/p155_subq_benchmark/SourcePrepFrozen_subq-1m_2026-12-18` (git-ignored), and `SourcePrepFrozen_compare_1m-vs-whole_2026-12-18/comparison.md` beside it compares it with Arm C. The run used the same frozen copy and the same daemon process as Arm C (started 2026-12-18T03:25:20Z). `subq-savant-1.4` was capped at 1,048,576 tokens with `model_overrides["subq-savant-1.4"].effective_context` on the Subquadratic endpoint, which gives an input budget of 891,289 tokens. The comparison tool confirms the same content hashes for all 1,076 files.

The answers still come from Savant, so the run shows what the pipeline sends when the window is 1M, not how a 1M-window model would read it. As in Arm B, the cap governs how much is packed into a request, and the batch profile still reads the listed 4M window.

* All 15 stages completed in 165.3 minutes. The run made 2,266 model requests, 846 of them to `subq-savant-1.4`: 48.2M prompt tokens, 33.2M of those read from cache, 2.09M output tokens, $2.88.
* The largest request was the audit's, 740,035 tokens. No request exceeded 1,048,576 tokens and 11 exceeded 262,144.
* The audit recorded mode `priority`: 106 of the 1,071 indexed files, line-numbered and each cut at 30,000 characters, 1,850,254 characters of source in a prompt of 2,776,806. Its four requests were 739,969 to 740,035 tokens, 70.6% of the capped window. The first was not cached and the other three each read 739,840 tokens from cache. The four cost $0.12.
* The source section is half the input budget, converted to characters. The daemon converts with a per-model average it learns from the provider's token counts (`record_token_ratio` in `core/model_capabilities.py`), about 4.15 characters per token when the audit ran. That is why the section is 1.85M characters and not the 1.78M that the default of 4.0 gives.
* The whole codebase cannot be sent at this size. Without line numbers it is 12,087,122 characters, 3.2M tokens in Arm C.
* The atlas request was 351,438 tokens, against 794,583 in Arm C. The atlas's source block is tiered by window: up to 2,400,000 characters from 4M, 800,000 from 1M and 120,000 from 250K (`core/atlas/generator.py`). Arm C's atlas request is smaller than a 1M window's input budget, so this difference comes from the tier rule and not from what a 1M window can hold.
* The run ended with 53 concepts, 48 of them active, against 19 and 16 in Arm C. The concept curator's one request to Savant timed out after 600 seconds and the stage kept the uncurated set (`editorial_curator_complete` with `fallback_used: true`). In Arms A and C the curator cut 36 and 41 active concepts to 18 and 16. The difference is that timeout, not the window.

| Measure | 1M control | Arm A (4M, priority selection) | Arm C (4M, whole codebase) |
| :--- | ---: | ---: | ---: |
| Audit prompt, tokens | 740,035 | 2,343,604 | 3,224,974 |
| Share of the run's window | 70.6% | 55.9% | 76.9% |
| Files whose source the audit prompt held | 106, each cut at 30,000 characters | about 680, each cut at 30,000 characters | 1,071, whole |
| Four written audit reports, characters | 89,674 | 92,609 | 107,686 |
| Gap analysis, characters | 26,468 | 40,420 | 61,864 |
| Gaps the gap analysis lists | 20 | 39 | 66 |
| Tech-debt report, characters | 15,659 | 19,970 | 9,568 |
| Indexed files the four reports cite | 135 | 161 | 196 |
| File lengths stated for files over 30,000 characters: real length | 4 | 7 | 35 |
| The same: length of the first 30,000 characters | 1 | 9 | 0 |

**File lengths are the one difference that follows from the source section.** The priority selection heads each file with the line count of the text it sends, and that text is cut at 30,000 characters (`_format_block` in `core/source_bundle.py`). Both runs that used it report the cut's line count as the file's length. Arm A's reports give `App.tsx` 947 lines, `llm_client.py` 788, `llm.py` 772 and `server.py` 723; the files have 2,106, 2,685, 2,271 and 1,424. The 1M control calls `GraphEnrichmentPipeline.tsx` a 683-line component and gives `llm_client.py` 788 lines; the files have 2,467 and 2,685. Arm C sent whole files and states the real line count in all 35 places, for 26 files. The two rows count every backticked name of a file over 30,000 characters that has a number within 30 characters after it or an "N-line" phrase before it, and keep the numbers equal to one of the two lengths. The 1M control's 788 sits further from the file name and is not in its count.

**The per-file defects in the reports come from enrichment, not from the audit's source section.** The enrichment stage reads each file whole in every run and records tech-debt items for it. The audit prompt lists up to ten of those items per module ahead of its source section. Whether each run's enrichment recorded the findings checked in these reports:

| Finding | Arm A | Arm C | 1M control | Audit reports that list it |
| :--- | :---: | :---: | :---: | :--- |
| `stage_manifest.py`: `from_dict` never reads `group_reasoning` (Arm C GAP-53) | yes | yes | yes | Arm C |
| `concept_store.py`: docstring names `prep_settings.db`, code opens `prep_concepts.db` (GAP-54) | yes | yes | no | Arm C |
| `observation_store.py`: the same with `prep_observations.db` (GAP-54) | yes | yes | no | Arm C |
| `audit_log.py` sets WAL (GAP-55) | yes | yes | yes | Arm C |
| `client.ts`: four methods encode the request body as JSON twice (1M GAP-20) | yes | yes | yes | 1M control |
| `project_registry.py`: connections are never closed (1M GAP-6) | no | no | yes | 1M control |

The 1M control's audit prompt, rebuilt offline, carries the `from_dict` item and its reports do not list it. Arm C's carries the double encoding and its reports do not list it. Which defects a report lists therefore varies with what the run's enrichment recorded, with which ten items per module reached the prompt, and with what the model chose, and none of the three is the window.

Five of the 1M control's gap findings were checked against the frozen source, as five of Arm C's were:

* GAP-4 holds. `sarif.py` imports `EnrichmentResult` at line 14 and `enrichment.py` imports the SARIF functions inside `enrich_sarif` at line 205, the two line numbers its architecture analysis cites. Both 4M runs list this cycle without line numbers.
* GAP-6 holds. `core/project_registry.py` opens a new connection in `_connect` and uses it as `with self._connect() as conn` in 10 places, which commits and does not close.
* GAP-14 holds. `services/pipeline_orchestrator.py` is 25 lines of re-exports. Arm C has this too.
* GAP-20 holds on its main point. `pushToGitHub`, `generateHRRoles`, `runResearcher` and `runCustodian` in `packages/ui/src/api/client.ts` pass `body: JSON.stringify(...)`, and `fetchEnvelope` applies `JSON.stringify` to the body again. Those lines are past the 30,000-character cut, so the finding rests on the enrichment item. The report gives the file "889+ lines"; it has 2,201.
* GAP-2 holds except for the length. `StageState` is defined in `GraphEnrichmentPipeline.tsx` and `freezeGreen.ts` and `stageResolver.ts` carry the comments it quotes. The file has 2,467 lines, not 683.

Both priority runs also state that several stores share `prep_settings.db`, which is what the docstrings say, and Arm C reports that the docstrings are wrong (GAP-54). The line that opens `prep_concepts.db` is at character 20,261 of `concept_store.py`, inside the cut, so the cut does not explain that difference.

Where the cited files were named: with each prompt rebuilt offline, 28 of the indexed files Arm C's reports cite are named only in its source section, against 1 for the 1M control. Eight more of the 1M control's are named nowhere in its rebuilt prompt.

Limits:

* Each run happened once. Gap counts of 20, 39 and 66 are one sample each, and the table above shows the listed defects varying for reasons other than the window.
* The 1M request's file list cannot be rebuilt exactly from the capture. The order of the priority list depends on Python's hash seed, so the same index gives 97 to 118 files at the same budget in different processes. In every rebuild the request holds `README.md`, `docs/CLI.md` and `core/project_registry.py` and does not hold `core/stage_manifest.py`, `services/observation_store.py`, `services/antibody_store.py`, `core/audit_log.py` or `cli.py`. `services/concept_store.py` is in some rebuilds and not others. The rebuilt prompts in this section differ from the sent ones for the same reason.
* The cut-length header is a defect in how SourcePrep labels a cut file, not a property of a 1M window. A header that says "first 683 of 2,467 lines" would let a capped run state real lengths.
* Provider read timeouts (600 seconds) hit this run and not Arm C: one 50-item enrichment batch, which was halved and sent again, deep-reasoning calls for nine files, and the curator request. Enrichment still covered the same 1,068 files as Arm C.
* No blind judgment of the reports has been made.

### 256K control result (2026-12-18)

The capture is `tests/eval/results/p155_subq_benchmark/SourcePrepFrozen_subq-256k_2026-12-18` (git-ignored), and `SourcePrepFrozen_compare_256k-vs-whole_2026-12-18/comparison.md` beside it compares it with Arm C. The run used the same frozen copy and the same daemon process as Arm C and the 1M control. `subq-savant-1.4` was capped at 262,144 tokens the same way, which gives an input budget of 222,822 tokens. The comparison tool confirms the same content hashes for all 1,076 files. After the capture the cap was removed and Deep reasoning set back to `deepseek-v4-pro:cloud`; the four model slots match `slots_before_flagship_run.json` and Savant resolves to its listed 4,194,304 window again.

As with the 1M control, the answers come from Savant and the batch profile is not capped.

* All 15 stages completed in 154.7 minutes. The run made 2,756 model requests, 1,334 of them to `subq-savant-1.4`: 16.8M prompt tokens, 10.1M of those read from cache, 2.47M output tokens, $2.01.
* The largest Savant request was an enrichment batch of 221,168 tokens, 84.4% of the capped window. No Savant request exceeded 262,144 tokens. The other slots are not capped, and their largest request was 236,707 tokens (the concept stage's merge on `glm-5.3-flash:cloud`).
* The audit recorded mode `priority`: 7 of the 1,071 indexed files, line-numbered and each cut at 30,000 characters, 119,793 characters of source in a prompt of 546,240. Its four requests were 139,366 to 139,432 tokens, 53.2% of the capped window. The first was not cached and the other three each read 139,136 tokens from cache. The four cost $0.04.
* The 120,000-character source limit is a fixed number, not the window. Under 1M the rule is the smaller of 120,000 characters and 30% of the input budget, and 30% of this budget is about 267,000 characters at the default of 4 characters per token. The request left 83,390 tokens of its input budget unused.
* The seven files cannot be rebuilt exactly, for the reason given under the 1M control: four rebuilds each give eight. All four hold `docs/API.md`, `docs/CLI.md`, `docs/MCP_ONBOARDING.md`, `docs/ROADMAP.md` and the first 30,000 characters of `docs/MASTER_TODO.md`, and fill what is left with two or three files of 201 to 896 bytes (barrel files, `lib/utils.ts`, the 25-line `pipeline_orchestrator.py`). No rebuild holds a source file of any size beyond those.
* The rest of the audit prompt is smaller too: 426,447 characters, against 926,552 in the 1M control and 906,968 in Arm C. Under 1M the audit lists 80 findings and 40 hotspots where it lists 300 and 100 from 1M, cuts module summaries at 500 characters, and carries 20 segment atlases of 2,000 characters where it carries 60 of 6,000 (`_window_scale_params` in `core/audit/synthesizer.py`).
* The atlas request was 108,356 tokens, against 351,438 in the 1M control and 794,583 in Arm C, by the tier rule described there. The atlas text is 2,681 characters, against 3,601 and 4,367.
* The concept stage took its small-window path. Under 1M the seeder sends one request per module: 369 requests under 2,000 tokens each, merged into 18 module rationales and 10 open questions. From 1M it packs modules into batches (13 in the 1M control), which gave 339 rationales there and 254 in Arm C. With fewer than 120 rationales the next pass runs 3 workers and not 12 (`services/pipeline/workers/__init__.py`), so it proposed 40 concepts where Arm C's proposed 131. The curator's request completed and cut 16 active concepts to 15. The run ended with 20 concepts, 15 of them active, close to Arm C's 19 and 16.
* In clustering, 225 of the 599 Savant answers were reasoning with no answer text, against 42 of 441 in the 1M control and 28 of 335 in Arm C. After asking again, 67 cluster workers failed, against 7 and 7. The run ended with 369 modules, 241 of them single-file; Arm C has 295 and 147. The cause is not established. Savant's clustering prompts at this size were 23,434 tokens at most, against 133,899 and 135,731, and each count is one run.
* No provider read timeout hit this run. The 1M control had eleven.

The four runs side by side. Arm A ran a day earlier on the daemon code of `fc705917`; the other three ran on one daemon process.

| Measure | 256K control | 1M control | Arm A (4M, priority selection) | Arm C (4M, whole codebase) |
| :--- | ---: | ---: | ---: | ---: |
| Wall time, minutes | 154.7 | 165.3 | 210.2 | 158.1 |
| Savant prompt tokens | 16.8M | 48.2M | 43.7M | 51.0M |
| Savant cost | $2.01 | $2.88 | $3.03 | $3.14 |
| Audit prompt, tokens | 139,432 | 740,035 | 2,343,604 | 3,224,974 |
| Share of the run's window | 53.2% | 70.6% | 55.9% | 76.9% |
| Files whose source the audit prompt held | 7, each cut at 30,000 characters | 106, each cut at 30,000 characters | about 680, each cut at 30,000 characters | 1,071, whole |
| Four written audit reports, characters | 84,129 | 89,674 | 92,609 | 107,686 |
| Gap analysis, characters | 25,579 | 26,468 | 40,420 | 61,864 |
| Gaps the gap analysis lists | 30 | 20 | 39 | 66 |
| Tech-debt report, characters | 31,215 | 15,659 | 19,970 | 9,568 |
| Indexed files the four reports cite | 126 | 135 | 161 | 196 |
| Line numbers the four reports cite | 17 | 13 | 1 | 0 |
| File lengths stated for files over 30,000 characters: real length | 6 | 4 | 7 | 35 |
| The same: length of a cut | 3 | 1 | 9 | 0 |
| Modules | 369 | 397 | 258 | 295 |
| Module rationales the concept seeder wrote | 18 | 339 | 255 | 254 |
| Concepts, and active | 20, 15 | 53, 48 | 22, 18 | 19, 16 |

The line-number row counts `file.ext:N` and "line N" forms. Arm C's source has no line numbers, so its reports have none to cite.

**What the 256K reports got from their source section.** Its gap analysis has three findings on the docs it held (GAP-24 to GAP-26). GAP-25 gives eight line references, and all eight hold in the frozen copy: `docs/API.md` line 25 says all JSON endpoints return the envelope and line 121 says `/health` returns none, line 554 is an unquoted JavaScript object inside a JSON example, line 1101 a `//` comment inside a JSON block, line 1199 a heading with nothing under it; `docs/CLI.md` has `.runprep/` at line 114 and `~/.local/share/runprep` at 645; `docs/MCP_ONBOARDING.md` has `~/.runprep/` at 407. The other 27 gaps come from the rest of the prompt: import cycles, hubs, coupling, duplicates, dead code and enrichment's items. Two that both controls and Arm C share hold as before: the `enrichment.py` and `sarif.py` cycle, and the 25-line `pipeline_orchestrator.py` shim.

Two of its figures are wrong, and neither comes from the window:

* It calls `packages/ui/src/types.ts` a 1444-line file in three reports. The file has 2,325 lines, and 1,444 is the line count of its first 40,000 characters, the atlas's cut. The figure is in the run's `packages/ui` segment atlas, which the audit prompt carries. It is the same labelling defect as the 30,000-character cut, by a second route. The 1M control's segment atlas has the figure too, and its gap analysis repeats it further from the file name than the count's 30 characters. Arm C's segment atlas does not have it. The "length of a cut" row counts both cuts.
* It gives `docs/API.md` 49,960 bytes and `docs/MASTER_TODO.md` 81,520. The files are 23,953 and 141,011 bytes. Both stated figures are the line count times 40, and they come from SourcePrep's own `large_files` finding in `audit/findings.json`, which every run's prompt carries. The line counts it gives (1,249 and 2,038) are right.

Whether this run's enrichment recorded the six findings in the table under "1M control result": the `from_dict` item, `observation_store.py` and `audit_log.py` yes; `concept_store.py`, the double encoding in `client.ts` and the unclosed connections no. Its audit reports list none of the six. None of the indexed files its reports cite is named only in its source section, and 12 are named nowhere in its rebuilt prompt.

**What the four runs support:**

* What the audit request held is measured and follows from the window: 7 files of 1,071 at 256K, 106 at 1M, and all 1,071 whole in a 3.2M-token request that only the 4M window takes. The 256K and 1M figures are what SourcePrep sends at those sizes, and the 256K request had room for more than its fixed limit allowed.
* Whole files give real file lengths. Arm C states 35 and no cut length. Each of the other three runs states at least one cut's length as the file's length.
* Line numbers go the other way. The runs that sent few files with line numbers cite lines, and the ones checked are right; Arm C cites none.
* The gap counts do not order by window: 30, 20, 39 and 66. The per-file defects in the reports come from enrichment, which every run does the same way, and each report lists a different subset.
* Concept and module counts follow the pipeline's own paths (per-module seeding under 1M, the 120-rationale rule), one provider timeout, and run-to-run variation in clustering.

Limits:

* Each run happened once.
* The capped runs measure SourcePrep as it runs for a window of that size, which differs from Arm C in more than how much a request holds: source and evidence limits, atlas tiers, and the concept stage's path all change with the window.
* The 256K request's file list is not rebuildable exactly, as above.
* No blind judgment of the reports has been made.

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

### Page as built (2026-12-18)

The page and its marketing-site copy (`ContextmaxShowcase.tsx`) take their figures from the SourcePrep self-index runs of section 5, not from the Labor Ethics captures. The flagship (`--flagship-subq`) is Arm C. Section 02 of the page is a table of the four builds of the frozen snapshot: Arm C, Arm A, the 1M control and the 256K control. The exporter writes them as `flagship.window_runs` when it is given `--flagship-priority`, `--control-1m` and `--control-256k`.

* The table's rows are the audit request's size, its share of the window, the files it held, file lengths stated correctly or as a cut's length, line numbers cited, gaps listed, Savant input and wall time. The two report counts (file lengths, line numbers) cannot be read from a capture, so the exporter holds them by capture label in `_REPORT_CHECKS`.
* The page states the limits from "What the four runs support": each build ran once, the gap counts do not follow the window, the per-file defects come from enrichment, and the whole-codebase reports cite no line numbers.
* The page and the share card show no cost figures and no 128K run. The share card (`tools/p155_contextmax_og_card.py`) shows the audit request at 4M, at the 1M cap and at the 256K cap.
* The sample of audit findings leaves out `large_files` findings, whose byte figures are wrong (see the 256K control result).
* The exported JSON, which the static page serves and the marketing page bundles, is written without `cost_usd`, `requests_over_128k` and `window_ladder` (`_UNPUBLISHED_KEYS` in the exporter). It still holds the 108-file frozen benchmark's token counts, which the pages read only when no flagship capture is given.

## 7. Execution schedule (through Friday Dec 18, 11:59 PM PT)

1. Sprint 1 (Thu morning, active): land this plan doc, implement the `group_reasoning` cap scaling + cut-answer retry and batched `cross_references` prompt fix, build `tools/p155_contextmax_export.py`, and build the standalone `websites/contextmax/` showcase populated with verified data.
2. Sprint 2 (Thu afternoon/evening): restart the daemon on the fixed code, run the flagship 3.0M SourcePrep self-index on `subq-savant-1.4` and the 128K-capped control, inspect real cross-repo findings, and regenerate `showcase_data.json` with live 3M vs 128K metrics.
3. Sprint 3 (Fri morning/afternoon): polish showcase copy and visuals against the 3M findings, update `README.md` with SubQ Savant setup and benchmark summary, audit repository hygiene, and push public `MagneticAnomaly/SourcePrep`.
4. Sprint 4 (Fri evening, target 8:00 PM EST / 5:00 PM PT): record a 60 to 90 second demo video showing the live 4M build, compiled Atlas/Audit/Concepts, and instant MCP queries in a coding agent; deploy the standalone page; post on X tagging `@subquadratic` with `#BuiltWithSavant` and `#contest`; submit the form at `subq.ai/contextmax`.
