# Both models on a frozen copy of Labor Ethics, and a seventh round of fixes (2026-12-16)

Follows: `12_SUBQ_RUNS_5_AND_6_RESULTS_2026-12-16.md`.

Doc 12 ends with a limit: Labor Ethics was edited through the night, so no SubQ
run and no baseline run had read the same files. This note records one baseline
run and one run with the SubQ model (`subq-savant-1.4`) in the Deep reasoning
slot on a copy of the project that does not change, on the same daemon code.

The short version:

* On identical files the baseline took 14.2 minutes. The SubQ run took 81.7
  minutes and $0.77.
* Neither run lost an enrichment row or a module. Each saved two document rows
  half-written.
* The two models agree with each other about as much as two baseline runs on
  the same files agree with each other. The measures the comparison tool has do
  not rank them.
* Run time varies a lot between runs of one configuration: the baseline took
  22.8 minutes on these same files four hours earlier, and SubQ run 6 took 48.7
  minutes on an earlier state of the project.
* The sixth round of fixes worked on its first live run: the 17-document
  request came back whole.
* The same run's log showed a fault of the same kind on the path that asks for
  one file at a time. Every capture checked has rows from it. A seventh round
  fixes it and has not been run live.

## How the copy was made

The live project is `/Volumes/Thunderbolt/AI/bad-abuse`. At 06:25 EST its
working tree was copied with `rsync -a` to
`/Volumes/Thunderbolt/AI/bad-abuse-frozen-2026-12-16`, without `.sourceprep`
and `.DS_Store`. The copy has the project's `.git`: commit `c833758` with 33
paths that differ from it, the same state the baseline rerun of doc 12 started
from. A checksum pass of `rsync` over the two folders reported no difference.
Nothing in the live project was written.

The copy is registered in the daemon as its own project, "Labor Ethics (frozen
2026-12-16)", id `0b165cf9-aaba-4721-8e35-df08b5c72b2b`, in embedded mode. Its
include and exclude globs, size limits and pipeline mode equal Labor Ethics'.
A new project has auto-run on, so it was switched off in the same step. Adding
a project starts no pipeline run.

A pipeline run writes `SOURCEPREP.md` into the project. To put the copy back
before the second run, `tests/eval/results/p155_subq_benchmark/frozen_input/`
holds a tar of the copy as first made and a sha256 list of its 578 files
outside `.git` and `.sourceprep`. After each run the copy was checked against
the list: `SOURCEPREP.md` differed both times and was restored from the tar.
`SOURCEPREP.md` is not one of the 108 indexed files.

The check that matters is the pipeline's own. Each capture has the content
hashes the structural stage recorded at the start of its run, and the
comparison tool reports that the two runs started from the same 108 files. The
baseline rerun of doc 12 has the same 108 hashes, so three runs read identical
input.

## What was run

Both runs are from-scratch rebuilds (`POST /pipeline/rebuild`) of the frozen
project. The daemon was restarted before each and reported its code as not
stale. Fast & parsing and the swarm coordinator were on `glm-5.3-flash:cloud`
and code on `kimi-k2.7-code:cloud` in both. After the SubQ run Deep reasoning
was set back and the four slots were checked against the saved slot file.

| Run | Deep reasoning | Source | Started (EST) | Minutes | Capture folder |
|---|---|---|---|---|---|
| Frozen baseline | `deepseek-v4-pro:cloud` | `da9dd239` | 06:26 | 14.2 | `LaborEthicsFrozen_current-models_2026-12-16` |
| Frozen SubQ | `subq-savant-1.4`, concurrency 10 | `da9dd239` | 06:41 | 81.7 | `LaborEthicsFrozen_subq-large_2026-12-16` |

Captures are in `tests/eval/results/p155_subq_benchmark/`, which is
git-ignored. The SubQ folder also holds comparisons with run 6
(`vs_run6/`) and with the baseline rerun (`vs_rerun_baseline/`).

## Results side by side

Printed by `probes/results_table.py` from the two captures and their daemon
logs.

