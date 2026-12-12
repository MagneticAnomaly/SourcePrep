# Handoff: Docs Site (docs.sourceprep.io) — Technical Copy Review

**Date:** 2026-10-31 (initial pass completed 2026-11-01 — see §0)
**Repo:** `/Volumes/4TB-BAD/HumanAI/CoDRAG` (SourcePrep)
**Scope:** `websites/apps/docs/src/` — all 33 pages. Copy review and trim only; **no visual redesign** in this job.
**Skills to load first:** `documentation-writer` (Diátaxis classification of every page), `code-documentation` (command/parameter reference pages), `technical-article-writer` (deep guides and explainers), `natural-writing` (base anti-slop layer).
**Companion handoff:** [2026-10-31-marketing-site-copy-trim-and-redesign.md](2026-10-31-marketing-site-copy-trim-and-redesign.md) — that one owns `websites/apps/marketing/`. Do not touch marketing pages here.

---

## 0. Initial pass record (2026-11-01) — run this job FIRST

**Run order: this handoff before the marketing one.** Two reasons: (1) this job is
copy-only and touches no shared components, while the marketing redesign may edit
`packages/ui` (`@prep/ui`) which the docs app also imports — do the risk-free job
first so its commits can't be invalidated; (2) both apps' typechecks are green at
HEAD as of the initial pass, so the docs branch starts from a verified baseline.

**Already done in the initial pass** (do not redo; verify and build on):
- Full-app ban-lexicon + hedging + preamble sweep (`delve/underscore/tapestry/
  pivotal/vibrant/transformative/seamless/state-of-the-art/robust/not only/
  dive in/important to note/In this guide we will/Let's/you may want to/
  optionally/arguably/generally`): **4 hits, all fixed**:
  - `getting-started/page.tsx:140` — "deep-dive into the 11 analyzers" → "the 11 analyzers and the refactor workflow, in detail."
  - `guides/byok-batching/page.tsx:158` — "robust JSON extraction" → "JSON extraction with truncation repair" (ground truth: `_repair_truncated_json` in `src/prep/core/llm_client.py:262`, `src/prep/core/batch_strategy.py:216`).
  - `getting-started/quick-start/page.tsx:77` — dropped filler "simply call" → "call".
  - `guides/models/page.tsx:233` — dropped filler "You can simply select" → "Select…".
- Soft-tell sweep (`easily/effortless/simply/powerful/beautiful/supercharge/…`): the remaining hits are literal hardware language ("powerful GPU" FAQ-style phrasing in `guides/models`) — intentional, not AI tells.
- Claims spot-checked against ground truth: "11 deterministic analyzers" ✓ (11 modules in `src/prep/core/audit/analyzers/`); "3–20× compression" ✓ (`docs/ARCHITECTURE.md:98`, matches `how-it-works/compression`); "<100ms search latency" ✓ (`docs/ARCHITECTURE.md:624`).
- `npx tsc --noEmit` green for the docs workspace; all three edited pages verified rendering in the browser (dev server `.claude/launch.json` → `docs-site`, port 3010).

**Remaining work, prioritized:**
1. **Reference pages audit** (`cli`, `cli/commands`, `cli/config`, `mcp`, `mcp/ides`, `mcp/paperclip`, `mcp/terminal`, `search`, `troubleshooting`) — the initial pass did *not* compare these against `prep --help` / `docs/CLI.md` command-by-command. That's the highest-value remaining check.
2. **Full Diátaxis classification** — the §2 table is my read from route names; confirm per page and split where mixed. `troubleshooting` is the likeliest mis-typed page (how-to content inside a reference frame).
3. **Tutorial re-run** — `getting-started/quick-start` was copy-verified but not executed end-to-end in a clean state.
4. **How-to step verification** — run each `guides/*` command against the daemon (:8400).

---

## 1. Objective

