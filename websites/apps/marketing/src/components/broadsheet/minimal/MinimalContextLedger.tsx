import { QUERY_CONTEXT_ROWS, QUERY_CONTEXT_SCALE_MAX } from '@/config/contextVizData';
import { minimalContent } from '@/config/minimalContent';
import { RefLinks } from './RefLinks';

function toPct(tokens: number): string {
  const pct = Math.min(100, (tokens / QUERY_CONTEXT_SCALE_MAX) * 100);
  return `${pct.toFixed(2)}%`;
}

/**
 * The prompt-size chart from the full homepage, reduced to its rows: the same
 * three example codebases and the same numbers, without the description, the
 * legend or the per-row breakdown. The SourcePrep bar is one solid rule here
 * (direct hits and signatures summed), so it needs no legend. The rail keeps
 * the method note and the references for it.
 */
export function MinimalContextLedger() {
  const { ledger } = minimalContent;

  return (
    <div
      className="md:mt-4 md:pt-8 md:border-t md:border-border grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12 gap-y-6"
      aria-label="Prompt context size per coding task across repository sizes"
    >
      {/* Left Rail (cols 1–3) */}
      <div className="col-span-12 md:col-span-3 min-w-0 flex flex-col justify-between gap-6">
        <span className="font-mono text-xs text-text-muted uppercase tracking-wider font-semibold">
          {ledger.kicker}
        </span>
        {/* Desktop: the method note and its references sit at the foot of the rail. On a phone they follow the rows. */}
        <div className="hidden md:block">
          <p className="font-sans text-xs text-text-muted leading-relaxed">{ledger.note}</p>
          <RefLinks links={ledger.links} className="mt-4 pt-4 border-t border-border/40" />
        </div>
      </div>

      {/* Right Stage (cols 4–12) */}
      <div className="col-span-12 md:col-span-9 min-w-0 md:border-l md:border-border md:pl-8 lg:pl-12">
        <div className="pb-3 mb-4 border-b border-border/40 flex items-baseline justify-between gap-4 font-mono text-[11px] uppercase tracking-wider text-text-muted">
          <span>Example codebases</span>
          <span>Prompt reduction</span>
        </div>

        <div className="divide-y divide-border/40">
          {QUERY_CONTEXT_ROWS.map((row) => (
            <div key={row.id} className="py-5 first:pt-0 last:pb-0">
              <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 mb-4">
                <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1 min-w-0">
                  <h3 className="font-heading text-xl font-medium text-text">{row.archetype}</h3>
                  <span className="font-sans text-sm text-text-muted">{row.humanScale}</span>
                </div>
                <span className="font-mono text-sm font-semibold text-primary tabular-nums whitespace-nowrap">
                  {row.compressionLabel}
                </span>
              </div>

              <div
                className="space-y-3"
                role="img"
                aria-label={`Example codebase (${row.archetype}): whole-file reads ${row.naiveLabel} versus SourcePrep ${row.prepTotalLabel}, ${row.compressionLabel}`}
              >
                <div className="grid grid-cols-12 items-center gap-x-4">
                  <span className="col-span-4 sm:col-span-3 font-sans text-xs text-text-muted whitespace-nowrap">
                    Whole-file reads
                  </span>
                  <div className="col-span-5 sm:col-span-7 h-[3px] bg-border/25 rounded-none overflow-hidden">
                    <div
                      className="h-full bg-text-muted/50 rounded-none"
                      style={{ width: toPct(row.naiveTokens) }}
                    />
                  </div>
                  <span className="col-span-3 sm:col-span-2 text-right font-mono text-xs text-text-muted tabular-nums whitespace-nowrap">
                    {row.naiveLabel}
                  </span>
                </div>

                <div className="grid grid-cols-12 items-center gap-x-4">
                  <span className="col-span-4 sm:col-span-3 font-sans text-xs font-medium text-text whitespace-nowrap">
                    SourcePrep
                  </span>
                  <div className="col-span-5 sm:col-span-7 h-1 bg-border/25 rounded-none overflow-hidden">
                    <div
                      className="h-full bg-primary min-w-[6px] rounded-none"
                      style={{ width: toPct(row.prepDirectTokens + row.prepSignatureTokens) }}
                    />
                  </div>
                  <span className="col-span-3 sm:col-span-2 text-right font-mono text-xs font-semibold text-primary tabular-nums whitespace-nowrap">
                    {row.prepTotalLabel}
                  </span>
                </div>
              </div>
            </div>
          ))}
        </div>

        <div className="md:hidden mt-5 pt-4 border-t border-border/40">
          <p className="font-sans text-xs text-text-muted leading-relaxed">{ledger.note}</p>
          <RefLinks links={ledger.links} className="mt-3" />
        </div>
      </div>
    </div>
  );
}
