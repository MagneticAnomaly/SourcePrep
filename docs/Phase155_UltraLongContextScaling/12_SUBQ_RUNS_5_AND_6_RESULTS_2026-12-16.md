# SubQ runs 5 and 6 on Labor Ethics, and a fresh baseline (2026-12-16)

Follows: `10_SUBQ_RUNS_2_TO_4_RESULTS_2026-12-16.md` and
`11_HANDOFF_FOR_REVIEW_SUBQ_BENCHMARK_2026-12-16.md`.

Run 4 with the SubQ model (`subq-savant-1.4`) in the Deep reasoning slot lost 14
of 17 document rows in one batched enrichment request. Docs 10 and 11 say the
cause is not established. This note records what was found about it, three more
rounds of fixes, two more SubQ runs and a second baseline run on the same code
as the last SubQ run.

The short version:

* Run 6 is the first SubQ run that lost no enrichment row, no module and no
  model pass. It took 48.7 minutes and $0.61.
* On the same code the baseline models take 22.8 minutes, not the 13.2 of the
  first baseline. The first baseline ran older code that did less work.
* The baseline loses document rows to the same kind of fault as run 4. Its
  17-document request has stopped at its output limit in both baseline runs.
  The sixth round fixes that and has not been run live.
* Labor Ethics was edited through the night, so no two runs after run 4 read
  the same files.
* Two runs of the same model differ from each other about as much as a SubQ
  run differs from a baseline run, on the measures the comparison tool has.
  One run for each configuration does not show which model's output is better.

## What was run

Every run is a from-scratch rebuild (`POST /pipeline/rebuild`) of Labor Ethics
(`/Volumes/Thunderbolt/AI/bad-abuse`). Deep reasoning was on `subq-savant-1.4`
at endpoint concurrency 10 for the numbered runs and on `deepseek-v4-pro:cloud`
for the two baselines. The other slots did not change: Fast & parsing and the
swarm coordinator on `glm-5.3-flash:cloud`, code on `kimi-k2.7-code:cloud`.
After each SubQ run Deep reasoning was set back and the four slots were checked
against the saved slot file. The daemon was restarted before every run and
reported its code as not stale.

"Source" is the last commit that changed `src/prep` before the run started.
For the first baseline and runs 1 to 4 it is worked out from the commit times.
From run 5 on the capture records it. "Project state" is the project's commit
and the paths that differed from it when the run started.

| Run | Source | Started (EST) | Project state | File nodes | Change before the run |
|---|---|---|---|---|---|
| Baseline | `857ab8db` | 12-15 18:18 | not recorded | 99 | none |
| 1 | `46a10639` | 12-15 20:59 | not recorded | 99 | SubQ model in Deep reasoning |
| 2 | `c60ea975` | 12-15 22:18 | not recorded | 99 | first round of fixes |
| 3 | `38ea9d07` | 12-15 23:18 | not recorded | 99 | second round |
| 4 | `18d508b9` | 12-16 00:46 | not recorded | 99 | third round |
| 5 | `b3d2eea5` | 12-16 02:14 | `c833758`, `AGENTS.md` changed | 104 | fourth round |
| 6 | `28880a61` | 12-16 03:14 | `c833758`, 3 paths changed | 104 | fifth round |
| Baseline rerun | `28880a61` | 12-16 04:03 | `c833758`, 33 paths changed | 108 | none: same code as run 6 |

Captures are in `tests/eval/results/p155_subq_benchmark/`, one folder per run.
The folders of this note are `LaborEthics_subq-large-run5_2026-12-16`,
`LaborEthics_subq-large-run6_2026-12-16` and
`LaborEthics_current-models-rerun_2026-12-16`. The folder is git-ignored, so
the captures exist only on this machine. `probes/results_table.py` in it prints
the table below from the captures and the daemon logs.

## Corrections to docs 10 and 11

* Both say the cause of run 4's lost rows is not established. The answer was
  cut at the output token limit. Why that answer was so long is still not
  known; "Why run 4 lost 14 document rows" has what is established and what is
  not.
* Doc 10 says the three files that kept a row are the 1st, 3rd and 4th of the
  17 in alphabetical order, and reads that as evidence against a cut after
  three entries. The prompt does not list the documents alphabetically. It
  lists the 15 structured documents first and the two narrative ones
  (`SECURITY.md`, `docs/ROADMAP.md`) last, so `README.md`, `docs/AI_GUIDE.md`
  and `docs/CHAPTERS.md` are the first three in the prompt. The three rows kept
  are the first three entries of the answer.
