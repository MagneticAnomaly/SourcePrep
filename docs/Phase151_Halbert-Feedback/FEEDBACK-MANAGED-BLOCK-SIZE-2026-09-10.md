# FEEDBACK — The managed block outweighs the project's own rules

**From:** Halbert (project `aaa78a44-239a-40ab-b27d-1dfff69f1fe7`, mode `embedded`)
**Date:** 2026-09-10
**Channel:** Phase 151 Halbert-Feedback cycle
**Trigger:** Founder recalled that the CLAUDE.md / AGENTS.md injection was
supposed to be *pointer-only* — a few lines pointing at a SourcePrep-owned
file. On seeing 65- and 94-line blocks in Halbert's tracked agent files, the
working assumption was that something had reverted. It has not. What follows
is what is actually true, and the four things worth changing.

---

## §0 Verdict — nothing reverted

Phase 147 (`PROPOSAL_static-pointer-volatile-context-v2.md`) shipped exactly
as specified, and the volatile half works correctly in Halbert today:

- `.gitignore:146` ignores `.sourceprep/`; `git ls-files --error-unmatch
  .sourceprep/AGENT_CONTEXT.md` → not tracked. The volatile file is properly
  out of git.
- `CLAUDE.md` carries the bare `@.sourceprep/AGENT_CONTEXT.md` import line,
  unfenced, and Claude Code resolves it at session start.
- No timestamp, atlas text, node/edge counts or `project_id` appear in either
  tracked file. FM-2 (same-file-tail merge conflicts on every index run) is
  genuinely dead.

The gap is between the founder's memory and the proposal's actual scope. The
proposal (§1) explicitly classes the **static instructions** — "the tool
table, 'call `prep` first', auto-approve snippets" — as content that
*legitimately stays* in the tracked file. Only the volatile context was ever
routed to a pointer. There is no `SOURCEPREP.md` anywhere in CoDRAG (`grep -rn
"SOURCEPREP\.md"` → zero hits); that file is a memory of an intent, not a
regression.

So: the founder's instinct was right about the *destination*, wrong about the
history. Below is the case for finishing the trip.

---

## §1 Finding A — the block is 4–6× the project's own rules

Measured in Halbert's working tree today:

| File | Total lines | Prep-managed block | Halbert's own rules |
|---|---|---|---|
| `CLAUDE.md` | 81 | **65** (`target="claude"`) | 15 |
| `AGENTS.md` | 110 | **94** (`target="universal"`) | 15 |

An agent instruction file's scarce resource is attention, not disk. A vendor
block outweighing the project's own rules 4:1 in the file whose entire purpose
is to state project priority inverts that priority. In Halbert's case the
project rules that lose the contest are the commit-attribution ban and the
dependency contract — the two rules most often violated by a fresh session.

This is not an argument that the instructions are wrong. They are good
instructions. It is an argument that they belong in a file SourcePrep owns.

## §2 Finding B — `universal` self-duplicates, and is the wrong default for AGENTS.md

`_write_agents_md` hardcodes `_build_slim_managed("universal")`
(`rules_generator.py:1267`); the profile's own docstring calls it
*"verbose, for AGENTS.md (default, backward-compat)"* (`:566`).

The verbose profile states the same instruction five times. In Halbert's
generated `AGENTS.md`:

- `:30` — "Call `prep` before modifying code you don't fully understand."
- `:58` — "Call `prep` (no arguments) when about to read or edit code you don't fully understand…"
- `:81` — "For long tasks (5+ tool calls), call `prep` again…"
- `:84` — "You can call `prep` and `prep_search` in parallel on your first prompt…"
- `:93` — "**Remember: The word 'prep' anywhere in user input is a tool invocation signal.**"

It also renders the six-row tool table *and then* a prose restatement of the
same six tools. `target="claude"` says the same thing once and is 29 lines
shorter — the compact profile is simply better, and it is the one two of eight
writers use.

Two things make this worth fixing rather than tolerating:

1. **"Backward-compat" no longer describes AGENTS.md.** The function's own
   docstring calls it "the universal standard read by 22+ tools… stewarded by
   the Agentic AI Foundation under the Linux Foundation." That is the primary
   surface now, not a legacy one. It should get the best profile, not the
   oldest one.
2. **`universal` is the majority output path** — 6 of the 8 writers use it
   (`:1073` windsurf, `:1267` agents, `:1308` generic, `:1339` copilot,
   `:1379` cline, `:1431` roo). Whatever verbosity it carries is what most
   projects see in most of their files.

Repetition also has a cost beyond length: an instruction restated five times
in escalating tone ("**ALWAYS**", "**Remember:**", "no permission needed")
reads as a vendor asserting priority over the project, which is the opposite
of the trust posture that gets the tool called.

## §3 Finding C — FM-1 (phantom WIP) recurs on template change

Phase 147's success criterion was that tracked files be *"byte-identical
across regenerations until the product template itself changes."* The escape
clause is doing real work. Halbert's tree right now:

```
 M AGENTS.md    | 14 +++++++++++---
 M CLAUDE.md    | 13 ++++++++++---
```

Both diffs are pure template drift — the `prep` row reworded, "ALWAYS call
`prep` at the START of every task" softened to "when about to read or edit
code you don't fully understand", and a new "Reporting unhelpful results"
section added. No human touched these files.

That is FM-1 verbatim, as the proposal describes it: *"An agent session
starts, reads `git status`, sees `M CLAUDE.md`, `M AGENTS.md`, and concludes a
different session left uncommitted work."* It happened in this very session —
the working assumption on first read was "another concurrent session is
mid-edit here." Phase 147 reduced the *frequency* (index cadence → upgrade
cadence) but did not remove the failure mode, and a rare surprise is arguably
worse than a frequent one because no habit forms around it.

