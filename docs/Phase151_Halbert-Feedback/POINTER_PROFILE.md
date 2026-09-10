# Pointer profile — tracked agent files carry a pointer, nothing else

**Date:** 2026-09-10
**Trigger:** `FEEDBACK-MANAGED-BLOCK-SIZE-2026-09-10.md` (Halbert), §5
**Supersedes:** the tracked-file half of Phase 147
**Primary files:** `src/prep/core/rules_generator.py`, `src/prep/mcp/server.py`,
`src/prep/core/repo_profile.py`, `engine/crates/prep-walker/src/lib.rs`

---

## What changed

Phase 147 moved the *volatile* content (timestamp, stats, atlas, `project_id`,
focus areas, scopes) out of the tracked rules files into a gitignored
`.sourceprep/AGENT_CONTEXT.md`. It left the static tool reference inline, on
the reasoning that static instructions are "legitimately part of the project's
shared, git-tracked configuration."

Measured in the field, that remainder was 65 lines in `CLAUDE.md` and 94 in
`AGENTS.md` against 15 lines of the project's own rules — a vendor block
outweighing the project's constitution 4:1 in the file whose entire purpose is
to state project priority.

Phase 151 moves the static half out too. One gitignored `SOURCEPREP.md` at the
project root now carries **both** halves — the tool reference and the live
context — and the nine tracked files carry a read-instruction naming it.

| File | Managed block, before | After |
|---|---|---|
| `CLAUDE.md` | 58 + 77 inlined by the `@`-import | **13** |
| `AGENTS.md` | 86 | **13** |
| `.cursor/rules/prep.mdc` | 49 | **13** |

## Two decisions worth recording

**The `@`-import is gone, deliberately.** Phase 147 gave Claude Code and Gemini
a bare `@.sourceprep/AGENT_CONTEXT.md` line. Both clients resolve and inline
that file at session start, so the tracked file looked short while the same
text still landed in every session's context — file hygiene, not context
savings. A read-instruction is what actually makes it a pointer. It also
collapses `_pointer_block`'s import/read branch into one shape that works for
all nine writers instead of two.

**`SOURCEPREP.md` is gitignored, against the feedback's proposal.** Halbert
asked for a *tracked* file. Tracked means every template change and every index
run dirties a committed file — FM-1 (phantom WIP) shrinks but survives, which
is why §3 of the feedback then needed a `prep rules --check` command to
compensate. Gitignored removes the failure mode instead of managing it: the
only tracked artifact left is a 13-line block that changes roughly never, so no
`--check` command is needed. The cost — a fresh clone has no tool reference
until the daemon runs — is not a real cost, because without a daemon there are
no tools to reference. It also fixes a Phase 147 wart: `project_id` differs per
teammate and never belonged in a shared file.

## Things that had to move with it

1. **MCP atlas dedup** (`mcp/server.py`) read the atlas hash out of
   `.sourceprep/AGENT_CONTEXT.md`. It now reads `SOURCEPREP.md` first and falls
   back to the old path for trees not yet regenerated. The Phase 147 safety net
   (no hash → *include* the atlas in tool responses) is unchanged.
2. **Self-ingestion guard.** `SOURCEPREP.md` sits at the project root, where the
   walker would treat it as ordinary documentation — unlike `.sourceprep/`,
   which is excluded wholesale. Added to `PREP_OUTPUT_FILE_GLOBS`,
   `DEFAULT_EXCLUDE_FILE_NAMES`, and the Rust walker's mirrored list
   (`test_walker_parity` enforces that mirror and caught the omission).
   It also keeps the Phase 133b `SourcePrep structural codebase intelligence`
   sentinel in its first line for `docs_grounding`.
3. **Migration.** `detect_and_regenerate` self-heals both a pre-147 fat block
   and a 147 pointer block into the new shape, and `_write_reference_file`
   deletes the superseded `.sourceprep/AGENT_CONTEXT.md` — leaving it would
   strand agents still carrying the old `@`-import on a file nobody updates.
4. **Gitignore.** `_ensure_gitignore_entry` is now parameterised on the path it
   protects; a blanket `.sourceprep/` entry no longer counts as coverage.

## Tests

`tests/test_phase151_pointer_profile.py` (24 tests): pointer shape and size,
all nine writers, no volatile leakage, no `@`-import anywhere, the reference
file's two halves, gitignore mechanics, self-ingestion exclusion, the FM-1 kill
shot across both an atlas change and a focus-area change, migration from both
legacy shapes, idempotency, and the MCP hash reader against a *real* generated
file rather than a hand-rolled fixture.

`tests/test_phase147_rules_split.py` keeps what 147 established and 151 still
relies on (static builder determinism, section composition, the `_write` no-op
guard) and drops the assertions about the superseded file layout, which the 151
suite now covers.

## Not done here

Halbert's Finding B — the `universal` profile states "call `prep`" five times
and renders the tool table twice — is untouched. It is now confined to
`SOURCEPREP.md`, where verbosity costs much less, and deduplicating it is an
independent change that would muddy this one's golden-text tests.
