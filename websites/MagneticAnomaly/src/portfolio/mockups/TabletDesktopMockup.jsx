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
// Responsive: the 2-state reveal runs on md+ only. On mobile the stage is too
// narrow for the reveal, so the tablet shows statically (the same choice the
// phones hybrid makes: state 1 only, no desktop). The animated `mockup-inner-N`
// element is `display:none` on mobile, so GSAP's yPercent tween is harmless
// there.
//
// Sizing: the tablet frame is width-driven (aspect 3/4, 405px -> 540px tall,
// centered in the 600px state cell; `max-w-full` lets it flex-clamp on narrow
// md columns — the plate's fit-to-width scale handles the rest, which is
// exactly what the true-scale-model was built for).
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
    <div className="w-full lg:w-7/12 scale-[0.85] sm:scale-90 md:scale-100 origin-top relative max-md:h-auto max-md:flex-1 max-md:flex max-md:items-start max-md:justify-center md:h-[min(600px,68vh)]">
      {/* Mobile (<768px): same 2-state vertical reveal as md+ — tablet first,
          then the desktop dashboard scrolls in during the inner-anim window.
          The plate is a FIXED 300px device (not width-driven like the phone
          frames), so a fixed 420px clip is correct here; state-1 is
          top-anchored like the dual-phone variants (air below the device,
          never above it). Both breakpoint copies carry `innerClass`; the
          hidden one animating invisibly is harmless. */}
      <div className="md:hidden w-[300px] max-w-full mx-auto h-[420px] overflow-hidden relative">
        <div className={`${innerClass} flex flex-col w-full h-[200%]`}>
          <div className="h-1/2 w-full flex items-start justify-center">
            <VoiceModePlate className="w-[300px] max-w-full" />
          </div>
          <div className="h-1/2 w-full flex items-center justify-center">
            <DesktopFrame title={desktop.title} className="w-full" hideChrome={desktop.hideChrome}>
              {desktopContent(desktop)}
            </DesktopFrame>
          </div>
        </div>
      </div>

      {/* md+ (>=768px): the 2-state reveal. Same clip + inner structure as
          the phones hybrid: `overflow-hidden` clips the off-screen state,
          `max-md:hidden` keeps the GSAP-driven inner display:none on mobile.
          This element carries the real `mockup-inner-N`. */}
      <div className="max-md:hidden w-full md:h-[min(600px,68vh)] md:overflow-hidden md:relative">
        <div className={`${innerClass} flex flex-col md:h-[200%] w-full`}>
          {/* State 1: the kiosk tablet, centered in its cell. */}
          <div className="md:h-1/2 w-full flex items-center justify-center">
            <VoiceModePlate className="w-[405px] max-w-full" />
          </div>
          {/* State 2: 1 desktop (desktop-browser template, static). Same
              <DesktopFrame> chrome + same `w-[110%]` width class as SourcePrep;
              the flex-row cell flex-clamps it to the cell width, so it renders
              at the same size as SourcePrep's desktop. */}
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