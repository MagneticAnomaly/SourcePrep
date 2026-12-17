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

Both fixes are in the code and unit-tested. Neither has been run against a live model, so the flagship run is their first.

Group reasoning (`src/prep/core/group_reasoning.py`, `tests/test_p155o_group_reasoning_max_chars.py`):

* From a 250K window up, a group's request gets the window's output reserve and a cap of 96,000 characters, in place of 8,192 tokens and 8,000 characters. On `subq-savant-1.4` that is 65,536 tokens. A smaller window, or one that is not known, keeps the old limits (commit `a7607336`).
* An answer that was cut is asked for once more with twice the tokens and characters, inside the model's output limit and the 96,000 ceiling. On SubQ the first request is already at both, so the second is the same request again. A stored row keeps about 18,000 characters at most, so an answer cut at 96,000 ran away, and more room would let it run further.
* The first answer is kept when the second request fails, comes back empty, or is cut at a shorter length. A cut answer still parses to a row, which is what the stage saved before.
* The swarm fan-out waits 2,400 seconds for the next group on a large window, where it waited 180, and allows the whole fan-out 3,600 seconds at least, where it allowed 900. It aborts when either runs out, and group reasoning then raises and the stage fails. A SubQ group request took 38 to 94 seconds to reach the old cap of 8,000 characters. At the slower rate an answer that runs to 96,000 streams for about 19 minutes, and a group asked twice for 38 with no completion in between. The first version of this fix waited 600 seconds and left the total at 900; both were raised before the flagship run (2026-12-17, not committed with `3473e319`).
* A request that stops streaming is still ended by the client after 600 seconds. How fast the SubQ model writes a long answer has not been measured, so these two limits are sized from the 8,000-character figures.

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
