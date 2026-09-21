// Hybrid mockup for Halbert: COMPOSES the lifted kiosk tablet and the desktop
// template as the two states of one yPercent reveal — the tablet-first
// counterpart of HybridDesktopPhonesMockup (phones -> desktop).
//
//   State 1 = 1 tablet   (the vendored Halbert Voice Mode plate — a SINGLE
//                         screen, animated in place by the audio-reactive mark;
//                         the tablet is a new device size for this layout, but
//                         it is one device shown once like a phone, NOT a
//                         2-screen set, so it carries no inner scroll).
//   State 2 = 1 desktop  (the desktop-browser template, static — exactly like
//                         SourcePrep's frame). Uses the shared <DesktopFrame>,
//                         so the desktop is the SAME SIZE as SourcePrep's by
//                         construction. Ships with a branded placeholder;
//                         adding {src, alt} to the desktop screen in
//                         panels-data.js swaps in the real Tauri/web app
//                         screenshot later — a data-only change.
//
// The timeline axis logic in App.jsx is unchanged — any type that isn't
// 'desktop-browser' gets yPercent — so no App.jsx edit is needed.
//
// Responsive: the 2-state reveal runs at BOTH sizes, as two sibling copies —
// `md:hidden` (mobile) and `max-md:hidden` (md+) — because the stage geometry
// differs. Both carry `innerClass`; the display:none one animating invisibly
// is harmless.
//
// Sizing: `.voice-plate` is aspect-3/4 and the device is a true scale model
// fitted by a single CSS scale, so it never reflows. Both breakpoints drive it
// by WIDTH. md+: a flat 405px -> 540px tall, centered in the 600px state cell,
// with `max-w-full` to flex-clamp on narrow md columns. Mobile: 69.75% of the
// column = 1.5 phones wide, which lands it at a phone's exact height — see the
// stage note on the `md:hidden` block below. Never size it by height there: a
// device pinned to the stage height becomes the tallest thing on the page with
// no buffer, and is the first casualty when Safari's chrome shortens the
// viewport.
//
// Column (mobile): `sm:scale-75` and `max-md:min-h-0` both match SourcePrep's
// column rather than diverging from it. The hybrids previously used
// `sm:scale-90`, which at 640-767px made the stage wide enough that the
// desktop grew taller than the card and its bottom edge was clipped;
// `max-md:h-auto` additionally left the column height indefinite, silently
// voiding percentage heights inside the stage.
//
// Owns its entire mockup-column wrapper end-to-end — <Panel> must NOT wrap
// this in a shared column div (same contract as the other variants).

import DesktopFrame from './DesktopFrame';
import VoiceModePlate from './halbert/VoiceModePlate';

// One desktop screen -> the content for <DesktopFrame> (image or branded
// placeholder). The frame itself (size, chrome, top bar) comes from the shared
// <DesktopFrame> — identical to SourcePrep's.
function desktopContent({ src, alt, label, emoji, labelClass }) {
  if (src) {
    return <img src={src} alt={alt} className="w-full h-full object-cover" />;
  }
  return (
    <div className="w-full h-full flex flex-col items-center justify-center">
      {emoji && <span className="text-[28px] mb-3 drop-shadow-md">{emoji}</span>}
      <p className={labelClass}>{label}</p>
    </div>
  );
}

