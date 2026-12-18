# Canonical Site Header Nav Order

> Last updated: 2026-12-18

The four public Next.js sites (`marketing`, `docs`, `payments`, `support`) must
present **the exact same primary nav items in the exact same order** so that
users moving between pages and subdomains never experience shifting slots or
disappearing links.

## Header anatomy (left → right)

```
[Logo] SourcePrep [Subsite]   ·   Docs · Pricing · FAQ   ·   [Search docs... (Docs only)]   ·   [Get Started]
```

1. **Brand lockup (`[Logo] SourcePrep`):** Always links to `sourceprep.io` (`homeUrl`), matching the footer brand lockup.
2. **Sub-site wordmark (`Docs`, `Payments`, `Support`):** Rendered on sub-sites directly beside `SourcePrep` in the exact same branded monospace display typography (`SourcePrep Docs`, `SourcePrep Payments`, `SourcePrep Support`) and links to that sub-site's root (`/`). Omitted on `sourceprep.io`.
3. **Primary nav links (`Docs · Pricing · FAQ`):** Never omit the current site or page. Instead, keep all three items in fixed positions on every site and highlight the active item (`active: true` with `aria-current="page"` on exact route matches or `aria-current="true"` across nested `docs.sourceprep.io/*` pages, styled with both color and a non-color active indicator).
4. **Docs search (`Search docs...` — `docs.sourceprep.io` only):** Rendered exclusively on `docs.sourceprep.io` pages (in the desktop header and at the top of `MobileDocsDrawer`), submitting to `/search?q=…`. Omitted on `marketing`, `payments`, and `support`.
5. **Primary CTA (`Get Started` → `/download`):** Replaces the former duplicate `Download` nav link + `Get Started` button pair. Displayed on `marketing`, `docs`, and `support` (including inside the mobile Docs drawer); intentionally omitted on `payments` so checkout and license-recovery flows have no competing CTA. Carries `aria-current="page"` when viewing `/download`.

## Per-site result

| Site | Brand lockup | Primary nav (constant order) | Active item | Docs search | Right CTA |
|---|---|---|---|---|---|
| `sourceprep.io` | `SourcePrep` (`→ /`) | `Docs · Pricing · FAQ` | `Pricing` on `/pricing`, `FAQ` on `/faq` | *omitted* | `Get Started` (`→ /download`, active on `/download`) |
| `docs.sourceprep.io` | `SourcePrep` (`→ sourceprep.io`) `Docs` (`→ /`) | `Docs · Pricing · FAQ` | `Docs` (all routes) | `Search docs...` | `Get Started` (`→ sourceprep.io/download`) |
| `payments.sourceprep.io` | `SourcePrep` (`→ sourceprep.io`) `Payments` (`→ /`) | `Docs · Pricing · FAQ` | *none* | *omitted* | *omitted during checkout / recovery* |
| `support.sourceprep.io` | `SourcePrep` (`→ sourceprep.io`) `Support` (`→ /`) | `Docs · Pricing · FAQ` | *none* | *omitted* | `Get Started` (`→ sourceprep.io/download`) |

## Mobile & tablet parity on `docs.sourceprep.io`

- Every page on `docs.sourceprep.io` — **including full-width `/how-it-works/*` concept pages** — uses `DocsLayout` (`fullWidth` on `/how-it-works/*`) with `mobileBreakpoint="lg"` (`1024px`) and `MobileDocsDrawer`.
- Below `1024px`, tapping the hamburger always opens the full ~30-page documentation tree with sticky search at the top and a sticky bottom strip containing cross-site links (`Home`, `Docs`, `Pricing`, `FAQ`) plus the `Get Started` CTA.

## What goes in the header vs the footer

**Header — primary cross-site nav.** Items the user is likely to want from
anywhere on the property: identity (`SourcePrep` + optional sub-site crumb),
docs (`Docs`), money (`Pricing`), help (`FAQ`), and software (`Get Started` → `/download`), plus documentation search exclusively on `docs.sourceprep.io`. Keep this list short, de-duplicated, and position-stable.

**Footer — everything else.** Unified across all four sites via
`buildFooterSections()` in `@prep/ui`:
- Product: Download, Pricing, Changelog, Documentation
- Company: FAQ, Research, Support, Privacy Policy, Terms of Service

**Storybook (`storybook.sourceprep.io`)** does not use the SourcePrep site
header at all — it ships with the standard Storybook chrome and is consumed
mostly by developers who arrive via direct link. If we ever want a "back to
docs" rail on Storybook, do it via Storybook's own toolbar / navbar
configuration, not by injecting our `SiteHeader`.

## Why this order

- **`SourcePrep` brand lockup = Home** — front door and identity, always leftmost, always returning to `sourceprep.io` without needing a separate `Home` link that appears and disappears across subdomains. Sub-site crumbs (`/ Docs`, `/ Support`, `/ Payments`) anchor sub-site roots cleanly.
- **`Docs` first in primary nav** — the most-used destination for existing users and evaluators, and a reliable one-click return to the Docs index from deep or full-width Docs pages.
- **`Pricing` before `Get Started`** — sales funnel order: see what is free/open-source vs. paid convenience, then install via the right-hand `Get Started` CTA.
- **`FAQ` last in text links** — overflow / catch-all answers before reaching footer Support.
- **`Get Started` as the single `/download` control** — eliminates the former redundancy where `Download` and `Get Started` sat side-by-side pointing to the exact same `/download` URL.
- **`Support` intentionally stays in the footer** — reachable from every page's footer without front-loading support in the primary bar.

## When to change this list

Editing this list is a deliberate choice that affects every site. To modify it:

1. Update this document **first** with the new order and rationale.
2. Update `buildSiteHeaderConfig()` in `packages/ui/src/components/site/SiteHeader.tsx` (the single code source of truth consumed by all four `ClientLayout.tsx` files).
3. Rebuild `@prep/ui`, run unit tests, and verify all four sites build cleanly (`npm run build` per app).
4. Note the change in the closest available phase / changelog file or commit record.

Specifically — do **not** hand-override `links` in one site's `ClientLayout.tsx` in isolation. Drift between sites is a UX bug.

## Implementation pointers

- Shared header configuration lives in `buildSiteHeaderConfig()` in `@prep/ui` (`packages/ui/src/components/site/SiteHeader.tsx`), mirroring `buildFooterSections()` in `SiteFooter.tsx`.
- Each site's `src/app/ClientLayout.tsx` calls `buildSiteHeaderConfig({ site, pathname, urls, logoSrc })` with environment-aware URLs (`HOME_URL`, `DOCS_URL`) so dev mode hits localhost dev servers and prod hits the real subdomains.
- `SiteHeader`, `SiteFooter`, `DocsLayout`, and `MobileDocsDrawer` live in `@prep/ui` (`packages/ui/src/components/site/` and `packages/ui/src/components/docs/`).
