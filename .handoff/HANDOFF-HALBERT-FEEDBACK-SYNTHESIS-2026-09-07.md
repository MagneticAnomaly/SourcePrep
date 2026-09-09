# Handoff: Halbert Feedback Synthesis — Two Directions for Further Review

**Date:** 2026-09-07
**From:** Founder session (reviewing Halbert's SourcePrep dogfood feedback)
**To:** A SourcePrep design/engineering session picking up either direction
**Status:** Synthesis and framing only. No code changed. No scope chosen. This doc
organizes Halbert's feedback into two reviewable directions and requests further
design review before any implementation decisions.

---

## Source documents (read these first)

| Doc | Location | What it contains |
|-----|----------|------------------|
| Halbert's SourcePrep review | `/Volumes/4TB-BAD/Halbert/.handoff/HANDOFF-SOURCEPREP-REVIEW-2026-09-07.md` | The primary feedback: usage audit, core insight (passive safety net), 7 design items, 12 functionality opportunities, 3 bugs, build priority ranking |
| Original integration handoff | `/Volumes/4TB-BAD/HumanAI/CoDRAG/.handoff/HALBERT-INTEGRATION-2026-08-21.md` | The foundational ask: index the OS as a project, semantic search over configs, cross-session memory, "why" knowledge base, config dependency edges (Phase 3 hard problem) |
| Template follow-ups | `/Volumes/4TB-BAD/HumanAI/CoDRAG/.handoff/HANDOFF-HALBERT-TEMPLATE-FOLLOWUPS-2026-08-24.md` | 7 follow-up items (F1–F7) from the pipeline-profile template work: model-slot overrides, declarative scopes, template registry, tree-sitter config grammars, doc-aware concepts, dashboard UI, knowledge index audit |
| Halbert repo | `/Volumes/4TB-BAD/Halbert/` | The consuming app. AI sysadmin that identifies as the computer/home. Python + TypeScript + Rust. 886 files indexed. |

---

## Context: Why this cuts two ways

Halbert is both a **consumer** of SourcePrep (it runs SourcePrep as an MCP to
understand its own host machine and config files) and a **dogfooder** (it is the
only application actively ingesting SourcePrep as a dependency today). The
feedback Halbert produced is grounded in lived usage across 7 sessions, not
theoretical analysis. That means:

- **Core product feedback** — the friction model, tool design, delivery
  mechanism, and bugs Halbert found apply to *every* SourcePrep consumer
  (Cursor, Windsurf, Claude Code, Copilot, etc.), not just Halbert.
- **Halbert integration feedback** — the sysadmin-specific needs (config trees,
  OS indexing, operational memory, config blast radius) are the unique
  integration surface that no other consumer has.

Some items appear in both directions because they are core product gaps that
have outsized impact on the Halbert use case. Those are called out explicitly.

---

## Direction A: Core App Feedback (SourcePrep Product)

**Premise:** SourcePrep's knowledge is genuine and valuable — the audit found a
real concept conflict, the graph correctly identifies hubs and cycles. But the
*delivery model* loses to grep for the 80% case. The highest-ROI work is not
new features; it is a category shift in how SourcePrep delivers what it already
knows.

### A1. The passive safety net (the category shift)

This is Halbert's single most important finding and it is core product, not
Halbert-specific. Today SourcePrep is an **active reference**: the agent must
remember the tool exists, decide which tool to call, formulate a query, call it,
interpret prose results, and cross-reference with files — 6 friction steps
before value. grep → read is 2 steps.

The proposed shift is to a **passive safety net**: SourcePrep injects knowledge
at the moment of need, without the agent asking for it.

Three hooks (cited from review §2, §4.1–4.3, §7 Phase 1):

1. **Pre-edit injection.** When the agent is about to edit a file, SourcePrep
   injects 1–2 lines: hub status, concept anchors, direct dependents. Not a
   full atlas — just "this file is a hub (219 dependents) with a constraint
   concept about X." This is the difference between "I remembered to check" and
   "I can't forget." Delivery mechanism: MCP notification, pre-edit hook, or
   IDE-level intercept.

2. **Post-edit validation.** After a save, SourcePrep checks: did this edit
   introduce a new cycle? Violate a constraint concept? Disconnect a node?
   Change a hub's connectivity? The immune system fires at *edit time*, not at
   *audit time*. Finding a concept violation before the commit is 10x more
   valuable than finding it after. (Review §4.2)

3. **Stale-observation surfacing.** When the agent edits a file with
   `prep_observe` entries anchored to it, surface them: "You edited X. 2
   observations are anchored here. Review?" Right now they silently go stale and
   nobody notices until someone calls `prep_observe(action="list")` with a stale
   filter — which nobody does. (Review §2, §4.3)

**Why this is Direction A, not B:** These hooks benefit every SourcePrep
consumer. The mechanism is agent-agnostic and IDE-agnostic. But note: for
Halbert (sysadmin editing config files where a mistake can take a machine
offline), the passive safety net is not just productivity — it is **safety
critical**. The same hook that warns a code agent about a hub file warns Halbert
that editing `/etc/fstab` affects 3 mount units. The value multiplier is higher
in the sysadmin context, which is why this item also appears in Direction B.

**Open questions for review:**
- What is the delivery mechanism? MCP notifications? IDE hooks? A
  file-watcher daemon that injects context into the agent's next prompt?
- How does this work across different agent runtimes (Claude Code, Cursor,
  Copilot) that have different hook capabilities?
- Is there a "quiet mode" for agents that find the injections noisy?

### A2. Fix the friction model (make active use worthwhile)

Even with the passive safety net, agents will sometimes call prep tools
actively. The current active-use experience has fixable friction:

- **Scoped impact analysis** (review §4.4): `prep_impact` defaults to `max_hops=2`,
  returning 219 dependents for a hub. Default to `depth=1` (direct callers only,
  ~5 results) and let agents expand. 219 is overwhelming; 5 is actionable.

- **prep_search returns anchors, not prose** (review §4.5): Today it returns
  context paragraphs. Agents need `[{file, lines, relevance_score, why_included}]`
  — the precision of grep plus structural context. If prep_search matched grep's
  precision and added "this file is imported by 47 others," agents would use it
  first.

- **Concepts digest for new projects** (review §4.7): Halbert has 0 active
  concepts and 1242 seed module-rationale entries. An agent on a fresh project
  has no way to know which seeds matter. `prep_concepts(action="digest")`
  returning top N by anchor-file centrality turns a firehose into a briefing.

- **Cross-language trace graph** (review §4.6): Halbert is Python 45% +
  TypeScript 15% + Rust 5%. No linter, grep, or IDE traces dependencies across
  language boundaries. If SourcePrep's graph does this (frontend `fetchGPUInfo()`
  → FastAPI endpoint → Python function → Rust engine), it is the most defensible
  feature — the hardest problem no competitor can replicate. **Needs
  verification: does the graph already trace cross-language edges, or does it
  stop at language boundaries?**

### A3. Tool design and context hygiene

These are small, high-signal fixes that reduce the context tax every SourcePrep
consumer pays:

- **Replace "ALWAYS call prep" mandate** (review §3.1): The mandate trains agents
  to call `prep()` reflexively even for doc-writing and test-running, producing
  false engagement signals. Replace with: "Call `prep` when you're about to read
  or edit code you don't fully understand, or before modifying a high-dependent
  file."

- **Tighten tool descriptions** (review §3.2): 6 SourcePrep tools collectively
  have ~3000 characters of descriptions paid in context on every message. Tighten
  each to 2 sentences. Move parameter details into a `prep_help(tool="...")` call.

