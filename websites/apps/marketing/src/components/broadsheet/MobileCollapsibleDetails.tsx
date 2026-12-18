"use client";

import { useEffect, useRef, useState, type ReactNode } from 'react';
import { ChevronDown } from 'lucide-react';

export interface MobileCollapsibleDetailsProps {
  openLabel: string;
  closeLabel?: string;
  defaultOpen?: boolean;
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

  return (
    <div className={`mb-8 md:mb-0 ${className}`.trim()}>
      <button
        type="button"
        aria-expanded={isOpen}
        onClick={() => setIsOpen((prev) => !prev)}
        className={`md:hidden mt-7 w-full flex items-center gap-2.5 py-3.5 px-3.5 min-h-[44px] bg-surface/25 font-mono text-xs uppercase tracking-wider text-primary hover:text-text hover:bg-surface/50 transition-colors text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary focus-visible:outline-offset-2 ${
          isOpen ? 'border-t border-border/70' : 'border-y border-border/70'
        }`}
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
        <div className="pt-4 pb-10 md:pt-0 md:pb-0">{children}</div>
      </div>
    </div>
  );
}
