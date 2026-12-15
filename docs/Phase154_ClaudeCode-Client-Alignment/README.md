# Phase 154: Claude Code client alignment

Phase 154 · reference (index) · 2026-11-17

This phase records a review of `ruvnet/open-claude-code` (OCC) and of Claude Code's real MCP client, made to find what SourcePrep's MCP server, distribution and LLM layer should take from them. It also records the SourcePrep defects the review verified along the way, and a plan to fix them. Status: research and planning complete. The first fixes landed on 2026-11-17 on this phase's branch (local only): C2, C3 layers 1 and 2, and H1; [07_DEFECTS_CRITICAL_HIGH.md](07_DEFECTS_CRITICAL_HIGH.md) "Status" says what each one leaves open, and the plan's task checkboxes in [10_IMPLEMENTATION_PLAN.md](10_IMPLEMENTATION_PLAN.md) are ticked for the tasks done. Every document here is internal: `docs/Phase*` is on the denylist in `tools/build_public_mirror.py`, and [07_DEFECTS_CRITICAL_HIGH.md](07_DEFECTS_CRITICAL_HIGH.md) describes an unfixed daemon exposure.

## Reading order

For the short version, read [SUMMARY.md](SUMMARY.md) (about 490 lines). It has the fix-first table, the defect IDs C1-C3, H1-H2 and M1-M26, and the opportunity sections. It was written first and later corrected in place from the numbered documents, each correction naming the document that holds the detail; where SUMMARY and a numbered document still disagree, the numbered document is the later reading. The numbered documents also add their own IDs, which SUMMARY section 10 lists, and the "Identifiers" section below says where each is defined.

For the full record:

| Doc | Type | What it holds |
|---|---|---|
| [SUMMARY.md](SUMMARY.md) | summary | The condensed review: findings, fix-first table, defect IDs, opportunity IDs |
| [01_METHOD.md](01_METHOD.md) | explanation | How the review was run: sources and their ranking, the three workflow waves, verification rules and results, limits |
| [02_PROVENANCE.md](02_PROVENANCE.md) | reference | What SourcePrep may take from OCC under Apache-2.0 with DCO, per candidate, and the guardrail that enforces it |
| [03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md) | reference | Claude Code's MCP client behaviour as a server author sees it, fact by fact (CC-01 to CC-63) with source and status, plus who actually connects to SourcePrep |
| [04_OCC_ARCHITECTURE_CORE.md](04_OCC_ARCHITECTURE_CORE.md) | explanation | OCC's agent loop, model and cost handling, and MCP client, with what each mechanism teaches SourcePrep |
| [05_OCC_ARCHITECTURE_PLATFORM.md](05_OCC_ARCHITECTURE_PLATFORM.md) | explanation | OCC's hooks, permissions, plugins and security checks; what the decompiled 0.2.9 client shows; OCC's release engineering |
| [06_SOURCEPREP_BASELINE.md](06_SOURCEPREP_BASELINE.md) | explanation | SourcePrep's MCP server, distribution surface and LLM layer as they stand at `24e7bac9`: the "before" picture |
| [07_DEFECTS_CRITICAL_HIGH.md](07_DEFECTS_CRITICAL_HIGH.md) | reference | Incident-style records for C1-C3 and H1-H2: mechanism, impact, reproduction, fix design, tests, acceptance |
| [08_DEFECTS_MEDIUM_LOW.md](08_DEFECTS_MEDIUM_LOW.md) | reference | Records for M1-M26, the low-severity list numbered L1-L22, and M27 and L23-L26, which 08 proposes for verifier findings that had no defect ID (SUMMARY section 10 lists them as proposed) |
| [09_OPPORTUNITIES.md](09_OPPORTUNITIES.md) | explanation | Design notes for every opportunity in SUMMARY (5.3 and 5.4 numbered 5.3.1-5.3.7 and 5.4.1-5.4.6) and for the further candidates 5.6.1-5.6.36: problem, what Claude Code provides, design sketch, dependencies, risks, value |
| [10_IMPLEMENTATION_PLAN.md](10_IMPLEMENTATION_PLAN.md) | how-to (plan) | Work packages WP0-WP8 with numbered task checklists, tests, acceptance criteria, sequencing and rollout |
| [11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md) | reference | What SourcePrep's own tools returned during the review: graded probe queries (DQ1-DQ19), index-dogfood findings DF1-DF16, and the saved `prep_observe` ids |
| [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md) | reference | Every question the review raised, Q1-Q139, with why it matters, what is known and how to answer it. Q114-Q138 were added while the register was checked; Q1, Q3, Q9, Q12, Q18, Q33, Q77-Q113 and Q139 are answered |
| [13_VERIFICATION_LEDGER.md](13_VERIFICATION_LEDGER.md) | reference | All 106 verifier verdicts and 28 new findings, generated from the raw verifier output, and a hand-written Errata section for the entries later found wrong |
| [14_HANDOFF_2026-12-09_supervisors-and-open-work.md](14_HANDOFF_2026-12-09_supervisors-and-open-work.md) | reference (handoff) | State on 2026-12-09: the :8400 supervisor fixes and the live agent, the side branches, decisions waiting on Eric, and the open defects and plan tasks |

