# Handoff for review: the SubQ benchmark on Labor Ethics (2026-12-16)

For: an AI reviewer who has not seen the session that did this work.
Written by: the session that did it. Read it as the author's account, and check it.
Repository: `/Volumes/4TB-BAD/HumanAI/CoDRAG` (the project is SourcePrep; the code name is `prep`; "CoDRAG" is a dead name that survives only in the folder).
Branch: `main`, local only. Nothing in this work is pushed.
Code under review: `git diff 5b10f19c 18d508b9 -- src/prep tools tests` (15 files, 3,100 lines added, 61 removed, 8 commits).

Status (01:50 EST, 2026-12-16): all four SubQ runs are finished and captured.
Nothing is running. Deep reasoning is back on `deepseek-v4-pro:cloud`. Run 4 is
the first SubQ run in which every stage produced output, and it found one new
fault, which is not fixed.

## What this work was for

SourcePrep builds an index of a codebase in 15 pipeline stages. Ten of them call
language models. The owner, Eric, wants to know whether a model from
Subquadratic (`subq-savant-1.4`, called "the SubQ model" below) is a better
choice than the model used today for the slot the dashboard calls "Deep
reasoning". The SubQ model has a 4M-token window and a fixed price per token.
The model used today is `deepseek-v4-pro:cloud` on Ollama Cloud, on a flat plan.

The plan was two runs of the whole pipeline on one project, one with each
model in that slot, captured so they can be compared. The first SubQ run lost
most of its output to faults in our own code. Three more runs followed, each
after a round of fixes. This document covers all of it: the setup, the two
tools built to capture and compare runs, the four SubQ runs, every fix, what
was checked, and what was not.

## What you are asked to review

In order of how much rests on each.

1. The diagnosis of the third run, in "Run 3" below. Two of its three claims
   are inferences from what the logs do not contain. If the inference is wrong,
   the third round of fixes treats the wrong fault.
2. The three mechanisms added to the client and the concept swarm: asking again
   after a turn with no answer, asking again after a stream that ends with
   nothing, and stopping a concept worker at a deadline. "Weak points" below
   lists what I did not verify about each.
3. The change of the three concept prompts from "a bare JSON array" to
   `{"concepts": [...]}`. It changes the request for every model, including
   the ones on Ollama that worked before.
4. The enrichment changes from the first round: the cap raised from 3,000 to
   12,000 characters, the new `_close_truncated_json`, and the guard that
   refuses to save a row with none of the row's fields.
5. Whether the comparison the tools make is sound, and whether the numbers in
   `09` and `10` match the captures.
6. Whether the tests test behaviour. They are listed with what each one failed
   on before its fix.
7. The fault run 4 found and nobody has fixed: a batched enrichment answer
   that lost 14 of 17 files with no log line. "Weak points" has the evidence
   and what was tried offline. A second opinion on the cause, and on how to
   find it, is wanted before a fix is written.

A written review in this folder, as `12_...md`, in the form of
`05_REVIEW_OF_03_HANDOFF_2026-12-15.md` (what checked out, findings with file
and line, corrections to this text) is the most useful result.

## Before you touch anything

* A pipeline run may be in flight. Check with
  `curl -s localhost:8400/projects/43c00caf-a250-42c4-ab98-f1f0dce3a72e/pipeline/status`
  and read `data.any_running`. While it is true, do not restart the daemon and
  do not send requests to `api.subq.ai`. The organization's limit is 10
  concurrent requests and a run uses up to 10.
* `GET /global/config` on the daemon returns API keys in plain text. Do not
  print its output, and do not write it to a file. Read single fields from it
  in a script.
* The probe scripts listed at the end send real, billed requests to SubQ. Read
  their recorded outputs before deciding to run one.
* Do not push, do not amend, and do not use `git stash`. Other sessions commit
  to this `main`. Two entries in `git status` are theirs and are not part of
  this work: the modified
  `docs/Phase13_Storybook/previous-app-legacy-research/sandbox/variation-r-guided-stepper-appshell/index.html`
  and the untracked `websites/MagneticAnomaly/HANDOFF_2026-12-15_review.md`.
* Use `.venv/bin/python` and `.venv/bin/pytest`. A wide test run must pass
  `--deselect tests/test_swarm_stress.py::TestLiveCloud`, which calls a real
  model.
* The daemon has no hot reload. `GET /health` reports `code.stale` when the
  running code differs from the checkout.
* Do not change the model slots. They are the owner's settings. This session
  changed one slot for each run and set it back, on his instruction.

## Background the review needs

### The pipeline and the slots

The 15 stages, in three groups:

| Group | Stages |
|---|---|
| Fast sync | `structural`, `inferred_edges`, `catalogue`, `validation`, `knowledge` |
| Deep enrichment | `enrichment`, `group_reasoning`, `clustering`, `deepening`, `deep_knowledge` |
| Finalize | `atlas`, `rules`, `concepts`, `audit`, `antibodies` |

Each model call is made for a slot. The slots during every run here:

| Slot (dashboard name) | Model | Endpoint |
|---|---|---|
| small (Fast & parsing) | `glm-5.3-flash:cloud` | `default_ollama` |
| coordinator (swarm coordinator) | `glm-5.3-flash:cloud` | `default_ollama` |
| code | `kimi-k2.7-code:cloud` | `default_ollama` |
| large (Deep reasoning), baseline | `deepseek-v4-pro:cloud` | `default_ollama` |
| large (Deep reasoning), SubQ runs | `subq-savant-1.4` | `ep_1797009144765_dc9946c5ef9a9` |

