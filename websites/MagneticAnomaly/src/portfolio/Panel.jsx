import React from 'react';
import { ExternalLink } from 'lucide-react';
import { mockupVariants } from './mockups';

// Generic portfolio panel. Renders the identical outer `.app-panel-N` chrome
// + card + text column from `panel`, then slots the mockup variant in as a
// sibling. The variant OWNS its entire mockup-column wrapper — <Panel> does
// NOT wrap it in a shared column div (that would reintroduce per-variant
// class branches).
//
// `index` is 0-based; panelClass/innerClass are derived here in ONE place
// (the off-by-one guard): app-panel-{index+1}, mockup-inner-{index+1}.

export default function Panel({ index, panel }) {
  const N = index + 1;
  const panelClass = `app-panel-${N}`;
  const innerClass = `mockup-inner-${N}`;
  const Variant = mockupVariants[panel.mockup.type];

  return (
    <div className={`${panelClass} absolute inset-0 w-full h-full flex flex-col justify-center max-w-[1680px] mx-auto px-5 sm:px-8 md:pl-12 md:pr-28 lg:pl-16 lg:pr-36 xl:pl-20 xl:pr-44 max-md:justify-start max-md:pb-2`}>
      <div className="payload-card w-full h-full relative flex flex-col justify-center max-md:justify-start max-md:max-w-[440px] max-md:mx-auto">
        <div className="relative z-10 w-full h-full flex flex-col md:flex-row gap-4 md:gap-8 lg:gap-12 xl:gap-16 items-center max-md:items-start max-md:min-h-0">

          {/* Text Column — unboxed architectural dossier with soft localized contrast aura */}
          <div className="w-full md:w-[42%] lg:w-[38%] xl:w-[36%] max-md:shrink-0 relative drop-shadow-[0_2px_12px_rgba(0,0,0,0.95)]">
            <div
              aria-hidden="true"
              className="pointer-events-none absolute -inset-x-8 -inset-y-10 md:-inset-x-14 md:-inset-y-14 rounded-full bg-[radial-gradient(ellipse_at_center,rgba(3,3,5,0.96)_0%,rgba(3,3,5,0.86)_48%,rgba(3,3,5,0.42)_72%,transparent_92%)] -z-10"
            />
            <div className="flex flex-row items-center justify-between mb-3.5 md:mb-6 gap-4">
              <div className="flex items-center space-x-3.5 md:space-x-4">
                <div className="w-11 h-11 md:w-14 md:h-14 rounded-xl md:rounded-2xl bg-white/[0.06] border border-white/15 shadow-[0_10px_30px_rgba(0,0,0,0.5)] flex items-center justify-center overflow-hidden flex-shrink-0">
                  {panel.icon ? (
                    <img src={panel.icon} alt={`${panel.name} Icon`} className="w-full h-full object-cover" />
                  ) : (
                    <span className="font-mono text-xs text-white/40">{panel.name.slice(0, 2).toUpperCase()}</span>
                  )}
                </div>
                <div>
                  <span className="font-mono text-[11px] md:text-xs text-titan/90 tracking-widest block">
                    {panel.tagMobile ? (
                      // A panel can carry a shorter bracket tag for mobile
                      // (the Halbert platform list); one renders per breakpoint.
                      <>
                        <span className="md:hidden">{panel.tagMobile}</span>
                        <span className="hidden md:block">{panel.tag}</span>
                      </>
                    ) : (
                      panel.tag
                    )}
                  </span>
                  <h4 className="font-sans text-2xl md:text-3xl lg:text-4xl font-bold text-ice tracking-tight">{panel.name}</h4>
                </div>
              </div>
              {panel.url && (
                <a
                  href={panel.url}
                  target="_blank"
                  rel="noreferrer"
                  aria-label={`Visit ${panel.name} website`}
                  className="md:hidden flex-shrink-0 w-11 h-11 flex items-center justify-center rounded-xl bg-white/[0.06] hover:bg-titan text-ice hover:text-void border border-white/15 hover:border-titan transition-all"
                >
                  <ExternalLink className="w-4 h-4" />
                </a>
              )}
            </div>

            <p className="font-mono text-[11px] md:text-[13px] lg:text-sm text-telemetry max-md:text-[#B0B8C3] mb-3.5 md:mb-6 leading-relaxed max-w-[54ch]">
              <strong className="text-ice text-xs md:text-[15px]">{panel.tagline}</strong><br /><br />
              {panel.blurbCompact ? (
                // A panel can carry a trimmed blurb for mobile; one renders
                // per breakpoint. Panels without one (SourcePrep — its full
                // copy fits) reuse blurb at both sizes.
                <>
                  <span className="md:hidden">{panel.blurbCompact}</span>
                  <span className="hidden md:inline">{panel.blurb}</span>
                </>
              ) : (
                panel.blurb
              )}
            </p>

            <div className="space-y-1.5 md:space-y-2.5 mb-4 md:mb-8 font-mono text-[10px] md:text-xs text-ice/85 max-md:text-[#B0B8C3]">
              {panel.bullets.map((b) => (
                <p key={b} className="flex items-center">
                  <span className="w-1.5 h-1.5 rounded-full bg-titan shadow-[0_0_8px_rgba(229,141,87,0.8)] mr-2.5 shrink-0"></span>
                  {b}
                </p>
              ))}
            </div>

            {panel.url && (
              <a
                href={panel.url}
                target="_blank"
                rel="noreferrer"
                className="hidden md:inline-flex items-center gap-2.5 font-mono text-xs bg-white/[0.06] hover:bg-titan hover:text-void text-ice border border-white/15 hover:border-titan px-8 py-4 rounded-full transition-all duration-300 uppercase tracking-wider shadow-[0_12px_32px_rgba(0,0,0,0.45)] hover:scale-[1.03]"
              >
                <span>View Website</span>
                <ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />
              </a>
            )}
          </div>

          {/* Mockup Column — variant owns its wrapper end-to-end */}
          {Variant && <Variant innerClass={innerClass} {...panel.mockup} />}

        </div>
      </div>
    </div>
  );
}