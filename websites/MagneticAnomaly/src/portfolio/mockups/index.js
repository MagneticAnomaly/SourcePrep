// Variant map: mockup.type string -> component. <Panel> looks up the variant
// here and renders it inside the panel's device slot, passing the timeline
// class names + the spread mockup props.

import DesktopBrowserMockup from './DesktopBrowserMockup';
import DualPhoneImageMockup from './DualPhoneImageMockup';
import DualPhonePlaceholderMockup from './DualPhonePlaceholderMockup';
import HybridDesktopPhonesMockup from './HybridDesktopPhonesMockup';
import TabletDesktopMockup from './TabletDesktopMockup';

export const mockupVariants = {
  'desktop-browser': DesktopBrowserMockup,
  'dual-phone-image': DualPhoneImageMockup,
  'dual-phone-placeholder': DualPhonePlaceholderMockup,
  'hybrid-desktop-phones': HybridDesktopPhonesMockup,
  'hybrid-tablet-desktop': TabletDesktopMockup,
};

// How each variant shows its second screen while its project is on stage.
// The App.jsx timeline reads this instead of branching on type names:
//   pan-x  `.mockup-inner-N` slides sideways inside the device screen
//   pan-y  `.mockup-inner-N` slides upward inside the device screen
//   swap   `.mockup-state-a-N` hands over to `.mockup-state-b-N`, two
//          different devices that cross-fade in the same spot
// A new variant needs an entry here or its second screen never appears.
export const mockupReveal = {
  'desktop-browser': 'pan-x',
  'dual-phone-image': 'pan-y',
  'dual-phone-placeholder': 'pan-y',
  'hybrid-desktop-phones': 'swap',
  'hybrid-tablet-desktop': 'swap',
};

export { default as DesktopFrame } from './DesktopFrame';
export { default as DesktopBrowserMockup } from './DesktopBrowserMockup';
export { default as DualPhoneImageMockup } from './DualPhoneImageMockup';
export { default as DualPhonePlaceholderMockup } from './DualPhonePlaceholderMockup';
export { default as HybridDesktopPhonesMockup } from './HybridDesktopPhonesMockup';
export { default as TabletDesktopMockup } from './TabletDesktopMockup';