The SubQ endpoint is saved as provider `openai-compatible`, URL
`https://api.subq.ai/v1`, concurrency 10. The slots as they were before the
first SubQ run are saved in
`tests/eval/results/p155_subq_benchmark/slots_before_subq_run.json`.

The stages that use the large slot are the ones the SubQ model took over:
enrichment, deepening, module synthesis in clustering, the atlas, concept
seeding and generation, and the audit.

### The project

"Labor Ethics" is the repository at `/Volumes/Thunderbolt/AI/bad-abuse`,
project id `43c00caf-a250-42c4-ab98-f1f0dce3a72e`, 99 file nodes. The owner
chose it as the only benchmark project. It is small. The largest prompts any
run sent were the four audit calls at about 575,000 tokens each, so the 4M
window was never needed. A test on a repository large enough to need it is
deferred (commit `5b10f19c`).

### What Subquadratic documents

From docs.subq.ai, read during this session:

* Temperature is fixed at 1. Any other value is a 400.
* `reasoning_effort` accepts `low`, `high` and `max`. The default is `high`.
  The reasoning text is not returned.
* Limits per organization: 10 concurrent requests, 250 requests per minute, 5M
  input tokens per minute, 500K output tokens per minute.
* Prices per million tokens: $0.10 input, $0.01 cached input, $0.50 output.
* The window is 4M tokens.

The concurrency of 10 on the endpoint comes from that page. An earlier value of
20 came from our code and had no source (`06`, "Where the 20 came from").

### How a run is made

1. Confirm nothing is running. Restart the daemon so it runs the commit under
   test (`SIGTERM` to the daemon; `scripts/daemon_watchdog.sh` starts another
   within about 12 seconds). Confirm `code.stale` is false.
2. `PUT /global/config` with
   `{"llm_config": {"large_model": {"endpoint_id": ..., "model": ...}}}`.
3. `POST /projects/<id>/pipeline/rebuild`, which rebuilds from nothing.
4. When `data.any_running` is false, capture with
   `tools/pipeline_run_capture.py`, before any daemon restart.
5. Set the large slot back and compare all four slots with the saved file.
6. Compare with `tools/pipeline_run_compare.py`.

Auto-run is switched off for Labor Ethics and for Applifier
(`7cdea5e4-c94d-4612-be67-81597da3d6ec`) so that nothing else starts a run
during the benchmark. It is still off.

## What was done, in order

### 1. Review of an earlier handoff

The session began with a quick review of
`03_MAIN_PIPELINE_AND_SUBQ_REMEDIATION_HANDOFF.md`, written by another session.
The result is `05_REVIEW_OF_03_HANDOFF_2026-12-15.md` (commit `17d1f0e0`). It
is not part of the code under review here. Its finding 2.3, that a catalog
request limit acted as a hard cap on cloud concurrency, is why the next step
looked up SubQ's documented limits.

### 2. Benchmark setup

Recorded in `06_BENCHMARK_SETUP_AND_DEFERRED_2026-12-15.md` (commits
`9812e71f` to `5b10f19c`, documents only). The SubQ endpoint was saved at
concurrency 10, auto-run was switched off on the two projects, the slots were
saved, and a baseline run of Labor Ethics on the current models was made at
18:18 EST on 2026-12-15. The daemon had started at 18:10. The baseline's
capture names `5b10f19c`, which was `HEAD` when the capture was written two
hours later. `src/prep` at `5b10f19c` is the same as at the daemon's start: the
last source commit before both is `857ab8db` (16:57).

### 3. Two tools: capture a run, compare two runs

Commit `d917fb2d`, described in `08_RUN_CAPTURE_AND_COMPARE_2026-12-15.md`.

`tools/pipeline_run_capture.py` saves one finished run into a folder: a copy of
the project's index folder, one row per model call from the audit log, the
calls grouped by stage and model, the concepts and audit findings, the pipeline
status, the scheduler's history of limit changes, and the model slots with the
credentials removed.

`tools/pipeline_run_compare.py` reads two such folders and writes
`comparison.md`: calls, prompt sizes, tokens, seconds and cost per stage; counts
of each stage's output; how many file paths cited in each output exist in the
graph; and how far the two runs agree (same role per file, overlap of related
files, and so on). With `--pairs N` it also writes a sheet of N pairs of
outputs with the run names hidden, and a key, for a judge to read.

Tests: `tests/test_pipeline_run_tools.py`, 18 tests today (16 at this commit).

### 4. Request fixes before the first run

Commit `46a10639`. The client sent `temperature: 0.1` on every chat request,
so no call to the SubQ model could succeed. The capability catalog gained
`accepts_temperature`, and a 400 that names `temperature` is sent again
without it and remembered for that endpoint and model. The same commit
changed the Anthropic request path (effort from the slot, a 16,000-token floor
on `max_tokens`, cached input counted in the prompt total, thinking tokens
recorded as reasoning tokens) and added catalog entries for the Claude 5
models. `07_MODEL_CONFIG_AND_CLAUDE_SUBQ_STRATEGY_2026-12-15.md` was checked
against the code first (commit `df136eab`).

Checked live: plain, JSON-mode and streamed requests to `api.subq.ai` returned
200. The Anthropic path has tests only. No request was sent to Anthropic.