* Both give each run's "daemon code" from the capture's `code_revision`. That
  field is `HEAD` when the capture was written, not the commit the daemon ran.
  The baseline's capture names a commit made two hours after the run, and run
  4's names a website commit from another session. The table in "What was run"
  above gives the last commit that changed `src/prep` before each run.
* Both set the SubQ runs against the first baseline's 13.2 minutes and 173
  calls. That run was on older code. Its atlas stage made no model call, and 55
  of its 80 deepening answers were cut at the 3,000-character cap and are not
  among its recorded calls. On the code of run 6 the baseline takes 22.8
  minutes and 258 calls. See "Fresh baseline on the same code".
* Both treat the first baseline as free of the faults found on SubQ. It lost a
  document row to an answer cut at the output limit, with no log line. See "The
  document batch stops at its limit on deepseek".

## Why run 4 lost 14 document rows

Established from the records:

* The request was sent with `max_tokens` 26,700, which is 600 a file for 17
  files, 500 for the wrapper and 16,000 for reasoning
  (`clamp_batch_num_predict`). Its usage row records 26,700 output tokens. The
  provider stopped the answer at the limit.
* The client returned a cut answer that has text without a log line. Only a cut
  answer with no text raised.
* `BatchedResponseParser.parse` closes cut JSON by hand and keeps the complete
  entries. The enricher counted every file with no entry as failed. It did not
  name them and did not ask again.
* The limit is large enough for this request when the answer is normal. The
  same request in four tellings:

| Telling | Input tokens | Output tokens | Reasoning | Answer | Wall time | Rows |
|---|---:|---:|---:|---:|---:|---:|
| Run 2 | 200,882 | 12,302 | 570 | 11,732 | 2.5 min | 17 |
| Run 3 | 199,246 | 23,170 | 11,276 | 11,894 | 5.2 min | 17 |
| Run 4 | 194,226 | 26,700 | 9,521 | 17,179 | 11.5 min | 3 |
| Replay, 2026-12-16 02:00 | 215,201 | 16,913 | 6,398 | 10,515 | 1.8 min | 17 |

  The replay sent run 4's request again from a copy of its snapshot
  (`tests/eval/results/p155_subq_benchmark/probes/doc_batch_replay/`). Its
  answer is 50,107 characters of compact JSON: 17 entries of 2,132 to 4,097
  characters, about 619 answer tokens each, with no run of three or more
  whitespace characters.

* Run 4's answer had 17,179 answer tokens, 60% more than any other telling, and
  produced three rows. Run 4's code counted any entry that parsed to a
  non-empty object as a row, and the parser keeps a half-written entry with
  the members that were complete. A fourth entry with so much as its `id`
  written would have made a fourth row. Checked against the parser with
  synthetic answers:

| Where the answer stops | Entries parsed | Rows under run 4's code |
|---|---:|---:|
| after the third entry's comma | 3 | 3 |
| after 60,000 newlines that follow the third entry | 3 | 3 |
| after the `{` of the fourth entry, or inside its first key | 3 or 4 | 3 |
| after the fourth entry's `id` | 4 | 4 |
| inside the fourth entry's summary, however long | 4 | 4 |

Inferred, not established:

* Three normal entries cost about 1,900 answer tokens. The other 15,000 went
  somewhere that left no member of a fourth entry. Two shapes fit. One is a
  run of whitespace after the third entry. The request uses
  `response_format: json_schema`, and whitespace between two tokens is valid
  JSON, so a decoder held to the schema can go on writing it. The other is a
  member of the third entry that never ended, a string or a list: the parser
  would keep that entry with its complete members, which also gives three
  rows.
* The answer's body was not kept. Bodies are not logged on this path, and
  deepening rewrote all three rows. Which shape it was is not known.
* The request also ran at about 39 output tokens a second, against 74 to 156
  in the other three tellings. Nothing explains that.

## Fourth round of fixes

Commit `b3d2eea5`. Tests: `tests/test_p155h_cut_batch_answers.py`.

The client (`src/prep/core/llm_client.py`):

* An answer with text that was cut at the output token limit is logged with
  the model, the limit, the output and reasoning token counts, the length of
  the text and how many characters at its end are whitespace. This is on the
  OpenAI-compatible, Anthropic and Gemini paths.