export default function TabletDesktopMockup({ innerClass, desktop }) {
  return (
    <div className="w-full lg:w-7/12 sm:scale-75 md:scale-100 origin-top relative max-md:min-h-0 max-md:flex-1 max-md:flex max-md:items-start max-md:justify-center md:h-[min(600px,68vh)]">
      {/* Mobile (<768px): same 2-state vertical reveal as md+ — tablet first,
          then the desktop dashboard scrolls in during the inner-anim window.
          Both breakpoint copies carry `innerClass`; the hidden one animating
          invisibly is harmless.

          SIZING — the stage is the COLUMN, never a device. Earlier this clip
          was `w-[300px] h-[420px]`, sized to the tablet, which capped the
          desktop (a `w-full` child of the clip) at 300px however wide the
          column got — and the 420px height then needed a column-level
          `scale-[0.85]` to fit the ~357px mobile slot, shrinking the desktop
          again to 255px against SourcePrep's full 324px. Both are gone. The
          clip is now `w-full aspect-[20/21]` — the same column-width,
          aspect-driven stage the phones hybrid uses — so the desktop renders
          at the column width, identical to SourcePrep's, and each state sizes
          its OWN device inside it.

          The tablet is sized off the PHONES, not off the cell. A phone is
          `w-[46.5%]` (PhoneFrame), so at 1.5 phones wide — `w-[69.75%]` — a
          3/4 plate stands 0.6975 x 4/3 = 0.93 x the column width, which is a
          phone's own height to within a pixel. It therefore reads as a
          tablet (half again as wide as a phone) while sharing the phones'
          height, and inherits their ~0.12W of slack inside the 1.05W stage.
          It must NOT be `h-full`: that pinned it to the full stage height,
          made it the tallest device on the site, and left it zero buffer, so
          it was the first thing Safari's chrome cut off on a real phone. */}
      <div className="md:hidden w-full aspect-[20/21] overflow-hidden relative">
        <div className={`${innerClass} flex flex-col w-full h-[200%]`}>
          {/* State 1: the kiosk tablet, top-anchored like the dual-phone
              variants (air below the device, never above it). */}
          <div className="h-1/2 w-full flex items-start justify-center">
            <VoiceModePlate className="w-[69.75%]" />
          </div>
          {/* State 2: the desktop, TOP-anchored and full column width — the
              same place and size SourcePrep's desktop sits. `items-center`
              here centred a short desktop in a cell sized for the TABLET,
              leaving 84px of dead air above it. */}
          <div className="h-1/2 w-full flex items-start justify-center">
            <DesktopFrame title={desktop.title} className="w-full" hideChrome={desktop.hideChrome}>
              {desktopContent(desktop)}
            </DesktopFrame>
          </div>
        </div>
      </div>

      {/* md+ (>=768px): the 2-state reveal. Same clip + inner structure as
          the phones hybrid: `overflow-hidden` clips the off-screen state,
          `max-md:hidden` keeps the GSAP-driven inner display:none on mobile.
          This element carries the real `mockup-inner-N`.

          `lg:translate-x-6` matches SourcePrep's desktop nudge (without it the
          hybrid desktop sat 24px left of it, a visible sideways jump between
          panels). It belongs on this STAGE, not on <DesktopFrame>: nudging the
          frame inside the clip pushed 24px of its right edge into the
          overflow-hidden and cropped the screenshot. Nothing clips the stage
          but the card, which has ~45px of room. */}
      <div className="max-md:hidden w-full md:h-[min(600px,68vh)] md:overflow-hidden md:relative lg:translate-x-6">
        <div className={`${innerClass} flex flex-col md:h-[200%] w-full`}>
          {/* State 1: the kiosk tablet, centered in its cell. */}
          <div className="md:h-1/2 w-full flex items-center justify-center">
            <VoiceModePlate className="w-[405px] max-w-full" />
          </div>
          {/* State 2: 1 desktop (desktop-browser template, static). Same
              <DesktopFrame> chrome + same `w-[110%]` width class as SourcePrep;
              the flex-row cell flex-clamps it to the cell width, so it renders
              at the same size as SourcePrep's desktop. The lg nudge is on the
              stage above, never here. */}
          <div className="md:h-1/2 w-full flex items-center justify-center">
            <DesktopFrame title={desktop.title} className="w-[110%]" hideChrome={desktop.hideChrome}>
              {desktopContent(desktop)}
            </DesktopFrame>
          </div>
        </div>
      </div>
    </div>
  );
}