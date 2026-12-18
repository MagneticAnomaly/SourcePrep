import { ContextmaxMinimal } from '@/components/broadsheet/minimal/ContextmaxMinimal';
import { contextmaxMinimalContent } from '@/config/contextmaxMinimalContent';

// The SubQ Savant showcase: the hero, then four short chapters.
//
// The copy is built here, on the server, so the page sends the finished text
// to the browser and not the data file it was read from.
//
// The longer page this replaced on 2026-12-18 is kept as legacy in
// ContextmaxShowcase.tsx. No route renders it, so it is not part of a build
// or a deploy.
export default function ContextmaxPage() {
  return <ContextmaxMinimal content={contextmaxMinimalContent} />;
}
