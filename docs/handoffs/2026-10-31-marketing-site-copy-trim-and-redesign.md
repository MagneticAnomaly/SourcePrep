# Handoff: Marketing Site — Copy Review, Trim, and Below-Header Visual Redesign

**Date:** 2026-10-31 (initial pass completed 2026-11-01 — see §0)
**Repo:** `/Volumes/4TB-BAD/HumanAI/CoDRAG` (SourcePrep)
**Scope:** `websites/apps/marketing/src/` — all 23 pages, but the visual-design work is **below the header** only.
**Skills to load first:** `copywriting` → `copywriting-hooks` (punchy opening hooks & headlines) → `copywriting-cta` (conversion CTA blocks) → `copy-editing` (7 sweeps), `natural-writing` (base anti-slop layer), `impeccable` (visual redesign below header).
**Companion handoff:** [2026-10-31-docs-site-copy-review.md](2026-10-31-docs-site-copy-review.md) — run that one FIRST; this job SECOND. Reasons and the dependency chain are in its §0.

---

## 0. Initial pass record (2026-11-01) — run SECOND, after the docs job

**Already done in the initial pass** (do not redo; verify and build on):
- Full-app ban-lexicon sweep: **2 hits, both fixed**:
  - `faq/page.tsx:288` — "designed to support both seamlessly" → "Both modes work from the same index: the code index always stays local on your machine, regardless of which LLM answers." (Also kills the weak "However," opener.)
  - `compare/prep-vs-cursor-indexing/page.tsx:93` — dropped "seamlessly" + tightened "while you are actively typing code in" → "while you type in".
- **Claims corrected on the home page** ([page.tsx](websites/apps/marketing/src/app/page.tsx)): "up to 20× structural compression" → "3–20× structural compression" in both the hero payoff line and the trust strip. Ground: the honest range is 3–20× (`docs/ARCHITECTURE.md:98`, `docs/Phase132_DocsBehavioralFidelity/03_TierC_concepts.md`); "up to 20×" cherry-picked the top of the range. The docs site already used 3–20×.
- `npx tsc --noEmit` green for the marketing workspace; home + FAQ edits verified rendering in the browser (dev server `.claude/launch.json` → `marketing-site`; note: its dev script hardcodes `-p 3000`, and 3000 was occupied in the initial pass so the preview pane landed on a fallback port — the server itself serves on 3000).
- Known pre-existing, **not fixed** (out of initial-pass scope, tracked here for the full pass): plausible.io analytics script 404 (`plausible.io/js/pa-…js`) on every page; `MARKETING_SITE_AUDIT.md` issues #1–#5 (sitemap coverage, future-dated changelog, internal TODO in integrations, careers contradiction, contact redirect).

**Remaining work, prioritized:**
1. **The `compare/*` pages** — worst puffery left on the site. `compare/prep-vs-greptile/page.tsx:23` ("superior context intelligence", "deep epistemic tracing" — fails the swap test; a competitor signs that line about their own product). All three compare pages need the full `copywriting` diagnosis → swap-test pass.
2. **Hero + `DevMarketingHero`/`MarketingHero` components** — hero copy passes through the swap test; the "epistemic context" phrasing in the live hero ("Give your AI access to the epistemic context…") is jargon-heavy and should be tested against `COPY_DECK.md`'s plainer hero variants.
3. **Feature walls** — `marketingFeatures`/`prepFeatures` live in `packages/ui` (`@prep/ui`); their descriptions need the copy-editing sweeps. **Coordinate with the docs job**: `packages/ui` is shared — land docs-site copy commits first, then this job may touch the package.
4. **Below-header visual redesign** (`impeccable`) — not started. The initial pass was copy-only.
5. **`MARKETING_SITE_AUDIT.md` issues #1–#5** — each needs a fix or an explicit wontfix note in the audit file.

---

## 1. Objective

The marketing pages read as AI-drafted: inflated value props, feature walls, and
puffery. The sections below the header are visually heavy and crowded. Two jobs:

1. **Copy review + trim.** Every page passes through the `copywriting` skill's
   three-question gate: does the line paint a picture, is it falsifiable, does it
   survive the swap test (would a competitor NOT sign it)? Then the `copy-editing`
   Seven Sweeps, with the trim bias: every paragraph starts as guilty.
2. **Visual redesign below the header.** Keep the site header (nav, logo, CTA
   placement) as-is. Rework what renders under it: section spacing, hierarchy,
   feature tiles, social-proof band, page-specific "Radical Design Directions"
   leftovers.

## 2. Canonical sources (do not contradict)

| Source | Governs |
|---|---|
| `docs/Phase12_Marketing-Documentation-Website/COPY_DECK.md` | Approved value props, taglines, "No LLM Required" messaging. If copy changes contradict the deck, update the deck in the same commit. |
| `docs/MARKETING_NAV_CANONICAL.md` | Nav structure — out of scope (header untouched), but section anchors must keep matching it. |
| `docs/MARKETING_MASTER_TODO.md` | Milestone framing; log completion under MKT-M2 or a new entry. |
| `docs/MARKETING_SITE_AUDIT.md` | Known copy findings — reconcile: any finding you address, mark addressed. |

## 3. Pages in scope

`websites/apps/marketing/src/app/` — 23 `page.tsx` routes: home (`page.tsx`, 268
lines), `about`, `blog`, `changelog`, `claude-code`, `community`, `compare` (+ 2
`compare/prep-vs-*` pages), `download`, `faq`, `immune-system`, `integrations`,
`paperclip`, `pricing`, `research`, `security`, `setup`, `support`, `terms`,
`dev/cli-demos*`, `_careers`. Shared chrome: `layout.tsx`, `ClientLayout.tsx`,
`DevMarketingHero.tsx` (hero copy is in scope; hero *container* visual treatment
is in scope as "below header", the header bar itself is not).

## 4. Process

1. Read `COPY_DECK.md` and `MARKETING_SITE_AUDIT.md` before any edit.
2. Draft one pass per page: `copywriting` diagnosis first (blank-brief vs
   real-voice vs point-edit), then trim, then the design pass.
3. One commit per page (or logical group) so a bad redesign is revertible alone.
4. Copy claims that need data we don't have: mark `[NEED: <evidence>]` inline
   rather than smoothing over them. Never invent numbers, logos, or testimonials.

## 5. Constraints

- **Banned:** AI tells per the installed skills' ban lists — "It's not X, it's Y"
  reveals, negation piles ("no X, no Y, no Z"), rule-of-three adjectives without
  operational meaning, "seamless"/"robust"/"state-of-the-art", em-dash overload in
  short copy, fake metrics ("up to N×" with no N we can defend).
- **Honesty gates:** every claim must be supportable from the repo ( benchmarks
  live in `docs/Phase139_*`, `docs/BUDGETS_POLICY.md`, etc.). A declined claim
  names what evidence would unlock it.
- **Visual:** do not break the existing design-system tokens
  (`tailwind.config.cjs`, `websites/tailwind.preset.cjs`). Responsive down to 375px.
  No layout shift on load; LCP element must remain text, not an image swap.
- **Do not** touch routes, internal links' hrefs, or the docs/support/payments
  apps. `dev/cli-demos*` legacy pages: trim copy only, no redesign.

## 6. Verification

- `cd websites/apps/marketing && npm run dev` (or the repo's `scripts/run_websites.sh`),
  then click through every changed page at desktop + 375px; screenshot before/after.
- `npm run build` and `npm run typecheck` must pass for the marketing workspace.
- Text-only checks: grep the final diff for the banned-lexicon list and `[NEED:` markers
  (all `[NEED:` items listed in the completion report, not left silent).

## 7. Deliverables

1. This repo, branch `marketing/copy-trim-redesign-2026-10-31`, one commit per page group.
2. Updated `COPY_DECK.md` where copy changed materially.
3. A `docs/MARKETING_SITE_AUDIT.md` addendum: findings addressed / remaining.
4. Before/after screenshots for every redesigned page (attach to the completion note).