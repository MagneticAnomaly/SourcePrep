// Dual-phone mockup with remote screenshot images (HomeColab). Two phone
// frames (the second staggered 48px lower from md up), each with two stacked
// image cells in a 200%-tall inner scroll container.
// Reveal: pan-y (the inner slides upward inside each phone screen).
//
// Fills the panel's device slot; the phones are fitted to it by PHONE_WIDTH.

import PhoneFrame from './PhoneFrame';
import { PHONE_PAIR_GAP, PHONE_PAIR_PAD, SLOT_ALIGN } from './sizing';

export default function DualPhoneImageMockup({ innerClass, phones }) {
  const cellElements = (cells) =>
    cells.map((c) => ({
      cellClass: c.cellClass,
      content: <img src={c.src} alt={c.alt} className="w-full h-full object-cover" />,
    }));

  return (
    <div className={`w-full h-full ${SLOT_ALIGN} ${PHONE_PAIR_GAP} ${PHONE_PAIR_PAD}`}>
      <PhoneFrame innerClass={innerClass} cellElements={cellElements(phones[0].cells)} />
      <PhoneFrame innerClass={innerClass} cellElements={cellElements(phones[1].cells)} staggered />
    </div>
  );
}