## Identifiers

Each family of identifiers has one defining document. Other documents cite an identifier in that form and do not renumber it. SUMMARY.md assigned the first families; the later documents added the rest.

| Identifiers | Defined in | Meaning |
|---|---|---|
| C1-C3, H1-H2, M1-M26 | [SUMMARY.md](SUMMARY.md) sections 4.1-4.3 | Verified defects. Full records are in 07 (C, H) and 08 (M) |
| #1-#15 | SUMMARY.md, "Fix first" | Fix-first items |
| 5.1a-5.1i, 5.2a-5.2e, 5.5a-5.5e | SUMMARY.md section 5 | Opportunities. SUMMARY's 5.3 and 5.4 are unlettered lists |
| L1-L22 | [08](08_DEFECTS_MEDIUM_LOW.md), "Low defects" | SUMMARY section 4.4's unnumbered items, in SUMMARY's order: one ID per sub-bullet, or per bullet where a bullet has none |
| M27, L23-L26 | 08, "Verifier findings without a SUMMARY ID" | Defects proposed by 08 and listed as proposed in SUMMARY section 10. [10](10_IMPLEMENTATION_PLAN.md) schedules them. Whether M27 stays separate from C3 is Q132 in 12 |
| 5.3.1-5.3.7, 5.4.1-5.4.6 | [09](09_OPPORTUNITIES.md) | 09's numbering of SUMMARY's 5.3 and 5.4 lists |
| 5.6.1-5.6.36 | 09, section 5.6 | Opportunity candidates SUMMARY does not carry |
| CC-01 to CC-63 | [03](03_CLIENT_CONTRACT.md) | Claude Code client facts. Entries cite the first-wave docs fact sheet as "fact sheet item N" where it was a source |
| LO-, MO-, CO-N; ext-, arc-, rel-N | [04](04_OCC_ARCHITECTURE_CORE.md); [05](05_OCC_ARCHITECTURE_PLATFORM.md) | Lessons and opportunities from each part of OCC, numbered locally within each document |
| WP0-WP8; tasks such as 0.1, 3A.1 and 7B.2 | 10 | Work packages and their tasks. WP5's tasks 5.1-5.11 are not opportunity sections |
| DQ1-DQ19; DF1-DF16 | [11](11_DOGFOOD_FINDINGS.md) | Graded probe queries; index-dogfood findings |
| Q1-Q139 | [12](12_OPEN_QUESTIONS.md) | Q1-Q76 were open at the end of the review and Q77-Q113 were answered during it. Q114-Q138 were added while the register was checked, from open questions and decisions in 02-11. Q139 was answered while checking, and so were Q1, Q3, Q9, Q12, Q18 and Q33, which keep their places |
| `ledger: <cluster>/<id>` | [13](13_VERIFICATION_LEDGER.md) | Verifier verdicts and new findings, for example `ledger: indexing/new-1`. Where an entry has a row in 13's Errata section, the row is the one to use |