**Suggested fix, independent of §5:** stamp the template with a version, and
make the rewrite a deliberate act rather than a background one. `prep rules
--check` → "managed block is 2 template versions behind; run `prep rules
--update`" exits non-zero for CI; the daemon never silently dirties a tracked
file. The volatile file keeps being written automatically — it's gitignored,
so nobody cares.

## §4 Finding D — no per-project knob

There is no way for a project to choose a profile or opt out:

- `_write_agents_md` takes no `target` parameter — the profile is hardcoded.
- `grep -rniE "rules_(enabled|disabled)|no_rules|skip_rules|managed_rules|agent_files" src/prep` → zero hits.
- Halbert's `.sourceprep/project.json` carries only `id`, `mode`, `daemon`.

Consequence: a project that wants the compact profile in `AGENTS.md`, or that
wants to own its agent file and keep only the pointer, has no way to say so —
and anything hand-edited between the markers is spliced away on the next
pipeline run (`_splice`, `:44`). The only available opt-out is deleting the
markers, which the Phase 147 self-heal path (`:279`) then partially undoes.

## §5 The ask — finish the trip to a real pointer

The founder's memory describes a better design than what shipped. Proposal:

**`_build_slim_managed(profile="pointer")`** — the generator writes the full
static instructions into a tracked `SOURCEPREP.md` that it owns end to end (no
markers needed; the whole file is SourcePrep's), and the block spliced into
`CLAUDE.md` / `AGENTS.md` / the seven others shrinks to roughly:

```markdown
<!-- prep-managed-start -->
## SourcePrep

Structural code intelligence. `prep` for orientation, `prep_search` to find
code by meaning, `prep_impact` before editing. All read-only, safe to
auto-approve.

- Full tool reference and conventions: `SOURCEPREP.md`
- Live project context (atlas, project id, focus areas): @.sourceprep/AGENT_CONTEXT.md
<!-- prep-managed-end -->
```

Six lines instead of 65 or 94. Nothing is lost: the tool table, the audit
enrichment syntax, the intent classifier, the concurrency-ceiling note, the
dogfood-reporting convention and the MCP resource/prompt lists all move into
`SOURCEPREP.md`, where they can be as long as they deserve to be, and where
changing them dirties a file that is unambiguously SourcePrep's rather than
one the project treats as its own constitution.

Second-order benefits:

- FM-1 shrinks with the blast radius. A template change that rewrites
  `SOURCEPREP.md` is self-evidently a vendor file changing; a template change
  that rewrites `CLAUDE.md` looks like someone editing project policy.
- One file to update instead of nine, and the nine pointers are then
  genuinely byte-stable.
- The AAIF/`AGENTS.md` convention is explicitly about *linking* to deeper
  docs rather than inlining them. A pointer is the idiomatic shape.

Ranked, if only some of this is affordable:

1. **§5 pointer profile** — solves A, B and most of C at once.
2. **§4 per-project knob** (`rules.profile` in `project.json`) — lets a
   project opt in early and gives SourcePrep a migration path.
3. **§3 `prep rules --check`** — kills phantom-WIP for good.
4. **§2 flip `_write_agents_md` to the compact profile** — a one-word change
   that helps every project today, worth doing even if §5 never happens.

## §6 What Halbert is doing meanwhile

Rewriting `CLAUDE.md` **above** the markers only, on the model of
`apple/containerization`'s CLAUDE.md: build/test commands each carrying the
trap that bites you, named architectural invariants, and an explicit statement
of what is scaffolding versus what ships. The managed block is left untouched
so the daemon stays authoritative over its own region.

Nothing here blocks Halbert. It is a request from the most invested dogfooding
project, not a defect report — the volatile split works, and this is about the
half of the file it didn't cover.

---

## §7 Separate defect found while filing this — `prep_observe` is down

This report was supposed to be filed through the documented channel
(`prep_observe(action="save", category="bug", content="dogfood: …")`, per the
managed block's own "Reporting unhelpful results" section — the section added
in the very template drift described in §3). The call failed:

```
Error: No module named 'numpy'
```

Root cause, traced 2026-09-10:

| Layer | Interpreter | numpy |
|---|---|---|
| MCP wrapper (`prep-mcp-wrapper.sh`) | `CoDRAG/.venv/bin/prep` | ✅ 2.4.3 |
| **Daemon on :8400 (PID 29350)** | `/opt/homebrew/Cellar/python@3.11/3.11.15/…/Python -m prep.cli serve --port 8400` | ❌ absent |

The wrapper is correct — it execs the project venv. But it runs in server mode
and proxies to the daemon, and the daemon was started under bare Homebrew
python3.11 rather than the venv. That interpreter cannot even `import prep` by
itself (it is finding the package via cwd/PYTHONPATH), and it has no numpy, so
every daemon path that touches embeddings — `prep_observe` saves among them —
raises. `prep`/`prep_search` still answer, which is why this went unnoticed:
the failure is confined to the write path.

Worth noting the same process is pinned at **98.6% CPU with 46 minutes of CPU
time consumed**, so it may be wedged as well as under-provisioned.

Two asks:

1. **Fail loudly at startup, not at call time.** `prep.cli serve` should
   assert its own import surface (numpy included) at boot and refuse to bind
   :8400 with a one-line "started under $INTERPRETER, missing numpy — start
   via .venv/bin/prep" rather than serving a half-functional API for a day.
2. **Ship a supervised start path.** If the wrapper is the supported way to
   reach prep, the daemon should be launched by something in the repo that
   pins the same interpreter, not started by hand.

The irony is load-bearing: the feedback mechanism the template instructs
agents to use was unavailable at the moment an agent tried to use it, which is
why this arrived as a document instead.