- **Drop the `prep_` prefix** (review §3.3): Tools are already namespaced under
  the `prep` MCP server. `prep_search` → `search`, `prep_impact` → `impact`, etc.
  Shorter, cheaper, cleaner.

- **Consolidate AGENTS.md injection** (review §3.4): The same `<!-- prep-managed
  -->` block appears verbatim in CLAUDE.md, AGENTS.md, and `.cursor/rules/prep.mdc`
  — 4 copies of the same information. Write once to `.sourceprep/AGENT_CONTEXT.md`,
  reference with a single `@`-import.

- **Remove project_id routing noise** (review §3.5): AGENT_CONTEXT.md says
  "ALWAYS include project_id" but tools auto-detect from workspace. The
  instruction is noise agents read, consider, and discover they don't need.

- **Audit triage guidance** (review §3.7): Audit returns severity labels but no
  action guidance. Add an `action` field: `fix-now` / `fix-soon` / `monitor` /
  `accept-risk`.

### A4. Bugs found during the review

These are concrete, verifiable bugs. They should be fixed regardless of
direction chosen:

1. **Focus areas leaking across projects** (review §6.1): Halbert's
   `.sourceprep/AGENT_CONTEXT.md` lists focus areas from the SourcePrep (CoDRAG)
   repo — `docs/Phase136_Dogfood-fixes/README.md` and
   `docs/Phase145_Pipeline-UI-Reliability/README.md` — files that do not exist
   in Halbert. The daemon is serving its own project's focus areas into
   Halbert's context. Likely cause: focus areas stored daemon-wide rather than
   per-project, or project_id routing not applied when reading focus areas.

2. **Circular deps include documentation links** (review §6.2): The atlas
   reports 30 circular deps, but top entries are `main.py <->
   documentation/ARCHITECTURE.md` — a doc cross-reference, not a code cycle.
   Filter `.md`/`.rst`/`.txt` endpoints from the circular-dep detector.

3. **Hub files list includes external symbols** (review §6.3): The hub list
   includes `ext:react`, `ext:Path`, `ext:json`, `ext:Optional` — external
   dependencies with high incoming edge counts. These are not actionable hubs.
   Filter external/stdlib symbols; hubs should be files the agent can open and
   edit.

### A5. Positioning: additive vs modification work

Strategic observation from review §5: SourcePrep markets itself as "use at the
start of every task" but its value is not uniform across task types. It is high
for modifying connected code and debugging across modules, medium for
onboarding, low for adding isolated files, and zero for docs/config/tests.

**Recommendation:** Reposition from "use at the start of every task" to "use
before modifying existing code, especially hub files." The passive safety net
makes this automatic — the agent doesn't self-select into using SourcePrep; it
fires when the agent touches connected code.

---

## Direction B: Halbert Integration (Sysadmin MCP)

**Premise:** Halbert is an AI sysadmin that identifies *as the computer* (or as
"home" in home-automation contexts). SourcePrep runs inside Halbert as an MCP
to understand the host machine and its config files. The integration
opportunity is not just "index another repo" — it is making SourcePrep into the
**computer's self-model**: the structural awareness substrate that lets Halbert
reason about its own body (config as physiology), its own history (operational
memory), and its own reasoning (why things are configured the way they are).

### B1. The OS as a project (foundational, already designed)

From the original integration handoff (HALBERT-INTEGRATION-2026-08-21.md §2):
SourcePrep should index a synthesized tree of the host's configuration state —
`/etc`, systemd units, dotfiles, parsed/canonical config records, selected log
excerpts — registered as a SourcePrep project and kept fresh.

**What's already verified feasible:**
- The walker is glob-driven and per-project configurable (`team_config.json`
  supports custom `include_globs`/`exclude_globs`). Config formats can be
  included without engine changes.
- Chunking and embedding are format-agnostic. Unknown extensions embed fine as
  plain text.
- The knowledge layer (concepts, observations) is format-agnostic — works over
  a config tree as-is.

**What does NOT transfer:** tree-sitter symbol parsing (no grammars for config
formats), and everything downstream of the symbol graph: trace edges,
`prep_impact` blast-radius, audit coupling/cycles. Over a config tree these
either no-op or produce noise.

**Status:** The pipeline-profile template work (HANDOFF-HALBERT-TEMPLATE-
FOLLOWUPS-2026-08-24) has already built the per-scope profile machinery
(`code`/`prose_docs`/`system_config` stage matrices). The follow-up items F1–F7
in that doc are the remaining integration work. Most relevant to Direction B:
- **F2 (declarative scopes in project.json):** lets Halbert provision a project
  from one declarative document instead of N API calls. Unblocks simpler
  provisioning.
- **F4 (tree-sitter grammars for config formats):** would give real section
  nodes for systemd units, sshd_config, nginx conf — but Halbert's external
  edge extractor covers the dependency-graph need today. Low priority.
- **F5 (doc-aware CONCEPTS pass):** a `prose_facts` concept kind for
  cross-cutting facts in reference docs ("OpenSSH deprecated protocol 1",
  "systemd drop-ins override by lexical order"). This is the "WhyBrain" layer
  for config knowledge.

### B2. Config dependency edges (the Phase 3 hard problem)

From the original handoff §4.4: `prep_impact` today works over parsed code
structure. Configs have no symbol graph, so blast-radius doesn't work over a
config tree. This is the genuinely new capability.

Candidate edge sources (from the handoff, needs design):
- systemd unit structure (`Requires=`, `After=`, `Wants=`,
  `EnvironmentFile=`, `ExecStart=` paths) — deterministic, parseable.