Always write the ledger cluster: `llm/L1` to `llm/L9` are verifier claims, not the low defects L1-L9. `L0` to `L3` next to "archeology" are archeology levels of detail (`src/prep/mcp/archeology_lod.py`), and the "L2 section" that `prep` appends is its module-scoped context (`_assemble_l2_context`); neither is a defect.

## Standing decisions

These follow from the review and apply to all work under this phase:

1. **Copy no code from OCC's `v2/src` or `archive/`.** OCC's own entry point (`v2/src/index.mjs:6`) declares a decompilation basis for the whole package, so a DCO sign-off cannot cover that code, including modules OCC wrote for itself such as the optimize router, store and cascade. Take behaviour from public Claude Code docs, or from a description of OCC's code, and reimplement it. See [02_PROVENANCE.md](02_PROVENANCE.md).
2. **Use the official docs and a real-client harness as the source of truth for client behaviour.** OCC is not one: its MCP client is partly stubbed, and its SSE transport cannot talk to SourcePrep.
3. **Ship Streamable HTTP only after the C3 daemon fix**, because it widens the daemon's HTTP surface.
4. **Re-inject context with `SessionStart` (matcher `startup|resume|clear|compact|fork`), not `PostCompact`**, because `PostCompact` cannot add context (ledger: client-contract/A9). The matcher names all five sources the hooks reference documents for `SessionStart` (`hooks.md`, matcher table): after `/clear` and in a forked session the model lacks SourcePrep's context just as it does after compaction. Omitting the matcher has the same effect. A matcher made only of letters and pipes is an exact list (Q89), so a source it leaves out never fires. `fork` is any new session forked from an existing one: `--fork-session` with `--resume` or `--continue`, the `/fork` background copy, `/branch`, or a conversation moved to the background (`hooks.md`, `SessionStart`).
5. **Record Ollama Cloud's authoritative tier as a concept, not a bug (L19).** The tier is deliberate, because Ollama sends no rate headers (ollama#15663).

Not yet decided: whether commits under this phase carry the DCO `Signed-off-by` trailer that `CONTRIBUTING.md:79` requires, or follow the maintainer's rule that a commit message holds only a subject line and a body. [10_IMPLEMENTATION_PLAN.md](10_IMPLEMENTATION_PLAN.md) follows the maintainer's rule until the maintainer decides ("Git policy") and lists the question under "Decisions the defect records raise". [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md) holds it as Q125, together with the drift of `CONTRIBUTING.md`'s copy of the certificate from DCO 1.1.

## Related phases

- Phase 136, dogfood fixes. SUMMARY's first draft and observation `5a9d139d39b8` filed this review's docs-over-code search results under Part 01 (file-role split for search ranking). [11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md) traces those results to SourcePrep's own two-file `included_paths` scope, as SUMMARY section 8 and the correcting observation `b60d07cccd90` now do, so the review is not new evidence for Part 01. Whether that scope was set on purpose is Q130 in [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md). Part 06 (staleness indicator) covers M23; its README is still a stub awaiting an implementation plan. Both are open in Phase 136's parts table. Part 01's spec is dated 2026-05-13, and the phase was planned on 2026-05-17.
- Phase 146, security audit. `PHASE1_AUTH_BOUNDARY.md` rated "daemon HTTP auth off by default" (its C-1) as a medium footgun. That was a single-reviewer, code-level pass whose refute panel was never run, and it did not trace the GET routes that return saved API keys. This review traces those routes and the exfiltration path through LLM endpoint repointing, which is why C3 is rated critical here. Five other Phase 146 items overlap with C3's fix and should close with it rather than separately ([07_DEFECTS_CRITICAL_HIGH.md](07_DEFECTS_CRITICAL_HIGH.md), "Prior work: Phase 146"):
  - C-3, the `is_safe_url` bypasses in the LLM proxy, is still "to verify" in Phase 146's Phase 3. C3's layer 6 fixes it.
  - C-5 and F1-NEW-1 concern the standalone MCP HTTP transport: it has no token (C-5), and its Origin check is a prefix match (F1-NEW-1, also logged as P2-SEC-3). Phase 146 rated both medium, conditional on the opt-in `--transport http`. F1-NEW-1 is L8 in [08_DEFECTS_MEDIUM_LOW.md](08_DEFECTS_MEDIUM_LOW.md), and C3's layer 2 replaces the prefix test with an exact origin list. [10_IMPLEMENTATION_PLAN.md](10_IMPLEMENTATION_PLAN.md) task 1.10 also has that transport check layer 7's token, which closes C-5.
  - P2-SEC-1, the license file written without mode 0600, is the same class of fix as C3's layer 4, whose private-file writes should cover `~/.sourceprep/license.json` too.
  - P2-SEC-2, `POST /license/dev-override` with no server-side gate, is only partly covered. C3's layers 1, 2 and 7 cover it, but it still needs its own fix: the dev-mode gate Phase 146 recommends (`PHASE1_AUTH_BOUNDARY.md`, C-2), which C3 does not add.
