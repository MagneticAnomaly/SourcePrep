// Shared desktop browser frame — the chrome every desktop mockup uses.
//
// This is the desktop-side counterpart of PhoneFrame: the frame (border,
// rounded corners, shadow, top bar with 3 dots + title, fixed
// `aspect-[1078/799]` proportions) and a content area. The proportions live
// here so every variant that shows a desktop renders the SAME shape.
//
// What this does NOT own: the WIDTH. Callers pass DESKTOP_WIDTH (sizing.js)
// via `className`, which fits the frame to the panel's device slot — so the
// desktop in SourcePrep's panel and the desktop state of the hybrids are the
// same size by construction.
//
// Pass the content (a 2-screen xPercent inner for the desktop-browser variant,
// a single static screen for a hybrid's desktop state, or a placeholder) as
// `children`.

export default function DesktopFrame({ title, children, className = '', hideChrome = false }) {
  return (
    <div className={`aspect-[1078/799] shrink-0 bg-void border border-white/15 rounded-xl md:rounded-2xl shadow-[0_32px_90px_-15px_rgba(0,0,0,0.92),0_0_1px_1px_rgba(255,255,255,0.08)] relative overflow-hidden flex flex-col ${className}`}>
      {!hideChrome && (
        <div className="h-6 md:h-7 border-b border-white/10 bg-[#0A0B10] flex items-center px-3 space-x-1.5 z-10 relative">
          <div className="w-2.5 h-2.5 rounded-full bg-white/25" />
          <div className="w-2.5 h-2.5 rounded-full bg-white/25" />
          <div className="w-2.5 h-2.5 rounded-full bg-white/25" />
          <span className="ml-4 font-mono text-[10px] text-white/40 tracking-widest">{title}</span>
        </div>
      )}
      {/* Content area — variant supplies the inner / screen / placeholder. */}
      <div className={`relative overflow-hidden bg-gradient-to-br from-void to-white/5 ${hideChrome ? 'h-full' : 'flex-1'}`}>
        {children}
      </div>
    </div>
  );
}