The docs site's copy has the classic AI-doc failures the local `documentation-writer`
skill exists to prevent: types mixed within a page (concept prose inside reference
pages, API specs inside how-tos), hedging ("typically", "generally", "it is worth
noting"), preamble ("In this guide we will…"), and sections that restate the
identifier or command name as their explanation.

Job: classify every page into exactly one Diátaxis type, split any page serving
two types, trim prose by the reference dryness rule, and make every step in the
how-tos verify-able against the current CLI.

## 2. Page inventory (33 routes, `websites/apps/docs/src/app/`)

| Diátaxis type | Routes | Rule |
|---|---|---|
| **Tutorial** | `getting-started`, `getting-started/quick-start`, `getting-started/installation` | Zero choice, guaranteed result; prose only serves progress. Trim ruthlessly. |
| **How-to** | `guides/*` (11 pages: models, audit-enrichment, byok-batching, codebase-audit, concurrency-discovery, enterprise-deploy, knowledge-scope, model-advisor, path-weights, team-sync) | Goal in the title; steps only; link out to concepts, don't embed them. |
| **Reference** | `cli`, `cli/commands`, `cli/config`, `mcp`, `mcp/ides`, `mcp/paperclip`, `mcp/terminal`, `search`, `troubleshooting` | Dry, complete, ordered for lookup; **no narrative asides**. Commands must match `docs/CLI.md` and the live `prep --help`. |
| **Explanation** | `how-it-works/*` (8: code-graph, compression, context, dynamic-model-loading, embeddings, graph-enrichment, indexing, smart-search), `dashboard`, `dashboard/projects` | "Why is it this way" — trade-offs, architecture; no step lists sneaking in. |

`config/docs.ts` holds the nav registry (90 lines, 41 entries) — keep anchors
matching after any page split.

## 3. Process

1. **Classify first.** For each page, state its type in one line. If it mixes
   types, the split is the fix — propose the split before rewording.
2. **Reference pages:** audit against ground truth. `docs/CLI.md`, `docs/API.md`,
   `docs/ERROR_CODES.md`, and the actual `prep` CLI output are the authority; the
   page is wrong if it disagrees. Add missing commands/flags (completeness over
   brevity here); delete every conversational sentence.
3. **How-to pages:** every step must be runnable now. Run the command (daemon at
   :8400 per `CLAUDE.md`); where output differs from the page, fix the page.
   Hedged instructions ("you may want to", "optionally you could") become direct
   or are cut.
4. **Explanation pages:** the one place prose length is allowed — but still apply
   `natural-writing`: no puffery, no "importantly", thesis-first paragraphs.
   Env-var tables follow the house format: `| Env var | Default | Purpose |`.
5. **Tutorials:** run the quick-start end to end in a clean state before touching
   its text; fix drift between the words and what actually happens.

## 4. Style contract (enforced)

- No preamble sentences ("In this section…", "Note that…", "Let's dive in").
- No hedging ("arguably", "generally", "typically" outside actual variance).
- Method docs: third-person singular verbs ("Returns…"). Properties: noun
  phrases. Booleans: "Whether…". (from `code-documentation`)
- Ban list per `natural-writing»: delve/underscore/tapestry/pivotal/vibrant/
  transformative/seamless etc.; no rule-of-three filler; no "not only X but also Y".
- Diátaxis purity: no conceptual paragraphs inside reference pages; no API specs
  inside how-tos; link instead.
- One sentence states what a thing is; the next states why it exists. Never
  restate the command/identifier name as its description.

## 5. Constraints

- **Do not** rename routes or move files — changes are copy-only (plus
  `config/docs.ts` anchor fixes if a page splits, which is a separate commit).
- Component code (`src/components/`) is out of scope except where a page's JSX
  wraps copy text (edit the string, not the component).
- Every changed command/flag must be verified against the installed `prep` before
  commit. If the daemon isn't running, start it (`prep serve`, :8400) or verify
  via `prep --help` / `--help` on subcommands.
- `tsc_debug.log` and `tsconfig.tsbuildinfo` are build artifacts — do not edit or commit changes to them.

## 6. Verification

- `cd websites/apps/docs && npm run dev` — every changed page renders at desktop
  and 375px; internal anchors resolve (no dead `#section` links after splits).
- `npm run typecheck` passes for the docs workspace.
- Run every copied command from the changed pages against a live daemon; record
  mismatches fixed.
- Text-only: grep final diff for hedging terms and the ban list; every hit fixed
  or explicitly justified in the completion report.

## 7. Deliverables

1. Branch `docs/copy-review-2026-10-31`, commits grouped by Diátaxis type.
2. A summary table in the completion report: page → old type → new type →
   split? → % trimmed → commands re-verified.
3. `config/docs.ts` updated if any page split (own commit).
4. Any copy contradicting repo docs: fix the page and note the doc-of-record for
   follow-up; do not edit `docs/CLI.md` in this job without flagging it.