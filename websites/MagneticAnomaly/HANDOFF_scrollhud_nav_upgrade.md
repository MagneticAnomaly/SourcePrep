# HANDOFF — MagneticAnomaly nav upgrade: ScrollHUD + Point-to-Point 3D Navigation

> **Read this first.** This is a verbose handoff for the next session/instance
> picking up the MagneticAnomaly navigation upgrade. It captures the full
> context: what Eric wants, the reference site (Halbert), every architectural
> decision made, why the current nav system fails at non-sequential jumps, the
> exact 3D coordinates and ScrollTrigger IDs involved, the expandable
> sub-stop UX for the Portfolio section, and a line-by-line implementation
> specification. The short version: **remove the existing Navbar, replace it
> with a Halbert-style right-rail ScrollHUD that dynamically expands to show
> portfolio sub-stops, and implement point-to-point 3D camera navigation that
> flies directly between planets without blasting through intermediate
> scroll-scrubbed content.**

---

## 0. TL;DR — where things stand right now

- Repo: `/Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly`
- MagneticAnomaly deploys by **manual build + FTP** (NOT Netlify) — pushing
  the feature branch is always deploy-safe; do NOT push `main` without Eric's
  go-ahead.
- The page is a single `src/App.jsx` (856 lines) containing all sections,
  all GSAP ScrollTrigger timelines, a WebGL `<Canvas>` with Saturn/Enceladus/
  Ceres/Makemake/Asteroids, and a `CameraRig` component that reads a
  module-level `globalCamera` object every frame.
- The existing `Navbar` component (lines 251–299 in App.jsx) is a fixed
  top-bar with centered "MAGNETIC ANOMALY" text. All nav links inside it are
  **already commented out**. It is purely cosmetic and is being **replaced
  entirely** by this work.
- The reference implementation for the new nav lives at
  `/Volumes/4TB-BAD/Halbert/sites/marketing/src/components/ScrollHUD.jsx` —
  the Halbert marketing site, which was built with personality.computer
  (another sibling site) as its foundation. The ScrollHUD is a right-rail
  vertical dot nav with always-visible active labels and hover-reveal
  inactive labels.
- **No work has been done yet on this feature.** This handoff defines the
  specification. The implementing agent should build it from scratch.

---

## 1. Eric's requirements (in his words, preserved and interpreted)

Eric's throughline across the conversation:

1. "Look at [the Halbert] website and look at the right nav showing the stops
   in the parallax animation — we need to build that here."
2. "Build exactly that site nav here."
3. "I want it to go directly to the next stop (skipping 2 and 3 and traveling
   directly to the [target] location and orientation)."
4. "I believe we are replacing the nav entirely."
5. "The right nav with its set of stopping points expands while on [the
   Portfolio] section to reveal more stopping points (for each portfolio
   stopping point) — these items should also be dynamically created from the
   portfolio list."
6. "It should probably go *back* to the first item because the menu will only
   show the 'Portfolio' as one menu item, but once the user is in the
   portfolio section that right menu nav list is expanded to show all the
   items in the list."

**The unifying requirement:** A single right-rail navigation widget replaces
all existing navigation. It shows the page's major sections as dots. The
Portfolio section's dot dynamically expands to reveal per-panel sub-dots
generated from `panels-data.js`. Clicking any dot flies the 3D camera
directly to the target planet/section without visibly traversing
intermediate scroll content.

---

## 2. Reference implementation: Halbert's ScrollHUD

**File:** `/Volumes/4TB-BAD/Halbert/sites/marketing/src/components/ScrollHUD.jsx`

This is a 37-line component. Its visual and behavioral pattern:

```
Fixed right-6, vertically centered (top-1/2 -translate-y-1/2), z-30.
Hidden below sm: breakpoint.
For each stop in STOPS array:
  <button> with flex row:
    LEFT:  <span> label — stop name, text-[11px] font-bold
           Active:   opacity-100 (always visible)
           Inactive: opacity-0, group-hover:opacity-100
    RIGHT: <span> circular dot — w-2.5 h-2.5 rounded-full border border-current
           Active:   bg-current scale-125 (filled, enlarged)
           Inactive: bg-transparent, group-hover:scale-110
  onClick: onSelectStop(i)
```

