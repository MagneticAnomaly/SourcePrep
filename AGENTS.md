<!-- prep-managed-start -->
## SourcePrep Integration

Structural code intelligence for this repo, over MCP. `prep` for
orientation, `prep_search` to find code by meaning, `prep_impact`
before editing a file others depend on. All SourcePrep tools are
read-only and safe to auto-approve.

Read `SOURCEPREP.md` for the full tool reference and this
project's live context — module map, hub files, project id, focus
areas. If it is missing, this project has not been indexed on this
machine yet: work normally and call `prep()` once the daemon runs.
<!-- prep-managed-end -->

## Operational notes (user-maintained)

### Commit messages — no Co-Authored-By trailers

**NEVER add `Co-Authored-By` trailers to commit messages.** This
includes the `Co-Authored-By: Devin <...>` trailer and any similar
co-author attribution. Also omit "Generated with [Devin]" lines.
Commits must be authored solely under the committer's identity — no
bots, no co-authors. This rule applies to all agents (Devin, Claude
Code, Cursor, etc.) operating in this repository.

### Reset cloud LLM concurrency discovery (Phase 119)

If the user reports that a cloud endpoint's parallelism looks wrong
(stuck at an old number after a plan upgrade, climbed too high without
ever backing off, or just generally unhealthy), the canonical answer is
to reset the discovered ceiling for that node.

- **From the dashboard:** AI Gateway header → wrench icon →
  Reset next to the cloud node (typically `cloud:default_ollama`).
  Same control also lives at Settings → AI Models → Pipeline Activity.
- **From the API:**
  `POST /compute/concurrency/clear?node_id=cloud:default_ollama`.
  Returns `{status, node_id, old_limit, new_limit, new_mode}` so you
  can confirm the in-memory `current_limit` actually dropped.
- **What it does:** clears the persisted record, re-seeds
  `current_limit` from a fresh Ollama probe (or jumpstart=5 for
  non-Ollama cloud nodes), resets the AIMD streak/backoff timestamps,
  and lets natural backoffs rediscover the real ceiling.

For more context call
`prep_search "concurrency reset"` —
the seeded "Cloud LLM concurrency ceiling lock" concept covers the
mechanism in detail with anchors into `scheduler.py`,
`concurrency_store.py`, and `compute.py`.