* A stream that holds 1,000 whitespace characters in a row
  (`STREAM_WHITESPACE_RUN_LIMIT`) is left. The text before the run is returned
  and the response is marked as cut (`finish_reason: whitespace_run`). An
  answer of nothing but whitespace is asked for again once.
* `answer_was_cut(meta)` tells a caller whether the last answer was cut.

Batched enrichment, for code files and documents
(`src/prep/core/epistemic_enrichment.py`, `_rows_asking_again`):

* A file with no usable row is asked for once more, in a request that names
  only the files with no row.
* The last entry of an answer that stops inside it (`_ends_inside_an_entry`)
  is dropped and asked for again, so a half-written entry is not saved as a
  row.
* An entry with none of a row's fields is not a row. A single-file answer
  already had this check.
* Both requests are logged: how many files have a row, the names of those that
  do not, whether the answer was cut, and the last 160 characters of the short
  answer. A file with no row after the second request is named and counted as
  failed.

The whitespace guard answers one of the two shapes that fit run 4. Asking again
answers both. The log line for a cut answer records what tells the two apart.

## The project changed under the benchmark

Labor Ethics is a live repository and was edited through the night. The
structural stage writes a content hash per file into `trace_manifest.json` when
a run starts, so each capture holds the state its run began from. Between
consecutive runs:

| From | To | Files in the later run | Content differs | Added |
|---|---|---|---|---|
| Baseline | Run 1 | 99 | 0 | 0 |
| Run 1 | Run 2 | 99 | 0 | 0 |
| Run 2 | Run 3 | 99 | 1 | 0 |
| Run 3 | Run 4 | 99 | 0 | 0 |
| Run 4 | Run 5 | 104 | 16 | 5 |
| Run 5 | Run 6 | 104 | 2 | 0 |
| Run 6 | Baseline rerun | 108 | 26 | 4 |

The first baseline and runs 1 to 4 read the same files but for one data file
(`scripts/campaigns-snapshot.json`). Runs 5 and 6 read a project with 5 more
files and 17 or 18 of the original 99 changed, so the first baseline is not a
like-for-like reference for them. The baseline rerun started 49 minutes after
run 6 and read 4 more files, with 26 of run 6's 104 changed. Against the first
baseline it has 9 more files and 27 of 99 changed.

The project also moved while run 6 was in flight. Three paths differed from its
commit when the run started at 03:14. By 04:02, 32 files had been modified.
Stages that put file contents in a prompt read the files when they build it, so
the later stages of run 6 saw newer files than its enrichment did.

Three changes to the tools came out of this (`e2f45617`, `fd60d756`,
`fe3b39a8`):

* `capture.json` has `source_revision`: the last commit that changed
  `src/prep`, and whether the working tree differs from it. `code_revision` was
  `HEAD` at capture time, which moves with every commit to the repository.
* `capture.json` has `project_revision`: the project's commit and the paths
  that differ from it. It is read when the capture is written, after the run.
  Run 6's lists 33 changed paths, 30 of them changed after the run started.
* The comparison report reads both runs' file hashes and says how many files
  have different content and how many are in one run only. It falls back to
  `project_revision` for a capture with no hashes.

## Run 5

Started 02:14 on `b3d2eea5`, the fourth round of fixes. 49.4 minutes, 163 model
calls, $0.61 recorded for SubQ.

* Enrichment wrote a row for all 104 files and counted none as failed. The four
  tiers held 79, 4, 4 and 17 files. The 17-document request, the one that lost
  14 rows in run 4, took 200,521 input tokens and returned 16,859 output tokens
  (6,941 of them reasoning) with 17 rows.
* None of the fourth round's log lines appears: no answer was cut at the output
  limit, no stream was left on a run of whitespace, no file was asked for
  again. The fault of run 4 did not happen in run 5, so the run does not show
  the fix working. The fix is covered by its unit tests only.
* Deepening ran one iteration over 20 files in 330 seconds. Run 4, which
  started deepening with 14 rows missing, ran five iterations in 842 seconds.
* The concept stage seeded 65 rationale rows (39 in run 4, 84 in the first
  baseline), kept 16 candidates after dedup (7, 17) and saved 14 concepts
  (6, 14). 27 antibodies were derived (18, 29).
* Clustering built 54 clusters and synthesized 52 modules. See "Two modules
  were lost to empty answers" below.
* Two requests failed the instant they were sent. See the next section.
* One stream was cut by the 12,000-character cap, in deepening (four in run 4).

## Requests that failed the instant they were sent

