# Marketing Site Audit & Cleanup Plan (2026-12-16)

> **Scope:** `websites/apps/marketing` (`sourceprep.io`) and shared marketing components in `packages/ui/src/components/marketing/` and `packages/ui/src/components/console/`.
> **Status:** Approved by Eric on 2026-12-16 for phased `/swarm` execution.
> **Supersedes:** [MARKETING_SITE_AUDIT.md](./MARKETING_SITE_AUDIT.md) (May 2026) and [2026-10-31-marketing-site-copy-trim-and-redesign.md](./handoffs/2026-10-31-marketing-site-copy-trim-and-redesign.md).

---

## 1. App Goals & Developer Positioning Lens

Per [PRODUCT.md](../PRODUCT.md) and [CHARTER.md](../CHARTER.md), SourcePrep exists to solve concrete daily friction for an **individual developer already using AI coding tools** (Claude Code, OpenAI Codex, Cursor, Windsurf, VS Code + GitHub Copilot, Gemini CLI, and other MCP clients):

1. **Prep before the AI call ("Run prep before grep"):** Run a local daemon and MCP server so your coding agent starts from a persistent structural graph and semantic index instead of burning turns grepping blind across unfamiliar files.
2. **Stop blast-radius blindness & cross-session amnesia:** Give agents call-graph impact analysis (`prep_impact`), architectural constraints (`prep_concepts`), enriched linter/SARIF findings (`prep_audit`), and file-linked observations (`prep_observe`) that automatically flag `[STALE]` when underlying code changes.
3. **Make AI context inspectable and controllable:** Give the human a local dashboard (`prep ui` or desktop app) to verify index freshness, control scope and path weights, and inspect what the agent actually receives.
4. **Stay permanently open and local-first:** Apache-2.0 permanently, contributions under DCO, no CLA, no source-available flip, and no capability paywalls. Your code and index stay on your machine; **SourcePrep runs with local/private LLMs (Ollama) or cloud/BYOK APIs (Ollama Cloud, Anthropic, OpenAI, Google)** — never proxied and never marked up.

### Core Positioning Decision (3D)

SourcePrep was **never designed to run without an LLM**. Any "no-LLM pipeline" framing is not worth advertising and misleads evaluators. The real distinction developers care about is **who runs the LLM and where your code goes**:
- Your codebase index, Rust AST graph, and ONNX embeddings live locally on your machine.
- Enrichment and reasoning run on **your choice of local/private LLMs (via Ollama) or cloud/BYOK providers** — not a mandatory vendor cloud.

---

## 2. Full Audit Record (2026-12-16)

### A. Solid / Considered Set

| Surface | File(s) | Verdict & Notes |
|---|---|---|
| **Home Hero** | `packages/ui/src/components/marketing/heroes/yale.tsx` | **Frozen.** Do not edit copy, typography, or layout. Only wiring fix permitted: its two Documentation links currently point to `href="#"` and `href="/docs"` (404) instead of `https://docs.sourceprep.io`. |
| **Header Nav** | `websites/apps/marketing/src/app/ClientLayout.tsx` | **Set.** Canonical 4-item cross-site nav (`Docs · Pricing · Download · FAQ`) + `Get Started`, matching `docs/MARKETING_NAV_CANONICAL.md`. |
| **Footer Structure** | `packages/ui/src/components/site/SiteFooter.tsx` | **Set.** Clean 2-column link layout (`Product` / `Company`). Keep `/changelog` in `Product`. |
| **Research / Bibliography** | `websites/apps/marketing/src/app/research/page.tsx`, `ResearchHero.tsx` | **Set.** Strongest trust signal on the site — calm, factual, zero hype (*"and what we changed when we disagreed"*). |
| **Pricing Core Offer** | `websites/apps/marketing/src/app/pricing/page.tsx` | **Solid core, light tidy.** Clear open-core positioning (*"Convenience, not capability"*), honest Apache-2.0 commitment, accurate tier prices ($0 OSS, $29 Pro one-time, $9/seat/mo Teams, $24/seat/mo Enterprise). Only needs trimmed privacy repetition and updated local/private vs cloud/BYOK LLM bullet. |
| **Home Section 1 Hook** | `websites/apps/marketing/src/app/page.tsx` | **Keep `"Run prep before grep"`** as the H2; revise everything below it. |
| **Changelog** | `websites/apps/marketing/src/app/changelog/page.tsx` | **Keep** (per user instruction). Keep linked in footer and sitemap; refresh release notes once beta/public releases ship. |
| **Security & Privacy Substance** | `websites/apps/marketing/src/app/security/page.tsx` | **Solid substance, clean chrome & contradictions.** Keep localhost bind, bug-report include/exclude inventory, Resend disclosure, and data-retention table; fix internal license/Teams contradictions and strip fake terminal chrome. |