- Phase 142, OSS-First. It holds the Apache-2.0 + DCO licensing decision that rules out copying OCC code.
- Phase 153, swarm concurrency realism. It touches the same swarm code as C1 and M16. Check it before editing `swarm_orchestrator.py`.

## Workflow runs

| Run | Purpose |
|---|---|
| `wf_7be955cc-248` | Wave 1: eleven readers (OCC by subsystem, SourcePrep surfaces, index dogfood, official-docs fact sheet) |
| `wf_382effa5-567` | Wave 2: nine refute-by-default verifiers over 106 claims |
| `wf_9321eb06-590` | Wave 3: this document set, with one writer and one checker per document |
| `wf_a137a59e-30e` | Reconciliation round 1: seven finders and a docs agent proposed cross-document corrections, one editor per file verified and applied them, and a critic re-checked the set |
| `wf_b2c6297d-e13` | Reconciliation round 2: one editor per file applied the round-1 critic's remaining items and the facts the main session settled, then a final critic re-checked every topic and link |

Saved dogfood observations (SourcePrep project, `prep_observe`). The review saved the first five, and four of them need amending; none of the five has been edited. Two more were saved later on 2026-11-17: `2601997d7f5e` records the context-search timeouts, and `b60d07cccd90` corrects the cause given in `5a9d139d39b8` and records the `_result_is_empty` gap. Details are in the "Saved observations" section of [11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md).

| Id | Topic | Status |
|---|---|---|
| `0b29a91f9247` | `.mjs` files and `empty_scope` | Its write-up pointer names `docs/CLAUDE_CODE_CLIENT_REVIEW_2026-11-17.md`, which this phase renamed to SUMMARY.md |
| `750f8ce0ce28` | Python import parser and `prep_impact` | Stands as saved |
| `10a214222bc7` | Staleness | Blames the worktree for the SourcePrep line drift; the drift comes from edits made since the 2026-11-01 index build |
| `adf028811227` | `PROJECT_SELECTION_AMBIGUOUS`, unrecognised client name, tip race | Same stale write-up pointer as `0b29a91f9247` |
| `5a9d139d39b8` | Planning docs returned for SourcePrep code searches | Records the wrong cause and anchor: the planning-doc results come from SourcePrep's two-file `included_paths` scope, not from ranking in `index.py`, and `clientinfo ✗` is not a camelCase miss. `b60d07cccd90` records the scope cause; this observation is unchanged |
| `2601997d7f5e` | Context-mode `prep_search` timeouts on SourcePrep: 16 failures in the review window, a 65 s probe, an empty -32603 message | Stands as saved. Why the searches are slow is Q119 in [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md) |
| `b60d07cccd90` | Correction to `5a9d139d39b8` (the two-file `included_paths` scope), and `_result_is_empty` missing `prep_impact` results such as "Nodes: 1 \| Edges: 0" | Stands as saved |
