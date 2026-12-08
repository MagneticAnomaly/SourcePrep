# HANDOFF — Portfolio Layout Worktree Update, Postmortem & Fix Proposals (MagneticAnomaly)

> **Read this first.** This handoff documents the structural layout changes committed in the isolated worktree (`feat/portfolio-layout-redesign`), explains the rationale behind every file modified, diagnoses the **4 major visual and layout regressions** exposed during live review, and lays out concrete remediation paths before any further edits are made.
>
> **Main Repo Workspace:** `/Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly`  
> **Isolated Worktree Path:** `/Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly/.claude/worktrees/portfolio-layout-redesign/websites/MagneticAnomaly`  
> **Worktree Root (Git Toplevel):** `/Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly/.claude/worktrees/portfolio-layout-redesign`  
> **Branch & Commit:** `feat/portfolio-layout-redesign` @ `0af31e1ffa23fe1455ade2c03790afae43b402d2`  
> **Copy Status:** Untouched (`src/portfolio/panels-data.js` and `src/App.jsx` copy remain at baseline for a separate copy pass).

---

## 1. Where the Worktree Lives & How to Inspect It

Because `/Volumes/4TB-BAD/HumanAI/CoDRAG` is the monorepo git root and `websites/MagneticAnomaly` is the active project workspace, the isolated worktree was created inside `.claude/worktrees/portfolio-layout-redesign`:

- **Worktree App Directory:**  
  `/Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly/.claude/worktrees/portfolio-layout-redesign/websites/MagneticAnomaly`
- **`node_modules` Link:**  
  Symlinked to `/Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly/node_modules` so builds and dev servers run immediately without duplicate installs.
- **Main Workspace Status:**  
  `/Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly/src/` is **100% untouched** on `main`. All code changes exist strictly inside the worktree on branch `feat/portfolio-layout-redesign`.

---

## 2. What We Changed in Commit `0af31e1f` & Why

The goal of the pass was to implement **Direction 1 ("Open Orbit" / Unboxed Stage)** from `HANDOFF_portfolio_layout_redesign.md`—eliminating the "box-in-a-box" confinement on desktop while reclaiming lost horizontal width on mobile, without touching copy or `App.jsx` GSAP timeline logic.

### File-by-File Changes Made

