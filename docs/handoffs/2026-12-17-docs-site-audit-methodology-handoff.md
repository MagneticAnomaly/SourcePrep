# Handoff: Docs Site (`docs.sourceprep.io`) Audit Methodology & Playbook

**Date:** 2026-12-17
**Repository:** `/Volumes/4TB-BAD/HumanAI/CoDRAG` (SourcePrep)
**Target Scope:** `websites/apps/docs/src/` (33 routes, `src/config/docs.ts`, `src/components/demos.tsx`, `src/components/ConceptPageShell.tsx`, `next.config.js`, `sitemap.ts`)
**Companion Records:**
- [MARKETING_SITE_AUDIT_2026-12.md](../MARKETING_SITE_AUDIT_2026-12.md) — completed audit & decisions for `sourceprep.io`
- [2026-10-31-docs-site-copy-review.md](./2026-10-31-docs-site-copy-review.md) — earlier docs copy review baseline
- [DOCS_OSS_HANDOFF_PROMPT_2026-07-19-PASS4.md](../Phase142_OSS-First/DOCS_OSS_HANDOFF_PROMPT_2026-07-19-PASS4.md) — open E1–E15 product/infra items
- [MARKETING_NAV_CANONICAL.md](../MARKETING_NAV_CANONICAL.md) — cross-site header nav & footer contract

---

## 1. Locked Cross-Site Positioning & Ground-Truth Invariants

Everything below was verified against the codebase and locked by Eric during the December 2026 `sourceprep.io` audit. The docs site must agree 100% with these facts:

1. **Audience lens:** Write for an **existing developer** already using Claude Code, OpenAI Codex, Cursor, Devin Desktop (Windsurf), Antigravity, Gemini CLI, or VS Code + GitHub Copilot. Explain what SourcePrep solves without abstract filler or internal subsystem jargon.
2. **LLM positioning (Decision 3D):** SourcePrep was **never designed to run without an LLM**. Do not pitch a "no-LLM pipeline." Frame cleanly as:
   - Your code index, Rust + Tree-sitter AST graph, ONNX embeddings, structural LOD compression, and SQLite memory stay **local on your machine** (CPU-capable; zero GPU needed for indexing or compression).
   - Enrichment and reasoning run on **your choice of local/private LLMs via Ollama** or **cloud/BYOK APIs** (Ollama Cloud, Anthropic, OpenAI, Google) directly under your own keys, never proxied or marked up.
3. **Compression truth:** Structural LOD compression for code (`3–20×`, `<10ms`/file, zero GPU) is the shipped compression engine. **LLMLingua-2 / ~178 MB BERT docs compression was evaluated and removed** (`websites/apps/docs/src/app/how-it-works/compression/page.tsx:291-297`) — purge any stale docs/UI/component copy still claiming LLMLingua-2 or dual-engine docs compression.
4. **Parser & MCP surface:**
   - Rust parser (`engine/crates/prep-parser/Cargo.toml`) supports **8 languages** (`Python`, `TypeScript/TSX`, `JavaScript`, `Go`, `Rust`, `Java`, `C`, `C++`) + Markdown. Check docs pages (e.g. `how-it-works/compression/page.tsx:263`) to ensure supported-for-AST-graph vs. language-regex fallback claims are never conflated or overstated.
   - Exposed MCP tools = **7** (`prep`, `prep_search`, `prep_impact`, `prep_audit`, `prep_observe`, `prep_concepts`, `prep_projects`). SourcePrep never edits source files or runs shell commands (`prep_observe` and `prep_concepts` write local SQLite metadata).
5. **Licensing, phone-home & Teams sync:**
   - **Apache-2.0 permanently** with zero capability paywalls (`CHARTER.md`, `PRODUCT.md`).
   - Open-source builds make zero license calls. Paid Pro/Teams installers activated via Lemon Squeezy re-validate with `api.lemonsqueezy.com` every **7 days** (30-day offline grace, zero code/index/usage sent); offline Ed25519 verification is planned (`docs/Phase142_OSS-First/LEGAL_SECURITY_MESSAGE_AUDIT_2026-07-19.md`).
   - Teams sync (`remote_sync.py:49`) has `strip_source_content = False` today (source included by default; strip mode wired for the client path and planned for headless CI). Never claim `"to your own S3 bucket"`.
