# HANDOFF — Magnetic Anomaly Redesign & Safari Performance Review

**Date:** 2026-12-15  
**Updated:** 2026-12-15, after the redesign was merged into `main`, its worktree removed, and the site deployed.  
**Scope:** End-to-end review checkpoint for the Magnetic Anomaly portfolio layout redesign, copy overhaul, Safari scroll performance bisection, and merge/deploy coordination.

---

## 1. Quick Orientation

- **Workspace:** `/Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly` on `main`. Everything in this document is on `main`.
- **Redesign Branch:** `feat/portfolio-layout-redesign` was merged into `main` on 2026-12-15 (merge commit `6e43cdd1`). The branch and its worktree have been removed.
- **Deployed:** `main` at `6e43cdd1` went live on `https://magneticanomaly.llc` on 2026-12-15. `main` has not been pushed.
- **Deployment & Git Rules:**
  - Manual `npm run build` + FTP upload of `dist/` (no auto-deploy).
  - Do **not** push `main` without Eric's explicit sign-off.
  - Never add `Co-Authored-By` trailers or bot attribution to commit messages.
- **Restart the Dev Server for Review (`http://localhost:5176/`):**
  ```bash
  cd /Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly && npm run dev -- --port 5176 --strictPort
  ```

---

## 2. Completed & Committed Work, Now on `main`

Thirteen commits from the redesign branch and two made directly on `main`, joined by merge commit `6e43cdd1` (chronological):

| Commit | Date | Summary |
| :--- | :--- | :--- |
| `0af31e1f` | 2026-11-19 | `feat(portfolio): unbox Payloads layout and scale device mockups across desktop and mobile` |
| `f6cd573f` | 2026-11-20 | `fix(portfolio): swap projects in place on one centred stage` |
| `b2d7a02a` | 2026-11-20 | `fix(portfolio): put the platform tag under the project name` |
| `0f9a1868` | 2026-11-20 | `fix(portfolio): give the label room and centre the project on tall phones` |
| `9752e038` | 2026-11-20 | `fix(portfolio): lift the stacked project and unbox the phone link icon` |
| `925b3261` | 2026-11-20 | `copy(portfolio): rewrite the project panels in plain, checked language` |
| `788e16f7` | 2026-11-27 | `copy(hero): the black bar reads "So far, mostly apps."` |
| `fd13c1b7` | 2026-12-08 | `chore(perf): add dev-only ?perf= bisection flags and live FPS HUD` |
| `25b814e1` | 2026-12-08 | `docs(portfolio): add layout worktree postmortem and copy options handoffs` |
| `828f3a14` | 2026-12-15 | `copy(portfolio): Applivation drops the Safari extension; SourcePrep tag adds Linux` |
| `6933cfbd` | 2026-12-15 | `copy(contact,footer): shorter contact line; comma in the footer address` (made on `main`) |
| `3d9d64c5` | 2026-12-15 | `copy(manifesto): Seneca quote with a place-and-date citation` |
| `f7a69091` | 2026-12-15 | `copy(nav): the Saturn stop is labelled "Interlude"` |
| `62291be7` | 2026-12-15 | `fix(nav): a pinned stop marks the nav and camera only while scroll is inside it` |
| `22b39da9` | 2026-12-15 | The same nav fix, made on `main` |
| `6e43cdd1` | 2026-12-15 | `merge(portfolio-layout-redesign): unboxed portfolio, Interlude stop, checked copy` |

### Beyond the Commit Subjects

