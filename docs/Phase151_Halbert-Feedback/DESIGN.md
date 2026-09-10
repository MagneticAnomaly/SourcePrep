# Phase 151 — Halbert Feedback Cycle: Fixes + Federated Prototype

**Date:** 2026-09-07
**Status:** Design approved by founder; implementation plan to follow
**Inputs:**
- `.handoff/HANDOFF-HALBERT-FEEDBACK-SYNTHESIS-2026-09-07.md` — Halbert's 7-session SourcePrep review, synthesized into Directions A/B, with the SourcePrep-side validation section (every claim verdicted against code with file:line evidence)
- `.handoff/RESEARCH-UNIFIED-SYSTEM-ONTOLOGY-CODRAG-2026-09-07.md` — the unified-ontology research request (CR1–CR6), the four architecture constraints, and the federated-vs-unified path analysis
- `.handoff/HANDOFF-HALBERT-TEMPLATE-FOLLOWUPS-2026-08-24.md` — F1–F7 scoped follow-ups; F7 (knowledge index audit) is a safety item

---

## 0. Founder decisions (recorded 2026-09-07)

Three purpose questions were put to the founder; all three answers match the recommended options:

1. **Halbert's role: testbed + prototype.** Mine Halbert's feedback for the
   generalizable product gaps (Direction A — friction, tool design, safety net)
   and ship those as SourcePrep roadmap work. Halbert-specific integration
   (config trees, discovery nodes) proceeds at prototype level via existing
   APIs and conventions, staying on Halbert's side of the fence.
2. **Delivery model: active-first + hook experiment.** Polish active use now;
   build ONE cheap injection as an experiment (a Claude Code PreToolUse hook).
   Commit to the passive-safety-net category shift only after seeing whether
   the hook actually changes agent behavior.
3. **Milestone: fixes + prototype proven.** Quick wins shipped and committed;
   federated prototype demonstrates one cross-layer query; secrets/redaction
   gate documented. Roughly 1–2 working sessions of scope.

## 1. Scope & positioning

**This cycle is:** validated bug fixes, rules-template hygiene, a
no-architectural-change federated prototype that proves (or breaks) the
discovery-node convention, and one opt-in hook experiment.

**This cycle is not:** passive-safety-net infrastructure, config tree-sitter
grammars (F4), a `node_kind` schema change, cross-project edges, a
cross-language bridge pass, or incremental trace builds. All deferred until
prototype data exists.

**Positioning note (from review §5):** the rules templates shift from
"call prep at the start of every task" toward "call prep before modifying
code you don't fully understand, especially hub files." The hook experiment
(§6) is the mechanism that eventually makes this automatic.

## 2. Step 0 — Land the working tree

The pre-existing uncommitted changes (`scripts/dev.sh`,
`src/prep/api/routers/projects/models.py`, `search.py`, `src/prep/core/index.py`,
`src/prep/dashboard/vite.config.ts` — the 2026-09-06 dogfood-loop tooling)
overlap files this phase touches. They must be reviewed, understood, and
committed **before** Step 1 begins, so quick-win fixes start from a clean tree.
We do not commit blind: inspect the diff first, confirm it is the dogfood-loop
tooling described in `tools/dogfood_report.py`-related work, then commit as its
own logical unit.

## 3. Step 1 — Quick-wins batch (~40 lines, evidence-backed)

Every item below is backed by the validation section of the synthesis handoff,
with file:line evidence and a verdict. These ship regardless of strategic
direction.

