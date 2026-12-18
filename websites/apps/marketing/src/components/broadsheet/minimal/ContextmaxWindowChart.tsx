import type { WindowBar } from '@/config/contextmaxMinimalContent';
import type { ExhibitRailCopy } from '@/config/minimalContent';
import { EXHIBIT_ROW, EXHIBIT_STAGE, ExhibitRail } from './RefLinks';

export interface WindowChartCopy {
  filesHeading: string;
  sizeHeading: string;
  bars: WindowBar[];
  rail: ExhibitRailCopy;
  limits: string;
}

/**
 * The full page's four-build table, reduced to the one measure the window
 * changes most: how many of the indexed files each build's audit request held.
 * A bar's length is that share, so the 1M and 256K bars are short because the
 * requests held 106 and 7 files of 1,071. The line under the bars is the
 * table's own caveat, kept because the bars alone would overstate the result.
 *
 * On a phone the bars come before the rail, so the numbers follow the lead.
 */
export function ContextmaxWindowChart({ chart }: { chart: WindowChartCopy }) {
  return (
    <div className={`${EXHIBIT_ROW} mt-8`}>
      <ExhibitRail rail={chart.rail} className="order-2 lg:order-1" />

      <div className={`${EXHIBIT_STAGE} order-1 lg:order-2`}>
        <div className="pb-3 mb-4 border-b border-border/40 flex items-baseline justify-between gap-4 font-mono text-[11px] uppercase tracking-wider text-text-muted">
          <span>{chart.filesHeading}</span>
          <span>{chart.sizeHeading}</span>
        </div>

        <div className="divide-y divide-border/40">
          {chart.bars.map((bar) => (
            <div key={bar.key} className="py-5 first:pt-0 last:pb-0">
              <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 mb-3">
                <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1 min-w-0">
                  <h3 className="font-heading text-xl font-medium text-text">{bar.label}</h3>
                  <span className="font-sans text-sm text-text-muted">{bar.files}</span>
                </div>
                <span
                  className={`font-mono text-sm tabular-nums whitespace-nowrap ${
                    bar.whole ? 'font-semibold text-primary' : 'text-text-muted'
                  }`}
                >
                  {bar.tokens}
                </span>
              </div>

              <div
                role="img"
                aria-label={`${bar.label}: ${bar.files}, ${bar.tokens}`}
                className={`${bar.whole ? 'h-1' : 'h-[3px]'} bg-border/25 rounded-none overflow-hidden`}
              >
                <div
                  className={`h-full min-w-[6px] rounded-none ${
                    bar.whole ? 'bg-primary' : 'bg-text-muted/50'
                  }`}
                  style={{ width: `${Math.min(100, bar.filesPct).toFixed(2)}%` }}
                />
              </div>
            </div>
          ))}
        </div>

        <p className="mt-5 pt-4 border-t border-border/40 font-sans text-xs text-text-muted leading-relaxed">
          {chart.limits}
        </p>
      </div>
    </div>
  );
}
