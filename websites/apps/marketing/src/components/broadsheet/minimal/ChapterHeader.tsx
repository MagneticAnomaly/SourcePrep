import type { MinimalChapter } from '@/config/minimalContent';
import { RefLinks } from './RefLinks';

export interface ChapterHeaderProps {
  chapter: MinimalChapter;
  /** Colour of the callout value. The full page alternates these per chapter. */
  calloutTone?: 'primary' | 'text';
  /**
   * `display` is the homepage scale, where the chapters follow the hero's
   * artwork. `section` is one step smaller, for a page whose own h1 is set in
   * type (the /contextmax review copy), so no chapter outranks it.
   */
  headlineSize?: 'display' | 'section';
  /**
   * Keep the legacy bottom padding used by `MinimalBroadsheet`. Pages with
   * explicit band wrappers (such as `ContextmaxMinimal`) pass `false` so the
   * enclosing band owns symmetrical top and bottom spacing.
   */
  padBottom?: boolean;
}

const HEADLINE_SIZE = {
  display: 'text-3xl sm:text-4xl lg:text-5xl leading-[1.1]',
  section: 'text-2xl lg:text-3xl leading-tight',
} as const;

const INLINE_CODE_CLASS =
  'whitespace-nowrap font-mono text-[0.9em] text-text bg-surface px-1.5 py-0.5 border border-border';

function renderInlineCode(text: string) {
  if (!text.includes('`')) return text;
  const parts = text.split(/(`[^`]+`)/g);
  return parts.map((part, index) => {
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <code key={index} className={INLINE_CODE_CLASS}>
          {part.slice(1, -1)}
        </code>
      );
    }
    return part;
  });
}

/**
 * The 12-column chapter header of the broadsheet (kicker rail, headline and
 * lead, callout column), with the same classes as the full homepage chapters.
 * The full page writes this block out once per chapter; here it is one
 * component because every minimal chapter has the same parts.
 */
export function ChapterHeader({
  chapter,
  calloutTone = 'text',
  headlineSize = 'display',
  padBottom = true,
}: ChapterHeaderProps) {
  const { number, kicker, headline, lead, links, callout } = chapter;
  const valueTone = calloutTone === 'primary' ? 'text-primary' : 'text-text';
  const mobileValueTone =
    calloutTone === 'primary' ? 'font-semibold text-primary' : 'text-text-muted';

  return (
    <div
      className={`w-full min-w-0 grid grid-cols-12 gap-x-0 md:gap-x-8 lg:gap-x-12${
        padBottom ? ' pb-2 md:pb-8' : ''
      }`}
    >
      <div className="col-span-12 md:col-span-3 flex items-baseline justify-between md:block mb-2.5 md:mb-0">
        <span className="font-mono text-xs font-semibold tracking-widest uppercase text-primary flex items-center">
          {number ? <span className="text-primary/60 mr-1.5">{number}</span> : null}
          <span>{kicker}</span>
        </span>
        <span className={`md:hidden font-mono text-xs ${mobileValueTone}`}>
          {callout.mobileValue ?? callout.value}
        </span>
      </div>

      <div className="col-span-12 md:col-span-7 md:pr-8">
        <h2
          className={`font-heading ${HEADLINE_SIZE[headlineSize]} font-medium text-text tracking-tight mb-3 md:mb-4`}
        >
          {headline}
        </h2>
        <p className="font-sans text-base md:text-lg text-text-muted leading-relaxed font-normal max-w-2xl">
          {renderInlineCode(lead)}
        </p>
        <RefLinks links={links} className="mt-3" />
      </div>

      <div className="hidden md:flex md:col-span-2 md:pl-8 md:border-l md:border-border flex-col justify-between">
        <span className="font-mono text-xs text-text-muted uppercase tracking-wider">{callout.label}</span>
        <div className={`font-mono text-2xl font-bold ${valueTone} mt-3 leading-none`}>
          {callout.value}
        </div>
        <span className="font-mono text-xs text-text-muted mt-3 leading-snug">{callout.note}</span>
      </div>
    </div>
  );
}
