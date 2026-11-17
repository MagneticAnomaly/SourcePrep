# Method

Phase 154 · explanation · 2026-11-17 · [index](README.md)

This review had one brief: study `ruvnet/open-claude-code` (OCC) from end to end, from how it manages models to its architecture, and find anything SourcePrep can use, whether that is code to lift, patterns to copy or gaps to close in its own MCP server. This document records how the review was run, which sources it trusted and why, how its claims were checked, and what it did not cover.

## Subjects

| Subject | Location | Version reviewed |
|---|---|---|
| open-claude-code | `/Volumes/Thunderbolt/AI/OSS/open-claude-code` | commit `af6386bf` (2026-11-17, "record verified upstream 2.1.326"), package version 2.1.4, nightly tag `v2.1.4-nightly.20261117.241` |
| SourcePrep | this repository | commit `24e7bac9` on branch `claude/pensive-mahavira-cf2a5d`; the doc commits since then change no code |
| Claude Code (the real client) | official docs and the public `CHANGELOG.md` | changelog read up to 2.1.326 |
| SourcePrep's own traffic | `~/.local/share/sourceprep/audit_log.db`, launchagent logs; in wave 3, also the stdio proxy log `.sourceprep/logs/mcp-stdio.log` in the main checkout and the Desktop app's log for its `prep` entry, `~/Library/Logs/Claude/mcp-server-prep.log` | rows up to 2026-11-17 |

OCC tracks upstream Claude Code nightly, so its code will have moved by the time anyone reads this. Line numbers in every Phase 154 doc refer to the commits above, with one exception: the ledger's verifiers that ran in isolated worktrees read SourcePrep at `5864bc6e` (see wave 2).

## Why the sources were ranked

OCC looked at first like the obvious primary source, but it is a reimplementation, so it is a claim about Claude Code rather than Claude Code itself. The review ranked its sources by how directly each one shows what the real client does:

1. The official Claude Code documentation and changelog, which are the contract Anthropic publishes for server authors. Two independent readers went through them, in wave 1 and again in wave 2.
2. SourcePrep's own telemetry, which shows which clients actually reach SourcePrep and in what proportion. Since 2026-09-06 the audit log has recorded the `clientInfo.name` of every MCP session that called a tool; the 1,088 `mcp_tool_call` rows written from 2026-07-20 to 2026-09-06 carry no client name. The log was opened read-only.
3. The decompiled Claude Code 0.2.9 bundle in OCC's `archive/` (around February 2025), which is real client code, but old and proprietary. It was used to understand early client behaviour and nothing from it was quoted or ported; see [02_PROVENANCE.md](02_PROVENANCE.md).
4. OCC's `v2/src` (about 10,000 lines of `.mjs`), its ADRs, tests, release scripts and plugin manifest, useful as a map of how a Claude-Code-shaped agent fits together and as a sample of a less careful MCP client. Where OCC and the docs disagree, the docs win.

## Wave 1: readers

Workflow run `wf_7be955cc-248`. Eleven read-only agents, each with one area and a fixed output schema:

| Reader | Scope | Feeds |
|---|---|---|
| `core-loop` | OCC agent loop, context management and session state | [04](04_OCC_ARCHITECTURE_CORE.md) |
| `models-cost` | OCC model management, providers, routing, cost, rate limiting, configuration | [04](04_OCC_ARCHITECTURE_CORE.md) |
| `mcp-client` | How a Claude-Code-style client consumes MCP servers (flagged as the most important area) | [04](04_OCC_ARCHITECTURE_CORE.md), [03](03_CLIENT_CONTRACT.md) |
| `extensibility-security` | OCC hooks, skills, plugins, subagents and teams, permissions | [05](05_OCC_ARCHITECTURE_PLATFORM.md) |
| `archive-decompiled` | Real client behaviour mined from the 0.2.9 bundle, labelled with that era | [05](05_OCC_ARCHITECTURE_PLATFORM.md) |
| `release-provenance` | OCC's upstream-tracking release pipeline, repo metadata, provenance and licensing | [05](05_OCC_ARCHITECTURE_PLATFORM.md), [02](02_PROVENANCE.md) |
| `index-dogfood` | How well SourcePrep had indexed OCC, against ground truth counted with grep | [11](11_DOGFOOD_FINDINGS.md) |
| `sp-mcp-surface` | SourcePrep's MCP server measured against what a modern MCP client can use | [06](06_SOURCEPREP_BASELINE.md) |
| `sp-distribution` | Everything that puts SourcePrep in front of an agent: config, rules files, skills, installers | [06](06_SOURCEPREP_BASELINE.md) |
| `sp-llm` | SourcePrep's LLM client, scheduler, retries, budgets and swarms | [06](06_SOURCEPREP_BASELINE.md) |
| `claude-code-facts` | A fact sheet from official docs only, with source URL and minimum version per fact and a separate unverified list | [03](03_CLIENT_CONTRACT.md) |