### B. Good Topics, Poorly Explained (Revise)

| ID | Surface | Problems Found | Revision Direction |
|---|---|---|---|
| **3A** | Home Section 1 (`page.tsx` + `FeatureBlocks.tsx` `marketingFeatures`) | 6 live typos/grammar errors (`can be challenge`, `iterates though enriching it's`, `scoped an`, `stategic`, `infomed`, `structually`); `"100k files"` alienates normal repos; repeats Hero `3–20×` claim; relies on abstract `"what, why, when, and how"` filler. | Keep `"Run prep before grep"` H2. Rewrite the intro and 3 beats in crisp, typo-free developer language covering cold-start grep loops → local structural graph + memory → blast-radius-aware edits, with zero Hero-stat repetition. |
| **3B** | Home Star Demo (`demo-scripts.ts` `claudeDesktopDemo`) | Currently shows a trivial `PUT /api/settings` vs `POST` mismatch that plain `grep` solves in seconds. Also reused verbatim across multiple pages. | Keep the Claude Desktop animation (`AnimatedDesktop`) as the star showcase on the homepage, but replace the script with a high-signal developer story where grep fails: e.g., checking blast radius (`prep_impact`) before deleting/refactoring a seemingly unused helper, uncovering non-obvious callers + a recorded `[STALE]` note or architectural constraint (`prep_observe` / `prep_concepts`). |
| **3C** | Home Capabilities 9-Card Wall (`page.tsx` + `prepFeatures`) | 9 dense cards mix internal plumbing jargon (`Atlas Routing`, `subsystem segments`, `swarm mode`) with duplicates of things already stated higher up (`Structural Code Graph`, `Smart Context Compression`, `Native MCP Server`), while omitting `prep_impact` and the local dashboard. | Replace the 9-card filler wall with 4 concise, non-overlapping outcome cards: (1) Blast-radius & call-chain impact, (2) Staleness-aware cross-session memory (`[STALE]`), (3) Architectural guardrails & linter/SARIF enrichment, (4) Local dashboard to inspect freshness and steer agent scope. |
| **3D** | LLM Framing (`page.tsx`, `pricing`, `security`, `FeatureBlocks.tsx`) | `"Any LLM"` reads vaguely like SourcePrep is a chat app or model router; `FeatureBlocks.tsx` still names stale `"Ollama Kimi2.6"`; some pages pitch `"without any external LLM"`. | Clarify consistently everywhere: SourcePrep is built for LLMs and runs on **local/private LLMs (Ollama) or cloud/BYOK APIs (Ollama Cloud, Anthropic, OpenAI, Google)** — while your code and index stay on your machine. |
| **3F** | Download vs. Setup (`download/page.tsx`, `setup/ClientPage.tsx`) | `/download` duplicates all 10 `MCP_TOOLS` JSON configs from `/setup` and Docs `/mcp/*`, and tells beta visitors to run `pip install prep` even though wheels are not on PyPI yet (`pyproject.toml:54`, `README.md:223`). | Tidy `/download`: remove the full `MCPConfigs` tabbed widget, show one universal MCP snippet with a link to `https://docs.sourceprep.io/mcp`, fix beta install instructions so they don't point to a nonexistent PyPI package, and retire `/setup` via redirect to Docs. |

### C. Arbitrary, Unapproved, or Shouldn't Be on This Site (Cut / Redirect)