| File | Changes Made | Why We Made Them |
| :--- | :--- | :--- |
| `src/portfolio/Payloads.jsx` | • Changed `#payloads` from `min-h-[100dvh]` to `h-[100dvh]` and tightened header bottom margin (`mb-6 md:mb-10 lg:mb-14` → `mb-3 md:mb-4 lg:mb-6`).<br>• Widened header container from `max-w-7xl px-6` to `max-w-[1680px] px-5 sm:px-8 md:pl-12 md:pr-28 lg:pl-16 lg:pr-36 xl:pl-20 xl:pr-44`.<br>• Removed `max-w-[1400px] px-0 sm:px-4 md:px-8` from the outer track wrapper, leaving `overflow-hidden w-full`.<br>• Changed `.payloads-track` height from `h-[550px] md:h-[700px]` to `h-full md:h-[min(760px,calc(100dvh-175px))]`. | Intended to align the section header's left edge with the panel text column, reserve right-rail padding for `ScrollHUD`, and give the device mockups ~25–35% more vertical and horizontal room inside the `100dvh` pin. |
| `src/portfolio/Panel.jsx` | • Moved `max-w-[1680px] mx-auto` and asymmetric horizontal padding (`lg:pl-16 lg:pr-36 xl:pl-20 xl:pr-44`) onto `.app-panel-N`.<br>• Stripped `glass-panel rounded-[2.5rem] md:bg-void/80 p-2 md:p-3 overflow-hidden` and inner `p-4 md:p-14` from `.payload-card`.<br>• Switched row layout from `lg:flex-row` (`5/12` + `7/12`) to `md:flex-row` (`md:w-[42%] lg:w-[38%] xl:w-[36%]` text + `md:w-[58%] lg:w-[62%] xl:w-[64%]` mockups).<br>• Added an absolute `-inset-x-8 -inset-y-10 md:-inset-x-14 md:-inset-y-14 rounded-full bg-[radial-gradient(...)]` backdrop div behind the text column.<br>• Added `max-md:max-w-[440px] max-md:mx-auto` for mobile/small-tablet widths. | Intended to remove the outer card box and reclaim the 264px (desktop) / 66px (mobile) of cumulative nested padding, while using a localized dark radial gradient behind the text column to preserve legibility over Ceres' bright particles. |
| `src/portfolio/mockups/DesktopFrame.jsx` | • Increased border contrast (`border-white/10` → `border-white/15`), corner radius (`md:rounded-2xl`), top bar height (`md:h-7 bg-[#0A0B10]`), and shadow depth. | Intended to give the unboxed desktop window a sharper rim edge against the `#030305` void background. |
| `src/portfolio/mockups/PhoneFrame.jsx` | • Replaced fixed `md:w-[240px]` with height-aware responsive width: `md:w-[min(256px,calc((100dvh-250px)*0.45))] lg:w-[min(284px,calc((100dvh-250px)*0.45))] xl:w-[min(296px,calc((100dvh-250px)*0.45))]`.<br>• Adjusted phone 2 stagger from `md:translate-y-16` (64px) to `md:translate-y-12` (48px). | Intended to scale phones up by ~20–23% on desktop monitors while preventing vertical clipping on shorter laptop viewports. |
| `src/portfolio/mockups/DesktopBrowserMockup.jsx` | • Changed column width from `lg:w-7/12 sm:scale-75 max-md:-ml-2` to `md:w-[58%] lg:w-[62%] xl:w-[64%] md:h-full`.<br>• Changed `<DesktopFrame>` class from `w-[110%] lg:translate-x-6` to `w-full md:max-w-[min(100%,calc((100dvh-210px)*1.349))]`. | Intended to let SourcePrep's browser mockup expand across the wider column while capping its width on short screens so its `1078/799` height never overflows the track. |
| `src/portfolio/mockups/DualPhoneImageMockup.jsx` & `DualPhonePlaceholderMockup.jsx` | • Updated column width to `md:w-[58%] lg:w-[62%] xl:w-[64%] md:h-full` and bottom padding to `md:pb-12` (matching the 48px stagger).<br>• Removed `sm:scale-90`. | Kept dual-phone panels (HomeColab, DebateHaus) aligned with the wider column and new phone dimensions. |
| `src/portfolio/mockups/HybridDesktopPhonesMockup.jsx` | • Updated column width to `md:w-[58%] lg:w-[62%] xl:w-[64%] md:h-full`.<br>• Changed `md+` clip stage from `md:h-[min(600px,68vh)] lg:translate-x-6` to `md:h-full`.<br>• Changed State 1 alignment from `items-end md:pb-16` to `items-center md:pb-12`.<br>• Changed State 2 `<DesktopFrame>` to `w-full` (mobile) and `w-full md:max-w-[min(100%,calc((100dvh-210px)*1.349))]` (`md+`). | Intended to keep Applivation's phones (State 1) and desktop (State 2) size-matched to HomeColab and SourcePrep inside the expanded track. |
| `src/portfolio/mockups/TabletDesktopMockup.jsx` | • Updated column width to `md:w-[58%] lg:w-[62%] xl:w-[64%] md:h-full` and `md+` clip stage to `md:h-full`.<br>• Scaled `<VoiceModePlate>` from `w-[405px]` to `w-[min(460px,calc((100dvh-215px)*0.75))] xl:w-[min(480px,calc((100dvh-215px)*0.75))]`.<br>• Matched State 2 `<DesktopFrame>` sizing to SourcePrep and Applivation. | Intended to let Halbert's kiosk tablet reach its native `480×640` authored resolution on large screens while maintaining desktop state parity. |

