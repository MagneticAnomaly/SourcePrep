# First SubQ run on Labor Ethics: results and faults (2026-12-15)

Follows: `08_RUN_CAPTURE_AND_COMPARE_2026-12-15.md`.

This is the record of the first full pipeline run with the SubQ model
(`subq-savant-1.4`) in the Deep reasoning slot, compared with the baseline run on
the current models. The run finished, and the request path to SubQ works. Its
output cannot be used to judge the model's quality yet: three faults on our side
discarded or damaged most of what the model returned. Each is described below
with its evidence.

## What was run

Both runs are from-scratch rebuilds (`POST /pipeline/rebuild`) of Labor Ethics
(`/Volumes/Thunderbolt/AI/bad-abuse`, 99 file nodes). The baseline ran on the
daemon build before `46a10639` and the SubQ run on `46a10639`. That commit changes
only OpenAI-compatible and Anthropic requests, and every baseline call went to
the Ollama endpoint.

* Baseline: Deep reasoning on `deepseek-v4-pro:cloud`. Capture in
  `tests/eval/results/p155_subq_benchmark/LaborEthics_current-models_2026-12-15/`.
* SubQ run: Deep reasoning on `subq-savant-1.4`, endpoint concurrency 10. Capture
  in `tests/eval/results/p155_subq_benchmark/LaborEthics_savant-large_2026-12-15/`,
  with `comparison.md` and the blind sheet `blind_pairs.md`.

The other three slots were the same in both runs: Fast & parsing and the swarm
coordinator on `glm-5.3-flash:cloud`, code on `kimi-k2.7-code:cloud`. Deep
reasoning was set back to `deepseek-v4-pro:cloud` after the run and checked
against the saved slot file.

The results folder is git-ignored, so the captures exist only on this machine.

## Time, calls and cost

| Measure | Baseline | SubQ run |
|---|---|---|
| Wall time | 13.2 min | 36.7 min |
| Fast sync | 90.5 s | 92.4 s |
| Deep enrichment | 395.1 s | 1,265.5 s |
| Finalize | 303.9 s | 842.2 s |
| LLM calls recorded | 173 | 148 |
| Calls cut at an output cap, not recorded | 55 | 69 |
| Input tokens recorded | 9,174,886 | 8,903,221 |
| Largest single prompt | 573,421 tokens | 552,470 tokens |

Of the 148 recorded calls in the SubQ run, 102 went to the SubQ model: 7,928,825
input tokens, of which 4,430,208 were served from SubQ's prompt cache, and 195,397
output tokens, of which 105,107 were reasoning. The recorded cost is $0.49.

The recorded figures are low for both runs. A call whose stream is cut by the
output cap records no usage at all (see fault 2), so the deepening stage shows 25
calls for the baseline where 80 were sent, and 30 for the SubQ run where 99 were
sent. The 69 unrecorded SubQ calls carried about 1.4 million prompt tokens by a
4-characters-per-token estimate, which is roughly $0.15 to $0.20 more at SubQ's
prices. That estimate is not a measurement.

Per stage:

| Stage | Calls recorded | Seconds |
|---|---|---|
| enrichment | 7 → 5 | 144.4 → 581.8 |
| group_reasoning | 5 → 2 | 46.1 → 82.2 |
| clustering | 68 → 56 | 51.3 → 77.4 |
| deepening | 25 → 30 | 123.8 → 514.3 |
| atlas | 0 → 6 | no figure → 123.4 |
| concepts | 24 → 5 | 172.9 → 542.7 |
| audit | 4 → 4 | 127.4 → 175.9 |

The SubQ model was slower per call. The single-file enrichment calls are the
closest like-for-like sample: median 22.8 s (longest 31.9 s) over 80 calls on
deepseek, median 43.9 s (longest 132.8 s) over 99 calls on the SubQ model. The
three batched enrichment calls that ran alone produced 2,751, 6,445 and 18,522
output tokens in about 62, 153 and 193 seconds.

## What the run shows

