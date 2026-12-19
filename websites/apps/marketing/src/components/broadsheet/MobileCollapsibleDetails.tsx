"use client";

import { useEffect, useRef, useState, type ReactNode } from 'react';
import { ChevronDown } from 'lucide-react';

export interface MobileCollapsibleDetailsProps {
  openLabel: string;
  closeLabel?: string;
  defaultOpen?: boolean;
  /**
   * When true, omit outer top margin and bottom panel padding so an enclosing
   * architectural details band owns the top divider and bottom rhythm.
   */
  flush?: boolean;
  children: ReactNode;
  className?: string;
}

/**
 * Progressive mobile-only disclosure: collapses detail sections below `md`
 * (768px) while remaining expanded on desktop and searchable via Find-in-Page
 * (`hidden="until-found"` + `beforematch`).
 */
export function MobileCollapsibleDetails({
  openLabel,
  closeLabel = 'Hide details',
  defaultOpen = false,
  flush = false,
  children,
  className = '',
}: MobileCollapsibleDetailsProps) {
  const [isOpen, setIsOpen] = useState(defaultOpen);
  const [isMobile, setIsMobile] = useState<boolean | null>(null);
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const mq = window.matchMedia('(max-width: 767px)');
    const sync = () => setIsMobile(mq.matches);
    sync();
    mq.addEventListener('change', sync);
    return () => mq.removeEventListener('change', sync);
  }, []);

  useEffect(() => {
    const el = panelRef.current;
    if (!el) return;

    const handleBeforeMatch = () => setIsOpen(true);
    el.addEventListener('beforematch', handleBeforeMatch);
    return () => el.removeEventListener('beforematch', handleBeforeMatch);
  }, []);

  useEffect(() => {
    const el = panelRef.current;
    if (!el || isMobile === null) return;

    if (isMobile && !isOpen) {
      el.setAttribute('hidden', 'until-found');
    } else {
      el.removeAttribute('hidden');
    }
  }, [isMobile, isOpen]);

  const buttonBorder = flush
    ? isOpen
      ? 'border-b border-border/40'
      : ''
    : isOpen
      ? 'border-t border-border/70'
      : 'border-y border-border/70';

  return (
    <div className={className ? className.trim() : undefined}>
      <button
        type="button"
        aria-expanded={isOpen}
        onClick={() => setIsOpen((prev) => !prev)}
        className={`md:hidden ${flush ? '' : 'mt-5 '}w-full flex items-center gap-2.5 py-3.5 px-0 min-h-[44px] bg-background font-mono text-xs uppercase tracking-wider text-primary hover:text-text transition-colors text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary focus-visible:outline-offset-2 ${buttonBorder}`}
      >
        <ChevronDown
          aria-hidden="true"
          className={`w-4 h-4 shrink-0 transition-transform duration-200 motion-reduce:transition-none ${
            isOpen ? 'rotate-0' : '-rotate-90'
          }`}
        />
        <span>{isOpen ? closeLabel : openLabel}</span>
      </button>

      <div
        ref={panelRef}
        className={isMobile === null ? (isOpen ? 'block' : 'hidden md:block') : 'block'}
      >
        <div className={flush ? 'pt-5 md:pt-0' : 'pt-4 pb-4 md:pt-0 md:pb-0'}>{children}</div>
      </div>
    </div>
  );
}
