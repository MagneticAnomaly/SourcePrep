// Hybrid mockup for apps that are BOTH mobile AND desktop (Applivation: Mac
// app + Safari extension AND iOS/iPadOS app). Two devices take turns in the
// same spot:
//
//   State A = a pair of phones   (static — the first state of HomeColab /
//                                 DebateHaus). Shared <PhoneFrame>.
//   State B = one desktop        (static — SourcePrep's frame). Shared
//                                 <DesktopFrame> at DESKTOP_WIDTH, so it is
//                                 the same size as SourcePrep's.
//
// Reveal: swap. The two states are stacked on the device slot and the
// timeline cross-fades A out and B in (see `mockupReveal`, index.js). They
// used to be two halves of one tall strip that slid upward through a clip
// box; without a card around it, that clip sliced the devices off against
// nothing, so the hand-over is a fade like the project-to-project one.
//
// 3 screenshots total: 2 phone (state A) + 1 desktop (state B). Each screen
// is graceful: an <img> when {src, alt} is supplied, else a branded
// placeholder ({label, emoji, labelClass}). Adding src to a screen swaps it
// to the real screenshot (data-only change in panels-data.js).

import PhoneFrame from './PhoneFrame';
import DesktopFrame from './DesktopFrame';
import { DESKTOP_WIDTH, PHONE_PAIR_GAP, PHONE_PAIR_PAD, SLOT_ALIGN } from './sizing';

// The phones here are static, so their screens must not pick up the
// timeline's `mockup-inner-N` pan. PhoneFrame still needs a class to render.
const STATIC_INNER = 'hybrid-static-inner';

// One phone screen -> a single PhoneFrame cell (image or branded placeholder).
const phoneCell = (s) => {
  if (s.src) {
    return {
      cellClass: 'h-1/2 w-full flex items-center justify-center bg-void',
      content: <img src={s.src} alt={s.alt} className="w-full h-full object-cover" />,
    };
  }
  return {
    cellClass: `h-1/2 w-full flex flex-col items-center justify-center p-4 ${s.cellClass || 'bg-gradient-to-t from-void to-[#0a1830]'}`,
    content: (
      <>
        {s.emoji && <span className="text-[20px] mb-2 drop-shadow-md">{s.emoji}</span>}
        <p className={s.labelClass}>{s.label}</p>
      </>
    ),
  };
};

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

export default function HybridDesktopPhonesMockup({ stateAClass, stateBClass, desktop, phones }) {
  const [p1, p2] = phones;

  return (
    <div className="relative w-full h-full">
      <div className={`${stateAClass} absolute inset-0 ${SLOT_ALIGN} ${PHONE_PAIR_GAP} ${PHONE_PAIR_PAD}`}>
        <PhoneFrame innerClass={STATIC_INNER} cellElements={[phoneCell(p1)]} />
        <PhoneFrame innerClass={STATIC_INNER} cellElements={[phoneCell(p2)]} staggered />
      </div>
      <div className={`${stateBClass} absolute inset-0 ${SLOT_ALIGN}`}>
        <DesktopFrame title={desktop.title} className={DESKTOP_WIDTH} hideChrome={desktop.hideChrome}>
          {desktopContent(desktop)}
        </DesktopFrame>
      </div>
    </div>
  );
}