Tests: `tests/test_p155e_provider_request_rules.py`.

### 5. Run 1 and the three faults it found

Run 1 took 36.7 minutes against the baseline's 13.2 and recorded $0.49. Its
output could not be compared on quality. Recorded in
`09_FIRST_SUBQ_RUN_RESULTS_2026-12-15.md` (commit `cdae14a9`).

* The concepts stage saved 0 concepts. All three generation workers' answers
  were discarded with `synthesis response not a JSON array (got dict)`.
* 67 of 99 enrichment rows had no summary. On the streamed OpenAI-compatible
  path the client cut single-file answers at 3,000 characters, the parser
  returned a nested object from the cut text, and that object was saved as the
  row, over a fuller row from the batched pass.
* 14 of 54 module syntheses came back with 1 to 36 visible tokens.

### 6. First round of fixes

Commit `c60ea975`. Tests: `tests/test_p155f_first_subq_run_faults.py`, 31 tests
at that commit, 24 of them failing before the change.

* `TASK_MAX_CHARS["epistemic"]` went from 3,000 to 12,000
  (`src/prep/core/llm_client.py:288`). The 80 single-file answers in the
  baseline's log run from 1,234 to 9,423 characters, median 3,513. On Ollama
  the answer arrives as one piece and was kept past the cap, so the cap had
  only ever bitten on the streamed path.
* `_close_truncated_json` (`llm_client.py:473`) closes an outer object that
  never closes and keeps every complete member. `_parse_json_response`
  (`llm_client.py:552`) tries it before the older backward brace matching,
  which is what returned the nested object.
* `_call_and_parse` in `src/prep/core/epistemic_enrichment.py:855` saves no
  row from an answer with none of the fields in `_ANSWER_FIELDS` (line 48).
* The catalog gained `reasoning.min_effort`, set to `high` for the SubQ model.
  `raise_to_min_effort` (`src/prep/core/model_capabilities.py:231`) is applied
  where the client picks the effort (`_reasoning_effort_for`,
  `llm_client.py:118`). The call sites pass `think=False`, which was sent as
  `low`. A replay of 21 module-synthesis requests had 5 empty answers at `low`
  and none at `high`.
* `parse_synthesis_response` learned to read an array out of an object
  (`_array_inside_object`, `src/prep/core/concept_synthesizer.py:1284`).
* The Ollama path records usage for an answer over the cap. The retry log
  names the provider's code for a 429 (`_provider_error_code`,
  `llm_client.py:447`).

Two of these did not do what the commit message says. See "What I got wrong".

### 7. Run 2

On `c60ea975`, 31.1 minutes, $0.50.

* Enrichment was whole: 99 of 99 rows with a summary, 3 streams cut at the cap
  against 69 in run 1.
* Concepts were 0 again, with the same log line.
* 9 of 60 module syntheses ended with `finish_reason: stop`, 108 to 238
  reasoning tokens, and no answer text, at `high` effort. All nine were
  sub-clusters of `cluster:design-system:5`.
* One single-file answer, for `docs/DESIGN_SYSTEM.md`, parsed to
  `{decision, rationale, tradeoffs}`. The new guard refused it and the row from
  the batched pass was kept. I could not reproduce the parse offline. The
  answer body is not logged on this path.

### 8. Second round of fixes

Commit `38ea9d07`. Eleven tests added to
`tests/test_p155f_first_subq_run_faults.py`, 7 of them failing before the
change.

For concepts I sent the three generation requests to SubQ myself and read the
raw answers. The request sets `response_format: {"type": "json_object"}` and
the prompt asked for a bare JSON array. The model may return one object only,
so it writes the list into one object with the same keys repeated, concept
after concept. `json.loads` keeps the last value of a repeated key, so one
flat concept and no list comes out. The fix makes the prompt agree with the
request: the three concept prompt texts ask for `{"concepts": [...]}`
(`src/prep/core/concept_synthesizer.py:1157` and `:1224`,
`src/prep/core/concept_generate_prompt.py:353`). The parser accepts both
shapes. Checked live, three workers each: SubQ returned 43 candidates (10
after dedup), and `deepseek-v4-pro:cloud` on Ollama returned 40 (11 after
dedup).

For the empty turns the client asks again. `_generate_asking_again`
(`llm_client.py:1266`) clears a thread-local flag, calls `_generate_internal`,
and calls it once more when the flag was set. The flag is set in the
OpenAI-compatible branch only (`llm_client.py:1901`) when
`finish_reason == "stop"`, reasoning tokens are above 0 and the text is empty.
Both requests record usage. Checked live on 54 replayed module-synthesis
requests: 2 empty first turns, both answered on the second ask.

### 9. Run 3

On `38ea9d07`, 61.8 minutes, $0.52.

* 58 modules from 58 clusters. One empty turn, asked again and answered.
* No stream cut at the cap, no rejected row, no 429.
* One enrichment batch lost its connection (`RemoteDisconnected`) and was
  halved and retried by code that already existed.
* Concepts were 0, for a new reason. The generation swarm logged
  `gave up after 1500s with 2 of 3 workers unfinished: ['intent', 'implementation']`.
  The third worker, `rules`, returned no candidates. The concepts stage alone
  took 1,741 seconds.

What the evidence is, and what I concluded from it:

