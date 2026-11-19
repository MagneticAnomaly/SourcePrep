// Shared phone frame for the dual-phone mockup variants. Both phones in a
// panel share the SAME `innerClass` (e.g. "mockup-inner-2") so GSAP's single
// inner-scroll target drives both phones in lockstep — matching the original
// hand-written JSX.
//
// `cellElements` is an array of { cellClass, content } where `content` is the
// already-rendered JSX for that cell (an <img> for dual-phone-image, a <p> +
// optional bar for dual-phone-placeholder). The variant owns cell content;
// PhoneFrame owns the frame chrome + the inner scroll container.

export default function PhoneFrame({ innerClass, cellElements, staggered }) {
  // Mobile: phones are percentage-width + aspect-driven so the PAIR's outer
  // edges align exactly with the card's text column at any viewport width
  // (46.5%*2 + gap-5 ≈ 100%). Scale transforms can't do this — they leave
  // the layout box bigger than the visual.
  //
  // 6/13 (= 9/19.5) is the modern iPhone ratio, and it belongs on the SCREEN,
  // not on this outer frame. It used to sit on the frame, with the screen
  // taking whatever height was left over (`flex-1`) — but the bezel is a FIXED
  // px pad (p-2.5 / md:p-3), so subtracting it from both axes of a 6/13 box
  // leaves a screen that is proportionally TALLER than 6/13 (0.423 mobile,
  // 0.433 at md+). `object-cover` then scaled the screenshots to height and
  // shaved 8.4% / 6.1% off their sides. Anchoring the ratio to the screen and
  // letting the frame's height follow (pad + screen) makes the bezel uniform
  // and the screenshots pixel-exact: Applivation's are 1290x2796 (0.4614) and
  // HomeColab's 1206x2622 (0.4600), both within 0.3% of 6/13.
  const base = 'shrink-0 bg-void border border-white/15 rounded-[1.9rem] md:rounded-[3rem] p-2.5 md:p-3.5 relative shadow-[0_32px_80px_-15px_rgba(0,0,0,0.92),0_0_1px_1px_rgba(255,255,255,0.08)] flex flex-col w-[46.5%] md:w-[min(256px,calc((100dvh-250px)*0.45))] lg:w-[min(284px,calc((100dvh-250px)*0.45))] xl:w-[min(296px,calc((100dvh-250px)*0.45))]';
  const phoneClass = staggered ? `${base} md:translate-y-12 z-10` : `${base} z-20`;
  return (
    <div className={phoneClass}>
      <div className="w-12 md:w-16 h-2 bg-white/20 rounded-full mx-auto mb-2 md:mb-4 absolute top-3 md:top-5 left-1/2 -translate-x-1/2 z-30" />
      <div className="w-full aspect-[6/13] rounded-[1.3rem] md:rounded-[1.85rem] overflow-hidden relative">
        <div className={`${innerClass} flex flex-col h-[200%] w-full`}>
          {cellElements.map((el, i) => (
            <div key={i} className={el.cellClass}>
              {el.content}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}