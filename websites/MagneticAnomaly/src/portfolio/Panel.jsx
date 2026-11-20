import React from 'react';
import { ExternalLink } from 'lucide-react';
import { mockupVariants } from './mockups';
import { SLOT_BASIS } from './mockups/sizing';

// One portfolio project: a text block and a device slot. No card — the
// project sits directly on the scene (see Payloads.jsx for the stage grid
// and the legibility scrim behind the copy).
//
// `index` is 0-based; every class the App.jsx timeline targets is derived
// here in ONE place (the off-by-one guard):
//   panel-text-N    text block; its `.panel-stagger` children fade in order
//   panel-device-N  device slot; fades as one piece, a beat after the text
//   mockup-inner-N  the pan inside a device screen (phones, desktop browser)
//   mockup-state-a-N / mockup-state-b-N
//                   the two devices a hybrid mockup swaps between
//
// The device slot is a size container (`container-type: size`): every mockup
// sizes its device in cqw/cqh against this box, so a device can never
// outgrow the space the layout gives it, at any viewport. The slot is the
// same for every variant — a variant only decides what goes in it.
//
// Stacked on a phone (below md) the panel is a column — copy, then device —
// centred in the height the section has left. The slot is as tall as its
// device (SLOT_BASIS) and is the only thing allowed to shrink, so on a short
// screen the device gets smaller and the copy keeps its place; on a tall one
// the spare height is split above and below the group. The `::after` spacer
// weights that split: the label above already holds ~36px clear of the
// copy, and the spacer puts a little more than that under the device, so
// the group rests slightly ABOVE the midpoint between label and bottom edge
// (dead centre read as sagging). It gives its height back first (shrink
// 100) the moment the screen is too short to afford it.
//
// Every panel is stacked on the same spot, so the wrappers must not swallow
// clicks meant for the visible project underneath: wrappers are
// `pointer-events-none`, the animated children opt back in, and GSAP's
// autoAlpha (visibility: hidden) takes hidden projects out of hit-testing
// and the accessibility tree.

export default function Panel({ index, panel }) {
  const N = index + 1;
  const Variant = mockupVariants[panel.mockup.type];
  const mockupClasses = {
    innerClass: `mockup-inner-${N}`,
    stateAClass: `mockup-state-a-${N}`,
    stateBClass: `mockup-state-b-${N}`,
  };
  const item = 'panel-stagger pointer-events-auto';

  return (
    <article
      aria-label={panel.name}
      className={`app-panel-${N} col-start-1 row-start-1 min-h-0 flex flex-col justify-center gap-4 md:gap-7 pointer-events-none [container-type:inline-size] max-md:after:content-[''] max-md:after:block max-md:after:-mt-4 max-md:after:basis-[48px] max-md:after:shrink-[100] md:split:contents`}
    >
      <div className={`panel-text-${N} shrink-0 pointer-events-none [text-shadow:0_1px_14px_rgba(3,3,5,0.9)] md:split:col-start-1 md:split:row-start-2 md:split:self-start`}>

        <div className={`${item} flex items-center justify-between gap-4 mb-3.5 md:mb-5`}>
          <div className="flex items-center gap-3.5 md:gap-4 min-w-0">
            <div className="w-11 h-11 md:w-14 md:h-14 rounded-xl md:rounded-2xl bg-white/[0.06] border border-white/15 shadow-[0_10px_30px_rgba(0,0,0,0.5)] flex items-center justify-center overflow-hidden shrink-0">
              {panel.icon ? (
                <img src={panel.icon} alt="" className="w-full h-full object-cover" />
              ) : (
                <span className="font-mono text-xs text-white/40">{panel.name.slice(0, 2).toUpperCase()}</span>
              )}
            </div>
            <div className="min-w-0">
              <h3 className="font-sans text-2xl md:text-3xl xl:text-4xl font-bold text-ice tracking-tight leading-tight">{panel.name}</h3>
              {/* Platform tag sits UNDER the name, as a detail of the
                  project. Above it, it read as an eyebrow line. */}
              <span className="font-mono text-[11px] md:text-xs text-titan/90 tracking-widest block mt-0.5 md:mt-1">
                {panel.tagMobile ? (
                  // A panel can carry a shorter bracket tag (the Halbert
                  // platform list) for wherever the full one would wrap:
                  // mobile, and the narrow text column below xl.
                  <>
                    <span className="xl:hidden">{panel.tagMobile}</span>
                    <span className="hidden xl:block">{panel.tag}</span>
                  </>
                ) : (
                  panel.tag
                )}
              </span>
            </div>
          </div>
          {panel.url && (
            <a
              href={panel.url}
              target="_blank"
              rel="noreferrer"
              aria-label={`Visit ${panel.name} website`}
              // A bare icon, no button box. The 44px square is only the tap
              // target; the icon sits in its centre, and the 2px outdent puts
              // that centre exactly under the menu toggle's (a 40px box on
              // the same right edge).
              className="md:hidden shrink-0 w-11 h-11 -mr-0.5 flex items-center justify-center rounded-lg text-ice/80 hover:text-titan active:text-titan transition-colors"
            >
              <ExternalLink className="w-5 h-5" aria-hidden="true" />
            </a>
          )}
        </div>

        <p className={`${item} font-mono font-bold text-ice text-xs md:text-[15px] leading-snug mb-3 md:mb-4`}>
          {panel.tagline}
        </p>

        <p className={`${item} font-mono text-[11px] md:text-[13px] xl:text-sm text-telemetry max-md:text-[#B0B8C3] leading-relaxed mb-3.5 md:mb-6`}>
          {panel.blurbCompact ? (
            // A panel can carry a trimmed blurb. It shows on mobile, and on
            // any short window where the full copy would outgrow the stage.
            // Panels without one (SourcePrep — its full copy fits) reuse
            // blurb everywhere.
            <>
              <span className="md:hidden md:short:inline">{panel.blurbCompact}</span>
              <span className="hidden md:inline md:short:hidden">{panel.blurb}</span>
            </>
          ) : (
            panel.blurb
          )}
        </p>

        <ul className={`${item} space-y-1.5 md:space-y-2.5 font-mono text-[10px] md:text-xs text-ice/85 max-md:text-[#B0B8C3]`}>
          {panel.bullets.map((b) => (
            <li key={b} className="flex items-center">
              <span className="w-1.5 h-1.5 rounded-full bg-titan shadow-[0_0_8px_rgba(229,141,87,0.8)] mr-2.5 shrink-0" />
              {b}
            </li>
          ))}
        </ul>

        {panel.url && (
          <a
            href={panel.url}
            target="_blank"
            rel="noreferrer"
            className={`${item} hidden md:inline-flex mt-7 lg:mt-8 items-center gap-2.5 font-mono text-xs bg-white/[0.06] hover:bg-titan hover:text-void text-ice border border-white/15 hover:border-titan px-8 py-4 rounded-full transition-colors duration-300 uppercase tracking-wider shadow-[0_12px_32px_rgba(0,0,0,0.45)] [text-shadow:none]`}
          >
            <span>Visit Website</span>
            <ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />
          </a>
        )}
      </div>

      <div className={`panel-device-${N} relative w-full min-h-0 ${SLOT_BASIS[panel.mockup.type] || ''} md:flex-1 pointer-events-none [container-type:size] md:split:flex-none md:split:h-full md:split:col-start-2 md:split:row-start-1 md:split:row-end-4`}>
        {Variant && <Variant {...mockupClasses} {...panel.mockup} />}
      </div>
    </article>
  );
}