| # | Fix | Where | Test |
|---|-----|-------|------|
| 1 | Atlas cycle detection: exclude doc endpoints — restrict to `imports` edge kinds or exclude `.md`/`.rst`/`.txt` | `src/prep/core/atlas/generator.py:1884-1983` (`_compute_graph_stats`) | Unit test: a fixture with a `.md` cross-reference produces 0 cycles; a real import cycle still produces 1 |
| 2 | Atlas hub detection: filter `ext:` / `external_module` entries, aligning with the already-correct live trace API (`trace/index.py:572-642`) and audit analyzer | `src/prep/core/atlas/generator.py:1915-1918, 2020-2028` | Unit test: hub list contains no `ext:` keys; real hubs survive |
| 3 | `included_paths` validation: before writing AGENT_CONTEXT.md, filter entries that do not resolve to real files within the project root (defends Bug 6.1's symptom regardless of how stale paths enter config) | `src/prep/core/rules_generator.py` (`_write_volatile_context`) | Unit test: out-of-root / nonexistent paths are dropped |
| 4 | Halbert data fix: clear the stale `included_paths` (the CoDRAG paths) from the Halbert project's stored config; while in there, diagnose whether the stored config itself contains them (data-entry root cause) or they were injected at generation time (project_id-resolution root cause). This settles Bug 6.1's root cause with evidence. | daemon project registry (`~/.local/share/sourceprep/projects/`) | Observation of stored config before/after; result recorded in the results doc |
| 5 | `project_id` routing text: make conditional — "include only if auto-detection fails" | `src/prep/core/rules_generator.py:557-564` | Golden-text check on generated block |
| 6 | "ALWAYS call prep" mandate → conditional rule ("call prep when about to read or edit code you don't fully understand, or before modifying a high-dependent file"); then regenerate this repo's own CLAUDE.md/AGENTS.md managed blocks. Daemon restart before regeneration (no hot reload). | `src/prep/core/rules_generator.py:626-632, 654-657` | Golden-text check; manual verify of regenerated repo files |
| 7 | `prep_impact` default `max_hops` 2→1 (keep `max_nodes=30` cap; document expand behavior) | `src/prep/mcp_tools.py:206-219`, `src/prep/mcp/server.py:1776-1802`, API default in `trace_routes/query.py:486-515` | Unit test: default call returns direct dependents only; `max_hops=2` still available |
| 8 | Audit output: surface `priority` and `effort` in MCP `top_findings`; map P0–P3 → `fix-now`/`fix-soon`/`monitor`/`accept-risk` | `src/prep/mcp/server.py:2373-2376` | Unit test on payload shape + mapping |

**Quality bar:** each fix lands with a pytest test (`.venv/bin/pytest`);
atlas fixes must not mock the seam under test (full import chain where
practical). `ruff check src/` and `mypy src/` clean. One commit per logical
unit, no push, no co-author trailers.

## 4. Step 2 — Federated prototype (synthetic tree, no real host data)

**Setup:** a test project containing a staged synthetic config tree — fake
systemd units, an nginx.conf, an fstab — with zero real secrets. Halbert's
real tree is NOT indexed in this phase.

**Prototype sequence:**

1. **Node-seeding question first.** The external-edges API validates that
   source/target nodes exist in the loaded TraceIndex, and the validation
   found *no API to create arbitrary non-file nodes* — `external_module`
   nodes are built by the trace builder from imports, not ingested. So
   prototype step 0 answers: how do discovery nodes get created at all?
   - If an ingestion path exists (undocumented or via a builder convention),
     use it.
   - If not: the minimal addition is a small node-upsert endpoint
     (API-only, no schema change — nodes seeded as `external_module` with
     `file_path=""` and a naming convention like `discovery:service:nginx`).
     **This is the single approved deviation from "no SourcePrep changes"**;
     it is flagged to the founder before being added. Note it in the results
     doc.
2. Seed 5–10 discovery nodes (`discovery:service:nginx`,
   `discovery:network:en0`, …) and push config→discovery edges
   (`kind: "configures"`) via `POST /projects/{project_id}/trace/external-edges`.
3. **Blast-radius test (the known blocker):** `prep_impact` filters `ext:`
   nodes from its final output (`src/prep/mcp/server.py:1811-1814`), which
   would hide discovery nodes from blast radius. Confirmed empirically →
   fix with a check that allows `external_module` nodes with incoming edges
   from file nodes to appear in impact output (~small).
4. **Measure config-only re-index time** for the merged code+config project
   (the CR1 data point). Decision rule recorded in the research doc: <10 s
   for a realistic tree means full re-parse is acceptable and incremental
   trace rebuild (CR4 / `changed_paths` wiring) stays deferred.
5. **Optional if budget allows:** run `INFERRED_EDGES` on the config-only
   project and score config→service mappings against the known synthetic
   ground truth. Per CR5, curated mapping tables are the primary mechanism
   and LLM inference is secondary; this run is evidence for the research
   doc, not the plan of record.

**Success criterion:** one demonstrated cross-layer query — "edit this
config → impact shows the affected service and its dependents" — captured
as a transcript in the results doc.

## 5. Step 3 — Secrets gate (hard gate, deliverable of this cycle)

Before any *real* host indexing (Halbert's tree, not synthetic):

1. Verify `detect_secrets` runs on the embedding path for arbitrary text
   (not just known code file types).
2. Define redaction behavior for an OS-scope index (what is dropped, what
   is redacted, what is indexed as-is; where the boundary is for
   `/etc/shadow`, env files, private keys).
3. Write both up in this phase's results doc.

The prototype runs synthetic precisely so this gate does not block it — but
the gate itself is a deliverable. **No real config tree enters any index
until the gate document exists and is reviewed.** A credentials-exposure
surface in a search tool is the kind of bug that ends the Halbert experiment
permanently.

## 6. Step 4 — Hook experiment (one opt-in branch, not the product)

A Claude Code `PreToolUse` hook (matching Edit|Write) that:

1. Calls a daemon endpoint for a one-line pre-edit brief on the target
   file: hub status (direct dependent count), constraint concepts anchored
   to it, and direct dependents.
2. Injects that brief into the session (exact mechanism — hook
   `additionalContext` vs. decision feedback — is an implementation detail
   to verify while building; the endpoint is the durable part and is
   runtime-agnostic).

Built as an opt-in branch, dogfooded in this repo for ~1 week, then decided
with data: does the injection change agent behavior usefully, or is it
noise? The passive-safety-net category shift (pre-edit, post-edit,
stale-observation surfacing) graduates to its own phase only on a positive
answer. A "quiet mode" for noisy cases is part of the experiment's
observations, not a built feature.

## 7. Explicitly deferred

| Item | Why deferred |
|------|--------------|
| Tool renaming, `prep_` prefix drop (3.3) | Breaking change; low priority per validation |
| ~~AGENTS.md consolidation across IDEs (3.4)~~ | **No longer deferred.** Halbert's 2026-09-10 feedback measured the managed block at 4-6x the project's own rules; shipped as the pointer profile — see `POINTER_PROFILE.md`. |
| Tool description tightening (3.2) | Low ROI this cycle |
| `digest` action for `prep_concepts` (4.7), `format="anchors"` for `prep_search` (4.5) | Next cycle's active-UX work; medium effort, keeps this cycle bounded |
| Tree-sitter config grammars (F4) | Halbert's edge extractor covers today's need |
| `node_kind` field on `TraceNode` (CR2) | Only if the `external_module` convention proves too lossy in the prototype |
| Cross-project edges (CR1 architecture), incremental trace builds (CR4) | Architectural changes gated on prototype data |
| Cross-language bridge pass (4.6) | Phase-scale work; the Phase-1 prototype informs its priority |

## 8. Testing & validation approach

- `.venv/bin/pytest` (never system python); async tests use asyncio_mode=auto.
- Atlas/impact fixes: at least one test exercises the real seam without
  mocking it (Phase 112 Fix 8 lesson).
- Live validation protocol: restart the daemon before any live behavior check
  (no hot reload — stale in-memory code silently passes validation).
- Dogfooding: any surprising MCP tool behavior during the work is recorded via
  `prep_observe(action="save", category="bug", content="dogfood: …")`.
- Each prototype measurement lands in `docs/Phase151_Halbert-Feedback/RESULTS.md`
  alongside transcripts.

## 9. Deliverables

- `docs/Phase151_Halbert-Feedback/DESIGN.md` (this document)
- `docs/Phase151_Halbert-Feedback/RESULTS.md` — prototype measurements,
  Bug 6.1 root-cause diagnosis, secrets-gate write-up, hook experiment notes
- Quick-win commits (one per logical unit) + prototype code
- A request doc for the Halbert session covering the Halbert-side homework
  (scanner→config mapping audit, config registry expansion) — written here,
  executed there

**Out of scope for this phase's commits:** pushing to origin (explicit
deploy/push signal required, as always).

---

## Self-review notes

- No placeholders or TBDs; the node-upsert deviation (§4.1) is a flagged
  conditional, not a gap.
- Consistency: §0 decision 2 (active-first) matches §6 (hook is an
  experiment, not a commitment) and §7 (anchors/digest deferred).
- Scope: two working sessions by design; §4.5 is explicitly optional to
  keep the bound.
- Ambiguity check: the secrets gate applies to *real* host trees only;
  the synthetic prototype is exempt by design and that is stated twice.