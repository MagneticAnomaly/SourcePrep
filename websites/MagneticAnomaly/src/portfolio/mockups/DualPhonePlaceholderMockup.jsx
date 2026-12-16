// Dual-phone mockup with bespoke gradient/label/bar cells (DinnerVision,
// DebateHaus, and the placeholder 5th slot). Same phone frame as
// DualPhoneImageMockup; cells render a <p> label (with optional emoji span)
// and an optional bar div instead of an image.
// Reveal: pan-y (the inner slides upward inside each phone screen).
//
// Fills the panel's device slot; the phones are fitted to it by PHONE_WIDTH.

import PhoneFrame from './PhoneFrame';
import { PHONE_PAIR_GAP, PHONE_PAIR_PAD, SLOT_ALIGN } from './sizing';

function PlaceholderCell({ cell }) {
  return (
    <>
      <p className={cell.labelClass}>
        {cell.emoji && <span className="text-[20px] mb-2 drop-shadow-md">{cell.emoji}</span>}
        {cell.label}
      </p>
      {cell.barClass && <div className={cell.barClass} />}
    </>
  );
}

export default function DualPhonePlaceholderMockup({ innerClass, phones }) {
  const cellElements = (cells) =>
    cells.map((c) => ({
      cellClass: c.cellClass,
      content: <PlaceholderCell cell={c} />,
    }));

  return (
    <div className={`w-full h-full ${SLOT_ALIGN} ${PHONE_PAIR_GAP} ${PHONE_PAIR_PAD}`}>
      <PhoneFrame innerClass={innerClass} cellElements={cellElements(phones[0].cells)} />
      <PhoneFrame innerClass={innerClass} cellElements={cellElements(phones[1].cells)} staggered />
    </div>
  );
}