| ID | Surface | Problems Found | Disposition |
|---|---|---|---|
| **3E** | Rogue single-feature pages (`/immune-system`, `/paperclip`, `/claude-code`) | Unapproved single-feature/single-integration pages that grew organically, link to 404 Docs paths (`/integrations/*`), contradict tool counts (claim 6 tools instead of 7), or repeat docs. | **Delete routes** and permanent-redirect to the relevant Docs pages (`/mcp`, `/mcp/terminal`, `/mcp/paperclip`). |
| **4A** | Home YouTube embed & bottom "Trust Strip" (`page.tsx`) | YouTube embed (`"See it in action"`) competes with the interactive Claude Desktop demo (`"See It Work"`). Below it, `"Built for professionals who take their code seriously"` + 4 stat blocks (`3–20×`, `Full Graph`, `<100ms`, `Any LLM`) repeats the Hero verbatim and cites unmeasured figures (`PRODUCT.md:73`). | **Remove the YouTube video** (keep Claude Desktop animation as the star demo) and **replace the redundant 4-stat block** with verifiable trust facts (Apache-2.0 forever, no capability paywall · Local code index, zero telemetry · Local/private LLMs or Cloud BYOK · 8 languages parsed in Rust) + primary CTA + Compare + FAQ + GitHub Discussions link. |
| **4B** | Unapproved 1:1 compare pages (`/compare/prep-vs-cursor-indexing`, `/compare/prep-vs-greptile`) | Orphaned routes packed with AI puffery (*"superior context intelligence"*, *"meticulous structural trace graph"*, *"A Match Made in Heaven"*), false claims (*"enterprise teams are switching"*, *"zero-latency"*), and inaccurate competitor summaries. | **Delete** both routes and redirect permanently to `/compare`. |
| **4D** | Verbose Integrations grid & `/integrations` page | Homepage wastes an 8-card grid (including alpha Paperclip and a blank Codex logo) with 5 broken `#hash` anchors just to say "MCP". `/integrations` embeds the same demo twice, links to a 404 docs URL, and falsely claims *"some advanced graph views are Pro-tier"* (violating `CHARTER.md`). | **Delete `/integrations`** (redirect to `https://docs.sourceprep.io/mcp`) and replace the homepage 8-card grid with a concise, plain-spoken section naming Claude Code, OpenAI Codex, Cursor, Windsurf, VS Code + Copilot, and any MCP client. |
| **4E** | `/about` | Orphaned page repeating the homepage pitch, breaking integration ordering, and claiming *"built by a small team of engineers"* vs. solo maintainer in `CHARTER.md:78`. | **Delete `/about`** and permanent-redirect to `/`. |
| **5** | `/blog`, `/rss`, `/_careers`, `/community`, `/setup`, `/dev/cli-demos*` | `/blog` & `/rss` publish 3 empty placeholder cards with dead links and 404 URLs (violating `PRODUCT.md:82`). `/_careers` is dead and self-contradictory. `/community` is an orphaned neon page wrapping GitHub links. `/dev/cli-demos*` leaks internal curation pages in `marketing/src/app/` (and `dev/layout.tsx` returns HTTP 200 on production instead of calling `notFound()`). | **Delete `/blog`, `/rss`, `/_careers`, `/community`, `/setup`, `/dev/cli-demos*`**. Redirect `/community` → GitHub Discussions, `/setup` → `https://docs.sourceprep.io/mcp`. **Migrate all CLI, IDE, and Claude Desktop demos plus `variants.ts` into Storybook (`packages/ui/src/stories/console/`) before deleting `/dev`.** |
| **Chrome & Leaks** | `/security`, `/terms`, `layout.tsx` | `/terms` exposes `(Phase 144)` publicly (`terms/page.tsx:27`). Both `/security` and `/terms` use fake terminal chrome (`System_Policy: Security_v3.1`, pulsing red dot, `Architecture_Viewer`, `Document_Viewer`, `ALL_CAPS_SNAKE_CASE` buttons). Global `layout.tsx` metadata leads with *"Epistemic Code Context"* and *"autonomous agents and intelligent workflows"*. | Strip all `Phase#` labels and fake terminal chrome; rewrite `layout.tsx` metadata in plain developer language. |

---

## 3. Verified Ground-Truth Contradictions Fixed / Tracked

1. **Pro/Teams license revalidation (`security/page.tsx` §01/§03 vs. §05):**
   - Per `docs/Phase142_OSS-First/LEGAL_SECURITY_MESSAGE_AUDIT_2026-07-19.md` (`lemon_squeezy.py` and `licensing.py`): OSS builds make zero license calls; current Pro/Teams licenses activated via Lemon Squeezy re-validate with `api.lemonsqueezy.com` every 7 days (30-day offline grace, no code/index/usage sent); offline Ed25519 verification is planned for Enterprise/future builds.
   - `security/page.tsx` §05 previously claimed one-time offline Ed25519 for Pro directly contradicting §§01 & 03 on the same page. Reconcile §05 with §§01 & 03 (and track `faq/page.tsx:276` in the deferred FAQ pass).
