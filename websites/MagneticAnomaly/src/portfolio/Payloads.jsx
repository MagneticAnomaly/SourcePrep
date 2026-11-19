import React, { useRef } from 'react';
import { panels } from './panels-data';
import Panel from './Panel';

// "PAYLOADS" portfolio section. Maps the `panels` array to <Panel> components.
// The GSAP timeline lives in App.jsx (it references ceresOrbit / ceresLookAt /
// globalCamera in App.jsx scope) and targets .app-panel-N / .mockup-inner-N
// by class — those selectors resolve across module boundaries because the
// useGSAP scope (appContainer) contains this rendered tree.

export default function Payloads() {
  const container = useRef();

  return (
    <>
      <div id="gap-to-payloads" className="h-[150vh] pointer-events-none" />
      <section id="payloads" ref={container} className="w-full h-[100dvh] flex flex-col justify-center pt-6 pb-6 md:pt-14 md:pb-6 relative z-10 max-md:justify-start max-md:pt-14 max-md:pb-3">

        {/* Header aligned to the same horizontal grid as the unboxed panels */}
        <div className="max-w-[1680px] w-full px-5 sm:px-8 md:pl-12 md:pr-28 lg:pl-16 lg:pr-36 xl:pl-20 xl:pr-44 mx-auto mb-3 md:mb-4 lg:mb-6 shrink-0 max-md:max-w-[440px]">
          <h3 className="font-mono text-xs lg:text-sm tracking-[0.2em] text-titan mb-1.5 uppercase hidden md:block">// OUR WORK</h3>
          <h2 className="font-sans font-bold text-3xl md:text-4xl lg:text-5xl uppercase tracking-wider text-ice hidden md:block leading-none">Portfolio</h2>
          <h3 className="font-mono text-xs tracking-[0.2em] text-titan mb-0 uppercase md:hidden">// PORTFOLIO</h3>
        </div>

        {/* Unboxed Portfolio Stage — expansive width with right-rail ScrollHUD clearance */}
        <div className="w-full mx-auto flex-1 flex flex-col min-h-0 justify-center">
          <div className="overflow-hidden w-full relative h-full flex-1 flex items-center">
            <div className="payloads-track relative w-full h-full md:h-[min(760px,calc(100dvh-175px))]">
              {panels.map((panel, index) => (
                <Panel key={panel.id} index={index} panel={panel} />
              ))}
            </div>
          </div>
        </div>
      </section>
    </>
  );
}