The OCC readers returned, for each area, a list of mechanisms (how each works, file evidence, fidelity to real Claude Code, quality), SourcePrep opportunities (idea, where it applies, kind, OCC evidence, estimated value, caveats), portable code with a provenance note, open questions and dogfood notes. The SourcePrep readers returned capabilities with status and evidence, weaknesses with severity, and extension points. The fact-sheet reader ran as the `claude-code-guide` agent type, so it read live documentation rather than answering from memory.

The run stopped part-way through when the Fable model's usage limit was reached: nine of the eleven readers failed. The session switched to Opus 5.5 and resumed the same run; the two finished readers replayed from cache and the nine others ran again from the start. No reader output was assembled from a partial run.

## Wave 2: refute-by-default verification

Workflow run `wf_382effa5-567`. The first-wave output held well over a hundred candidate claims, some of them contradicting each other. Nine verifiers each took one cluster of claims and tried to prove them wrong, with primary evidence they read themselves:

| Cluster | Claims | What it checked |
|---|---|---|
| `mcp-protocol` | P1-P8 | stdio loop, roots, transports, retries, error model |
| `mcp-output` | O1-O8 | budgets, instructions, annotations, result front-matter, schema drift, prompts, citations |
| `distribution` | D1-D8 | Claude Code config shape, the generated skill, CLAUDE.md/AGENTS.md writes, worktrees, the paperclip skill path, plugins and hooks, A2A, launchagent `KeepAlive` |
| `llm` | L1-L9 | the swarm `NameError`, 429 retries, Anthropic auth, swarm `num_predict`, dead budgets, prompt caching, batch-profile regexes, Ollama Cloud tiers, swarm timeouts |
| `indexing` | I1-I8 | `.mjs`/`.cjs` detection, the `empty_scope` post-flight build, relative TS/JS specifiers, markdown link resolution, the `**/.*` exclude, freshness, doc edges in impact, the `.tsx` grammar |
| `daemon-security` | S1-S5 | Host validation, secret-bearing files, plaintext keys and the Gemini query key, the pre-edit hook's daemon URL, prompt-injection fencing at serve time |
| `client-contract` | A1-A24, B1-B5 | A: every docs fact, re-read from official docs. B: client identities and behaviour from the audit log |
| `occ-portability` | PROV, X1-X17, TESTS | provenance markers, licence and quality per port candidate, OCC's test-count claim |
| `completeness` | N1-N12 | a critic's sweep for opportunities the first pass missed |

Each verifier worked under the same rules:

- Default to `refuted` or `unverifiable` when the evidence cannot be found, and never upgrade a claim because it sounds plausible.
- Git is read-only, with no stash in any form, because the stash stack is shared with the main checkout and other sessions.
- Do not import or execute SourcePrep code.
- Quote at most three lines of the proprietary bundle.
- Give file:line evidence for every verdict.

The six SourcePrep clusters, plus the completeness critic, ran in isolated git worktrees created at `5864bc6e`, which was origin/main, two commits before the reviewed `24e7bac9`. The llm, indexing, daemon-security and completeness verifiers record that commit in the ledger, although the ledger's generated header names `24e7bac9`. In code, the two commits differ only in `src/prep/api/routers/pipeline.py`, `src/prep/services/pipeline/orchestrator.py`, `recovery.py` and `state_machine.py`, and in two test files, so a ledger line number in one of those four files can differ at `24e7bac9`: the `_trigger_code_index_build` call in `orchestrator.py`, for example, is at `:3309` in the first and `:3308` in the second. The other documents give line numbers at `24e7bac9`. The client-contract verifier ran as `claude-code-guide`.

