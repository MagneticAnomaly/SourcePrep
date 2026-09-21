// Hybrid mockup that COMPOSES the two existing templates as the two states of
// one reveal — for apps that are BOTH mobile AND desktop (Applivation: Mac app
// + Safari extension AND iOS/iPadOS app).
//
//   State 1 = a set of 2 phones   (the dual-phone template, static — exactly
//                                  like the first state of HomeColab /
//                                  DinnerVision / DebateHaus). Uses the shared
//                                  <PhoneFrame>.
//   State 2 = 1 desktop browser    (the desktop-browser template, static —
//                                  exactly like SourcePrep's frame). Uses the
//                                  shared <DesktopFrame>, so the desktop is
//                                  the SAME SIZE as SourcePrep's by
//                                  construction (no bespoke frame, no drift).
//
// The single yPercent inner-anim reveals state 2, the same reveal mechanism the
// dual-phone variants use (just with a desktop as the second state instead of
// a second phone set). The timeline axis logic is unchanged — any type that
// isn't 'desktop-browser' gets yPercent — so no App.jsx edit is needed.
//
// 3 screenshots total: 2 phone (state 1) + 1 desktop (state 2). Each screen is
// graceful: an <img> when {src, alt} is supplied, else a branded placeholder
// ({label, emoji, labelClass}). Ships now with placeholders; adding src to a
// screen swaps it to the real screenshot (data-only change in panels-data.js).
//
// Responsive: the 2-state reveal runs at BOTH sizes, as two sibling copies —
// `md:hidden` (mobile) and `max-md:hidden` (md+) — because the stage geometry
// differs. Both carry `innerClass`; the display:none one animating invisibly
// is harmless.
//
// Sizing note: the reveal's vertical clip lives on a `w-full` container (the
// same width as the column, 100% — NOT 110%). The desktop inside is
// `w-[110%]` (the SAME width class SourcePrep passes to <DesktopFrame>), and
// because the state-2 cell is a flex row (`flex items-center justify-center`),
// the `w-[110%]` desktop flex-shrinks to the cell width — exactly the same
// flex-clamp that makes SourcePrep's `w-[110%]` desktop render at the column
// width. Net: same <DesktopFrame>, same `w-[110%]` width class, same
// flex-clamp behavior -> identical rendered size.
//
// SourcePrep's desktop also carries a `lg:translate-x-6` nudge, and without it
// the hybrid desktops sat 24px left of SourcePrep's — visible as a sideways
// jump when the panels swipe past each other. The nudge lives on the md+ STAGE
// here, NOT on <DesktopFrame>: the stage's overflow-hidden (required for the
// vertical reveal) has no counterpart in SourcePrep's plain column, so nudging
// the frame *inside* the clip pushed 24px of its right edge into that clip and
// shaved it off the screenshot. Translating the stage moves the frame with it
// and nothing clips the stage but the card, which has ~45px of room. State 1
// rides along, which is what keeps the whole column visually consistent.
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

import PhoneFrame from './PhoneFrame';
import DesktopFrame from './DesktopFrame';

// Benign innerClass for the static phones — GSAP must NOT animate the phones'
// own inners (only the hybrid's outer 2-state inner carries the real
// `mockup-inner-N` and animates). PhoneFrame still gets a class so its frame
// chrome renders identically to the dual-phone variants.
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

export default function HybridDesktopPhonesMockup({ innerClass, desktop, phones }) {
  const [p1, p2] = phones;
  const c1 = [phoneCell(p1)];
  const c2 = [phoneCell(p2)];

  return (
    <div className="w-full lg:w-7/12 sm:scale-75 md:scale-100 relative max-md:min-h-0 max-md:flex-1 max-md:flex max-md:items-start max-md:justify-center md:h-[min(600px,68vh)]">
      {/* Mobile (<768px): same 2-state vertical reveal as md+. Clip height is
          ASPECT-DRIVEN (20/21 = width x 1.05) because the phones are
          width-driven — a fixed clip either cropped their tops (Plus/Max
          widths) or pooled air oddly. Since PhoneFrame moved its 6/13 ratio
          onto the screen, a phone stands ~0.93 x the column width, so 1.05
          leaves ~40px of slack under the pair rather than the ~15px it was
          first tuned for. That slack is harmless — state 2's desktop is
          top-anchored in its own cell and does not move — so the ratio stays
          as-is instead of chasing a magic number that only holds at one
          width. Phones are TOP-anchored like the dual-phone variants; air
          lives below them, nothing above. */}
      <div className="md:hidden w-full aspect-[20/21] overflow-hidden relative">
        <div className={`${innerClass} flex flex-col w-full h-[200%]`}>
          <div className="h-1/2 w-full flex items-start justify-center gap-5">
            <PhoneFrame innerClass={STATIC_INNER} cellElements={c1} />
            <PhoneFrame innerClass={STATIC_INNER} cellElements={c2} staggered />
          </div>
          {/* State 2: the desktop, TOP-anchored — the same place SourcePrep's
              desktop sits (a direct child of a `max-md:items-start` column,
              flush with the column top). `items-center` here centred a 240px
              desktop inside a 340px state cell sized for the PHONES, which
              read as the desktop "sitting low"; the slack belongs below it,
              exactly as it does on the SourcePrep panel. */}
          <div className="h-1/2 w-full flex items-start justify-center">
            <DesktopFrame title={desktop.title} className="w-[108%]" hideChrome={desktop.hideChrome}>
              {desktopContent(desktop)}
            </DesktopFrame>
          </div>
        </div>
      </div>

      {/* md+ (>=768px): the 2-state reveal.
          - The clip container is `w-full` (the column). The desktop inside is
            `w-[110%]` via <DesktopFrame> and flex-clamps back to the cell
            width, so it lands at SourcePrep's size. The vertical clip here is
            what hides the off-screen state.
          - `max-md:hidden` keeps it display:none on mobile so the yPercent
            tween is harmless there. This element carries the real
            `mockup-inner-N`; GSAP drives it. */}
      <div className="max-md:hidden w-full md:h-[min(600px,68vh)] md:overflow-hidden md:relative lg:translate-x-6">
        <div className={`${innerClass} flex flex-col md:h-[200%] w-full`}>
          {/* State 1: 2 phones (dual-phone template, static). `md:pb-16` lifts
              the pair 64px so the staggered phone 2 (md:translate-y-16) reaches
              the state bottom exactly — without it, the clip container's
              overflow-hidden (required for the reveal) would clip phone 2's
              lower 64px. */}
          <div className="md:h-1/2 w-full flex items-end justify-center gap-6 md:gap-10 md:pb-16">
            <PhoneFrame innerClass={STATIC_INNER} cellElements={c1} />
            <PhoneFrame innerClass={STATIC_INNER} cellElements={c2} staggered />
          </div>
          {/* State 2: 1 desktop (desktop-browser template, static). Same
              <DesktopFrame> chrome + same `w-[110%]` width class as SourcePrep;
              the flex-row cell flex-clamps it to the cell width, so it renders
              at the same size as SourcePrep's desktop. The `lg:translate-x-6`
              that aligns it with SourcePrep's is on the STAGE above, never
              here — see the header note. */}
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