* The audit log has an `llm_call` event for each of the three requests, at
  23:48:26 for the first worker and 23:49:56 for the other two. That event is
  written inside `_generate_internal` after the scheduler's request gate and
  before the HTTP POST. So all three passed the gate.
* No usage row exists for any of the three. Usage is recorded from the usage
  chunk at the end of a stream.
* The daemon log has no timeout, connection error, retry or warning for these
  calls in the 25 minutes before the swarm gave up.
* The scheduler state after the run showed nothing in flight and no limit
  lowered. I ruled out the request gate as the place they were stuck.

From that I concluded: the `rules` stream ended with no text, no finish reason
and no usage chunk, which the client returned as an empty string without a log
line, and `parse_synthesis_response` returns no concepts for empty text without
a log line. The other two streams were still open and still receiving lines.
The client's read timeout for a large-slot stream is 600 seconds of silence,
and it did not fire in 23 minutes.

Half an hour later I replayed the same three requests on a copy of run 3's
index and recorded every line of each stream. All three answered, in 245
seconds, with 42 candidates (16 after dedup). The recording shows that while
the model reasons SubQ sends a chunk with `"delta": {"reasoning": null}` per
step and a `: keepalive` comment every 15.0 seconds. The first worker's stream
had 4,283 such chunks and 11 keepalives before its first answer text at 177
seconds. That is why a stream that never finishes would never be silent. It is
also why the replay does not prove what happened in the run: it shows a healthy
case, and that the requests themselves are answerable.

Two smaller facts found on the way:

* `synthesize_concepts_swarm` took `per_worker_timeout_s`, default 240
  seconds, and passed it to `_run_one_worker`, which ignored it.
* The first worker is meant to release the other two when its first chunk
  arrives, so they read the shared prompt prefix from the provider's cache.
  The client counts a chunk with text. SubQ's reasoning chunks have none, so
  the followers wait the full 90 seconds every time. Their prompts were still
  read from the cache (94,208 of about 96,000 tokens each).

### 10. Third round of fixes

Commit `18d508b9`. Tests: `tests/test_p155g_stalled_concept_workers.py`, 12
tests over a real `LLMClient` with a fake HTTP session. Before the change 3
failed, 3 hung until killed, 1 failed on the 240-second default, and 5 passed
as guards.

* `_run_one_worker` (`src/prep/core/concept_generate_swarm.py:509`) wraps each
  ask in `thread_abort_scope` (`llm_client.py:168`) with a check that is true
  when the swarm gave up, the stage was aborted, or the ask's own deadline has
  passed. On `LLMRequestAborted` caused by the deadline alone, it logs
  `no answer after Ns; asking again` and asks once more with a fresh deadline.
* `DEFAULT_PER_WORKER_TIMEOUT_S` went from 240 to 600
  (`concept_generate_swarm.py:138`). Two asks and the 90-second wait fit in
  the 1,500-second total. The slowest healthy worker measured took 207
  seconds.
* The client sets the same thread-local flag, and so asks again, when a
  streamed answer has no finish reason, no usage and no text
  (`llm_client.py:1908`). A stream the client cut at its own cap also has no
  finish reason and no usage, but it has text.

Commit `70e974c4` fixes the capture tool. `rate_limit_log_lines`
(`tools/pipeline_run_capture.py:199`) counted matching lines in every log file
in the index folder, which keeps earlier runs' logs. The captures of runs 2
and 3 each reported 2 lines that belong to run 1. It takes the run window and
keeps lines stamped inside it. I then rewrote the `rate_limit_log` field in
the two existing `capture.json` files with the corrected function and
regenerated their `comparison.md`. Two tests added.

### 11. Run 4

Started at 00:46:25 EST on 2026-12-16 on `18d508b9`, after a daemon restart
(`code.stale` false at the start and at capture). It ended at 01:39:51, after
53.4 minutes, with a recorded SubQ cost of $0.82. It is the first SubQ run in
which every stage produced output.

The run's `capture.json` names `ec8f930d` as its code revision. That is `HEAD`
when the capture was written. Two commits by another session landed during the
run, both in `websites/`. `git diff 18d508b9 ec8f930d -- src/prep tools` is
empty.

What worked:

* Concepts. The three generation workers all answered. They emitted 39
  candidates (intent 13, rules 11, implementation 15), 7 after dedup, in 202
  seconds. Validation gave T3 to 3, T2 to 2, T1 to 1 and rejected 1. Six
  concepts were saved, 5 of them active, with 32 anchors of which 90.6% exist
  in the graph. The baseline's workers also emitted 39 candidates, and 17 were
  left after dedup.
* Antibodies ran for the first time on SubQ and derived 18. The baseline has 29.
* Module synthesis finished 48 of 48. Two turns ended with no answer (204 and
  205 reasoning tokens). Both were asked again and answered.
* No 429, no rejected row, no `not a JSON array`.

What the third round's code did: nothing. No worker reached its deadline and no
stream ended with nothing, so neither `asking again` nor
`ended with no answer text, no finish reason` is in the log. The run shows the
deadline does no harm to a healthy stage. It does not show the deadline
working, and it does not confirm the diagnosis of run 3. Both rest on the
tests.

What went wrong:

* Enrichment lost 14 of its 17 document files in one batched request. The log
  line is `Tier 4/4 complete: 3 enriched, 14 failed (17 items in tier)`, with
  no warning before it. The request's usage row shows a complete stream
  (194,226 input tokens, 26,700 output tokens of which 9,521 reasoning), about
  as long as the same request in run 3 (199,246 and 23,170), where all 17 files
  got a row. So the model wrote a full-length answer and our code kept 3
  entries of it: `README.md`, `docs/AI_GUIDE.md` and `docs/CHAPTERS.md`. That
  one request also took 11.5 minutes, against 5 in run 3. The answer body is
  not logged on this path, so the cause is not established. See "A batched
  answer can lose rows without a log line" under "Weak points to probe".
* The loss spread to two later stages. Clustering runs before deepening, so it
  saw 85 files and no module covers the 14 documents. Deepening then filled the
  14 rows with single-file requests, which took 5 iterations, 96 recorded
  requests and 842 seconds (run 3: 1 iteration, 20 files, 207 seconds) and
  $0.33 of the
  run's $0.82.
* Four streams were cut at the output cap: three single-file enrichment
  answers at 12,000 characters during deepening, and one group-reasoning
  answer at that task's 8,000 characters. No usage is recorded for them.
* The editorial curator's request lost its connection (`RemoteDisconnected`)
  and the curator fell back to its rule-based pass, as it is written to do.

Agreement with the baseline: catalogue role 0.947, related files 0.70, inferred
edges 0.352, architecture layer 0.808, module co-membership 0.11.

## The runs side by side

| Measure | Baseline | Run 1 | Run 2 | Run 3 | Run 4 |
|---|---|---|---|---|---|
| Daemon code | `5b10f19c` | `46a10639` | `c60ea975` | `38ea9d07` | `18d508b9` |
| Wall time, minutes | 13.2 | 36.7 | 31.1 | 61.8 | 53.4 |
| Model calls recorded | 173 | 148 | 143 | 143 | 218 |
| Enrichment rows with a summary, of 99 | 94 | 32 | 99 | 99 | 99 |
| Enrichment summary, mean characters | 576.9 | 203.2 | 590.2 | 551.3 | 812.3 |
| Enrichment cross references | 542 | 130 | 438 | 455 | 792 |
| Decisions per file | 0.5 | 0.0 | 0.7 | 0.7 | 1.1 |
| Group reasoning rows | 4 | 1 | 1 | 1 | 2 |
| Clusters built / modules synthesized | 65 / 65 | 54 / 40 | 60 / 51 | 58 / 58 | 48 / 48 |
| Files covered by a module | 98 | 61 | 89 | 99 | 85 |
| Concept candidates emitted / after dedup | 39 / 17 | 0 | 0 | 0 | 39 / 7 |
| Concepts saved (active) | 14 (12) | 0 | 0 | 0 | 6 (5) |
| Antibodies derived | 29 | skipped | skipped | skipped | 18 |
| Audit report characters / cited paths | 131,504 / 702 | 75,638 / 454 | 87,213 / 603 | 98,867 / 611 | 100,988 / 531 |
| Audit cited paths that exist, % | 92.3 | 95.6 | 93.0 | 96.1 | 95.1 |
| Atlas characters | 642 | 3,192 | 3,359 | 2,980 | 4,172 |
| Knowledge documents | 357 | 295 | 362 | 362 | 362 |
| Deepening iterations | 4 | not recorded here | 1 | 1 | 5 |
| Seconds: enrichment | 144.4 | 581.8 | 680.0 | 909.4 | 1,092.7 |
| Seconds: clustering | 51.3 | 77.4 | 141.2 | 175.3 | 126.3 |
| Seconds: deepening | 123.8 | 514.3 | 180.0 | 207.0 | 842.3 |
| Seconds: atlas | 1.4 | 123.4 | 166.6 | 106.3 | 169.8 |
| Seconds: concepts | 172.9 | 542.7 | 370.7 | 1,741.5 | 499.5 |
| Seconds: audit | 127.4 | 175.9 | 177.9 | 426.7 | 290.3 |
| SubQ calls | 0 | 102 | 97 | 97 | 172 |
| SubQ input / cached input tokens | 0 | 7,928,825 / 4,430,208 | 8,098,947 / 4,762,368 | 7,936,974 / 4,452,480 | 9,605,333 / 4,402,048 |
| SubQ output / reasoning tokens | 0 | 195,397 / 105,107 | 241,114 / 131,525 | 258,641 / 145,836 | 516,510 / 307,276 |
| SubQ recorded cost | none | $0.4919 | $0.5018 | $0.5223 | $0.8226 |
| Streams cut at the output cap | 55 | 69 | 3 | 0 | 4 |
| Empty turns, asked again | n/a | 14, not asked again | 9, not asked again | 1 | 2 |
| Rate-limit log lines in the run | 0 | 2 | 0 | 0 | 0 |

The baseline's 55 cut streams are on Ollama, where the answer arrives whole and
was kept. The cuts in runs 1, 2 and 4 are on the streamed path, where the text
after the cap is lost. Recorded SubQ cost leaves out every stream that ended
without a usage chunk. Run 4's 99 enrichment rows are the count at the end of
the run. After its enrichment stage there were 85.

Runs 2 and 3 differ in ways no fix explains (51 and 58 modules, 438 and 455
cross references, 680 and 909 seconds of enrichment). There is one run per
configuration and the SubQ model samples at temperature 1, so differences of
that size between any two columns are within what a repeat would show.

Run 4's column is not like the others for a different reason. Its enrichment
stage lost 14 document rows, so clustering saw 85 files, and deepening then
wrote those 14 rows one file at a time. Single-file answers are longer than
batched ones, which is where the higher summary length, cross references and
decisions per file come from.