Some of the most important findings were not on any claim list. The indexing verifier, chasing why `prep_impact` under-counted importers, found the Python import-parser defect (H1, ledger: indexing/new-1). The mcp-protocol verifier found that the daemon does not validate the Host header (part of C3, ledger: mcp-protocol/new-1). The client-contract verifier, reading the audit log, found that `local-agent-mode-prep`, the client name on most of the named tool calls, is not recognised (M1, ledger: client-contract/new-1). The verifier identified that name with the Desktop Code tab from a project memory note; the review's own Code-tab calls, audited under the same name, later corroborated it ([03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md), CC-61 and CC-63). Which connection supplied the compact instructions those sessions saw is still open (Q25).

Severity followed a fixed scale:

| Severity | Meaning |
|---|---|
| critical | A live bug causing silent feature or data loss now, or a real security exposure |
| high | Blocks or seriously degrades a core feature for Claude Code users |
| medium | Real but bounded |
| low | Cosmetic or an edge case |

Effort used S (under a day), M (one to three days) and L (more).

### Results

106 verdicts: 75 confirmed, 25 partially confirmed, 1 refuted, 5 unverifiable. The verifiers also raised 28 new findings that the readers had missed. Every verdict, its corrected statement and its evidence is in [13_VERIFICATION_LEDGER.md](13_VERIFICATION_LEDGER.md), generated mechanically from the verifier output so that nothing was paraphrased on the way.

The partial verdicts mattered as much as the confirmations. Four corrections changed the conclusions in [SUMMARY.md](SUMMARY.md):

- The 50,000-character persist threshold is real, but the largest `prep` result in telemetry is 12,654 characters, so the oversize risk is theoretical and was downgraded to low (ledger: mcp-output/O1).
- Dot-env files are already excluded by the `**/.*` default; the real secret exposure is committed config without a leading dot (ledger: daemon-security/S2).
- Ollama Cloud's tier being authoritative is deliberate, because Ollama sends no rate headers (ollama#15663), so it should be recorded as a concept rather than fixed (ledger: llm/L8).
- A first-wave claim that `PostCompact` hooks can inject context was refuted: `PostCompact` has no decision control and documents no `additionalContext` (ledger: client-contract/A9). Context is re-added after compaction by a `SessionStart` hook matching the `compact` source, which the context-window docs say runs after compaction ([12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md), Q17).

### Hand checks

The four most severe findings, C1 (swarm `NameError`), C2 (`empty_scope` index wipe), C3 (daemon exposure) and H1 (Python import parser), were then re-read by hand in the main session against the code at `24e7bac9`, before anything was written about them.

## Synthesis and documentation