Runs 3, 4 and 5 log
`('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))`
four times between them. The first baseline, on Ollama Cloud, logs none.

| Run | Request | What the pipeline did |
|---|---|---|
| 3 | enrichment tier 2, 2 code files | halved the batch into 1 + 1 |
| 4 | editorial curator | fell back to the rule-based pass |
| 5 | enrichment tier 2, 4 code files | halved the batch into 2 + 2 |
| 5 | editorial curator | fell back to the rule-based pass |

What the logs show:

* Each failure is logged in the same second as the line before it. In run 5
  the tier 2 failure carries the same timestamp, 02:22:21, as "Tier 1/4
  complete". The request did not wait for a response.
* It is never the first request of a run to SubQ, and the requests that follow
  a failure succeed. The two halves of the tier 2 batch in run 5 carried the
  same four files and both returned rows, so the content of the request is not
  the cause.
* The editorial curator has made its request on SubQ twice, in runs 4 and 5,
  and it failed both times. Runs 1 to 3 saved no concepts and did not reach
  the curator. The model has not yet merged and reworded a concept board on
  SubQ: both boards are the rule-based fallback.

Each `LLMClient` keeps one `requests.Session` per thread, and a session keeps
its connections open for reuse. The failures fit a request sent on a connection
the provider had already closed: the curator's request is the first its thread
sends in the concept stage, minutes after that thread last used SubQ. The logs
do not record which thread or connection carried a request, so this is an
inference. `_cloud_request_with_retries` caught timeouts and retried on HTTP
status codes. It had nothing for a closed connection, so the error went to the
caller.

## Two modules were lost to empty answers

`subq-savant-1.4` sometimes ends a turn with reasoning tokens and no answer
text. Since the second round of fixes the client sends such a request once
more. Module synthesis, by run:

| Run | Module requests | First turn empty | Empty again when repeated | Modules lost |
|---|---|---|---|---|
| 2 | 60 | 9 | not repeated | 9 |
| 3 | 58 | 1 | 0 | 0 |
| 4 | 48 | 2 | 0 | 0 |
| 5 | 54 | 4 | 2 | 2 |

Every one of these turns is in the clustering stage. Two repeats of seven came
back empty, against 16 first turns of 220. A repeat of the same prompt looks
more likely to come back empty than a first turn, but seven is a small number.

The swarm worker (`ClusterSynthesizer.synthesize_cluster_with_angle`) has a
second request of its own with a smaller prompt: summaries of 10 member files,
no shared prefix and no source bundle. It made that request only when the first
one raised. An answer with nothing to parse went straight to "Unparseable
response" and the module was dropped, which left 2 of run 5's 104 files in no
module.

## Fifth round of fixes

Commits `0f9b16d4` and `28880a61`, with a test over a real socket in
`c3544cb2`. Tests: `tests/test_p155h_cut_batch_answers.py` (62) and
`tests/test_p155i_module_answer_retries.py` (7).

* A request whose connection was closed before any response is sent once more
  on a new connection, on the OpenAI-compatible, Anthropic and Gemini paths
  (`_connection_was_dropped`, `_cloud_request_with_retries`). The thread's
  session is closed first, since its other idle connections are as old as the
  one that failed. The warning names the model and how long the request was
  out. A host that cannot be reached, a timeout, an abort and a second drop
  are raised as before.
* The follow-up request for files a batched enrichment answer left out gets
  the usual allowance for the files it names. The fourth round gave it the
  model's whole output limit (65,536 tokens) after a cut answer. Run 4's cut
  answer was a runaway, and the larger limit would have let a repeat run 2.5
  times as far. `batch_output_ceiling` is removed again.
* The module worker makes its reduced-context request when the first answer
  has no JSON object, and logs the size of the answer it could not read. The
  sequential path (`synthesize_cluster`) has the same shape and was not
  changed: no run has used it.

A resent request is billed twice if the provider ran the first copy before it
closed the connection. Our usage records hold only requests that returned, so
they cannot show whether that happens.

## Run 6

Started 03:14 on `28880a61`, the fifth round of fixes. 48.7 minutes, 166 model
calls, $0.61 recorded for SubQ. It is the first SubQ run in which no enrichment
row, no module and no model pass was lost.

* Two requests were dropped, the same two as in run 5: the enrichment tier 2
  batch and the editorial curator. Each was logged 0.0 seconds after it was
  sent, was sent once more and was answered. Tier 2 finished with its 4 rows
  and no halved batch.
