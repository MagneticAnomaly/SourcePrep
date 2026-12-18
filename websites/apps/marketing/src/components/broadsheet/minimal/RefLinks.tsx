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
 * The narrow column beside an exhibit: a label and one note at the top, the
 * references for that note at the foot. Same parts as the rail of the full
 * page's prompt-size chart.
 */
export function ExhibitRail({ rail }: { rail: ExhibitRailCopy }) {
  return (
    <div className="col-span-12 lg:col-span-3 min-w-0 flex flex-col justify-between gap-6">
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
