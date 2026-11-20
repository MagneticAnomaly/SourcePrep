// Hybrid mockup for Halbert. Two devices take turns in the same spot — the
// tablet-first counterpart of HybridDesktopPhonesMockup:
//
//   State A = one tablet    (the vendored Halbert Voice Mode plate — a single
//                            screen, animated in place by the audio-reactive
//                            mark; it carries no inner scroll).
//   State B = one desktop   (static — SourcePrep's frame). Shared
//                            <DesktopFrame> at DESKTOP_WIDTH, so it is the
//                            same size as SourcePrep's. Ships with a branded
//                            placeholder; adding {src, alt} to the desktop
//                            screen in panels-data.js swaps in the real
//                            Tauri/web app screenshot — a data-only change.
//
// Reveal: swap — the timeline cross-fades A out and B in (see `mockupReveal`
// in index.js, and HybridDesktopPhonesMockup for why it is not a slide).
//
// Sizing: `.voice-plate` is aspect-3/4 and the device inside is a true scale
// model fitted by a single CSS scale, so it never reflows at any width.
// TABLET_WIDTH fits it to the device slot.

import DesktopFrame from './DesktopFrame';
import VoiceModePlate from './halbert/VoiceModePlate';
import { DESKTOP_WIDTH, SLOT_ALIGN, TABLET_WIDTH } from './sizing';

// One desktop screen -> the content for <DesktopFrame> (image or branded
// placeholder).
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

export default function TabletDesktopMockup({ stateAClass, stateBClass, desktop }) {
  return (
    <div className="relative w-full h-full">
      <div className={`${stateAClass} absolute inset-0 ${SLOT_ALIGN}`}>
        <VoiceModePlate className={`shrink-0 ${TABLET_WIDTH}`} />
      </div>
      <div className={`${stateBClass} absolute inset-0 ${SLOT_ALIGN}`}>
        <DesktopFrame title={desktop.title} className={DESKTOP_WIDTH} hideChrome={desktop.hideChrome}>
          {desktopContent(desktop)}
        </DesktopFrame>
      </div>
    </div>
  );
}