---

## 3. Root-Cause Diagnosis: Why the Layout Is Broken in Live Review

Live inspection (captured in the two review screenshots of **Halbert** and **Applivation → SourcePrep**) revealed **4 major visual and spatial bugs** that automated bounding-box parity tests completely missed:

### Bug 1: The Visible Black Oval / Eclipse Cutout Behind the Text Column
- **What it looks like:** In both screenshots, a giant, hard-edged dark black oval sits behind the left text column, visibly slicing through Ceres and its glowing rainbow particle rings like a black sticker pasted over the 3D scene. Even worse, when the next panel (`SourcePrep`) begins entering from the right, its overhanging `-inset-x-14` black oval sticks out past its left edge like a dark crescent shadow over the white Applivation window.
- **Why it happens:**
  In `Panel.jsx`, we added:
  ```jsx
  <div
    aria-hidden="true"
    className="pointer-events-none absolute -inset-x-8 -inset-y-10 md:-inset-x-14 md:-inset-y-14 rounded-full bg-[radial-gradient(ellipse_at_center,rgba(3,3,5,0.96)_0%,rgba(3,3,5,0.86)_48%,rgba(3,3,5,0.42)_72%,transparent_92%)] -z-10"
  />
  ```
  In CSS, `radial-gradient(ellipse at center, ...)` defaults to `farthest-corner` sizing (where `100%` is the corner of the bounding box, not the edge). Meanwhile, `rounded-full` (`border-radius: 9999px`) clips the rectangular div into an ellipse along its sides (`~70.7%` of the distance to the corner). At `70.7%`, our gradient was still between `rgba(3,3,5,0.86)` and `rgba(3,3,5,0.42)` opacity—so `rounded-full` hard-clipped a `~60%`-opaque black fill right along the oval perimeter.

### Bug 2: Incoming Panels Bleed Into the Right Margin and Collide Directly With `ScrollHUD`
- **What it looks like:** In the Applivation desktop screenshot, while `Applivation` is still the primary content on screen, `SourcePrep`'s icon, tag, title, blurb, bullets, and CTA button are already sitting on the right side of the viewport, colliding directly on top of the right-rail `ScrollHUD` (`Portfolio / Halbert / Applivation / SourcePrep / HomeColab / DebateHaus`) and rendering both unreadable.
- **Why it happens:**
  1. **Moving the `overflow-hidden` clip boundary to `100vw`:**  
     In the original `Payloads.jsx`, the `overflow-hidden` wrapper sat **inside** `<div className="max-w-[1400px] w-full px-0 sm:px-4 md:px-8 mx-auto">`. That meant the carousel's horizontal clip boundary terminated at the outer edge of the centered `1400px` container—**to the left of the fixed `ScrollHUD` rail (`right-6`)**.  
     In our update, we removed `max-w-[1400px]` from the parent of `overflow-hidden` and put the right-rail clearance as *internal padding* (`lg:pr-36 xl:pr-44`) inside `.app-panel-N`. Because `overflow-hidden` now spans the full `100vw`, an incoming panel translating from `x: 105vw` to `x: 0` travels **straight through the right-hand `ScrollHUD` gutter** unclipped!
  2. **Pure translation swipe (`105vw`) with wide `max-w-[1680px]` panels and no card walls:**  
     In `App.jsx` (lines 1008–1011), panel `N` translates `0 -> -105vw` simultaneously as panel `N+1` translates `+105vw -> 0` over `1.5` timeline units (`t0 + 2.5` to `t0 + 4.0`) with **no opacity crossfade**. In the beginning of that swipe window (or whenever the scrub sits near `t0 + 2.5..2.8`), panel `N` has only shifted slightly left while panel `N+1`'s left column (which starts right at the left edge of `.app-panel-${N+1}`) has already entered the right 20% of the screen—directly over the `ScrollHUD`.

