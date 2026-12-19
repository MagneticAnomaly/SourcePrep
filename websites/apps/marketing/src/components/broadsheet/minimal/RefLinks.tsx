import Link from 'next/link';
import { ArrowRight } from 'lucide-react';
import type { ExhibitRailCopy, RefLinkItem } from '@/config/minimalContent';

const LINK = 'inline-flex items-center gap-1 text-primary hover:underline underline-offset-4';

/** One reference link: a client-side route for this site's own pages, a plain anchor for docs and GitHub. */
export function RefLink({ link }: { link: RefLinkItem }) {
  const body = (
    <>
      {link.label} <ArrowRight aria-hidden="true" className="w-3 h-3" />
    </>
  );

  if (link.href.startsWith('/')) {
    return (
      <Link href={link.href} className={LINK}>
        {body}
      </Link>
    );
  }

  return (
    <a
      href={link.href}
      className={LINK}
      {...(link.newTab ? { target: '_blank', rel: 'noopener noreferrer' } : {})}
    >
      {body}
    </a>
  );
}

/** The mono link row the full page puts under a lead or at the foot of a rail. */
export function RefLinks({ links, className = '' }: { links: RefLinkItem[]; className?: string }) {
  if (links.length === 0) return null;

  return (
    <div className={`flex flex-wrap gap-x-4 gap-y-1.5 font-mono text-xs ${className}`}>
      {links.map((link) => (
        <RefLink key={link.label} link={link} />
      ))}
    </div>
  );
}

/**
 * A chapter's one exhibit: a narrow rail (cols 1–3) with a note and its
 * references, and the exhibit itself in the stage (cols 4–12), divided by the
 * same hairline as the prompt-size chart. Below `lg` the rail stacks on top.
 *
 * `EXHIBIT_GRID` is layout-only for pages whose band wrapper owns vertical
 * rhythm and top dividers; `EXHIBIT_ROW` keeps the legacy spacing for
 * `MinimalBroadsheet`.
 */
export const EXHIBIT_GRID =
  'w-full min-w-0 grid grid-cols-12 gap-x-0 lg:gap-x-12 gap-y-6';
export const EXHIBIT_ROW = `md:mt-4 md:pt-8 md:border-t md:border-border ${EXHIBIT_GRID}`;
export const EXHIBIT_STAGE =
  'col-span-12 lg:col-span-9 min-w-0 lg:border-l lg:border-border lg:pl-12';

/**
 * The narrow column beside an exhibit: a label and one note at the top, the
 * references for that note at the foot. Same parts as the rail of the full
 * page's prompt-size chart. `className` places it in the row, for an exhibit
 * that puts the rail after the stage on a phone.
 */
export function ExhibitRail({
  rail,
  className = '',
}: {
  rail: ExhibitRailCopy;
  className?: string;
}) {
  return (
    <div
      className={`col-span-12 lg:col-span-3 min-w-0 flex flex-col justify-between gap-6 ${className}`.trim()}
    >
      <div>
        <span className="font-mono text-xs text-text-muted uppercase tracking-wider block mb-3 font-semibold">
          {rail.kicker}
        </span>
        <p className="font-sans text-sm text-text-muted leading-relaxed">{rail.note}</p>
      </div>
      <RefLinks links={rail.links} className="pt-4 border-t border-border/40" />
    </div>
  );
}