| Measure | Frozen baseline | Frozen SubQ |
|---|---|---|
| File nodes | 108 | 108 |
| Wall time, minutes | 14.2 | 81.7 |
| Model calls recorded | 173 | 200 |
| Input / output tokens, all models | 9,937,963 / 208,063 | 10,810,175 / 487,905 |
| Enrichment rows with a summary | 108 of 108 | 108 of 108 |
| Enrichment summary, mean characters | 433.1 | 639.0 |
| Enrichment cross references | 456 | 599 |
| Rows without their closing fields | 2 | 2 |
| Group reasoning rows | 4 | 1 |
| Clusters built / modules synthesized | 56 / 56 | 52 / 52 |
| Files covered by a module | 108 | 108 |
| Rationale rows seeded | 119 | 78 |
| Concept candidates after dedup | 17 | 15 |
| Curation | 12 active (from 12 validated), 2 triage, 3 archived | 12 active (from 14 validated), 1 triage, 0 archived |
| Concepts saved (active) | 14 (12) | 13 (12) |
| Concept anchors / resolved % | 63 / 95.2 | 60 / 95.0 |
| Antibodies derived | 28 | 36 |
| Audit report characters / cited paths | 111,175 / 635 | 110,242 / 634 |
| Audit cited paths that exist, % | 92.1 | 97.8 |
| Atlas characters | 2,173 | 4,383 |
| Deepening passes | 1 | 3 |
| SubQ calls recorded | 0 | 148 |
| SubQ input / cached input tokens | 0 | 9,726,281 / 4,823,808 |
| SubQ output / reasoning tokens | 0 | 453,362 / 287,645 |
| SubQ recorded cost | none | $0.7652 |
| Empty turns: first / repeat | n/a | 2 / 0 |
| Modules lost | 0 | 0 |
| Connections dropped / resent | 0 / 0 | 2 / 2 |
| Answers cut at the token limit | 3 | 0 |
| Streams stopped at a character cap | 0 | 3 |
| Batched answers asked for again / files still without a row | 0 / 0 | 1 / 0 |

The recorded SubQ cost is a lower bound. A stream the client leaves early has
no usage record, so the three requests stopped at a character cap are not among
the 148 calls.

## Where the time went

Seconds per stage. The first and third columns are the runs of doc 12. The
baseline rerun read the same 108 files as the frozen runs, on the code before
the sixth round. Run 6 read an earlier state of the project: 104 files, 26 of
which differ from the frozen copy.

| Stage | Baseline rerun | Frozen baseline | SubQ run 6 | Frozen SubQ |
|---|---|---|---|---|
| enrichment | 203.9 | 167.2 | 945.6 | 1,240.9 |
| group_reasoning | 60.8 | 76.9 | 141.2 | 96.8 |
| clustering | 121.6 | 63.0 | 134.8 | 198.9 |
| deepening | 210.5 | 29.0 | 238.2 | 831.4 |
| atlas | 186.8 | 61.7 | 240.4 | 125.4 |
| concepts | 328.0 | 230.6 | 745.8 | 1,893.6 |
| audit | 152.5 | 119.6 | 346.4 | 406.1 |
| Deepening passes | 5 | 1 | 1 | 3 |
| Wall time, minutes | 22.8 | 14.2 | 48.7 | 81.7 |

By stage group the frozen baseline spent 89.7 s in fast sync, 350.5 s in deep
enrichment and 412.2 s in finalize. The frozen SubQ run spent 85.8 s, 2,391.3 s
and 2,425.6 s.

Three things account for most of the 33 minutes the frozen SubQ run took over
run 6:

* Concepts took 19 minutes longer. Ten of them are one request that got no
  answer (see below).
* Deepening made three passes of 20 files where run 6 made one: 10 minutes.
  The SubQ endpoint answers these one at a time.
* Enrichment took 5 minutes longer. One batch had to be asked for twice.

Between the two baselines the sixth round is the only code difference.
Deepening made one pass where the rerun made five, which is 181 of the 516
seconds. Atlas, clustering, concepts and audit do not run the changed code and
were faster too. How much of that is the provider's speed on the day was not
measured.

A deepening pass rewrites 20 files, and passes repeat until every row scores
above the settle threshold. The frozen SubQ run had 103 of 108 rows settled
after its first and second pass and 108 after its third. The baseline rerun had
105, 106, 106 and 106 after its first four. Which rows were under the threshold
was not looked at.

## What happened in the SubQ run

Each of these was recovered by code from the earlier rounds. None of them cost
a row or a module. Together they cost time.

* The 33-file batch of the first enrichment tier came back as a closed JSON
  answer of 2,821 characters with one file's entry: 237,209 input tokens, 2,901
  output tokens, 2,247 of them reasoning. The model ended its turn there. The
  enricher asked again for the other 32 files and got them (234,516 input
  tokens, 11,320 output). The tier ended with 83 of 83 rows.
* Two requests were dropped with no response, one at once and one 18 seconds
  after it was sent. Both were sent again and answered.
