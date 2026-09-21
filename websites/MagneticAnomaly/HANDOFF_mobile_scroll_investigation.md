# HANDOFF — Mobile scroll momentum/freeze investigation (MagneticAnomaly)

> **Read this first.** The mobile (iOS touch) scroll experience on the
> MagneticAnomaly site is currently broken in hard-to-pin-down ways, and an
> overnight of investigation has both exonerated several suspects and
> produced hard evidence about the remaining mechanism. This document exists
> so the next agent starts from evidence, not from scratch. The site is at
> `/Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly` (Vite + React +
> GSAP ScrollTrigger + react-three-fiber; deploys by **manual FTP of
> `dist/`**; do NOT push main without Eric's go-ahead).

---

## 0. TL;DR — where this stands

- Desktop scroll experience is **good and should be preserved as-is**
  (Eric: "on desktop the scroll is beautiful"). All desktop behavior verified
  headlessly this session.
- On iOS (real device, Safari — tested via LAN dev server), any of the
  normalizeScroll configurations tried so far is some flavor of wrong:
  - `normalizeScroll(true)` (multi-month baseline): touch scrolling loses
    flick momentum — drag travels only its drag distance, dead-stops on release.
  - `normalizeScroll(false)`: momentum native but page **hard-freezes**
    (scroll refuses to move until refresh) — the classic GSAP fixed-pin iOS
    bug this flag exists to suppress.
  - `normalizeScroll({momentum: fn})` tuned curves: Eric's latest =
    "completely bonkers" — momentum unreliable, swipes sometimes cross 2
    sections, sometimes 6 swipes for one portfolio panel.
  - `normalizeScroll(false)` + **transform pinning** (`pinType: transform`):
    momentum starts then mid-coast the visuals stall (iOS fires scroll events
    but the main thread can't repaint the transformed pins in sync) —
    the freeze class showing up from the compositor side.
- **The two config axes are now dev-gated** for instant on-device A/B; see §5.
- Everything I verified and rejected is in §6 so nobody re-treads.
- **LATE-BREAKING: there are probably TWO separate bugs** — a production
  baseline (GSAP-normalized momentum feels dead on iOS) and a dev-only
  Observer-duplication artifact from today's HMR churn that corrupted our
  on-device A/B results. Read §5.5 before trusting any negative measurement
  against any config made on a long-lived tab.

## 1. Symptom reports (chronological, from Eric's phone)

1. "On mobile you need to scroll ~2× as much; HTML scroll has no velocity —
   as soon as you let go it abruptly stops." (while normalizeScroll was true)
2. After normalizeScroll was disabled on touch: "sometime the scroll just
   stops working completely, and the page needs to be refreshed."
3. After velocity-tuned momentum callback: "momentum scrolling on iOS is
   completely gone now for the HTML."
4. Same build, later: "it's like we have momentum scrolling for the
   portfolio section now but it's gone from the rest of the site" (note:
   payloads pin = 15000px runway; everywhere else the glide is invisible or
   absent).
5. Latest (?ns=off&pin=transform): "unpredictable, it starts with momentum
   scrolling then it suddenly stops."
6. "Sometimes a scroll moves past 2 sections, sometimes it takes 6 scrolls
   to pass one portfolio section."

Reads like: synthetic momentum (GSAP tween glide) has unpredictable distance
relative to gesture, so crossing the heavily-pinned document is erratic.

## 2. The relevant machinery (verified against GSAP 3.14 source)

### Files
- `src/App.jsx` — top of file: `ScrollTrigger.config({ ignoreMobileResize: true })`,
  then the `ns`/`pin` dev gates and the `normalizeScroll(...)` call. All four
  pinned triggers (#hero, #payloads, #manifesto, #commlink) now carry
  `...(PIN_TYPE ? { pinType: PIN_TYPE } : {})` — property-presence matters,
  see §6 pitfall P1.
- Custom nav flights (`flyCameraAndSnap` in App.jsx) drive
  `window.scrollTo({behavior:'instant'})` plus camera GSAP tweens with an
  `isNavigatingRef` lock gating all ScrollTrigger camera onUpdate writes.
- Mobile menu (`src/ScrollHUD.jsx` MobileNav) scroll-locks html+body overflow
  while open (hardened this session — both set and restored).

### GSAP internals (from `node_modules/gsap/Observer.js` + `dist/ScrollTrigger.js`)

- **`self.velocityY` is px/second.** The Observer velocity tracker computes
  `(v1 + vOld) / Δt * 1000` (useDelta mode sums deltas). Held-still releases
  decay to 0 in ~500ms (`dropToZeroTime`) — matches native dead-stop.
- **normalizeScroll momentum formula (line ~3122):**
  `endScroll = currentScroll + dur * 0.05 * velocityY / 0.227`, i.e. glide
  distance = `dur × 0.22 × velocity` (px). `dur` comes from the `momentum`
  option: a function receives `self` and returns seconds; non-function default
  is a fixed **2.8s** — so glide distance scales with velocity naturally.
- **pinType coupling (line ~1630):** `"pinType" in vars ? vars.pinType :
  _getProxyProp(scroller, "pinType") || isViewport && "fixed"` — under
  normalizeScroll the proxy flips pins to `transform` on touch automatically;
  normalize OFF keeps `fixed` on touch (the freeze class). This explains why
  normalize-off + fixed pins freezes on iOS, and why normalize-on already had
  transform pins silently.
- **`_fixIOSBug` path**: iOS-specific offset juggling in the normalizer
  (content transform + scroll offset bookkeeping) — likely interacts badly
  with any page whose content is heavily transformed/pinned.

### The perception asymmetry Eric reported ("momentum only in Portfolio")

Glide distance ∝ velocity with duration ~2.2–3.2s. In the 15,000px payloads
pin a flick visibly glides; in 1,500px pins + ~1,000px gaps, the same
physics covers less of a "feature" (and pin boundaries interrupt it
visually). So tuned-synthetic momentum reads "present in portfolio, absent
elsewhere" even when running everywhere. That's a tuning artifact, not a
regional bug.

## 3. Current shipped state (main, local; nothing pushed)

`normalizeScroll` is ON with a tuned momentum callback (App.jsx top):

```js
ScrollTrigger.normalizeScroll({
  momentum: (self) => {
    const v = Math.abs(self.velocityY);
    if (v < 50) return 0;                 // held release = native dead stop
    return Math.min(3.2, 2.2 + v / 2500); // 2.2s slow glide → 3.2s hard flick
  },
});
```

Eric rates this "bonkers" too. Do NOT assume this is a keeper.

**Recommended safe baseline if Eric needs a shippable mobile state tonight:**
`ScrollTrigger.normalizeScroll(true)` (plain, the multi-month baseline) —
imperfect momentum feel but no freeze. One-line change at the `else` branch.

## 4. Dev gates for on-device A/B (USE THESE FIRST)

Already in the tree (dev-only, dead code in prod builds):

| URL param | Effect |
|---|---|
| *(none)* | tuned-momentum normalize ON (current default) |
| `?ns=plain` | `normalizeScroll(true)` — GSAP default 2.8s momentum |
| `?ns=off` | normalize OFF (fixed pins on touch — the freeze-prone state) |
| `?pin=transform` | forces `pinType:'transform'` on all 4 pinned triggers |
| `?ns=off&pin=transform` | native momentum + transform pins (Stalls mid-coast per Eric) |

Dev server with LAN exposure was running as:
`cd websites/MagneticAnomaly && npm run dev -- --host` → phone hits
`http://192.168.86.22:5175/` (Mac Studio's LAN IP at the time).

**HMR note:** any edit to `src/App.jsx` triggers a full page reload (the
file exports non-component `globalCamera`; react fast-refresh refuses the
boundary). That's fine for A/B (fresh state per edit) but confuses
measurement if you don't expect it.

## 5. What was tried, measured, exonerated

### 5.5 LATE-BREAKING — Eric's observation: "it's almost like there are two separate competing scrolls"

He is almost certainly right, and it splits the whole problem in two:

**Bug class A — production baseline (iOS Safari, normalized):** flick
momentum reads as dead/missing. This was his ORIGINAL complaint and predates
all of today's churn (first reported against the *deployed* site).

**Bug class B — dev-tab Observer stacking:** the phone tab he tested on all
day was hot-reloaded dozens of times. Each HMR of the GSAP-touching modules
(and each dependency re-optimization by Vite — the dev server re-optimized
deps at session start) can attach a SECOND `normalizeScroll` Observer whose
touch listeners never detach from the first. Two scroll writers racing per
gesture explains EXACTLY his latest: "a scroll moves past 2 sections
sometimes, 6 scrolls other times" (double-driven vs fighting) and "stops
working until refresh" (the refresh collapses the stack). Class B cannot
occur in production (no HMR) — but it CORRUPTED today's A/B measurements.

**10-second discriminator on the device:** fully close the tab in Safari's
tab switcher (not just reload — kill it), open a fresh tab to
`http://<mac-ip>:5175/?debug=1` — this surfaces the scroll forensics HUD
(bottom-left): `y:` window.scrollY, `vis:` viewport position of the
unpinned `#gap-to-footer`, `sync:` (= Δvisual/Δscroll, healthy ≈ 1.00),
`evt/s` native scroll rate, `norm:[N]` live normalize-scroll controllers.

**Investigation results for class B (2026-09-21, headless):**
- Fresh page census: exactly 1 normalizer, one listener set. ✓ clean.
- HMR churn probe (ScrollHUD fast-refresh cycle, same as today's repeated
  edits): `norm` stayed `[1]` before and after. App.jsx edits full-reload
  anyway (App exports globalCamera — boundary-incompatible), so no
  duplicate-observer path reproduces. **Observer stacking is exonerated**
  unless further evidence appears.
- An idempotence guard (`nsArmed`) was added around the normalizeScroll
  call anyway in App.jsx.

**If class B is dead, "two competing scrolls" most likely names this:**
scroll position stops the instant the finger lifts whenever GSAP's momentum
tween declines to run, while the payloads/travel sections' `scrub: 1`
smoothing keeps the CARDS and camera easing for ~1s afterward — the page
content visibly glides after the scrollbar stops (or stops while GSAP
still eases). Portfolio is the only section with scrub:1 smoothing, which
is EXACTLY why Eric perceives momentum there and nowhere else. Two motion
sources, not two scroll controllers. Test on the HUD: if `sync` stays ~1.0
during flicks while the feel is still wrong, the real tension is
scrollbar-vs-scrub-tail, and the fix is making scrollbar momentum reliable
(H7 → ScrollSmoother) rather than finding a second controller.

### 5.6 Prior conclusions

1. **normalizeScroll(true→off on coarse pointers)** — restored iOS momentum
   feel but produced full page freezes requiring refresh. Cause understood:
   pins remain `position: fixed` on touch when the normalizer is off
   (pinType proxy only flips under the normalizer).
2. **transform pinning + normalize off** — momentum starts, visuals stall
   mid-glide (compositor/main-thread desync on iOS). Verified config engages
   correctly on desktop headless (transformed pin positions, correct
   progress states) — the failure is iOS-native rendering, not our wiring.
3. **Velocity-tuned momentum** (`Math.min(3, v/1000)`) — my first curve
   divided by the wrong unit scale: v px/s meant slow drags got ~0.05s
   glides = "completely gone" feel. Corrected curve is current default.
4. **Mysterious 675px landing on Origin jumps** — NOT a regression. It's the
   parallel session's deliberate `landingProgress: 0.45` feature (stops land
   mid-pin with the top bar pre-revealed; verified landing == scrub pose for
   Origin and Manifesto). Don't re-investigate this; check `src/stops.js`.
5. **The earlier mobile hamburger/portfolio/nav work** — all verified and
   unrelated to this scroll issue (see git log + HANDOFF_scrollhud_nav_upgrade.md §12).
6. **My scrollTo snaps and camera flights work identically in every
   normalizeScroll mode** (A/B/C identical outcomes) — nav flights are
   orthogonal to this problem.

## 6. Pitfalls hit this session (don't step on them again)

- **P1 — `'pinType' in vars`:** emitting `pinType: undefined` into
  ScrollTrigger.create silently forces transform mode everywhere (the source
  checks property presence). Use the conditional spread.
- **P2 — `scrub: 1` smoothing tail:** after instant scrollTo snaps, the
  smoothed playhead lags ~1s; reads of scrub-smoothed tween targets at
  land time are stale by design. Panel hops hard-sync the playhead
  (`st.getTween().totalProgress(1)` + `st.animation.progress(p)`, deferred
  one tick past the scroll event so the tween exists). Do NOT kill the scrub
  tween — killing the reused scrubber permanently disables the carousel.
- **P3 — payloadTl duration:** the carousel timeline is load-bearing at
  exactly `N_PANELS*4` units via a ghost tween `payloadTl.set({}, {},
  totalUnits)`. Without it the timeline is 18 units with 5 panels and all
  progress→panel math lands 10% early (mid-swipe frames). Do not remove.
- **P4 — the MCP/Playwright shared Chrome reloads under you.** Other Claude
  sessions and Eric's visible browser share the playwright-mcp Chrome
  profile; page state resets without notice. For measurement runs use a
  dedicated headless playwright-core instance (channel: 'chrome'), never the
  MCP browser.

## 7. Ranked hypotheses / next moves for the next agent

### H1 — ScrollSmoother, the canonical GSAP answer (STRONGEST CANDIDATE)
Since GSAP 3.13 (2025) all Club plugins are free — `ScrollSmoother` is the
purpose-built tool for inertia-smooth scroll pages and explicitly solves
mobile momentum + pinning (it renders the whole page in a smooth wrapper and
owns touch). normalizeScroll is documented as the lightweight subset for
pages that don't need a Smoother.

Plan: wrap `#content-layer` (and the fixed canvas untouched outside it) in
`<div id="smooth-wrapper"><div id="smooth-content">…</div></div>`, and

```js
gsap.registerPlugin(ScrollTrigger, ScrollSmoother);
const smoother = ScrollSmoother.create({
  wrapper: '#smooth-wrapper',
  content: '#smooth-content',
  smoothTouch: 0.1,   // touch devices get real inertia
  normalizeScroll: true, // Smoother absorbs this too
  effects: false,
});
```

Then REMOVE the standalone normalizeScroll call (Smoother's normalizeScroll
option covers it), and in `flyCameraAndSnap` replace
`window.scrollTo({top, behavior:'instant'})` with
`smoother.scrollTop(y, true)`. Access the smoother via
`ScrollSmoother.get()` inside the nav functions (module is created in a
useGSAP/`useLayoutEffect` before triggers build).

**Watch:** pinned pin-spacers inside smooth content work (Smoother supports
them), but `position: fixed` elements inside the smooth content break —
audit: our pinned sections are pin-transformed, fine; the hamburger/menu and
wordmark are `position: fixed` — keep them OUTSIDE the smooth wrapper.
Also GSAP pinning inside smoother needs no pinType overrides — drop the
dev gate if Smoother ships.

### H2 — Reduce pin density on mobile entirely
If Smoother doesn't land: on coarse-pointer devices, render a simplified
mobile flow (sections stacked, pins disabled, camera driven by a simplified
scroll observer or the point-to-point flights only). The desktop WebGL
choreography is the product's wow; on mobile the pinned pin-spacer towers
are what makes every scroll library fight the browser. This changes UX, get
Eric's sign-off on the tradeoff first.

### H3 — Tune the existing momentum callback by live device iteration
If neither refactor is wanted: the loop is cheap — edit the momentum fn →
HMR reloads his page in ~1s → Eric reports feel. Current known-bad curve is
in §3; levers: duration floor/cap, and a minimum glide distance rather than
duration (recompute: distance = dur × 0.05 × v / 0.227 — for distance-target
d px: dur = d·0.227/(0.05·v)).

### H4 — Instrument velocity on the real device
If the feel is still erratic after H1: the `onRelease` gesture velocity may
be sampled wrong for his gesture cadence. Add a dev HUD (tiny fixed div,
`?debug=1` gated) showing live `velocityY` at release + the momentum dur
chosen, so Eric reads numbers instead of vibes during his test flicks.
Normalize scroll exposes the Observer: `ScrollTrigger.normalizeScroll()` /
`Observer.getById('normalizer')`.

## 8. Adjacent verified state (so nobody double-checks)

- Desktop scroll + flights: verified extensively this session (landing poses,
  sub-dots, panel hops, Directory anchoring) — see HANDOFF_scrollhud_nav_upgrade.md §12.
- Mobile menu, mockup variants, brand assets — done and committed (git log
  on main, nothing pushed yet).
- `packages` of note in the repo: `gsap` 3.x (observer version 3.14.2),
  no ScrollSmoother imported anywhere yet.

## 9. Repo etiquette for this codebase

- Never push `main` without Eric's explicit go-ahead (deploys are manual FTP).
- No `Co-Authored-By` trailers in commits.
- Multiple Claude sessions and Eric himself work these files concurrently —
  **always `git pull`-style check + re-read files before editing**; I had two
  mid-edit file changes from the parallel session this session.
- The dev server holds the shared test browser hostage; for headless
  measurement use your own playwright-core (`channel: 'chrome'` launches the
  local Chrome without the MCP profile lock).
