// Device sizes, expressed against the panel's device slot.
//
// <Panel> makes the slot a size container, so `cqw` / `cqh` here are 1% of
// the slot's width / height. Every device is sized from BOTH axes of that
// box, which is what keeps a device from overlapping the copy or running off
// the stage at any viewport — the earlier viewport-based caps
// (`calc((100dvh - 250px) * 0.45)`) had to guess how much room the header
// and copy would leave, and guessed wrong on tablets.
//
// Two regimes:
//
//   md and up  The device FITS the slot: min(width limit, height limit).
//
//   below md   The device is as wide as the old mobile layout made it, and
//              shrinks to fit the slot's height — but never below ~70% of
//              that width. On a very short phone it then runs off the bottom
//              of the screen rather than turning into a thumbnail.
//              clamp(floor, fit-to-height, normal width).
//
// The height terms carry each frame's fixed pixel parts (bezel padding, the
// second phone's stagger) outside the ratio so the fit is exact.

// 1078 / 799 desktop frame. 134.9cqh is the width at which it is exactly as
// tall as the slot.
export const DESKTOP_WIDTH =
  'w-[clamp(72cqw,calc(134.9cqh-16px),100cqw)] md:w-[min(100cqw,134.9cqh)]';

// 6 / 13 phone screen inside a fixed bezel (20px total below md, 28px above).
// Below md a pair spans the slot: 46.5cqw + 7cqw gap + 46.5cqw. From md the
// second phone hangs 48px lower, so that comes off the height budget too.
export const PHONE_WIDTH =
  'w-[clamp(32.5cqw,calc((100cqh-32px)*0.4615+20px),46.5cqw)] md:w-[min(calc((100cqw-2.5rem)/2),calc((100cqh-76px)*0.4615+28px),300px)]';
export const PHONE_PAIR_GAP = 'gap-[7cqw] md:gap-8 lg:gap-10';
// Balances the staggered phone so the PAIR is centred, not the first phone.
export const PHONE_PAIR_PAD = 'md:pb-12';

// 3 / 4 Halbert kiosk tablet. 69.75cqw is 1.5 phones wide, which lands it at
// a phone's height on mobile; 540px is the largest it reads well at.
export const TABLET_WIDTH =
  'w-[clamp(49cqw,calc(75cqh-9px),69.75cqw)] md:w-[min(100cqw,75cqh,540px)]';

// Where a device sits in the slot. Stacked, it hangs directly under the
// copy, so the gap between the two is the same for every project whatever
// the device's height. Side by side (`split:`, see tailwind.config.js) it is
// centred against the copy.
export const SLOT_ALIGN = 'flex justify-center items-start md:split:items-center';