* The request path works at size. The first enrichment call sent 470,806 input
  tokens in one request, and the four audit calls sent 552,000 tokens each.
  No request was rejected for its parameters.
* Prompt caching works. Three of the four audit calls read 552,192 of their
  552,400 input tokens from the cache, and the clustering fan-out read 46,336
  cached tokens on each call after the first.
* The endpoint returned one HTTP 429 with 10 requests in flight, during
  deepening at 21:15:24. The scheduler lowered the limit to 8 for 60 seconds and
  the call was retried once; no second 429 was logged. The log does not record
  which of SubQ's two 429 codes it was (`rate_limit_exceeded` or
  `model_rejected_request`), so it is not known whether 10 is too high for this
  organization. One thing to rule out: the client closed 69 streams early during
  that stage, and it is not known how long SubQ counts a closed stream as in
  flight.

## Output, side by side

| Measure | Baseline | SubQ run |
|---|---|---|
| Enrichment rows with a summary (of 99) | 94 | 32 |
| Enrichment cross references | 542 | 130 |
| Clusters built | 65 | 54 |
| Modules synthesized | 65 | 40 |
| Files covered by a module | 98 | 61 |
| Concept candidates generated | 17 | 0 |
| Concepts saved (active) | 14 (12) | 0 |
| Antibodies | 29 | stage skipped, no concepts |
| Audit report | 131,504 chars, 702 cited paths | 75,638 chars, 454 cited paths |
| Audit cited paths that resolve | 92.3% | 95.6% |
| Atlas | 642 chars | 3,192 chars |
| Knowledge documents | 357 | 295 |

The first six rows are the direct result of the faults below. They say nothing
about the model.

Three agreement figures in `comparison.md` compare stages that ran on the same
models in both runs: catalogue role agreement 0.924, catalogue related-files
overlap 0.70, inferred-edge overlap 0.248. They measure how much two runs differ
with nothing changed, and the inferred-edge figure shows that this is a lot.

## Fault 1: the concepts stage discarded every candidate

The concept generation prompt asks for a JSON array
(`src/prep/core/concept_synthesizer.py:1157`, "Output JSON ARRAY ONLY"), and
`parse_synthesis_response` (`concept_synthesizer.py:1283`) returns nothing for any
answer that is not a list. Both callers send `json_mode=True`
(`concept_generate_swarm.py:546`, `concept_synthesizer.py:1546`). On an
OpenAI-compatible endpoint that flag becomes
`response_format: {"type": "json_object"}` (`llm_client.py:1543`), which obliges
the model to answer with an object. The request therefore asks for an array in
the prompt and forbids one in the parameters.

All three generation workers got an object back, and the daemon logged
`synthesis response not a JSON array (got dict)` three times. The stage reported
`synth_concepts_emitted: 0` and still finished as `success`. The antibodies stage
then skipped itself with `no_concepts`.

The answers themselves were not logged (the daemon dumps answer bodies only on
the Ollama path), so the name of the key that wrapped the array is not known.

By the code, this affects every OpenAI-compatible endpoint that enforces
`json_object`, including the BYOK providers. On Ollama the same flag becomes
`format: json`, and deepseek returned arrays under it.

## Fault 2: enrichment answers cut at 3,000 characters were saved as empty rows

Three things combine.

The single-file enrichment call passes `max_chars=3000`
(`epistemic_enrichment.py:907`, `TASK_MAX_CHARS["epistemic"]` at
`llm_client.py:283`). A complete answer is longer than that: the deepseek answer
examined for this note is 4,071 characters.

The cap had a different effect on the two request paths. On the Ollama path the
answer came through whole: the one examined is complete at 4,071 characters
although the monitor fired on it, and only its token count was lost. The Ollama
branch's handling of the cap was not read for this note. On the OpenAI-compatible
path a cap makes the client stream the response (`llm_client.py:1566`) and stop
reading at the first piece past the cap, so the text really is cut. The baseline
logged the warning 55 times and still has 94 full rows. The SubQ run logged it 69
times and has 32.