The main session wrote [SUMMARY.md](SUMMARY.md) from the verified output. It assigned the defect IDs (C, H, M and the Low list), the fix-first order (#1-#15) and the opportunity section numbers that every other Phase 154 doc reuses. Wave 3 added IDs of its own. [08_DEFECTS_MEDIUM_LOW.md](08_DEFECTS_MEDIUM_LOW.md) numbers the Low list L1-L22 in SUMMARY's order and proposes M27 and L23-L26 for verifier findings SUMMARY left without an ID; SUMMARY section 10 lists them as proposed. [09_OPPORTUNITIES.md](09_OPPORTUNITIES.md) splits SUMMARY's 5.3 and 5.4 into 5.3.1-5.3.7 and 5.4.1-5.4.6 and adds 5.6.1-5.6.36. Some documents also number their own entries: 03 its client facts (CC-01 to CC-63), 10 its work packages (WP0-WP8) and their tasks (such as 3A.1), 11 its index-dogfood findings (DF1-DF16) and graded probe queries (DQ1-DQ19), and 12 its questions (Q1-Q139, of which Q114-Q139 were added when the documents were reconciled).

This document set is a third pass, workflow run `wf_9321eb06-590`. Documents 02 through 12 were each drafted by one writer agent from its own slice of the raw wave-1 and wave-2 output. A second agent then checked each draft against the code, the OCC source and the raw data: it fixed wrong statements in place and added substantive items the draft had left out. The implementation plan was written only after the defect and opportunity documents existed, then checked the same way. The ledger was generated by script, not written by an agent, and this document and README.md were not part of the writer and checker pass. The set was then reconciled across documents in two rounds (workflow runs `wf_a137a59e-30e` and `wf_b2c6297d-e13`), and the main session applied the second critic's last fifteen fixes by hand. In each round a critic listed statements that disagreed between documents, and one editor per document, this one and README.md included, corrected its own file against the primary evidence and the facts the main session had settled. The ledger's entries were left as generated; only its hand-written Errata section was edited.

The raw agent output (wave-1 and wave-2 JSON, about 780 KB) lived in the session's scratchpad and is not committed. The ledger holds wave 2 verbatim; documents 02 through 12 carry everything of substance from wave 1.

## Dogfooding during the review

The review used SourcePrep's own MCP tools (`prep`, `prep_search`, `prep_impact`, `prep_projects`) throughout, on both repositories, and graded what came back. Five observations were saved with `prep_observe` under the `dogfood:` prefix at the end of the review (16:03 UTC), all on the SourcePrep project, so `tools/dogfood_report.py` picks them up. Four of the five need amending: `0b29a91f9247` and `adf028811227` point at SUMMARY.md's pre-rename path, `docs/CLAUDE_CODE_CLIENT_REVIEW_2026-11-17.md`; `10a214222bc7` blames the line drift on the worktree; and `5a9d139d39b8` blames search ranking for the docs-over-code results, which came from SourcePrep's own two-file `included_paths` scope. Two more were saved later the same day (19:10 UTC). `2601997d7f5e` records the context-mode `prep_search` timeouts on SourcePrep: 16 failures in the review window, a lone probe that timed out at 65 s, and an empty `-32603` error message. `b60d07cccd90` corrects `5a9d139d39b8`'s cause to that scope and records the `_result_is_empty` gap, which counts a `prep_impact` result of `Nodes: 1 | Edges: 0` as non-empty. The first five are still stored as saved. [11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md) corrects `10a214222bc7` and `5a9d139d39b8` and has the full record.

## Limits of this review

- The review was a static reading. Every finding comes from reading code, docs and logs, not from running a live Claude Code client against SourcePrep. Several plans depend on client behaviour that only a real-client harness can pin down (see [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md)). The biggest example is the Desktop path: Claude Code's docs say it answers `roots/list` with the session's working directories, but the Desktop Code tab reaches SourcePrep through mcp-remote. The Desktop app's log shows the Code-tab host declaring the roots capability through that bridge, and the bridge code read from the npx cache passes messages both ways, but no `roots/list` round trip from the daemon through the bridge has been run ([12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md), Q24).
- It studied one client, Claude Code (CLI and Desktop). Cursor, Windsurf, Antigravity and the other clients in the audit log were out of scope, except where they share a code path.
- The documentation changes. The contract in [03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md) is as of changelog 2.1.326. Both docs readers worked through a summarising fetch, which can miss the later sections of a long page. A fact marked unverified there was not found in what they read; that does not show the docs lack it, and at least one documented rule was missed this way. The `mcp.md` section "Mark tools that are safe to call twice", near the end of a 157 KB page, says Claude Code can repeat a call that was pending when a connection closed, once and on a new connection, for a tool marked `idempotentHint` or `readOnlyHint`, on HTTP servers and claude.ai connectors only. It therefore does not reach today's stdio wrapper or the mcp-remote Desktop path, and will apply once SourcePrep serves Streamable HTTP (5.1d) ([12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md), Q3). When the documents were checked and reconciled, the Claude Code pages they rely on were fetched again as raw Markdown on 2026-11-17 and searched in full; 12 marks the entries settled that way "raw docs".
- First-wave claims that did not go through wave 2 are labelled as unverified wherever they appear, unless a later document checked them against the source and says so. The `release.yml` problems the provenance reader reported are one example: they skipped wave 2 and were confirmed against the workflow file while the documents were written (Q109), and one effect, whether the reference to an undefined `needs.get-version` fails the run, is still unverified (Q69).
- The audit log covers only this machine's traffic, so the client proportions describe this developer's usage, not SourcePrep's user base.
- Symbol hits from `prep_search` on SourcePrep came back 18-29 lines off. The SourcePrep trace graph was built from the main checkout on 2026-11-01 at 15:31 UTC, and the offsets are the edits made since then: at `a060b6a4` (2026-10-29), the last commit before the build, the four symbols checked sit exactly at the indexed lines. The main checkout's `server.py` matches `24e7bac9`, so a session there sees the same offsets. What a worktree session cannot tell is which snapshot the index describes ([11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md), correction 3). Every line number in these docs was read from the files directly.