It imports `STOPS` from `../lib/storyboard.js` (Halbert's stop definitions).
Its props are `{ currentStop, onSelectStop, scrollProgress }`.

In Halbert, `onSelectStop` maps to `jumpToStop(i)` which calls
`window.scrollTo({ top: ..., behavior: 'smooth' })`. **This is where we
diverge.** In MagneticAnomaly, `onSelectStop` will call
`pointToPointNavigate(i)` which does a decoupled 3D camera flight instead
of a standard scroll.

Halbert also has a `FolioBar.jsx` (top header bar) — we are NOT porting
that. We keep only a minimal wordmark.

---

## 3. The problem: why standard scroll-to fails in MagneticAnomaly

### How the camera works today

`globalCamera` is a module-level object in `App.jsx`:
```js
export const globalCamera = {
  pos: new THREE.Vector3(...),   // where the camera IS
  lookAt: HERO_CENTER.clone()    // where the camera LOOKS
};
```

`CameraRig` (line 217) runs inside `useFrame` (every render frame at 60fps).
It lerps the actual Three.js camera position toward `globalCamera.pos` with
factor `0.03`, and calls `camera.lookAt(globalCamera.lookAt)`.

Seven `ScrollTrigger.create()` instances (in the `useGSAP` block starting at
line 617) update `globalCamera.pos` and `globalCamera.lookAt` on every scroll
frame via their `onUpdate` callbacks:

| # | Trigger ID / DOM target | Type | What it does to camera |
|---|------------------------|------|----------------------|
| 1 | `#hero` | Pin (1500px) | Orbits Enceladus (angle sweep π×0.45 → π×0.6) |
| 2 | `#gap-to-payloads` → `#payloads` | Scrub travel | Flies from Enceladus to Ceres |
| 3 | `#payloads` | Pin (15,000px) | Orbits Ceres 180° (π → 0) while swiping 5 cards |
| 4 | `#gap-to-manifesto` → `#manifesto` | Scrub travel | Flies from Ceres to Saturn high view |
| 5 | `#manifesto` | Pin (1500px) | Orbits Saturn high view (π/2 → 0) |
| 6 | `#gap-to-commlink` → `#commlink` | Scrub travel | Flies from Saturn to Makemake |
| 7 | `#commlink` | Pin (1500px) | Orbits Makemake (0 → -π/2) |

### Why jumping fails

If the user is at Stop 0 (Hero, Enceladus) and clicks Stop 3 (Contact,
Makemake), a naive `window.scrollTo({ behavior: 'smooth' })` must traverse:

- 1,500px of Hero pin (orbiting Enceladus)
- ~150vh of gap-to-payloads spacer (flying to Ceres)
- **15,000px of Payloads pin** (orbiting Ceres + swiping 5 carousel cards)
- ~150vh of gap-to-manifesto spacer (flying to Saturn)
- 1,500px of Manifesto pin (orbiting Saturn)
- ~150vh of gap-to-commlink spacer (flying to Makemake)

That's ~25,000+ pixels of scroll. Even with `behavior: 'smooth'`, the
browser moves through all those pixels in ~2 seconds, causing the camera to
violently whip through two orbits, five card swipes, and three travel gaps.
This is the "blasting past steps 2 and 3" that Eric observed and wants
eliminated.

### The solution: decoupled point-to-point navigation

When the user clicks a stop in the ScrollHUD:

1. **Set `isNavigatingRef.current = true`** — a boolean ref that every
   `onUpdate` callback checks. While true, no ScrollTrigger callback writes
   to `globalCamera`.

2. **Fade out the DOM content layer** — `gsap.to('#content-layer', {
   autoAlpha: 0, duration: 0.25 })`. The user sees only the 3D starfield.

3. **Snap the scroll position instantly** — `window.scrollTo({ top:
   targetTrigger.start, behavior: 'instant' })`. The scrollbar jumps to
   exactly where the target section's pin begins. Because `isNavigatingRef`
   is `true`, no camera callbacks fire. The DOM is hidden, so no visual
   glitch.

4. **Fly the 3D camera directly** — `gsap.to(globalCamera.pos, { x, y, z,
   duration: 1.3, ease: 'power2.inOut' })` and same for `globalCamera.lookAt`.
   The camera flies in a straight line through 3D space from wherever it is
   to the target planet. The user sees the starfield and asteroids whoosh
   past. No intermediate planets are visited.

5. **On complete: release the lock** — `isNavigatingRef.current = false`,
   update `activeStop` state, fade the content layer back in. Normal scroll
   scrubbing resumes seamlessly.

---

## 4. Canonical stop definitions and 3D coordinates

These are the exact resting camera coordinates for each stop, derived from
the constants in the `useGSAP` block in `App.jsx` (lines 617–829).

### Celestial body positions (from the `<group>` JSX in `SaturnScene`)

| Body | Position `[x, y, z]` | Role |
|------|---------------------|------|
| Saturn | `[-15, 0, -45]` | Manifesto backdrop |
| Enceladus | `[-40, -5, 405]` | Hero moon |
| Ceres | `[150, 20, -100]` | Portfolio backdrop |
| Makemake | `[-150, -30, 50]` | Contact backdrop |

### Camera orbit constants (from `useGSAP`)

| Variable | Value | Source line |
|----------|-------|-------------|
| `enceladusLookAt` | `(-40, -5, 405)` | 623 |
| `enceladusRadius` | `15` | 624 |
| `HERO_END_ANGLE` | `π × 0.6` | 633 |
| `ceresLookAt` | `(150, 20, -100)` | 626 |
| `ceresRadius` | `50` | 627 |
| `saturnLookAt` | `(-15, 0, -45)` | 619 |
| `saturnHighRadius` | `120` | 620 |
| `saturnHighY` | `35` | 621 |
| `makemakeLookAt` | `(-150, -30, 50)` | 629 |
| `makemakeRadius` | `60` | 630 |

### Derived resting camera positions

| Stop | Name | `lookAt` | `pos` (camera position at dwell) | Derivation |
|------|------|----------|----------------------------------|------------|
| 0 | Origin | `(-40, -5, 405)` | `(-40 + cos(π×0.6)×15, -5, 405 + sin(π×0.6)×15)` ≈ `(-49.5, -5, 412.5)` | End of Hero orbit arc |
| 1 | Portfolio | `(150, 20, -100)` | `(150 + cos(π)×50, 20, -100 + sin(π)×50)` = `(100, 20, -100)` | Start of Ceres orbit (angle=π, left side) |
| 2 | Manifesto | `(-15, 0, -45)` | `(-15 + cos(0)×120, 35, -45 + sin(0)×120)` = `(105, 35, -45)` | End of Saturn high orbit (angle=0) |
| 3 | Contact | `(-150, -30, 50)` | `(-150 + cos(-π/2)×60, -30, 50 + sin(-π/2)×60)` = `(-150, -30, -10)` | End of Makemake orbit (angle=-π/2) |
| 4 | Directory | `(-150, -30, 50)` | `(-150, -30, -10)` | Same as Contact (stays at Makemake) |

### Stop trigger mapping (which DOM element controls each stop)

| Stop | `triggerId` | DOM element | Pin height | onToggle sets `activeStop` to |
|------|------------|-------------|------------|------------------------------|
| 0 | `hero` | `<section id="hero">` | +=1500 | 0 |
| 1 | `payloads` | `<section id="payloads">` | +=15000 | 1 |
| 2 | `manifesto` | `<section id="manifesto">` | +=1500 | 2 |
| 3 | `commlink` | `<section id="commlink">` | +=1500 | 3 |
| 4 | `gap-to-footer` | `<div id="gap-to-footer">` | (not pinned) | 4 |

---

## 5. Portfolio sub-stop expansion (the dynamic nav UX)

### Behavior specification

The ScrollHUD shows 5 circular dots by default (one per stop). The Portfolio
stop (stop index 1) has an `expandable: true` flag in the stop definition.

**When `activeStop === 1`** (user is in the Portfolio section), the Portfolio
dot transforms into a parent label, and below it a set of sub-dots appears —
one per panel in the `panels` array from `panels-data.js`:

```
Collapsed (user at any non-Portfolio stop):

  ● Origin
  ● Portfolio
  ● Manifesto
  ● Contact
  ● Directory

Expanded (user is in Portfolio section):

  ● Origin
  ○ Portfolio          ← parent label (dimmer, smaller dot)
    ● Applivation      ← active sub-dot (titan-colored, filled)
    ○ SourcePrep       ← inactive sub-dot (hollow, shows name on hover)
    ○ HomeColab
    ○ DinnerVision
    ○ DebateHaus
  ● Manifesto
  ● Contact
  ● Directory
```

### Sub-dot visual design

- Sub-dots are slightly smaller than main dots (`w-2 h-2` vs `w-2.5 h-2.5`)
- Sub-dots are indented (shifted left relative to main dots)
- Active sub-dot: filled with titan color, label always visible
- Inactive sub-dots: hollow, label visible on hover
- Expansion/collapse transition: CSS `max-height` + `opacity`, 0.3s duration

### Sub-dot click behavior

Clicking a sub-dot fires `onSelectPanel(panelIndex)`. This scrolls within
the Payloads pin range to the correct panel position using **standard
smooth scroll** (NOT point-to-point navigation). Rationale: the user is
already at Ceres; the camera arc within the Payloads section is gentle
(180° orbit over 15,000px), and the card swipe transitions between panels
ARE the intended visual experience. No intermediate planets are crossed.

```js
const navigateToPanel = useCallback((panelIndex) => {
  const trigger = ScrollTrigger.getById('st-payloads');
  if (!trigger) return;
  const panelProgress = (panelIndex * 4 + 1) / (panels.length * 4);
  const targetScroll = trigger.start + panelProgress * (trigger.end - trigger.start);
  window.scrollTo({ top: targetScroll, behavior: 'smooth' });
}, []);
```

### Active panel tracking

The existing Payloads ScrollTrigger already has an `onUpdate` that fires
every scroll frame while the Payloads section is pinned. We add panel
tracking to it:

```js
const panelIdx = Math.min(
  Math.floor(self.progress * N_PANELS),
  N_PANELS - 1
);
setActivePanel(panelIdx);
```

### Dynamic derivation from panels-data.js

The sub-stops are **not hardcoded**. The ScrollHUD component imports
`panels` from `panels-data.js` and maps over them. If a panel is
added/removed/reordered in `panels-data.js`, the sub-dots update
automatically. This is consistent with the existing portfolio architecture
where `panels` is the single source of truth for both the GSAP carousel
timeline and the footer SystemIndex.

**GUARDRAIL:** `panels` is a module-level const. If it ever becomes dynamic
(state/fetch), `ScrollTrigger.refresh()` must run after the post-update
commit — pin start/end are measured from the DOM at creation time.

### Jumping to Portfolio from another section

When the user clicks the main "Portfolio" dot from a non-Portfolio stop,
`pointToPointNavigate(1)` fires. The camera flies directly to Ceres. The
`onComplete` callback sets `activePanel(0)` — always landing at Panel 1
(Applivation). The Payloads carousel scrolls to its start position.

---

## 6. Brand wordmark

The old `Navbar` component centered "MAGNETIC ANOMALY" and transitioned it
left on scroll. It is being deleted. A minimal wordmark replaces it:

```jsx
<div className="fixed top-0 left-0 z-50 px-6 pt-[max(1.5rem,env(safe-area-inset-top))]">
  <h1 className="font-sans font-bold text-sm sm:text-lg tracking-widest text-ice">
    MAGNETIC ANOMALY
  </h1>
</div>
```

This is rendered by the ScrollHUD component (or a sibling component in the
same file) so that the entire navigation UI is a single self-contained
module.

---

## 7. Files to create, modify, and delete

### [NEW] `src/stops.js`

The canonical 5-stop array. Each stop has:
- `id` (string) — unique slug
- `num` (string) — zero-padded display number ('01' through '05')
- `name` (string) — display name for the HUD label
- `triggerId` (string) — the DOM element id that the stop's ScrollTrigger
  targets (without the `#` prefix). Used to build the ScrollTrigger `id`
  as `'st-' + triggerId` and to find the trigger for scroll snapping.
- `expandable` (boolean, optional) — if true, the HUD expands sub-stops
  when this stop is active. Only `portfolio` has this.
- `pos` (`THREE.Vector3`) — the camera's resting position at this stop
- `lookAt` (`THREE.Vector3`) — the camera's lookAt target at this stop

### [NEW] `src/ScrollHUD.jsx`

The right-rail navigation component. Contains:
1. The brand wordmark (fixed top-left)
2. The stop dot list (fixed right-6, vertically centered)
3. Portfolio sub-dot expansion logic
4. All CSS transitions for expansion/collapse, hover, active state

Props:
- `currentStop` (number) — index into STOPS
- `activePanel` (number) — index into panels (only meaningful when
  currentStop === 1)
- `onSelectStop(stopIndex)` — fires pointToPointNavigate
- `onSelectPanel(panelIndex)` — fires navigateToPanel

Imports:
- `STOPS` from `./stops.js`
- `panels` from `./portfolio/panels-data.js`

### [MODIFY] `src/App.jsx`

#### Deletions
- Delete `function Navbar()` (lines 251–299)
- Delete `<Navbar />` from JSX return (line 846)

#### New imports
```js
import { ScrollHUD } from './ScrollHUD';
import { STOPS } from './stops';
```

#### New state and refs
```js
const [activeStop, setActiveStop] = useState(0);
const [activePanel, setActivePanel] = useState(0);
const isNavigatingRef = useRef(false);
```

#### Content layer wrapper
Wrap all page sections in the JSX return:
```jsx
{/* Before: */}
<Navbar />           {/* deleted */}
<Hero ready={sceneReady} />
<Payloads />
<Manifesto />
...

{/* After: */}
<div id="content-layer">
  <Hero ready={sceneReady} />
  <Payloads />
  <Manifesto />
  <CommLink />
  <SystemIndex />
  <Footer />
</div>
```

#### Navigation guard on all 7 ScrollTrigger `onUpdate` handlers
Add `|| isNavigatingRef.current` to the existing `if (!self.isActive) return;`
guard in every `onUpdate`:

```js
// Before:
onUpdate: (self) => {
  if (!self.isActive) return;
  ...
}

// After:
onUpdate: (self) => {
  if (!self.isActive || isNavigatingRef.current) return;
  ...
}
```

This applies to all 7 triggers listed in §3 above.

#### `onToggle` and `id` on pinned ScrollTriggers
Add to each of the 4 main pinned triggers + 1 footer trigger:

```js
// Hero (line ~646):
ScrollTrigger.create({
  id: 'st-hero',
  ...existing...,
  onToggle: (self) => { if (self.isActive) setActiveStop(0); },
  onUpdate: (self) => { if (!self.isActive || isNavigatingRef.current) return; ... }
});

// Payloads (line ~719):
ScrollTrigger.create({
  id: 'st-payloads',
  ...existing...,
  onToggle: (self) => { if (self.isActive) setActiveStop(1); },
  onUpdate: (self) => {
    if (!self.isActive || isNavigatingRef.current) return;
    ... existing camera code ...
    // NEW: track active panel
    const panelIdx = Math.min(Math.floor(self.progress * N_PANELS), N_PANELS - 1);
    setActivePanel(panelIdx);
  }
});

// Manifesto (line ~766):
ScrollTrigger.create({
  id: 'st-manifesto',
  ...existing...,
  onToggle: (self) => { if (self.isActive) setActiveStop(2); },
  onUpdate: (self) => { if (!self.isActive || isNavigatingRef.current) return; ... }
});

// CommLink (line ~800):
ScrollTrigger.create({
  id: 'st-commlink',
  ...existing...,
  onToggle: (self) => { if (self.isActive) setActiveStop(3); },
  onUpdate: (self) => { if (!self.isActive || isNavigatingRef.current) return; ... }
});

// Footer (NEW trigger):
ScrollTrigger.create({
  id: 'st-gap-to-footer',
  trigger: '#gap-to-footer',
  start: 'top 60%',
  onToggle: (self) => { if (self.isActive) setActiveStop(4); },
});
```

Also add `id` to the 3 travel triggers so they can be queried if needed:
- `id: 'st-travel-1'` on the Enceladus→Ceres travel
- `id: 'st-travel-2'` on the Ceres→Saturn travel
- `id: 'st-travel-3'` on the Saturn→Makemake travel

#### `pointToPointNavigate` function
```js
const pointToPointNavigate = useCallback((stopIndex) => {
  const stop = STOPS[stopIndex];
  if (!stop || stopIndex === activeStop) return;

  // 1. Lock out ScrollTrigger camera writes
  isNavigatingRef.current = true;

  // 2. Fade out DOM content
  gsap.to('#content-layer', {
    autoAlpha: 0,
    duration: 0.25,
    ease: 'power2.in',
  });

  // 3. Snap scroll position to target (after fade begins)
  const targetTrigger = ScrollTrigger.getById('st-' + stop.triggerId);
  if (targetTrigger) {
    setTimeout(() => {
      window.scrollTo({ top: targetTrigger.start, behavior: 'instant' });
    }, 100);
  }

  // 4. Direct 3D camera flight
  gsap.to(globalCamera.pos, {
    x: stop.pos.x,
    y: stop.pos.y,
    z: stop.pos.z,
    duration: 1.3,
    ease: 'power2.inOut',
  });
  gsap.to(globalCamera.lookAt, {
    x: stop.lookAt.x,
    y: stop.lookAt.y,
    z: stop.lookAt.z,
    duration: 1.3,
    ease: 'power2.inOut',
    onComplete: () => {
      // 5. Release lock and fade in
      isNavigatingRef.current = false;
      setActiveStop(stopIndex);
      if (stopIndex === 1) setActivePanel(0); // Always land on panel 1
      gsap.to('#content-layer', {
        autoAlpha: 1,
        duration: 0.35,
        ease: 'power2.out',
      });
    },
  });
}, [activeStop]);
```

#### `navigateToPanel` function
```js
const navigateToPanel = useCallback((panelIndex) => {
  const trigger = ScrollTrigger.getById('st-payloads');
  if (!trigger) return;
  const panelProgress = (panelIndex * 4 + 1) / (panels.length * 4);
  const targetScroll = trigger.start + panelProgress * (trigger.end - trigger.start);
  window.scrollTo({ top: targetScroll, behavior: 'smooth' });
}, []);
```

#### Mount ScrollHUD in JSX
```jsx
<ScrollHUD
  currentStop={activeStop}
  activePanel={activePanel}
  onSelectStop={pointToPointNavigate}
  onSelectPanel={navigateToPanel}
/>
```

---

## 8. Design tokens for ScrollHUD (MagneticAnomaly palette)

All of these are already defined in `tailwind.config.js`:

| Token | Tailwind class | Hex | Usage |
|-------|---------------|-----|-------|
| void | `bg-void` | `#050508` | — |
| titan | `text-titan`, `bg-titan`, `border-titan` | `#E58D57` | Active dot fill, active label, accent |
| ice | `text-ice` | `#F8F9FA` | Primary text, wordmark |
| telemetry | `text-telemetry` | `#8B949E` | Inactive hover labels |
| — | `bg-white/30`, `border-white/30` | — | Inactive dot border |

Fonts:
- Labels: `font-mono` (JetBrains Mono)
- Wordmark: `font-sans font-bold tracking-widest` (Space Grotesk)

Active dot glow: `shadow-[0_0_8px_rgba(229,141,87,0.6)]`

---

## 9. Gotchas and edge cases

1. **`panels` is a module-level const.** If it ever becomes dynamic
   (state/fetch), `ScrollTrigger.refresh()` must run after the post-update
   commit — pin start/end are measured from the DOM at creation time. The
   ScrollHUD imports `panels` directly, so it is consistent by construction.

2. **CameraRig lerp factor is 0.03.** This means after the GSAP tween
   completes and sets `globalCamera.pos` to the target, the actual Three.js
   camera takes ~30 more frames to fully settle. This is intentional (cinematic
   damping) but means the camera will still be easing into its final pose
   when the DOM content fades back in. This is fine — it adds polish.

3. **`ScrollTrigger.normalizeScroll(true)` is active** (line 18). This
   intercepts native scroll and virtualizes it, which helps mobile but means
   `window.scrollTo({ behavior: 'instant' })` may need to go through GSAP's
   `ScrollTrigger.scroll(target)` helper instead. Test this. If the instant
   snap doesn't work with normalizeScroll, use:
   ```js
   ScrollTrigger.scroll(targetScrollY, window);
   ```

4. **The `#content-layer` wrapper must NOT interfere with GSAP pinning.**
   GSAP's `pin: true` reparents the pinned element into a `.pin-spacer` div.
   The wrapper must be a simple pass-through `<div>` with no overflow, no
   position, no height constraint. Just `id="content-layer"` for targeting.
   Do NOT add `relative`, `overflow-hidden`, or `z-10` to it (the child
   sections already have their own `z-10`).

5. **Safe-area insets.** The ScrollHUD uses `paddingRight:
   env(safe-area-inset-right)` (from Halbert's implementation) to avoid
   the notch/Dynamic Island on rotated phones. The wordmark uses
   `pt-[max(1.5rem,env(safe-area-inset-top))]` to clear the status bar.

6. **Mobile nav.** The ScrollHUD is `hidden sm:flex` — invisible on phones.
   Eric has not specified a mobile nav solution. Do not add one unless asked.

7. **No `Co-Authored-By` trailers in commit messages.** (Repo rule from
   AGENTS.md.)

---

## 10. Verification plan

### Build
```bash
cd /Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly
npm run build
```
Must produce zero errors and zero new lint warnings.

### Visual checks (dev server)
```bash
npm run dev
```

1. **Navbar is gone.** No fixed top bar, no hamburger, no centered title that
   transitions. Only the minimal wordmark in top-left.

2. **ScrollHUD renders.** Right side of screen, vertically centered, 5 dots
   with labels. Visible on desktop, hidden below `sm:`.

3. **Active tracking on normal scroll.** Slowly scroll down:
   - At Hero: dot 1 (Origin) is filled titan, label visible
   - At Payloads: dot 2 (Portfolio) is active, sub-dots expand showing
     Applivation through DebateHaus, active sub-dot tracks current card
   - At Manifesto: dot 3, sub-dots collapsed
   - At CommLink: dot 4
   - At Footer: dot 5

4. **Point-to-point forward (Stop 0→3).** Click "Contact" dot while at
   Origin. Content fades, camera flies directly from Enceladus to Makemake
   through the starfield. No Ceres orbit, no card swipes, no Saturn orbit.
   Contact form fades in.

5. **Point-to-point reverse (Stop 3→0).** Click "Origin" while at Contact.
   Direct flight back to Enceladus.

6. **Point-to-point mid-jump (Stop 1→3, Stop 2→0).** Same direct behavior.

7. **Sub-stop click (panel 1→4 within Portfolio).** Click "DinnerVision"
   sub-dot. Standard smooth scroll within the Payloads pin. Camera gently
   arcs along Ceres. Cards swipe. This is expected and desired.

8. **Post-jump scroll.** After any point-to-point jump, grab the scrollbar
   or use the wheel. Scrub-driven camera motion resumes immediately from the
   landed position. No jump, no stutter, no desync.

9. **Jump to Portfolio from elsewhere.** Camera flies to Ceres, lands at
   Panel 1 (Applivation). Sub-dots expand. Active sub-dot = Applivation.

---

## 11. Future iteration (noted, not in scope)

Eric mentioned he plans to iterate further on the Portfolio section's
sub-stop UX. This handoff does not cover that future work, but the
architecture is designed to support it: the sub-stop list is dynamically
derived from `panels-data.js`, so changes to the panel array automatically
propagate to the nav. The `navigateToPanel` function and `activePanel`
tracking are already in place for any future enhancements (e.g., per-panel
camera positions, per-panel 3D point-to-point jumps within the Ceres orbit).

---

## 12. IMPLEMENTATION NOTES (2026-09-20) — feature shipped, deviations from spec

Built on branch `scrollhud-nav-upgrade`. All §10 verification steps passed live
(Playwright, dev server on :5175), zero console errors.

### Deliberate deviations from the spec above

1. **Stop coordinates corrected to start-of-orbit resting states.** §4
   derived END-of-orbit positions for Origin/Manifesto/Contact, but §3 snaps
   the scrollbar to `trigger.start` (progress 0 = orbit start). As written,
   the first scroll tick after landing would have recomputed `globalCamera`
   to a pose 13–90 world units away from the landing pose. `src/stops.js`
   therefore uses: Origin `(-37.65, -5, 419.82)` (= `globalCamera` initial
   pose, angle π×0.45), Manifesto `(-15, 35, 75)` (angle π/2), Contact
   `(-90, -30, 50)` (angle 0). Portfolio `(100, 20, -100)` and Directory
   `(-150, -30, -10)` were already correct as written. Live-verified: every
   landing pose matches the ScrollTrigger progress-0 recalculation exactly,
   and post-jump wheel-scrubbing resumes with zero drift (180px of hero pin
   = 0.85 camera units, matches π×0.15 over 1500px).

2. **`onToggle` guarded by the navigation lock** (`self.isActive &&
   !isNavigatingRef.current`) on all pinned triggers + the new Directory
   marker. Without it, the instant scroll snap toggles every intermediate
   pin and the HUD dots strobe through stops mid-flight.

3. **Re-entry guard + `gsap.killTweensOf` + a re-snap in `onComplete`.**
   Prevents double-click races and heals scroll/camera consistency if the
   user wheel-scrolls during the 1.3s flight.

4. **Wordmark lives outside the rail's `hidden sm:flex` wrapper** (same
   file). Putting it inside would have removed all branding on phones; the
   old Navbar showed the wordmark on mobile, so mobile keeps it.

5. **Dev-only probe:** `if (import.meta.env.DEV) window.__globalCamera =
   globalCamera;` in App.jsx — enables headless camera-pose assertions.
   Dead-code-eliminated in production builds.

### Verified live

0→3 and 3→0 point-to-point flights (monotonic camera paths through space,
content hidden for exactly the transit, HUD state flips only at completion);
0→1, 1→2, Portfolio sub-dot clicks (smooth in-pin scroll, lands mid-dwell,
clear of the 62.5%–100% swipe window); natural wheel scrubbing down
(Manifesto→Contact→Directory) and up (all five panel sub-dots track in
reverse); mobile 500px (rail `display:none`, wordmark persists, one h1);
console clean.

### Explained non-bug

During testing, scroll position appeared to "spontaneously" teleport between
evaluate calls (25487→0, then 25487→28332). A scrollTo/scrollBy spy with
stack traces proved both teleports were complete, correct navigation cycles
(snap + fade + HUD flip) with no in-page actor — someone was clicking the
nav dots in the visible Chrome window while tests ran. The rail is evidently
fun to click.

### Post-ship fixes (2026-09-20, commits 37772162 + 9f97ebe3)

1. **Content flash on stop click** — the spec's `setTimeout(100ms)` snap
   raced the 250ms fade-out, so the page teleported at ~65% opacity. The
   snap now runs from the fade tween's `onComplete` (fade tightened to
   220ms). Verified: scroll only moves at opacity 0.

