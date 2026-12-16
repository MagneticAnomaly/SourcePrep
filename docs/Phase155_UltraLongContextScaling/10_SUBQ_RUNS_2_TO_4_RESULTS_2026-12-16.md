# SubQ runs 2 to 4 on Labor Ethics: results and faults (2026-12-16)

Follows: `09_FIRST_SUBQ_RUN_RESULTS_2026-12-15.md`.

The first run with the SubQ model (`subq-savant-1.4`) in the Deep reasoning slot
found three faults on our side. This note records the three runs made after
that, each on the fixes for what the run before it found. Runs 2 and 3 each still saved no concepts, each for a different reason. Run 4
is the first in which every stage produced output: 6 concepts and 18
antibodies. It also found a new fault, in enrichment.

## What was run

All five runs are from-scratch rebuilds (`POST /pipeline/rebuild`) of Labor
Ethics (`/Volumes/Thunderbolt/AI/bad-abuse`, 99 file nodes). Deep reasoning was
on `subq-savant-1.4` at endpoint concurrency 10 for runs 1 to 4 and on
`deepseek-v4-pro:cloud` for the baseline. The other slots did not change: Fast &
parsing and the swarm coordinator on `glm-5.3-flash:cloud`, code on
`kimi-k2.7-code:cloud`. After each run Deep reasoning was set back to
`deepseek-v4-pro:cloud` and the four slots were checked against the saved slot
file.

| Run | Daemon code | Started (EST) | Change before the run |
|---|---|---|---|
| Baseline | `5b10f19c` | 2026-12-15 18:18 | none |
| 1 | `46a10639` | 2026-12-15 20:59 | SubQ model in Deep reasoning |
| 2 | `c60ea975` | 2026-12-15 22:18 | first round of fixes (see 09) |
| 3 | `38ea9d07` | 2026-12-15 23:18 | second round of fixes |
| 4 | `18d508b9` | 2026-12-16 00:46 | third round of fixes |

Captures are in `tests/eval/results/p155_subq_benchmark/`, one folder per run:
`LaborEthics_current-models_2026-12-15`, `LaborEthics_savant-large_2026-12-15`,
`LaborEthics_subq-large-run2_2026-12-15`, `LaborEthics_subq-large-run3_2026-12-15`
and `LaborEthics_subq-large-run4_2026-12-16`. Each SubQ folder has a
`comparison.md` against the baseline and a blind sheet. The folder is git-ignored,
so the captures exist only on this machine.

## Results side by side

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

## Run 2: enrichment fixed, two faults left

The first round of fixes raised the single-file enrichment cap to 12,000
characters, stopped a cut answer from being saved as an empty row, and stopped
the client from sending the SubQ model an effort below `high`.

Enrichment came out whole. All 99 rows have a summary, against 32 in run 1, and
the client cut 3 streams at the cap where run 1 cut 69. The batched pass chose
the `large` batch profile for the SubQ model (50 code files or 15 documents per
call) and enriched the 99 files in 5 calls and 680 seconds. The baseline used
the `cloud_small` profile (5 and 3 per call) and took 144 seconds.

### Concepts were still zero

The first fix for the concepts stage did not work. It taught the parser to read
a list from inside an object, on the assumption that the model wraps the list in
one. No answer had been looked at before that fix was written.

A live request showed what the model does. The request sets
`response_format: {"type": "json_object"}` and the prompt asked for a bare JSON
array. The model can return only one object, so it writes the concepts into one
object with the same keys repeated, concept after concept. A JSON parser keeps
the last value of a repeated key, so what parses is one flat concept and no
list, and the stage logged `synthesis response not a JSON array (got dict)` for
all three workers. In some answers the model wrote one concept only, or added
keys of its own (`_order`, `_id`, `_delete`).

The fix in `38ea9d07` makes the prompt and the request agree. The three concept
prompts ask for `{"concepts": [...]}`. Checked live with the three generation
workers before the next run:

| Model | Candidates | After dedup |
|---|---|---|
| `subq-savant-1.4` on SubQ | 43 | 10 |
| `deepseek-v4-pro:cloud` on Ollama Cloud | 40 | 11 |

deepseek wraps the object in a code fence, which the parser already strips.
Turning JSON mode off for these calls also worked on SubQ (37 candidates, 5
after dedup). That was not chosen, because it removes `format: json` for the
Ollama models as well.

### Module synthesis still lost turns at high effort

Run 2 sent every module synthesis at `reasoning_effort: high`. Nine of 60 turns
ended with HTTP 200, `finish_reason: stop`, 108 to 238 reasoning tokens and no
answer text. All nine were sub-clusters of `cluster:design-system:5`. Run 1 lost
14 of 54 at `low`. The replay in 09 that found 0 of 21 at `high` was too small to
show a rate of this size.

