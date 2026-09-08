# R1 — Competitive Teardowns

**Needs:** web access. Repo access optional.
**Output:** `R1_FINDINGS_competitive-patterns.md` in this directory.
**Runs in parallel with:** R2–R6. Do not wait for them.
**Read first:** [`00_EVIDENCE_baseline.md`](00_EVIDENCE_baseline.md).

> **Decided 2026-09-04 — do not re-open.** Free-form drag-and-drop
> arrangement and per-user layout persistence are **removed**. Compact is
> **a small window shape for the desktop app** carrying a reduced
> information set. See the README decision log.

---

## 1. Research question

**How do mature developer-tool dashboards separate a "monitor" surface
from an "explore" surface, and what did they do about user-arrangeable
panels?**

Secondary: how do they express density, how do they name overlapping
concepts, and what earns a place on the default view?

## 2. Why it matters

SourcePrep's dashboard currently has no monitor/explore distinction —
29 panels of both kinds are interleaved on one scrolling canvas
(§1, §2 of the evidence pack). Phase 150 will introduce that split, and
the Compact variant *is* the monitor surface. We should not invent this
from first principles when a decade of prior art exists.

**Note the scope change.** SourcePrep has *already decided* to remove
free-form arrangement (README decision log, 2026-09-04). So the
arrangeable-canvas question is no longer ours to settle — but it remains
worth researching for a different reason: **what did products that
removed arrangement replace it with, and what did they have to give
their power users instead?** That is directly actionable for us.

The working hypothesis is that arrangeable canvases survive where *the
vendor does not know the user's data model* (Grafana, Datadog, Retool —
arbitrary metrics) and are abandoned where *the vendor does* (Linear,
Sentry, Vercel). SourcePrep is in the second category. Try to falsify
it; if it holds, it tells us which products' *replacements* are worth
copying.

## 3. What is already known

- We have 29 panels, 10 visible by default, 3 of those collapsed stubs.
- Panel arrangement is `react-grid-layout` free-form drag/drop/resize,
  persisted per user to localStorage + backend.
- Naming collides: four `Knowledge *`, three graph panels.
- Compact has been defined as a *reduced information set*, not a density
  toggle (see README decision log).

## 4. Lines of inquiry

### 4.1 Primary teardown set

Prioritise these. For each, capture the default view, the navigation
model, and whether panels can be rearranged.

| Product | Why it's relevant |
|---|---|
| **Sourcegraph** | Closest direct competitor — code intelligence over a repo graph. How do they present "what we know about your code"? |
| **Linear** | The reference for opinionated, non-configurable IA in a dev tool. Study what they refused to make configurable. |
| **Sentry** | Monitor→explore→resolve flow; has both a fixed issue stream and configurable dashboards. Why both? |
| **Grafana** | The maximal arrangeable-canvas case. What does it cost them in onboarding? |
| **Datadog** | Arrangeable, but with strong opinionated defaults on top. Look at how defaults and customisation coexist. |
| **Vercel** | Deployment monitoring — the "is it fresh / is it building / did it break" question, which is exactly our Compact view. |
| **PostHog** | Recently reworked its IA away from a panel soup. Look for public write-ups. |
| **Honeycomb** | Explicitly designed around "asking questions of your data" — relevant to our explore surface. |

### 4.2 Compact / ambient surfaces

Our Compact variant may later seed a VS Code webview or menubar app.
Study products that ship a genuinely reduced surface, not a shrunken one:

- **Raycast** — extreme information density in a small fixed window.
- **VS Code's own sidebars** (Source Control, Testing, Extensions) — how
  much state fits in ~320px, and what gets cut.
- **GitHub Actions' run view** vs the repo Actions tab — same data,
  two densities, two purposes.
- **Netlify / CircleCI build status** widgets.
- **macOS menubar monitors** (iStat, Stats) — status-at-a-glance idioms.

### 4.3 Specific questions to answer

1. **The arrangeable-canvas question.** For each product: fixed,
   arrangeable, or hybrid? If hybrid, what is fixed and what is not?
   Look for public design rationale (changelogs, engineering blogs,
   conference talks) explaining *why*. Actively look for evidence
   against our hypothesis in §2. **Where a product removed
   arrangement, find what it offered instead** — saved views, filters,
   pinning, per-route defaults, a separate "custom dashboard" product.
   That substitution list is the most useful thing R1 can produce.
2. **Default view composition.** How many distinct "things" are on the
   default view? Count them the way we counted our 10. Is there a
   defensible upper bound in practice?
3. **Monitor vs explore.** Is the split expressed as routes, tabs,
   modes, or separate products? Which is most common, and does it
   correlate with anything?
4. **Density.** Does the product offer a density control? Is it
   density-only (spacing/type) or does it also change *what* is shown?
   This matters: we have decided Compact changes what is shown, and we
   need to know whether a *separate* density axis is also warranted.
5. **Naming.** How do they disambiguate closely-related concepts? We
   have four `Knowledge *` panels. Look for products that solved a
   similar collision, and how (prefixes, grouping, renaming to the
   question answered, iconography).
6. **Empty and cold states.** What does the default view show on day
   one, before there is data? Our cold start was never observed
   (evidence §8).
7. **Progressive disclosure.** How do they get from a summary tile to
   full detail — expand in place, drawer, route, modal? We currently
   use a details overlay for only 7 of 29 panels.

### 4.4 Method notes

- Prefer **primary sources**: the products' own docs, changelogs,
  engineering blogs, design-system sites, and public redesign
  post-mortems. These often state the rationale directly.
- Screenshots and public product tours are acceptable evidence; say so
  and date them. Products change.
- Where you cannot verify a claim, mark it explicitly as inference.
- Note the product's **tier/maturity and audience size** alongside each
  finding. A pattern that works for Grafana's enterprise operators may
  not transfer to a local-first single-developer tool.

## 5. Deliverable

`R1_FINDINGS_competitive-patterns.md`, structured as:

1. **Summary table** — one row per product: default-view item count,
   monitor/explore split mechanism, arrangeable (Y/N/hybrid), density
   control (Y/N, and which axis), source + date.
2. **The arrangeable-canvas verdict** — what the evidence says about
   our hypothesis in §2, including anything that contradicts it, **plus
   the substitution list**: what products gave users in place of
   arrangement.
3. **Patterns worth stealing** — each with the product it came from, why
   it fits SourcePrep, and what it would cost us.
4. **Patterns to avoid** — with the failure mode observed.
5. **Naming precedents** — concrete renaming ideas for our four
   `Knowledge *` and three graph panels.
6. **Open questions** — what you could not determine and why.

Keep observation and recommendation in **separate sections**. `D1` must
be able to reject a recommendation while keeping the evidence.

## 6. Out of scope

- Visual/brand aesthetics: colour palettes, typography choice,
  illustration style. We are studying structure, not skin.
- Pricing, packaging, or go-to-market comparisons.
- Any recommendation about SourcePrep's own layout — that is `D1`'s job.
  Give it patterns and evidence, not a design.

## 7. Quality bar

A good R1 lets `D1` write "we are doing X, which is what Linear and
Vercel do, and explicitly not what Grafana does, because ___" and cite a
source. A weak R1 is a list of screenshots with adjectives.