2. **Teams shared-index sync (`pricing/page.tsx:197` vs. `security/page.tsx:271`):**
   - Per `remote_sync.py:49`, `strip_source_content` defaults to `False` today (source content is included by default; strip mode is wired for the client path and planned for the headless CI uploader).
   - `security/page.tsx:271` incorrectly claimed *"never source"*. Align with `pricing/page.tsx:197`.
3. **VS Code extension Pro-tier paywall (`integrations/page.tsx:152-153`):**
   - Claimed *"some advanced graph views are Pro-tier"*, violating `CHARTER.md:55-62` ("no capability paywalls"). Eliminated with `/integrations` removal.
4. **PyPI `pip install prep` (`download/page.tsx:119`, `setup/ClientPage.tsx:71`):**
   - Per `pyproject.toml:54` and `README.md:223`, wheels are not on PyPI yet. Fix `/download` beta instructions to point to beta access / source build docs instead of a broken `pip install prep` command.
5. **Broken Hero documentation links (`yale.tsx:37,95`):**
   - `href="#"` and `href="/docs"` both fail on `sourceprep.io`; point both `href`s to `https://docs.sourceprep.io` without modifying any Hero copy or layout.
6. **Broken Docs links in subpages & sitemap drift:**
   - `/integrations`, `/claude-code`, `/paperclip` pointed to nonexistent `docs.sourceprep.io/integrations*` paths; `sitemap.ts` listed `/blog` and `/setup` while omitting `/compare`.

---

## 4. Complete Route Disposition Matrix

| Route | Action | Target / Notes |
|---|---|---|
| `/` | **Revise below Hero** | Hero frozen (only fix 2 Doc `href`s). Rewrite Section 1 body, upgrade Claude Desktop demo, replace 8-card Integrations + 9-card Capabilities + YouTube + 4-stat strip with focused capability cards + LLM/MCP clarity + verifiable trust CTA. |
| `/download` | **Revise** | Remove duplicated `MCP_TOOLS` JSON tabs; fix beta install path; link to `https://docs.sourceprep.io/mcp` and GitHub Discussions. |
| `/pricing` | **Light revise** | Trim repeated privacy lines; clarify local/private LLMs vs cloud/BYOK; keep pricing, Apache-2.0, and accurate Teams sync note intact. |
| `/security` | **Revise** | Strip terminal cosplay (`System_Policy`, `Architecture_Viewer`, etc.); reconcile §05 license revalidation & Teams sync footnote; update §04 LLM framing. |
| `/terms` | **Revise** | Remove `(Phase 144)` internal label and terminal cosplay; keep legal substance untouched. |
| `/research` | **Keep (Set)** | No changes needed. |
| `/changelog` | **Keep** | Retain in footer & sitemap; schedule real release-note refresh once public/beta releases land. |
| `/compare` | **Defer (High Priority)** | Requires dedicated 2026 competitive research pass before rewriting `CompetitorMatrix`. |
| `/faq` | **Defer** | Requires dedicated trim & review pass (collapse 15 essays → 7–8, move operator knobs to Docs, remove no-LLM framing, align Pro license line). |
| `/support` | **Defer (Business Review)** | Keep live until business decides whether `support.sourceprep.io` serves paid/business customers vs. OSS GitHub Discussions. |
| `/setup` | **Delete + 308** | Redirect to `https://docs.sourceprep.io/mcp`. |
| `/integrations` | **Delete + 308** | Redirect to `https://docs.sourceprep.io/mcp`. |
| `/claude-code` | **Delete + 308** | Redirect to `https://docs.sourceprep.io/mcp/terminal`. |
| `/paperclip` | **Delete + 308** | Redirect to `https://docs.sourceprep.io/mcp/paperclip`. |
| `/immune-system` | **Delete + 308** | Redirect to `https://docs.sourceprep.io/mcp`. |
| `/community` | **Delete + 308** | Redirect to `https://github.com/MagneticAnomaly/SourcePrep/discussions`. |
| `/about` | **Delete + 308** | Redirect to `/`. |
| `/compare/prep-vs-cursor-indexing` | **Delete + 308** | Redirect to `/compare`. |
| `/compare/prep-vs-greptile` | **Delete + 308** | Redirect to `/compare`. |
| `/blog`, `/rss` | **Delete** | Remove placeholder blog posts and broken RSS links until real articles exist. |
| `/_careers` | **Delete** | Remove dead internal folder. |
| `/dev/cli-demos*` | **Migrate → Delete** | Move Terminal CLI, IDE split-pane, Claude Desktop stories, and `variants.ts` into Storybook (`packages/ui/src/stories/console/`), then delete `/dev`. |

