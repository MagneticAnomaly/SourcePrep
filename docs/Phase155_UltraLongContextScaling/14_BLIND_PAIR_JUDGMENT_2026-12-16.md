# Blind judgment of the frozen-copy pair (2026-12-16)

Doc 13 left the blind sheet for the two runs on the frozen copy of Labor Ethics
unjudged. This note records the judgment: how it was done, what the two
reviewers decided, what explains their preference, and the defects in the
pipeline that the review turned up. No code changed.

The short version:

* Two reviewers who were not told which run wrote which side preferred the SubQ
  run's output in 15 of the 22 items and the baseline's in 5. One item was equal
  for both, and one was split (equal for one reviewer, SubQ by a slight margin
  for the other). They gave the same overall verdict on 21 of 22 items and never
  named opposite winners.
* The preference follows the deepening stage more than the model. Deepening
  rewrote 60 of the SubQ run's 108 rows and 20 of the baseline's. In the 12
  sampled files where only the SubQ run's row had been rewritten, the SubQ row
  won 11. In the 8 sampled files where both rows came from the same stage, the
  reviewers split: baseline 3, SubQ 3 or 4, equal 1 or 2.
* Both reviewers put the baseline's audit summary clearly ahead. The SubQ
  summary reports a high-severity bug in `public/receipt-checks.js` that is not
  in the source. The pipeline put it there: its input sanitizer rewrites the
  ellipsis character in that file's regular expression to three dots before a
  model sees it. Fixed after the judgment in `6dc3be6e`.
* Every non-ASCII character in the SubQ model's rows, modules and audit
  reports was saved garbled, in both SubQ captures checked. A streamed answer
  that names no character set is decoded as Latin-1. Fixed after the judgment in
  `0c75e0c1`.
* The prompt for code rows had no relation label for a test or an import, and
  the baseline filed 18 links between a test and its module as `documented_by`.
  Fixed after the judgment in `d29af7b9`, and doc rows got labels of their
  own in `cd0e6701`.
* The pair does not show that the SubQ model writes better rows than deepseek.
  It shows that a rewritten row is preferred to one that was not rewritten, and
  that the SubQ run had 40 more of them.

## How it was judged

The sheet is `LaborEthicsFrozen_subq-large_2026-12-16/blind_pairs.md`, written by
`tools/pipeline_run_compare.py --pairs 20` with seed 155. It holds the two runs'
enrichment rows for 20 files drawn at random from the 108, the two concept
lists, and the two audit summaries. In each item the runs are labelled X and Y,
a coin decides which is which, and model names are removed.