### Bug 3: Loss of Slide Separation When Unboxed (Two Projects Visually Merge on One Screen)
- **What it looks like:** In the Applivation screenshot, because there is no card container around `Applivation` and no card container around `SourcePrep`, having `Applivation`'s text on the left, `Applivation`'s white Mac window in the center, and `SourcePrep`'s text column on the right makes the screen read as a broken, overcrowded 3-column layout rather than a carousel transition between two distinct projects.
- **Why it happens:**
  A horizontal `x`-translation carousel without opacity fading relies on **visible card boundaries** (`.payload-card` borders/backgrounds) and a **tight stage clip** so the eye sees *Card A leaving* and *Card B entering*. When you strip the card container entirely and leave pure `x`-translation active across a `100vw` viewport, the floating child elements of Panel A and Panel B share the same open space background simultaneously during the 1.5-unit scrub window.

### Bug 4: Vertical Disconnection Between the `PORTFOLIO` Header, the Text Column, and the Mockups
- **What it looks like:** On large desktop screens (`1920×1080` / `2560×1440`), `// OUR WORK / PORTFOLIO` sits high in the top-left corner, followed by a large empty vertical gap (~180–220px) above the project icon and title (`Halbert` / `Applivation`). Meanwhile, the enlarged device mockup on the right towers well above the top of the text column, making the left text block look small, floating, and unanchored.
- **Why it happens:**
  Previously, `.payload-card` had a visible top border and top padding (`p-14`) that sat a consistent distance below `PORTFOLIO`, visually bridging the header and the content inside the box. Once `.payload-card`'s top border and background were removed, the empty space above the vertically-centered text column merged with the gap below `PORTFOLIO`, leaving the text column vertically stranded in the lower-left quadrant while the taller mockup filled the full track height.

---

## 4. Potential Solutions for the Next Pass

Below are three concrete architectural options to fix all four issues cleanly.

---

### Option 1: The "Expanded & Refined Glass Stage" (Restore a Wider, Low-Padding Glass Container Bounded Clear of `ScrollHUD`) — *Strongest Structural Fix*

Instead of deleting `.payload-card` completely (which caused the black oval workaround, the unframed mid-swipe collision, and the vertical header disconnect), **keep `.payload-card` as a unified, translucent glass stage, but eliminate every constraint that made the original feel small and cramped**:

1. **Eliminate the Black Oval Artifact:**  
   Delete the `rounded-full bg-[radial-gradient(...)]` div entirely. The unified `glass-panel` (`bg-void/65 backdrop-blur-md border border-white/10`) naturally dims Ceres evenly across the stage without slicing the planet in half with a black circle.
2. **Clip the Carousel Strictly to the Left of `ScrollHUD`:**  
   Place the `overflow-hidden` track wrapper inside a bounded stage container (`max-w-[1560px] w-full mx-auto pl-4 sm:pl-8 md:pl-12 md:pr-32 lg:pl-16 lg:pr-40`). Because `overflow-hidden` is **inside** that right padding (`md:pr-32 lg:pr-40`), the carousel's right clip edge sits strictly to the left of the `ScrollHUD`. Incoming panels are clipped cleanly at the stage boundary and **never** pass over or behind the `ScrollHUD` labels.
3. **Slash Internal Card Padding by 50%+ & Widen the Stage:**  
   - Original card had `max-w-[1400px]` + `md:px-8` + `md:px-8` + `md:p-3` + `md:p-14` (**264px** of horizontal padding, leaving only ~1136px inside).
   - New card uses a single outer stage padding + compact inner padding (`p-5 md:p-8 lg:px-12 lg:py-10`), expanding the usable interior width to **~1300px+** on desktop and giving the larger devices (`276px–288px` phones, `450px` tablet, `720px–820px` desktop window) plenty of room to breathe without feeling trapped in a small box.
