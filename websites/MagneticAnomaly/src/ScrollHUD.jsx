import React, { useEffect, useState } from 'react';
import { ScrollSmoother } from 'gsap/ScrollSmoother';
import { STOPS } from './stops';
import { panels } from './portfolio/panels-data';

// Right-rail stop navigation (Halbert ScrollHUD pattern) + brand wordmark.
// Replaces the old fixed-top Navbar entirely. Clicking a main dot fires
// point-to-point camera navigation in App.jsx; clicking a portfolio sub-dot
// smooth-scrolls within the payloads pin to that panel.
//
// The rail is desktop-only (hidden below sm:). The wordmark is its own fixed
// element OUTSIDE the rail's `hidden sm:flex` wrapper so phones keep the one
// piece of branding the old Navbar gave them. The wordmark is CENTERED at the
// very top of the page and docks to the top-left once the user scrolls past
// 50px — the same threshold and transition the pre-ScrollHUD Navbar used.
// The HUD rewrite accidentally froze it at the dock; this restores it.
//
// Sub-stops derive dynamically from `panels` (panels-data.js) — add/remove/
// reorder a project there and this nav follows automatically. Same source of
// truth as the carousel timeline and the footer SystemIndex.

function Wordmark() {
  // Lazy init reads the live scroll position before first paint, so a
  // refresh or deep link that lands mid-page never flashes the centered state.
  const [scrolled, setScrolled] = useState(() => window.scrollY > 50);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 50);
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  return (
    <div
      className={`fixed top-0 z-50 whitespace-nowrap transition-all duration-500 ${
        scrolled
          ? 'left-6' // docked left — the same 24px the px-6 padding used to give
          : 'left-1/2 -translate-x-1/2' // centered on load, slides left on scroll
      }`}
    >
      {/* The top padding lives on this inner element so the scroll-driven exit
          (st-wordmark-exit in App.jsx) can slide it off the top edge by its own
          height. GSAP writes its transform here, never on the outer element,
          whose transform and transition belong to the docking above. */}
      <div id="wordmark" className="pt-[max(1.5rem,env(safe-area-inset-top))]">
        <h1 className="font-sans font-bold text-sm sm:text-lg tracking-widest text-ice">
          MAGNETIC ANOMALY
        </h1>
      </div>
    </div>
  );
}

// Mobile navigation: a hamburger that fades in top-right once the wordmark
// has docked left (same >50px scroll threshold), opening a full-screen menu
// of the same STOPS the desktop rail navigates by — including the portfolio
// sub-stops while Portfolio is the active stop. Selection closes the menu and
// fires the identical pointToPointNavigate / navigateToPanel callbacks.
function MobileNav({ currentStop, activePanel, onSelectStop, onSelectPanel }) {
  const [open, setOpen] = useState(false);
  const [scrolled, setScrolled] = useState(() => window.scrollY > 50);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 50);
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  useEffect(() => {
    if (!open) return;
    const onKey = (e) => { if (e.key === 'Escape') setOpen(false); };
    document.addEventListener('keydown', onKey);
    // Scroll lock: the ScrollSmoother is the scroller — pause it; overflow on
    // html/body kept as belt-and-suspenders for any native scroller fallback.
    const sm = ScrollSmoother.get();
    if (sm) sm.paused(true);
    document.documentElement.style.overflow = 'hidden';
    document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', onKey);
      if (sm) sm.paused(false);
      document.documentElement.style.overflow = '';
      document.body.style.overflow = '';
    };
  }, [open]);

  const goStop = (i) => { setOpen(false); onSelectStop(i); };
  const goPanel = (p) => { setOpen(false); onSelectPanel(p); };

  return (
    <div className="sm:hidden">
      {/* Toggle — two bars that cross into an X */}
      <button
        aria-label={open ? 'Close menu' : 'Open menu'}
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        style={{ top: 'max(0.9rem, env(safe-area-inset-top))' }}
        className={`fixed right-6 z-[70] w-10 h-10 transition-all duration-500 ${
          scrolled || open ? 'opacity-100 pointer-events-auto' : 'opacity-0 pointer-events-none'
        }`}
      >
        <span
          className={`absolute left-1/2 block w-5 h-0.5 bg-ice -translate-x-1/2 transition-all duration-300 ${
            open ? 'top-1/2 -translate-y-1/2 rotate-45' : 'top-[calc(50%-4px)]'
          }`}
        />
        <span
          className={`absolute left-1/2 block w-5 h-0.5 bg-ice -translate-x-1/2 transition-all duration-300 ${
            open ? 'top-1/2 -translate-y-1/2 -rotate-45' : 'top-[calc(50%+3px)]'
          }`}
        />
      </button>

      {/* Overlay menu — tap the dim to close */}
      <div
        aria-hidden={!open}
        onClick={() => setOpen(false)}
        style={{ touchAction: 'none', overscrollBehavior: 'contain' }}
        className={`fixed inset-0 z-[60] bg-void/85 backdrop-blur-md transition-opacity duration-300 flex items-center justify-center ${
          open ? 'opacity-100 pointer-events-auto' : 'opacity-0 pointer-events-none'
        }`}
      >
        <nav
          aria-label="Stop menu"
          className="flex flex-col items-center space-y-6"
          onClick={(e) => e.stopPropagation()}
        >
          {STOPS.map((stop, i) => {
            const isActive = currentStop === i;
            const showSubStops = Boolean(stop.expandable) && isActive;
            return (
              <React.Fragment key={stop.id}>
                <button
                  onClick={() => goStop(i)}
                  aria-current={isActive ? 'true' : undefined}
                  style={{ transitionDelay: open ? `${i * 45}ms` : '0ms' }}
                  className={`font-sans font-bold text-2xl tracking-widest transition-all duration-300 ${
                    open ? 'opacity-100 translate-y-0' : 'opacity-0 translate-y-3'
                  } ${isActive ? 'text-titan' : 'text-ice/80'}`}
                >
                  {stop.name}
                </button>
                {showSubStops && (
                  <div className="flex flex-col items-center space-y-3 -mt-2">
                    {panels.map((panel, panelIndex) => (
                      <button
                        key={panel.id}
                        onClick={() => goPanel(panelIndex)}
                        aria-current={activePanel === panelIndex ? 'true' : undefined}
                        className={`font-mono text-sm tracking-widest transition-all duration-300 ${
                          open ? 'opacity-100' : 'opacity-0'
                        } ${activePanel === panelIndex ? 'text-titan' : 'text-telemetry'}`}
                      >
                        {panel.name}
                      </button>
                    ))}
                  </div>
                )}
              </React.Fragment>
            );
          })}
        </nav>
      </div>
    </div>
  );
}