Each reviewer worked in a sealed folder with the sheet, the list of the 108
indexed files, and the project's files unpacked from the frozen tar. These were
taken out of the files first, none of them among the 108: `.git`,
`SOURCEPREP.md` (an earlier run's atlas), the SourcePrep block in `AGENTS.md`
and `GEMINI.md`, `.claude/` and `.impeccable/`. The key was not in the folder.
The reviewers were told to open no other path and to call no SourcePrep tool,
since the index holds one run's output.

* Reviewer 1 ran on `claude-fable-5-2` and read the sheet as written.
* Reviewer 2 ran on `claude-opus-5-5` and read a copy with X and Y exchanged in
  every item.

Both got the same instructions: read each source file, check each output
statement by statement (every cross reference, every decision chain, the main
claims of the summary), record each wrong or unsupported statement with its
evidence, then say which side is more accurate, which is more useful to an
agent working on the file, and which is better overall, or that the two are
equal. They were told that length is not a merit and that an invented fact
costs more than a missing one. Reviewer 1 checked 848 statements and reviewer 2
checked 630.

The key was read only by the scoring script, after both verdict files existed.

## Verdicts

"Enrichment" means the row is as the enrichment stage wrote it
(`pass_number` 2). "Rewritten" means the deepening stage replaced it with the
answer to a single-file request (`pass_number` 3). Sizes are characters of the
item as it appears in the sheet.

| Item | Input | Baseline | SubQ run | Reviewer 1 | Reviewer 2 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| F01 | `docs/CHAPTERS.md` | enrichment, 3,785 | rewritten, 9,722 | SubQ, clear | SubQ, clear |
| F02 | `docs/DEVELOPERS.md` | enrichment, 2,704 | rewritten, 9,020 | SubQ, clear | SubQ, clear |
| F03 | `docs/OVERVIEW.md` | enrichment, 2,231 | enrichment, 741 | baseline, clear | baseline, clear |
| F04 | `public/campaign.js` | enrichment, 1,223 | rewritten, 2,968 | SubQ, clear | SubQ, clear |
| F05 | `public/campaigns/human-review-first.json` | enrichment, 1,019 | enrichment, 661 | baseline, slight | baseline, slight |
| F06 | `public/district-locate.js` | rewritten, 2,051 | rewritten, 1,689 | equal | SubQ, slight |
| F07 | `public/drafts/human-review-first/index.html` | enrichment, 1,227 | rewritten, 2,615 | SubQ, clear | SubQ, slight |
| F08 | `public/drafts/index.html` | enrichment, 1,192 | enrichment, 644 | baseline, clear | baseline, clear |
| F09 | `public/style-guide/style-guide.js` | enrichment, 1,056 | enrichment, 1,032 | SubQ, slight | SubQ, slight |
| F10 | `scripts/campaigns-snapshot.json` | enrichment, 942 | rewritten, 3,311 | SubQ, clear | SubQ, slight |
| F11 | `scripts/sync_campaigns.mjs` | enrichment, 1,443 | rewritten, 4,592 | SubQ, clear | SubQ, clear |
| F12 | `scripts/sync_design_tokens.mjs` | enrichment, 1,180 | rewritten, 3,079 | SubQ, clear | SubQ, clear |
| F13 | `tests/fixtures/district-evidence/example-export.json` | enrichment, 895 | rewritten, 1,313 | SubQ, slight | SubQ, slight |
| F14 | `tests/fixtures/district-evidence/example.region.json` | enrichment, 754 | rewritten, 984 | baseline, slight | baseline, slight |
| F15 | `tests/fixtures/hard-cases.region.json` | enrichment, 1,070 | rewritten, 1,696 | SubQ, clear | SubQ, clear |
| F16 | `tests/test_district_locate.mjs` | enrichment, 875 | rewritten, 1,530 | SubQ, slight | SubQ, slight |
| F17 | `tests/test_region_pack.mjs` | enrichment, 1,064 | rewritten, 3,422 | SubQ, clear | SubQ, clear |
| F18 | `tools/index.html` | rewritten, 3,890 | rewritten, 4,383 | SubQ, slight | SubQ, slight |
| F19 | `tools/manage-submissions.css` | rewritten, 1,540 | rewritten, 1,616 | SubQ, slight | SubQ, slight |
| F20 | `tools/manage-submissions.html` | rewritten, 3,927 | rewritten, 3,610 | equal | equal |
| C01 | concepts | 13,735 | 13,025 | SubQ, slight | SubQ, slight |
| A01 | audit summary | 11,025 | 11,154 | baseline, clear | baseline, clear |

| Count of items | Reviewer 1 | Reviewer 2 |
| :--- | ---: | ---: |
| Better overall: SubQ, baseline, equal | 15, 5, 2 | 16, 5, 1 |
| Better overall by a clear margin: SubQ, baseline | 9, 3 | 7, 3 |
| More accurate: SubQ, baseline, equal | 7, 1, 14 | 9, 2, 11 |
| More useful: SubQ, baseline, equal | 12, 6, 4 | 13, 5, 4 |

The reviewers agree on 21 of 22 items overall, on 19 for accuracy and on 20
for usefulness. If each of the 20 items they decided alike were a coin flip, a
split of 15 to 5 or a more uneven one would come up about 4 times in 100. The
items are not independent draws, as the next section shows.

## What explains the preference

A row's `pass_number` says which stage wrote it. Enrichment writes 2
(`src/prep/core/epistemic_enrichment.py:1030`) and deepening writes 3 or more
(`src/prep/core/deepening.py:546`). Deepening rewrites 20 files a pass with
single-file requests, and keeps making passes while a row scores under 0.60.

| Rows | Baseline | SubQ run |
| :--- | ---: | ---: |
| As enrichment wrote them | 88 | 48 |
| Rewritten by deepening | 20 | 60 |
| Mean size of a row as enrichment wrote it, the sheet's seven fields as JSON | 1,393 | 1,124 |
| Mean size of a rewritten row | 3,532 | 3,482 |
| Cross references in a row as enrichment wrote it | 3.3 | 2.3 |
| Cross references in a rewritten row | 8.1 | 8.1 |
| Rows as enrichment wrote them with no cross references | 0 of 88 | 19 of 48 |
| Rewritten rows with no cross references | 0 of 20 | 2 of 60 |

A rewritten row is two and a half to three times the size of one that was not,
and the two models' rewritten rows are the same size. The SubQ run's
rows total 58,628 characters over the 20 sampled files against the baseline's
34,068 because 16 of its 20 were rewritten against 4 of the baseline's.

| Sampled files | Files | Reviewer 1 | Reviewer 2 |
| :--- | ---: | :--- | :--- |
| SubQ row rewritten, baseline row not | 12 | SubQ 11, baseline 1 | SubQ 11, baseline 1 |
| Both rows as enrichment wrote them | 4 | baseline 3, SubQ 1 | baseline 3, SubQ 1 |
| Both rows rewritten | 4 | SubQ 2, equal 2 | SubQ 3, equal 1 |

In the three files the baseline won among rows as enrichment wrote them (F03,
F05, F08), the SubQ row has no cross references. The baseline also won F14,
where the SubQ row was rewritten and still names no other file. Where both rows
were rewritten, the SubQ row won by slight margins or the two were equal.

How many rows a run has rewritten is not a property of the model. It is 20
times the number of deepening passes, and the passes depend on a few rows
under the threshold (doc 13, open items). Four captures show the range:

| Run | Deepening passes | Rows rewritten |
| :--- | ---: | ---: |
| Baseline rerun of doc 12, same 108 files | 5 | 100 |
| Baseline on the frozen copy | 1 | 20 |
| SubQ run 6 | 1 | 20 |
| SubQ run on the frozen copy | 3 | 60 |

By this reading the baseline rerun, with 100 rows rewritten, would be judged
ahead of both runs of the frozen pair. That pair has not been judged.

## Errors the reviewers recorded

| Wrong statements of those checked | Reviewer 1 | Reviewer 2 |
| :--- | ---: | ---: |
| Baseline, all 22 items | 36 of 365 (9.9%) | 22 of 263 (8.4%) |
| SubQ run, all 22 items | 26 of 483 (5.4%) | 15 of 367 (4.1%) |
| Baseline, the 20 file rows | 25 of 244 | 16 of 201 |
| SubQ run, the 20 file rows | 17 of 373 | 10 of 311 |
| Of those in file rows, a wrong relation label: baseline, SubQ | 10, 2 | 7, 2 |
| Other errors in file rows: baseline, SubQ | 15, 15 | 9, 8 |

The relation-label count comes from a text match over the recorded statements
and is approximate. With relation labels set aside, the two runs have the same
number of wrong statements in the file rows, and the SubQ run has more
statements because more of its rows were rewritten.

The findings that decided items, each checked again against the files:

* A01, SubQ run. "`public/receipt-checks.js` also has a high-severity
  ellipsis-regex bug", repeated in a recommendation, the module table and a
  next step. Line 72 of the file is `const ELLIPSIS = /\.\.\.|…/;` and lines
  117 to 119 say why it warns and does not refuse. The cause is in the defects
  section below.
* A01, SubQ run. "`components.json` and the workbench show 17" components. The
  file lists 21.
* A01, both runs. Both report 0% test coverage for modules that have test
  suites (`tests/test_receipt_checks.mjs`, `tests/test_signal_desk.mjs`).
* F15, baseline. The fixture `hard-cases.region.json` is said to be used by
  `tests/test_district_evidence.mjs`, which never loads it. The three suites
  that do are not named.
* F09, baseline. `components.json` is called "Component registry data rendered
  by the workbench". `style-guide.js` never reads that file.
* F02, baseline. The row calls `docs/DEVELOPERS.md` "consistent with the
  repository". Line 88 of that document says eleven suites and line 204 says
  13, and `tests/run_all.mjs` names 13. The SubQ row, a rewritten one, reports
  the mismatch.
* F04, both runs. Both say `public/hub.js` and `public/drafts.js` use
  `campaign.js`. Neither imports it. Both rows repeat the header comment of
  `campaign.js`, which is out of date.
* C01. Every anchor on both sides exists (63 and 60) and every rule is real.
  Reviewer 1 found five anchors on the baseline's side that are not where the
  rule lives and three on the SubQ side.

Fourteen of the reviewers' findings, from both reviewers and against both
runs, were checked again against the files after scoring. All fourteen hold.

## Defects the review turned up

### A streamed answer is decoded as Latin-1

`src/prep/core/llm_client.py:1894` reads an OpenAI-compatible stream with
`resp.iter_lines(decode_unicode=True)`. The HTTP library decodes a
`text/event-stream` response that names no character set as ISO-8859-1, so
each byte of a multi-byte character becomes its own character: a dash arrives
as `â` and two control characters, a section sign as `Â§`. The decode was
reproduced with a response object carrying that header. That the SubQ service
sends no character set was not read from a live response. It is what the saved
output shows:

| File in the capture | Baseline, garbled | SubQ run, garbled | SubQ run, intact |
| :--- | ---: | ---: | ---: |
| `trace_epistemic.jsonl` | 0 | 87 | 0 |
| `trace_modules.jsonl` | 0 | 128 | 0 |
| `trace_group_reasoning.jsonl` | 0 | 12 | 0 |
| `audit/findings.json` | 0 | 44 | 6 |
| `audit/TECH_DEBT_REPORT.md` | 0 | 88 | 0 |
| `audit/GAP_ANALYSIS.md` | 0 | 467 | 0 |
| `audit/ARCHITECTURE_ANALYSIS.md` | 0 | 35 | 0 |
| `audit/AUDIT_SUMMARY.md` | 0 | 8 | 0 |

A garbled sequence is one that turns back into a single character when its
characters are read as bytes. "Intact" counts the non-ASCII characters that
are left. SubQ run 6 has the same pattern and the baseline rerun has no garbled
sequence. The Ollama path reads a JSON body and is not affected. The LM Studio path reads
`resp.text` of an event stream (`llm_client.py:2440`), which uses the same
default; no LM Studio run has been captured. The tests did not catch it because
their stream stand-ins hand the client text, not bytes.

Commit `0c75e0c1` fixes both paths. Writing its test showed a second effect of the
same line: text could be lost, not only garbled. The stream was split into lines
after decoding, and Python's text splitter also breaks at U+0085, U+2028 and
U+2029. A check mark is the bytes `E2 9C 85`, so read as Latin-1 it contains
U+0085. Its chunk was cut in two, neither half parsed, and the client skipped
both without a log line. U+2028 did the same even when the header named UTF-8.
The body is split as bytes and each line is decoded as UTF-8, so the fix does not
depend on what the header says.

A lost chunk leaves no trace in a capture. It is unlikely in these runs: the rows,
modules and group reasoning of the baseline captures contain none of the characters that
cause it, and the source has one, a star, in four files. The captures judged here keep
their garbled text, and no run has been made with the fix.

### The input sanitizer changes source text

Every prompt passes through `sanitize_llm_input`
(`src/prep/core/llm_client.py:1406`), which applies Unicode NFKC normalization
(`src/prep/core/content_sanitizer.py:182`) as a defence against look-alike
characters. NFKC turns the single ellipsis character into three periods. The
line in `public/receipt-checks.js` reaches the model as
`const ELLIPSIS = /\.\.\.|.../;`, where the second alternative matches any
three characters.

Both runs then reported a defect that is not in the file. The baseline's row
calls the second alternative redundant, with low severity, and its group
reasoning calls it "a concrete correctness bug". The SubQ row says the pattern
"matches any three characters, so hasEllipsisSplice returns true for almost
all text", with high severity. That is a correct reading of the text the model
was given. The finding then travelled into the SubQ run's module summary,
atlas and audit reports. NFKC also rewrites ligatures, superscripts, fractions
and full-width characters, in code and in prose.

Commit `6dc3be6e` removes the folding from prompts. Visible characters go out as
written, and invisible ones are stripped as before. The folding had been the whole
of the look-alike defence, and nothing examined or logged its result, so it turned
disguised text into plain text for the model. In its place the sanitizer logs a
security event for three or more words in a row in full-width or mathematical
letters, and for a known injection phrase that is readable only after folding. It
flags none of 19,691 text files in three local projects. Letters of other scripts,
such as Cyrillic, are not covered, and the folding did not cover them either. The
redaction patterns an administrator can set still match through full-width letters.

Answers already stored are not redone. The live Labor Ethics index still lists the
redundant pattern as a low-severity finding. A later run sends different text for the
18 Labor Ethics files that NFKC changed, so its rows for them are not comparable
with the captures made before this commit.

### The single-file prompt has no label for a test or an import

The enrichment prompt offers four relation labels,
`documented_by|configured_by|built_by|references`
(`src/prep/core/epistemic_enrichment.py:128` and `:179`). All 456 cross
references in the baseline carry one of the four. 52 are `documented_by`, and
18 of those join a test and the module it tests. The reviewers marked these as
wrong. The SubQ run used a label outside the list for 82 of its 599 cross
references (`validates`, `imports`, `tests`, `consumed_by`, `tested_by`), and
the reviewers marked those as right.

The 18 go both ways. Ten are a test's row pointing at what it tests ("The
module under test"), five are a module's row pointing at its test, two are a
data file's row pointing at the test that loads it, and one is a module's row
pointing at a test fixture. So a label for one direction alone would not cover
them.

Commit `d29af7b9` adds `imports`, `tests` and `tested_by` to both prompts for
code rows, the single-file one and the batched one, ahead of the four earlier
labels, with `references` last. Each prompt says that a label reads from the
file being analysed to the target, so a test takes `tests` and its module takes
`tested_by`. Both prompts take the list from one constant in
`src/prep/core/batch_prompts.py`, and deepening rewrites rows through the same
two prompts. Nothing downstream limits the label: the answer schema leaves it a
free string and a stored row keeps the label as written, so the SubQ run's
other labels were kept as they were.

The prompts for doc rows offered the same four labels, and from a document's
side three of them read backwards. Across the eleven saved captures, the
doc rows carry 88 distinct links labelled something other than `references`.
Apart from four that say `referenced`, a variant of `references`, none fits its
label: a guide "documented by" the code it describes, SECURITY.md "configured
by" the config it explains, a README "built by" the test runner it names. The
nearest to a fit, DESIGN.md "built by" `scripts/sync_design_tokens.mjs`, is
wrong too: that script writes only the two stylesheets and checks DESIGN.md
against the tokens.

Commit `cd0e6701` gives both prompts for doc rows their own labels: `documents`
(the document describes the target), `built_by` (the target generates the
document) and `references`, again from one constant in
`src/prep/core/batch_prompts.py`, and says they read from the document to the
target. The single-file doc prompt had no guidance on cross references before.
The prompts for the reference corpus and for system configuration keep their own
labels. No run has used the added labels.

### A batched answer can leave fields out of every row

Added 2026-12-17. The 19 SubQ rows with no cross references come from two
requests of the run, and every row of those two answers lacks them. A row
carries the time its batch was saved, which tells the requests apart. The
counts are of rows that deepening did not rewrite afterwards.

| Request of the frozen SubQ run | Rows left | With `cross_references` | With `design_patterns` | With `decision_chains` | With `doc_status` |
| :--- | ---: | ---: | ---: | ---: | ---: |
| 33 code files, answered with one row | 1 | 1 | 1 | | |
| The other 32 code files, asked again | 12 | 0 | 0 | | |
| 50 code files | 21 | 21 | 21 | | |
| 3 code files | 3 | 3 | 3 | | |
| 5 code files | 4 | 4 | 4 | | |
| 17 documents | 7 | 0 | | 0 | 0 |

The same rows have a summary, tags, a layer, a subsystem and a staleness risk,
and most have tech debt. `doc_status` is a single word that the prompt asks to
be kept from the first pass, so its absence from all seven is a key left out,
not an empty list. The two answers are also short: 220 answer tokens a file
for the 32 and 248 a document for the 17, against 378 a file for the 50.

The prompt is not what differs. A replay of run 4's request for the same 17
documents, with the prompt of that day, came back with 17 of 17 rows carrying
cross references and decision chains, at 619 answer tokens a document
(`probes/doc_batch_replay/answer_a_1.txt`). The ten other captures have 448
rows as enrichment wrote them. One has no cross reference, a document row of
run 6. 7 of the 376 code rows have no design patterns, and all 72 document rows
have decision chains and a `doc_status`.

What allowed it is the answer schema. `get_structured_schema` in
`src/prep/core/batch_prompts.py` required six fields of an entry (`id`, `file`,
`extended_summary`, `domain_tags`, `architecture_layer`,
`epistemic_confidence`) and left the rest optional, and the request is sent
with that schema. `EpistemicEntry.to_dict` writes no key for an empty field, so
a row saved from such an answer looks like any other, and nothing counted them.
Why the model writes a short answer for one request and a full one for the
next is not known.

Two changes, neither run live:

* Both schemas require every field their prompt asks for
  (`EPISTEMIC_CODE_REQUIRED_FIELDS`, `EPISTEMIC_DOC_REQUIRED_FIELDS`). Whether
  the SubQ service holds an answer to the schema has not been tested.
* `_rows_with_cross_references` in `src/prep/core/epistemic_enrichment.py`
  looks at each batched answer. When it has rows for 8 files or more and fewer
  than a quarter of them carry a cross reference, the files without are asked
  for once more, and a row from that answer replaces the earlier one only if it
  has a cross reference. No file loses its row, and a request that fails leaves
  the rows as they were. In this run it would have sent two more requests, of
  about 230,000 and 200,000 input tokens. Batches of the profiles that send
  fewer than 8 files are not checked.

Commit `a7607336` had reworded the cross reference guidance of both batched
prompts for this. That wording stays, but the replay shows the earlier wording
gets full answers too.

`tests/test_p155o_batch_cross_references.py` covers both, including the run's
own sequence of one row, then 32 rows with none, then a third request.

### Not established

* Why both audit summaries report 0% test coverage for tested modules. The
  tests in this project load their modules through a computed path
  (`await import(pathToFileURL(join(ROOT, 'public', 'campaign.js')).href)`),
  which a parser that reads import statements would not follow. This was not
  traced.
* Why the SubQ model answers one batched request with short entries that leave
  fields out and the next with full ones. Which requests did is in the section
  above.

## Limits of this judgment

* Blinding was partial. Garbled characters appear only on the SubQ side, in
  three items by the reviewers' notes (F01, F02, A01), and both reviewers saw
  that the pattern might follow one configuration. Reviewer 1 also noted a
  `staleness_risk` written as a sentence on one side of F06, F19 and F20. Both
  recorded these as tells and say they did not use them.
* The longer side was preferred in 16 of the 20 items reviewer 1 decided and
  in 16 of the 21 reviewer 2 decided. Their reasons cite content, and this
  sheet cannot separate a preference for content from one for length.
* The sample is 20 of 108 files. Only 8 of the 20 compare rows from the same
  stage. The concepts and the audit summary are one item each.
* One run of each model was judged. No pair of runs of the same model has been
  judged, so how often a reviewer prefers one baseline run to another is not
  known.
* Both reviewers are Claude models. No person has read the sheet.
* Neither reviewer read all 2,745 lines of `scripts/sync_campaigns.mjs` (F11).
  Both report which parts they read in full.
* The audit summaries' counts and scores come from the pipeline's own analysis
  and could not be checked against the files.

## What this changes in doc 13

Doc 13 says the comparison tool's measures cannot rank the two models and that
the blind sheet might. The sheet ranks the two runs, and the ranking is mostly
the difference in deepening passes. The statement that neither run lost a row
or a module stands. Two additions to doc 13's open items: the SubQ run's
output has garbled characters throughout, and both runs carry a false finding
about `public/receipt-checks.js`.

A comparison of the two models' writing needs rows from the same stage on both
sides: either a sheet drawn only from files that both runs rewrote or that
neither did, or two runs with the same number of deepening passes.

## Where the files are

Under `tests/eval/results/p155_subq_benchmark/`, which is git-ignored and
exists on this machine only:

* `LaborEthicsFrozen_subq-large_2026-12-16/blind_judgment/`: the prompt, the
  two sheets as the reviewers read them, the two verdict files with every
  recorded statement and its evidence, and `scores.json`.
* `probes/build_blind_judging_folders.py`: builds the two sealed folders from
  the frozen tar and a capture. Run again, it reproduces the reviewers' sheets
  and file lists byte for byte.
* `probes/score_blind_verdicts.py`: scores verdict files against the key.