The fix in `38ea9d07` is in the client: when a turn ends with reasoning and no
answer text, the same request is sent once more, and both requests are counted.
A replay of 54 module-synthesis requests had 2 empty first turns, and both were
answered on the second ask.

### One cut answer parsed to a nested fragment

One single-file answer in run 2, for `docs/DESIGN_SYSTEM.md`, ran past the
12,000-character cap and parsed to `{decision, rationale, tradeoffs}`, which is
one entry of a nested list. The guard from the first round refused to save it,
so the row from the batched pass was kept. Synthetic cuts of a well-formed
answer did not reproduce this. The likely cause is the same repeated-key
behaviour as in the concepts stage, which is not confirmed, because the answer
body is not logged on this path. It did not happen in runs 3 or 4.

## Run 3: the concept workers never returned

Run 3 produced 58 modules from 58 clusters. One module-synthesis turn ended with
no answer, was asked again and answered. No stream was cut at the cap.

The concepts stage again saved nothing, for a new reason. Seeding wrote 35
module rationale entries. The generation swarm then logged
`gave up after 1500s with 2 of 3 workers unfinished: ['intent', 'implementation']`,
and the third worker, `rules`, returned no candidates.

The audit log shows the three requests reaching the send step, the first at
23:48:26 and the other two at 23:49:56, after the 90 seconds a follower waits
for the first worker. None of the three recorded any usage, and no timeout or
connection error was logged before the swarm gave up at 00:13:26.

* The `rules` worker got a stream that ended with no answer text, no finish
  reason and no usage chunk. The client treated that as an empty answer and
  logged nothing, and the parser returns no concepts for empty text without a
  log line.
* The other two streams stayed open for at least 23 minutes. The client's
  timeout for these calls is 600 seconds between bytes received. A stream that
  keeps receiving lines never reaches it.

A replay of the same three requests half an hour later, with every line of each
stream recorded, shows what a healthy stream looks like and why a stalled one
is not noticed. All three workers answered, in 245 seconds, with 42 candidates
(16 after dedup). While the model reasons, SubQ sends a chunk with
`"delta": {"reasoning": null}` for each step and a `: keepalive` comment about
every 15 seconds. The first worker's stream had 4,283 such chunks and 11
keepalives before its first answer text arrived at 177 seconds. Its usage was
95,094 input tokens and 14,769 output tokens, 11,454 of them reasoning.

So the requests themselves were fine, and something on SubQ's side went wrong
for those three at that time. The same run lost one connection during
enrichment (`RemoteDisconnected`, recovered by splitting the batch), and its
enrichment and audit stages were slower than in run 2. What went wrong at SubQ
is not known. The fault on our side is that a stream which never finishes was
allowed to hold a worker for the whole stage budget, and that a stream which
ends with nothing was accepted as an answer.

Two smaller findings from the same evidence:

* `synthesize_concepts_swarm` took a `per_worker_timeout_s` argument, default
  240 seconds, that was not applied to anything. A healthy SubQ worker took 207
  seconds in the replay, so applying 240 as it stood would have been too tight.
* The first worker is meant to release the others as soon as its first chunk
  arrives, so that they read the prompt from SubQ's cache. The client counts
  only a chunk with text in it. SubQ's reasoning chunks carry none, so the
  followers always wait the full 90 seconds. Their prompts were still read
  from the cache (94,208 of about 96,000 tokens each).

## Third round of fixes

Commit `18d508b9`, with `tests/test_p155g_stalled_concept_workers.py` (12 tests
over a real `LLMClient` and a fake HTTP session; 7 failed or hung before the
change).

* A concept worker's ask is stopped after `per_worker_timeout_s` and sent once
  more. The default is 600 seconds: two asks and the 90-second wait fit inside
  the swarm's 1,500-second budget, and 600 is nearly three times the slowest
  healthy worker measured. A worker stopped because the swarm gave up, or
  because the stage was cancelled, is not asked again.
* The client logs a stream that ends with no answer text, no finish reason and
  no usage, and sends the request once more. A stream the client cut at its
  output cap has text and is not asked again.

Commit `70e974c4` fixes the capture tool. It counted rate-limit log lines in
every log file in the index folder, which keeps the logs of earlier runs, so
the captures of runs 2 and 3 each showed 2 lines that belong to run 1. It
counts lines inside the run window. The two captures were corrected and their
comparisons regenerated. Runs 2 and 3 logged no HTTP 429.

## Run 4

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
  answer can lose rows without a log line" below.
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

## A batched answer can lose rows without a log line

