"use client";

import Link from 'next/link';
import { ArrowLeft, ArrowRight } from 'lucide-react';
import { usePathname } from 'next/navigation';
import { docsSidebar } from '../config/docs';

export interface ConceptSection {
  id: string;
  label: string;
}

export interface ConceptPageShellProps {
  /** Small uppercase eyebrow above the title (e.g. "How It Works"). */
  subtitle: string;
  /** Concept title (e.g. "Graph Enrichment"). */
  title: string;
  /** One-paragraph summary that lives in the sticky sidebar. */
  description: string;
  /** Anchor-nav entries — order shown in the sticky sidebar. */
  sections: ConceptSection[];
  children: React.ReactNode;
}

/**
 * Simple "← Back" link. Uses history.back() when there's history (so users
 * return to the marketing page or whatever previous tab they came from);
 * falls back to the docs home for direct visits.
 *
 * Note: a previous version sniffed `document.referrer` to label the link
 * "Back to sourceprep.io" vs "Back to Docs". Cross-origin referrers are
 * routinely stripped by browsers and Netlify, so the detection wasn't
 * reliable — better to keep the label generic and let the browser do the
 * work.
 */
function BackLink() {
  const handleClick = (e: React.MouseEvent<HTMLAnchorElement>) => {
    if (typeof window !== 'undefined' && window.history.length > 1) {
      e.preventDefault();
      window.history.back();
    }
    // else: fall through to the href (docs home).
  };

  return (
    <Link
      href="/"
      onClick={handleClick}
      className="text-sm text-text-muted hover:text-primary transition-colors inline-flex items-center gap-2"
    >
      <ArrowLeft className="w-3 h-3" /> Back
    </Link>
  );
}

/**
 * Shared shell for docs concept pages. Provides:
 *   - referrer-aware back-link top bar
 *   - sticky left sidebar with subtitle/title/description + anchor nav
 *   - main content area for the page's <section> children
 */
export function ConceptPageShell({
  subtitle,
  title,
  description,
  sections,
  children,
}: ConceptPageShellProps) {
  const pathname = usePathname();
  const howItWorksItems = docsSidebar.find((section) => section.title === 'How It Works')?.children ?? [];
  const currentIndex = howItWorksItems.findIndex((item) => item.href === pathname);
  const prevItem = currentIndex > 0 ? howItWorksItems[currentIndex - 1] : null;
  const nextItem = currentIndex >= 0 && currentIndex < howItWorksItems.length - 1 ? howItWorksItems[currentIndex + 1] : null;

  return (
    <div className="min-h-screen bg-background text-text">
      <div className="mx-auto max-w-7xl px-6 pb-16">

        {/* Strip is 50px tall to align with the border above "GETTING STARTED"
            in the docs sidebar. Back text vertically centered in the gap. */}
        <div className="h-[50px] flex items-center border-b border-border mb-10">
          <BackLink />
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-12">

          {/* Sticky section sidebar */}
          <div className="lg:col-span-3">
            <div className="sticky top-20 space-y-8">
              <div>
                <p className="text-xs font-mono font-bold uppercase tracking-widest text-primary mb-3">{subtitle}</p>
                <h1 className="text-3xl font-bold tracking-tight text-text">{title}</h1>
                <p className="mt-3 text-sm text-text-muted leading-relaxed">{description}</p>
              </div>

              {sections.length > 0 && (
                <nav aria-label="On this page" className="space-y-1 border-l border-border-subtle">
                  {sections.map((section) => (
                    <a
                      key={section.id}
                      href={`#${section.id}`}
                      className="block pl-4 py-2 text-sm text-text-muted hover:text-primary hover:border-l-2 hover:border-primary hover:bg-surface transition-all -ml-[1px]"
                    >
                      {section.label}
                    </a>
                  ))}
                </nav>
              )}
            </div>
          </div>

          {/* Main content */}
          <div className="lg:col-span-9 space-y-16">
            {children}

            {(prevItem || nextItem) && (
              <nav
                aria-label="How It Works pagination"
                className="pt-8 mt-12 border-t border-border flex items-center justify-between gap-4"
              >
                {prevItem ? (
                  <a
                    href={prevItem.href}
                    className="group flex flex-col gap-1 text-sm text-text-muted hover:text-primary transition-colors"
                  >
                    <span className="text-xs uppercase tracking-wider text-text-subtle inline-flex items-center gap-1">
                      <ArrowLeft className="w-3 h-3" /> Previous
                    </span>
                    <span className="font-medium text-text group-hover:text-primary">{prevItem.title}</span>
                  </a>
                ) : (
                  <div />
                )}
                {nextItem ? (
                  <a
                    href={nextItem.href}
                    className="group flex flex-col items-end gap-1 text-sm text-text-muted hover:text-primary transition-colors text-right"
                  >
                    <span className="text-xs uppercase tracking-wider text-text-subtle inline-flex items-center gap-1">
                      Next <ArrowRight className="w-3 h-3" />
                    </span>
                    <span className="font-medium text-text group-hover:text-primary">{nextItem.title}</span>
                  </a>
                ) : (
                  <div />
                )}
              </nav>
            )}
          </div>

        </div>
      </div>
    </div>
  );
}