A cut answer is then misread. `_parse_json_response` tries backward brace
matching (`llm_client.py:486`) before truncated-JSON repair (`llm_client.py:519`).
On a cut answer the last closing brace belongs to a nested object, so the parser
returns that object. Checked directly: the 4,071-character deepseek answer parses
to the full set of fields, and the same answer cut at 3,000, 2,500 or 2,000
characters parses to `{context, relationship, target}`, one cross-reference
entry. The enrichment code then builds a row from a dict that has none of its
fields and saves it with an empty summary and `architecture_layer: "unknown"`,
over the fuller row from the batched pass.

In the SubQ run, 30 of 30 answers that finished under the cap produced full rows,
and 2 of 69 cut answers did. The deepening stage re-enriched all 99 files this
way, so the final enrichment data holds 32 usable rows. Deep knowledge, concepts
seeding and audit all ran after that.

Clustering ran before deepening and read the batched rows, so the lower cluster
count (54 against 65) does not come from this fault.

## Fault 3: 14 of 54 module syntheses returned almost no text

The clustering fan-out logged `[Cluster/Swarm] Unparseable response` for 14
clusters (`cluster.py:1653`), each with a returned length of 0. The baseline
synthesized 65 of 65.

The usage figures show what came back. Thirteen of the 54 SubQ clustering calls
have 1 to 9 visible output tokens (output minus reasoning), and one has 36. The
other 40 have 180 to 394. The 14 near-empty calls reported 179 to 388 reasoning
tokens, about the size of a normal visible answer. The 40 normal calls reported a
median of 154.

The cause is not established. One reading is that the model wrote its answer
into the reasoning channel and closed the visible answer empty; the client keeps
only `delta.content` and discards `delta.reasoning`. These calls pass
`think=False`, which the client turns into the lowest effort the model accepts
(`low`). Neither the reasoning text nor the finish reason is logged, so this has
not been confirmed. It needs one of these calls replayed with the reasoning text
captured.

Separately, the swarm coordinator's plan for the 54 clusters did not parse
(`Coordinator returned unparseable JSON`) and the fan-out ran with default
assignments. The coordinator is on `glm-5.3-flash:cloud` in both runs, so this is
not a SubQ fault. It did not happen in the baseline.

## Things that qualify the comparison

* Almost every pipeline call site passes `think=False`. For the SubQ model, which
  always reasons, `_reasoning_effort_for` (`llm_client.py:118`) maps that to
  `low`. SubQ's own default is `high`. The run therefore measured the model at
  its lowest effort.
* The baseline's atlas is 642 characters and recorded no LLM calls. Why the
  baseline produced so little there was not looked into.
* The blind sheet (`blind_pairs.md`, 22 items) has not been judged. With faults
  1 to 3 in the data it would mostly be judging empty rows.

## What is needed before a second run

* Concepts: accept an object that wraps the array in `parse_synthesis_response`,
  or stop sending `json_object` where the prompt asks for an array. A stage that
  generates nothing from non-empty input should not report `success`.
* Enrichment: make the cap behave the same on both paths and set it above the
  length of a complete answer; try truncated-JSON repair on the outer object
  before returning a nested one; refuse to save a row built from a dict that has
  none of the row's fields.
* Clustering: replay one near-empty call with the reasoning text captured, then
  decide whether to read the answer from the reasoning channel when the visible
  answer is empty, or to raise the effort for these calls.
* Telemetry: record usage for a stream the client cuts, so cost and call counts
  are complete.
* Log the error code of a 429.

None of these is specific to SubQ. They apply to any OpenAI-compatible endpoint
in the Deep reasoning slot.

## State left behind

* Deep reasoning is back on `default_ollama` / `deepseek-v4-pro:cloud`.
* The Labor Ethics index on disk is the SubQ run's output, with 0 concepts and
  the thin enrichment rows. A rebuild on the current models restores it.
* Auto-run is still off for Labor Ethics and Applifier.