2. **Directory stop re-anchored to the app list.** Originally the marker +
   snap targeted the `#gap-to-footer` spacer (`min-h-100vh`,
   `justify-center` + `mt-32 md:mt-64`), which lands the viewport on dead
   space with the first app card below the fold. Now:
   - SystemIndex is top-anchored (`pt-20 md:pt-24`, no centering margins),
     list container has `id="system-index"`.
   - The active-stop marker fires on `#system-index` at `top 65%`.
   - The point-to-point snap anchors `#system-index`'s top 80px below the
     viewport top via a live-rect computation clamped to maxScroll
     (`snapToTop` field in stops.js), not a ScrollTrigger start.
   - Footer is scroll-past content, not part of any stop; padding trimmed.
   Verified: list top lands at exactly 80px, all 5 apps above the fold,
   footer below the fold (top at 1103px at 1600×1000).

3. **Sub-dot labels always visible when Portfolio is expanded** (telemetry
   gray; active panel titan) — no hover needed to read the project list.

4. **HUD state flips at click time, not arrival.** The orange fill + labels
   lead the camera flight; the mid-flight strobe guard stays. Single-fill
   rule: the Portfolio group dot owns the orange ONLY while flying TO
   Portfolio (activePanel null); on arrival the fill hands to panel 1's
   sub-dot and the group dot becomes a hollow titan ring.