* The curator's model pass ran on SubQ for the first time. From 13 validated
  candidates it kept 11 active concepts. 25 antibodies were derived.
* Enrichment wrote a row for all 104 files. No answer was cut and no file was
  asked for again, so the fourth round's enrichment fix has still not run
  against a live fault.
* Clustering built 56 clusters and synthesized 56 modules. Two first turns
  were empty and both repeats were answered, so the reduced-context request
  for an unreadable answer did not run either.
* Deepening ran one iteration in 238 seconds.
* The group-reasoning answer was cut by the stage's 8,000-character cap. The
  row was kept. It names 8 files in its blast radius, against 20 in run 5. A
  stream the client leaves has no usage chunk, so this request is missing from
  the usage records and from the recorded cost.

### The seeder's row count is the model's choice

The concept seeder wrote 35 rationale rows in run 6, 65 in run 5 and 39 in
run 4. The first baseline wrote 84. Run 6 lost nothing upstream, so lost rows
do not explain a low count. Neither of run 6's two seeding answers was cut: the
log has no cut-answer line, and the requests returned 4,779 and 4,416 output
tokens, under a fifth of what a batch of that size is allowed.

The seeding prompt asks for "0-3" entries per module and nothing checks how
many come back. SubQ's temperature is fixed at 1.

The count of rationale rows does not set the count of candidates either: 19
candidates after dedup came from run 6's 35 rows, 16 from run 5's 65 and 7 from
run 4's 39.

## Fresh baseline on the same code

Started 04:03 on `28880a61`, the code of run 6, with Deep reasoning on
`deepseek-v4-pro:cloud`. 22.8 minutes, 258 model calls, every stage completed.
Labor Ethics had 108 files by then, 4 more than run 6 read.

Seconds by stage, for the two runs on the same code:

| Stage | Baseline rerun | Run 6 (SubQ) |
|---|---:|---:|
| enrichment | 203.9 | 945.6 |
| group_reasoning | 60.8 | 141.2 |
| clustering | 121.6 | 134.8 |
| deepening | 210.5 | 238.2 |
| atlas | 186.8 | 240.4 |
| concepts | 328.0 | 745.8 |
| audit | 152.5 | 346.4 |
| Whole run, minutes | 22.8 | 48.7 |

* The SubQ run takes 2.1 times as long, not the 3.7 times that run 6 against
  the first baseline gives. Enrichment and concepts make up most of the gap.
  Enrichment on SubQ is five requests. The largest read 518,474 input tokens
  and wrote 34,496 output tokens, half of them reasoning.
* The first baseline (13.2 minutes, `857ab8db`) did less work. Its atlas stage
  finished in 1.4 seconds with no model call. The rerun's made 7 calls in 187
  seconds and wrote 2,484 characters against 642. Doc 09 noted the short atlas
  and did not look into it. Which commit changed that has not been traced.
* The first baseline's log has 55 single-file answers cut at the 3,000-character
  cap, all in deepening. Its capture records 25 deepening calls for 80 deepened
  files, so those 55 answers are not in its 173 calls. The first round raised
  that cap to 12,000. The rerun has no answer cut at a character cap.
* Deepening on deepseek ran 5 iterations of 20 files and rewrote 100 of the 108
  enrichment rows with single-file answers. On SubQ, runs 5 and 6 settled every
  row in the first iteration and rewrote 20. The rows that later stages read
  are mostly single-file answers in the baseline and mostly batched answers on
  SubQ.
* The concept stage seeded 87 rationale rows, kept 21 candidates and saved 20
  concepts, 18 of them active. 35 antibodies were derived.
* No request to Ollama was dropped, in either baseline.

### The document batch stops at its limit on deepseek

The rerun logged the fourth round's line for the first time in a live run:

```
Batched epistemic doc answer has rows for 15 of 17 files; asking again for 2:
SECURITY.md, docs/ROADMAP.md. The answer is 47123 characters and ends: '...
"rationale": "39 states share ZCTAs across state lines, so postal code alone'
```

* The request went out with `num_predict` 10,700: 600 tokens a file for 17
  files and 500 for the wrapper. deepseek gets no reasoning allowance. The
  usage row records 10,700 output tokens. The answer stopped at the limit,
  inside a string of its fifteenth entry.
* The first baseline's request for the same 17 documents also records 10,700
  output tokens. That run logged "Tier 4/4 complete: 16 enriched, 1 failed" and
  nothing else. The fault was there before any SubQ run and nothing showed it.
