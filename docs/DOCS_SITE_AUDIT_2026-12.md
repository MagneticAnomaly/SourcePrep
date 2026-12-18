# Docs Site and Cross-Web Readiness Audit Plan (2026-12)

> **Scope:** `websites/apps/docs` (`docs.sourceprep.io`, 33 routes, `src/config/docs.ts`, `src/app/ClientLayout.tsx`, `src/components/ConceptPageShell.tsx`, `src/components/demos.tsx`, `src/components/cli-demos.tsx`, `src/components/demo-data.ts`, `next.config.js`, `src/app/sitemap.ts`), shared `@prep/ui` (`packages/ui/src/`) across all 5 monorepo consumers, sibling web properties (`websites/apps/marketing`, `websites/apps/payments`, `websites/apps/support`), inbound deep links (`src/`, `packages/`), and repo markdown (`README.md`, `docs/CLI.md`, `docs/API.md`).
> **Status:** Approved for §7.7 Execution (2026-12-17) | **Base Commit:** `01046cff0`
> **Review (2026-12-17):** Findings spot-checked and execution plan revised in [§7](#7-review-feedback-and-recommendations-2026-12-17), with locked decisions and deferred follow-up TODOs recorded in [§7.8](#78-locked-decisions-and-deferred-out-of-scope-todo-list-2026-12-17).
> **Companion Records:** [MARKETING_SITE_AUDIT_2026-12.md](./MARKETING_SITE_AUDIT_2026-12.md), [2026-12-17-docs-site-audit-methodology-handoff.md](./handoffs/2026-12-17-docs-site-audit-methodology-handoff.md), [2026-10-31-docs-site-copy-review.md](./handoffs/2026-10-31-docs-site-copy-review.md), [DOCS_OSS_HANDOFF_PROMPT_2026-07-19-PASS4.md](./Phase142_OSS-First/DOCS_OSS_HANDOFF_PROMPT_2026-07-19-PASS4.md), [MARKETING_NAV_CANONICAL.md](./MARKETING_NAV_CANONICAL.md).

---

## Executive Summary

This Stage 1 audit and cross-web readiness pass covers all 33 routes under `websites/apps/docs/src/app/`, navigation and build configuration, interactive demos, accessibility semantics, shared `@prep/ui` components, inbound deep links across the repo, sibling sites (`marketing`, `payments`, `support`), and public repo markdown (`README.md`, `docs/CLI.md`, `docs/API.md`). No docs files, shared components, or source files were edited during this audit.

### Scorecard

| Dimension | Finding Summary | Count |
|---|---|---|
| **Docs routes audited** | All `page.tsx` routes under `websites/apps/docs/src/app/` | 33 |
| **Bucket A (Solid / Considered Set)** | `/how-it-works/smart-search`, `/guides/audit-enrichment`, `/mcp/ides` (minor D polish plus shared shell fix) | 3 primary |
| **Bucket B (Good Topic, Poorly Explained / Mixed Diátaxis)** | `/`, `/troubleshooting`, 7 `/how-it-works/*` pages, 5 `/guides/*` pages (`1A`–`1N`) | 14 primary |
| **Bucket C (Orphaned / Duplicate / Misplaced / Nav Hygiene)** | `/guides/model-advisor`, `/guides/team-sync`, `/guides/enterprise-deploy`, `/getting-started` + `/getting-started/quick-start`, `/mcp/paperclip` (`2A`–`2F`) | 6 primary |
| **Bucket D (Factual Drift, Broken Links, Demos & A11y)** | `/search`, `/getting-started/installation`, `/dashboard`, `/dashboard/projects`, `/cli`, `/cli/commands`, `/cli/config`, `/guides/codebase-audit`, `/mcp`, `/mcp/terminal` (`3A`–`3L`) | 10 primary |
| **Diátaxis purity** | Pure single-type (10), mostly single-type with minor leaks (3), mixed multi-quadrant or widget (20) | 10 / 3 / 20 |
| **Critical docs & `@prep/ui` defects** | Nested `<main>` landmarks on 32/33 docs routes (plus `payments`, `support`, and `marketing/research`); obsolete pre-Phase-150 dashboard doc (`panelRegistry.ts` is legacy/non-live per §7.3.1); missing 7th MCP tool `prep_projects`; broken Claude Code and OpenAI Codex configs in `mcpSetup.ts`; 7 core/admin/CI (plus 4 `trust` subcommands) + 14 agent CLI commands missing; intentional single-demo aliasing in `demo-scripts.ts` paired with 6 mismatched docs captions (§7.3.3); 17 dead `SourcePrep-deploy` and `ghcr.io` links; E5/E13 misleading offline-activation / `"Available"` deployment wording and `Phase 146` ref (§7.3.2); LLMLingua-2 remnants in docs and `researchSources.ts`; 8 vs 15+ AST language overclaim; `support/src/lib/github.ts` wrong `REPO_OWNER`; `0` `<th scope="col">` attributes across 93 `<th>` elements (14 docs pages) | See §2 (`3A`–`3L`), §4, and §7.3 |

---

## 1. Ground-Truth Reference Snapshot and Prior Audit Reconciliation

### 1.1 Verified Codebase Invariants

All claims across `websites/apps/docs`, `@prep/ui`, sibling web apps, and public repo markdown must match the codebase facts below, verified against `src/prep/`, `engine/crates/prep-parser/`, `packages/ui/`, `packages/paperclip-plugin-prep/`, `PRODUCT.md`, `CHARTER.md`, and `.venv/bin/prep --help`:

| Area | Codebase Ground Truth | Primary Source |
|---|---|---|
| **CLI commands** | **41 top-level commands** plus **4 `prep trust` subcommands** (`list`, `status`, `approve`, `revoke`): 20 core/daemon/index (`version`, `serve`, `add`, `list`, `remove`, `delete` alias, `prune`, `reset`, `status`, `build`, `search`, `context`, `models`, `ui`, `mcp`, `mcp-config`, `rules-regenerate`, `config`, `relink`, `trust`), 6 viz/reporting (`activity`, `coverage`, `overview`, `drift`, `flow`, `opportunities`), 1 CI/headless (`sync-headless`), and 14 Agent/Paperclip commands (`hr-readiness`, `hr-generate`, `hr-roster`, `hr-audit`, `hr-sync`, `hr-adopt`, `research-run`, `research-history`, `custodian-run`, `custodian-manifest`, `agents`, `agents-discover`, `research-push`, `custodian-push`). | `src/prep/cli.py`, `.venv/bin/prep --help` |
| **`docs/CLI.md` and `docs/API.md` drift** | Out of date relative to `cli.py` and `feature_gate.py`. `docs/CLI.md` cites `.prep`/`.runprep/` for `prep add --mode` (`cli.py` uses `standalone`, `embedded` `.sourceprep/`, `custom`), cites `pip install prep` and `~/.local/share/runprep` (`server.py:9` defaults `PREP_DATA_DIR` to `~/.local/share/sourceprep/`), omits `--role` on `prep context`, omits `--auto` (`True` default) / `--transport` / `--host` / `--port` on `prep mcp`, lags `mcp_config.py:81-150` targets, and omits 25+ commands. `docs/API.md` carries `Phase 04`/`05`/`06`/`11` labels, `403 FEATURE_GATED`, false `auto_rebuild` tier gates, and nonexistent `prep reset-graph`. | `docs/CLI.md`, `docs/API.md`, `src/prep/cli.py` |
| **MCP tools (7)** | Exactly **7 production tools** in `_CORE_TOOLS`: `prep`, `prep_search`, `prep_impact`, `prep_audit`, `prep_observe`, `prep_concepts`, `prep_projects` (plus dev-only `prep_context` behind `PREP_DEV_MODE=1` and hidden dispatch alias `prep_build`). Five tools set `readOnlyHint: True`; `prep_observe` and `prep_concepts` set `readOnlyHint: False` (`destructiveHint: False`) and write local SQLite metadata. SourcePrep never edits source files or runs shell commands. Note code bug: `mcp/server.py:5012-5026` omits forwarding `concept_id`, `question_id`, and `answer` to `tool_concepts()`. | `src/prep/mcp_tools.py`, `src/prep/mcp/server.py` |
| **Parser languages** | Rust Tree-sitter AST parses **8 code languages** (`python`, `typescript`/TSX, `javascript`, `go`, `rust`, `java`, `c`, `cpp`) plus a Markdown scanner (`markdown::analyze`). Eleven additional keys in `supported_languages()` (`swift`, `kotlin`, `csharp`, `ruby`, `php`, `dart`, `scala`, `shell`, `lua`, `zig`, `elixir`) return empty `ParseResult::default()` (file-node stubs only). Python regex/language analyzers exist separately for fallback symbol/import hints, but `LODExtractor.extract()` requires `file_symbols` from `trace_nodes.jsonl` for `lod >= 2` (falling back to LOD 0 when empty). | `engine/crates/prep-parser/Cargo.toml:15-24`, `engine/crates/prep-parser/src/lib.rs:196-208`, `src/prep/core/lod_extractor.py:635-650` |
| **Deterministic audit analyzers** | **11 analyzers**: `api_surface`, `circular_deps`, `dead_code`, `duplicate_logic`, `hub_bottlenecks`, `large_files`, `misplaced_imports`, `naming_consistency` (`naming.py`), `staleness`, `tech_debt`, `test_coverage`. | `src/prep/core/audit/runner.py:42-52` |
| **Embeddings and slugs** | Built-in `NativeEmbedder` uses `nomic-ai/nomic-embed-text-v1.5` (quantized ONNX, `DIM = 768`, `MAX_LENGTH = 1024`, prefixes `search_query: ` / `search_document: `, automatic CoreML/CUDA/DirectML when available). In `KNOWN_OLLAMA_MODELS`, `"nomic-embed-text"` is the valid Tier 2 general Ollama embedding model (`embedder.py:78-83`), `"nomic-embed-code"` has `query_prefix`/`document_prefix`, while `"manutic/nomic-embed-code"` (`dim: 3584`, `matryoshka_dim: 768`, the valid Ollama Hub pull slug) lacks `query_prefix` in code today (`E12`), and `"nomic-embed-text-v2-moe"` is marked deprecated (`embedder.py:65`). | `src/prep/core/embedder.py:59-83,708-737` |
| **LLM positioning (Decision 3D)** | SourcePrep was never designed to run without an LLM. Index, Rust AST graph, ONNX embeddings, structural LOD compression, and SQLite memory stay local on the user's machine; enrichment and reasoning run on local/private LLMs via Ollama or LM Studio, or on cloud/BYOK APIs (`Ollama Cloud`, `Anthropic`, `OpenAI`, `Google`) under the user's own keys. | `MARKETING_SITE_AUDIT_2026-12.md`, `2026-12-17` handoff §1.2 |
| **Compression** | Structural LOD code compression (`3-20x`, `<10ms`/file design target) is shipped; doc-role files skip LOD (`effective_lod = 0`, `compression_ratio = 1.0`). LLMLingua-2 / ~178 MB BERT doc compression was evaluated and removed. | `src/prep/api/routers/projects/search.py:429-432`, `how-it-works/compression/page.tsx:291-297` |
| **Licensing and phone-home** | Root `LICENSE:1-3` is live **Apache-2.0** (`NOTICE:1-97` carries third-party attributions and trademark notice, marked draft for legal review). Contributions use DCO (`git commit -s`), with zero capability paywalls (`feature_gate.py` only gates `team_config` at `Tier.TEAM` and `audit_log` at `Tier.ENTERPRISE`; unlimited projects on Free). Unactivated/OSS installs make zero license calls. Paid Lemon Squeezy activations call `POST https://api.lemonsqueezy.com/v1/licenses/validate` every **7 days** (sending `license_key` and `instance_id`; activation sends hostname/OS/arch as `instance_name`) with **30-day offline grace** and zero code, index, or usage telemetry. Offline Ed25519 key verification (`licensing.py:24`) is planned and not yet wired for production. | `LICENSE`, `NOTICE`, `src/prep/core/lemon_squeezy.py:41-154`, `src/prep/core/licensing.py:24`, `src/prep/core/feature_gate.py:15-78` |
| **Teams sync** | `TeamSyncConfig.strip_source_content` defaults to `False`. Passing `True` logs a warning and currently has no effect on headless upload or client hydration. | `src/prep/services/remote_sync.py:49-78` |
| **Distribution and platforms** | **No PyPI wheels yet** (`pyproject.toml:54`, `README.md:223`). Desktop installers are closed-beta / "Coming Soon" (`sourceprep.io/download` has `IS_BETA_MODE = true`); current runnable installation from repo uses `scripts/build_wheel.sh` + `maturin build --release` + `pip install` of local wheels. Supported OS targets: **macOS 11+** and **Windows 10+** (`Linux planned`, never Mac App Store). Solo maintainer: Eric Bintner / Magnetic Anomaly LLC (`CHARTER.md:78`). | `pyproject.toml:54`, `README.md:194-233`, `PRODUCT.md:46`, `CHARTER.md:78` |

### 1.2 Reconciliation of Prior Open Items

| Prior Item | Source | Current State in Repo and `websites/apps/docs` | Reconciliation Status |
|---|---|---|---|
| **E1** | Pass 4 Handoff | `tools/build_public_mirror.py:65` includes `packages/`, and `packages/paperclip-plugin-prep/package.json:5` is `"license": "Apache-2.0"`, **but** `packages/paperclip-plugin-prep/README.md:129-131` still says `MIT` (and `public/sourceprep-mcp/LICENSE` is `MIT`). `mcp/paperclip/page.tsx:278` uses license-neutral wording. | **Partial — Wave 3 (`Decision 5.9 / 5.11`).** Update `packages/paperclip-plugin-prep/README.md:131` to `Apache-2.0` to match `package.json` and root `LICENSE`. |
| **E3 / E9** | Pass 4 Handoff | `src/config/docs.ts:60` (`Guides -> Team Sync`) and `:64-67` (`Deployment -> Team Sync (CI/CD)`) still duplicate `/guides/team-sync`. `team_config` is `Tier.TEAM`-gated and headless images are unpublished. | **Open — Wave 1 & Wave 2 (`2B`).** Drop `Deployment` section in `docs.ts`; mark `/guides/team-sync` as "Coming soon" or hold. |
| **E5 / E13** | Pass 4 Handoff | `guides/enterprise-deploy/page.tsx:248,252` still claims `"does not phone home"` / `"No internet required after activation"` and cites `Phase 146`, contradicting 7-day Lemon Squeezy validation. | **Open — Wave 2 (`3H`, `3J`).** Distinguish OSS zero-call behavior from current 7-day validation and planned Ed25519 offline builds; remove `Phase 146`. |
| **E6** | Pass 4 Handoff | `guides/byok-batching/page.tsx:77-78` says `"No data is sent to SourcePrep servers. All API calls go directly from your machine to the LLM provider..."`. | **Open — Wave 2 (`3F`).** Clarify scope to BYOK code/analysis data and direct provider calls without proxying. |
| **E7** | Pass 4 Handoff | `src/app/page.tsx:63` still leads with `"build your epistemic graph"`. | **Open — Wave 2 (`1A`, `3J`).** Rewrite lede in plain developer outcomes. |
| **E8** | Pass 4 Handoff | `src/app/guides/model-advisor/page.tsx` still exists on disk, unlinked in `docs.ts` and `sitemap.ts`, while `packages/ui/src/config/panelRegistry.ts:327` and `AIModelsSettings.tsx:1228` still link to it. | **Open — Wave 0 & Wave 1 (`2A`).** Port unique VRAM-swap note to `/guides/models` and `/how-it-works/dynamic-model-loading`; update `panelRegistry.ts` and `AIModelsSettings.tsx`; delete route and add `308` redirect. |
| **E10** | Pass 4 Handoff | `packages/ui/src/components/site/SiteFooter.tsx:112` reads `{copyright || '© ${currentYear} Magnetic Anomaly LLC.'}`; zero `"All rights reserved"` hits remain across `packages/ui/src/` and `websites/apps/*/src/`. (Only `websites/MagneticAnomaly/src/App.jsx:754`, outside `sourceprep.io`, retains it.) | **Resolved.** Verified clean across all `sourceprep.io` apps and `@prep/ui`. |
| **E12** | Pass 4 Handoff | `guides/models/page.tsx:148-151` and `how-it-works/embeddings/page.tsx:27-191` mix `nomic-embed-code` prose labels with `ollama pull manutic/nomic-embed-code`. `embedder.py:64` lacks `query_prefix` and `packages/ui/src/lib/llm-presets.ts:28` uses `'nomic-embed-code'`. | **Open — Wave 0 & Wave 2 (`3F`).** Unify docs on `manutic/nomic-embed-code` and fix `embedder.py:64` + `llm-presets.ts:28`. |
| **E14** | Pass 4 Handoff | Root `LICENSE` is now live **Apache-2.0**, while `getting-started/installation/page.tsx:80-90` still uses hedged `"See the repository LICENSE for licensing details"` and outdated `"License activation and checkout for paid tiers are not yet available"`. | **Ready to align — Wave 2 (`3D`).** Replace with concise Apache-2.0 note linking to `https://sourceprep.io/pricing` and `CHARTER.md`. |
| **E15** | Pass 4 Handoff | `guides/team-sync` and `guides/enterprise-deploy` still contain 7 dead `SourcePrep-deploy` links and 10 references to unpublished `ghcr.io/magneticanomaly/prep-headless:{cpu,gpu}` (note `public/sourceprep-deploy/` and remote `deploy/main` exist in workshop repo pending `--promote`). | **Open — Wave 2 (`3I`, `2B`).** Remove or replace with "Enterprise on request / Coming soon" until images and deploy repo publish publicly. |
| **2026-10-31 #1** | Copy Review Handoff | Command-by-command CLI and MCP reference audit against `prep --help` and `docs/CLI.md` had not run. | **Audited in Stage 1 (`3A`, `3B`).** Full diff recorded; execution queued for Wave 2. |
| **2026-10-31 #2** | Copy Review Handoff | Full Diátaxis classification and mixed-page splits (`troubleshooting` suspected mixed) were incomplete. | **Audited in Stage 1 (`1A`–`1N`, §3, §4.5).** Every route and section-level move mapped; execution queued for Wave 2. |
| **2026-10-31 #3–4** | Copy Review Handoff | Live daemon walkthroughs of `/getting-started/quick-start` and `/guides/*` against `:8400`, plus stale/orphan cleanup (`demo-data.ts`, `model-advisor`). | **Audited in Stage 1 (`2A`, `2C`, `2F`, `3D`, `3G`).** Live daemon command verification scheduled inside Wave 3 QA. |
| **Pre-existing build fix** | Marketing Cleanup (`4156da55`) | `demos.tsx:841` `onRunDeepEnrichment` prop renamed to `onRunDeepening`. | **Resolved.** All 5 monorepo packages start with `tsc --noEmit` green (§4.4). |

---

## 2. Full Audit Record by Bucket

### Bucket A — Solid / Considered Set

Three routes have sound structure, accurate core content, and consistent Diátaxis framing. Each still inherits the shared nested `<main>` landmark defect from `DocsLayout.tsx` / `ConceptPageShell.tsx` (tracked globally in `3L`) and needs only targeted factual or copy polish:

| Route | File | Target Type | Minor Polish Required (Tracked in Bucket D) |
|---|---|---|---|
| `/how-it-works/smart-search` | `websites/apps/docs/src/app/how-it-works/smart-search/page.tsx` | `Explanation` | All 7 intents, trigger examples, priority order, `rewrite_query()`, and confidence scores match `src/prep/core/intent.py:13-103`. Change `"no telemetry"` (`:172`) to `"no network calls or external telemetry"` (local MCP telemetry writes to SQLite per `PRODUCT.md:53`), and replace negation lists (`:38`, `:172`) with positive phrasing. |
| `/guides/audit-enrichment` | `websites/apps/docs/src/app/guides/audit-enrichment/page.tsx` | `How-to` | Cleanest prose in `/guides/*`. Add `"observations"` to the `prep` JSON example (`:71-78`) to match `src/prep/core/enrichment.py:130-138`, verify `SARIF 2.0.0` vs `2.1.0` in `src/prep/core/sarif.py` (`:100`), clarify `prep: null` when callers pass empty context (`:134`), and trim `"Typical loop"` (`:121`). |
| `/mcp/ides` | `websites/apps/docs/src/app/mcp/ides/page.tsx` | `How-to` | Clean layout reading from `MCP_TOOLS` in `@prep/ui`. Replace bare `Windsurf` (`:22`) with `Devin Desktop (Windsurf)`, standardize `VS Code + GitHub Copilot` (`:22`), replace `"Ensure"` (`:37`) with imperative `"Start the SourcePrep backend locally (prep serve)"`, and note `--mode direct` (`mcp_config.py:67`). |

---

### Bucket B — Good Topic, Poorly Explained or Mixed Diátaxis (`1A`–`1N`)

| ID | Route & File | Current vs. Target Diátaxis | Problems Found (with `file:line`) | Rewrite / Split Direction |
|---|---|---|---|---|
| **1A** | `/` (`src/app/page.tsx`) | Current: `Reference` hub (card wall) / Target: `Reference` entry index | `:63` leads with E7 jargon (`"build your epistemic graph"`) and puffery (`"get better output from every prompt"`). `:67-81` renders an 8-card `grid md:grid-cols-2` wall of cards. `:40` labels `/how-it-works/embeddings` as `"Embedding Models"` while `/guides/models` is `"AI Gateway (Models)"`. | Replace the 8-card wall with clean, scannable section links. Rewrite `:63` around concrete developer outcomes (local AST graph, semantic index, and MCP context for AI coding tools). Fix client list and `h1 -> h3` skip (`3D`, `3L`). |
| **1B** | `/troubleshooting` (`src/app/troubleshooting/page.tsx`) | Current: Mixed (`How-to` recipes + UI `Reference` + `Explanation` aside) / Target: `How-to` | `:23-199` stacks 10 bordered cards (`border rounded-lg p-6`). `:204-216` adds a conceptual agent-handoff pitch with an unrelated `AnimatedIDE` demo (`ideDoubleSubmitFixDemo`). `:54` has `"Good news:"` filler; `:208` hedges with `"typically isolates"`. | Replace the 10-card stack with flat `h2`/`h3` symptom sections (`Symptom -> Cause -> Fix`). Remove `:204-216` conceptual aside and demo; add canonical links to `https://sourceprep.io/faq` and Support; fix factual errors tracked in `3C` and `3G`. |
| **1C** | `/how-it-works/indexing` (`src/app/how-it-works/indexing/page.tsx`) | Current: Mixed (`Explanation` + `How-to` + `Reference`) / Target: `Explanation` | `:48-105` (`#status`, `#scope`, `#weights`) and `:202-215` (`#initialize`) embed UI panel walkthroughs (`"It's the first panel to add to your dashboard"`), `prep add` / `prep build` steps, and scope-sizing advice inside an Explanation page. `#weights` (`:81-104`) duplicates `/guides/path-weights`. Uses contrast reveal (`:22`), hedging (`:43,109,183,209` `usually`, `almost always`, `almost never`), and vague speed (`:191` `"at acceptable speed"`). | Keep only conceptual explanation of Knowledge scope, indexing, and freshness. Move `prep add`/`prep build` and dashboard setup steps to Quick Start and `/guides/knowledge-scope`; cross-link `/guides/path-weights`. Fix parser/chunking inaccuracies and duplicate IDs (`3E`, `3L`). |
| **1D** | `/how-it-works/code-graph` (`src/app/how-it-works/code-graph/page.tsx`) | Current: Mostly `Explanation` (minor UI walkthrough + snippet) / Target: `Explanation` | `:29,34-39` uses contrast reveal (`"files that talk about X — not files that contain X"`) and puffery (`"zero hallucinations"`). `:54` ends language list with `"— and growing"`. `:102` refers vaguely to `"the 'Trace' keywords in the MCP editor"`. `:133` and `:138` link to `/how-it-works/graph-enrichment` twice in consecutive paragraphs. | Trim contrast reveals and `"zero hallucinations"` puffery; clarify `prep` / `prep_search` (`trace_expand`) and `prep_impact`; remove the duplicate consecutive link; fix `~50k files` claim, 8 AST + Markdown note, and duplicate ID (`3E`, `3L`). |
| **1E** | `/how-it-works/graph-enrichment` (`src/app/how-it-works/graph-enrichment/page.tsx`) | Current: `Explanation` (with embedded 15-stage Reference table) / Target: `Explanation` | `:81,191-196,224,233,313` lean heavily on `epistemic` / `epistemology` jargon instead of plain `Understanding Score` outcomes (`PRODUCT.md:55,61`). `:81` and `:296-297` contain multi-sentence contrast reveals (`"The difference isn't just better search results..."`). | Demote `epistemic` jargon in favor of `Understanding Score` and plain confidence terminology; strip contrast reveals; fix Stage 6/8 names, raw backticks, stale demo model, and 5 duplicate IDs (`3E`, `3K`, `3L`). |
| **1F** | `/how-it-works/context` (`src/app/how-it-works/context/page.tsx`) | Current: Mixed (`Explanation` + UI `Reference`) / Target: `Explanation` | `:124-169` (`#ui-controls`) embeds a knob-by-knob UI control reference duplicating `/dashboard`, and `:46-51` duplicates `/how-it-works/compression`. `:89-93` uses `"Naive RAG dumps..."` contrast framing; `:49` cites unmeasured `"3-20x"` (`PRODUCT.md:73`). `SECTIONS` (`:9-17`) lists `#scoring`, `#budgeting`, `#compression`, `#formatting` which are `<div>` steps inside `#retrieval` rather than `<section>` anchors. | Keep the context-assembly pipeline explanation (`#retrieval`); reframe `#ui-controls` conceptually or link to `/dashboard` / `/mcp`; cross-link `/how-it-works/compression` instead of repeating LOD levels; fix `max_chars`, doc passthrough, `/mcp` link, demo, and duplicate IDs (`3E`, `3K`, `3L`). |
| **1G** | `/how-it-works/embeddings` (`src/app/how-it-works/embeddings/page.tsx`) | Current: Mixed (`Explanation` + `How-to` + API `Reference`) / Target: `Explanation` | Combines 3 Diátaxis quadrants on one page: tier/ONNX architecture (`Explanation`), `:178-230` step-by-step `ollama pull` + UI clicks (`How-to`), and `:252-270` `GET /embedding/status` + `POST /embedding/download` (`Reference`). | Keep the ONNX vs. Ollama embedding tier explanation here; move step-by-step tier configuration to `/guides/models` and `/embedding/*` endpoints to designated HTTP API Reference (Decision 5.4); fix E12 slug, GPU contradiction, demo mismatch, and 5 duplicate IDs (`3F`, `3K`, `3L`). |
| **1H** | `/how-it-works/compression` (`src/app/how-it-works/compression/page.tsx`) | Current: Mixed (`Explanation` + `How-to` + JSON `Reference`) / Target: `Explanation` | `:181-238` (`#usage` `curl` snippet + `#response-metadata` JSON schema) mixes `How-to` and `Reference` into an `Explanation` page. Duplicates `/how-it-works/context`. `:32` uses negation list (`"No model inference, no GPU, no dependencies."`); `:24,38` present `"3-20x"` and `"<10ms per file"` as blanket guarantees rather than fixture measurements (`:99`). | Keep LOD architecture and tier trade-offs (`Explanation`); move or trim `curl` and JSON schema blocks to HTTP API Reference (Decision 5.4); purge LLMLingua-2, fix 8-language AST fallback note, `LOD 2.5` table gap, `prep` vs `/search`, `Windsurf`, and `DemoContextOutput` (`3E`, `3K`). |
| **1I** | `/how-it-works/dynamic-model-loading` (`src/app/how-it-works/dynamic-model-loading/page.tsx`) | Current: Mixed (`How-to` / Hardware Buyer's Guide + `Explanation` + `Reference` tables) / Target: `Explanation` | `#should-you`, `#recommended-models`, and `#recommended-setups` (`Mac 48-64GB`, `Mac 32GB`, `Workstation 96GB+`, `Hybrid`) form a hardware buyer's guide that duplicates `/guides/models`, while `docs.ts:28` and `page.tsx:20` misname the page `"Local LLM Setup"`. `:118-121` embeds `DemoAdvancedLLMSettings` and immediately notes `"Always Available"` is not in that panel. | Rename H1 and sidebar back to `"Dynamic Model Loading"` (`2E`). Restrict this route to `Explanation` (`#how-it-works`, `#provider-support`, `#always-available`, `#mlx-vs-gguf`, `#pipeline-safety`), move hardware sizing tables to `/guides/models`, fix LM Studio OS error and Decision 3D framing (`3F`). |
| **1J** | `/guides/models` (`src/app/guides/models/page.tsx`) | Current: Mixed (`Reference` tables + `Explanation` + `How-to`) / Target: `How-to` | Mixes full model stack reference tables (`:27-119`), slot definitions (`:126-235`), and Endpoint Manager steps (`:239-273`). Contains contrast reveals (`:221`, `:241`), negation lists (`:73`, `:161`), banned `ensure` (`:272`), `epistemic` (`:117,199`), emoji `💡` (`:228`), `<br/> <br/>` spacing (`:128`), and Title Case headings. | Make this the canonical `How-to` for choosing models (absorbing hardware setups from `1I`, embedding tier setup from `1G`, and VRAM-swap note from `2A`) and configuring AI Gateway slots/endpoints. Align `kimi-k2.5:cloud`, `qwen3-coder-next:cloud`, `gemma3`, and 7 slots (`3F`); strip AI tells and emojis. |
| **1K** | `/guides/knowledge-scope` (`src/app/guides/knowledge-scope/page.tsx`) | Current: Mixed (`Explanation` + `How-to` + REST `Reference`) / Target: `How-to` | Repeats the same 4 endpoints across `"How it works"`, `"How it fits together"`, `"API usage"`, and `"API reference"`. Uses boxed card walls (`:141-165`, `:171-205`). Unused `ImageIcon` import (`:1`). | Keep as a focused `How-to` for curating Knowledge Scope and named Scopes (`mcp_tools.py:71-78`). Collapse redundant explanation/API blocks, remove card walls and unused import, update `auto_rebuild` tier note and `scope/rebuild` (`3G`), and convert curl `<div>`s to `<pre><code>` (`3L`). |
| **1L** | `/guides/path-weights` (`src/app/guides/path-weights/page.tsx`) | Current: Mixed (`Explanation` + `How-to` + `Reference`) / Target: `How-to` | `:175-221` duplicates Project Settings include/exclude globs and renders a boxed `grid md:grid-cols-2` card wall (`:181-216`), plus `"Pro Tip:"` filler (`:218`). | Trim `:175-221` to a short link to `/dashboard/projects` (`Sources & Scope`) and `/guides/knowledge-scope`. Fix colored-dot status description (`3G`), `h2 -> h4` skip, missing `AnchorHeading` (`:105`), and curl `<pre><code>` (`3L`). |
| **1M** | `/guides/byok-batching` (`src/app/guides/byok-batching/page.tsx`) | Current: `Explanation` / Target: `Explanation` | Diátaxis type is already clean `Explanation` (linked from `src/prep/core/batch_profiles.py:12`), but uses Title Case headings (`What Is Batch Processing?`, etc.), `epistemic` (`:68`), `ensures` (`:154`), `typically` (`:184`), and emojis (`:22 🔒`, `:178 💡`). | Keep as `Explanation`; convert headings to sentence case, remove emojis and hedging/banned words, fix E6 wording, add `Cloud Small` profile and dynamic line limits (`3F`), and fix `h1 -> h4` / `h2 -> h4` skips (`3L`). |
| **1N** | `/guides/concurrency-discovery` (`src/app/guides/concurrency-discovery/page.tsx`) | Current: Mixed (`How-to` -> `Explanation` -> `How-to` -> `Explanation`) / Target: `How-to` (resetting ceilings) + brief cause note | Alternates between Quick Fix how-to (`:21-36`), explanation (`:38-121`), API/UI how-to (`:123-166`), and reset behavior explanation (`:168-207`). Uses emojis (`:23 🛟`, `:74 🔒`, `:213 🤖`), `typically` (`:178`), and `"this dance"` (`:42-46`). | Consolidate into a crisp `How-to` (reset steps first, brief explanation of why ceilings lock, then API/diagnostics reference links). Fix `fixed_plan` reset nuance and `DemoLLMStatusWidget` caption (`3F`, `3K`), strip emojis, and fix `h4` skips (`3L`). |

---

### Bucket C — Unapproved, Orphaned, Duplicate, or Misplaced Routes and Nav Hygiene (`2A`–`2F`)

| ID | Surface & File(s) | Issue | Proposed Disposition |
|---|---|---|---|
| **2A** | `/guides/model-advisor` (`src/app/guides/model-advisor/page.tsx`) | **E8 orphan route.** Absent from `src/config/docs.ts`, `src/app/sitemap.ts`, `/search`, and docs internal links — **not** unlinked in `@prep/ui`, where `packages/ui/src/config/panelRegistry.ts:327` and `packages/ui/src/components/llm/AIModelsSettings.tsx:1228` (`"Setup Advisor →"`) both link to `/guides/model-advisor`. Lines `3-8` note definitive recommendations live in core/dashboard, not docs. Recommends deprecated `qwen3:0.6b..30b` models instead of `llm-presets.ts:22-35`, omits Ollama Cloud mode button and Tier 4 Archeology slots, has `💡` emoji (`:783`), and has `<label>`/`<select>` and button a11y bugs (`:343`, `:419`, `:541`). | **Delete route + add `308` permanent redirect** `/guides/model-advisor` -> `/guides/models` in `websites/apps/docs/next.config.js` after confirming any unique `"Why Ollama models swap, not stack"` note (`:785-791`) is covered in `/guides/models` and `/how-it-works/dynamic-model-loading`, AND update `AIModelsSettings.tsx:1228` (`-> /guides/models`) and `panelRegistry.ts:327` (`-> /guides/codebase-audit`, since the panel is `advisor`). |
| **2B** | Duplicate `/guides/team-sync` and unshipped Deployment guides (`src/config/docs.ts:60,64-69`, `guides/team-sync/page.tsx`, `guides/enterprise-deploy/page.tsx`) | **E3 / E9 / E15.** `docs.ts` lists `/guides/team-sync` twice (`Guides -> Team Sync` at `:60` and `Deployment -> Team Sync (CI/CD)` at `:65,67`), breaking active sidebar state and producing duplicate React keys and search rows in `/search`. Both `team-sync` and `enterprise-deploy` present `Tier.TEAM` / headless Docker images (`ghcr.io/magneticanomaly/prep-headless:{cpu,gpu}`) and `SourcePrep-deploy` as live when neither image nor deploy repo is published (`3I`). Both pages also duplicate cost tables (`team-sync:219-244` vs `enterprise-deploy:204-239`) and CLI blocks (`team-sync:319-334` vs `enterprise-deploy:418-433`). | **Drop the standalone `Deployment` section in `docs.ts:64-69`**. Deduplicate shared tables between `/guides/team-sync` and `/guides/enterprise-deploy`, and keep routes live with a Planned / Coming Soon banner (or pull from the sidebar until container images and `SourcePrep-deploy` publish) per Decision 5.2. |
| **2C** | Duplicate tutorials: `/getting-started` and `/getting-started/quick-start` (`src/app/getting-started/page.tsx`, `src/app/getting-started/quick-start/page.tsx`) | Both pages walk through the same install -> `prep serve` -> connect MCP -> scope -> audit sequence. Both carry factual and demo errors (`3D`). Inbound caller: `packages/ui/src/components/dashboard/UsageGuidePanel.tsx:61` links to `/getting-started/quick-start`. | **Deduplicate:** Make `/getting-started` a concise 3-step orientation landing page (Prerequisites -> Installation -> Quick Start) and keep `/getting-started/quick-start` as the single runnable Tutorial — OR merge unique details into `/getting-started`, add `308` redirect `/getting-started/quick-start` -> `/getting-started`, and update `UsageGuidePanel.tsx:61` (Decision 5.3). |
| **2D** | `/mcp/paperclip` (`src/app/mcp/paperclip/page.tsx`, `docs.ts:78`, `mcp/page.tsx:44`) | `packages/paperclip-plugin-prep/src/manifest.ts:9` is version `'0.1.0'` (**Alpha**), yet `mcp/paperclip`, `docs.ts:78`, and `mcp/page.tsx:44` (`"New"` badge) omit Alpha framing. Inbound callers: `marketing/next.config.js:40` (`/paperclip` `308` redirect) and `packages/paperclip-plugin-prep/README.md:127` both target `/mcp/paperclip`. Page mixes promotional pitch (`"Why this is different"`, `"Why This Is Novel"`, `"epistemic-first agent orchestration"`) with install, 5-tool reference, UI slots, and workflow. | **Keep `/mcp/paperclip` live with prominent Alpha (`0.1.0`) banner** on `/mcp/paperclip`, `docs.ts`, and `/mcp` (replacing `"New"` with `"Alpha"`). Strip `"Why This Is Novel"` and epistemic marketing hype; convert page to a concise `How-to` + `5-tool` summary; fix install path and a11y (`3B`, `3L`). |
| **2E** | Misnamed sidebar/H1 entries and `/how-it-works/*` shell split (`src/config/docs.ts:21,28`, `ClientLayout.tsx:53`) | `docs.ts:28` and `dynamic-model-loading/page.tsx:20` title `/how-it-works/dynamic-model-loading` as `"Local LLM Setup"`. `docs.ts:21` and `indexing/page.tsx:21` title `/how-it-works/indexing` as `"Knowledge"`. Additionally, `ClientLayout.tsx:53` (`useFullWidth`) strips the `DocsLayout` sidebar from all `/how-it-works/*` routes even though `docs.ts:18-29` lists them, leaving `ConceptPageShell`'s `<BackLink />` as the only exit. | Rename `"Local LLM Setup"` to `"Dynamic Model Loading"` and rename `"Knowledge"` to `"Knowledge & Indexing"` (`docs.ts` + H1). Add lightweight prev/next topic navigation inside `ConceptPageShell` if `useFullWidth` remains (Decision 5.6). |
| **2F** | Unused demo fixture and stale config comments (`src/components/demo-data.ts`, `next.config.js`, `src/app/sitemap.ts`) | `demo-data.ts` has 0 imports across `websites/apps/docs/src/` and contains nonexistent `npx @prep/cli init` (`:9`) and `1.4M graph nodes` (`:15`). `next.config.js:8,15` and `sitemap.ts:4` contain `Phase 130` / `Phase 138` comments; `sitemap.ts` section order differs slightly from `docs.ts` (`MCP` vs `Guides`). | **Delete `src/components/demo-data.ts`**, strip `Phase#` comments from `next.config.js` and `sitemap.ts`, and sync `sitemap.ts` section ordering and route list with `docs.ts` and `next.config.js` redirects. |

---

### Bucket D — Factual Drift, Broken Links, Demos, Hygiene Greps, and Accessibility (`3A`–`3L`)

#### `3A` — Command-by-Command CLI Drift (`/cli`, `/cli/commands`, `/cli/config`)
* `/cli` (`src/app/cli/page.tsx:34`): Falsely claims project-level overrides live in `.sourceprep/config.json` (file does not exist). Project config lives in SQLite `registry.db` (`project_registry.py:178-186`), per-project policy in `repo_policy.json` inside the index dir (`repo_policy.py:15`), project pointer in `.sourceprep/project.json` (`project_registry.py:559`), and team config in `.sourceprep/team_config.json` (`team_config.py:14`). `:14` uses generic marketing copy; `:42-43` repeats `:14`.
* `/cli/commands` (`src/app/cli/commands/page.tsx`) missing 7 core/admin/CI top-level commands (plus 4 `prep trust` subcommands) and 14 agent/Paperclip commands:
  * Core/admin/CI missing: `prep delete <project_id> [--purge]` (`cli.py:404`), `prep prune [--project|-p <id>]` (`cli.py:415`), `prep reset [--project|-p <id>] [--yes|-y]` (`cli.py:464`), `prep rules-regenerate [--ide|-i <target>] [--path <dir>] [--project|-p <id>] [--dry-run]` (`cli.py:862`), `prep sync-headless` (13 options, `cli.py:1398`), `prep relink <path> [--project|-p <id>] [--yes|-y]` (`cli.py:2156`), `prep trust {list, status, approve, revoke}` (`cli.py:2211-2279`), plus global `--host` (`127.0.0.1`) / `--port` (`8400`) options on daemon-backed commands.
  * Agent/Paperclip commands (`cli.py:1674-2137`): `hr-readiness`, `hr-generate`, `hr-roster`, `hr-audit`, `hr-sync`, `hr-adopt`, `research-run`, `research-history`, `custodian-run`, `custodian-manifest`, `agents`, `agents-discover`, `research-push`, `custodian-push` (if alpha/experimental, document under a clearly labeled `Agent & Paperclip Commands (Alpha)` section).
* `/cli/commands` signature, flag, and default drift on existing commands:
  * `prep add` (`:38`): omits `[--index-path <path>]` and `--host`/`--port` from signature.
  * `prep search` (`:58,63-64`): omits `--project` (`-p`), `-k`, `-s` from options list; `:60` casual `"Great for testing retrieval quality"`.
  * `prep context` (`:68,73-76`): signature omits `[--role <role>]`; options list omits `--project` (`-p`), `-k`, `-c`, `-r`.
  * `prep status` (`:80`): signature omits optional `[<project_id>]`.
  * `prep mcp` (`:89,93-101`): signature omits `--project`, `--daemon`, `--repo-root`, `--log-file`, `--transport`, `--host`, `--port`; options list omits `--project` (`-p`), `--host` (`127.0.0.1`), and `--port` (`8401`); `:97` omits that `--auto` defaults to `True` (`cli.py:746`).
  * `prep mcp-config` (`:104,106,109-110`): signature omits `[--project <id>] [--daemon <url>]`; omits defaults `--ide all` and `--mode auto`; `:106` uses bare `Windsurf` (note `cli.py:807` help text itself lags `mcp_config.py:81-150`, which supports `claude-code`, `claude`/`claude-desktop`, `cursor`, `vscode`, `jetbrains`, `windsurf`, `gemini`, `antigravity`, `zed`, `all`).
  * `prep models` (`:132`): cites `nomic-embed-text-v1.5` instead of exact HF repo ID `nomic-ai/nomic-embed-text-v1.5` (`embedder.py:717`).
  * `prep activity`, `prep coverage`, `prep overview`, `prep drift`, `prep flow` (`:137-185`): all omit `[--project|-p <id>]` (`cli.py:977,1117,1205,1308,1361`); `coverage` and `overview` omit fallback-to-demo note when offline.
  * `prep opportunities` (`:192,197-201`): omits `--project` (`-p`), `--refresh` (`-r`), `--source` (`-s`), `--dismissed`; `--category` (`-c`) is in `:192` signature but missing from `:197-201` options.
* `/cli/config` (`src/app/cli/config/page.tsx`):
  * `:20` states `"~/.local/share/sourceprep/ on Mac and Linux"` — `paths.py:32` uses `Path.home() / ".local" / "share" / "sourceprep"` across platforms including Windows, and Linux is not a shipped platform yet.
  * `:29-31` includes a `"Pre-Phase-113 installs"` historical note (`Phase#` violation and Reference mixing).
  * `:45` references nonexistent `--exclude` flag via API (`models.py:16` accepts `exclude_globs` JSON field).
  * `:53-115` table uses `Variable | Values | Description` instead of repo standard `Env var | Default | Purpose` and omits `PREP_HOST`, `PREP_DAEMON_URL`, `PREP_DAEMON_TOKEN`, `PREP_CORS_ALLOW_ALL`, `PREP_PROJECT`, `PREP_WORKSPACE`, `PREP_DAEMON_AUTORUN`, `PREP_SELFHEAL`, `PREP_DAEMON_MAX_RSS_GB`, `PREP_EMBED_LEGACY`, `PREP_EMBED_MAX_LEN`, `PREP_EMBED_MAX_BATCH`, `PREP_S3_ENDPOINT`, `PREP_S3_BUCKET`, `PREP_S3_PREFIX`, `PREP_S3_ACCESS_KEY`, `PREP_S3_SECRET_KEY`, `PREP_S3_REGION`, and `OLLAMA_HOST`.
  * `:79-83` `PREP_TIER` omits `monthly`/`perpetual` -> `pro` mapping and clarification that core capabilities have zero paywalls (`team_config` and `audit_log` are the only gated keys).

#### `3B` — MCP Tool, Schema, and Client Config Drift (`/mcp/*` and `packages/ui/src/config/mcpSetup.ts`)
* `/mcp` (`src/app/mcp/page.tsx:62-108`, critical): Documents only 6 MCP tools and completely omits `prep_projects` (the 7th production tool in `src/prep/mcp_tools.py:517-532`). Does not distinguish `readOnlyHint: True` (`prep`, `prep_search`, `prep_impact`, `prep_audit`, `prep_projects`) from `readOnlyHint: False` local SQLite metadata writes (`prep_observe`, `prep_concepts`). Omits `roadmap` action on `prep_audit` (`server.py:4954`). Shows Paperclip with a `"New"` badge instead of `"Alpha"` (`:44`). Shows no SSE snippet for `GET /mcp/sse` (`:59`). Embeds redundant dashboard demos (`:125-140`).
* `packages/ui/src/config/mcpSetup.ts` (rendered by `/mcp/terminal` and `/mcp/ides`, critical):
  * Claude Code (`mcpSetup.ts:43-52`): Outputs wrong file `.claude/mcp.json`, wrong key `"servers"`, and wrong global path `~/.claude/settings.json`. Per `docs/Phase154_ClaudeCode-Client-Alignment/03_CLIENT_CONTRACT.md:72-83`, Claude Code uses `.mcp.json` at project root with `"mcpServers"` and `~/.claude.json` at user scope with `"mcpServers"` (or `claude mcp add --scope user prep -- prep mcp`).
  * OpenAI Codex (`mcpSetup.ts:58-66`): Lists `file: 'MCP config or AGENTS.md'` with JSON `{"mcpServers": ...}`. `AGENTS.md` is an instruction file, not an MCP registration file (Codex registers MCP servers in `~/.codex/config.toml` or via `codex mcp add`).
  * Gemini CLI (`mcpSetup.ts:75`): States `"Safe for SourcePrep (read-only tools)"` — inaccurate because `prep_observe` and `prep_concepts` mutate local SQLite metadata (`readOnlyHint: False`). Clarify: read-only on source files and shell; `prep_observe` and `prep_concepts` write local SQLite metadata.
  * IDE registry (`mcpSetup.ts:84-169`): Covers Cursor, Devin Desktop (Windsurf), Antigravity, GitHub Copilot (`VS Code + GitHub Copilot` naming drift in `mcp/ides:22`), Zed, and Cline, while `prep mcp-config` (`mcp_config.py:109-122`) also supports JetBrains.
* `/mcp/paperclip` (`src/app/mcp/paperclip/page.tsx`):
  * `:95` wrong local install command `pnpm paperclipai plugin install ./packages/paperclip-plugin` (actual path is `./packages/paperclip-plugin-prep` per `packages/paperclip-plugin-prep/README.md:119`).
  * `:275` links `https://github.com/MagneticAnomaly/SourcePrep/tree/main/packages/paperclip-plugin-prep` (`tools/build_public_mirror.py:65` includes `packages/`, so the mirror path is valid once published, though `packages/paperclip-plugin-prep/README.md:131` needs `MIT` -> `Apache-2.0` per `E1`).

#### `3C` — Dashboard `WorkspaceShell` and Settings Drift (`/dashboard`, `/dashboard/projects`, `/troubleshooting`)
* `/dashboard` (`src/app/dashboard/page.tsx`, severe):
  * `:24-81` documents the removed pre-Phase-150 `ModularDashboard` (`"modular grid of panels"`, `"every panel is independently closeable, resizable, and rearrangeable"`, `Panel Picker dropdown`, `Toggle / Refit / Reset / Copy / Paste`, `<DemoPanelPicker />`).
  * Per `PRODUCT.md:39,77`, `App.tsx:133-148,1854-2056`, and `WorkspaceShell.tsx:99-117`, the live dashboard is an opinionated workspace with no arrangeable canvas: Left Project Rail (`ProjectList`, `+` Add Project, AI Gateway pill, Light/Dark/System theme toggle, Settings), sticky `ProjectHeader` (`Serve over MCP`, `Auto-run`, Run/Pause, freshness status, alerts), collapsible `PipelineDock` (15-stage Sync -> Enrich -> Finalize), 4 Stage views (Overview, Knowledge Scope, Explore [`Search`, `Impact`, `Atlas`, `Architecture`, `Blueprints`], Knowledge Health [`Audit`, `Opportunities`, `Concepts`]), and Right Auxiliary Pane (`Logs`, `AI & Budget`, `Connect IDE`).
  * `:88-179` lists obsolete/renamed/hidden panels (`Knowledge Status`, `Code-Graph Coverage`, `Search & Context`, `Agent Operations`, `Roadmap`, `Activity Heatmap`).
  * Inbound `#anchor` impact (`panelRegistry.ts`): `packages/ui/src/config/panelRegistry.ts:44,79,105,117,128,139,150,174,187,224,286` links to 5 `/dashboard` anchors (`#key-panels`, `#index-status`, `#search-context`, `#code-graph-coverage`, `#pipeline`). Either preserve those IDs on `/dashboard` or update `panelRegistry.ts` in Wave 0.
  * `:181-188` lists wrong Settings sub-pages (`Pipeline defaults`, `Chunking and Embeddings`, `Source globs`, `Trace`, `Integrations`, `Destructive Actions`). Actual `SettingsOverlay` (`SettingsNav.tsx:12-26`) uses Project (`Sources & Scope`, `Trace & Indexing`, `Deep Analysis`, `Danger Zone`) and Global (`AI Models`, `Appearance`, `Chunking & Embeddings`, `Pipeline Defaults`, `License`, `Integrations`).
* `/dashboard/projects` (`src/app/dashboard/projects/page.tsx`):
  * `:38-58` cites `"Code-Graph Coverage"`, `"Pipeline"`, `"Excluded tab in the Code-Graph Coverage panel"`, and `"Settings panel -> Source sub-page"` instead of `ProjectHeader` + `PipelineDock` + Knowledge Scope (`Graph Scope`, `Pinned Files`) + Settings -> Sources & Scope.
  * `:67` omits `Hard Limit (Ignore)` (`Sources.tsx:456`, 100 MB default) and omits `Serve over MCP` / `Auto-run` toggles.
  * `:71-77` renders a dead dashed screenshot placeholder (`Screenshot: Source settings sub-page / Auto-Detect Stack button + glob editor`) with `ImageIcon`.
* `/troubleshooting` (`src/app/troubleshooting/page.tsx`):
  * `:144-147` claims Log Console lives at `Settings -> Diagnostics` — false; Logs live in the Right Auxiliary Pane (`Logs` tab), while `Settings -> Diagnostics` is developer-only concurrency/swarm diagnostics.
  * `:157,196` claims `prep config max_file_bytes <bytes>` sets the default for newly created projects — false (`crud.py:93-95` reads `_srv()._default_ui_config()`, not `ui_config.json`), and the UI control lives at `Settings -> Sources & Scope -> Size Limits` (`Sources.tsx:448-452`).
  * `:172` oversimplifies `_DEFAULT_UI_CONFIG["include_globs"]` (`config_manager.py:41-156`, 100+ extensions).

#### `3D` — Getting Started, Installation, PyPI, and Platform Drift (`/getting-started/*`)
* `/getting-started/installation` (`src/app/getting-started/installation/page.tsx`):
  * `:25-65` presents `.dmg`/`.msi` desktop installers from `sourceprep.io/download` as the sole install path, omitting closed-beta status (`IS_BETA_MODE = true` on `sourceprep.io/download`), omitting source-build instructions (`scripts/build_wheel.sh` + `maturin build --release` + `pip install` local wheels, Python 3.11+, Node 20, Rust per `README.md:220-233`), and omitting an explicit warning that no PyPI wheels exist yet (`pip install prep` does not work).
  * `:43,47` uses internal `"planned post-MVP"` jargon instead of `"planned"`.
  * `:81-90` (`E14`) states `"License activation and checkout for paid tiers are not yet available"`, while root `LICENSE` is Apache-2.0 and `Settings -> License` / Lemon Squeezy validation exist in code (`License.tsx`, `lemon_squeezy.py`); replace with a concise Apache-2.0 note linking to `https://sourceprep.io/pricing` and `CHARTER.md`.
* `/getting-started` and `/getting-started/quick-start`:
  * `getting-started:36` uses `"planned post-MVP"`.
  * `getting-started:16` (`"in under 10 minutes"`) and `quick-start:19` (`"The 5-Minute Guide"`) state unverified timings; `getting-started:61` (`"For a 50k file repo, the Rust trace index takes less than a second once semantic indexing wraps up"`) conflicts with `PRODUCT.md:45` (45-90 min builds on large repos).
  * `getting-started:78,87,95` and `quick-start:57,62` list bare `Windsurf`, unverified `Zed` in card vs canonical client list, and stale `"Both editors use stdio"` (`:87`).
  * `getting-started:113` (`"Graph Scope panel"`) and `quick-start:77` (`"Scope panel"`) omit the top-level Knowledge Scope section name.
  * `quick-start:87` fabricates marketing-site output (`8 design docs and 18 React components`, `EnhancedHero.tsx`, `ParallaxController.tsx`).
  * `getting-started:124` (`"No LLM required"`) and `quick-start:103` (`"no LLM required"`) need Decision 3D scoping: deterministic audit analyzers need no LLM, while graph enrichment uses local Ollama/LM Studio or cloud BYOK LLMs.
  * `getting-started:142` refers to `"Smart Compression"` (sidebar uses `"Context Compression"`, matching `marketing` `broadsheetContent.ts:47` drift) and teases `"Language-aware compression for docs is on the roadmap"` (remove after LLMLingua-2 removal).
  * `getting-started:26` uses `"The 'Trust Loop'"` internal jargon; `quick-start:102` has ungrammatical `"Once orienting your agent"`; `quick-start:122` hedges `"mostly"`.

#### `3E` — Parser Languages, Chunking, Pipeline Stages, Context, and Compression Drift (`/how-it-works/*`)
* `/how-it-works/indexing` (`:180-192`): Falsely claims files are parsed with Tree-sitter and chunked at function/class boundaries (`src/prep/core/chunking.py:315-360` `chunk_code()` chunks code by character count `max_chars=2000`, `overlap_chars=200`; Tree-sitter builds the Code Graph). Claims `"15+ languages"` parsed by Tree-sitter (`prep-parser/Cargo.toml:15-24` and `lib.rs:196-208` parse 8 code languages + Markdown; 11 other keys in `supported_languages()` return empty `ParseResult::default()`). `:183` claims unverified `"usually under 200 ms"`; `:198` needs Decision 3D note clarifying local/BYOK LLM enrichment runs separately.
* `/how-it-works/code-graph` (`:52,54`): Unverified `"parses ~50k files in seconds"`; `:54` should note Markdown structural parsing and file-level nodes for non-AST languages instead of `"— and growing"`. `:38` `"no LLM in the loop"` should clearly note Stage 2 (`INFERRED_EDGES`) and Stages 3-15 layer optional local/BYOK LLM enrichment.
* `/how-it-works/graph-enrichment` (`:33,35`): Labels Stage 6 as `DEEP_REASONING` instead of `ENRICHMENT` and Stage 8 as `MODULE_SYNTHESIS` instead of `CLUSTERING` (`src/prep/services/pipeline/stages.py:22-24`), and renders literal markdown backticks in HTML (``Stage id `enrichment`.`` and ``Stage id `clustering`.``).
* `/how-it-works/context` (`:33,49,143`): `:143` states `Max chars: Default: 6,000` (`src/prep/api/routers/projects/models.py:48` sets `max_chars = 12000`). `:49` claims `"Documentation passes through with structural compression only"` (`search.py:429-432` passes doc-role chunks verbatim with `effective_lod = 0`, `compression_ratio = 1.0`). `:33` links `/mcp` for the 7-intent taxonomy instead of `/how-it-works/smart-search`.
* `/how-it-works/compression` (`:39,58-96,187,257-266,290-298`):
  * `:257-266` lists 15 languages for LOD signature/import extraction (`Python`, `TypeScript`, `JavaScript`, `Rust`, `Go`, `Java`, `Kotlin`, `Swift`, `C#`, `C++`, `C`, `PHP`, `Ruby`, `Dart`, `Scala`). Because `LODExtractor.extract()` (`lod_extractor.py:635-650`) requires `file_symbols` from `trace_nodes.jsonl` for `lod >= 2` and `prep-parser` only extracts AST symbols for 8 code languages + Markdown, `Kotlin`, `Swift`, `C#`, `PHP`, `Ruby`, `Dart`, and `Scala` silently fall back to LOD 0.
  * `:290-298` (`#language-compression`) retains the removed LLMLingua-2 roadmap section (`~178 MB` BERT docs compression). Purge this section and remove `language-compression` from `SECTIONS`.
  * `:58-96` omits `LOD 2.5 (sigs + docstrings)` from the `Levels of Detail` table even though `:136,142` and `context_tier.py:64,78` (`lod=25`) use it.
  * `:187` claims `prep_search` automatically LOD-compresses results — clarify `prep` / `/context` and MCP context-assembly calls apply LOD compression, whereas raw `/search` (`search.py:32-99`) does not.
  * `:39` `"including the $0 self-hosted build"` -> `"Apache-2.0 open-source build"`.

#### `3F` — Embeddings, Models, Batching, Concurrency, and Smart Search Drift
* `/how-it-works/embeddings` (`:27-191`) and `/guides/models` (`:148-151`): `E12` slug mismatch between prose (`nomic-embed-code`) and pull commands (`ollama pull manutic/nomic-embed-code`), plus `embedder.py:64` missing `query_prefix` and `packages/ui/src/lib/llm-presets.ts:28` still listing `'nomic-embed-code'`.
* `/how-it-works/embeddings` (`:85-87` vs `:140,159`): Self-contradicts by stating automatic CoreML/CUDA/DirectML GPU acceleration at `:85-87` while table `:140` says `GPU? None` and `:159` says CPU-only. Also `:37,148-150` cites `"39 code-retrieval queries across a 22-file fixture"` (`82.1%` / `84.6%`) — verify or attribute benchmark source.
* `/how-it-works/dynamic-model-loading` (`:90,152,221,239`): `:152` falsely claims LM Studio is `"Apple Silicon only"` (`model_readiness.py:359-615` uses LM Studio's HTTP `/api/v1/*` API cross-platform on macOS, Windows, and Linux). `:29-32,158,221` undersells local/private Ollama and frames Ollama Cloud casually; align with Decision 3D. `:239` mentions Linux for Ollama without clarifying SourcePrep itself runs on macOS and Windows (`Linux planned`). `:90` leaks internal repo path `src/prep/core/context_config.py`.
* `/guides/models` (`:52,58,94,99,104,128`) and model list reconciliation: Lists stale `kimi-k2.6:cloud` (`packages/ui/src/lib/llm-presets.ts:27-35` uses `kimi-k2.5:cloud`, `qwen3-coder-next:cloud`, `gemini-3-flash-preview:cloud`, and `gemma3:12b`/`27b` instead of removed `qwen3` 8b/14b/30b, while `src/prep/core/context_config.py:41-49` and `dynamic-model-loading:71-84` track `qwen3.5:35b-a3b` and `qwen3.5:122b-a10b`). Lock one canonical local + cloud recommendation table across `guides/models`, `dynamic-model-loading`, and `demos.tsx` (Decision 5.4). `:128` claims 5 slots, omitting Tier 4 Deep Codebase Archeology (`Subsystem Archeologist` and `Archeology Coordinator`, 7 slots total in `AIModelsSettings.tsx:950-1050`).
* `/guides/byok-batching` (`:68-69,77-78,89-119`): Needs `E6` wording scoping `"No data is sent to SourcePrep servers"` to BYOK code/analysis data and direct provider calls. Profile table (`:89-119`) omits `Cloud Small` (`BatchProfileName.CLOUD_SMALL`, 16K limit, 3-8 items/call in `batch_profiles.py:46,126-137`) and lists uniform `50-100` items for `Claude Sonnet 4.6+` whereas `batch_profiles.py:84-95` sets stage-specific caps (`EPISTEMIC_DOC: 15`, `CLUSTERING: 30`, `INFERRED_EDGES: 50`, `CATALOGUE_*: 100`). `:68-69` cites static `150` / `3000` line limits, whereas `epistemic_enrichment.py:1191,1501` scales code lines (`150` / `600` / `4000`) and caps narrative docs at `500` or `2000`.
* `/guides/concurrency-discovery` (`:86,104,178,205`): `:178` claims reset restores jumpstart `5`, whereas `compute.py:507-509` resets `fixed_plan` (Ollama Cloud) back to `max_concurrent` in `congestion_avoidance`. Verify `"in dev builds"` (`:86,205`) vs `developer_debug_mode`, and verify current Ollama Cloud plan tier names (`:104`).
* `/how-it-works/smart-search` (`:172`): `"no telemetry"` conflicts with local MCP SQLite telemetry (`PRODUCT.md:53`); change to `"no network calls or external telemetry"`.

#### `3G` — Audit Pipeline and Guides Factual Drift (`/guides/codebase-audit`, `/guides/knowledge-scope`, `/guides/path-weights`, `/troubleshooting`)
* `/guides/codebase-audit` (`:32-33,110-111,125-128,254-255,343`, critical):
  * Falsely claims `prep_audit` with `action="scan"` runs the 11 analyzers and `"Set synthesize: true to also generate LLM reports"`. In `src/prep/mcp/server.py:4967-4973`, `action="scan"` runs `tool_audit_structural()` (4 structural categories: `coupling`, `cycles`, `hub_concentration`, `concept_violation`), and `synthesize` is a legacy no-op never forwarded by `prep_audit` dispatch. The 11 analyzers run via `action="verify"`, pipeline stage `audit`, or `prep opportunities` (`runner.py:36-75`).
  * Falsely claims automation checks `"auto_config.finalize"` (`:32-33,343`); `src/prep/services/auto_run.py:6` removes `auto_config` in favor of `config.auto_rebuild.enabled` and `audit_config.auto_run_after_deep` / `auto_synthesize`.
  * `:125-128` omits `advise` (`mcp_tools.py:267`) and `roadmap` (`server.py:4954`). `:37` uses internal `"AutoAudit V2"` puffery (`Copy AI Command` vs `demos.tsx:989` `mcp_command`). `:332` caption mentions `"Pi Agent status"`.
* `/guides/knowledge-scope` (`:100,109-135,169-206`): `:100` claims auto-rebuild is `"on by default for Pro/Teams/Enterprise as a convenience"` (`CHARTER.md:57-62`: no tier differences in core app; `auto_rebuild.enabled` defaults `False` in `config_manager.py:184`). Omits `POST /scope/rebuild` (`scope.py:199`) and named Scopes (`scopes`, `auth-feature` shown in `DemoFolderTreeKnowledgeScope`).
* `/guides/path-weights` (`:93-96`): Claims colored dots show indexing status (`indexed`, `pending`, `ignored`), whereas `DemoFolderTreePathWeights` (`demos.tsx:303-337`) renders path weights inside `FolderTreePanel`. Verify `"Auto-Detect Stack"` button (`:175-221`) against current `Sources.tsx` if any part remains.
* `/troubleshooting` (`:60,77,91,124-125`): `:60` cites wrong config key `embedding_source` (actual key is `llm_config.embedding.source` in `config_manager.py:334-335` and `cli.py:1056`; note `:65` `nomic-embed-text` is valid per `embedder.py:78-83`). `:77` falsely claims `prep mcp --debug` reports embedder activity in default server mode (only `--mode direct` runs in-process). `:91` omits `prep coverage` fallback to sample data when offline. `:124-125` omits `--daemon http://127.0.0.1:8400` and misstates cwd `--auto` mode (`True` in server mode too).

#### `3H` — Licensing, Phone-Home, and Teams Sync Drift (`/guides/enterprise-deploy`, `/guides/team-sync`)
* `/guides/enterprise-deploy` (`:248,252,275-303`): E5 and E13 falsehoods: claims `"does not phone home"` and `"No internet required after activation"` while citing `Phase 146`, contradicting `lemon_squeezy.py:41-154` (7-day validation against `api.lemonsqueezy.com`, 30-day offline grace) and planned Ed25519 offline verification (`licensing.py:24`). Feature table (`:275-303`) marks `Air-gapped deployment` and `VPC deployment` as `"Available"` despite unpublished container images (`E15`).
* `/guides/team-sync` (`:144-153,326,332-333`) and `/guides/enterprise-deploy` (`:360-409,425,431-432`):
  * Neither page documents that `strip_source_content` defaults to `False` (`remote_sync.py:53,67-78`, source included in sync uploads by default).
  * Both document `--api-key`, `--s3-access-key`, and `--s3-secret-key` without noting `cli.py:1452-1462` deprecates all three flags in favor of environment variables.
  * `team_config.json` tables conflict with `team_config.py:128-380` (omitting `format_version`, `enforcement.mode`, `features.trace_enabled_default`, `models.*`, and `admin_policy`, while listing `sync.*` read by `remote_sync.py:59`).

#### `3I` — Broken/Dead External Links, Inbound `@prep/ui` Links, and Support URL Split
* `SourcePrep-deploy` (7 dead links — E2/E15): `guides/enterprise-deploy/page.tsx:125,171,190,446` and `guides/team-sync/page.tsx:191,278,385`.
* `ghcr.io/magneticanomaly/prep-headless` (10 unpublished image refs — E15): `guides/enterprise-deploy/page.tsx:53,59,83,84,113` and `guides/team-sync/page.tsx:64,70,116,259,265`.
* Inbound `@prep/ui` link issues into `docs.sourceprep.io` (details in §4.1):
  * `packages/ui/src/components/site/SiteHeader.tsx:96`: Fallback search navigates to `https://docs.sourceprep.io?q=...` (missing `/search` path and ignoring dev `DOCS_URL`; affects `payments/ClientLayout.tsx`, which omits `onSearch`).
  * `packages/ui/src/config/panelRegistry.ts:327` and `AIModelsSettings.tsx:1228`: Link to `/guides/model-advisor` (scheduled for `308` -> `/guides/models` in `2A`).
  * `packages/ui/src/config/panelRegistry.ts:44,79,105,117,128,139,150,174,187,224,286`: Link to 5 `/dashboard#*` anchors (`3C`).
  * `packages/ui/src/components/dashboard/UsageGuidePanel.tsx:61`: Links to `/getting-started/quick-start` (keep route or update if Decision 5.3 merges it).
* Support URL split across properties: `SiteFooter.tsx:150,163`, `docs/ClientLayout.tsx:12,35`, `marketing/ClientLayout.tsx:12`, `payments/page.tsx:60`, and `payments/success/page.tsx:31` point to `https://support.sourceprep.io` (deferred per `MARKETING_NAV_CANONICAL.md:24`), while `docs.ts:87`, `docs/app/page.tsx:52`, and `marketing/pricing/page.tsx:218` point to `https://sourceprep.io/support`.
* Positive checks in `websites/apps/docs`: 0 links to pruned `sourceprep.io` routes (`/blog`, `/rss`, `/_careers`, `/community`, `/immune-system`, `/paperclip`, `/claude-code`, `/integrations`, `/about`, `/setup`, `/compare/prep-vs-*`); 0 old X links (`ClientLayout.tsx:42` uses `https://x.com/SourcePrep`); 0 broken internal docs `href`s or `#hash` anchors; 0 `pip install prep` hits.

#### `3J` — Hygiene Grep Violations (Exact `file:line` in `websites/apps/docs` and `@prep/ui`)
* `Phase\s*[0-9]+` (7 hits in `docs`): `websites/apps/docs/next.config.js:8,15` (comments); `websites/apps/docs/src/app/sitemap.ts:4` (comment); `dashboard/page.tsx:41` (`Phase 137b` in JSX comment); `guides/enterprise-deploy/page.tsx:252,287` (`Phase 146 crypto refresh` in prose and table); `src/components/demos.tsx:1032` (`Phase 120` in demo fixture). Plus `packages/ui/src/lib/llm-presets.ts:18-26` (`Phase 112` / `Phase 44` comments).
* Bare `Windsurf` outside `Devin Desktop (Windsurf)` (18 hits in `docs`): `src/config/docs.ts:76`; `app/page.tsx:27`; `app/sitemap.ts:6` (comment); `cli/commands/page.tsx:106,109`; `getting-started/page.tsx:78,95`; `getting-started/quick-start/page.tsx:57,62`; `guides/codebase-audit/page.tsx:97`; `how-it-works/compression/page.tsx:133`; `how-it-works/graph-enrichment/page.tsx:42` (`.windsurf/`); `mcp/page.tsx:27,60`; `mcp/ides/page.tsx:22`; `troubleshooting/page.tsx:38,43,136`. Plus `@prep/ui`: `mcpSetup.ts:8` (comment), `TechStackMatrix.tsx:31`, `OverviewCanvas.tsx:265`, `FeatureBlocks.tsx:217,256`, and frozen `heroes/focus.tsx:22`, `heroes/swiss.tsx:31`.
* `epistemic` (16 hits in `docs` + `@prep/ui`): `app/page.tsx:63`; `guides/byok-batching/page.tsx:68`; `guides/codebase-audit/page.tsx:29,226,341`; `guides/models/page.tsx:117,199`; `how-it-works/graph-enrichment/page.tsx:33,36,192,224,313`; `mcp/paperclip/page.tsx:31,62,256`; `src/components/demos.tsx:1204`; plus `packages/ui/src/components/site/SiteFooter.tsx:65`, `panelRegistry.ts:266`, `HealthScannerPanel.tsx:304`, `SpaghettiFinderPanel.tsx:207,239`, `RoadmapPanel.stories.tsx:125,153`, and frozen `heroes/yale.tsx:22`.
* `LLMLingua-2` (1 hit in `docs` + `@prep/ui`): `how-it-works/compression/page.tsx:294`; plus `packages/ui` `TechStackMatrix.tsx:38,41,44,183` and `researchSources.ts:180-189,269-280`.
* `S3 bucket` (3 hits in `docs` + 2 in `@prep/ui`): `guides/enterprise-deploy/page.tsx:387,429`; `guides/team-sync/page.tsx:330`; plus `packages/ui/src/components/team/SyncStatusCard.tsx:30,67` (`"from team S3 bucket"` / `"from your team's S3 bucket"`, rendered on docs via `DemoSyncStatusUpToDate`).
* `"no-LLM"` / `"no LLM"` (5 scoped hits in `docs`): `getting-started/quick-start/page.tsx:103`; `guides/codebase-audit/page.tsx:53,181`; `how-it-works/code-graph/page.tsx:38`; `how-it-works/smart-search/page.tsx:38`. All 5 refer to deterministic sub-operations, but wording must avoid implying SourcePrep runs without an LLM overall (Decision 3D).

#### `3K` — Demos and Interactive Widget Bugs (`demos.tsx`, `cli-demos.tsx`, `@prep/ui`)
* Aliased scripts all playing one conversation (`packages/ui/src/components/console/demo-scripts.ts:67-107`): All 31 named exports (including the 10 imported by `cli-demos.tsx`: `prepSearchDemo`, `prepTldrOverviewDemo`, `auditPrSanityCheckDemo`, `impactExtractServiceDemo`, `searchRetryReuseDemo`, `conceptsTransactionRuleDemo`, `ideDoubleSubmitFixDemo`, `ideLoadingSkeletonDemo`, `ideAddCsvExportDemo`, `prepOverviewDemo`) alias `claudeDesktopDemo` (`verify_webhook_token`), causing false captions on `/troubleshooting:215`, `/dashboard:200`, `/getting-started:47,133`, `/getting-started/quick-start:34`, and `/cli:60`. Both `AnimatedCLI.tsx:14-20` and `AnimatedIDE.tsx:13-15` stub-render `AnimatedDesktop` (which ignores `file_open` and `code_edit` at `:301-305`), even though `TerminalDemoRenderer.tsx`, `IDEDemoRenderer.tsx`, and 32 authentic scripts in `packages/ui/src/stories/console/demo-variants.ts` already exist ready to restore (§4.2).
* Stale data and comments in `src/components/demos.tsx`: `:365-367,528` (deprecated `qwen3:4b/8b/14b/30b`, `mistral`, and `deepseek-coder-v2` model names, plus `AIModelsSettings.tsx:1233-1238`); `:573` (`max_chars: 6000` instead of `12000`); `:635-663` (`DemoContextOutput` omits `lod` and `compression_ratio` on mock chunks while captions on `/how-it-works/context:118` and `/compression:244` claim LOD badges appear); `:522-527` (`DemoModelCardConnected` renders `Large Model` / `mistral`, contradicting `/how-it-works/embeddings:182` caption); `:492-505` (`DemoLLMStatusWidget` renders `qwen2.5:3b`, contradicting `/guides/concurrency-discovery:94` caption); `:814,858,978` (`llama3.2:3b` and `"handles all 9 pipeline stages inline"` instead of 15 stages); `:1032` (`Phase 120`); `:1204` (`epistemic intelligence engine`); `:1224` (`http://0.0.0.0:8400`); `:1372` references nonexistent `DemoFullDashboard.tsx`.
* Interactive widget accessibility: `DemoFrame` (`demos.tsx:108`) sets `overflow-hidden` with fixed `height` (`400`-`680`px), risking clipped content at 375px or 200% zoom (`WCAG 1.4.10`). `AuditPanel.tsx:525-544` tab buttons lack `role="tablist"`, `role="tab"`, `aria-selected`, and arrow-key navigation. `AnimatedDesktop.tsx:345` `"New chat"` `<button>` lacks `type="button"` and handler, and `#8A887F` on `#FAF9F5` (~3.38:1) fails WCAG AA 4.5:1 for small text (`11.5px`-`12.5px`).

#### `3L` — Shell, Landmark, and Accessibility (WCAG) Bugs
* Nested `<main>` landmarks on 32 of 33 docs routes (critical):
  * On `/how-it-works/*` (8 routes): `ClientLayout.tsx:62` wraps children in `<main className="flex-1">`, and `ConceptPageShell.tsx:67` renders a second `<main>`.
  * On 24 standard routes (every route except `/`): `DocsLayout.tsx:71` wraps `<article>` in `<main>`, and all 24 `page.tsx` files wrap their JSX in a second `<main>` (`<main><article><main>...</main></article></main>`). Fix by replacing the inner `<main>` with `<div>` in `ConceptPageShell.tsx:67` (or conditionalizing `ClientLayout.tsx:62`) and unwrapping `<main>` from the 24 standard `page.tsx` files. (Note §4.3: sibling apps `payments`, `support`, and `marketing/research` also have nested `<main>` landmarks.)
* Duplicate HTML `id` attributes (5 of 8 `/how-it-works/*` routes): Wrapping `<AnchorHeading id="x">` inside `<section id="x">` creates duplicate IDs on `indexing` (`#under-hood`, `#initialize`), `code-graph` (`#beyond`), `graph-enrichment` (all 5 lower sections), `context` (`#retrieval` on `<section>` + `<div>`, and `#ui-controls`), and `embeddings` (all 5 sections). Keep `id` on `<section>` only (or on `AnchorHeading` only).
* Missing route `metadata` (7 of 8 `/how-it-works/*` routes): Only `smart-search/page.tsx:5-9` exports `metadata`; the remaining 7 pages fall back to `"SourcePrep Documentation"`.
* Unused icon/component imports in docs pages: `ImageIcon` in `getting-started/page.tsx:1`, `dashboard/projects/page.tsx:1`, `guides/models/page.tsx:1`, `guides/knowledge-scope/page.tsx:1`; `Button` in `search/page.tsx:5`.
* Heading hierarchy skips: `/` (`h1` -> `h3` at `:77`); `/getting-started` (`h1` -> `h3` at `:26`, `h3` Next Steps inside `h2` at `:138`); `/getting-started/installation` (`h3` Next Steps under `h2` at `:100`); `/guides/path-weights` (`h2` -> `h4` at `:183,200`); `/guides/byok-batching` (`h1` -> `h4` at `:21`, `h2` -> `h4` at `:177`); `/guides/concurrency-discovery` (`h1` -> `h4` at `:22`, `h2` -> `h4` at `:212`); `/mcp` (`h1` -> `h3` at `:23,33,43`); `/mcp/paperclip` (`h1` -> `h3` at `:22`); `/cli/commands` (mixes `h2` and `h3` commands); `DocsSidebarNav.tsx:36` renders `<h4>` inside sidebar outside `<main>`.
* Form labels, nav landmarks, and keyboard focus (`@prep/ui` + docs):
  * `SiteHeader.tsx:142,185`, `MobileDocsDrawer.tsx:63`, `search/page.tsx:53-60` (`<input>` has `autoFocus`, no `<label>`/`aria-label`), and `guides/model-advisor/page.tsx:343` (`<label>` not bound to `<select>`) lack accessible labels.
  * `SiteHeader.tsx:149` displays a non-functional `<kbd>⌘K</kbd>` badge with no keydown handler.
  * `SiteHeader.tsx:123`, `DocsSidebarNav.tsx:20`, `MobileDocsDrawer.tsx:74`, and `ConceptPageShell.tsx:88` `<nav>` elements lack `aria-label`.
  * `MobileDocsDrawer.tsx:55` (`role="dialog"`) lacks focus trap and focus restoration on close.
  * `AnchorHeading.tsx:33-40` copy link uses `opacity-0 group-hover:opacity-100` without `focus:opacity-100` / `group-focus-within:opacity-100`.
  * `SiteFooter.tsx:73-86,92` social icons (GitHub, LinkedIn, Email) lack `aria-label` or SVG `<title>`, and `grid-cols-2 sm:grid-cols-3` leaves an empty 3rd column.
  * `mcp/terminal/page.tsx:19` SVG icon lacks `aria-hidden="true"`.
* Tables, code blocks, theme tokens, and emojis: Zero of 93 `<th>` elements across 14 docs pages set `scope="col"` (79 across 13 pages excluding `guides/model-advisor`). `guides/knowledge-scope:109-135` and `guides/path-weights:108-124` use `<div>` instead of `<pre><code>` for curl commands. `mcp/paperclip:85,93` hardcode `bg-[#1a1a2e]` instead of theme tokens. Emojis appear in `how-it-works/dynamic-model-loading:144-152` (`✅`), `guides/models:228` (`💡`), `guides/byok-batching:22,178` (`🔒`, `💡`), `guides/concurrency-discovery:23,74,213` (`🛟`, `🔒`, `🤖`), and `guides/model-advisor:783` (`💡`).

---

## 3. Complete 33-Route Diátaxis and Disposition Matrix

| # | Route | File (`websites/apps/docs/src/app/...`) | Current Diátaxis State | Target Single Type | Bucket(s) | Actionable IDs | Proposed Disposition |
|---|---|---|---|---|---|---|---|
| 1 | `/` | `page.tsx` | Reference (card-wall hub) | Reference | B, D | `1A`, `3I`, `3J`, `3L` | Keep and rewrite: replace card wall, fix E7 lede, `Devin Desktop (Windsurf)`, `h1 -> h2`, Support link |
| 2 | `/search` | `search/page.tsx` | Reference (search utility) | Reference | D | `2B`, `3L` | Keep and fix: unwrap `<main>`, add `<label>` (drop `autoFocus`), remove `Button`, fix `docs.ts` dup, clarify/expand scope |
| 3 | `/troubleshooting` | `troubleshooting/page.tsx` | Mixed (How-to + Ref + Explanation) | How-to | B, D | `1B`, `3C`, `3G`, `3J`, `3K`, `3L` | Keep and rewrite: flatten 10 cards, fix `llm_config.embedding.source` / Log Console / `prep config` / `prep mcp`, strip aside |
| 4 | `/getting-started` | `getting-started/page.tsx` | Mixed (Tutorial + Overview + Callout) | Tutorial | C, B, D | `2C`, `3D`, `3J`, `3K`, `3L` | Deduplicate with `/getting-started/quick-start` (short orientation hub or merge), fix `h1 -> h3`, Decision 3D, demos, unused `ImageIcon` |
| 5 | `/getting-started/installation` | `getting-started/installation/page.tsx` | Mixed (How-to + Licensing prose) | How-to | D, B | `3D`, `3L` | Keep and rewrite install path: add beta source-build steps + no-PyPI warning, align `E14` Apache-2.0 note, fix `h2 -> h3` and `<main>` |
| 6 | `/getting-started/quick-start` | `getting-started/quick-start/page.tsx` | Tutorial | Tutorial | C, D | `2C`, `3D`, `3J`, `3K`, `3L` | Canonical runnable Tutorial (or merge into `/getting-started` + `308` + `UsageGuidePanel.tsx:61`), fix `Knowledge Scope`, Decision 3D, fabricated output |
| 7 | `/dashboard` | `dashboard/page.tsx` | Mixed (Explanation + old Reference) | Explanation | D, B | `3C`, `3J`, `3K`, `3L` | Major rewrite around `WorkspaceShell` (`Overview`, `PipelineDock`, `Knowledge Scope`, `Explore`, `Knowledge Health`, `SettingsOverlay`), sync `panelRegistry.ts` anchors, fix `<main>` |
| 8 | `/dashboard/projects` | `dashboard/projects/page.tsx` | How-to | How-to | D, B | `3C`, `3L` | Keep and update labels (`Knowledge Scope`, `Sources & Scope`, `Serve over MCP`, `Auto-run`), delete dashed screenshot box & `ImageIcon`, fix `<main>` |
| 9 | `/cli` | `cli/page.tsx` | Reference (hub) | Reference | D, B | `3A`, `3K`, `3L` | Keep and fix: unwrap `<main>`, replace nonexistent `.sourceprep/config.json`, fix/remove `prepSearchDemo` mismatch |
| 10 | `/cli/commands` | `cli/commands/page.tsx` | Reference | Reference | D, B | `3A`, `3J`, `3L` | Keep and reconcile all 41 + 4 commands/flags/defaults vs `src/prep/cli.py`, standardize `h2`/`h3`, unwrap `<main>` |
| 11 | `/cli/config` | `cli/config/page.tsx` | Mostly Reference (`Phase 113` aside) | Reference | D, B | `3A`, `3J`, `3L` | Keep and clean: delete `Phase-113` note, fix OS & `exclude_globs`, use `Env var | Default | Purpose` with full env list, unwrap `<main>` |
| 12 | `/how-it-works/indexing` | `how-it-works/indexing/page.tsx` | Mixed (Explanation + How-to + Ref) | Explanation | B, C, D | `1C`, `2E`, `3E`, `3L` | Refactor to `Explanation`: fix `chunk_code()` & 8 AST + Markdown truth, extract CLI/UI steps, fix title, IDs, metadata, `<main>` |
| 13 | `/how-it-works/code-graph` | `how-it-works/code-graph/page.tsx` | Mostly Explanation | Explanation | B, D | `1D`, `3E`, `3J`, `3L` | Keep and polish: drop `~50k files` & puffery, clarify 8 AST + Markdown vs LLM edges, fix duplicate ID, metadata, `<main>` |
| 14 | `/how-it-works/graph-enrichment` | `how-it-works/graph-enrichment/page.tsx` | Mixed (Explanation + Stage Reference) | Explanation | B, D | `1E`, `3E`, `3J`, `3K`, `3L` | Tighten copy: fix Stage 6/8 names & raw backticks, reduce `epistemic`, fix demo model, 5 duplicate IDs, metadata, `<main>` |
| 15 | `/how-it-works/context` | `how-it-works/context/page.tsx` | Mixed (Explanation + UI Reference) | Explanation | B, D | `1F`, `3E`, `3K`, `3L` | Refactor: fix `max_chars=12000`, LOD 0 doc passthrough, `/how-it-works/smart-search` link, `DemoContextOutput`, IDs, metadata, `<main>` |
| 16 | `/how-it-works/embeddings` | `how-it-works/embeddings/page.tsx` | Mixed (Explanation + How-to + API Ref) | Explanation | B, D | `1G`, `3F`, `3K`, `3L` | Split setup to `/guides/models` and API to HTTP API Ref (Decision 5.4); fix E12 `manutic/nomic-embed-code`, GPU contradiction, demo caption, IDs, metadata |
| 17 | `/how-it-works/compression` | `how-it-works/compression/page.tsx` | Mixed (Explanation + How-to + Ref) | Explanation | B, D | `1H`, `3E`, `3J`, `3K`, `3L` | Refactor: purge LLMLingua-2, fix 8-language AST fallback & `LOD 2.5` table, `prep` vs `/search`, `Windsurf`, demo, metadata, `<main>` |
| 18 | `/how-it-works/smart-search` | `how-it-works/smart-search/page.tsx` | Explanation | Explanation | A, D | `3F`, `3J`, `3L` | Keep (Bucket A): fix `"no telemetry"` -> `"no network calls or external telemetry"`, trim 2 negation lists, fix `<main>` |
| 19 | `/how-it-works/dynamic-model-loading` | `how-it-works/dynamic-model-loading/page.tsx` | Mixed (How-to + Explanation + Ref) | Explanation | B, C, D | `1I`, `2E`, `3F`, `3L` | Split hardware guide to `/guides/models`, rename back to `"Dynamic Model Loading"`, fix LM Studio OS & 3D framing, emojis, metadata |
| 20 | `/guides/models` | `guides/models/page.tsx` | Mixed (Ref + Explanation + How-to) | How-to | B, D | `1J`, `3F`, `3J`, `3L` | Revise as `How-to`: absorb hardware sizing & embedding setup, align canonical model table & 7 slots, strip emojis, `ImageIcon`, `<main>` |
| 21 | `/guides/knowledge-scope` | `guides/knowledge-scope/page.tsx` | Mixed (Explanation + How-to + API Ref) | How-to | B, D | `1K`, `3G`, `3L` | Tighten to `How-to`: collapse duplicate API/card blocks, fix `auto_rebuild` default & `scope/rebuild`, remove `ImageIcon`, fix `<pre><code>` & `<main>` |
| 22 | `/guides/path-weights` | `guides/path-weights/page.tsx` | Mixed (Explanation + How-to + Ref) | How-to | B, D | `1L`, `3G`, `3L` | Tighten to `How-to`: trim Project Settings globs (`:175-221`), fix dot-status drift, `h2 -> h4` skip, `<pre><code>`, `<main>` |
| 23 | `/guides/codebase-audit` | `guides/codebase-audit/page.tsx` | Mixed (Explanation + How-to + Ref) | How-to | D, B | `3G`, `3J`, `3L` | Rewrite/fix: correct `prep_audit` `scan` vs `verify`/pipeline, drop `synthesize: true` & `auto_config.finalize`, strip puffery, fix `<main>` |
| 24 | `/guides/audit-enrichment` | `guides/audit-enrichment/page.tsx` | Mostly How-to | How-to | A, D | `3G`, `3L` | Keep (Bucket A): add `"observations"` to `prep` JSON example, check SARIF 2.0.0/2.1.0, trim `"Typical"`, fix `<main>` |
| 25 | `/guides/byok-batching` | `guides/byok-batching/page.tsx` | Explanation | Explanation | B, D | `1M`, `3F`, `3J`, `3L` | Keep `Explanation` and fix: E6 wording, add `Cloud Small` + dynamic line limits, sentence-case headers, strip emojis, `h4` skips, `<main>` |
| 26 | `/guides/concurrency-discovery` | `guides/concurrency-discovery/page.tsx` | Mixed (How-to + Explanation) | How-to | B, D | `1N`, `3F`, `3K`, `3L` | Tighten to `How-to`: reorder steps first, fix `fixed_plan` reset note & `DemoLLMStatusWidget` caption, strip emojis, `h4` skips, `<main>` |
| 27 | `/guides/team-sync` | `guides/team-sync/page.tsx` | Mixed (How-to + Explanation + Ref) | How-to | C, D | `2B`, `3H`, `3I`, `3J`, `3L` | Drop duplicate Deployment nav; mark "Coming soon" until images ship; document `strip_source_content=False`, deprecated flags, E15 |
| 28 | `/guides/enterprise-deploy` | `guides/enterprise-deploy/page.tsx` | Mixed (How-to + Ref) | How-to | C, D | `2B`, `3H`, `3I`, `3J`, `3L` | Hold/mark planned behind E15; fix E5/E13 phone-home falsehoods, remove `Phase 146`, deduplicate vs `team-sync`, fix schema & `<main>` |
| 29 | `/guides/model-advisor` | `guides/model-advisor/page.tsx` | Interactive Widget + Reference | Reference | C, D | `2A`, `3F`, `3L` | **Delete route + `308` redirect** to `/guides/models` (porting unique VRAM-swap note and updating `panelRegistry.ts:327` & `AIModelsSettings.tsx:1228`) |
| 30 | `/mcp` | `mcp/page.tsx` | Mixed (Hub + Expl + Ref + Demos) | Reference | D, B, C | `2D`, `3B`, `3J`, `3L` | Keep and fix: add `prep_projects` (7 tools), read-only vs SQLite writes, `Alpha` Paperclip badge, `h1 -> h3` skip, trim demos, `<main>` |
| 31 | `/mcp/ides` | `mcp/ides/page.tsx` | How-to | How-to | A, D | `3B`, `3J`, `3L` | Keep (Bucket A): `Devin Desktop (Windsurf)`, `VS Code + GitHub Copilot`, replace `Ensure`, note `--mode direct`, fix `<main>` |
| 32 | `/mcp/terminal` | `mcp/terminal/page.tsx` | How-to | How-to | D | `3B`, `3L` | Keep page and fix upstream `packages/ui/src/config/mcpSetup.ts` (Claude Code `.mcp.json`, Codex `config.toml`, Gemini CLI note), `<main>` |
| 33 | `/mcp/paperclip` | `mcp/paperclip/page.tsx` | Mixed (Pitch + How-to + Ref + Expl) | How-to | C, D, B | `2D`, `3B`, `3I`, `3J`, `3L` | Keep with Alpha (`0.1.0`) banner, fix `./packages/paperclip-plugin-prep`, verify GitHub mirror (`E1`), strip pitch hype, fix `h1 -> h3`, `#1a1a2e`, `<main>` |

---

## 4. Cross-Web Readiness, Shared `@prep/ui`, and Inbound Deep-Link Audit

### 4.1 Inbound Deep-Link and `#anchor` Contract (`docs.sourceprep.io` and `sourceprep.io`)

#### Inbound Callers Targeting `docs.sourceprep.io`

| Caller (`file:line`) | Target URL / Route / `#Anchor` | Audit Impact and Required Action |
|---|---|---|
| `packages/ui/src/config/panelRegistry.ts:44,105` | `https://docs.sourceprep.io/dashboard#key-panels` | **At risk (`3C`):** `/dashboard` rewrite must preserve `#key-panels` or update `panelRegistry.ts` in Wave 0. |
| `packages/ui/src/config/panelRegistry.ts:79,224,286` | `https://docs.sourceprep.io/dashboard#index-status` | **At risk (`3C`):** `/dashboard` rewrite drops `"Knowledge Status"`; preserve `#index-status` or update `panelRegistry.ts` in Wave 0. |
| `packages/ui/src/config/panelRegistry.ts:117,128,139,150` | `https://docs.sourceprep.io/dashboard#search-context` | **At risk (`3C`):** Preserve `#search-context` or update `panelRegistry.ts` in Wave 0. |
| `packages/ui/src/config/panelRegistry.ts:174` | `https://docs.sourceprep.io/dashboard#code-graph-coverage` | **At risk (`3C`):** `/dashboard` rewrite drops `"Code-Graph Coverage"`; preserve anchor or update `panelRegistry.ts` in Wave 0. |
| `packages/ui/src/config/panelRegistry.ts:187` | `https://docs.sourceprep.io/dashboard#pipeline` | **At risk (`3C`):** Preserve `#pipeline` or update `panelRegistry.ts` in Wave 0. |
| `packages/ui/src/config/panelRegistry.ts:327` | `https://docs.sourceprep.io/guides/model-advisor` | **Broken without fix (`2A`):** Add `308` redirect -> `/guides/models` AND update `panelRegistry.ts:327` -> `/guides/codebase-audit` (the panel is `advisor`). |
| `packages/ui/src/components/llm/AIModelsSettings.tsx:1228` | `https://docs.sourceprep.io/guides/model-advisor` | **Broken without fix (`2A`):** `"Setup Advisor →"` in Settings UI; add `308` redirect AND update `:1228` -> `/guides/models`. |
| `packages/ui/src/stories/dashboard/UsageGuidePanel.stories.tsx:28` | `https://docs.sourceprep.io/guides` | Hits existing `next.config.js:23` `308` -> `/guides/models` (optionally update story to `/guides/models`). |
| `packages/ui/src/components/dashboard/UsageGuidePanel.tsx:61` | `https://docs.sourceprep.io/getting-started/quick-start` | **At risk if merged (`2C`):** Keep `/getting-started/quick-start` live (Decision 5.3) or add `308` + update `:61`. |
| `packages/ui/src/components/site/SiteHeader.tsx:96` | `https://docs.sourceprep.io?q=${encodeURIComponent(query)}` | **Broken query target:** Fallback `onSearch` hits `/` instead of `/search?q=...` and ignores dev `DOCS_URL` (affects `payments/ClientLayout.tsx`). |
| `packages/ui/src/components/dashboard/BuildCard.tsx:36`, `SearchPanel.tsx:62`, `panelRegistry.ts:90`, `broadsheetContent.ts:4` | `https://docs.sourceprep.io/how-it-works/indexing` | Safe (route retained; sidebar title `"Knowledge"` -> `"Knowledge & Indexing"` does not change URL). |
| `packages/ui/src/components/trace/TraceCoveragePanel.tsx:322`, `panelRegistry.ts:236`, `broadsheetContent.ts:24` | `https://docs.sourceprep.io/how-it-works/code-graph` | Safe (route retained). |
| `packages/ui/src/components/marketing/FeatureBlocks.tsx:164`, `panelRegistry.ts:199`, `broadsheetContent.ts:95`, `marketing/next.config.js:20` | `https://docs.sourceprep.io/how-it-works/graph-enrichment` | Safe (route retained). |
| `packages/ui/src/components/search/ContextOptionsPanel.tsx:71`, `broadsheetContent.ts:82` | `https://docs.sourceprep.io/how-it-works/context` | Safe (route retained). |
| `packages/ui/src/components/dashboard/LLMStatusWidget.tsx:262`, `AIModelsSettings.tsx:706,797,871,912`, `EndpointManager.tsx:243` | `https://docs.sourceprep.io/guides/models` | Safe (route retained; absorbs hardware guide per `1I`/`1J`). |
| `packages/ui/src/config/panelRegistry.ts:162,211` | `https://docs.sourceprep.io/guides/knowledge-scope` | Safe (route retained). |
| `packages/ui/src/config/panelRegistry.ts:248`, `broadsheetContent.ts:47`, `marketing/src/app/faq/page.tsx:94` | `https://docs.sourceprep.io/how-it-works/compression` | Safe (route retained; fix `broadsheetContent.ts:47` `"Smart Compression"` label and `faq:94` context target). |
| `packages/ui/src/config/panelRegistry.ts:260,273,299,313,341,354`, `broadsheetContent.ts:112` | `https://docs.sourceprep.io/guides/codebase-audit`, `/guides/audit-enrichment` | Safe (routes retained). |
| `websites/apps/marketing/src/config/broadsheetContent.ts:46,93,94` | `${DOCS_URL}/how-it-works/smart-search`, `/dashboard`, `/guides/path-weights` | Safe (routes retained). |
| `websites/apps/marketing/next.config.js:25,30,45`, `compare/page.tsx:61`, `ProtocolMatrix.tsx:132`, `download/page.tsx:136,150`, `broadsheetContent.ts:60,111,127,143` | `https://docs.sourceprep.io/mcp` | Safe (route retained). |
| `websites/apps/marketing/next.config.js:35` (`/claude-code` `308`) | `https://docs.sourceprep.io/mcp/terminal` | Safe (route retained). |
| `websites/apps/marketing/next.config.js:40` (`/paperclip` `308`), `packages/paperclip-plugin-prep/README.md:127` | `https://docs.sourceprep.io/mcp/paperclip` | **Must keep (`2D`):** Marketing `/paperclip` redirect and plugin README both target `/mcp/paperclip`. |
| `packages/ui/src/config/panelRegistry.ts:68` | `https://docs.sourceprep.io/mcp/ides` | Safe (route retained). |
| `websites/apps/marketing/src/app/download/page.tsx:39,100` | `https://docs.sourceprep.io/getting-started/installation` | Safe route; currently missing beta source-build steps (`3D`). |
| `websites/apps/support/src/components/SupportFeatures.tsx:13` | `https://docs.sourceprep.io/troubleshooting` | Safe (route retained). |
| `src/prep/core/batch_profiles.py:12` | `https://docs.sourceprep.io/guides/byok-batching` | Safe (route retained). |
| `src/prep/core/system_concept_seeder.py:80` | `https://docs.sourceprep.io/guides/concurrency-discovery` | Safe (route retained). |
| `websites/apps/{marketing,payments,support}/src/app/ClientLayout.tsx`, `packages/vscode/README.md:65`, `marketing` (`download:153`, `changelog:140`, `faq:356`, `research:47`, `support:57`), `payments` (`page:72`, `success:25`), `heroes/yale.tsx:37,95`, `SiteFooter.tsx:162` | `https://docs.sourceprep.io` (and `${DOCS_URL}/search?q=...` in `marketing/ClientLayout.tsx:44` & `support/ClientLayout.tsx:23`) | Safe. |

#### Broken or Mismatched In-App Links to `sourceprep.io`

| Caller (`file:line`) | Current Target | Issue |
|---|---|---|
| `packages/vscode/src/commands.ts:223` | `https://sourceprep.io/account` | **404** (route does not exist on `sourceprep.io`). |
| `src/prep/core/feature_gate.py:224` | `https://sourceprep.io/settings` | **404** (route does not exist on `sourceprep.io`). |
| `src/prep/cli.py:1443` | `https://prep.io/pricing` | **Wrong domain** (should be `https://sourceprep.io/pricing`). |
| `src/prep/core/audit/sarif_exporter.py:27` | `PREP_INFO_URI = "https://prep.dev"` | **Wrong domain.** |
| `packages/ui/src/components/console/BugReportModal.tsx:9`, `src/prep/dashboard/src-tauri/tauri.conf.json:61`, `SiteFooter.tsx:150,163`, `payments` (`page:60`, `success:31`), `docs/ClientLayout.tsx:12`, `marketing/ClientLayout.tsx:12` | `https://support.sourceprep.io` | Deferred domain per `MARKETING_NAV_CANONICAL.md:24` (splits with `https://sourceprep.io/support` in `docs.ts:87`, `docs/page.tsx:52`, `marketing/pricing:218`). |

*(Active `sourceprep.io` targets verified valid across `src/`, `packages/`, and `websites/apps/`: `https://sourceprep.io`, `/pricing`, `/download`, `/faq`, `/security`, `/support`, and `payments.sourceprep.io/recover`.)*

### 4.2 Shared `@prep/ui` Blast Radius and Restorable Demo Inventory

#### Consumer Blast Radius

`packages/ui/package.json` exports `@prep/ui` (`./dist/index.js`), `./src/config/mcpSetup`, `./styles`, `./tokens`, and `./themes`:
* `websites/apps/docs`: `DocsLayout`, `SiteHeader`, `SiteFooter`, `buildFooterSections` (`ClientLayout.tsx:5`); `MCP_TOOLS` (`mcp/terminal:4`, `mcp/ides:4`); `AnimatedCLI`, `AnimatedIDE`, and 10 demo script exports (`cli-demos.tsx:8-51`); `AIModelsSettings`, `SyncStatusCard`, and 20+ panel/viz components (`demos.tsx:16-50`).
* `websites/apps/marketing`: `SiteHeader`, `SiteFooter`, `buildFooterSections` (`ClientLayout.tsx:4`); `CompetitorMatrix` (`compare/page.tsx:3`); `RESEARCH_SOURCES` (`research/page.tsx:7`); `MarketingHero` (`page.tsx:3`, `DevMarketingHero.tsx:4`); `AnimatedDesktop` + `claudeDesktopDemo` (`DiagnosticWorkbench.tsx:4`); `DetailPageLayout` (`research/page.tsx:42`). (`TechStackMatrix` has 0 live imports in `marketing/src/` or `docs/src/`.)
* `websites/apps/payments`: `SiteHeader`, `SiteFooter` (`ClientLayout.tsx:4` — omits `onSearch` and `buildFooterSections`, falling back to `SiteFooter.tsx:160-164` `defaultSections`).
* `websites/apps/support`: `SiteHeader`, `SiteFooter` (`ClientLayout.tsx:4` — omits `buildFooterSections`, uses `defaultSections`); `FeatureBlocks` (`SupportFeatures.tsx:3`).
* `src/prep/dashboard` and Storybook: Live dashboard uses `WorkspaceShell`, `OverviewCanvas`, `AIModelsPanel` (`AIModels.tsx:2`), `SyncStatusCard`, and `LogConsole` (`AIModelsSettings` is legacy, used only by `docs/components/demos.tsx:393` and its own story). Any edit to `@prep/ui` requires `cd packages/ui && npm run build` and re-verifying all 5 packages plus Storybook.

#### Restorable Demo Scripts and Console Renderers

In `packages/ui/src/components/console/demo-scripts.ts:67-107`, all 31 named exports alias `claudeDesktopDemo` (`verify_webhook_token`), while `AnimatedCLI.tsx:14-20` and `AnimatedIDE.tsx:13-15` both stub-render `<AnimatedDesktop />` (which drops `file_open` and `code_edit` at `AnimatedDesktop.tsx:301-305`). Authentic renderers and scripts already exist in `packages/ui/src/stories/console/`:
* Restorable renderers (not yet exported from `packages/ui/src/components/console/index.ts` or `packages/ui/src/index.ts`): `TerminalDemoRenderer.tsx` (Terminal CLI engine with `dark`/`claude`/`minimal` themes) and `IDEDemoRenderer.tsx` (split-pane Code Editor + Agent Chat handling `file_open` and `code_edit`).
* 32 authentic scripts in `packages/ui/src/stories/console/demo-variants.ts`: 4 `prep` (`prepRateLimiting`, `prepPaymentsOnboard`, `prepTldrOverview` `:88`, `prepBuildWebhook`), 4 `prep_search` (`searchRetryReuse` `:156`, `searchOauthCallback`, `searchMaxConnections`, `searchBuildWorker`), 4 `prep_impact` (`impactRename`, `impactDeleteUnused`, `impactExtractService` `:352`, `impactAsyncMigration`), 4 `prep_audit` (`auditPrSanityCheck` `:420`, `auditBranchReview`, `auditSecurityScan`, `auditTightenTypes`), 4 `prep_observe` (`observeCachingRecall`, `observeZodStandard`, `observeInvestigationRecall`, `observeSaveOwnership`), 4 `prep_concepts` (`conceptsTransactionRule` `:732`, `conceptsDocumentRule`, `conceptsQueueGotchas`, `conceptsBuildRefund`), and 8 `ide` with `file_open` + `code_edit` (`ideLivePipelineUpdates`, `ideDoubleSubmitFix` `:948`, `ideLoadingSkeleton` `:1041`, `ideAddCsvExport` `:1139`, `ideButtonGradientVariant`, `ideColorTokensRule`, `ideEmptyStateRecall`, `ideFormA11yAudit`).

| Docs Demo Usage (`file:line`) | Script / Renderer Action |
|---|---|
| `how-it-works/smart-search:55,79` | Restore `searchRetryReuse` + `conceptsTransactionRule` from `demo-variants.ts`. |
| `how-it-works/code-graph:122` | Restore `impactExtractService`. |
| `how-it-works/context:110` | Restore `prepTldrOverview`. |
| `guides/codebase-audit:88` | Restore `auditPrSanityCheck`. |
| `mcp/page.tsx:111` | Restore `prepTldrOverview`. |
| `mcp/terminal:41` | Restore `searchRetryReuse` with `TerminalDemoRenderer`. |
| `mcp/ides:32` | Restore `ideAddCsvExport` with `IDEDemoRenderer`. |
| `getting-started:133` | Restore `auditPrSanityCheck` (if audit step stays in `/getting-started`). |
| `troubleshooting:212` (`ideDoubleSubmitFix`) & `dashboard:197` (`ideLoadingSkeleton`) | Restorable via `IDEDemoRenderer`, though `1B` and `3C` recommend removing `:212` from `/troubleshooting` and rewriting `/dashboard` around `WorkspaceShell`. |
| `getting-started:47` & `quick-start:34` (`prepTldrOverviewDemo` under `prep serve`) | **Must replace or move:** `prepTldrOverview` is an MCP `prep` tool call, not a `prep serve` / `prep add` / `prep build` shell session; move down to the Verify/`prep` step or author a fresh `prep serve` + `prep add` CLI script. |
| `cli/page.tsx:60` (`prepSearchDemo` on CLI overview) | **Must write fresh or use static terminal block:** `searchRetryReuse` is an MCP agent chat, not `prep search` CLI shell output. |
| `mcp/paperclip:138` (`prepOverviewDemo`) | **Must write fresh or replace with static example:** No Paperclip-specific script exists in `demo-variants.ts`. |

#### Stale Copy and Accessibility Hits in `packages/ui/src/`

* `SiteHeader.tsx:96,123,142-149,185-190` and `MobileDocsDrawer.tsx:55,63-69,74`: Fallback query target missing `/search`, unlabeled `<input>`s, non-functional `<kbd>⌘K</kbd>`, missing `<nav aria-label>`, missing drawer focus trap/restore.
* `SiteFooter.tsx:60,65,73-92,150,160-164`: Brand `<a href="/">` routes subdomain footer clicks away from `sourceprep.io`, `:65` reads `"epistemic context"`, GitHub/LinkedIn/Email icons lack `aria-label`, 3-column grid leaves an empty column for 2 sections, and `defaultSections` hardcodes prod URLs and `support.sourceprep.io`. (`:112` copyright is already clean `© 2026 Magnetic Anomaly LLC.`)
* `DocsLayout.tsx:71`: Renders `<main>` (nested `<main>` when paired with inner `<main>` on 24 docs pages).
* `mcpSetup.ts:8,43-75,101`: Wrong Claude Code (`.claude/mcp.json`/`"servers"`/`~/.claude/settings.json`), wrong Codex (`AGENTS.md`), inaccurate Gemini CLI `"Safe for SourcePrep (read-only tools)"`, and bare `Windsurf` comment.
* `llm-presets.ts:18-28`: `'nomic-embed-code'` (`E12`) and `Phase 112` / `Phase 44` comments.
* `AIModelsSettings.tsx:1228,1233-1238`: Links to orphan `/guides/model-advisor` and recommends deprecated `qwen3:8b/14b/30b` and `qwen2.5-coder:7b`.
* `researchSources.ts:180-189,269-280,347,603`: `microsoft-llmlingua` and `llmlingua-2` claim dual-compressor adoption (must mark evaluated/removed or remove), `:347` claims `"tree-sitter chunker"`, `:603` cites Zed-backed standard.
* `TechStackMatrix.tsx:31,38,41,44,183`: Bare `Windsurf` and stale LLMLingua-2 claims (0 live imports).
* `SyncStatusCard.tsx:30,67`: Explicitly claims `"from team S3 bucket"` / `"from your team's S3 bucket"` (violates Decision §1.5; rendered on docs via `DemoSyncStatusUpToDate`).
* `OverviewCanvas.tsx:265` and `FeatureBlocks.tsx:217,256`: Bare `Windsurf`.
* `CompetitorMatrix.tsx`: Clean against all invariants.
* `marketing/heroes/yale.tsx:22` (`"epistemic context"`), `heroes/focus.tsx:22`, and `heroes/swiss.tsx:31` (bare `Windsurf`): **Frozen per `PRODUCT.md:62` — off-limits for autonomous edits; flag for Eric only.**
* Test/story/internal panel fixtures: `ModelCard.test.tsx:106,116` & `SidebarAIGateway.stories.tsx:235` (`kimi-k2.6:cloud`); `ProjectHeader.stories.tsx:58` & `WorkspaceShell.stories.tsx:41` (`CoDRAG` path); `panelRegistry.ts:266`, `HealthScannerPanel.tsx:304`, `SpaghettiFinderPanel.tsx:207,239`, `RoadmapPanel.stories.tsx:125,153` (`epistemic`).

### 4.3 Sibling Web Properties and Repo Markdown Parity

#### Header and Footer Nav Parity (`MARKETING_NAV_CANONICAL.md`)

| Property | Header Nav (`Home · Docs · Pricing · Download · FAQ`, self-link omitted) | Footer & Cross-Site Drift |
|---|---|---|
| `marketing` (`sourceprep.io`) | `Docs · Pricing · Download · FAQ` (`ClientLayout.tsx:17-22`) — matches. | `ClientLayout.tsx:12` uses `support.sourceprep.io` while `pricing/page.tsx:218` uses `/support`; uses `hello@sourceprep.io` and `/sourceprep-logo.png`. |
| `docs` (`docs.sourceprep.io`) | `Home · Pricing · Download · FAQ` (`ClientLayout.tsx:17-22`) — matches. | `ClientLayout.tsx:12,35` uses `support.sourceprep.io` while `docs.ts:87` & `app/page.tsx:52` use `sourceprep.io/support`; uses `hello@sourceprep.io` and `/prep-logo.png`. |
| `payments` (`payments.sourceprep.io`) | `Home · Docs · Pricing · Download · FAQ` (`ClientLayout.tsx:16-22`) — matches. | Omits `onSearch` (hits `SiteHeader.tsx:96` broken `/` fallback) and omits `sections` (`SiteFooter.tsx:160-164` hardcodes prod URLs); hardcodes prod URLs in `page.tsx` and `success/page.tsx`; uses `support@sourceprep.io` and `/prep-logo.png`. |
| `support` (`support.sourceprep.io`) | **Drift:** `ClientLayout.tsx:17-20` renders only `Home · Docs` (omits `Pricing · Download · FAQ`). | Omits `sections` (hardcodes prod URLs); `SupportFeatures.tsx:13,27` hardcodes prod URLs; uses `support@sourceprep.io` and `/prep-logo.png`. |

#### `payments` and `support` Health Findings
* Duplicate `<main>` landmarks (WCAG): `payments/src/app/ClientLayout.tsx:32` wraps `payments/src/app/page.tsx:11` and `success/page.tsx:3` in a second `<main>`; `support/src/app/ClientLayout.tsx:27` wraps `support/src/app/page.tsx:12`, `admin/reports/page.tsx:125`, and `admin/reports/[id]/page.tsx:157` in a second `<main>`.
* `payments` factual and UX drift: `payments/page.tsx:17` falsely says `"Open-source builds verify offline"` (OSS builds make zero license calls; `marketing/security:139`). `payments/page.tsx:37` Team card omits `"Coming Soon"` and lists `SSO` and `audit logs` under **Team ($9)** (conflicting with `feature_gate.py:13,72` and `enterprise-deploy:290-303`). Contact email splits across `support@sourceprep.io` (`payments/page.tsx:57`), `licenses@sourceprep.io` (`payments/recover:52,103`, `api/recover/route.ts:54`), and `billing@sourceprep.io` (`marketing/support:158`). `payments/recover/page.tsx:80-88` renders an unreachable `"Recovery email sent!"` success state while `api/recover/route.ts:51-57` always returns `501`. `payments/sitemap.ts:6-8` omits `/recover`.
* `support` code, privacy, and UI drift: Critical bug in `support/src/lib/github.ts:4`: `const REPO_OWNER = 'EricBintner'` instead of `'MagneticAnomaly'` breaks GraphQL `getRecentDiscussions` (`SupportFeatures.tsx:6` and `DiscussionList.tsx:24,38` use `MagneticAnomaly/SourcePrep`). `support/src/app/api/bug-report/route.ts:215,285,388-394` emails `bugs@sourceprep.io` via Resend and stores reports in Netlify Blobs, but `support/` displays no privacy notice or link to `sourceprep.io/security#bug-reports`. `SupportFeatures.tsx:47` uses legacy `<FeatureBlocks variant="cards" />`. `support/src/app/admin/reports/page.tsx:53-55,159-162,257` uses severity emojis (`🔴🟠🟡⚪`) and dynamic Tailwind class ``border-${accent}-500/30`` (stripped by Tailwind JIT).

#### `marketing` <-> `docs` Handshake Discrepancies
* Link and label drift: All 6 docs redirects in `marketing/next.config.js:18-59` and all 10 `DOCS_URL` links in `broadsheetContent.ts` hit valid routes, but `broadsheetContent.ts:47` calls `/how-it-works/compression` `"Smart Compression"` (`docs.ts:26` uses `"Context Compression"`), `marketing/faq/page.tsx:94` links `/how-it-works/compression` for tuning `k` and `max_chars` (documented on `/how-it-works/context` and `/mcp`), and `marketing/download/page.tsx:39,100` directs beta source-builders to `/getting-started/installation` (which currently lacks source-build steps).
* Duplicate `<main>` on `/research`: `marketing/ClientLayout.tsx:47` renders `<main>` and `packages/ui/src/components/marketing/DetailPageLayout.tsx:32` renders a second `<main>`.
* Cross-site factual contradictions: `marketing/pricing/page.tsx:141,145`, `marketing/faq/page.tsx:237`, and `payments/page.tsx:37` list `SSO` and `audit logs` in **Teams ($9)** while `feature_gate.py:13,72` and `enterprise-deploy:290-303` put `audit_log` in **Enterprise** and `SSO` in **Enterprise Roadmap**. `marketing/research/page.tsx:25` claims `"chunking on AST boundaries"` (same drift as `docs/how-it-works/indexing:180`, contradicting `chunk_code()` in `chunking.py:315-360`). `marketing/changelog/page.tsx:31` describes `0.9.0-beta` as `"Dashboard UI with panel-based layout"` (stale pre-`WorkspaceShell` phrasing). `marketing/security/page.tsx:277` calls Lemon Squeezy `"planned Merchant of Record"` while `:140` and `payments:17` treat activation/7-day revalidation as active. `marketing/scripts/generate_layouts.js:6` retains `macOS, Windows, and Linux`, `Windsurf`, and deleted routes (`/about`, `/community`, `/blog`, `/careers`).
* Frozen Hero awareness (`packages/ui/src/components/marketing/heroes/yale.tsx`): Displays `MAC / WIN / LINUX` (`:27`), `"epistemic context"` (`:22`), `<100ms` / `3-20x` (`:58,68`), and `Paperclip` without Alpha caveat (`:35`). Kept frozen unless Eric explicitly approves edits.

#### Repo Markdown Sync Drift (`README.md`, `docs/CLI.md`, `docs/API.md`)

| File | `Line(s)` | Contradiction / Drift vs. Code and Web Positioning |
|---|---|---|
| `README.md` | `:5,15,26,86,171,173` | Heavy `epistemic` jargon (`"epistemic context"`, `"Epistemic trace intelligence"`, `"epistemic score"`). |
| `README.md` | `:25,35,92` | Bare `Windsurf` instead of `Devin Desktop (Windsurf)`. |
| `README.md` | `:113-134` | Outdated ASCII architecture (`React/Vite -> Tauri for MVP`, `Settings / LLM Status`, omits 15-stage pipeline and BYOK/cloud options). |
| `README.md` | `:151` | `"Cross-project search (enterprise tier only)"` — violates `CHARTER.md:55-62` / `PRODUCT.md:54` (no capability paywalls). |
| `README.md` | `:164-179` | Old 5-pass enrichment model (`Pass 0..4+`, `3b`/`14b`, `Mistral/Llama`) instead of 15-stage (`Sync -> Enrich -> Finalize`) + local/BYOK framing. |
| `README.md` | `:176,246-247,339` | Recommends deprecated `nomic-embed-text-v2-moe` (`embedder.py:65`: hard 512-token limit + score compression). |
| `README.md` | `:204-208` | Lists `brew install --cask prep` and `winget install MagneticAnomaly.Prep` as live quick-start commands (closed-beta / coming soon on `sourceprep.io/download`). |
| `README.md` | `:283-325` | CLI Reference omits `--role` (`context`), `--transport`/`--host`/`--port` (`mcp`), and 25+ CLI commands. |
| `README.md` | `:331-385` | Documents nonexistent `~/.config/prep/config.yaml` and YAML per-project config (actual config lives in SQLite `registry.db` / `ui_config`, `repo_policy.json`, `.sourceprep/project.json`, `.sourceprep/team_config.json`). |
| `README.md` | `:391,400` | `PREP_TIER=pro` example omits `PREP_DEV_MODE=1` requirement (`feature_gate.py:172`). |
| `README.md` | `:455,465,476` | Uses nonexistent `--embedded` flag (`--mode embedded`) and fictional `prep config set server.remote_url ...` syntax. |
| `README.md` | `:492-570` | Stale directory tree (`core/registry.py`, `dashboard/` at root instead of `src/prep/dashboard/`) and public `Phase 01..13` Roadmap table (`:555-570`). |
| `docs/CLI.md` | `:11-12` | `"Or install from PyPI (when published): pip install prep"` (contradicts no-PyPI truth). |
| `docs/CLI.md` | `:103,114,645` | Falsely states `--mode embedded` uses `.prep` (`:103`) or `.runprep/` (`:114`) instead of `.sourceprep/`, and lists `PREP_DATA_DIR` default as `~/.local/share/runprep` (`server.py:9` uses `~/.local/share/sourceprep/`). |
| `docs/CLI.md` | `:51-615,647,657` | Omits `--role` (`context`), `--auto`/`--transport`/`--host`/`--port` (`mcp`), newer `mcp-config` targets, 25+ commands, and `PREP_DEV_MODE=1` on `PREP_TIER`. |
| `docs/API.md` | `:13,62,85-91,191,277,282,456,568,690,861,922,937` | Internal `Phase 04`/`05`/`06`/`11` labels; `403 FEATURE_GATED` across engine; false `auto_rebuild` `MONTHLY+`/Pro tier gate (`feature_gate.py:63`: `Tier.FREE`); `epistemic enrichment` (`:277`); nonexistent `prep reset-graph` (`:282`). |

### 4.4 Monorepo Typecheck Baseline

Read-only baseline run across all 5 `@prep/ui` and web packages (`npx tsc --noEmit --incremental false`, preserving tracked `.tsbuildinfo` files):

| Package | Command | Result |
|---|---|---|
| `packages/ui` | `npx tsc --noEmit --incremental false` | `EXIT=0` (0 errors) |
| `websites/apps/docs` | `npx tsc --noEmit --incremental false` | `EXIT=0` (0 errors) |
| `websites/apps/marketing` | `npx tsc --noEmit --incremental false` | `EXIT=0` (0 errors) |
| `websites/apps/payments` | `npx tsc --noEmit --incremental false` | `EXIT=0` (0 errors) |
| `websites/apps/support` | `npx tsc --noEmit --incremental false` | `EXIT=0` (0 errors) |

### 4.5 Diátaxis Section-Level Content-Move and `#anchor` Preservation Map

| Source Route & Section (Lines) | Action | Destination Route & Section | Inbound `#anchor` / Link Impact |
|---|---|---|---|
| `/how-it-works/indexing` (`#status:25-46`) | Reframe (keep concept) | `/how-it-works/indexing#status` | Inbound: `panelRegistry.ts:90`, `SearchPanel.tsx:62`, `BuildCard.tsx:36` (no `#hash`). Keep `#status` ID; strip UI tutorial phrasing. |
| `/how-it-works/indexing` (`#scope:48-79`, `#weights:81-104`) | Trim & cross-link | Keep concepts in `#scope`, `#weights`; UI/pattern steps stay in `/guides/knowledge-scope` and `/guides/path-weights` | Keep `#scope` and `#weights` IDs. |
| `/how-it-works/indexing` (`#best-practice:106-175`, `#under-hood:177-200`) | Fix in place | `/how-it-works/indexing#best-practice`, `#under-hood` | Fix duplicate ID (`<section id>` only); fix `chunk_code()` + 8 AST + Markdown truth; add Decision 3D note. |
| `/how-it-works/indexing` (`#initialize:202-215`) | Move | `/getting-started/quick-start` (or `/getting-started` per Decision 5.3) + `/dashboard/projects` (`Rebuild Knowledge`) | Zero inbound `#initialize` links; safe to remove after moving `prep add`/`prep build`. |
| `/how-it-works/context` (`#why:87-94`, `#retrieval`..`#formatting:96-122`) | Fix IDs & trim | `/how-it-works/context#why`, `#retrieval`..`#formatting` | Inbound: `ContextOptionsPanel.tsx:71` (no `#hash`). Fix duplicate `id="retrieval"` (`:96,103`), `max_chars=12000`, doc `LOD 0`, `/how-it-works/smart-search` link, `DemoContextOutput`. |
| `/how-it-works/context` (`#ui-controls:124-169`) | Move / reframe | Move knob-by-knob `k`/`max_chars`/`Sources`/`Scores`/`Structured` defaults to `/dashboard` (`Explore / Context`) or `/mcp`; keep short summary or remove | Zero inbound `#ui-controls` links; fix duplicate ID (`:124-125`) if retained. |
| `/how-it-works/embeddings` (`#tiers:23-153`, `#cpu-is-fine:156-175`) | Keep & fix | `/how-it-works/embeddings#tiers`, `#cpu-is-fine` | Zero inbound `#hash` links; fix duplicate IDs, E12 `manutic/nomic-embed-code`, auto-GPU contradiction. |
| `/how-it-works/embeddings` (`#configuring:178-228`, `#pre-download:231-249`) | Move | `/guides/models#embedding-model` (keep `prep models` in `/cli/commands`) | Zero inbound links; fix `DemoModelCardConnected` to show Embedding slot when moved. |
| `/how-it-works/embeddings` (`#api-reference:252-270`) | Move | Designated HTTP API Reference location (Decision 5.4) | Zero inbound `#api-reference` links. |
| `/how-it-works/compression` (`#overview`..`#fallback:27-178,241-285`) | Keep & fix | `/how-it-works/compression` | Inbound: `panelRegistry.ts:248` (no `#hash`). Add `LOD 2.5`, fix 8 AST + LOD 0 fallback, `Devin Desktop (Windsurf)`, `DemoContextOutput`, `prep` vs `/search`. |
| `/how-it-works/compression` (`#usage:181-209`, `#response-metadata:212-238`) | Move / trim | Designated HTTP API Reference location (Decision 5.4); keep 2-line summary in `#overview` | Zero inbound `#usage` / `#response-metadata` links. |
| `/how-it-works/compression` (`#language-compression:290-298`) | Delete | Purge (LLMLingua-2 removed) | Remove from `SECTIONS` (`:16`). |
| `/how-it-works/dynamic-model-loading` (`#should-you:27-48`, `#recommended-models:51-93`, `#recommended-setups:184-228`) | Move | Merge into `/guides/models` (`#local-only-stack` / `#local-hardware-sizing`) | Zero inbound `#hash` links; rename route H1 & `docs.ts:28` to `"Dynamic Model Loading"`. |
| `/how-it-works/dynamic-model-loading` (`#how-it-works`..`#pipeline-safety:96-181,231-260`) | Keep & fix | `/how-it-works/dynamic-model-loading` | Fix LM Studio `"Apple Silicon only"`, remove `✅` emojis and `context_config.py` path, add Decision 3D framing and `metadata`. |
| `/guides/models` (`#recommended-stack`..`#testing-connection`) | Keep & absorb | Absorbs hardware sizing (`1I`), embedding setup (`1G`), and VRAM-swap note (`2A`) | Inbound: `EndpointManager.tsx:243`, `AIModelsSettings.tsx:706,797,871,912`, `LLMStatusWidget.tsx:262` (no `#hash`). |
| `/guides/model-advisor` (entire page) | Delete + `308` | `/guides/models` (`next.config.js` `308` redirect); port `:785-791` VRAM-swap note | Update `panelRegistry.ts:327` (`-> /guides/codebase-audit`) and `AIModelsSettings.tsx:1228` (`-> /guides/models`). |
| `/guides/knowledge-scope` (`#what-is-knowledge-scope`, `#using-the-dashboard`, `#how-it-works` + `#related-features`, `#api-usage` + `#api-reference`) | Merge & consolidate | Collapse duplicate explanation + card walls; merge `#api-usage` and `#api-reference` (add `POST /scope/rebuild`) | Inbound: `panelRegistry.ts:162,211` (no `#hash`). Fix `auto_rebuild` default (`False`) and `<pre><code>`. |
| `/guides/path-weights` (`#what-are-path-weights`..`#api-reference:18-170`, `#project-scope:175-221`) | Keep & trim | Keep `#what-are-path-weights`..`#api-reference`; replace `#project-scope` card wall with link to `/dashboard/projects` & `/guides/knowledge-scope` | Zero inbound `#project-scope` links; fix `:93-96` dot-status drift and `<pre><code>`. |
| `/guides/team-sync` + `/guides/enterprise-deploy` (`docs.ts:64-69`, duplicate cost/CLI blocks) | Deduplicate & mark planned | Drop `Deployment` section in `docs.ts:64-69`; point `sync-headless` reference to `/cli/commands`; apply Coming Soon banner and `E5`/`E13`/`E15` fixes | Fixes duplicate `/guides/team-sync` React key and `/search` entry; zero dead `E15` links. |
| `/getting-started` + `/getting-started/quick-start` | Role split (or merge + `308`) | Orientation landing on `/getting-started`; single runnable Tutorial on `/getting-started/quick-start` (Decision 5.3) | Inbound: `UsageGuidePanel.tsx:61` -> `/getting-started/quick-start`. |
| `/troubleshooting` (`#daemon`, `#embeddings`, `#search`, `#indexing`, `#mcp`, `#performance`, `#files`, `#ai-handoff:204-216`) | Flatten & trim | Keep the 7 symptom `#section` IDs as flat `h2`/`h3` sections; delete `#ai-handoff` aside + demo; add FAQ & Support links | Inbound: `SupportFeatures.tsx:13` (no `#hash`); zero inbound `#ai-handoff` links. |

---

## 5. Decisions Needed from Eric (Lock Before Large Web Update)

1. `/guides/model-advisor` orphan (`E8`, `2A`):
   * (Recommended) Port the `"Why Ollama models swap, not stack"` note (`:785-791`) to `/guides/models` and `/how-it-works/dynamic-model-loading`, update `packages/ui/src/config/panelRegistry.ts:327` (`-> /guides/codebase-audit`) and `AIModelsSettings.tsx:1228` (`-> /guides/models`), delete `websites/apps/docs/src/app/guides/model-advisor/page.tsx`, and add a `permanent: true` (`308`) redirect to `/guides/models` in `next.config.js`.
   * Alternative: Update `model-advisor` to match `llm-presets.ts` and add it to `docs.ts` and `sitemap.ts`.
2. Duplicate `/guides/team-sync` and unshipped Deployment guides (`E3`, `E9`, `E15`, `2B`):
   * (Recommended) Remove the redundant `Deployment` sidebar section (`src/config/docs.ts:64-69`), keep `/guides/team-sync` (under `Guides`) and `/guides/enterprise-deploy` live with an explicit `"Planned / Coming Soon — Enterprise on request"` banner, and replace dead `SourcePrep-deploy` and `ghcr.io/magneticanomaly/prep-headless` links until those artifacts publish.
   * Alternative A: Remove both guides from `docs.ts` (keeping direct URLs marked planned) until `prep-headless` and `SourcePrep-deploy` ship.
   * Alternative B: Publish `SourcePrep-deploy` (`scripts/publish_deploy_subtree.sh --promote`) and `ghcr.io` images now, keeping both guides active without the duplicate `Deployment` sidebar section.
3. Deduplicating `/getting-started` vs. `/getting-started/quick-start` (`2C`):
   * (Recommended) Make `/getting-started` a short orientation landing page (prerequisites, platform status, links to Installation and Quick Start) and keep `/getting-started/quick-start` as the single runnable Tutorial (preserving `UsageGuidePanel.tsx:61`).
   * Alternative: Merge `/getting-started/quick-start` into `/getting-started`, add a `308` redirect, and update `UsageGuidePanel.tsx:61`.
4. Diátaxis splits, HTTP API Reference destination, and canonical model table (`1B`, `1C`, `1F`, `1G`, `1H`, `1I`, `1J`, `3F`):
   * (Recommended) Execute the clean splits: move setup/hardware sizing out of `how-it-works/indexing`, `embeddings`, and `dynamic-model-loading` into `/guides/models` and `/guides/knowledge-scope`; place moved HTTP endpoints (`GET /embedding/status`, `POST /embedding/download`, `POST /projects/{id}/context`) in a compact HTTP API section on `/cli/config` (or new `/cli/api` route); rename `"Local LLM Setup"` back to `"Dynamic Model Loading"`; and lock one canonical local + cloud model table across `guides/models`, `dynamic-model-loading`, `demos.tsx`, and `llm-presets.ts`.
   * Alternative: Keep HTTP endpoints as collapsible bottom Reference blocks on their respective `/guides/*` pages, or keep `/how-it-works/*` pages as light hybrids and fix only factual errors and headings.
5. `Support` URL canonicalization (`ClientLayout.tsx:12,35`, `SiteFooter.tsx:150,163` vs. `docs.ts:87` and `page.tsx:52`, `3I`):
   * (Recommended) Point `ClientLayout.tsx` and `SiteFooter.tsx` `Support` links to `https://sourceprep.io/support` alongside `docs.ts:87` and `app/page.tsx:52`, and link OSS community users to GitHub Discussions (`https://github.com/MagneticAnomaly/SourcePrep/discussions`) until `support.sourceprep.io` launches.
   * Alternative: Keep `https://support.sourceprep.io` across footers if that domain is launching alongside the web update.
6. Shell navigation on `/how-it-works/*` (`ConceptPageShell.tsx` vs. `DocsLayout`, `2E`):
   * (Recommended) Keep `ConceptPageShell`'s full-width reading layout on `/how-it-works/*`, fix its duplicate `<main>` landmark, and add prev/next topic links at the bottom so readers do not hit a dead end.
   * Alternative: Render `/how-it-works/*` inside the standard `DocsLayout` sidebar like all other docs routes.
7. Scope of shared `@prep/ui` fixes and demo restoration (`3B`, `3C`, `3F`, `3K`, `3L`, `4.2`):
   * (Recommended) Execute all `@prep/ui` fixes in Wave 0: `DocsLayout.tsx`, `SiteHeader.tsx` (label, `⌘K`, `<nav aria-label>`, `/search?q=` fix `:96`), `SiteFooter.tsx` (logo `href`, `:65` `"epistemic context"`, social `aria-label`s, 2-col grid), `MobileDocsDrawer.tsx`, `mcpSetup.ts`, `llm-presets.ts` (`manutic/nomic-embed-code`), `panelRegistry.ts` (`/dashboard#*` + `/guides/codebase-audit`), `AIModelsSettings.tsx` (`:1228` + current presets), restore `TerminalDemoRenderer`, `IDEDemoRenderer`, and the 32 `demo-variants.ts` scripts in `demo-scripts.ts` (replacing `getting-started`, `cli`, and `mcp/paperclip` demos with fresh scripts or static blocks), and fix `AuditPanel.tsx` / `AnimatedDesktop.tsx` a11y.
   * Alternative: Fix only `mcpSetup.ts`, `llm-presets.ts`, `SiteFooter.tsx`, `SiteHeader.tsx:96`, `panelRegistry.ts`, `AIModelsSettings.tsx`, and `<main>` landmarks now, deferring `TerminalDemoRenderer`/`IDEDemoRenderer` restoration to a separate `@prep/ui` pass.
8. `/search` indexing scope (`search/page.tsx`, `3L`):
   * (Recommended) Expand `getSearchItems()` to include per-route descriptions, CLI commands, and MCP tool names (or generate a lightweight build-time JSON index), rather than searching only the 30 `docs.ts` titles.
   * Alternative: Keep `docs.ts`-only search and update placeholder text to `"Filter doc pages..."`.
9. Agent/Paperclip CLI commands and `/mcp/paperclip` (`3A`, `2D`, `E1`):
   * (Recommended) Keep `/mcp/paperclip` live with a prominent Alpha (`0.1.0`) banner (and `"Alpha"` badge on `/mcp`), fix `./packages/paperclip-plugin-prep`, document the 14 `hr-*`/`research-*`/`custodian-*`/`agents*` CLI commands under an explicitly labeled `Agent & Paperclip Commands (Alpha)` section in `/cli/commands`, and update `packages/paperclip-plugin-prep/README.md:131` from `MIT` to `Apache-2.0` (`E1`).
   * Alternative: Omit the 14 alpha agent CLI commands from `/cli/commands` until Paperclip exits alpha.
10. Sibling web properties (`marketing`, `payments`, `support`) and `@prep/ui` parity fixes (`4.2`, `4.3`):
    * (Recommended) Bundle sibling parity fixes into the Wave 0 / Wave 3 update: fix `support/ClientLayout.tsx` nav (`Pricing · Download · FAQ`), fix `support/src/lib/github.ts:4` (`MagneticAnomaly`), fix duplicate `<main>` landmarks on `payments`, `support`, and `DetailPageLayout.tsx:32` (`/research`), update `payments` (`"OSS makes zero license calls"`, Team `"Coming Soon"`, disable/remove unreachable `recover` success state, add `/recover` to `sitemap.ts`, standardize `licenses@`/`support@` emails), fix `SyncStatusCard.tsx:30,67` S3 wording and `researchSources.ts` LLMLingua-2/AST claims, reconcile `SSO` / `audit_log` tier placement across `marketing/pricing`, `marketing/faq`, `payments`, and `enterprise-deploy` (`feature_gate.py:13,72`), and fix `marketing/research:25`, `marketing/changelog:31`, `marketing/security:277`, and `support/admin/reports` Tailwind JIT classes — while keeping `marketing/heroes/*.tsx` frozen unless Eric explicitly unlocks hero edits.
    * Alternative: Keep `websites/apps/{marketing,payments,support}` out of this pass except for shared `@prep/ui` fixes, tracking sibling fixes in a follow-up sweep.
11. Repo markdown and in-app outbound link reconciliation (`4.1`, `4.3`):
    * (Recommended) Bundle `README.md`, `docs/CLI.md`, and `docs/API.md` reconciliation plus fixing broken outbound URLs (`packages/vscode/src/commands.ts:223`, `src/prep/core/feature_gate.py:224`, `src/prep/cli.py:1443`, `src/prep/core/audit/sarif_exporter.py:27`) into Wave 3 so docs, marketing, and repo markdown match 100%.
    * Alternative: Update `docs.sourceprep.io` and `@prep/ui` first and handle `README.md` / `docs/CLI.md` / `docs/API.md` separately.

---

## 6. Proposed Zero-Collision `/swarm` Execution Blueprint (Pending Approval)

To avoid merge conflicts and stale `@prep/ui` builds, execute in **4 sequential waves** with strictly disjoint file ownership (`workspace:"share"` for authors; `workspace:"inherit"` for read-only verifiers). Before editing any JSX layout, tabs, tables, or landmarks, run `NPM_CONFIG_CACHE=/tmp/npm-cache npx -y modern-web-guidance@latest` per Stage 0.

### Wave 0 — Shared `@prep/ui` and Backend Sync Foundation (Gate Before App Waves)
* Worker `ui-foundation` (`workspace:"share"`): Owns only `packages/ui/src/**`.
  * Fix `DocsLayout.tsx`, `DetailPageLayout.tsx:32`, `SiteHeader.tsx` (label, `⌘K`, `<nav aria-label>`, `/search?q=` fix `:96`), `SiteFooter.tsx` (brand `href`, `:65` `"epistemic context"`, social `aria-label`s, 2-column grid, Support URL), and `MobileDocsDrawer.tsx`.
  * Fix `mcpSetup.ts` (Claude Code `.mcp.json`, OpenAI Codex `~/.codex/config.toml`, Gemini CLI note, `Devin Desktop (Windsurf)`), `llm-presets.ts:28` (`manutic/nomic-embed-code`, strip `Phase#` comments), `panelRegistry.ts` (`:327` -> `/guides/codebase-audit`, align `/dashboard#*` anchors), `AIModelsSettings.tsx:1228` (`-> /guides/models`, update presets), `UsageGuidePanel.tsx:61` (if 5.3 merges), `SyncStatusCard.tsx:30,67` (S3 wording), `TechStackMatrix.tsx`, `researchSources.ts`, `OverviewCanvas.tsx:265`, and `FeatureBlocks.tsx:217,256`.
  * Restore `TerminalDemoRenderer.tsx`, `IDEDemoRenderer.tsx`, and the 32 authentic `demo-variants.ts` scripts in `demo-scripts.ts`, and fix `AuditPanel.tsx` / `AnimatedDesktop.tsx` a11y and contrast.
* Worker `backend-parity` (`workspace:"share"`, parallel with `ui-foundation`): Owns only `src/prep/core/embedder.py:64` (`manutic/nomic-embed-code` `query_prefix`) plus approved outbound-link / forwarding fixes in `src/prep/mcp/server.py`, `src/prep/cli.py:1443`, `src/prep/core/feature_gate.py:224`, `src/prep/core/audit/sarif_exporter.py:27`, and `packages/vscode/src/commands.ts:223`.
* Wave 0 Gate: Land both workers, run `cd packages/ui && npm run typecheck && npm run build && node node_modules/storybook/index.js build`, and verify `npx tsc --noEmit --incremental false` passes in `docs`, `marketing`, `payments`, and `support`.

### Wave 1 — Docs Shell, Nav, Redirects, Sitemap, and Shared Docs Components
* Worker `docs-shell` (`workspace:"share"`): Owns only `websites/apps/docs/src/config/docs.ts`, `websites/apps/docs/next.config.js`, `websites/apps/docs/src/app/sitemap.ts`, `websites/apps/docs/src/app/ClientLayout.tsx`, `websites/apps/docs/src/components/ConceptPageShell.tsx`, `websites/apps/docs/src/components/AnchorHeading.tsx`, `websites/apps/docs/src/components/demos.tsx`, and `websites/apps/docs/src/components/cli-demos.tsx`, plus deleting `src/components/demo-data.ts` and `src/app/guides/model-advisor/page.tsx`.
  * Clean `docs.ts` (drop `Deployment` section `E3`/`E9`, rename `"Local LLM Setup"` -> `"Dynamic Model Loading"`, `"Knowledge"` -> `"Knowledge & Indexing"`, Alpha `/mcp/paperclip`, `Devin Desktop (Windsurf)`, canonical Support URL), add `308` redirect for `/guides/model-advisor` -> `/guides/models`, strip `Phase#` comments, fix `ConceptPageShell.tsx:67` nested `<main>` -> `<div>` + prev/next links, fix `AnchorHeading` focus visibility, and clean all stale strings/models/props in `demos.tsx` and `cli-demos.tsx`.
* Wave 1 Gate: Land `docs-shell`; run `cd websites/apps/docs && npm run typecheck`.

### Wave 2 — Disjoint Route-Group Authors (5 Parallel Workers, Zero File Overlap)

Each Wave 2 worker handles `<main>` unwrapping, `<th scope="col">`, heading hierarchy, unused imports, factual fixes, and Diátaxis split/copy trim on its assigned routes in one single pass:
1. Worker `docs-core-start` (`workspace:"share"`): Owns `app/page.tsx`, `app/search/page.tsx`, `app/troubleshooting/page.tsx`, `app/getting-started/page.tsx`, `app/getting-started/installation/page.tsx`, `app/getting-started/quick-start/page.tsx` (6 files).
2. Worker `docs-cli-dash` (`workspace:"share"`): Owns `app/dashboard/page.tsx`, `app/dashboard/projects/page.tsx`, `app/cli/page.tsx`, `app/cli/commands/page.tsx`, `app/cli/config/page.tsx` (5 files — including HTTP API companion section if Decision 5.4 places moved endpoints on `/cli/config`, or adding `/cli/api/page.tsx` if approved).
3. Worker `docs-how-it-works` (`workspace:"share"`): Owns all 8 files under `app/how-it-works/{indexing,code-graph,graph-enrichment,context,embeddings,compression,smart-search,dynamic-model-loading}/page.tsx`.
4. Worker `docs-guides` (`workspace:"share"`): Owns all 9 remaining files under `app/guides/{models,knowledge-scope,path-weights,codebase-audit,audit-enrichment,byok-batching,concurrency-discovery,team-sync,enterprise-deploy}/page.tsx`.
5. Worker `docs-mcp` (`workspace:"share"`): Owns all 4 files under `app/mcp/{page.tsx,ides/page.tsx,terminal/page.tsx,paperclip/page.tsx}`.

### Wave 3 — Cross-Site Parity, Repo Markdown Sync, and Live Browser QA
* Worker `cross-web-sync` (`workspace:"share"`, per Decisions 5.10 and 5.11): Owns `websites/apps/payments/**`, `websites/apps/support/**`, `websites/apps/marketing/{src/app/{faq,research,changelog,security}/page.tsx,src/config/broadsheetContent.ts,scripts/generate_layouts.js}`, `packages/paperclip-plugin-prep/README.md`, `README.md`, `docs/CLI.md`, and `docs/API.md` (zero overlap with Wave 2 docs files).
* Worker `qa-verifier` (`workspace:"inherit"`, read-only after all merges land):
  1. **Builds and typechecks (after final edit):** Run `npm run typecheck && npm run build` across `packages/ui` (+ `node node_modules/storybook/index.js build`) and `websites/apps/{docs,marketing,payments,support}`.
  2. **Expanded hygiene greps (`websites/apps/docs/src/`, `websites/apps/docs/next.config.js`, `packages/ui/src/`, and sibling apps):**
     * `0` hits for `Phase\s*[0-9]+`
     * `0` hits for `LLMLingua|178\s*MB|CoDRAG|RunPrep|\.runprep|S3 bucket|bloop|Kimi2\.6|kimi-k2\.6`
     * `0` bare `Windsurf` outside `Devin Desktop (Windsurf)` (excluding frozen hero copy unless unlocked by Eric)
     * `0` `epistemic` jargon hits in public web copy or `SiteFooter.tsx` (excluding frozen `yale.tsx` unless unlocked)
     * `0` links to pruned `sourceprep.io` routes, dead `SourcePrep-deploy` / `ghcr.io` URLs without approved planned framing, or orphan `/guides/model-advisor`
     * `0` `<th>` missing `scope="col"` and `0` duplicate HTML `id` attributes
  3. **Live daemon and browser QA (`:3001` / `:3010`):** Verify how-to commands against running `:8400` daemon; start docs on `:3001` (`npx next dev -p 3001`) and inspect desktop (`1440x900`) and mobile (`375x812`) viewports across `/`, `/search`, `/troubleshooting`, `/getting-started/*`, `/dashboard/*`, `/cli/*`, `/how-it-works/*`, `/guides/*`, and `/mcp/*`, verifying `0` console/page errors, `document.querySelectorAll('main').length === 1`, `scrollWidth <= innerWidth`, valid heading hierarchy, and visual inspection via `read_file`.

---

## 7. Review feedback and recommendations (2026-12-17)

This section reviews sections 1 to 6 above. It was written after reading the whole plan and re-checking a sample of its claims against the working tree at `01046cff` (plus the uncommitted Phase 155 edits, which do not touch any file this plan names). Nothing outside this document was edited.

### 7.1 Summary

The audit is reliable as a record of findings. I re-checked about 25 of its `file:line` claims and every one pointed at the right place (list in 7.2). Three findings are described more strongly than the code supports (7.3), and seven things are missing (7.4).

The execution plan in sections 5 and 6 should not run as written. Its waves are ordered by file ownership, which avoids merge conflicts but puts a broken Claude Code setup instruction in the same queue as emoji removal. Several steps also depend on work scheduled in a later wave (7.5). Section 7.7 proposes a different order.

Recommended sign-off: accept sections 1 to 4 as the findings record with the corrections in 7.3, and replace section 6 with the sequence in 7.7 after settling the decisions in 7.6.

### 7.2 What was re-checked

Confirmed as stated:

* 33 `page.tsx` routes under `websites/apps/docs/src/app/`.
* 40 `@app.command` registrations in `src/prep/cli.py` plus the `trust` sub-app with four subcommands (`cli.py:2212-2267`), which matches "41 top-level".
* Seven tools in `_CORE_TOOLS`, with `readOnlyHint: False` on `prep_observe` (`mcp_tools.py:398`) and `prep_concepts` (`:513`).
* The `prep_concepts` dispatch at `mcp/server.py:5012-5026` does not pass `concept_id`, `question_id` or `answer`, which `tool_concepts` accepts at `:2247-2249`.
* `chunk_code()` splits by character count (`chunking.py:315`), and `index.py:613` is its only caller. No Rust chunker is called from `src/prep`.
* `KNOWN_OLLAMA_MODELS["manutic/nomic-embed-code"]` has no `query_prefix` (`embedder.py:64`).
* `mcpSetup.ts:43-52` (Claude Code), `:58-66` (Codex) and `:75` (Gemini CLI) read as quoted.
* Nested `<main>`: `DocsLayout.tsx:71`, `ClientLayout.tsx:62`, `ConceptPageShell.tsx:67`, and 24 page files that contain their own `<main>`.
* `docs.ts:60` and `:64-69` list `/guides/team-sync` twice.
* `lemon_squeezy.py:41-42` sets the 7-day validation interval and 30-day grace period.
* `cli.py:1443` (`prep.io/pricing`), `sarif_exporter.py:27` (`prep.dev`), `feature_gate.py:224` (`sourceprep.io/settings`).
* `support/src/lib/github.ts:4` has `REPO_OWNER = 'EricBintner'`. `origin` is `MagneticAnomaly/SourcePrep` and every other link in the support app uses that owner, so the proposed fix points the right way.
* The docs app is not a static export and deploys through `@netlify/plugin-nextjs`, so the `redirects()` entries in `next.config.js` work and a new 308 for `/guides/model-advisor` will too.

Not re-checked: the typecheck baseline in 4.4, the contrast ratios in `3K`, most of the copy-level line references in Bucket B, the `README.md` line references in 4.3, and the sibling-site findings other than `github.ts`.

### 7.3 Corrections to findings

1. The `panelRegistry.ts` anchor links are not on a live surface. `PANEL_REGISTRY` is imported only by `packages/ui/src/index.ts`, `packages/ui/.storybook/preview.tsx` and `FullDashboard.stories.tsx`. Nothing under `src/prep/dashboard/src` references `PanelChrome`, `ModularDashboard` or the registry (the only match is a comment in a hook test). The `advisor` panel at `:320-330` is also `devOnly: true`. `AIModelsSettings` has the same status, as 4.2 already says: its only consumers are the docs demos. So "`panelRegistry.ts` breaks 5 `#anchor` links" should come out of the critical-defects row of the scorecard, and the Wave 0 item "align `/dashboard#*` anchors" is work on legacy code. The open question is whether to delete the legacy stack (`ModularDashboard`, `PanelChrome`, `panelRegistry.ts`, `AIModelsSettings`) or keep it for Storybook. The anchors matter only if a beta build from before Phase 150 is still installed somewhere, which Eric can answer and the repo cannot.

2. `E5`/`E13` is a wording problem more than a false claim. `enterprise-deploy/page.tsx:248` says the GPU image sends no telemetry, which is a different claim from license validation. Line `:252` is in the future tense ("will be Ed25519-signed", "coming with the Phase 146 crypto refresh"). The audit did not establish whether the headless image performs Lemon Squeezy validation at all. The fix is still needed, because the bolded lead-in "Offline license activation." reads as a shipped capability, the table at `:275-303` marks unshipped deployment modes "Available", and the Phase reference is internal. Describe it that way in the scorecard.

3. The single-demo aliasing is intentional. The comment at `demo-scripts.ts:60-65` says each legacy export points at the canonical Claude Desktop demo "so all surfaces show the same interaction". The defect is that six docs captions describe a different interaction than the one that plays. Restoring 32 scripts and two renderers reverses an earlier decision, so it belongs in section 5 as a question for Eric and not in Wave 0 as a default.

4. The `E12` embedder change is smaller and safer than "fix `embedder.py:64`" suggests, but it is a retrieval change. `document_prefix` for `nomic-embed-code` is the empty string, so adding the missing `query_prefix` to the `manutic/` entry changes only how queries are embedded. Stored vectors stay valid and no reindex is needed. Ranking will change for anyone on that model, so it needs a before/after retrieval check and a test. Define the `manutic/` entry from the base entry so the two cannot diverge again. Separately, changing the slug in `llm-presets.ts:28` changes which model the UI configures; check whether a changed embedding model name is treated as provenance drift and triggers a rebuild before changing it.

### 7.4 Gaps

1. The "all tools are read-only" claim comes from the product, and the plan corrects only two downstream copies (the Gemini CLI note in `mcpSetup.ts:75` and the `/mcp` page). The same sentence is in the MCP server's own instructions (`mcp/server.py:254,261`), in the rules generator that writes every client project's `AGENTS.md` (`rules_generator.py:626,718,723,888`), and in this repo's `CLAUDE.md`. It sits next to advice to auto-approve all SourcePrep tools and a Gemini config with `trust: true`. Pick one sentence, for example "SourcePrep never edits your source files or runs commands; `prep_observe` and `prep_concepts` save notes to SourcePrep's own local store", and change it in the generator and server instructions first. The docs then quote it.

2. Phase 154 already owns the Claude Code config fix, with more scope than this plan gives it. `docs/Phase154_ClaudeCode-Client-Alignment/10_IMPLEMENTATION_PLAN.md:408-412` (items 4A.1 to 4A.5, all unchecked) covers `src/prep/mcp_config.py:81-86`, `mcpSetup.ts`, `docs/MCP_ONBOARDING.md:38-62`, the tracked `.claude/mcp.json`, and merging the two config tables into one registry. `mcp_config.py:81-86` still emits `.claude/mcp.json` with a `servers` key today. If Wave 0 patches only `mcpSetup.ts`, the docs site will say `.mcp.json` while `prep mcp-config` and `GET /mcp/config` keep printing the wrong file. Item 4A.5 also says to settle the Codex and Windsurf entries against each vendor's documentation before correcting them (its Q46). The Codex correction in `3B` (`~/.codex/config.toml`, `codex mcp add`) cites no source in this repo, so it should go through that check too.

3. `docs/CLI.md` and `docs/API.md` are not in the public mirror. `tools/build_public_mirror.py:62-80` allowlists `README.md` and `docs/assets` and nothing else under `docs/`. `README.md:66` and `:259` both send readers to `docs/CLI.md`, which will not exist in the public repo. This changes Decision 11: `README.md` is public and should be fixed in this pass, while the other two files are workshop-only and can be retired in favor of links to `docs.sourceprep.io/cli/commands`. Maintaining three hand-written CLI references is how the current drift happened.

4. Nothing in the plan prevents the drift from coming back. The 41-command reconciliation, the seven-tool list and the env var table will be stale again after the next CLI change. Two small tests would catch most of it: one that fails when a command registered on the Typer app has no entry in `/cli/commands`, and one that compares the tool names in `packages/ui/src/config/mcpTools.ts` with `_CORE_TOOLS`. Generating the command reference from Typer's own metadata would be better still, and would make Decision 9 moot.

5. The Wave 3 hygiene greps cannot reach zero as scoped. `Phase\s*[0-9]+` has 393 matches in 72 files under `packages/ui/src` today, nearly all code comments. `epistemic` appears in 26 files there, and it is a real identifier that reference pages have to name (`trace_epistemic.jsonl`, `BuildType.EPISTEMIC` in `pipeline/stages.py`, the `EPISTEMIC_DOC` batch cap). Scope the greps to text that renders: the docs app's `src/`, plus the specific `@prep/ui` files listed in 4.2. For the dead codenames, `build_public_mirror.py:196-200` already runs a `codrag` and `RunPrep` content gate over everything that ships publicly. Use that gate as the check. The two `CoDRAG` story fixtures noted in 4.2 would trip it unless allowlisted, which is a publishing blocker independent of this plan.

6. There is no priority order. The plan's own findings include several that break a reader's setup or misstate what happens to their data, and they are scheduled alongside heading-case fixes. A first tier is proposed in 7.7.

7. Decision 3D is at risk of overcorrecting. `3J` says all five "no LLM" statements in the docs refer to deterministic operations, and 1.1 says the index, graph and ONNX embeddings are local. Those statements are true and useful to a reader who has not set up Ollama yet. Keep statements scoped to a step ("this step does not call an LLM") and remove only claims that the product as a whole runs without one. A docs page should not trade a true sentence for a positioning line.

8. The audit is not pinned to a commit. It carries several hundred line references, and Waves 0 and 1 edit `demos.tsx`, `docs.ts` and most of the `@prep/ui` files those references point into. Record the base commit in the header, and tell workers to locate each finding by the quoted string, using the line number only as a hint.

### 7.5 Problems in the execution blueprint

1. Wave 1 deletes `guides/model-advisor/page.tsx`, and Wave 2's `docs-guides` worker is supposed to port its lines `:785-791` into `/guides/models`. Port first, or put the text in the worker's brief.

2. Wave 0 aligns `panelRegistry.ts` anchors to a `/dashboard` page that Wave 2 has not written yet. Per 7.3 item 1 this may not be needed at all. If it is, fix the list of anchor IDs before either wave.

3. Section 4.5 moves content between files owned by different Wave 2 workers, who run in parallel and cannot see each other's edits. Embedding setup moves from `how-it-works/embeddings` to `guides/models`, `#initialize` moves from `how-it-works/indexing` to Quick Start, and three endpoint blocks move to `/cli/config`. The source worker deletes while the destination worker writes from line ranges that may already be gone. Do the moves destination-first in one serial pass before the parallel rewrites, or give each destination worker the source text and hold the deletions for a later pass.

4. A new `/cli/api` route needs entries in `docs.ts` and `sitemap.ts`, both owned by the Wave 1 worker, which has finished by the time Wave 2 creates the page. Settle Decision 4 before Wave 1.

5. Wave 1 cleans `demos.tsx` and `cli-demos.tsx` while the 32 pages that import from them are untouched until Wave 2. Removing or renaming an export fails the Wave 1 typecheck gate. Rule for Wave 1: change contents, keep export names. Remove unused exports after Wave 2.

6. The `backend-parity` worker puts product behavior changes into a docs pass. The `prep_concepts` forwarding bug is real and should be its own change with a test that calls the dispatch with `concept_id`, `question_id` and `answer`. The embedder change should be its own change too (7.3 item 4). The four wrong-URL fixes are safe to bundle.

7. `main` has uncommitted Phase 155 work in `src/prep/core/group_reasoning.py` and two test files. Run this on a branch or worktree with one commit per wave, so a shared-workspace swarm cannot sweep those edits into a docs commit. `netlify.toml:8` deploys only when the tip commit message contains `[deploy]`, so nothing reaches the live sites until a commit is tagged that way on purpose.

8. Stage 0 runs `npx -y modern-web-guidance@latest` in every worker. That executes whatever the latest published version is, without a prompt, on a machine holding the workshop repo. I could not confirm what the package is from this repo. Pin a version that has been looked at, or copy the guidance it produces into the repo once.

9. The `/dashboard` rewrite should be written against the running dashboard at `:5174`, with screenshots, and not from `App.tsx` and `WorkspaceShell.tsx` line references. The same worker also owns the 41-command CLI reference; that is two of the largest items in the plan in one brief. Split them.

10. For Wave 3 QA, add a link check over the built site that resolves internal `href`s and `#anchor`s, since 4.5 moves about 15 sections, and run axe in the browser pass instead of grepping for `scope="col"`. Header cells in a simple table's first row are already associated with their columns by assistive technology, so the 93 `<th>` edits are the lowest-value item in `3L`.

### 7.6 Recommendations on the decisions in section 5

Three decisions are missing and gate others, so they come first.

* 0a. When does `MagneticAnomaly/SourcePrep` become public? `3B` says its paths are valid "once published". Source-build instructions on the installation page (`3D`), the GitHub Discussions link in Decision 5, and the tree link on `/mcp/paperclip` all send readers to that repo.
* 0b. Delete the legacy `ModularDashboard` stack or keep it (7.3 item 1).
* 0c. The single sentence that replaces "all tools are read-only" (7.4 item 1).

On the eleven listed:

1. Model advisor: agree with delete plus 308. Do not repoint `panelRegistry.ts:327` to `/guides/codebase-audit`; the panel is dev-only and the registry has no live consumer, so clear the `docsUrl` or delete the entry under 0b.
2. Team sync and enterprise deploy: prefer Alternative A (out of the sidebar, URLs kept with a planned banner). A how-to whose first command is a `docker pull` of an unpublished image is worse than no page in the nav. Whichever option is chosen, state that `strip_source_content` defaults to `False`, because the page currently lets a reader assume source stays out of sync uploads.
3. Getting started: agree with the recommended option.
4. Diátaxis splits: agree with the splits. Do not put HTTP endpoints on `/cli/config`; an API section under a CLI config page will not be found, and three endpoints out of the daemon's full set is not a reference. `docs/API.md` is stale, so there is no checked source to write one from yet. For this pass, cut the endpoint blocks down to a sentence each and defer the API reference until it can be generated from the daemon's OpenAPI schema. For the model table, import the list from `llm-presets.ts` into the pages instead of locking four hand-copied tables.
5. Support URL: agree. Hold the GitHub Discussions link until 0a.
6. How-it-works shell: agree. Derive prev/next from `docs.ts` so the order has one source.
7. `@prep/ui` scope: take the Alternative and defer demo restoration (7.3 item 3). In this pass, fix or remove the captions that describe a different demo, and remove the demos listed in 4.2 as "must replace".
8. Search: take the Alternative for this pass. Relabeling a 30-title filter costs one line; a build-time index is its own task.
9. Paperclip and agent commands: agree with the Alpha banner and the install-path fix. For the 14 commands, list names with one-line descriptions under an Alpha heading and point to `--help`. Hand-documenting flags for alpha commands is the part most likely to drift, unless the reference is generated (7.4 item 4).
10. Sibling sites: split it. The correctness items go in the first tier (7.7). The parity and cosmetic items can follow.
11. Repo markdown: `README.md` in this pass; retire `docs/CLI.md` and `docs/API.md` (7.4 item 3).

### 7.7 Suggested sequence

1. Settle decisions 0a to 0c, 2, 4 and 7. The rest can be decided while work proceeds.

2. First change, small and independent of every Diátaxis decision: the findings that break a setup or misstate data handling, licensing or what is for sale.
   * Phase 154 items 4A.1 to 4A.3 for the Claude Code config (generator, `mcpSetup.ts`, onboarding doc).
   * The read-only wording, at the generator and server first.
   * `/guides/codebase-audit`: `scan` versus `verify`, and the `synthesize` and `auto_config.finalize` claims (`3G`).
   * `/getting-started/installation`: beta status and the source-build path, subject to 0a (`3D`).
   * `/mcp`: add `prep_projects`.
   * Team sync and enterprise deploy: the `strip_source_content` default, the "Available" cells, the license wording (`3H`).
   * `support/src/lib/github.ts:4`, the Team card on `payments/page.tsx:37`, the SSO and audit-log tier placement on `marketing/pricing` and `marketing/faq`, and the unreachable success state on `payments/recover`.
   * The four wrong outbound URLs in 4.1.

3. Second change, mechanical: nested `<main>`, duplicate IDs, missing `metadata`, unused imports. One worker can do all 33 routes with the same edit, verified by `document.querySelectorAll('main').length === 1` on every route.

4. Third, the `/dashboard` rewrite against the live UI, on its own.

5. Fourth, the content moves from 4.5, destination-first and serial. After that, the per-route-group rewrites can run in parallel as section 6 describes, with the export-name rule from 7.5 item 5.

6. Add the two drift tests from 7.4 item 4 before the CLI and MCP reference rewrites, so those rewrites finish when the tests pass.

7. Last: `README.md`, the remaining sibling-site parity items, and QA with the link check added.

The `prep_concepts` forwarding fix and the embedder prefix change are product fixes. Track them outside this plan.

### 7.8 Locked Decisions and Deferred Out-of-Scope TODO List (2026-12-17)

Eric approved executing the §7.7 priority sequence in an isolated git worktree (`docs/web-content-update-2026-12`) with the following locked decisions:

* **`0a` (`MagneticAnomaly/SourcePrep` mirror launch):** Mirror launches right after this web pass — include `https://github.com/MagneticAnomaly/SourcePrep` source-build and tree URLs now, and hold GitHub Discussions links until live (point Support links to `https://sourceprep.io/support`).
* **`0b` (Legacy `ModularDashboard` stack):** Defer deleting `ModularDashboard`, `PanelChrome`, `panelRegistry.ts`, and `AIModelsSettings` out of scope (tracked in the Deferred TODO List below); clear `panelRegistry.ts:327` `docsUrl`, repoint `AIModelsSettings.tsx:1228` -> `https://docs.sourceprep.io/guides/models`, and skip dead `/dashboard#*` anchor alignment.
* **`0c` (Canonical MCP read-only / local-store sentence):** `"SourcePrep never edits your source files or runs shell commands; prep_observe and prep_concepts save notes to SourcePrep's own local store."` Applied across `src/prep/mcp/server.py`, `src/prep/core/rules_generator.py`, `packages/ui/src/config/mcpSetup.ts`, and `/mcp`.
* **§7.6 `#1`–`#11`:** Delete `/guides/model-advisor` + `308` -> `/guides/models`; pull `/guides/team-sync` and `Deployment` out of the `docs.ts` sidebar while keeping both URLs live with `"Planned — Not Yet Available"` banners and documenting `strip_source_content = False`; keep `/getting-started` (orientation) + `/getting-started/quick-start` (Tutorial); execute §4.5 Diátaxis splits, trim HTTP endpoint blocks to 1 sentence each, and import model presets from `llm-presets.ts`; point Support links to `https://sourceprep.io/support`; keep `ConceptPageShell` full-width layout with prev/next derived from `docsSidebar`; defer demo restoration and fix/replace mismatched docs demos & captions; relabel `/search` placeholder to `"Filter documentation pages..."` with an accessible `<label>`; keep `/mcp/paperclip` with Alpha (`0.1.0`) banner, Apache-2.0 `README.md`, and 1-line Alpha agent CLI entries pointing to `--help`; run §7.7 Tier-1 sibling fixes first and parity/landmark fixes in Wave E while keeping `marketing/heroes/*.tsx` frozen; rewrite `README.md` and retire workshop-only `docs/CLI.md` and `docs/API.md`.

#### Deferred Follow-Up Engineering TODO List (Out of Scope for This Pass)

1. **Legacy `ModularDashboard` stack audit & retirement:** Investigate whether any pre-Phase-150 beta installations or Storybook stories still depend on `ModularDashboard`, `PanelChrome`, `panelRegistry.ts`, and `AIModelsSettings`; retire them and migrate docs `DemoAIModelsSettings` to `AIModelsPanel` when safe.
2. **`prep_concepts` MCP dispatch forwarding fix (`src/prep/mcp/server.py:5012-5026`):** Forward `concept_id`, `question_id`, and `answer` from `args` to `tool_concepts()` with unit test coverage.
3. **`E12` `manutic/nomic-embed-code` prefix & slug alignment (`src/prep/core/embedder.py:64`, `packages/ui/src/lib/llm-presets.ts:28`):** Derive `manutic/nomic-embed-code` from `nomic-embed-code` for `query_prefix`, run retrieval before/after checks with tests, and verify whether updating `llm-presets.ts:28` triggers embedding provenance drift.
4. **Generated HTTP API Reference for `docs.sourceprep.io`:** Generate a complete API reference from the daemon's OpenAPI schema rather than hand-maintaining endpoint snippets.
5. **Storybook demo restoration evaluation:** Evaluate restoring `TerminalDemoRenderer`, `IDEDemoRenderer`, and the 32 `demo-variants.ts` scripts into `demo-scripts.ts` in a dedicated `@prep/ui` pass.
6. **Build-time full-text search index:** Evaluate replacing `/search`'s 30-title filter with a build-time index covering page descriptions, CLI commands, and MCP tool names.
7. **Post-mirror launch follow-up (`0a`):** Re-enable `https://github.com/MagneticAnomaly/SourcePrep/discussions` links once `MagneticAnomaly/SourcePrep` goes live.

---

## 8. Accuracy validation after the content edits (2026-12-18)

This section checks the docs site as it stands at `dd50a3f1`, after the reverted rewrite and the surgical edits that followed. It covers content accuracy only. Layout, components, heading structure and prose style were not reviewed.

### 8.1 Method and result

All 32 routes were read in full (the 33rd, `/guides/model-advisor`, is deleted and redirects to `/guides/models`). Every claim a reader could act on was traced to the code that decides it: about 1,000 claims across the pages, plus `mcpSetup.ts`, `mcpTools.ts`, the embedded demos, `llms.txt` and the new enrichment scaling ledger. Five parallel checkers did the first pass by route group. I then re-opened the code for the findings marked "(rechecked)" below; the rest are as the checkers reported them, each with a file reference.

Result: most of what sections 2 and 3 listed is fixed and now matches the code. About 110 inaccuracies remain. Roughly half are new text written during the edits that describes behavior the code does not have, and a few came from wrong leads in this document (8.8). The pages in the worst state are `/dashboard`, `/guides/codebase-audit`, `/guides/concurrency-discovery`, `/guides/team-sync` and `/how-it-works/smart-search`.

The docs app typechecks (`tsc --noEmit`, exit 0). The sidebar, sitemap and redirects agree with each other, and every internal link and anchor on every page resolves.

### 8.2 Confirmed correct

These were the main defects in sections 2 and 3, and each one now matches the code.

* `/cli/commands` documents all 41 registered commands and the four `trust` subcommands, with no invented ones. Arguments, short flags and defaults were compared against `cli.py` and `--help` output.
* `/cli/config`: data directory, the project files, and 20 of the 25 env var rows.
* `/mcp`: seven tools, with the two writing tools called out. The wording matches the server instructions and the tool annotations.
* Claude Code setup: `.mcp.json`, `mcpServers`, and `claude mcp add --scope user`. `mcpSetup.ts` and `mcp_config.py` now agree with each other and with the Phase 154 contract.
* `/how-it-works/indexing`: character-based chunking, 8 parsed languages plus Markdown, default excludes, path weight range and precedence.
* `/how-it-works/graph-enrichment`: the 15 stage ids, order and groups; score weights and decay factors.
* `/how-it-works/context`: `k` 5, `max_chars` 12000, document passthrough.
* `/guides/models`: every model name and fallback matches `llm-presets.ts`.
* `/guides/byok-batching`: the profile table and the enrichment line limits.
* `/dashboard/projects`: every label and default. `/dashboard`: both Settings lists and all keyboard shortcuts.
* Licensing text everywhere: Apache-2.0, 7-day validation, 30-day grace.
* Platform wording agrees with `PRODUCT.md:46,65` as changed on 2026-12-18 (macOS, Windows and Linux named together).
* The planned banners on `/guides/team-sync` and `/guides/enterprise-deploy`, and the Alpha framing on `/mcp/paperclip`.

### 8.3 Inaccuracies by page

Line numbers are for `dd50a3f1`. Page paths are under `websites/apps/docs/src/app/`.

#### getting-started/installation

* `:102` tells the reader to run `prep --version`. There is no such option; the command is `prep version` (`cli.py:215`). (rechecked)
* `:43` says the macOS installer covers "Apple Silicon & Intel". `release.yml:26-28` builds only `aarch64-apple-darwin`. (rechecked)
* `:26` and `:86-94` list Python, Node and Rust for a source build. `scripts/build_wheel.sh` also needs `uv` or the `build` package, and the next step needs `maturin`. Neither is mentioned.
* `:99` says `prep serve` starts a background daemon and opens the dashboard. It runs in the foreground and opens nothing; `prep ui` opens the browser.
* `:99-103` and `cli/page.tsx:49` say the CLI comes with the desktop app. The app bundle ships only the `prep-daemon` sidecar (`tauri.conf.json:31-33`). Unless an installer step outside the repo adds it, desktop-only users have no `prep` command.

#### getting-started and quick-start

* `getting-started:130-133` and `quick-start:116` show findings named `ARCH-1` and `QUAL-3` and say to tell the agent "fix ARCH-1". The default scan returns findings with no id. Analyzer ids are a prefix plus four hex characters, such as `ARCH-a7b9` (`audit/runner.py:264-278`). (rechecked)
* `quick-start:51-54`, `getting-started:61-64` and `dashboard/projects:33-34` say `prep add` then `prep build` builds the Code Graph. `prep build` runs only the embeddings index (`projects/build.py:68-73`). The graph is built by fast sync, which the CLI path does not start. (rechecked)
* `getting-started:107` says `prep` returns index status and trace coverage. It returns module summaries, hub files, focus areas, concepts and alerts.
* `quick-start:132` says `prep status` shows coverage. Coverage is `prep coverage`.
* `getting-started:93` "Both editors use stdio" is left from a two-editor version of the page; eight clients are listed above it.

#### dashboard

The old panel sections were kept so the inbound anchors would survive, and each was given a location in the redesigned app. Most of those locations are wrong. (rechecked against `App.tsx:1568-1591` and the live imports)

* `:57-58` says the previews use the components the dashboard renders. Five of the seven (`IndexStatusCard`, `AgentOpsPanel`, `RoadmapPanel`, `ActivityHeatmap`, `TraceCoveragePanel`) have no live consumer.
* `:67` and `:145-146` put Roadmap under Knowledge Health. Its sub-tabs are Codebase Audit, Opportunities and Concepts. There is no roadmap UI.
* `:157-163` puts a year-view Activity Heatmap on Overview. Overview has no heatmap, and the demo shows 12 weeks.
* `:133-139` describes an "Agent Ops view" that tracks connected editors. No such view exists. Overview has an Agent Operations card with call counts and latency, and the code comment there says it never claims a live connection. The embedded demo shows Paperclip agent runs.
* `:92-94` puts Code-Graph Coverage under Overview and Explore with "Untraced" and "Stale" tabs. It lives in Knowledge Scope, in the Graph Scope pane, whose tabs are Queue and Patterns. `/dashboard/projects:89-92` has this right, so the two pages disagree.
* `:69` lists Concepts and Code-Graph Coverage under Explore. Explore's sub-tabs are Search, Code Graph Explorer, Codebase Atlas and Architecture, plus Subsystem Blueprints when archeology is on.
* `:80-86` puts a Knowledge Status card on Overview showing file counts and stale files. The card is not rendered live, and the demo shows chunk counts.
* `:121-122` mentions a Search modal, streaming results and trace expansion options. None of the three exists in the search view.
* `:51-53,107` labels the pipeline groups Sync, Enrich, Finalize. The UI strings are "Fast Sync", "Deep Enrichment", "Finalize".

#### cli, cli/commands, cli/config

* `cli/config:131-134` documents `OLLAMA_HOST`. Nothing in the repo reads it. The Ollama URL comes from the saved endpoint in settings. (rechecked)
* `cli/config:16-19` says CLI commands read `PREP_HOST`. Only the security health check does.
* `cli/config:173-174` says to send `exclude_globs` in `PUT /projects/{id}`. It must be nested under `config`; a top-level field is dropped without an error.
* `cli/config:31-33` gives `PREP_ALLOWED_HOSTS` a default of the loopback names. The variable is unset by default; loopback names are always allowed separately.
* `cli/config:66-68` says `PREP_SELFHEAL` applies at daemon startup. It also applies before every Fast Sync, Deep Enrichment, Finalize and single-stage run.
* `cli/config:56-58` calls `PREP_WORKSPACE` an override. It is a fallback tried after the IDE roots and the working directory.
* `cli/config:167` says `team_config.json` holds sync settings. It holds team policy (enforcement mode, globs, embedding model, admin policy).
* `cli/page.tsx:41` lists `repo_policy.json` as global storage. It is per project, as `/cli/config:165` says.
* `cli/page.tsx:56` says `prep serve` is required for MCP. Direct mode runs without it.
* `cli/commands:208-222` omits the `-w` short flag on `activity` and `overview`, and the sample-data fallback on `activity`.
* `cli/commands:257` says `sync-headless` uploads. It uploads only when a bucket is configured.

#### troubleshooting

* `:67,79` gives `llm_config.embedding.source: "ollama"`. The key is right. The values the factory accepts are `"huggingface"` and `"endpoint"` (`embedder_factory.py:230-256`); `"ollama"` is accepted by the config API and then ignored. (rechecked)
* `:192` says SourcePrep respects `.prepignore`. The string appears nowhere in `src/` or `engine/`. (rechecked)
* `:114` says to run `prep build` to inspect stage-level errors. It prints only that a build started.
* `:199` says to look for `FILE_TOO_LARGE` in the log. Only the file-read endpoint returns that code; indexing summarizes or skips large files without it. (rechecked)
* `:132` offers a direct-mode fix for `PROJECT_SELECTION_AMBIGUOUS`. Only server mode raises that error.
* `:98` says `prep coverage` shows whether a file is indexed. It matches globs against the disk and does not consult the index.

#### how-it-works/smart-search

(rechecked against `mcp/server.py:4672-4800`)

* `:101-127` describes separate behavior for EXAMPLE ("returns real call sites"), COMPARE ("pulls both sides in parallel") and DISCOVER ("module-level summary"). EXPLAIN, EXAMPLE and COMPARE share one branch, a plain semantic search. DISCOVER is the same search with a larger `k`.
* `:74-79` says RATIONALE tries concepts first and falls back. It always runs semantic search and prepends up to three concepts.
* `:140-141,179` says every result includes the detected intent and a confidence score. The intent is attached to an internal dict and written to the audit log; the response text does not contain it. Confidence is a label, not a score.
* `:146-151` gives two query rewrites that do not match `intent.py:77-91`.

#### how-it-works/context and compression

* `context:41` offers a `max_tokens` budget. Only `max_chars` exists. (rechecked)
* `context:57,152-153` says output can be XML and cites `@src/file.ts:10-20`. There is no XML output, and headers are `[section | @path | score | lod]` with no line range.
* `context:33` says scoring uses recency and the seven-intent classifier. Scoring has no recency term, and its classifier is a docs/tests/code one.
* `context:157` says scores are 0.0 to 1.0. Weights can push them above 1.0.
* `compression:191-200` and `context:162-164` say LOD compression is always on for `POST /projects/{id}/context`. It runs only when `structured` is true, and the API default is false. The MCP half of the sentence is right.
* `compression:207-214` shows a curl body with a trailing comma, which is invalid JSON. (rechecked)
* `compression:285-286` says chunk metadata has a `fallback` field. The response does not carry it.
* `compression:226-243` omits the `{success, data, error}` envelope.
* `compression:76-99`, the LOD table: LOD 2.5 is described as "enriched summary + signature" (it is signatures plus docstrings, as `:141` says), Tier 2 neighbours are listed at LOD 2 (they get 2.5), and LOD 3 is described as used for class-heavy files (nothing requests LOD 3).

#### how-it-works/graph-enrichment, code-graph, embeddings, dynamic-model-loading

* `graph-enrichment:30` says the Validation stage verifies consistency, flags orphans and discards hallucinated edges. The stage is a pass-through that reports whether a trace exists (`pipeline/workers/__init__.py:962-981`). (rechecked)
* `graph-enrichment:107,162-163` says stages run in parallel. Stages in a group run one at a time; only workers within a stage are parallel.
* `graph-enrichment:233` names lens roles "refactor" and "onboarding". The roles are ceo, cto, architect, engineering, security, design, qa, devops and pm.
* `code-graph:20,29` and `graph-enrichment:27` say the parser extracts every call site. It emits `calls` edges for TypeScript and JavaScript only, and only within a file. Cross-file calls come from the LLM inferred-edges stage.
* `code-graph:100-109` says `prep` runs trace expansion on key symbols. `prep` takes the ambient path, and expansion works on the file nodes of hit files.
* `code-graph:61` says there are three edge types. Seven kinds are emitted.
* `embeddings:125-151` shows R@1 of 82.1%, 82.1% and 84.6%. `docs/Phase28_ContextWindowResearch/EMBEDDING_MODEL_RESEARCH.md:402-408` labels that run "v2 (22 files, broken)". The corrected run on the same fixture is 97.4% (ONNX), 94.9% (Ollama text) and 92.3% (Ollama code). The page describes the corrected configuration and shows the broken run's numbers. (rechecked)
* `embeddings:224-225` says the tiers have different dimensions. All three store 768-dimension vectors; a rebuild is needed because the vector spaces differ.
* `dynamic-model-loading:245-259` says saving a configuration change pauses and resumes the pipeline, and names an "Assigned" mode. The dashboard never pauses on save, and there is no such mode.
* `dynamic-model-loading:172-192` says one model can be marked Always Available and describes VRAM-based eviction with a warning in the AI Gateway. Every slot has its own checkbox, there is no VRAM sizing, and the UI shows no eviction warning.

#### Enrichment scaling ledger (`enrichmentScalingData.ts`, shown on graph-enrichment)

* `:8,44-49` and five other lines label "DeepSeek-V4.1-Flash" and "GLM-5.3" as benchmarked. The benchmarked models were `deepseek-v4-pro`, `glm-5.3-flash`, `kimi-k2.7-code` and `subq-savant-1.4`. (rechecked)
* `:91` gives the 99-file repo as about 660K tokens. Every Phase 155 note says about 0.8M, which would change the fill percentages at `:98` and `:106` from 74% and 19% to about 90% and 22%. (rechecked)
* `:108` reports "5 concept calls" as measured. That figure is from a run in which the concepts stage saved no concepts.
* `:61-63` labels a 24-file repo row "Measured". No such run is recorded.
* `:70,99,107` claim one pass with 100% repo visibility on measured rows. The largest measured prompt was 573K tokens.

#### guides/codebase-audit

(rechecked)

* `:47,103` says the 11 analyzers run through `prep_audit(action="verify")`. That action posts to `/projects/{id}/audit`, a route that was deleted; the running daemon's route list does not contain it, and a live call returned 404. No `prep_audit` action runs the analyzers.
* `:28,248,294-301,341` says `audit_config.auto_run_after_deep` and `auto_synthesize` control automatic audits. Both keys are declared in defaults and read nowhere. The audit runs whenever Finalize runs and always attempts synthesis.
* `:281,304-321` says the `audit_config` thresholds are read at run time. `_load_audit_config()` looks them up under a `ui_config` settings key that does not exist, so the defaults always apply.
* `:115` and `guides/models:125` say `advise` returns model and slot recommendations. It returns Advisor design proposals.
* `:119` says `roadmap` builds a remediation plan from findings with a `tier` filter. It prints the stored roadmap, and neither the action nor the parameter is in the tool schema.
* `:47,63-66` says `prep opportunities` lists the latest audit's findings. It reads a separate store and runs the analyzers only with `--refresh`.
* `:111` uses ids `ARCH-1` and `QUAL-2` (see the getting-started note above).
* `:248,263` says an LLM writes five reports. One of the five is generated without an LLM.

#### guides/concurrency-discovery

* `:33-35,57,159,172` says a discovered ceiling is locked for 24 hours and uses Ollama Cloud plan upgrades as the example. Ollama Cloud slots use a fixed plan model: the configured limit is the ceiling and nothing is locked. Other cloud providers hold a learned ceiling for 60 seconds, doubling to 30 minutes at most. The 24-hour value is reachable only from a legacy path (`scheduler.py:185-199,1596-1597`). The product's own reset panel and seeded concept still say 24 hours, so this needs a product decision before a docs edit. (rechecked)
* `:33-35,130-132` puts the reset under "AI Gateway header → wrench icon" and "Settings → AI Models → Pipeline Activity". The control is at Settings → AI Models → Safeguards → "Discovered concurrency". "Pipeline Activity" exists only in the legacy settings component.
* `:87,201` says Concurrency Health appears when `developer_debug_mode` is on. The Diagnostics pages are gated on a development build.
* `:66-82` shows examples such as `5/52` for an Ollama Cloud node. The provider sheet limits that setting to 1 through 10.
* `:175` describes the reset result for Ollama and other endpoints in a way that matches only the no-saved-endpoint case.

#### guides/knowledge-scope, path-weights, models, byok-batching, audit-enrichment

* `knowledge-scope:103,212` says to click Build or call `POST /scope/rebuild` after changing the selection. Every scope change schedules its own rebuild. The endpoint only flushes pending changes and returns 409 when there are none. (rechecked)
* `knowledge-scope:100` describes a "Clear all" control after which the next build indexes everything. No such control exists, and an explicitly empty selection means the build embeds nothing.
* `path-weights:78,164` says pills open preset weights and that weights are saved to `repo_policy.json`. The editor is a free numeric field, and weights are saved to the project config.
* `path-weights:64` omits the intent multiplier from the score formula.
* `models:261-284` gives steps using "Saved Endpoints", "Add New Endpoint", "Display Name" and a "Test Connection" button on the model card. Those labels are from the legacy `EndpointManager`. The live page has a Providers section with "Connect a provider" and a sheet with Type, Name, URL and API key. (rechecked)
* `models:132,144-230` uses the legacy slot names and "four tiers". The count of seven is right; the live labels are "Search embeddings", "Fast & parsing", "Deep reasoning", "Code", "Swarm coordinator", "Subsystem archeologist" and "Archeology coordinator".
* `models:152-155` tells the reader to pull `manutic/nomic-embed-code`. That slug still has no query prefix in `embedder.py:64`, so the page recommends a configuration that retrieves worse than the base name. This is the open product fix from 7.3 item 4.
* `byok-batching:65` says the catalogue stage sends the first 30 lines of each file. For large-window models it sends up to 600 or 4000 lines. This understates what goes to the provider.
* `byok-batching:132-133` says the batch profile can be overridden in Settings. No such control exists.
* `byok-batching:191-193` says the dashboard shows an estimated call count and cost before a build. No estimate was found; only actual usage is shown.
* `audit-enrichment:136` says a file not in the graph comes back with `prep: null`. Through the MCP tool every finding with a file path gets a `prep` object with defaults; a live call confirmed it.
* `audit-enrichment:40` says the risk score combines severity with structural impact. Severity is not an input.
* `audit-enrichment:66-81`: the JSON example shows 47 dependents as "high" (20 or more is "critical"), a score the formula cannot produce, and a recommendation string that is not one of the templates.

#### mcp, mcp/ides, mcp/terminal

* `mcp:64`, `ides:40` and `terminal:40` present `--mode direct` as an equivalent daemon-free option. Direct mode lists seven tools and dispatches four; `prep_impact`, `prep_audit` and `prep_observe` return "Unknown tool" (`mcp_direct.py:423-495`). (rechecked)
* `mcpSetup.ts` shows a bare `command: 'prep'` for every client. `mcp_config.py` emits an absolute path for the GUI clients because they do not inherit the shell's `PATH`. A reader who copies the docs snippet into Cursor or Claude Desktop may get a server that fails to start.
* `mcp:75,115` says `prep_projects` inspects project status. It lists id, name, path and whether each project is served.
* `mcpSetup.ts` lists Cline, which `prep mcp-config` does not support, and omits JetBrains, which it does.
* The config file names and keys for Codex, Gemini CLI, Cursor, Windsurf, Antigravity, VS Code, Zed and Cline have no in-repo source and were not checked against vendor documentation. `mcpSetup.ts` and `mcp_config.py` agree on all of them.

#### mcp/paperclip

(rechecked against `packages/paperclip-plugin-prep/src/worker/index.ts`)

* `:70-72,166-177,229-245` documents five working tools. Two call daemon routes that do not exist: `prep:context` sends a GET where only POST exists, and `prep:impact` posts to a path that exists only as a GET with a node id. `prep:audit` sends `categories` where the route reads `category`.
* `:136-138` and `mcp:52` say `auto_context` attaches context to new issues. The event handler only writes a log line.
* `:96-109` gives an install from a checkout without the `npm run build` step the package needs, since `dist/` is not tracked.

#### guides/team-sync and enterprise-deploy

Both pages carry planned banners. These items are about what the code in the repo does, so they would be wrong on release day too.

* `team-sync:111-160`: the workflow in step 2 sets no S3 prefix, and step 3 tells developers to commit `"s3_prefix": "my-repo-name"`. The uploader writes to the bucket root and the client reads from the prefix, so the client finds nothing.
* `team-sync:360-364` says each branch gets its own prefix. The key is prefix plus filename; two branches overwrite each other. (rechecked)
* `team-sync:111-139` never supplies a license, and `sync-headless` exits unless the team feature is licensed. The license is read from a file in the home directory and there is no env var for it.
* `team-sync:32-46,288-297` says developers download the pre-computed graph and compute only deltas. The headless run does not build the files the client looks for, and no consumer of the remote trace artifacts was found.
* `team-sync:168,310` lists the OS keychain as a credential source. Resolution is env vars, then `.sourceprep/.secrets`. (rechecked)
* `team-sync:369-370` documents `$SSH_KEY`. Only `GIT_TOKEN` is handled.
* `team-sync:274` and `enterprise-deploy:132,147` offer IAM role and Managed Identity auth. The S3 config requires an access key and secret.
* `enterprise-deploy:246` says source is uploaded "unless explicitly configured to strip it". Setting the flag has no effect; the loader logs that source will still be uploaded. `team-sync:306` words this correctly.
* `enterprise-deploy:77,104` says the GPU image has `gemma3:12b` baked in. The Dockerfile in the repo bakes `qwen3:4b`.
* `enterprise-deploy:365-378` describes `enforcement.mode` and policy globs as enforced. They are parsed and read by nothing.
* `enterprise-deploy:279-296` marks offline licensing and audit logging "Planned". Verification code and audit endpoints exist, so this now understates.
* Seven sentences on the two pages still read as available today, for example `team-sync:90-93` ("The fastest way to get started") and `enterprise-deploy:25-28`.

### 8.4 Numbers with no source

* "under 10 minutes" (`getting-started:22`), "The 5-Minute Guide" (`quick-start:26`). The only install path today is a source build.
* "For a 50k file repo, the Rust trace index takes less than a second" (`getting-started:67`). No benchmark exists, and the sentence has the stage order backwards.
* "~500 MB" disk (`installation:25`).
* "3-20x" and "<10ms per file" stated as fact (`compression:23,37`, `context:49`, and `llms.txt`). `PRODUCT.md:73` says the figure is not measured and should not be presented as evidence.
* LOD ratios for levels 1, 3 and 5 (`compression:76-99`), "~148 ms" (`embeddings:126`), "5-15 second cold start" (`dynamic-model-loading`).
* Image sizes and both cost tables on the deployment pages; "$0.50" and "~8 API calls" on `byok-batching`.

### 8.5 Demo captions that describe something else

Three demo scripts now exist, and the named exports still alias them, so several captions describe a conversation that does not play.

* `/mcp:124-126` and `/mcp/paperclip:153-155` say the demo shows a `prep` call. It shows `prep_search` and `prep_impact`.
* `/dashboard:193`, `/mcp/ides:34` and `/mcp/terminal:46` describe an IDE or terminal session. All render the Claude Desktop chat.
* `/how-it-works/smart-search:57,84`, `/how-it-works/context:113`, `/how-it-works/code-graph:126` and `/guides/codebase-audit:81` each name tools or a scenario the script does not contain.
* `/mcp:149` says the panel shows which agents are using the index. It shows Paperclip agent controls.
* `/guides/concurrency-discovery:95` says the widget shows concurrency state. It shows service status only.
* `DemoContextOutput` (on `context` and `compression`) uses a header format, LOD assignments and line spans the API does not return, under a caption that calls it the payload the agent receives.
* `DemoAuditPanelWithFindings` lists analyzers named `naming` and `coupling`, which do not exist.

### 8.6 Product defects the docs repeat

These are code problems. A docs edit can only route around them, so each needs a decision: fix the code, or remove the claim.

1. `prep build --full` does nothing. The CLI sends `full=true` and the route never reads it (`projects/build.py:23-73`). (rechecked)
2. `prep_audit(action="verify")` calls a deleted route and returns 404. (rechecked)
3. `prep drift` reads a `summary` field the coverage endpoint does not return, so it prints zeros with the daemon up and demo numbers with it down.
4. `audit_config` overrides are never applied, and `auto_run_after_deep` and `auto_synthesize` are read by nothing. (rechecked)
5. `sync.strip_source_content: true` has no effect.
6. The Paperclip plugin's `prep:context` and `prep:impact` call routes that do not exist. (rechecked)
7. Direct-mode MCP advertises seven tools and dispatches four. (rechecked)
8. The CLI sends no bearer token, and the desktop app starts its daemon with one, so CLI commands against an app-started daemon should get 401. Read from code, not run.
9. `team_config.json` policy fields (`enforcement.mode`, globs) are parsed and unused.
10. The concurrency reset panel and the seeded system concept still say "24 hours".
11. `manutic/nomic-embed-code` has no query prefix, and `prep_concepts` drops `concept_id`, `question_id` and `answer`. Both were already listed in section 7 and are still open.

### 8.7 Smaller items

* `docs.ts` has no "(Planned)" on the two Deployment entries, while `llms.txt` and the pages do.
* `llms.txt` calls context assembly "token-budgeted"; the budget is in characters.
* The home page card says "Embedding Models" where the sidebar says "Built-in Embeddings".
* `/getting-started` and `/getting-started/quick-start` still walk through the same sequence.
* `/mcp` names SSE as a transport without giving the endpoint (`/mcp/sse` on the daemon, `/sse` on port 8401).

### 8.8 Errors that came from this document

* `OLLAMA_HOST` was added to `/cli/config` because `3A` listed it as a missing variable. Nothing reads it. I did not catch this in section 7.
* Section 7.7 told the editor to fix "`scan` versus `verify`" on `/guides/codebase-audit`, repeating the claim in `3G` that the analyzers run through `verify`. I had not opened that code path. The page now states the `verify` claim, and it is wrong.
* `3F` suggested checking "in dev builds" against `developer_debug_mode`. The original wording was right and the edit replaced it with the wrong one.
* `3G` said the colored dots on `/guides/path-weights` did not show indexing status. The page was right.
* Section 4.1 asked for the five `/dashboard#` anchors to be preserved. They were, by keeping the legacy panel sections, and that is where most of the `/dashboard` errors now come from. Section 7.3 item 1 had already found that those anchors have no live caller, so the sections can be rewritten around the real tabs.

### 8.9 Fix pass (2026-12-18)

The docs-only items in 8.3, 8.5 and 8.7 were fixed in the working tree the same day, as text edits to 30 page files plus `docs.ts`, `llms.txt` and the audit demo's sample data in `demos.tsx`. No component, section, anchor or demo embed was added or removed. The app typechecks and all 37 routes prerender in a production build.

Still open, because each needs a product decision before the docs can say something true:

* The code defects in 8.6 themselves. In a second pass the same day the pages stopped repeating them: `--full` and `prep drift` now say what the commands do today, `verify` and the two unread `audit_config` keys are gone, the threshold table is labelled as built-in values, the concurrency page describes the 60-second-to-30-minute hold and the Ollama Cloud fixed limit, direct mode lists the three tools it lacks, the Paperclip page marks the two failing tools, and the team policy fields are marked as parsed but not applied. When a defect is fixed in code, the matching sentence needs to change back. Item 8 (CLI token against an app-started daemon) had no sentence to change and is still untested.
* The team-sync end-to-end design (8.3: the headless run does not build the files the client looks for). The page still describes it as planned behavior.
* `mcpSetup.ts` (shared with the dashboard): bare `prep` command, the Cline entry, no JetBrains entry.
* The enrichment scaling ledger data (`enrichmentScalingData.ts`).
* The numbers in 8.4, apart from the "50k file repo" sentence, which was removed.
* The Gemma 3 model named in the GPU image rows and cost tables on the two deployment pages, and "No code leaves your network" on `/guides/enterprise-deploy`, which the page's own OpenAI row contradicts.