---

## 5. Deferred Work Tracks (Documented for Follow-Up Sessions)

### Track 1 (HIGH PRIORITY): `/compare` & `CompetitorMatrix` Market Research
- **Why deferred:** The AI coding tools market moved substantially in 2026; `CompetitorMatrix.tsx` currently compares against 7 mostly niche/early tools (including sunset `bloop`), misses what developers actually evaluate against SourcePrep today, and uses a scroll-hijacking, hover-only tooltip UI.
- **Research & redesign checklist:**
  1. Re-verify current 2026 capabilities of primary alternatives: **Claude Code native codebase search/memory**, **Cursor indexing**, **Windsurf**, **Greptile**, **Sourcegraph**, **Augment**, and active MCP code-graph servers (**Serena**, **GitNexus**, etc.).
  2. Reframe around architectural categories or 3–4 current peers rather than dead tools.
  3. Replace `e.preventDefault()` wheel-hijacking, hover-only detail tooltips (inaccessible on mobile/keyboard), hardcoded `#0c1222` dark cells, and the bouncing scroll pill with clean inline rows.
  4. Remove the duplicated `"Companion, not a framework"` 4-card grid at the bottom of `CompetitorMatrix.tsx` and the stale `"to your own S3 bucket"` note (`#L550`).

### Track 2: `/faq` Dedicated Trim & Review
- **Why deferred:** Needs a focused pass to separate buyer-evaluator questions from operator manual reference without losing genuine research citations.
- **Trim checklist:**
  1. Collapse the 4 overlapping token-window/saturation essays (`context-window`, `saturation`, `lost-in-middle`, `paste-codebase`) into 1–2 tight answers.
  2. Collapse the 3 overlapping "how is this different from RAG / IDE indexing / semantic search" answers (`already-indexed`, `just-rag`, `semantic-search`) into 1 clear table + 1 concise paragraph.
  3. Merge `persistent-memory` and `stale-context` (they repeat the same `auth.py` `[STALE]` example back-to-back).
  4. Move pure operator-tuning tables (`weights`, `not-enough`, `trace-dump` — documenting `k`, `max_chars`, `min_score`, `trace_expand`) to `docs.sourceprep.io` and link if needed.
  5. Remove `"no-LLM"` / `"doesn't need Ollama"` claims that clash with User 3D, and align line 276 with the 7-day Lemon Squeezy Pro/Teams revalidation reality.

### Track 3: `/support` Business & Audience Review
- **Why deferred:** Needs a product/business decision on audience boundaries before consolidating routes.
- **Questions to resolve:**
  1. Is `support.sourceprep.io` strictly for **paid/business customers** (Pro/Teams/Enterprise bug triage & direct tickets) while OSS community users go directly to **GitHub Discussions + Issues**?
  2. Should `marketing/support` redirect to `support.sourceprep.io`, or serve as a lightweight triage router between GitHub Discussions (OSS) and `support@sourceprep.io` (paid/business)?
  3. Verify `ClientLayout` footer (`support.sourceprep.io`) matches in-page links (`/pricing` and `/download`) and confirm response-target SLAs match `terms/page.tsx`.

### Track 4: `/changelog` Release Refresh
- Keep `/changelog` live in the footer and sitemap; replace `0.5.0-alpha (In progress)` / `0.9.0-beta (Planned)` with dated, factual milestones once beta/public releases ship.

---

## 6. Phased `/swarm` Execution Plan

### Wave 1 — Parallel Foundation Cleanup (3 workers, `workspace: "share"`)
1. **`route-pruner`:** Delete unapproved/placeholder routes (`/blog`, `/rss`, `/_careers`, `/community`, `/immune-system`, `/paperclip`, `/claude-code`, `/integrations`, `/about`, `/setup`, `/compare/prep-vs-*`), wire `permanent: true` redirects in `next.config.js`, update `sitemap.ts`, clean `layout.tsx` metadata, and fix only the two broken Doc `href`s in `YaleHero`.
2. **`policy-cleaner`:** Strip fake terminal chrome & `(Phase 144)` from `/security` and `/terms`, reconcile §05 licensing + Teams sync in `/security`, clarify local/private vs. cloud/BYOK LLMs across `/security` and `/pricing`, trim privacy repetition on `/pricing`, and tidy `/download` (remove `MCPConfigs` widget, fix beta install path, link to Docs MCP & GitHub Discussions).
3. **`storybook-demos`:** Restore the original Terminal CLI and IDE split-pane demo renderers from `b75de36bb^` into `packages/ui/src/stories/console/` (keeping `AnimatedCLI`/`AnimatedIDE` shims intact for Docs), migrate `variants.ts` into `packages/ui/src/stories/console/demo-variants.ts`, add `AnimatedDesktop.stories.tsx` + update `AnimatedCLI.stories.tsx` & `AnimatedIDE.stories.tsx`, and delete `websites/apps/marketing/src/app/dev/`.

