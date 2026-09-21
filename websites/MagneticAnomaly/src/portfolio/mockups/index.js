// Variant map: mockup.type string -> component. <Panel> looks up the variant
// here and renders it, passing `innerClass` + the spread mockup props.

import DesktopFrame from './DesktopFrame';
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

export { default as DesktopFrame } from './DesktopFrame';
export { default as DesktopBrowserMockup } from './DesktopBrowserMockup';
export { default as DualPhoneImageMockup } from './DualPhoneImageMockup';
export { default as DualPhonePlaceholderMockup } from './DualPhonePlaceholderMockup';
export { default as HybridDesktopPhonesMockup } from './HybridDesktopPhonesMockup';
export { default as TabletDesktopMockup } from './TabletDesktopMockup';