- File-reference co-occurrence (a config referencing another config's path).
- Mount/fstab ↔ systemd `.mount`/`automount` units.
- Include/drop-in semantics (`/etc/foo.conf` + `/etc/foo.conf.d/*.conf`
  override order; nginx/apache `Include` directives; sysctl.d precedence).

**Where do these live?** Three options from the handoff:
1. A new Rust parser crate (heaviest, most integrated).
2. A Python-side edge extractor feeding the trace graph (medium, leverages
   existing graph infrastructure).
3. A separate config-graph store consulted alongside `prep_impact` (lightest,
   most decoupled).

**Halbert already brings:** a YAML-manifest-driven config registry, a
snapshotter (raw text + canonical JSON), parsers for ini/systemd/yaml/json,
drift diffing, and a file watcher. The cheapest integration is Halbert emitting
edges that SourcePrep ingests — SourcePrep never parses `/etc` directly.

**Blue-sky:** This is where Halbert's "I am the computer" identity and
SourcePrep's structural intelligence converge. A config blast-radius warning
("editing `/etc/fstab` affects 3 mount units and the `media-mount.target`
dependency chain") is not a developer tool — it is the computer understanding
its own body. The passive safety net (Direction A §A1) becomes a **safety
interlock** in this context: "I can't break my own filesystem without being
warned."

### B3. Operational memory and the WhyBrain

From the original handoff §2.3–2.4:
- **Cross-session memory (`prep_observe`):** operational events recorded as
  file-anchored, stale-flagged observations — "Updated wg0 MTU to 1420", "sda1
  read error recurred at 03:00". These are the computer's episodic memory of
  its own maintenance history.
- **"Why" knowledge base (`prep_concepts`):** rationale for configuration
  decisions — "this sysctl value was chosen because the kernel was panicking
  under high I/O", "PasswordAuthentication disabled because key-only policy
  adopted 2026-03". This is the layer Halbert calls the "WhyBrain."

**What makes this Halbert-specific:** In a code repo, observations and concepts
are about *design decisions made by developers*. In a config tree, they are
about *operational decisions made by the sysadmin (or by Halbert itself)*. The
computer is both the subject and the author of its own knowledge base. When
Halbert edits a config and records why, and then 6 months later asks "why is
this set this way?", SourcePrep serves the answer from the concept store. This
is the computer reading its own diary.

**Blue-sky:** If Halbert records observations about *symptoms* ("high latency
on wg0 at 03:00") and concepts about *diagnoses* ("wg0 MTU was too high for
the tunnel's PPP overhead"), SourcePrep becomes a **causal memory** — not just
"what happened" but "what we learned about why." A future Halbert facing the
same symptom could `prep_search` the causal chain and find the prior diagnosis.
This is RAG over the computer's own troubleshooting history.

### B4. Freshness model for configs that change outside SourcePrep's view

From the original handoff §4.2: Configs change outside SourcePrep's view
(package installs, admin edits, automated tools). Three options:
1. Halbert re-indexes via CLI/API on change (Halbert's watcher triggers
   SourcePrep rebuild).
2. SourcePrep watches the tree itself (SourcePrep becomes the watcher).
3. Synthesized-tree approach: Halbert regenerates the tree, SourcePrep
   incrementally re-embeds (content hashes make unchanged files free).

**Recommendation from the handoff:** Option 3 is cheapest and preserves the
process boundary. Halbert owns the config tree; SourcePrep owns the index.
Content-hash incremental re-embedding means only changed files cost anything.

**Halbert-specific concern:** A config change that Halbert didn't make (e.g., a
package install overwriting a config) is a **drift event**. SourcePrep's
stale-observation mechanism (Direction A §A1.3) is relevant here: if a config
file changes and has anchored observations/concepts, those go stale — which is
exactly the signal Halbert needs: "something changed `/etc/sshd_config` and the
concept about key-only auth may no longer match reality."

### B5. Secrets hygiene for config trees

From the original handoff §4.6: Config trees contain credentials. `prep_engine
.detect_secrets` exists — needs confirmation it runs on the embedding path for
arbitrary text, and definition of redaction behavior for an OS-scope index.

**This is safety-critical for Halbert.** If SourcePrep indexes `/etc/shadow`,
API keys in environment files, or private keys, and those embeddings are
queryable via `prep_search`, that is a credentials exposure surface. The
redaction model needs to be designed before any OS indexing goes live.

### B6. Multi-project per host and MCP project resolution

From the original handoff §4.7: One project per machine, or per-domain projects
(`host-os`, `user-dotfiles`, `app-configs`)? How does `prep_search` behave
across them — and how does the MCP server resolve project when the caller is an
app (Halbert) rather than a human cwd?

**This connects to the focus-area leak bug (Direction A §A4.1).** The daemon is
already not isolating per-project state correctly. Multi-project per host
amplifies this: if Halbert has 3 projects and the daemon leaks focus areas or
project state across them, the wrong context gets served to the wrong query.

### B7. The passive safety net as sysadmin safety interlock

This is the item that appears in both directions because its impact is
qualitatively different in the sysadmin context:

- **Pre-edit injection for configs:** "You're about to edit `/etc/fstab`. 3
  mount units depend on this file. A concept about mount ordering is anchored
  here." In a code repo, this is productivity. In a config tree, this is **the
  difference between a working machine and a machine that won't boot**.

- **Post-edit validation for configs:** "Your edit to `sshd_config` disabled
  PasswordAuthentication. The concept 'remote access must have fallback auth'
  is now violated." This is the immune system applied to the computer's own
  configuration — the computer catching its own mistakes before they become
  outages.

- **Stale observations for ops events:** "You edited `wg0.conf`. 2 observations
  about MTU tuning are anchored here. One says 'MTU 1420 chosen to fix PPP
  overhead.' Your edit changed MTU to 1500 — review?" This is the computer
  remembering why it did something and flagging when it's about to undo its own
  prior reasoning.

**Blue-sky:** In the limit, this is the computer developing a **sense of
self-preservation**. Not consciousness — just a structural awareness that
certain edits to its own config are dangerous because they affect load-bearing
dependencies, and a reflex to check before making them. SourcePrep's graph is
the substrate for that awareness. Halbert's identity layer is the expression of
it. The integration is not "an app that uses a tool" — it is "a computer that
understands itself."

---

## Items that appear in both directions

| Item | Direction A (core) | Direction B (Halbert) |
|------|-------------------|----------------------|
| Passive safety net (pre-edit, post-edit, stale-obs) | Productivity gain for all agents | Safety-critical for sysadmin config edits |
| Focus-area project isolation bug | Affects all multi-project setups | Blocks multi-project-per-host for Halbert |
| Config dependency edges / `prep_impact` for configs | New capability (no symbol graph for configs) | The Phase 3 hard problem; the computer's self-model |
| Stale-observation surfacing | General knowledge hygiene | Drift detection for configs changed externally |
| Concepts digest | Onboarding briefing for any project | WhyBrain briefing for config rationale |
| Cross-language trace | Defensible feature no competitor has | Halbert is Python+TS+Rust; directly useful |

---

## What this handoff requests

This doc is a **synthesis for review**, not an implementation plan. It requests:

1. **Design review of Direction A** — Is the passive safety net (pre-edit
   injection, post-edit validation, stale-observation surfacing) the right
   category shift? What is the delivery mechanism across agent runtimes? Is
   the positioning shift ("before modifying existing code" not "at the start
   of every task") correct?

2. **Design review of Direction B** — Is the "computer's self-model" framing
   the right way to think about SourcePrep-as-Halbert-MCP? Which of the
   original handoff's 7 open questions (§4.1–4.7) are still open after the
   template work? Is the config dependency edge design (B2) ready to scope, or
   does it need a dedicated design session?

3. **Bug triage** — The 3 bugs in §A4 are verifiable and should be confirmed
   and filed regardless of direction chosen.

4. **Sequencing decision** — The two directions are not mutually exclusive.
   Direction A's passive safety net is the delivery mechanism that makes
   Direction B's sysadmin safety interlock possible. The question is which to
   build first: the delivery mechanism (A) or the config-domain knowledge (B)?
   Halbert's review argues A first ("the graph is good, the knowledge is good,
   the delivery is the gap"). The original integration handoff argues B's
   foundational indexing first (index the OS, wire search/memory/concepts, then
   build dependency edges). Both are defensible.

5. **Cross-reference with existing follow-ups** — The template follow-ups
   (F1–F7) in HANDOFF-HALBERT-TEMPLATE-FOLLOWUPS-2026-08-24.md are already
   scoped work items. This synthesis does not replace them — it contextualizes
   them. F2 (declarative scopes) and F5 (doc-aware concepts) are directly
   relevant to Direction B. F7 (knowledge index audit) is a safety item that
   should be done first regardless.

---

## Summary

Halbert's review is candid: across 7 sessions of real engineering work,
SourcePrep was available but not used — not once. The reason is not that the
tools are bad (the audit found a real concept conflict), but that the friction
model loses to grep for the 80% case. The fix is a delivery model shift from
active reference to passive safety net.

For the Halbert integration specifically, SourcePrep has the opportunity to
become something no other tool can be: the computer's structural self-awareness.
Config blast radius, operational memory, the WhyBrain — these are not developer
tools, they are the computer understanding its own body and history. The
passive safety net becomes a safety interlock in this context: the computer
that can't break itself without being warned.

The graph is good. The knowledge is good. The delivery is the gap. And the
domain (sysadmin) is where the delivery gap matters most.

---

## Validation Results — CoDRAG-side evidence review

**Date:** 2026-09-07
**Reviewer:** SourcePrep engineering session (foundational codebase research)
**Method:** Four parallel read-only investigations against the SourcePrep codebase
at `/Volumes/4TB-BAD/HumanAI/CoDRAG/`, cross-referenced with the live Halbert
`.sourceprep/AGENT_CONTEXT.md` and the Halbert config registry files.

Each claim from Halbert's review is marked **CONFIRMED**, **PARTIALLY
CONFIRMED**, **REFUTED**, or **SYMPTOM CONFIRMED / ROOT CAUSE DIFFERENT**.
Evidence includes file paths and line numbers in the SourcePrep codebase.

---

### Bugs (review Section 6)

#### Bug 6.1 — Focus areas leaking across projects

**Verdict: SYMPTOM CONFIRMED / ROOT CAUSE DIFFERENT FROM CLAIMED**

The symptom is real and directly observable. Halbert's
`.sourceprep/AGENT_CONTEXT.md` (lines 72-74) contains:

```
## Focus Areas
- docs/Phase136_Dogfood-fixes/README.md
- docs/Phase145_Pipeline-UI-Reliability/README.md
```

These are SourcePrep (CoDRAG) repository paths that do not exist in the Halbert
project. The leak is happening.

However, the claimed root cause — "focus areas stored daemon-wide rather than
per-project" — is **refuted by the code**. Focus areas (`included_paths`) are
stored per-project in `project.config` and routed by `project_id`:

- `src/prep/core/rules_generator.py:312-321` — `_get_current_included_paths`
  loads from a specific project's config via `require_project(project_id)`.
- `src/prep/api/routers/projects/crud.py:580-594` — the
  `/projects/{project_id}/included_paths` endpoint routes by `project_id`.
- `src/prep/services/project_helpers.py:718-758` — `mutate_global_scope`
  atomically updates `included_paths` for a single `project_id`.

**Likely actual cause:** The Halbert project's `included_paths` config was
populated with CoDRAG paths — either by a human setting them via the API/CLI
from the wrong working directory, or by a rules regeneration that auto-detected
the wrong `project_id` (the auto-detection chain in
`src/prep/mcp/server.py:727-742` checks `.sourceprep/project.json`, workspace
roots, CWD, and env vars — a CWD mismatch could route to the wrong project).

**Mitigation:**
1. **Immediate (data fix):** Clear the stale `included_paths` from the Halbert
   project config via `PUT /projects/{project_id}/included_paths` with an empty
   list.
2. **Defensive (code fix):** Add a validation check in
   `rules_generator.py:_write_volatile_context` that filters `included_paths`
   entries to those that resolve to real files within the project root before
   writing them to `AGENT_CONTEXT.md`. This prevents the symptom regardless of
   how stale paths enter the config.
3. **Root cause investigation:** Audit the project registry
   (`~/.local/share/sourceprep/projects/`) to confirm the Halbert project's
   `included_paths` and verify the `project_id` pointer in Halbert's
   `.sourceprep/project.json` is correct.

#### Bug 6.2 — Circular deps include documentation links

**Verdict: CONFIRMED**

`src/prep/core/atlas/generator.py:1884-1983` — `_compute_graph_stats`
accumulates `file_edges` from `trace_edges.jsonl` and
`trace_inferred_edges.jsonl` without filtering by edge kind or file extension.
Markdown files emit `references`/`links_to` edges (via
`engine/crates/prep-parser/src/markdown.rs:187,210`), which are treated as
dependency edges by the bidirectional cycle detector at lines 1973-1983.

Note: the separate audit analyzer
(`src/prep/core/audit/analyzers/circular_deps.py:15-31`) only checks
`kind == "imports"` and is mostly safe for `.md` files. The bug is specifically
in the **atlas generator's** cycle detection, not the audit analyzer.

**Mitigation:** Easy (~5 lines). In `_compute_graph_stats`, either:
- Restrict `file_edges` to `imports`/`import` edge kinds, or
- Exclude `Path(fp).suffix in {".md", ".rst", ".txt"}` from cycle detection.

#### Bug 6.3 — Hub files list includes external symbols

**Verdict: CONFIRMED (atlas generator only)**

`src/prep/core/atlas/generator.py:1915-1918` — `_compute_graph_stats`
increments `in_degree` for every edge target, including `ext:react`,
`ext:Path`, `ext:json`, `ext:Optional`. These are stored in `node_degrees`.
`_identify_hubs` (lines 2020-2028) returns the top entries from that
unfiltered dict.

Important: the **live `trace/hub_files` API** (`src/prep/core/trace/index.py:572-642`)
correctly filters `ext:` nodes, and the **audit hub analyzer**
(`src/prep/core/audit/analyzers/hub_bottlenecks.py:19-27`) limits itself to
`kind == "file"` nodes. The bug is only in the **atlas generator's** static
text output that gets written to `AGENT_CONTEXT.md`.

**Mitigation:** Easy (~5 lines). In `_compute_graph_stats` or `_identify_hubs`,
filter out entries where the key starts with `ext:` or the node kind is
`external_module`. Align the atlas hub detection with the already-correct live
API logic.

---

### Friction Model Claims (review Section 4)

#### Claim 4.4 — prep_impact defaults to max_hops=2, returns 219 dependents

**Verdict: PARTIALLY CONFIRMED**

- `src/prep/mcp_tools.py:206-219` — `max_hops` default is `2`. Confirmed.
- `src/prep/mcp/server.py:1776-1802` — the MCP layer also hard-caps
  `max_nodes=30` on the API call.
- `src/prep/api/routers/trace_routes/query.py:486-515` — the API route defaults
  `max_hops=2` and `max_nodes=30` (clamped to max 100).

The default `max_hops=2` is real. But the "219 dependents" number is
**inconsistent with the current hard cap of 30 nodes** — a default `prep_impact`
call cannot return 219 results. The 219 likely came from the atlas hub
in-degree count, not an actual `prep_impact` call. The reviewer's desire for a
`depth=1` default is reasonable, but the "overwhelming 219" is exaggerated for
the actual tool behavior.

**Mitigation:** Change the default `max_hops` to `1` in the MCP tool definition
(`mcp_tools.py:206-219`) and the server handler (`server.py:1776-1802`). Keep
`max_nodes=30` as the cap. Document the expand-to-deeper behavior.

#### Claim 4.5 — prep_search returns prose, not clickable anchors

**Verdict: CONFIRMED (for default mode)**

- `src/prep/mcp/server.py:938-1100` — `tool_search` calls
  `/projects/{project_id}/context` and builds a narrative prose string via
  `_to_markdown`.
- `src/prep/mcp/server.py:1589-1605` — `_format_context_response` returns
  `context` (prose), `chunks_used`, `total_chars`. It does not return the
  underlying chunk list with file/line anchors.
- `src/prep/mcp/server.py:4335-4366` — the `type='symbol'` path returns
  file/line/signature nodes, but this is a different tool path and still lacks
  `relevance_score` and `why_included`.

The default `prep_search` returns prose. The structured anchor format
`[{file, lines, relevance_score, why_included}]` is not available as the
default output.

**Mitigation:** Add a `format="anchors"` option to `prep_search` that returns
the structured chunk list with file paths, line ranges, relevance scores, and
a `why_included` field (from the retrieval pipeline's match reasoning). Keep
prose as the default for backward compatibility, but document the anchors mode
for agents that want grep-like precision.

#### Claim 4.6 — Cross-language trace graph

**Verdict: PARTIALLY CONFIRMED**

- `engine/crates/prep-graph/src/lib.rs:448-485` — `resolve_imports` builds a
  project-wide symbol table from all parsed languages.
- `engine/crates/prep-graph/src/lib.rs:515-518` — candidate extensions include
  `.py`, `.ts`, `.tsx`, `.rs`, etc.
- `engine/crates/prep-graph/src/lib.rs:685-697` — `try_resolve_import` can
  resolve an import to a file of a different language if the import string
  matches.
- `src/prep/core/inferred_edges.py:1-17, 44-47` — the `INFERRED_EDGES` stage
  looks for cross-language API calls, dynamic dispatch, and implicit
  dependencies via LLM augmentation.

The static graph builder CAN create cross-language edges when import strings
map to files of another language. But there is no dedicated cross-language
bridge for HTTP/REST, FFI (PyO3, PyO3, JNI), or runtime call boundaries — that
is left to the `INFERRED_EDGES` LLM stage, which is best-effort.

**Mitigation:** This is a feature gap, not a bug. The `INFERRED_EDGES` stage
partially addresses it. A dedicated cross-language bridge pass (detecting
FastAPI route definitions ↔ frontend fetch calls, PyO3 function exports ↔
Python imports, etc.) would be the most defensible feature to add. This is
significant work and should be scoped as a Phase, not a quick fix.

#### Claim 4.7 — 0 active concepts, 1242 seed, no digest

**Verdict: PARTIALLY CONFIRMED**

- `src/prep/services/concept_store.py:92-119` — concepts have `status` (`seed`,
  `active`, `archived`) and `kind` (`concept` vs `module_rationale`).
  `module_rationale`/`seed` is the default for auto-generated entries.
- `src/prep/mcp/server.py:2036-2066` — `tool_concepts` supports `get`, `save`,
  `questions`, `answer`, `approve`, `archive`. There is **no `digest` action**
  and no centrality-based ranking.
- `src/prep/mcp_tools.py:399-404` — the MCP input schema also omits any
  `digest`/centrality option.

The architecture is consistent with the claim. The exact 0/1242 counts are
project data (the concept store can report them via `get_stats` at
`concept_store.py:1251-1329`). No digest or centrality-ranked summary exists.

**Mitigation:** Add a `digest` action to `tool_concepts` that returns the top N
concepts/module-rationale entries ranked by anchor-file centrality (using the
trace graph's in-degree counts). This turns 1242 seeds into a 10-item briefing.

---

### Design Criticisms (review Section 3)

#### Criticism 3.1 — "ALWAYS call prep" mandate

**Verdict: VALID**

- `AGENTS.md:35` — `ALWAYS call prep (no arguments) at the START of every task.`
- `CLAUDE.md:375` — `**ALWAYS call prep (no arguments) at the START of every task**`
- `src/prep/core/rules_generator.py:626-632, 654-657` — the generator emits this
  unconditional text for `claude` and `universal` targets.

The mandate is unconditional and present in both rules files. The criticism
that it produces false engagement signals is valid.

**Mitigation:** Replace the unconditional mandate with a conditional rule in the
rules generator template: "Call `prep` when you're about to read or edit code
you don't fully understand, or before modifying a file with high dependent
count." This is a template change in `rules_generator.py`, not a code change.

#### Criticism 3.2 — Tool descriptions too expensive

**Verdict: PARTIALLY VALID**

Manual count of top-level descriptions only: ~2,305 chars across 6 tools (not
~3,000). Including parameter `description` fields (which repeat `project_id`
and document `task`, `role`, `scope`, `intent`, etc.), the full `tools/list`
payload is likely ~3,000+ chars. The criticism is directionally correct.

**Mitigation:** Tighten each top-level description to 2-3 sentences. Move
parameter details out of descriptions and rely on the `inputSchema` (which
agents can introspect). Consider a `prep_help(tool="...")` call for full
documentation.

#### Criticism 3.3 — Tool naming triple redundancy

**Verdict: VALID**

- `src/prep/mcp_tools.py:28, 96, 180, 228, 312, 385` — tool names are `prep`,
  `prep_search`, `prep_impact`, `prep_audit`, `prep_observe`, `prep_concepts`.
- Under the `prep` MCP server namespace, calls appear as
  `mcp_call_tool(server_name="prep", tool_name="prep_search")` — the `prep_`
  prefix is redundant.

**Mitigation:** This is a naming/branding decision, not a code bug. Renaming
would break existing agent configurations and documentation. If pursued, it
should be done as a deprecation cycle (accept both old and new names). Low
priority compared to the bugs and friction fixes.

#### Criticism 3.4 — AGENTS.md injection duplicated

**Verdict: PARTIALLY VALID**

- `AGENTS.md:1-86` — `<!-- prep-managed-start -->` block present.
- `CLAUDE.md:342-399` — same `<!-- prep-managed-start -->` block present.
- `.cursor/rules/prep.mdc:6-52` — same content with different markers
  (`# --- Prep-managed`).
- `.claude/skills/prep.md:1-17` — a **separate, shorter** skill file, NOT a
  duplicate of the managed block.

So it's 3 copies of the managed block (not 4), and the SKILL.md is not a
duplicate. The underlying issue — `_build_managed_content()` in
`rules_generator.py:514-779` is a single template that produces content for
multiple IDE targets — is real but is by design (each IDE reads a different
file).

**Mitigation:** Low priority. The duplication is a trade-off of the
multi-IDE support design. If context tax is a concern, tighten the managed
block content (it's already been trimmed in recent phases). The `@`-import
approach Halbert suggests only works for IDEs that support it (Claude Code
does; Cursor and Windsurf may not).

#### Criticism 3.5 — project_id routing instruction is noise

**Verdict: VALID**

- `src/prep/core/rules_generator.py:557-564` — emits
  `**ROUTING: When calling ANY SourcePrep tool, ALWAYS include project_id: "..." in the arguments.**`
- `src/prep/mcp_tools.py:16-19` — `_PROJECT_ID_PROP` description says
  "Auto-detected from workspace root if omitted."
- `src/prep/mcp/server.py:727-742` — `_resolve_project_id()` has a 9-step
  auto-detection chain.

The instruction is redundant in the common case and contradictory to the
schema description.

**Mitigation:** Change the routing instruction to conditional: "Include
`project_id` only if auto-detection fails (multiple projects registered, or
working outside the project root)." Or remove it entirely and only surface it
when auto-detection actually fails.

#### Criticism 3.7 — Audit output needs triage guidance

**Verdict: PARTIALLY VALID**

- `src/prep/core/audit/models.py:19-32` — `Finding` already has
  `suggested_action`, `priority` (P0-P3), `effort` (small/medium/large), and
  `state`.
- `src/prep/mcp/server.py:2373-2376` — the MCP output surfaces `severity`,
  `title`, and `action` (from `suggested_action`).
- But it does NOT expose `priority`/`effort` in the MCP `top_findings` payload,
  and does NOT use the four-bucket triage vocabulary
  (`fix-now`/`fix-soon`/`monitor`/`accept-risk`).

There IS action guidance in the data model — it's just not fully surfaced in
the MCP output and doesn't use the requested vocabulary.

**Mitigation:** Add `priority` and `effort` to the MCP `top_findings` payload.
Map the existing `priority` (P0-P3) to the triage vocabulary: P0 = `fix-now`,
P1 = `fix-soon`, P2 = `monitor`, P3 = `accept-risk`. This is a presentation
change in `server.py:2373-2376`, not a data model change.

---

### Summary Validation Table

| Item | Review Claim | Verdict | Fix Difficulty |
|------|-------------|---------|----------------|
| Bug 6.1 | Focus areas leak across projects | Symptom confirmed, root cause different | Data fix + ~10 line validation check |
| Bug 6.2 | Circular deps include docs | Confirmed | Easy (~5 lines) |
| Bug 6.3 | Hub list includes external symbols | Confirmed (atlas only) | Easy (~5 lines) |
| 4.4 | prep_impact defaults too deep | Partially confirmed (max_hops=2 yes, 219 dependents no — capped at 30) | Easy (change default) |
| 4.5 | prep_search returns prose | Confirmed (default mode) | Medium (add anchors format) |
| 4.6 | Cross-language trace | Partially confirmed (import-string matching yes, FFI/HTTP no) | Hard (new bridge pass) |
| 4.7 | No concepts digest | Confirmed | Medium (add digest action) |
| 3.1 | "ALWAYS call prep" mandate | Valid | Easy (template change) |
| 3.2 | Tool descriptions too long | Partially valid (~2,305 top-level, ~3,000+ with params) | Easy (tighten text) |
| 3.3 | Tool naming redundancy | Valid | Low priority (breaking change) |
| 3.4 | AGENTS.md duplicated 4x | Partially valid (3 copies, SKILL.md is separate) | Low priority (by design) |
| 3.5 | project_id routing noise | Valid | Easy (make conditional) |
| 3.7 | Audit needs triage guidance | Partially valid (data model has it, MCP output doesn't surface it fully) | Easy (presentation change) |

---

### Mitigation Plan — Prioritized

#### Phase 1: Quick wins (bugs + low-effort fixes)

These are verifiable, low-risk, and can be done immediately:

1. **Fix Bug 6.2** — Filter `.md`/`.rst`/`.txt` from atlas cycle detection
   (`generator.py:1884-1983`). ~5 lines.
2. **Fix Bug 6.3** — Filter `ext:`/`external_module` from atlas hub detection
   (`generator.py:1915-1918, 2020-2028`). ~5 lines.
3. **Fix Bug 6.1 (data)** — Clear stale `included_paths` from Halbert project
   config. Add validation check in `rules_generator.py` to filter non-existent
   paths. ~10 lines.
4. **Fix Criticism 3.5** — Make `project_id` routing instruction conditional in
   the rules generator template. ~5 lines.
5. **Fix Criticism 3.7** — Surface `priority`/`effort` in MCP audit output, map
   to triage vocabulary. ~15 lines in `server.py`.

#### Phase 2: Friction model improvements

6. **Fix Claim 4.4** — Change `prep_impact` default `max_hops` to `1`.
   ~5 lines across `mcp_tools.py` and `server.py`.
7. **Fix Criticism 3.1** — Replace "ALWAYS call prep" with conditional rule in
   the rules generator template.
8. **Fix Claim 4.7** — Add `digest` action to `prep_concepts` with centrality
   ranking. Medium effort.
9. **Fix Claim 4.5** — Add `format="anchors"` option to `prep_search`. Medium
   effort.

#### Phase 3: Strategic features (require design)

10. **Passive safety net** (review Section 2) — Pre-edit injection, post-edit
    validation, stale-observation surfacing. This is the category shift. Requires
    delivery mechanism design (MCP notifications? IDE hooks? file-watcher
    daemon?). See the open questions in Direction A above.
11. **Cross-language bridge pass** (Claim 4.6) — Detect HTTP/REST route
    definitions ↔ frontend fetch calls, FFI boundaries. Significant work.
12. **Diff-aware returning-agent mode** (Claim 4.3) — `prep_diff(since=<date>)`
    returning changed files, hubs touched, stale observations, new cycles.

#### Deferred / low-priority

13. **Tool naming** (Criticism 3.3) — Renaming is a breaking change. Defer.
14. **AGENTS.md consolidation** (Criticism 3.4) — Multi-IDE duplication is by
    design. Defer unless context tax becomes critical.
15. **Tool description tightening** (Criticism 3.2) — Worth doing but low ROI
    compared to the bugs and friction fixes.

---

### Ontological Research — SourcePrep Architecture Answers

Halbert's research document (RESEARCH-UNIFIED-SYSTEM-ONTOLOGY-2026-09-07.md)
asks the SourcePrep team 4 direct questions in Section 6. The foundational
research answers them:

**Q1: Does SourcePrep support cross-project edges?**
**No.** Trace edges are scoped to a single project. Node IDs carry no project
namespace (`src/prep/core/ids.py:22-31`). All ingestion and query APIs require
a single `project_id`. The `ingest_external_edges` endpoint validates that
source/target nodes exist in the loaded `TraceIndex`
(`src/prep/api/routers/trace_routes/query.py:677-682`), which only contains
nodes for one project. Cross-project edges would require architectural changes.

**Q2: Can SourcePrep handle non-file nodes?**
**Not natively.** `TraceNode` requires `file_path: str` for every node
(`src/prep/core/trace/models.py:43-62`). Non-file concepts are represented as
`external_module` with `file_path=""` (`src/prep/core/trace/builder.py:193-201`).
There is no "runtime state" or "discovery" node kind. The system is
fundamentally file-anchored. Discoveries (running services, network interfaces)
could be shoe-horned in as `external_module` nodes, but there is no API to
create arbitrary non-file nodes.

**Q3: Can SourcePrep handle live state changes?**
**Not efficiently for frequent changes.** The embedding index is content-hash
incremental (`src/prep/core/index.py:512-535`), but the trace graph re-parses
everything on each build (`src/prep/core/trace/builder.py:263, 378-388`). The
`changed_paths` parameter exists in `TraceBuilder.build` but is not wired into
the build worker. The file watcher triggers a full project build, not a diff
(`src/prep/core/watcher.py:388-432`). For config files (relatively few, changing
infrequently), this is acceptable. For discoveries (services starting/stopping
frequently), it is not.

**Q4: Would the SourcePrep team accept discovery nodes as first-class?**
**This requires a product decision.** The current architecture is file-anchored
by design. Adding a non-file node type would require changes to the node schema,
the graph builder, the trace index, the impact analysis, and the audit
analyzers. The federated approach (Option C from Halbert's research —
SourcePrep for config+code, discoveries as external references via
`external_module` nodes) is the cheapest path and requires no SourcePrep
architectural changes, only a convention for how Halbert seeds
`external_module` nodes and edges.

**Additional finding — External edges API:**
The `POST /projects/{project_id}/trace/external-edges` endpoint
(`ingest_external_edges`) accepts custom edges with free-form `kind`, `origin`,
and `metadata`. Edges participate in impact analysis BFS. However:
- `kind` is free-form (no enum enforced).
- Source/target must be existing nodes in the same project.
- `prep_impact` filters out `ext:` nodes in its final output
  (`src/prep/mcp/server.py:1811-1814`), so impact is only useful if the source
  of the external edge is a project file.
- The API is single-project only.

This means Halbert's config-to-discovery edges CAN be pushed into SourcePrep's
graph today, as long as both endpoints are represented as nodes in the same
project. Config files are already file nodes. Discoveries would need to be
seeded as `external_module` nodes (with `file_path=""`) before edges can be
created between them and config files.

---

*End of handoff. Validation complete. See
RESEARCH-UNIFIED-SYSTEM-ONTOLOGY-CODRAG-2026-09-07.md for the follow-on
research request.*

---

## Addendum v2 — Halbert-side review (2026-09-08)

Second pass, after finding branch `phase151-halbert` (worktree
`.claude/worktrees/phase151-halbert`, 19 commits ahead of main, **unmerged**,
does not touch these two handoff docs). Read `docs/Phase151_Halbert-Feedback/
{DESIGN,RESULTS,HOOK_EXPERIMENT,REQUEST-TO-HALBERT}.md` on that branch first;
they supersede most of this doc's Phase 1–2 mitigation plan and part of
addendum v1.

### 0. Corrections to addendum v1 (same day)

| v1 claim | Status | What is actually true |
|---|---|---|
| Bug 6.1 = dangling `project.json` pointer, id unregistered | **Wrong** | `aaa78a44` is registered, mode `embedded`, index lives in the repo's own `.sourceprep/` (which is why it is absent from `~/.local/share/sourceprep/projects/`). Root cause was the dashboard's Knowledge Scope `localStorage` cache, unkeyed by project — fixed on the branch (`258a4951`, hardened in `e96d27c7`); write-path validation added; data cleaned. Closed. |
| Phase 1 discovery seeding blocked (no node API) | **Superseded** | `POST /projects/{id}/trace/external-nodes` (`7e7de78e`) upserts non-file nodes; convention `kind="discovery"`, ids `discovery:service:nginx`; cross-layer impact proven by test. Option D (discoveries as synthesized files) is now an *alternative*, not a necessity. |
| Build a Claude Code PreToolUse hook | **Already built** | `GET /projects/{id}/pre-edit-brief` + `tools/prep_pre_edit_hook.py` (`a2cb7ea8`). Dogfood week starts only after merge + daemon restart. |
| Verify only against `735a592e` | **Incomplete** | Halbert has **two** live projects: code `aaa78a44` (embedded, repo) and host `735a592e` (standalone, `~/.local/share/halbert/sourceprep`, globs `host/**/*` + `knowledge/**/*.md`). Both are targets. |
| `MagicMock/` in the registry dir | Stands (May 2026 fixture leak, low priority) | |

Items v1 §3 (memory ownership) and §4 (trust boundary) stand and are
sharpened below; nothing on the branch addresses them.

### 1. Merge order

Nothing in Direction B can proceed against main: the external-nodes
endpoint, the impact filter fix (`8fae24ec` — the Phase 83 filter had been
a no-op since it shipped), the reset allowlist for ingestion artifacts, and
the pre-edit endpoint all live on `phase151-halbert`. **Step 1 is merging
that branch and restarting the daemon.** Until then Halbert should not wire
against the new endpoints.

### 2. The secrets gate has a hole the branch's gate table does not cover

RESULTS §4 defines the gate as: Halbert stages a filtered tree; SourcePrep
adds pre-embed detection later; **no query-side redaction**. Verified facts
that change the picture:

- **The daemon's every model slot (small, large, code, coordinator) is a
  `:cloud`-suffixed tag on the localhost Ollama endpoint.** SourcePrep
  recognises the tag (`llm_client.py:48`) but only for concurrency and
  proxy handling, never as a refusal. The `system_config` profile leaves
  `enrichment`, `group_reasoning` and `clustering` **on**; the host project
  only defers them (`deepEnrichment: manual`). One manual "deep enrichment"
  click sends staged host content to a cloud vendor. This is the SourcePrep
  twin of Halbert's open SEC-15 (locality inferred from endpoint URL, not
  tag).
- **Pre-LLM redaction is off by default.** `redact_secrets_in_content` runs
  only when the admin policy's `redact_patterns` is non-empty
  (`team_config.py:198` default `[]`, gated at `llm_client.py:727`).
  `sanitize_output` on the search path strips fences/unicode/URLs, not
  secrets.
- **Halbert's staging is redacted today** (`redact_host` defaults True and
  the setup CLI never overrides it; `_stage_one_file` runs `redact_text()`).
  But the docstring records a planned **Task 4: stage the private host
  project unredacted** and rely on Halbert's `mcp_response()` egress
  boundary. That boundary covers Halbert's MCP server only. It does **not**
  cover SourcePrep's own `prep_search` (served to Claude Code/Cursor
  directly) or SourcePrep's LLM stages. **Task 4 is incompatible with the
  RESULTS §4 gate as written.** Decide one of: (a) keep staging redacted
  (current default) and drop Task 4; (b) land pre-embed detection **and** a
  host-scope local-only model rule before Task 4.
- **An OpenRouter API key is stored in plaintext in
  `~/.local/share/sourceprep/prep_settings.db`, mode 0644.** Rotate it,
  chmod 600 the settings and registry DBs, and move keys to keychain/env.

Add two rows to the gate table:

| Rule | Behavior |
|---|---|
| Host-scope LLM stages are local-only | Reject any model tag ending `:cloud` and any provider outside a local allowlist for projects with the `system_config` profile; never infer locality from URL. Fail closed. |
| Redact again on SourcePrep's MCP response for host-scope projects | Cheap, deterministic, and the only control that survives a staging bug. Halbert already has the shared `redact_result` core; SourcePrep can call the same patterns. |

### 3. Memory ownership (v1 §3, unchanged)

Halbert's operational memory is the Haloysius memory_v2 ledger. `prep_observe`
and `prep_concepts` over the host project must be a file-anchored
**projection** pushed from the ledger, never authored first in SourcePrep.
This answers CR6 for those two stores: additive as an index, not a source of
truth.

### 4. Answers Halbert can give REQUEST-TO-HALBERT now

- **CR2 / §2.3 discovery fields.** `Discovery` already carries `id`, `type`,
  `name`, `severity`, `status`, `status_detail`, `source`, `last_scanned`,
  `config_path`, `related_to`, `group_key`. Put identity + `config_path` +
  `source` + `related_to` on the node; keep `data` (large, volatile) and
  `actions` (executable) **off** the node — a search index must not carry
  executable actions. Free-form `metadata` is sufficient; no `node_kind`.
- **R1 / R7 shortcut.** The per-discovery config link already exists as
  `Discovery.config_path`, but only 4 of 26 scanners set it (sharing,
  backup, container, network). R7 is therefore not a new sidecar format: it
  is "every scanner populates `config_path`/`related_to`", and the
  cross-layer edges are generated from emitted discoveries
  (`discovery:<id> depends_on file:<config_path>`), which also gives the
  reverse-traversal direction `prep_impact` needs (RESULTS §3 finding 2).
- **CR1.** Keep two projects. Re-index cost is not the constraint (measured
  0.09 s); the security posture is: the code project's context reaches
  cloud agents, the host project's content must not. Code→config edges
  (R6) wait.
- **Blast radius.** `findings/blast_radius.py` uses the local
  `ConfigEdgeExtractor` only (shallow, direct dependents) although
  `sourceprep_client.get_impact` exists. After merge: prefer the daemon's
  impact when healthy, fall back to the local extractor. That is B7's
  pre-edit interlock for Halbert; deliver findings through the existing
  findings API and bell.

### 5. Smaller items

- `prep_impact` advertises a `direction` param the handler ignores
  (RESULTS §3). Fix the schema or the handler; Halbert pushes
  `depends_on` edges either way.
- Research doc §1.1 "config-only project is `degraded`": external edges and
  nodes now merge into the index on both engine paths, but the Rust path
  returns the engine's own status early (`trace/index.py` ~242). Verify
  `counts.edges` includes ingested edges there, else the host project is
  flagged degraded forever.
- Tool rename (3.3): Halbert is the only consumer; rename without a
  deprecation cycle.
- Never write model names in these docs (founder directive); refer to
  slots and tags.

### 2a. Evidence: the cloud path has already been exercised on the host project

Verified 2026-09-08 from the daemon's own stores (no host content was read):

| Source | Fact |
|---|---|
| `prep_pipeline_history.db` | Host project `735a592e`: `deep_enrichment` completed 3×, `finalize` 3× (all 2026-08-25). |
| `prep_token_telemetry.db` | Host project: **85 calls to a `:cloud`-suffixed tag** (tasks: enrichment 31, clustering 30, atlas 18, structural 6) and 21 calls to a local MLX tag, 2026-08-25. |
| Index dir artifacts | `atlas_segments/seg_host.json`, `trace_augmented.jsonl`, `documents.json` all reference `host/etc/ssh/…` and `Library/LaunchDaemons/…`, so the `host/` scope was inside the enriched corpus, not only `knowledge/`. |
| Staged tree today | 40 files (`etc/hosts`, `etc/ssh/*`, launchd plists). No credential values present; `redact_text()` covers key-named values, PEM blocks, JWTs and URL-embedded credentials. Exposure so far is structural (services, ssh policy, hostnames), not secrets. |
| Stage groups | `FAST_SYNC_STAGES` = structural, inferred_edges, catalogue, validation, knowledge. For `system_config` inferred_edges is off and catalogue is disabled, so **fast sync is LLM-free**; embeddings are a local model. `DEEP_ENRICHMENT_STAGES` = enrichment, group_reasoning, clustering — **that is the cloud path.** |
| `scripts/rebuild_sourceprep_unredacted.py` (main; hardened on `worktree-sec-1-one-door`, `b2e69190`) | Stages `host/` with `redact_host=False`, fast-sync only. Its egress checks probe Halbert's own secret tier (`being_config`) and **never inspect the daemon's model slots**. An unredacted rebuild followed by one manual deep enrichment sends raw host config to a cloud vendor with no control in the path. |

Conclusion for the gate: the RESULTS §4 table protects the *embedding index*
from credentials. It does not protect the *enrichment path*, which has
already carried host content off-machine once. The two added rows in §2
(host-scope local-only rule, fail closed on `:cloud` tags; response-side
redaction) are prerequisites for any further deep enrichment of the host
project, and `rebuild_sourceprep_unredacted.py` must additionally refuse to
run unless the daemon's slots pass that rule.

### 2b. Status: the locality rule is built (branch `feat/host-llm-locality`)

The first of the two gate rows added in §2 is implemented, with tests, on
branch `feat/host-llm-locality` (worktree `.claude/worktrees/host-llm-locality`,
off main, unmerged). See `docs/MODEL_LOCALITY_GATE.md`.

| Piece | Where |
|---|---|
| Locality rule (provider AND no `cloud` tag segment AND loopback; unknown fails closed) | `src/prep/core/model_locality.py` |
| Opt-in switch `admin_policy.model.require_local_models` | `src/prep/core/team_config.py` |
| Per-call refusal, first statement of `generate()`, outside the swallowing DLP block | `src/prep/core/llm_client.py` |
| Preflight over the daemon's configured slots, embedding included | `find_nonlocal_slot_targets` |
| Group refusal for `deep_enrichment` and `finalize` | `src/prep/services/pipeline/orchestrator.py` |

Verified against the live daemon config: with the requirement on, all four
enabled generation slots are reported and the embedding slot is not. 96 tests
pass across the touched areas; ruff and mypy deltas versus main are zero. The
four pre-existing failures in `tests/test_llm_client_request_gate.py` are red
on main too and are unrelated.

**Halbert enables it** by writing `.sourceprep/team_config.json` in the host
project root (`~/.local/share/halbert/sourceprep`) with
`admin_policy.model.require_local_models: true`. Doing so will block deep
enrichment and finalize for that project until a local slot is configured —
which is the intent, and is why the file is Halbert's to write rather than
something this branch does for it.

**Still open from §2:** response-side redaction for host-scope projects,
pre-embed secret detection, the plaintext API key in the 0644 settings DB, and
the decision on Task 4 (unredacted staging). The gate governs which model may
be called, not what is sent to it.
### 2c. Status: pre-embed secret detection is built (branch `feat/pre-embed-secret-scan`)

The Phase 151 RESULTS §4 gate listed "SourcePrep adds pre-embed detection" as a
follow-up, and made it the condition for indexing a real host tree. It is now
implemented, with tests, on branch `feat/pre-embed-secret-scan` (worktree
`.claude/worktrees/pre-embed-secrets`, off main, unmerged, independent of the
locality branch). See `docs/PRE_EMBED_SECRET_SCAN.md`.

Content is scanned before it is embedded or stored, in all three paths that
produce a document: the truncated large-file summary, the file synopsis meta
chunk, and the main chunk loop. The synopsis is included because it is derived
from file content and can carry a secret out of a chunk that was itself
dropped. `admin_policy.data.index_secret_scan` selects `off` (default),
`redact` or `skip`; an unrecognized value is treated as `skip` and logged.
A build that matched records one `secret_detected` audit event naming the files
and the chunks dropped.

Verified: the 42 test files touching the index, team config or the sanitizer
produce the same 8 failures on this branch as on main. The default-off path is
pinned by a test that asserts the secret **is** stored, so the exposure cannot
be closed by accident and reopened unnoticed.

**Remaining from the §2 and RESULTS §4 gate rows:**

| Item | State |
|---|---|
| Host-scope local-only model rule | Built (§2b) |
| Pre-embed secret detection | Built (this section) |
| `never_send_globs` extended with an OS-index profile | Open |
| Response-side redaction for host-scope projects | Open — the two branches reduce its urgency but do not replace it, since neither covers content already in an index built before they land |
| Plaintext API key in the 0644 settings DB | Open — rotation is the founder's to do |
| Task 4 (unredacted staging) | Open — a founder decision, and incompatible with the gate as written unless both branches land first |

### 2d. Status 2026-09-09: verified live, gaps found in review closed

Everything in §2b and §2c is merged to main and now running in the daemon.
A "working as designed and wired up" review against the live system found
and closed three things the test suite could not see:

| Finding | Fix |
|---|---|
| The daemon predated the merge, so nothing merged was live | Restarted through `scripts/daemon_watchdog.sh` (needs a second signal: uvicorn waits forever on dashboard SSE connections) |
| The knowledge index is a second embedding path and was not scanned | `KnowledgeIndex.build` now runs the same scan over its derived summaries; the build manager hands it the project root |
| A gate refusal reached the API as `409 PIPELINE_UP_TO_DATE` ("try Force Reset") | Orchestrator records the reason; deep, finalize, single-stage and resume routes answer `403 MODEL_LOCALITY_BLOCKED` with it |

Live proof: an unknown project answers 404; a throwaway project with
`require_local_models: true` is refused with all four cloud-tagged slots
named in the daemon log; in-process against the real registry the host
project is blocked on both gated groups and the code project is not. The
host project's policy file is written (`require_local_models: true`,
`index_secret_scan: skip`). The six "structural" cloud calls in the Aug-25
telemetry are explained: the telemetry stamps the *active stage* on every
model call, and the structural worker itself makes none.

Still open: rotate the plaintext API key in the 0644 settings DB; rebuild
the host index so the scan applies to what is already stored; `never_send_globs`
OS profile; response-side redaction.