## What I got wrong

* The first concepts fix (`c60ea975`) was written without looking at an
  answer. I assumed the model wraps the array in an object, and taught the
  parser to unwrap one. The model flattens the list instead. Run 2 saved 0
  concepts and cost a full run to find that out. `_array_inside_object` is
  still in the parser and still correct for a model that does wrap.
* The replay of 21 requests that found no empty answer at `high` effort was
  too small. I wrote in the commit message and in `09` that the effort floor
  fixed module synthesis. Run 2 lost 9 of 60 at `high`. The floor lowers the
  rate. The re-ask from the second round is what recovers the turn.
* The capture tool counted rate-limit lines from earlier runs. I had reported
  the wrong count for run 2 before I found it.
* Uncommitted edits to `09` described the first round as having fixed the
  concepts stage. They are corrected in the working tree, and `09` now says
  which of the first-round fixes held.

## Weak points to probe

These are the places where I would look first if I were reviewing.

### The diagnosis of run 3 is an inference

Nothing recorded the three streams during the run. "One stream ended with
nothing" and "two streams stayed open" fit the evidence, and I found no other
reading that does, but two alternatives deserve a check:

* A worker blocked somewhere between the audit event and the stream loop that
  is not the HTTP read, for example in `PrefixCacheGate` or in a lock. The two
  followers' audit events at 23:49:56 are 90 seconds after the leader's, which
  matches the gate's timeout and suggests they were past it.
* The `rules` worker's answer had text that produced no candidates. The parser
  logs a warning for text it cannot parse and for a non-list, and neither
  line is in the log, and a complete stream records usage. That is why I
  concluded the text was empty.

The fourth run had a clean concepts stage. All three workers answered, neither
new log line appears, and so the run supports nothing either way. The third
round's code has been exercised by its tests only.

### The re-ask in the client

* The flag is thread-local and is cleared at the start of
  `_generate_asking_again`. `_generate_internal` has its own retry loop for
  transport errors and 429s. I did not trace whether a flag set on one attempt
  can survive into a retried attempt that then succeeds, which would cause one
  unneeded extra request.
* The re-ask applies to every call that goes through the two call sites of
  `_generate_asking_again` (`llm_client.py:1064` and `:1153`), for every
  model on the OpenAI-compatible branch. I did not check each caller for one
  where a second request is wrong, for example a call already inside its own
  retry loop.
* A second empty turn is returned as an empty string. Callers then behave as
  before the fix.
* The Ollama and Anthropic branches have no such check.
* It doubles the cost of each empty turn. In run 3 that was one turn.

### The deadline on a concept worker

* The abort check runs once per line received (`llm_client.py:1799`). A
  stream that is silent is not checked until the transport's own read timeout,
  600 seconds for the large slot. A worker whose first ask goes silent at
  second 590 could therefore overrun `2 * 600 + 90`.
* I did not confirm that raising `LLMRequestAborted` inside the stream loop
  closes the HTTP response and returns the scheduler lease on every path. The
  fake stream in the tests ends when it is closed and the tests finish, which
  shows the response is closed in the tested path.
* The second ask is a new request with the same `prompt_cache_key`. Whether
  SubQ still serves the cached prefix after 10 minutes was not measured.
* A worker that fails with a transport error is not asked again. Only the
  deadline case is.
* `src/prep/core/concept_validate_swarm.py:737` has the same unused
  `timeout_s` argument, marked `noqa: ARG001`. It was not changed.
* The other fan-outs (module synthesis, atlas, audit) run through
  `SwarmOrchestrator`. Whether a stream that never ends can hold one of its
  workers was not checked.

### A batched answer can lose rows without a log line

Found in run 4. Batched enrichment sends many files in one request and asks for
`{"results": [...]}` with one entry per file. `BatchedResponseParser.parse`
(`src/prep/core/batch_strategy.py:34`) reads the entries and
`match_batch_results_by_id` (`src/prep/core/prompt_budget.py:266`) assigns them
to files by `id`, then by path, then by position. A file that gets no entry is
counted as failed (`src/prep/core/epistemic_enrichment.py:1310` and `:1491`).
Nothing is logged and nothing is sent again. The retry that halves a batch runs
only when the request raises.

Offline, with a synthetic answer for 17 documents and no request sent
(`probes/batch_shapes.py`), these shapes keep 3 of 17 without any warning:

| Shape of the answer | Entries parsed | Files that get a row |
|---|---|---|
| complete and well formed | 17 | 17 |
| cut at 60% of its length | 11 | 11, one with no summary |
| cut inside the 4th entry | 3 | 3 |
| 3 entries under `results`, 14 under another key | 3 | 3 |
| all 17 entries, 14 of the paths spelled differently (`./docs/...`) | 17 | 3 |
| `results` key repeated once per entry | 1 | 1 |
| an unescaped quote in one entry | 16 | 16 |

Which of these happened in run 4 is not known. The three files that kept a row
are the 1st, 3rd and 4th of the 17 in alphabetical order, and the 2nd
(`SECURITY.md`) lost its row, which speaks against a simple cut after three
entries if the batch is in that order. The order inside the batch was not
checked. Runs 2 and 3 sent the same request on the same parser and kept all 17,
so this is the model's answer varying from run to run, meeting a path in our
code that drops entries quietly. Nothing changed in this code between run 3
and run 4.