- **Stage:** [`src/portfolio/Payloads.jsx`](file:///Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly/src/portfolio/Payloads.jsx) and [`src/portfolio/Panel.jsx`](file:///Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly/src/portfolio/Panel.jsx). All projects share one two-cell grid, so the icon, name, and device slot stay anchored while projects swap. A static feathered scrim sits behind the copy: a full-width vertical band on stacked mobile, a crossed linear-mask pool on split desktop.
- **Device sizing:** [`src/portfolio/mockups/sizing.js`](file:///Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly/src/portfolio/mockups/sizing.js) holds the container-query (`cqw`/`cqh`) sizing, with a height-adaptive `SLOT_BASIS` per mockup variant and `hd` / `short` / `split` variants in `tailwind.config.js`.
- **Project swap:** In [`src/App.jsx`](file:///Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly/src/App.jsx), a staggered `autoAlpha` fade with a subtle sideways drift replaced the `105vw` horizontal swipe, which bled across `ScrollHUD`. Hybrid mockups cross-fade their two devices (`mockupReveal`).
- **Mobile:** The `// Portfolio` label docks under the wordmark, the external-link button is a bare `20px` icon inside a `44px` tap target, and tall phones centre the stack with a shrink-first bottom spacer.
- **Panel copy:** [`src/portfolio/panels-data.js`](file:///Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly/src/portfolio/panels-data.js) has one blurb per live project (none sets `blurbCompact` any more), and every panel button reads `Visit Website`.
- **What the panel copy was checked against:** `app-content/` notes (last changed March–July 2026), the Halbert README, and sourceprep.io, not each product's live site. A check against the live sites on 2026-12-15 found:
  - **Halbert:** the copy matches its own site. The "fully offline" bullet was not re-checked against the README.
  - **SourcePrep:** the blurb and bullets match sourceprep.io. The tag now reads `[ Mac • Win • Linux ]` (`828f3a14`), while the pricing page says "macOS & Windows (Linux planned)".
  - **Applivation:** the Safari-extension claim did not match applivation.app (fixed in `828f3a14`).
  - **HomeColab:** the panel's daily agent summary, `@realtor` tag, alignment score, boards, and pasting from Zillow/Redfin/Realtor.com are not mentioned on homecolab.app or its App Store listing. Unconfirmed.
  - **DebateHaus:** debate.haus returned 403 Forbidden, so the panel could not be checked.
- **Saturn stop:** Reads `"There is no easy way from the earth to the stars."` over the bar `Seneca • Rome, circa 54 AD`. Its nav label is `Interlude`; its ids are still `manifesto`.
- **Contact and footer:** The contact line reads `"Questions or collaborations."` and the footer reads `"Made in Brooklyn, NY, Earth"`.
- **Nav fix:** `inPin` in `src/App.jsx`. Before it, a long jump in one frame could leave `Contact` marked while Saturn was on screen.

---

## 3. Open Issue #1 — Safari Scroll Performance

- **Observed Behavior:** Rendering is smooth in Chrome, and appears smooth when idle in Safari, but drops to roughly **5–10 FPS while scrolling** in Safari on a Mac Studio (M1 Ultra). The old WebGL black-screen flicker is **not** present (the `edba6dbd` `saturate()` fix in `PlanetMaterial.jsx` is intact).
- **Confirmed Scope:** Reproduces identically across:
  1. the redesign branch before it was merged,
  2. `main` before the merge, and
  3. Live production `https://magneticanomaly.llc`.
  Therefore, this is **not** a regression introduced by the portfolio layout redesign.
- **What Has Been Ruled Out:**
  - Restricting `ScrollSmoother` to touch devices (reverting desktop back to pre-Sep-21 `ScrollTrigger.normalizeScroll(true)`) was tested and did **not** resolve the Safari sluggishness (that experiment was reverted).
  - `?ns=off` breaks parallax scrolling — `normalizeScroll` is **required** (do not disable it).
- **Not Yet Ruled Out:**
  - **`backdrop-blur`:** It was **not** turned back on, and the redesign removed `.glass-panel` blur from all 5 portfolio panels. It is still on the Hero bar, the Interlude bar, the Contact card, the five Directory rows, the footer, and the mobile menu overlay. Test with `?perf=noblur`.
  - **`Bloom`:** It was ruled out as the cause of the Sep 21 flicker, not as a cause of slow scrolling. Test with `?perf=nobloom`. `<EffectComposer disableNormalPass>` in `src/App.jsx` still defaults to `multisampling={8}` (`RGBA16F` MSAA) despite `<Canvas gl={{ antialias: false }}>`; test that with `?perf=msaa`.

### Ready-to-Run Safari Bisection Checklist

With the dev server running, open these URLs in Safari. Flags can be comma-combined (e.g., `?perf=msaa,dpr1` or `?perf=noblur,noshadow,nomask`), and a live `fps (worst ms)` readout appears in the bottom-left corner. The flags live in `src/App.jsx` and [`src/portfolio/mockups/halbert/VoiceModePlate.jsx`](file:///Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly/src/portfolio/mockups/halbert/VoiceModePlate.jsx), gated on `import.meta.env.DEV` (dead-code-eliminated in production builds).

- **Step 1 — Baseline & Big Split (Run First):**
  - `http://localhost:5176/?perf=baseline` (FPS HUD active, nothing disabled)
  - `http://localhost:5176/?perf=nocanvas` (WebGL `<Canvas>` removed; DOM + GSAP scroll only)
  - `http://localhost:5176/?perf=nodom` (`#content-layer` hidden; WebGL + camera scroll only)
- **Step 2 — WebGL Single-Feature Switches:**
  - `http://localhost:5176/?perf=msaa` (`multisampling={0}` on `EffectComposer`)
  - `http://localhost:5176/?perf=dpr1` (`dpr={1}` instead of `[1, 1.5]`)
  - `http://localhost:5176/?perf=nobloom` (`EffectComposer` + `Bloom` off)
  - `http://localhost:5176/?perf=noparticles` (magnetic particle systems off)
  - `http://localhost:5176/?perf=noasteroids` (`AsteroidField` off: one instanced mesh of 1,500 instances, with all 1,500 matrices rewritten every frame)
  - `http://localhost:5176/?perf=noplanets` (plain `meshStandardMaterial` instead of `PlanetMaterial`)
- **Step 3 — DOM / CSS Compositor Single-Feature Switches:**
  - `http://localhost:5176/?perf=noblur` (`backdrop-filter: none !important`)
  - `http://localhost:5176/?perf=noshadow` (`box-shadow`, `text-shadow`, and `filter` off)
  - `http://localhost:5176/?perf=nomask` (`mask-image` and `clip-path` off)
  - `http://localhost:5176/?perf=novoice` (Halbert 60fps SVG `VoiceModeLoop` rAF off)

---

## 4. Open Issue #2 — Mobile Review & Optional Small-Screen Polish

- **Current State:** Mobile **is already updated** on `main`; section 2 has the details. (The older cards seen during comparison were on `main` before the merge.)
- **Optional Small-Phone Tweaks (Pending Eric's Review of `http://localhost:5176/` on Mobile):**
  If compact phones (e.g., `375×667`, `390×844`) still need more vertical/horizontal room for device animations:
  1. Tighten outer horizontal padding (`px-6` → `px-4` in `Payloads.jsx`) to give device frames `+16px` width.
  2. Trim top padding (`pt-[6.375rem]`) and the `48px` bottom spacer (`max-md:after:basis-[48px]` in `Panel.jsx`) on short phone heights.
  3. Tighten vertical margins between header, tagline, blurb, and bullets so more height goes to `.panel-device-N`.

---

## 5. Merge & Deploy Record, Open Items

- **Merged 2026-12-15 in `6e43cdd1`.** `main` keeps its own `CommLink` / `DirectoryFooter` / `stops.js` final-screen updates from `daefcd7e` alongside the redesign.
- **Two conflicts, both small:**
  - `src/App.jsx`, the nav-click `sync` block: kept `main`'s side, which adds the Directory case (`st-footer-reveal`).
  - `HANDOFF_copy_suites_and_recommendations.md`, added on both sides and one space apart: kept `main`'s copy.
  - `src/stops.js` merged cleanly.
- **Checked on the merged files in headless Chromium:** nav clicks and direct jumps land on the right marker and camera (1440×900), the five directory apps and the footer fit one screen (1440×900 and 390×844), and a production build succeeds. Safari was not checked.
- **Deployed 2026-12-15.** `.mockup-parity-check.py` passed at all six phone widths, `npm run build` succeeded, and `dist/` was uploaded by FTP. All 33 uploaded files match the build byte for byte (`robots.txt` is served with Cloudflare's block in front of it; its own content is intact), and the live site passes the same headless checks as the build (1440×900 and 390×844): every nav stop and project panel, no failed request, no console error. The previous build's `assets/` files are no longer on the server, so a rollback means rebuilding an older commit.

### Still Open After the Deploy

1. Run the section 3 bisection in Safari and implement the root-cause fix for the scroll FPS drop.
2. Decide whether to keep (DEV-gated) or remove the `?perf=` bisection flags, which are now on `main`. They are absent from the production bundle.
3. Review mobile layout on a phone and apply any section 4 spacing tweaks if desired.
4. Create the `questions@magneticanomaly.llc` mailbox. The Contact card's Email button is a `mailto:` to it and is the site's only contact path (the contact form is parked). Tracked in `docs/email-strategy/MASTER_EMAIL_AUDIT.md`.
5. Confirm the HomeColab and DebateHaus panel copy against the live products (section 2).
6. Decide on Cloudflare's managed `robots.txt` block. It is served ahead of the site's own file and disallows AI training crawlers (GPTBot, ClaudeBot, Google-Extended and others), while the site's file says all crawlers are welcome.
7. `.mockup-parity-check.py` and `vite.config.js` both use port 5175, which another local project currently holds. The dev server runs on 5176 through `--port`, so the check needs its `URL` changed to match before it is run.
