import { ContextmaxMinimal } from '@/components/broadsheet/minimal/ContextmaxMinimal';
import { contextmaxMinimalContent } from '@/config/contextmaxMinimalContent';

// The copy is built here, on the server, so the page sends the finished text
// to the browser and not the data file it was read from.
export default function ContextmaxMinimalPage() {
  return <ContextmaxMinimal content={contextmaxMinimalContent} />;
}