export function ScrollHUD({ currentStop, activePanel, onSelectStop, onSelectPanel }) {
  return (
    <>
      <Wordmark />
      <MobileNav
        currentStop={currentStop}
        activePanel={activePanel}
        onSelectStop={onSelectStop}
        onSelectPanel={onSelectPanel}
      />
      <nav
        aria-label="Stop navigation"
        style={{ paddingRight: 'env(safe-area-inset-right)' }}
        className="fixed right-6 top-1/2 -translate-y-1/2 z-30 font-mono select-none hidden sm:flex flex-col items-end space-y-3"
      >
        {STOPS.map((stop, i) => {
          const isActive = currentStop === i;
          const isExpanded = Boolean(stop.expandable) && isActive;
          // Single-fill ownership: an expandable stop (Portfolio) only owns
          // the orange fill while no panel is selected — i.e. during the
          // transition flying TO it. Once a panel is active, the fill belongs
          // to that sub-dot and the group dot becomes a hollow titan ring.
          const isFilled = isActive && (!stop.expandable || activePanel === null);
          const isGroupActive = isExpanded && activePanel !== null;
          return (
            <div key={stop.id} className="flex flex-col items-end">
              <button
                onClick={() => onSelectStop(i)}
                aria-current={isActive ? 'true' : undefined}
                className={`group flex items-center space-x-3 cursor-pointer ${
                  isActive ? 'text-titan' : 'text-telemetry'
                }`}
              >
                <span
                  className={`text-[11px] font-bold tracking-wider transition-opacity px-2 py-0.5 ${
                    isActive ? 'opacity-100' : 'opacity-0 group-hover:opacity-100'
                  }`}
                >
                  {stop.name}
                </span>
                <span
                  className={`w-2.5 h-2.5 rounded-full border transition-all duration-300 ${
                    isFilled
                      ? 'bg-titan border-titan scale-125 shadow-[0_0_8px_rgba(229,141,87,0.6)]'
                      : isGroupActive
                        ? 'bg-transparent border-titan'
                        : 'bg-transparent border-white/30 group-hover:scale-110 group-hover:border-telemetry'
                  }`}
                />
              </button>

              {stop.expandable && (
                <div
                  aria-hidden={!isExpanded}
                  className={`overflow-hidden transition-all duration-300 ease-out ${
                    isExpanded ? '' : 'pointer-events-none'
                  }`}
                  style={{
                    maxHeight: isExpanded ? `${panels.length * 32 + 12}px` : '0px',
                    opacity: isExpanded ? 1 : 0,
                  }}
                >
                  <div className="flex flex-col items-end space-y-2.5 pt-2.5 mr-1">
                    {panels.map((panel, panelIndex) => {
                      const isActivePanel = isExpanded && activePanel === panelIndex;
                      return (
                        <button
                          key={panel.id}
                          onClick={() => onSelectPanel(panelIndex)}
                          aria-current={isActivePanel ? 'true' : undefined}
                          className={`group flex items-center space-x-3 cursor-pointer ${
                            isActivePanel ? 'text-titan' : 'text-telemetry'
                          }`}
                        >
                          <span
                            className={`text-[10px] px-2 py-0.5 transition-colors ${
                              isActivePanel ? 'text-titan' : 'text-telemetry group-hover:text-ice'
                            }`}
                          >
                            {panel.name}
                          </span>
                          <span
                            className={`w-2 h-2 rounded-full border transition-all duration-300 ${
                              isActivePanel
                                ? 'bg-titan border-titan shadow-[0_0_6px_rgba(229,141,87,0.5)]'
                                : 'bg-transparent border-white/25 group-hover:scale-110 group-hover:border-telemetry'
                            }`}
                          />
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </nav>
    </>
  );
}

export default ScrollHUD;