6. **Distribution, naming & community:**
   - **No PyPI wheels yet** (`pyproject.toml:54`, `README.md:223`): verify installation and quick-start guides do not instruct `pip install prep` against a nonexistent PyPI package.
   - **Platforms:** macOS and Windows (`"Linux planned"`). Never claim Mac App Store.
   - **Naming:** `Devin Desktop (Windsurf)` / `Devin Desktop`; zero `Phase#` labels publicly; zero `CoDRAG`, `RunPrep`, or `~/.runprep`; X link is `https://x.com/SourcePrep`; community = GitHub Discussions (`https://github.com/MagneticAnomaly/SourcePrep/discussions`).
7. **Pruned marketing routes (`sourceprep.io`):**
   - These routes were deleted on `sourceprep.io` (with permanent redirects): `/blog`, `/rss`, `/_careers`, `/community`, `/immune-system`, `/paperclip`, `/claude-code`, `/integrations`, `/about`, `/setup`, `/compare/prep-vs-cursor-indexing`, `/compare/prep-vs-greptile`.
   - Update any links in `websites/apps/docs` pointing to those removed paths to use canonical targets (`/`, `/download`, `/pricing`, `/faq`, `/compare`, `/support`, or GitHub Discussions).

---

## 2. Reconciling Prior Docs Audits (Build on Existing Work)

Before re-auditing from scratch, account for what earlier docs passes already resolved or flagged:

- **Completed in [2026-10-31-docs-site-copy-review.md](./2026-10-31-docs-site-copy-review.md):**
  - Fixed 4 ban-lexicon/preamble hits (`getting-started/page.tsx`, `guides/byok-batching/page.tsx`, `getting-started/quick-start/page.tsx`, `guides/models/page.tsx`) and spot-checked `11 deterministic analyzers` and `3–20× compression`.
  - Left unfinished: command-by-command CLI/MCP verification against `prep --help` / `docs/CLI.md`, full Diátaxis classification & splits (`troubleshooting` suspected mixed), live daemon walkthroughs of tutorials/how-tos, and stale/orphan cleanup.
- **Open items tracked in [DOCS_OSS_HANDOFF_PROMPT_2026-07-19-PASS4.md](../Phase142_OSS-First/DOCS_OSS_HANDOFF_PROMPT_2026-07-19-PASS4.md):**
  - **E3 / E9:** Duplicate `/guides/team-sync` sidebar entry (`src/config/docs.ts:60` and `:67`); standalone Deployment section vs. "coming soon" status.
  - **E5 / E13:** `guides/enterprise-deploy` phone-home phrasing vs. current 7-day Lemon Squeezy revalidation.
  - **E6:** `guides/byok-batching` clarity that BYOK LLM calls go direct to the user's provider.
  - **E7:** Docs homepage (`src/app/page.tsx`) `"epistemic graph"` lede — rewrite in plain developer outcomes.
  - **E8:** Orphan route `guides/model-advisor` (unlinked in `src/config/docs.ts`).
  - **E12:** Embedding model slug mismatch (`nomic-embed-code` vs. `manutic/nomic-embed-code` in `embedder.py`).
  - **E15:** Unreachable `SourcePrep-deploy` / `ghcr.io/magneticanomaly/prep-headless` links.
- **Fixed during Marketing Cleanup (2026-12-17, commit `4156da55`):**
  - Fixed pre-existing `onRunDeepEnrichment` → `onRunDeepening` prop mismatch in `websites/apps/docs/src/components/demos.tsx:841`, so `cd websites/apps/docs && npm run typecheck` already starts green.

---

## 3. The 4-Stage Audit Methodology (Proven Playbook)

Apply the exact two-pass audit workflow that succeeded on `sourceprep.io`:

### Stage 0 — Orientation & Skills
1. Read `.agents/skills/documentation-writer/SKILL.md`, `.agents/skills/code-documentation/SKILL.md`, `.agents/skills/natural-writing/SKILL.md`, and `.agents/skills/copy-editing/SKILL.md`.
2. Before modifying any JSX/HTML layout, tabs, tables, or landmarks, search and retrieve guides with `NPM_CONFIG_CACHE=/tmp/npm-cache npx -y modern-web-guidance@latest`.
3. Verify code truth directly from `src/prep/`, `engine/crates/prep-parser/Cargo.toml`, `docs/CLI.md`, `docs/API.md`, `PRODUCT.md`, `CHARTER.md`, and live `prep --help` output.

