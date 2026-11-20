// Desktop browser mockup (SourcePrep). One browser frame with a top bar +
// two side-by-side screenshot cells in a 200%-wide inner scroll container.
// Reveal: pan-x (the inner slides sideways inside the frame).
//
// Fills the panel's device slot; the frame is fitted to it by DESKTOP_WIDTH.

import DesktopFrame from './DesktopFrame';
import { DESKTOP_WIDTH, SLOT_ALIGN } from './sizing';

export default function DesktopBrowserMockup({ innerClass, title, screens }) {
  return (
    <div className={`w-full h-full ${SLOT_ALIGN}`}>
      <DesktopFrame title={title} className={DESKTOP_WIDTH}>
        <div className={`${innerClass} flex w-[200%] h-full`}>
          {screens.map((s, i) => (
            <div key={i} className="w-1/2 h-full flex items-center justify-center bg-void">
              <img src={s.src} alt={s.alt} className="w-full h-full object-cover" />
            </div>
          ))}
        </div>
      </DesktopFrame>
    </div>
  );
}