What a fix needs first is the answer body. The daemon writes answer bodies to
its log on the Ollama path only.

### The prompt change reaches every model

The concept prompts changed for the Ollama models too. The live check with
`deepseek-v4-pro:cloud` was three requests. No full run on the current models
has been made on the new code, so there is no evidence that the baseline's 14
concepts survive the change. This is the largest gap in the comparison: the
baseline ran on the source of `5b10f19c` and run 4 on `18d508b9`. A fresh baseline on the
current commit would close it. It needs the owner's go-ahead, since it is
another full run.

### The enrichment cap

The 3,000-character cap existed to stop runaway output. 12,000 is above the
largest complete answer seen (9,423) in one project. A project with longer
files may produce longer complete answers, and a model that runs away now
costs four times as much before it is stopped.

### The effort floor

`min_effort: high` for the SubQ model raises any lower effort, including one
a user sets on purpose for a slot. There is no per-slot effort setting in the
UI today, so nothing is overridden in practice.

### The comparison itself

* One project, 99 files, one run per configuration.
* The blind sheets exist and nobody has judged them. Nothing here says which
  model writes better output.
* The path-resolution percentages check that a cited path exists. They do not
  check that the sentence around it is true.
* Recorded SubQ cost leaves out any stream that ended without a usage chunk:
  cut streams in runs 1, 2 and 4, and the three concept requests in run 3.
* `code_revision` in a `capture.json` is `HEAD` when the capture was written.
  It is not the code the daemon ran. For the baseline it is a commit made two
  hours after the run, and for run 4 it is another session's website commit.
  `daemon_health.code` in the same file says whether the daemon was stale.
* Wall time on SubQ includes a 90-second wait in the concept swarm that is
  ours to remove.

### Things seen and left alone

* The concepts stage reports `completed` and `success` when it generates
  nothing. Runs 1 to 3 all show a completed stage with 0 concepts.
* The swarm coordinator's plan on `glm-5.3-flash:cloud` did not parse in run
  1. Not looked at again.
* The cause of the `docs/DESIGN_SYSTEM.md` parse in run 2.
* One group-reasoning answer in run 4 was cut at that task's 8,000-character
  cap. The first round raised the enrichment cap only.
* The editorial curator's request lost its connection in run 4 and the curator
  fell back to its rule-based pass. Its request is not sent again.
* Answer bodies are written to the daemon log on the Ollama path only. Every
  fault in these runs on the OpenAI-compatible path had to be reproduced with
  a separate request before it could be read.

## Tests

The six files that cover this work, run together on `18d508b9`:
144 passed in 4 seconds.

```bash
.venv/bin/pytest tests/test_p155g_stalled_concept_workers.py tests/test_p155f_first_subq_run_faults.py tests/test_p155e_provider_request_rules.py tests/test_pipeline_run_tools.py tests/test_concept_generate_prompt.py tests/test_p155a_capabilities_and_transport.py -q
```

| File | Tests | Covers |
|---|---|---|
| `tests/test_p155e_provider_request_rules.py` | 36 | temperature handling, Anthropic request shape |
| `tests/test_pipeline_run_tools.py` | 18 | capture and compare tools |
| `tests/test_p155f_first_subq_run_faults.py` | 42 | first and second rounds |
| `tests/test_p155g_stalled_concept_workers.py` | 12 | third round |
| `tests/test_concept_generate_prompt.py` | 12, one changed | pinned the old array wording |
| `tests/test_p155a_capabilities_and_transport.py` | 24, one changed | pinned `low`, expects `high` |

Wider runs:

* After the third round, the 62 test files that touch the changed modules:
  1,048 passed, 6 failed. Four fail the same way before this work
  (`tests/test_agent_core.py::TestPrepReadAccess::test_save_observation_delegates`
  and three in `tests/test_llm_task_resolver.py::TestStructuredMode`). Two in
  `tests/test_p153_low_capacity_simulation.py` compare measured times and
  failed in 2 of 3 runs on a clean copy of the previous commit.
* After the second round, 175 files: 2,911 passed, 10 failed. The four above,
  five that fail identically on clean copies of the two previous commits (two
  in `tests/test_concept_seeder_swarm.py`, one in
  `tests/test_manifest_store.py`, two in `tests/test_temporal_validity.py`),
  and one in `tests/test_augmenter.py` that failed once and passes alone.
* The full suite was not run at any point.
* `pytest --timeout` is not installed here.
  `tests/eval/results/p155_subq_benchmark/probes/run_each.py` runs each test of
  a file in its own process with a time limit, which is how the hanging tests
  were shown to hang before the fix.

Ruff and mypy counts on the changed files are the same before and after
(`llm_client.py`: ruff 81, mypy 29; `concept_generate_swarm.py`: ruff 17,
mypy 1). The new test files are clean.

## State of the machine

* Deep reasoning (the large slot) is back on `default_ollama` /
  `deepseek-v4-pro:cloud`, set at 01:41 EST after the capture. All four slots
  match `slots_before_subq_run.json`.
* Auto-run is off for Labor Ethics and Applifier. It goes back on when the
  owner says the benchmark is over.
* The Labor Ethics index on disk holds run 4's output, which is a SubQ run and
  not the baseline. The baseline's index is in its capture folder.
* The daemon is pid 22382, started 2026-12-16T05:46:09Z on the source of
  `18d508b9`, under `scripts/daemon_watchdog.sh` (pid 83714). `code.stale` is
  false. The launch agent is not loaded.