### Stage 1 — Document-Only Audit Pass (NO Code Edits Yet)
Audit every route in `websites/apps/docs/src/app/` (33 pages), `src/config/docs.ts`, `src/app/ClientLayout.tsx`, `src/components/ConceptPageShell.tsx`, `src/components/demos.tsx`, and `next.config.js`.

Classify every page and finding into four explicit buckets inside `docs/DOCS_SITE_AUDIT_2026-12.md`:
- **Bucket A — Solid / Considered Set:** Pages that are accurate, well-structured, and require zero or minimal touches.
- **Bucket B — Good Topic, Poorly Explained or Mixed Diátaxis:** Classify each page strictly into **one** Diátaxis type (`Tutorial`, `How-to`, `Reference`, `Explanation`). Flag conceptual fluff inside Reference pages, ungrounded tutorials/how-tos, verbose paragraphs, duplicate explanations across adjacent pages, or confusing terminology.
- **Bucket C — Unapproved / Orphaned / Duplicate / Misplaced Routes:** E.g., `guides/model-advisor`, duplicate `/guides/team-sync` entries in `docs.ts`, aspirational/unshipped guides exposed as live features, or pages that belong on `sourceprep.io` rather than `docs.sourceprep.io`. Propose concrete dispositions (keep, merge, reframe as planned, or delete + `308` redirect in `websites/apps/docs/next.config.js`).
- **Bucket D — Factual Drift, Broken Links & Accessibility:** Outdated CLI flags/subcommands, wrong MCP tool counts or schemas, no-LLM / LLMLingua-2 / PyPI drift, broken internal anchors or dead links to removed marketing routes, duplicate `<main>` landmarks (`ClientLayout.tsx` + `DocsLayout` + `ConceptPageShell`), and interactive table/demo accessibility issues.

Number every actionable item (`1A`, `1B`, `2A`, …) and **STOP after writing `docs/DOCS_SITE_AUDIT_2026-12.md`** so Eric can review and approve decisions, deferred items, and any route prunings before implementation begins.

### Stage 2 — Design & Content Guardrails (Hard Lessons from Marketing)
1. **NEVER redo the visual design or layout framework without explicit permission.** Keep `DocsLayout`, `ConceptPageShell`, existing typography/palette (`data-prep-theme="m"`), and existing interactive demos (`packages/ui/src/components/console/` or `demos.tsx`) intact.
2. **NO WALLS OF CARDS.** When simplifying dense grids or landing pages, prefer open structured sections, clean semantic tables, or concise lists over boxed card grids.
3. **Separate approved changes from deferred/business items.** Do not silently delete routes without prior sign-off; when pruning or merging routes with approval, wire `permanent: true` redirects in `next.config.js` and clean `src/config/docs.ts` and `sitemap.ts`.
4. **Zero AI tells:** Strip contrast reveals (`"It's not X, it's Y"`), negation lists (`"no X, no Y, no Z"`), trailing comma pile-ons, conversational preambles (`"In this guide, we will…"`), hedging (`"generally"`, `"typically"`), and puffery (`"seamless"`, `"robust"`, `"powerful"`, `"blazing-fast"`).

### Stage 3 — Phased Execution & Git Discipline
Execute approved changes in clean, logical waves and verify `typecheck` + `build` between waves:
- **Wave 1 — Nav, Route Hygiene & Redirects:** Clean `src/config/docs.ts`, prune/redirect approved orphans, update cross-site links, fix landmark/a11y shell issues.
- **Wave 2 — Factual, CLI, MCP & Install Reconciliation:** Align every CLI command/flag, MCP tool doc, install snippet, LLM/BYOK framing, and license/sync note with code truth.
- **Wave 3 — Diátaxis Purity & Copy Trim:** Split/clean mixed pages, tighten wordy explainers, eliminate inter-page duplication.
- **Git rules:**
  - **NEVER add `Co-Authored-By` trailers** or `"Generated with ..."` lines.
  - **NEVER run `git push`** unless explicitly asked.
  - Commit incrementally using explicit file paths (never `git add -A`; preserve unrelated pre-existing dirty files in the working tree).

### Stage 4 — Second Validation Audit, Builds & Live Browser QA
After implementation, perform a second audit pass specifically checking for newly introduced contradictions, stale phrasing, desktop/mobile wrapping bugs, and accessibility regressions:
1. **Typecheck & Production Build (after final edit):**
   - `cd websites/apps/docs && npm run typecheck && npm run build`
   - If `@prep/ui` was edited: `cd packages/ui && npm run typecheck && npm run build && node node_modules/storybook/index.js build` (plus `marketing` `typecheck` to confirm no regressions).