* Two module requests ended with no answer text after 254 and 263 reasoning
  tokens. Both were asked again and answered: 52 of 52 modules.
* One concept-generation request (the `intent` angle) had no answer after 600
  seconds. The stage's own timeout asked again and the second request was
  answered. Why the first one hung is not known.
* Three streams were stopped at a character cap: the one group reasoning
  answer at 8,000 characters and two deepening answers at 12,000.

## The sixth round, seen live

The sixth round (`da9dd239`) had only been unit-tested. The frozen baseline is
its first live run.

* The request for 17 documents was answered with 12,949 output tokens: 17 of
  17 rows and no file asked for again. Its limit is 16,384, deepseek's ceiling,
  by the code and its unit tests; the log does not print it. In both earlier
  baselines this request stopped at its limit of 10,700.
* The client logged three answers cut at their limit on the Ollama path, which
  it could not see before: two deepening answers at 2,048 tokens and one
  concept seeding answer at 16,384 tokens (67,837 characters).

Counting backwards from the baseline rerun's capture, which was written before
the client could log this, shows how common it is. In that run these answers
ended on exactly their limit: one enrichment answer at 10,700 and one at 2,048,
six deepening answers at 2,048, two concept answers at 16,384 and one audit
answer at 16,384.

## Rows half-written by the single-file path

Deepening asks for one file at a time, through `_call_and_parse` in
`src/prep/core/epistemic_enrichment.py`. That request reserves 2,048 output
tokens and caps the answer at 12,000 characters.

In the frozen baseline the two deepening answers cut at 2,048 tokens are for
`docs/ROADMAP.md` (9,162 characters) and `docs/AI_GUIDE.md` (9,400 characters).
Both stop inside the `context` string of a cross reference. The parser closes
such an answer by hand, and the result has a summary and a list of cross
references, so it was saved. `tech_debt`, `staleness_risk` and
`epistemic_confidence` come after the cross references in the answer, so the
saved row has none of them and gets the default confidence of 0.5. It replaced
the complete row the batched tier had written for the file. This was checked by
parsing the two logged answers and matching them to the rows in the capture.

A row with no `staleness_risk` and a confidence of exactly 0.5 is the mark of
this. The six captures checked all have such rows, all of them documents:

| Capture | Rows with the mark | What cut the answer |
|---|---|---|
| First baseline | 5 | not logged |
| Baseline rerun | 6 | six deepening answers of exactly 2,048 tokens |
| Frozen baseline | 2 | two answers cut at 2,048 tokens |
| SubQ run 5 | 1 (`docs/AI_GUIDE.md`) | the stream stopped at 12,000 characters |
| SubQ run 6 | 1 (`docs/AI_GUIDE.md`) | the stream stopped at 12,000 characters |
| Frozen SubQ | 2 (`docs/AI_GUIDE.md`, `docs/PARTICIPATION.md`) | two streams stopped at 12,000 characters |

The two models are cut by different limits. deepseek does not reach 12,000
characters because 2,048 tokens end near 9,400. The SubQ model has room in
tokens and is stopped by the character cap. A comment in the client set the
cap from the first baseline's answers, the longest of which had 9,423
characters. That one was very probably cut at 2,048 tokens: the two cut
answers here have 9,162 and 9,400.

## Seventh round of fixes

Commit `543e7a9a`.

* The client records why it left a stream early. A stream stopped at the
  character cap gets the finish reason `max_chars` and one stopped for
  repeating itself gets `repetition`. Both count as cut for
  `answer_was_cut`. Before this the finish reason was empty, so no caller
  could tell. An Ollama answer arrives whole, so there the cap cuts nothing,
  and only an answer that was cut back counts.
* The single-file path asks once more when its answer was cut, with twice the
  output tokens, twice the character cap and the extra tokens added to the
  context size. When the second answer is cut too, it saves no row. In
  deepening the file then keeps the row it had, and it is not tried again in
  the same run.

The batched path reads the same flag. A batched answer stopped at its
character cap is handled by the code of the fourth round: the half-written last
entry is dropped and its file asked for again. A batch's cap is 12,000
characters a file, and no run has reached it.

This round has not been run against a live model.

## Agreement between runs on identical files

The three runs below read the same 108 files. The measures are those of the
comparison tool: the share of files given the same role by the catalogue, the
Jaccard overlap of inferred edges, the share of files given the same
architecture layer by enrichment, and the Jaccard overlap of the pairs of files
that share a module. The catalogue and the inferred edges do not use the Deep
reasoning slot.

