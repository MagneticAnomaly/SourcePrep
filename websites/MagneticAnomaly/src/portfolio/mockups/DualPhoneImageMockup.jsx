// Dual-phone mockup with remote screenshot images (HomeColab). Two phone
// frames (phone 2 staggered md:translate-y-16), each with two stacked image
// cells in a 200%-tall inner scroll container. Inner anim is yPercent
// (vertical pan). Owns its entire mockup-column wrapper end-to-end.

import PhoneFrame from './PhoneFrame';

export default function DualPhoneImageMockup({ innerClass, phones }) {
  const cellElements = (cells) =>
    cells.map((c) => ({
      cellClass: c.cellClass,
      content: <img src={c.src} alt={c.alt} className="w-full h-full object-cover" />,
    }));

  return (
    <div className="w-full md:w-[58%] lg:w-[62%] xl:w-[64%] md:h-full relative flex items-center justify-center gap-5 md:gap-8 lg:gap-12 pb-[1em] md:pb-12 max-md:items-start max-md:min-h-0 max-md:mt-0 max-md:flex-1 max-md:h-auto">
      <PhoneFrame innerClass={innerClass} cellElements={cellElements(phones[0].cells)} />
      <PhoneFrame innerClass={innerClass} cellElements={cellElements(phones[1].cells)} staggered />
    </div>
  );
}