* Fifteen entries in 10,700 tokens is 713 tokens an entry. The SubQ model's
  entries for the same documents run 620 to 700. An allowance of 600 a file is
  below both. SubQ's requests fit only because of the 16,000 tokens added for
  reasoning.
* Ollama reports a cut answer in the closing line of its response
  (`done_reason: "length"`; checked against `glm-5.3-flash:cloud` and
  `deepseek-v4-pro:cloud` with an 8-token limit). The client did not read it.
  The enricher drops the last entry of an answer the client says was cut, so
  on the Ollama path it kept the half-written fifteenth entry as a row.
* The second request, for the two files left out, had a limit of 2,048 tokens
  and records 2,048 output tokens. Both of its rows were counted, and the run
  logged "17 enriched, 0 failed". The answer bodies are not kept. An answer
  that stops at its limit after two entries very probably stops inside the
  second.
* Deepening rewrote 15 of the 17 document rows afterwards, among them the two
  asked for again and both documents that mention ZCTAs. The two it left are
  whole. No half-written row is in the rerun's capture.

## Sixth round of fixes

Commit `da9dd239`. Tests: `tests/test_p155j_ollama_cut_answers.py` (12).

* The Ollama path records why an answer ended and how many tokens it wrote in
  `last_response_meta`, and logs an answer cut at the output limit the way the
  other provider paths do. `answer_was_cut` is then true for a cut Ollama
  answer, so the enricher drops the half-written last entry and asks for that
  file again.
* A batch of documents reserves 1,200 output tokens a file
  (`DOC_ENTRY_OUTPUT_TOKENS`), up from 600. For 17 documents on deepseek that
  is the model's ceiling of 16,384 tokens, where 17 entries of 713 tokens need
  about 12,600. The second request for two documents gets 2,900.
* A batch of code files keeps 600 a file. No code request in either baseline
  records an output count that sits on its limit. The closest known is 3,136
  of 3,500 tokens for 5 files.

This round has not been run live. A cut Ollama answer with no text is returned
as before: the OpenAI-compatible path raises for that case and the Ollama path
does not.

## Results side by side

The first baseline and run 4 are from doc 10. Rows of log counts come from the
daemon log of each run.

| Measure | First baseline | Run 4 | Run 5 | Run 6 | Baseline rerun |
|---|---|---|---|---|---|
| Deep reasoning model | deepseek | SubQ | SubQ | SubQ | deepseek |
| Source commit | `857ab8db` | `18d508b9` | `b3d2eea5` | `28880a61` | `28880a61` |
| File nodes | 99 | 99 | 104 | 104 | 108 |
| Wall time, minutes | 13.2 | 53.4 | 49.4 | 48.7 | 22.8 |
| Model calls recorded | 173 | 218 | 163 | 166 | 258 |
| Enrichment rows with a summary | 94 of 99 | 99 of 99 | 104 of 104 | 104 of 104 | 108 of 108 |
| Enrichment summary, mean characters | 576.9 | 812.3 | 537.9 | 502.8 | 676.0 |
| Enrichment cross references | 542 | 792 | 468 | 505 | 728 |
| Decisions per file | 0.5 | 1.1 | 0.6 | 0.6 | 0.7 |
| Files deepened | 80 | 97 | 20 | 20 | 100 |
| Deepening iterations | 4 | 5 | 1 | 1 | 5 |
| Group reasoning rows | 4 | 2 | 1 | 1 | 5 |
| Clusters built / modules synthesized | 65 / 65 | 48 / 48 | 54 / 52 | 56 / 56 | 56 / 56 |
| Files covered by a module | 98 | 85 | 102 | 104 | 108 |
| Rationale rows seeded | 84 | 39 | 65 | 35 | 87 |
| Concept candidates after dedup | 17 | 7 | 16 | 19 | 21 |
| Concept board curated by the model | yes | no: request dropped | no: request dropped | yes | yes |
| Concepts saved (active) | 14 (12) | 6 (5) | 14 (14) | 11 (11) | 20 (18) |
| Concept anchors / resolved % | 57 / 86.0 | 32 / 90.6 | 63 / 92.1 | 41 / 95.1 | 80 / 90.0 |
| Antibodies derived | 29 | 18 | 27 | 25 | 35 |
| Audit report characters / cited paths | 131,504 / 702 | 100,988 / 531 | 100,720 / 597 | 93,480 / 627 | 145,729 / 824 |
| Audit cited paths that exist, % | 92.3 | 95.1 | 96.5 | 93.5 | 87.3 |
| Atlas characters | 642 | 4,172 | 3,726 | 3,873 | 2,484 |
| Knowledge documents | 357 | 362 | 392 | 392 | 408 |
| SubQ calls | 0 | 172 | 113 | 116 | 0 |
| SubQ input / cached input tokens | 0 | 9,605,333 / 4,402,048 | 8,826,242 / 4,924,160 | 8,981,695 / 4,990,592 | 0 |
| SubQ output / reasoning tokens | 0 | 516,510 / 307,276 | 344,269 / 215,114 | 330,826 / 205,245 | 0 |
| SubQ recorded cost | none | $0.8226 | $0.6116 | $0.6144 | none |
| Empty turns: first / repeat | n/a | 2 / 0 | 4 / 2 | 2 / 0 | n/a |
| Modules lost to an unreadable answer | 0 | 0 | 2 | 0 | 0 |
| Connections dropped / resent | 0 / 0 | 1 / 0 | 2 / 0 | 2 / 2 | 0 / 0 |
| Batches halved | 0 | 0 | 1 | 0 | 0 |
| Batched answers that left files out / files then with no row | not logged | not logged | 0 / 0 | 0 / 0 | 1 / 0 |
| Streams cut at a character cap | 56 | 4 | 1 | 2 | 0 |
| Rate-limit log lines in the run | 0 | 0 | 0 | 0 | 0 |

