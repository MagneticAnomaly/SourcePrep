import React from 'react';
import { panels } from './panels-data';
import Panel from './Panel';

// Portfolio section. Maps the `panels` array to <Panel> components on one
// shared stage. The GSAP timeline lives in App.jsx (it shares the Ceres
// camera math) and targets .panel-text-N / .panel-device-N / .mockup-* by
// class — those selectors resolve across module boundaries because the
// useGSAP scope (appContainer) contains this rendered tree.
//
// Layout contract:
//
//   Every project occupies the SAME place and they swap by fading. Nothing
//   is parked off-screen, so nothing can travel under the ScrollHUD rail.
//
//   Stack            One grid cell holds every panel; each panel is a column
//                    of text then device. The device takes the height left
//                    over and sizes itself to that box.
//   Split            Panels flatten (`md:split:contents`) into a two-column grid:
//                    all text blocks share one cell, all devices the other.
//                    The text row is `auto`, so it is as tall as the longest
//                    project's copy; each block sits at the top of it, which
//                    keeps the icon and name at one fixed position for every
//                    project while the group stays vertically centred
//                    against the device.
//
//   `split` is the Tailwind variant defined in tailwind.config.js: desktop
//   widths, plus tablet widths when the window is short. Everything that
//   differs between the two layouts hangs off that one variant. It is always
//   written `md:split:` — see the ordering note in the config.
//
//   Gutters are the ScrollHUD rail's width on both sides once the viewport
//   has room (~1440px), so the stage is centred on the planet. Below that
//   the left gutter eases down to the wordmark's 24px rather than starving
//   the columns.
//
// Top spacing: wherever the copy can sit directly under the label (every
// stacked size, and a short side-by-side window), the section's top padding
// leaves about twice as much air below the label as there is between the
// label and the wordmark (~36px to the icon and ~40px to the project name,
// against ~20px, measured ink to ink). Any spare height beyond that is
// shared out by the panel's centring, never by letting the copy ride up
// against the label.
//
// Section title: a small label docked under the wordmark, on the wordmark's
// left edge, at every size. It is the section's <h2>. There is deliberately
// no large "PORTFOLIO" heading (and no "// OUR WORK" line over one): a big
// title floated between the wordmark and the stage at medium widths, and
// the ScrollHUD already names the section.

export default function Payloads() {
  return (
    <>
      <div id="gap-to-payloads" className="h-[150vh] pointer-events-none" />
      <section
        id="payloads"
        className="relative z-10 w-full h-[100dvh] overflow-hidden flex flex-col px-6 pt-[6.375rem] sm:pt-[6.625rem] sm:pr-[8.5rem] md:px-[8.5rem] md:pb-8 md:justify-center md:split:py-12 md:split:pr-[10.5rem] md:split:pl-[clamp(1.5rem,calc((100vw-1024px)*0.35+1.5rem),10.5rem)] md:split:short:pt-28 md:split:short:pb-6"
      >
        <div className="payloads-stage mx-auto w-full max-w-[440px] flex-1 min-h-0 grid grid-cols-[minmax(0,1fr)] grid-rows-[minmax(0,1fr)] md:max-w-[560px] md:flex-none md:h-[min(1000px,100%)] md:split:max-w-[1200px] md:split:h-[min(660px,100%)] md:split:[--text-w:clamp(20rem,30vw,27.5rem)] md:split:grid-cols-[var(--text-w)_minmax(0,1fr)] md:split:grid-rows-[minmax(0,1fr)_auto_minmax(0,1fr)] md:split:gap-x-[clamp(2.5rem,4vw,4.5rem)] hd:split:h-[min(720px,100%)]">

          {/* Legibility scrim. Static, so the scene behind the copy does not
              pulse when projects swap. Both forms fade to fully transparent
              before their own edge, so neither draws a shape over the planet.
              Stack: a full-width band, feathered top and bottom.
              Split: a pool behind the text cell only. Two crossed linear
              masks give it full strength across the whole text block and a
              wide feather beyond it; a radial gradient would already be
              half-faded where the line ends sit, which is exactly where the
              particle rings pass. It may run under the device (which paints
              over it) and off the left edge of the viewport. */}
          <div
            aria-hidden="true"
            className="pointer-events-none -z-10 absolute inset-0 bg-[linear-gradient(to_bottom,rgba(3,3,5,0)_0%,rgba(3,3,5,0.7)_11%,rgba(3,3,5,0.7)_76%,rgba(3,3,5,0)_100%)] md:split:relative md:split:inset-auto md:split:bg-none md:split:col-start-1 md:split:row-start-2"
          >
            <div className="hidden md:split:block absolute -inset-x-[45%] -inset-y-[45%] bg-[rgba(3,3,5,0.72)] [mask-image:linear-gradient(to_right,transparent,black_23%,black_77%,transparent),linear-gradient(to_bottom,transparent,black_23%,black_77%,transparent)] [mask-composite:intersect] [-webkit-mask-composite:source-in]" />
          </div>

          <h2 className="absolute left-6 top-14 sm:top-[3.75rem] font-mono text-xs tracking-[0.2em] text-titan uppercase">
            <span aria-hidden="true">// </span>Portfolio
          </h2>

          {panels.map((panel, index) => (
            <Panel key={panel.id} index={index} panel={panel} />
          ))}
        </div>
      </section>
    </>
  );
}