4. **Mobile Improvement:**  
   On mobile (`<768px`), remove the outer page padding layers so the glass card uses slim outer margins (`px-3`) and compact inner padding (`p-4`), giving mobile screenshots maximum width while keeping slide boundaries clean during vertical/horizontal swipes.

---

### Option 2: True Unboxed Stage + Clipped/Masked Carousel Viewport + Opacity Crossfade

If we want **zero outer card box** around each panel while fixing all four bugs:

1. **Delete the Black Oval Div (`Panel.jsx`):**  
   Remove the `rounded-full` radial gradient element completely. Rely on text `drop-shadow-[0_2px_16px_rgba(0,0,0,0.95)]` (or a subtle full-bleed horizontal backdrop gradient across the left column with `closest-side` feathering that reaches `0%` opacity well before its CSS box border) so no geometric shape ever cuts across Ceres.
2. **Move `overflow-hidden` Inside the `ScrollHUD` Clearance Gutter (`Payloads.jsx`):**  
   Instead of putting `lg:pr-36 xl:pr-44` inside `.app-panel-N`, put `md:pl-12 md:pr-32 lg:pl-16 lg:pr-40 xl:pl-20 xl:pr-44` on the parent wrapper **outside** `<div className="overflow-hidden w-full">`, and apply a soft horizontal edge fade (`[mask-image:linear-gradient(to_right,transparent_0%,black_3%,black_97%,transparent_100%)]`). That way, incoming panels are 100% invisible in the right-hand `ScrollHUD` gutter and materialize smoothly inside the stage boundary.
3. **Add Opacity Crossfade to the Panel Swipe (`App.jsx`):**  
   In `App.jsx` (`payloadTl`, lines 1008–1011), pair the horizontal swipe (`x: "-105vw"` / `x: 0`) with an `autoAlpha` crossfade (outgoing panel fades `1 -> 0` over the first half of the swipe; incoming panel fades `0 -> 1` over the second half). This prevents two unboxed projects from ever appearing side-by-side on screen at the same time.
4. **Top-Align / Anchor the Content Row Relative to the Header:**  
   Instead of letting the text column sink to the vertical center of a `760px` track far below `PORTFOLIO`, tighten the vertical grouping so the header, text column, and mockup column share a deliberate top/center visual anchor.

---

### Option 3: Hybrid "Editorial Split Console" (Unboxed Mockups + Defined Left Dossier Card)

- Keep the **device mockups completely unboxed** on the right (floating freely in 3D space over Ceres, clipped to the left of `ScrollHUD` via Option 2's bounded `overflow-hidden` stage), while housing the **left text column** inside a sleek, purposefully framed architectural dossier card (`glass-panel rounded-2xl p-6 md:p-8 border border-white/10`).
- **Why this works:**
  - The devices on the right are 100% liberated from boxes and can scale up heroically.
  - The text on the left gets a clean, high-contrast glass surface over Ceres' bright particle plumes (no fake black oval gradient needed).
  - Combining this with moving `overflow-hidden` outside the `ScrollHUD` right gutter prevents any overlap with the right-rail navigation.

---

## 5. Summary Checklist for Next Step

- [ ] Choose between **Option 1 (Expanded Glass Stage)**, **Option 2 (True Unboxed + Clipped Gutter + Crossfade)**, or **Option 3 (Unboxed Devices + Framed Text Dossier)**.
- [ ] Apply the chosen fix inside the isolated worktree (`/Volumes/4TB-BAD/HumanAI/CoDRAG/websites/MagneticAnomaly/.claude/worktrees/portfolio-layout-redesign/websites/MagneticAnomaly`).
- [ ] Verify both resting states **and mid-transition swipe frames** (`t0 + 2.5` through `t0 + 4.0`) at `1440×900`, `1920×1080`, and `390×844` to confirm zero `ScrollHUD` overlap and zero background gradient artifacts.
