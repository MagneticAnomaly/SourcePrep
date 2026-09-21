import React, { useEffect, useState } from 'react';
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
      className={`fixed top-0 z-50 whitespace-nowrap pt-[max(1.5rem,env(safe-area-inset-top))] transition-all duration-500 ${
        scrolled
          ? 'left-6' // docked left — the same 24px the px-6 padding used to give
          : 'left-1/2 -translate-x-1/2' // centered on load, slides left on scroll
      }`}
    >
      <h1 className="font-sans font-bold text-sm sm:text-lg tracking-widest text-ice">
        MAGNETIC ANOMALY
      </h1>
    </div>
  );
}

export function ScrollHUD({ currentStop, activePanel, onSelectStop, onSelectPanel }) {
  return (
    <>
      <Wordmark />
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