| Pair | Role same | Inferred edges | Layer same | Module co-membership |
|---|---|---|---|---|
| Baseline rerun and frozen baseline (deepseek both) | 0.927 | 0.160 | 0.907 | 0.136 |
| Frozen baseline and frozen SubQ | 0.883 | 0.261 | 0.963 | 0.105 |
| Baseline rerun and frozen SubQ | 0.890 | 0.283 | 0.935 | 0.120 |

Doc 12 could only say this with a caveat about changed files. Here the files
are the same. The two models assign the same layer to more files (0.963 and
0.935) than two deepseek runs do (0.907). Module membership is unstable in all
three pairs: the overlap is 0.136 at most, where 1 would mean the same files
share modules in both runs.

For reference, run 6 and the frozen SubQ run, which did not read the same
files, score 0.870, 0.104, 0.962 and 0.219.

## What the pair says

* With the SubQ model in Deep reasoning a rebuild of this project took 5.8
  times as long as the baseline on the same files. In doc 12's pair, on
  different files, it took 2.1 times as long. The SubQ run's time is spread
  over enrichment, deepening and concepts.
* The counts the pipeline produces are close: 12 active concepts in both, 56
  and 52 modules, 108 of 108 rows. The SubQ run's summaries are longer and its
  atlas is twice as long. Its audit cites paths that exist more often (97.8%
  against 92.1%).
* Nothing measured here says which model's output is better. The agreement
  figures cannot, because two runs of one model differ as much as two models
  do. `LaborEthicsFrozen_subq-large_2026-12-16/blind_pairs.md` has 22 items
  from the two frozen runs side by side with the model names removed, and the
  key is in `blind_pairs_key.json`. It was judged after this note was written:
  see `14_BLIND_PAIR_JUDGMENT_2026-12-16.md`.

## Open items

* The seventh round has not been run live.
* On a model with a large window group reasoning makes one group for the whole
  project, and that one answer is capped at 8,000 characters
  (`TASK_MAX_CHARS["group_reasoning"]`). It was stopped there in run 6 and in
  the frozen SubQ run, and each of those runs has its one group row all the
  same. deepseek's four group answers arrive whole through Ollama, 18,906
  output tokens in all. Group reasoning does not read whether its answer was
  cut.
* Concept seeding packs the modules into two requests by the model's window.
  On deepseek one of the two answers stopped at the 16,384-token ceiling in the
  frozen baseline, and two concept answers did in the rerun. What is lost from
  such an answer was not looked at. The frozen baseline seeded 119 rationale
  rows, the rerun 87 and the SubQ run 78.
* One audit answer in the baseline rerun ended on 16,384 tokens.
* A stream the client leaves early has no usage record, so its tokens and its
  cost are in no capture.
* The SubQ model answered a 33-file batch with one entry and ended its turn.
  It also left one request without an answer for 600 seconds. Neither has a
  known cause.
* The number of deepening passes ranged from 1 to 5 over four runs and decides
  several minutes of a run. Which rows stay under the settle threshold, and
  whether the half-written rows above are among them, was not looked at.
* The LM Studio path records no response details, so a cut answer cannot be
  seen there.
* The open items of doc 12 stand, apart from the document batch on deepseek,
  which the frozen baseline shows fixed for 17 documents.

## Tests

`tests/test_p155k_single_file_cut_answers.py` has 18 tests. Fourteen fail
without the change: the client tests on an empty finish reason, the others on
one request sent where two are needed or on a row with no `staleness_risk`.
The other four hold behaviour that must not change, such as a whole Ollama
answer longer than the cap not counting as cut.

The 56 related test files with every `tests/test_p155*.py` and the run-tool
tests: 960 passed, 1 failed
(`tests/test_agent_core.py::TestPrepReadAccess::test_save_observation_delegates`,
which fails without these changes too). The live cloud tests were deselected.
The whole suite was not run. Ruff and mypy report the same number of findings
for the two changed source files as before the change.

## State left behind

* The project "Labor Ethics (frozen 2026-12-16)" is registered with auto-run
  off. Its folder is 25 MB plus the index of the SubQ run, and its files match
  the checksum list. Removing the project and its folder is safe once the
  comparison is no longer needed. The tar in `frozen_input/` can rebuild it.
* Deep reasoning is on `deepseek-v4-pro:cloud`, and the four slots equal
  `slots_before_subq_run.json`.
* The daemon runs `543e7a9a` and reports its code as not stale.
* Auto-run is off for Labor Ethics, Applifier and the frozen copy.
* The live Labor Ethics project was read once and not written. Its index is
  the one the baseline rerun left.
* Nothing is pushed.
