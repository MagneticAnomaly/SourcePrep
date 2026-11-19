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
    <div className="w-full md:w-[58%] lg:w-[62%] xl:w-[64%] md:h-full relative max-md:min-h-0 max-md:flex-1 max-md:flex max-md:items-start max-md:justify-center">
      {/* Mobile (<768px): same 2-state vertical reveal as md+ — tablet first,
          then the desktop dashboard scrolls in during the inner-anim window. */}
      <div className="md:hidden w-full aspect-[20/21] overflow-hidden relative">
        <div className={`${innerClass} flex flex-col w-full h-[200%]`}>
          <div className="h-1/2 w-full flex items-start justify-center">
            <VoiceModePlate className="w-[69.75%]" />
          </div>
          <div className="h-1/2 w-full flex items-start justify-center">
            <DesktopFrame title={desktop.title} className="w-full" hideChrome={desktop.hideChrome}>
              {desktopContent(desktop)}
            </DesktopFrame>
          </div>
        </div>
      </div>

      {/* md+ (>=768px): the 2-state reveal. */}
      <div className="max-md:hidden w-full md:h-full md:overflow-hidden md:relative">
        <div className={`${innerClass} flex flex-col md:h-[200%] w-full`}>
          <div className="md:h-1/2 w-full flex items-center justify-center">
            <VoiceModePlate className="w-[min(460px,calc((100dvh-215px)*0.75))] xl:w-[min(480px,calc((100dvh-215px)*0.75))] max-w-full" />
          </div>
          <div className="md:h-1/2 w-full flex items-center justify-center">
            <DesktopFrame title={desktop.title} className="w-full md:max-w-[min(100%,calc((100dvh-210px)*1.349))]" hideChrome={desktop.hideChrome}>
              {desktopContent(desktop)}
            </DesktopFrame>
          </div>
        </div>
      </div>
    </div>
  );
}