### Wave 2 — Star Demo & Homepage Overhaul (2 workers, `workspace: "share"`)
1. **`claude-demo-author`:** Replace the trivial `PUT`/`POST` `claudeDesktopDemo` script in `demo-scripts.ts` with a high-signal impact + memory/constraint story where grep fails and SourcePrep prevents a subtle regression.
2. **`homepage-rewriter`:** Clean `FeatureBlocks.tsx` (`marketingFeatures` typos/framing + `prepFeatures` LLM copy) and rewrite `websites/apps/marketing/src/app/page.tsx` below the frozen Hero: `"Run prep before grep"` Section 1, upgraded Claude Desktop star demo (YouTube embed removed), focused 4-card capabilities + concise local/BYOK LLM & MCP editor band (replacing the 8-card grid + 9-card wall), and verifiable trust strip + CTA + GitHub Discussions link.

### Wave 3 — Integration, Build, Hygiene & Visual QA
- Merge all worker changes cleanly into the workspace, rebuild `@prep/ui`, run `tsc --noEmit` and production builds (`marketing`, `docs`, `storybook`), verify zero dead links / zero `Phase#` leaks / zero banned copy patterns, and inspect rendered desktop & 375px mobile screenshots of the updated marketing site.

---

## 7. Completion Record (2026-12-17)

All code and copy tracks from the 2026-12 audit are now complete on `main`:

1. **Yale Broadsheet Restoration & Second-Audit Polish:** Restored the 4-chapter Yale Broadsheet editorial grid (`YaleBroadsheet`, `EpistemicLens`, `DiagnosticWorkbench`, `MemorySystemPlate`, `ProtocolMatrix`) plus `QueryContextLedger` and `EnrichmentScalingLedger` with zero card walls while keeping `YaleHero` frozen. Added interactive accessible archetype tabs and pause controls to `EnrichmentScalingLedger`, reconciled Chapter 1 token numbers (`~1.5K` single lookup vs `5K–12.5K` assembly), removed internal telemetry jargon (`Atlas Routing`, `Role-Aware Context`, `~64:1 read-to-write bottleneck`), fixed `AnimatedDesktop` streaming code pills and sidebar truncation, unified `Devin Desktop` metadata naming, fixed WCAG duplicate `<main>` landmarks across marketing routes, and updated X links to `https://x.com/SourcePrep`.
2. **Track 1 (`/compare` & `CompetitorMatrix` Overhaul):** Replaced legacy `bloop` / hover-tooltip / wheel-hijacking matrix and the 4-card `"Companion, not a framework"` wall with a semantic Yale Broadsheet comparison table covering 6 active 2026 peers (`Claude Code`, `Cursor`, `Augment Code`, `Greptile`, `Serena`, `GitNexus`) and an open 2-column `"Where each tool wins"` trade-off breakdown grounded in verified 2026 licensing and capabilities.
3. **Track 2 (`/faq` Trim & Reconciliation):** Collapsed 15 overlapping accordions down to 8 scannable Yale Broadsheet disclosures, reconciled Pro/Teams 7-day Lemon Squeezy revalidation (`api.lemonsqueezy.com` + 30-day offline grace) with `/security`, removed no-LLM and removed LLMLingua-2/BERT claims, and framed local Ollama vs. cloud BYOK consistently.
4. **Track 3 (`/support`) & Track 4 (`/changelog`):** Restyled `/support` and `/changelog` into the hairline Yale Broadsheet grammar while preserving existing SLAs/channels and avoiding unshipped release-date fabrication. Remaining non-code business decisions:
   - Confirm whether `support.sourceprep.io` will be reserved strictly for paid/business customers while OSS community users go exclusively to GitHub Discussions/Issues.
   - Refresh `/changelog` entries with dated milestones once `0.5.0-alpha` / `0.9.0-beta` builds ship publicly.