* Nothing is running: `data.any_running` is false and no request is in flight.
* `main` is ahead of `origin/main` by more than 80 commits. Most are other
  sessions' work. Nothing is pushed.
* The documents `10` and this file are committed with the commit that follows
  `f35fcac1` in `git log -- docs/Phase155_UltraLongContextScaling`.

## Where everything is

### Commits

| Commit | What |
|---|---|
| `d917fb2d` | capture and compare tools, `08` |
| `df136eab` | `07` checked against the code |
| `46a10639` | temperature and Claude 5 request fixes |
| `cdae14a9` | `09`, results of run 1 |
| `c60ea975` | first round of fixes |
| `38ea9d07` | second round of fixes |
| `70e974c4` | capture tool counts its own run's rate-limit lines |
| `18d508b9` | third round of fixes |
| `f35fcac1` | corrections to `08` and `09` |

Each commit message states what was measured for that change.

```bash
git log --format='%h %s' 5b10f19c..18d508b9 -- src/prep tools tests docs/Phase155_UltraLongContextScaling
```

```bash
git diff 5b10f19c 18d508b9 -- src/prep tools tests
```

### Documents in this folder

| File | What |
|---|---|
| `05_REVIEW_OF_03_HANDOFF_2026-12-15.md` | this session's review of the earlier handoff |
| `06_BENCHMARK_SETUP_AND_DEFERRED_2026-12-15.md` | setup, SubQ's limits, what is deferred |
| `07_MODEL_CONFIG_AND_CLAUDE_SUBQ_STRATEGY_2026-12-15.md` | the owner's research note, checked in `08` |
| `08_RUN_CAPTURE_AND_COMPARE_2026-12-15.md` | the tools and how to run them |
| `09_FIRST_SUBQ_RUN_RESULTS_2026-12-15.md` | run 1 and the first round of fixes |
| `10_SUBQ_RUNS_2_TO_4_RESULTS_2026-12-16.md` | runs 2 to 4 and the second and third rounds |

### Captures

`tests/eval/results/p155_subq_benchmark/` is git-ignored and exists on this
machine only (351 MB).

| Folder | Run |
|---|---|
| `LaborEthics_current-models_2026-12-15` | baseline |
| `LaborEthics_savant-large_2026-12-15` | run 1 |
| `LaborEthics_subq-large-run2_2026-12-15` | run 2 |
| `LaborEthics_subq-large-run3_2026-12-15` | run 3 |
| `LaborEthics_subq-large-run4_2026-12-16` | run 4 |
| `PowerMateReborn_current-models_2026-12-09` | an older baseline of another project, not used |

Each SubQ folder has `capture.json`, `llm_calls.jsonl`, `sourceprep_snapshot/`,
`comparison.md`, and a blind sheet with its key.

### Daemon logs

In `/tmp/prep_daemon_logs/`, named by start time in UTC. The watchdog keeps
the newest 20, so these will be pruned.

| File | Run |
|---|---|
| `daemon_20261215_231004.log` | baseline |
| `daemon_20261216_015754.log` | run 1 |
| `daemon_20261216_031751.log` | run 2 |
| `daemon_20261216_041838.log` | run 3 |
| `daemon_20261216_054606.log` | run 4 |

Lines worth searching for: `gave up after`, `asking again`,
`ended with no answer text`, `ended its turn with no answer text`,
`Asking subq-savant-1.4 again`, `not a JSON array`, `Unparseable response for cluster`,
`has none of the row's fields`, `OutputMonitor aborted`, `Fan-out complete`,
`[Concepts]`, `RemoteDisconnected`.

### Probes and recordings

Copied from the session's temporary folder to
`tests/eval/results/p155_subq_benchmark/probes/`. None contains a key. The
scripts read the key from the daemon's config at run time and have the
temporary folder's path written into them, so they need editing before they
run anywhere else.

| File | What |
|---|---|
| `subq_concept_probe2.py` | sends the three concept generation requests to SubQ on a copy of an index and records each stream's lines with times |
| `concept_stream_0.txt`, `_1`, `_2` | the three streams recorded after run 3, one line per SSE line, with seconds since start |
| `concept_probe2.txt`, `concept_probe2_streams.json` | that replay's result and per-stream summary |
| `subq_concept_probe.py`, `subq_concept_raw.json` | the earlier replay whose raw answers show the flattened list |
| `concept_probe_object.txt`, `concept_probe_deepseek.txt` | the live checks of the object prompt on SubQ and on deepseek |
| `subq_cluster_probe.py`, `subq_cluster_probe_out.json`, `cluster_probe_reask.txt` | module-synthesis replays: empty turns by effort, and the re-ask |
| `watch_run.py` | polls a run and logs stage changes and warnings |
| `run_each.py` | runs each test of a file in its own process with a time limit |
| `row_counts.py` | counts rows with a summary per capture |
| `wide3_files.txt` | the 62 test files of the wider run |

The index copy the replay read (`idx_copy3`) was not copied. It equals
`LaborEthics_subq-large-run3_2026-12-15/sourceprep_snapshot/`.

### One note saved for other agents

`prep_observe` id `626528530488` on the SourcePrep project, anchored to
`src/prep/core/llm_client.py`: a streamed OpenAI-compatible request has no
limit on its total time, and only a caller with its own deadline stops one.