2. **Hygiene Greps:**
   - Zero `Phase\s*[0-9]+` in `websites/apps/docs/src`
   - Zero `LLMLingua|178 MB|CoDRAG|RunPrep|\.runprep|S3 bucket|bloop|Kimi2\.6`
   - Zero bare `Windsurf` outside intentional `Devin Desktop (Windsurf)` notation
   - Zero links to pruned `sourceprep.io` routes (`/blog`, `/setup`, `/integrations`, `/about`, `/immune-system`, `/paperclip`, `/claude-code`, `/community`)
   - Exactly one `<main>` landmark rendered per route (`ClientLayout` vs `DocsLayout` / `ConceptPageShell`)
3. **Live Local Server & Browser QA:**
   - Check open ports (`3000` has an existing process; `marketing` may run on `3010`), start docs on `:3001` (`cd websites/apps/docs && npx next dev -p 3001`), and inspect desktop (`1440×900`) and mobile (`375×812`) viewports with headless browser QA.
   - Verify `0` console/page errors, `mainCount === 1`, `scrollWidth <= innerWidth` across sampled home, `getting-started/*`, `how-it-works/*`, `cli/*`, `guides/*`, and `mcp/*` routes, and inspect screenshots via `read_file`.

---

## 4. High-Signal Docs Targets to Inspect Early

- `websites/apps/docs/src/app/page.tsx` — docs homepage pitch and entry navigation (avoid marketing repetition or `"epistemic graph"` jargon lead).
- `websites/apps/docs/src/config/docs.ts` — duplicate `/guides/team-sync`, sidebar ordering, `Windsurf` naming, and dead/unapproved items.
- `websites/apps/docs/src/app/getting-started/*` — verify actual closed-beta/source-build install flow (no false PyPI `pip install prep`), platform list (`macOS` & `Windows`, `Linux planned`), and runnable quick-start steps.
- `websites/apps/docs/src/app/cli/*` — diff every documented subcommand and flag against live `prep --help` and `docs/CLI.md`.
- `websites/apps/docs/src/app/mcp/*` — confirm exact 7-tool inventory (`prep`, `prep_search`, `prep_impact`, `prep_audit`, `prep_observe`, `prep_concepts`, `prep_projects`), clean client configs (`Claude Code`, `OpenAI Codex`, `Cursor`, `Devin Desktop`, `Antigravity`, `VS Code + Copilot`, `Paperclip`), and alpha framing for `mcp/paperclip`.
- `websites/apps/docs/src/app/how-it-works/*` — check `dynamic-model-loading`, `embeddings`, `compression`, `graph-enrichment`, and `indexing` for local/BYOK consistency and Diátaxis Explanation purity (no embedded step-by-step setup manuals).
- `websites/apps/docs/src/app/guides/*` — audit `model-advisor` (orphan), `team-sync` (`strip_source_content` accuracy), `enterprise-deploy` (phone-home + `SourcePrep-deploy` links), `byok-batching`, and `models` (`nomic-embed-code` slug).
- `websites/apps/docs/src/app/troubleshooting/page.tsx` & `ClientLayout.tsx` — check `Support` link alignment once `support.sourceprep.io` audience scope is finalized, and check whether `ConceptPageShell` or `DocsLayout` creates nested `<main>` landmarks.

---

## 5. Starter Prompt for the New Docs Audit Session

Copy and paste this into the next session:

> Read `docs/handoffs/2026-12-17-docs-site-audit-methodology-handoff.md` and follow Stages 0 and 1 on `websites/apps/docs` (`docs.sourceprep.io`).
>
> Start with a document-only first-pass audit: inspect all 33 routes, `src/config/docs.ts`, `ClientLayout.tsx`, `ConceptPageShell.tsx`, and `demos.tsx` against codebase truth (`src/prep/`, `engine/crates/prep-parser/Cargo.toml`, `prep --help`, `docs/CLI.md`, `PRODUCT.md`, `CHARTER.md`), classify each page strictly by Diátaxis type, flag any unapproved/orphaned routes, factually drifted commands/claims, outdated marketing links, or UI/a11y bugs (including `<main>` landmarks), and write the audit + decision plan to `docs/DOCS_SITE_AUDIT_2026-12.md`.
>
> Do NOT edit any docs code or redesign any layouts yet — stop after documenting the audit so we can review each finding and lock decisions before execution.
