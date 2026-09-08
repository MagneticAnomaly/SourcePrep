# Phase 151 §6 — Pre-Edit Hook Experiment

**Status:** components shipped on this branch; dogfood run NOT started (needs
merge + daemon restart, then one week of opt-in use).

## The experiment

Halbert's review (§2, §4.1) argues SourcePrep loses to grep because the agent
must *remember* to ask. This experiment tests the counter-proposal — the
passive safety net — with the cheapest possible version: one hook, one line,
injected only when there is something to say.

When Claude Code is about to edit a file, the hook asks the daemon for a
structural brief on that file:

- **Direct dependents** (count + up to 4 names) from the trace graph; files
  at ≥10 in-degree lead with `HUB file`
- **Active concepts** anchored to the file (up to 3 titles)
- **Fresh observations** anchored to the file (count + newest snippet)

Nothing notable → empty brief → silence. That is the quiet mode: the hook
fires on every Edit/Write but only ever speaks when the graph has something
to say about this file.

## Components

| Piece | Where |
|-------|-------|
| Endpoint | `GET /projects/{project_id}/pre-edit-brief?path=…` — `src/prep/api/routers/pre_edit.py` |
| Hook script | `tools/prep_pre_edit_hook.py` (stdlib-only; resolves project via `.sourceprep/project.json`, or `$PREP_PROJECT_ID` + `$PREP_DAEMON_URL`) |
| Endpoint tests | `tests/test_pre_edit_brief.py` |

## Wiring (opt-in)

In `~/.claude/settings.json` (user-wide) or the project's
`.claude/settings.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Edit|Write",
        "hooks": [
          {
            "type": "command",
            "command": "python3 /path/to/repo/tools/prep_pre_edit_hook.py",
            "timeout": 10
          }
        ]
      }
    ]
  }
}
```

Mechanics (verified against the current hooks reference): the hook always
exits 0 (exit 2 would block the edit — the script never does this), emits
JSON only on stdout with `hookSpecificOutput.additionalContext`, and is
silent on any failure — daemon down, no project pointer, timeout (1.5 s).
The injected text is a factual statement, not an imperative, so it reads as
context rather than an injection attempt.

## Dogfood protocol (the actual experiment)

1. Merge this branch, restart the daemon (`prep serve`), confirm
   `curl 'http://127.0.0.1:8400/projects/<pid>/pre-edit-brief?path=src/prep/core/index.py'`
   returns a non-empty brief for a real hub.
2. Wire the hook in this repo only. Work normally for one week.
3. Record via `prep_observe(action="save", category="bug"|"note", content="dogfood-hook: <what fired> -> <did it change the edit?>")`.
4. Decision gate at week's end:
   - **Positive** (injections changed at least one edit decision, or caught
     something grep wouldn't) → graduate: post-edit validation and
     stale-observation surfacing become Phase 152 candidates; consider a
     Halbert-side config variant (the safety-interlock framing).
   - **Negative** (noise, wrong files, ignored) → the active-UX polish
     (anchors format, digest) remains the better investment; kill the hook.

## Known limitations (deliberate, for the experiment's scope)

- Concept/observation lookups are one-store-per-call, no batching — fine at
  hook latency (endpoint is local SQLite + mtime-gated graph load).
- The brief says nothing about *what changed* — that's post-edit validation,
  deliberately out of this experiment.
- `additionalContext` is replayed on session resume — the brief text is a
  snapshot, not live truth. Acceptable for a one-line structural fact.