Ollama Cloud calls record no cost, so the baselines have no cost figure. The
SubQ cost leaves out any stream the client cut at a character cap: such a
stream has no usage chunk.

## Agreement between runs

`tools/pipeline_run_compare.py` scores how far two runs agree. The catalogue
and inferred-edge stages do not use the Deep reasoning slot, so their rows show
how much the same models vary from one run to the next.

| Pair | Deep reasoning | Files changed / only in one run | Role same | Inferred edges, Jaccard | Layer same | Module co-membership, Jaccard |
|---|---|---|---:|---:|---:|---:|
| Run 3, run 4 | SubQ, SubQ | 0 / 0 | 0.905 | 0.220 | 0.960 | 0.101 |
| Run 5, run 6 | SubQ, SubQ | 2 / 0 | 0.903 | 0.330 | 0.923 | 0.464 |
| First baseline, rerun | deepseek, deepseek | 27 / 9 | 0.866 | 0.215 | 0.869 | 0.156 |
| First baseline, run 4 | deepseek, SubQ | 1 / 0 | 0.947 | 0.352 | 0.808 | 0.110 |
| First baseline, run 5 | deepseek, SubQ | 17 / 5 | 0.891 | 0.389 | 0.838 | 0.232 |
| First baseline, run 6 | deepseek, SubQ | 18 / 5 | 0.887 | 0.405 | 0.798 | 0.195 |
| Rerun, run 5 | deepseek, SubQ | 26 / 4 | 0.877 | 0.366 | 0.913 | 0.232 |
| Rerun, run 6 | deepseek, SubQ | 26 / 4 | 0.906 | 0.187 | 0.894 | 0.179 |

* Runs 3 and 4 read identical files with the same models in every slot. They
  share 22% of their inferred edges and 10% of their module pairings. The
  pipeline's output varies that much with nothing changed but the code of one
  round of fixes and the 14 rows run 4 lost.
* Module co-membership between a SubQ run and a baseline run (0.11 to 0.23)
  is inside the range of two runs of the same model (0.10 to 0.46).
* The architecture layer of a file is the one measure with a possible
  difference. Two SubQ runs agree on 92% and 96% of files. A SubQ run and a
  baseline run agree on 80% to 91%. The two baselines agree on 87%, with 27
  files changed between them.

These figures do not rank the models. They say that a quality difference
smaller than the run-to-run variation cannot be read from one run each.

## What the runs say

* After five rounds the SubQ model completes the pipeline with nothing lost
  (run 6), at about 49 minutes and $0.61 for a 104-file repository. The
  baseline models take about 23 minutes on the same code.
* 62% of the SubQ model's output tokens in runs 5 and 6 are reasoning. Its
  effort is `high`, set in the first round after `low` ended one turn in four
  with no answer.
* Every fault found on SubQ so far was a fault in how the pipeline handles a
  short, empty or failed answer. The same handling loses rows on the baseline
  models too, where it went unseen: one document row lost in the first
  baseline, and a half-written row counted as whole in the rerun.