Found in run 4. Batched enrichment sends many files in one request and asks for
`{"results": [...]}` with one entry per file. `BatchedResponseParser.parse`
(`src/prep/core/batch_strategy.py:34`) reads the entries and
`match_batch_results_by_id` (`src/prep/core/prompt_budget.py:266`) assigns them
to files by `id`, then by path, then by position. A file that gets no entry is
counted as failed (`src/prep/core/epistemic_enrichment.py:1310` and `:1491`).
Nothing is logged and nothing is sent again. The retry that halves a batch runs
only when the request raises.

Offline, with a synthetic answer for 17 documents and no request sent
(`tests/eval/results/p155_subq_benchmark/probes/batch_shapes.py`), these shapes keep 3 of 17 without any warning:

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

## What the runs say about the model so far

Nothing here says which model writes the better output. Run 4 is the first
SubQ run complete enough to judge, and its blind sheet (22 items) has not been
read by a judge. The baseline was also made on the code before the fixes, and
the concept prompts have changed for every model since.

What the four runs do show:

* Time. A SubQ run took 31 to 62 minutes against 13 for the baseline. Part of
  that is ours: enrichment sends 5 large batches where the baseline sends many
  small ones, the concept swarm waits 90 seconds for a signal that never comes,
  run 3 waited 25 minutes on two streams, and run 4 spent 14 minutes in
  deepening writing the 14 rows that one batched answer did not yield.
* Cost. A run records $0.49 to $0.82 on SubQ at the published prices, with
  about half of the input read from the cache. The baseline's models are on a
  flat plan and record no cost.
* The answer channel is less dependable than Ollama Cloud's was in the one
  baseline run. At `high` effort some turns end with reasoning and no answer
  (9 of 60, 1 of 58 and 2 of 48 in runs 2 to 4). Two requests lost their
  connection (one each in runs 3 and 4). In run 3 three long streams did not
  complete. Asking again recovers the first kind and costs time.
* Every run found a different way to lose output without an error. That is
  about our code as much as about the model: the pipeline's parsers and
  stages accept a short or empty answer as a result.
* Output volume in run 4 is at or above the baseline's on most counts
  (summary length, cross references, decisions per file, atlas) and below it
  on modules (48 against 65) and concepts (6 against 14). Volume is not
  quality.

## Not done

* A batched enrichment answer that yields fewer rows than files is not logged
  and not sent again. Run 4 lost 14 rows that way. The cause in that run is
  not established.
* Answer bodies are logged on the Ollama path only, so a fault on the
  OpenAI-compatible path cannot be read from a run's log.
* No baseline has been made on the current code. The concept prompts changed
  for every model in `38ea9d07`.
* The third round's deadline and second ask have not fired in a run.
* The group-reasoning cap is still 8,000 characters. One answer was cut at it
  in run 4.
* The capture's `code_revision` is `HEAD` at capture time and not the daemon's
  code.
* The validate swarm (`concept_validate_swarm.py`) has the same unapplied
  per-worker limit as the generate swarm had.
* The other fan-outs (module synthesis, atlas, audit) go through
  `SwarmOrchestrator`, which has its own handling of stragglers. Whether a
  stream that never ends can hold one of its workers was not checked.
* A stream the client cuts on the OpenAI-compatible path records no usage.
* The concepts stage reports `completed` when it generates nothing.
* The first-chunk signal does not count SubQ's reasoning chunks, so followers
  wait 90 seconds each time.
* The swarm coordinator's plan on `glm-5.3-flash:cloud` did not parse in run 1.
  It was not looked at again.
* The blind sheets have not been judged.

## Tests

`tests/test_p155f_first_subq_run_faults.py` has 42 tests and
`tests/test_p155g_stalled_concept_workers.py` has 12. In the 62 test files that
touch the modules changed in the third round, 1,048 tests pass and 6 fail. None
of the six comes from these changes:

* `tests/test_agent_core.py::TestPrepReadAccess::test_save_observation_delegates`
  and three tests in `tests/test_llm_task_resolver.py::TestStructuredMode` fail
  the same way on the commit before this work (listed in 08).
* Two tests in `tests/test_p153_low_capacity_simulation.py` compare measured
  times. On a clean copy of the previous commit the file failed in 2 of 3 runs.

After the second round a wider selection of 175 files had 2,911 passing and 10
failing: the four above, five that fail identically on clean copies of the two
previous commits (two in `tests/test_concept_seeder_swarm.py`, one in
`tests/test_manifest_store.py`, two in `tests/test_temporal_validity.py`), and
one in `tests/test_augmenter.py` that failed once in that run and passes alone.
The full suite was not run.

## State left behind

* Deep reasoning is back on `default_ollama` / `deepseek-v4-pro:cloud`. All four
  slots match `slots_before_subq_run.json`.
* Auto-run is off for Labor Ethics and Applifier.
* The Labor Ethics index on disk is run 4's output.
* The daemon runs the source of `18d508b9` under `scripts/daemon_watchdog.sh`.
  The launch agent is not loaded.
* Nothing is pushed.
