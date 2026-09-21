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
  // the layout box bigger than the visual. Bottom may crop on ultra-small
  // devices; accepted (never wider than the text above it).
  const base = 'shrink-0 bg-void border border-white/10 rounded-[1.9rem] md:rounded-[3rem] p-2.5 md:p-3 relative shadow-[0_20px_60px_-15px_rgba(0,0,0,0.8)] flex flex-col w-[46.5%] aspect-[6/13] md:w-[240px] md:h-[520px] md:aspect-auto';
  const phoneClass = staggered ? `${base} md:translate-y-16 z-10` : `${base} z-20`;
  return (
    <div className={phoneClass}>
      <div className="w-12 md:w-16 h-2 bg-white/20 rounded-full mx-auto mb-2 md:mb-4 absolute top-3 md:top-5 left-1/2 -translate-x-1/2 z-30" />
      <div className="flex-1 rounded-[1.3rem] md:rounded-[1.75rem] overflow-hidden relative">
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