* The faults of runs 3 to 5 are handled in run 6 by the code written for them:
  two dropped connections were resent and answered, two empty module turns
  were repeated and answered. The fixes for a batched answer cut at the limit
  (round four) ran live once, on the baseline, and showed the gap that round
  six closes. Round six and the module worker's smaller-prompt fallback have
  not run live.
* Three counts differ a lot between runs of the same model: rationale rows
  seeded (35 to 65 on SubQ, 84 and 87 on deepseek), group-reasoning rows and
  deepening iterations. A comparison of concept counts between one SubQ run
  and one baseline run is inside that spread.

## Open items

Not known:

* Why run 4's answer for 17 documents ran to its limit. It has not happened
  again in three tellings of that request.
* Why SubQ closes connections that have sat idle. The cause is inferred from
  timing. The resend is shown to work in run 6.
* Whether a request that is resent after a dropped connection is billed twice.
* Which commit made the atlas stage start calling the model.

Pipeline faults seen and not fixed:

* A batch of documents can be larger than the model can answer in one
  response. Batches are sized by input tokens and a file count. At 713 tokens
  an entry, deepseek's 16,384-token ceiling holds about 22 entries. A second
  request asks for the files left out, once.
* On each deepening iteration after a rebuild the drift gate marks every file
  stale ("triggered by reset barrier") and 20 are rewritten. How many rows are
  rewritten depends on how many iterations two or three unsettled rows take: 20
  on SubQ, 100 on deepseek.
* Deepening sends its single-file requests one at a time: 238 seconds for 20
  files on SubQ.
* The group-reasoning answer is cut at 8,000 characters and the 12,000 cap on
  single-file answers still cuts one or two streams a run on SubQ. A cut
  stream is kept as a row and is missing from the usage records.
* The concept seeder asks for "0-3" entries a module and nothing checks how
  many come back.
* The catalogue stage drops the items of a partial answer without a log line.
  The clustering batch path writes a placeholder module and counts it as
  synthesized. The sequential module path (`synthesize_cluster`) does not ask
  again for an answer with no JSON object.
* The concepts stage reports `completed` when it saved no concept.
* A cut Ollama answer with no text is returned as an empty answer.
* Carried over from doc 11: the interplay of the answerless flag and the retry
  in `_generate_asking_again`, the lease release on `LLMRequestAborted`, the
  validate swarm's unused timeout, and `min_effort` overriding a lower effort.

About the benchmark:

* The input is not pinned. A frozen copy of Labor Ethics, registered as its own
  project, would give every run the same files. That is Eric's call: it adds a
  project to his daemon.
* There is one run for each configuration and code version. The agreement
  table above says three or more runs each are needed before counts can be
  compared.
* The blind sheets (`blind_pairs.md` in each capture folder, 22 items) have not
  been judged. They are the only measure of quality the benchmark has.
  `LaborEthics_subq-large-run6_2026-12-16/vs_rerun_baseline/` holds the sheet
  for the two runs on the same code.

## Tests

* `tests/test_p155h_cut_batch_answers.py`: 62.
* `tests/test_p155i_module_answer_retries.py`: 7.
* `tests/test_p155j_ollama_cut_answers.py`: 12.
* `tests/test_pipeline_run_tools.py`: 39.
* The 56 test files that import the changed modules, with the `test_p155*`
  files and the run-tool tests: 942 passed and 1 failed.
  `tests/test_agent_core.py::TestPrepReadAccess::test_save_observation_delegates`
  fails without these changes too. The full suite was not run.
* Ruff and mypy counts for `llm_client.py`, `epistemic_enrichment.py`,
  `prompt_budget.py` and `cluster.py` are the same as before the fifth round:
  81, 167, 28 and 193 for ruff, 26, 17, 0 and 10 for mypy.

## State left behind

* Commits on local `main`, none pushed: `b3d2eea5`, `e2f45617`, `fd60d756`,
  `0f9b16d4`, `28880a61`, `c3544cb2`, `fe3b39a8`, `da9dd239` and the commit of
  this note.
* The four model slots equal `slots_before_subq_run.json`. This was checked
  after runs 5 and 6 and after the baseline rerun.
* The daemon was restarted on `da9dd239` and reports its code as not stale.
* Auto-run is off for Labor Ethics and Applifier, as before.
* The SubQ endpoint is saved with concurrency 10. No slot points at it.
* Labor Ethics' index holds the baseline rerun.
