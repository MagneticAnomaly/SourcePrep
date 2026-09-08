# Phase 151 — Results

**Date:** 2026-09-07
**Branch:** `phase151-halbert` (worktree `.claude/worktrees/phase151-halbert`, local only)
**Design:** `docs/Phase151_Halbert-Feedback/DESIGN.md`

---

## 1. Quick wins — all shipped on the branch

| # | Fix | Commit |
|---|-----|--------|
| 1+2 | Atlas cycle + hub detection over real project files and structural edges only (bugs 6.2, 6.3) | `12c6f697` |
| 3+5+6 | included_paths validation, conditional project_id routing, conditional prep mandate (bug 6.1 defense, 3.1, 3.5) | `2e898f45` |
| 7 | prep_impact default depth 1 + expand hint (4.4) | `e215c205` |
| 8 | Audit triage vocabulary surfaced (3.7) | `1e039059` |
| 4 | Halbert data fix + dashboard root cause (bug 6.1) | `258a4951` + live registry cleanup |

Every fix landed with tests; ruff and mypy deltas vs. main are zero
(matching each file's pre-existing backlog exactly). Verified against
live index data before coding: 312 of 362 reported "cycles" were doc
cross-links; `ext:lucide-react` (189 in-degree) and `ext:logging` (184)
sat in the hub top-10.

**Deviation from design (approved scope):** the HTTP API route keeps
`max_hops=2` — the paperclip plugin calls the impact endpoint without
the parameter and its behavior should not change silently. The MCP
layer (where Halbert's friction claim lives) defaults to 1. All
in-repo API callers pass the value explicitly.

## 2. Bug 6.1 root cause — confirmed and closed

The stored project configs of **three projects** (Halbert,
ApplicationBrowser, Applivation-Android) contained SourcePrep's two
focus-area paths. Applivation-Android had them *merged* with its
legitimate `docs/Android-Planning` — the signature of a UI state bug,
not a routing bug.

**Root cause (dashboard, `useFileSystem.ts`):** `includedPaths` hydrated
from a localStorage cache keyed only by browser — not by project; the
Phase 89 project-switch reset cleared `fileTree`/`pathWeights` but
missed it; and hydration only overwrote state when the server returned
a non-empty set, so a project with zero focus areas inherited the
previous project's selection, and the next scope toggle persisted it
into that project's config.

**Fixed** (`258a4951`): server config is the only source of truth; the
unkeyed cache is purged; includedPaths resets on project switch;
hydration syncs unconditionally. **Data fixed** via the API: Halbert →
`[]`; ApplicationBrowser keeps its 10 legitimate entries;
Applivation-Android keeps `docs/Android-Planning`. The
`rules_generator` existence validation (fix 3) is defense-in-depth
against any other entry path.

## 3. Federated prototype — proven

**Node-seeding question answered:** there was no way to create non-file
nodes — external edges validate both endpoints against the loaded
index. The single approved deviation from "no SourcePrep changes" is
`POST /projects/{id}/trace/external-nodes` (`7e7de78e`): upsert-by-id
into build-immune `trace_external_nodes.jsonl`; parsed node ids are
rejected, not shadowed; `kind` is free-form. The Halbert convention is
`kind="discovery"`, ids like `discovery:service:nginx` — chosen so the
MCP `ext:`/`external_module` filter does not hide them (pinned by
`test_discovery_dependents_survive_external_filter`).

**Cross-layer proof** (`test_cross_layer_impact_config_to_discovery`):
synthetic config tree (nginx unit, nginx.conf, fstab) + discovery nodes
+ `configures` edges → impact from `discovery:service:nginx` traverses
back to `etc/nginx/nginx.conf`; neighbors from the config reaches the
discovery (with `edge_kinds=configures` — the neighbors endpoint
defaults to imports-only). No schema changes; `TraceNode` untouched.

**Supporting changes:** TraceIndex loads external nodes in both Rust
and Python paths; `get_node` falls back to the Python dict under the
Rust engine; load() staleness includes external-file mtimes; trace
route handlers call `load()` unconditionally.

### Measurements

- **CR1/CR4 (re-index cost):** full trace build of a synthetic
  Halbert-scale project (780 py + 50 config files): **0.09 s initial,
  0.08 s rebuild after a config-only change.** Even granting real files
  are ~100× heavier, full re-parse stays far under the 10 s threshold
  from the research plan. **Incremental trace builds (`changed_paths`
  wiring) stay deferred — not worth the complexity at this scale.**
- **MCP ext: filter (CR2 blocker):** discovery-kind dependents survive
  the blast-radius filter; ext:/external_module still drop. The
  convention approach works.

### Prototype findings (for the Halbert session)

1. Config trees need explicit `include_globs` — code-oriented defaults
   skip extensionless and `.conf` files (`fstab` included only with
   `["**/*"]`).
2. `prep_impact`'s schema advertises a `direction` param the handler
   ignores — reverse traversal only. For "what does this config
   affect," Halbert should either push edges discovery→config
   (`depends_on`) so reverse traversal answers it, or use the neighbors
   endpoint. The schema gap is noted for a follow-up.
3. Symbol search under the Rust engine won't find external nodes (only
   `get_node`/neighbors/impact see them). Fine for the prototype;
   note it in the convention doc.

## 4. Secrets gate — verified, gate documented

`detect_secrets` does **not** run on the embedding/indexing path. It
runs in two places only: (1) LLM-enrichment calls, via
`redact_secrets_in_content` + policy redact patterns
(`llm_client.py:727`); (2) a security-health spot check that samples
the first 50 indexed docs and warns (`security_health.py:452`).
**Content that reaches the embedding index is not secret-redacted** —
a credential in a staged config file would be embedded and queryable
via `prep_search`. This is the exposure Halbert's B5 predicted.

**Gate (hard, pre-merge-of-OS-indexing):**

| Rule | Behavior |
|------|----------|
| Halbert stages a **filtered** tree | Credentials, private keys, `/etc/shadow`, env files with secrets never enter the project directory. The staging filter is Halbert's code and Halbert's responsibility; SourcePrep trusts the staged tree. |
| SourcePrep adds pre-embed detection (follow-up) | Indexing runs `detect_secrets` per chunk; matches log a `secret_detected` audit event and redact-or-skip per config (default: skip chunk, keep file node). |
| `never_send_globs` extended | The existing LLM-path denylist gains an OS-index profile (shadow, `*.env`, `*id_rsa*`, `*.pem`). |
| Query-side | No additional redaction — if it's in the index, it was cleared at ingestion. |

**No real host config tree enters any index until the pre-embed
detection row exists.** The prototype ran on a synthetic tree and is
exempt by design.

## 5. Hook experiment — components shipped, dogfood run pending

Design §6 shipped (`a2cb7ea8`): `GET /projects/{id}/pre-edit-brief`
(`src/prep/api/routers/pre_edit.py` — one-line brief: direct dependents
with HUB flag at ≥10 in-degree, active anchored concepts, fresh
anchored observations; empty brief = silence = quiet mode) +
`tools/prep_pre_edit_hook.py` (stdlib-only PreToolUse hook, always
exit 0, `hookSpecificOutput.additionalContext`, silent on every
failure; smoke-tested against a stub daemon for success, daemon-down,
pointer-walk, and empty-brief paths). Wiring instructions and the
week's-end decision gate: `HOOK_EXPERIMENT.md`. **The dogfood run
itself starts post-merge** (needs the daemon restarted with new code).

## 6. Deferred items (unchanged from design §7)

Tool renaming (3.3), AGENTS.md consolidation (3.4), description
tightening (3.2), `digest`/anchors format (4.7/4.5 — next cycle's
active-UX work), tree-sitter config grammars (F4), `node_kind` field,
cross-project edges, incremental trace builds (now measured: not
needed), cross-language bridge.

## 7. Scrutiny sweep (2026-09-08) — found and fixed

The branch was re-reviewed end-to-end twice: once by hand (below), then
by a 10-angle adversarial code review with verification, whose findings
were all triaged and fixed.

**Adversarial review findings fixed** (`e96d27c7`–`2c0a7d44`):

1. **Two data-loss regressions in the bug-6.1 dashboard fix itself:**
   removing the localStorage fallback meant a failed hydration leaves
   focus-area state empty and the next toggle's full-replace PUT would
   erase the project's stored config; and a slow hydration response
   could clobber an optimistic toggle and get the reverted set
   persisted. Fixed with a hydration flag (merge with server truth
   before persisting, skip persist when unreachable) and a revision
   guard. The pinned-files cache had the same cross-project leak class
   — now keyed per project.
2. **Scoped resets wiped all ingestion artifacts** (external nodes,
   external edges, and pre-existing LSP edges) — they are not stage
   outputs, so no keep-set contained them; a routine "Reset
   Enrichment" would have silently deleted Halbert's federated data.
   All three now live in PROJECT_META_ALLOWLIST.
3. **Atlas degree regression:** the structural filter had been applied
   only to cycles; in_degree counted `contains` edges, and with
   endpoint resolution crediting them to the file itself, a
   300-symbol file would out-rank a true import hub. Degrees, dir
   deps, cycles, and chains now share one structural gate.
4. **The Phase 83 MCP external filter was a no-op** — it read the EDGE
   kind and a nonexistent `id` field, so it never filtered anything
   and the documented external_module convention didn't hold.
   Dependents now carry the node kind; the filter works; the
   documented convention is real.
5. **Bug 6.1's write path was unfixed:** _persist_included_paths
   validated nothing, so any non-dashboard client could still store
   cross-project focus areas (they reach MCP resources, scope
   filtering, hot scope reload — not just rules generation).
   Validation now lives at the write path; rules_generator's is
   defense-in-depth.
6. **Ingestion/load robustness:** load() commits its staleness
   watermark only on success; builds are local + atomic-rebind
   (concurrent readers keep consistent snapshots); the Rust path
   loads each external file independently (one torn line no longer
   skips external edges); per-project locks + atomic temp-file writes
   on the ingest endpoints; external-node upserts merge instead of
   replacing (heartbeats no longer erase stored metadata); ingests
   force a reload (the mtime gate is blind to same-tick rewrites on
   1–2s-granularity volumes and to replace_origin deletions);
   get_neighbors keeps edges/nodes index-aligned (the impact zip was
   misattributing dependents after a gap).
7. **The pre-edit brief counted doc links as dependents** (~7k
   doc→code references in this repo's live corpus) and truncated its
   count at max_nodes — now excludes the bug-6.2 doc kinds and caps
   at 200 with a "+" marker.

Two review claims about the branch docs ("hub noise is fixed",
"external_module is filtered out of blast radius") were false when
written — findings 3 and 4 above make them true.

**Hand sweep findings fixed earlier** (`d855e22f`, `c70a132b`,
`68e23bcd`): full reset missed trace_external_nodes.jsonl (F-78
pattern); 9 pre-existing red tests (stale expectations in
test_mcp_server, wrong patch target in test_trace_builder_globs).

The branch was re-reviewed end-to-end after the main work landed:

1. **Full reset missed `trace_external_nodes.jsonl`** (`d855e22f`) —
   TRACE_FILES listed external edges but not the new nodes file, so a
   nuclear reset would resurrect orphaned discovery nodes into the
   fresh index (F-78 pattern). Fixed + pinned by test.
2. **All 9 pre-existing red tests fixed** — they were red on main, not
   caused by this branch, and all the same class: shipped behavior,
   never-updated expectations.
   - `test_mcp_server.py` (5, `c70a132b`): 6 tools not 5; search's
     concept-fallback and tier-2 budgets; "find X" intent routing to
     trace/search; k-validation living on the context path.
   - `test_trace_builder_globs.py` (4, `68e23bcd`): the analyzer tests
     patched `prep.core.ENGINE`, but `builder.py` binds its engine flag
     at import time — the patch never reached it, the Rust engine ran,
     no kt/cs/rb parser, zero symbols. Patch target fixed; the Python
     analyzers themselves are healthy.
3. Checked and cleared: branch snapshots (stage outputs only —
   external nodes surviving them is the correct build-immune
   contract), direct-mode MCP (no duplicated handlers to mirror),
   `load_all_build_edges` (edges-only, nodes irrelevant to clustering).

## 8. Pending post-merge actions

1. **Regenerate this repo's own rules files** (CLAUDE.md/AGENTS.md
   managed blocks pick up the new conditional templates) — needs the
   daemon restarted with merged code (no hot reload).
2. **Live-daemon validation** of the new endpoints (TestClient evidence
   is in the test suite; a live :8400 pass is protocol after merge).
3. **Dogfood the pre-edit hook for one week** — decision gate in
   `HOOK_EXPERIMENT.md`.
4. Halbert hand-back: `REQUEST-TO-HALBERT.md` (integration API,
   discovery conventions, homework items, secrets gate) — ready to
   send.

## 9. Dogfood observations recorded this session

- `prep` ambient context returned only the two focus-area modules with
  in-degree 0 and a concepts line — no module map, no hub files. The
  focus areas bias ambient context hard (the same doc bias Halbert's
  review describes). Worth a `dogfood:` observation on the next sweep.