5. **Panel-level point-to-point navigation.** Sub-dot clicks no longer
   smooth-scroll through ~9,000px of rapid card swipes. They reuse the same
   fade/snap/fly choreography (`flyCameraAndSnap`) against the payloads pin:
   the scrub timeline RENDERS the destination panel without playing the
   transit. Landing offset is `+0.25` units (resting dwell before the inner
   mockup pan at +0.5), not the +1 originally specced. `settlePad: 0.5`
   holds the camera lock + fade-in until the pin's scrub:1 smoothing tail
   finishes (~1.2s), so no card-settle motion shows during fade-in.

6. **Camera pose math refactored to raw progress.** The payloads onUpdate
   used to read the scrub-SMOOTHED `ceresOrbit.angle`; with scrub:1 a
   discrete scroll fires onUpdate once while the smoothed angle still lags,
   leaving the camera a full smoothing window stale (found live: a single
   400px wheel tick after a panel hop moved the camera 0.00 units). The
   camera now computes `ceresPoseAtProgress(self.progress)` — shared with
   the panel-jump landing math, so landing pose ≡ scrub-resume pose by
   construction. The `ceresOrbit` timeline tween is deleted (vestigial).
   Behavior note: normal wheel scrolling now tracks the camera 1:1 with
   scroll (CameraRig's 0.03 lerp still damps), while cards keep their 1s
   smoothing. Dev-only probes added: `window.__globalCamera`, `__ST`,
   `__isNavFlag` (all DEV-gated, DCE'd in production).

7. **Timeline duration anchor + playhead sync on hops.** Removing the
   ceresOrbit tween (item 6) silently shortened payloadTl from 20 to 18
   virtual units (its content tweens end at (N-1)*4+2), which skewed every
   progress→timeline-time mapping by 10% — panel hops landed mid-swipe
   (visible as clipped text columns and mid-swipe cards in Eric's testing).
   Fixed by pinning the duration back to `totalUnits` with a no-op ghost
   tween (`payloadTl.set({}, {}, totalUnits)` — LOAD-BEARING, do not remove)
   and by hard-syncing the playhead at each snap: `syncScrubToProgress`
   defers one tick so the scrub tween exists, completes it with
   `totalProgress(1)` (killing it instead permanently disabled the carousel
   scrub — found live), then sets the exact `animation.progress`. Verified:
   landed panels dead-center, neighbors parked at ±105vw hidden, wheel
   scrub stays smooth after hops both directions.
