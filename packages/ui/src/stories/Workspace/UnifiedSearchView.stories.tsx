import { useState } from 'react';
import type { Meta, StoryObj } from '@storybook/react';
import { UnifiedSearchView } from '../../components/workspace/UnifiedSearchView';
import type { SearchResult } from '../../types';

const meta: Meta<typeof UnifiedSearchView> = {
  title: 'Workspace/UnifiedSearchView',
  component: UnifiedSearchView,
  tags: ['autodocs'],
  parameters: {
    layout: 'fullscreen',
  },
};

export default meta;
type Story = StoryObj<typeof UnifiedSearchView>;

const SAMPLE_RESULTS: SearchResult[] = [
  {
    chunk_id: 'c1',
    source_path: 'packages/ui/src/components/trace/stageResolver.ts',
    section: 'pipelineHeadline',
    score: 0.94,
    span: { start_line: 222, end_line: 318 },
    preview:
      'export function pipelineHeadline(input: PipelineHeadlineInput): PipelineHeadline {\n  const stalledThreshold = input.stalledThresholdSeconds ?? 3600;\n  ...',
  },
  {
    chunk_id: 'c2',
    source_path: 'packages/ui/src/components/workspace/WorkspaceShell.tsx',
    section: 'WorkspaceShell',
    score: 0.87,
    span: { start_line: 88, end_line: 165 },
    preview:
      'export function WorkspaceShell({ projectsSlot, activeSection, onSectionChange, ... }) {\n  const [narrowViewport, setNarrowViewport] = useState(forceNarrow);\n  ...',
  },
  {
    chunk_id: 'c3',
    source_path: 'src/prep/api/security.py',
    section: 'verify_local_origin',
    score: 0.79,
    span: { start_line: 40, end_line: 82 },
    preview: 'def verify_local_origin(request: Request) -> None:\n    ...',
  },
];

function SearchHarness({
  initialQuery = 'how does pipelineHeadline resolve running vs paused?',
  initialResults = SAMPLE_RESULTS,
  initialContext = '',
}: {
  initialQuery?: string;
  initialResults?: SearchResult[];
  initialContext?: string;
}) {
  const [query, setQuery] = useState(initialQuery);
  const [k, setK] = useState(8);
  const [minScore, setMinScore] = useState(0.5);
  const [maxChars, setMaxChars] = useState(12000);
  const [includeSources, setIncludeSources] = useState(true);
  const [includeScores, setIncludeScores] = useState(true);
  const [structured, setStructured] = useState(false);
  const [selected, setSelected] = useState<SearchResult | null>(initialResults[0] ?? null);
  const [context, setContext] = useState(initialContext);

  return (
    <div className="h-[680px]">
      <UnifiedSearchView
        searchProps={{
          query,
          onQueryChange: setQuery,
          k,
          onKChange: setK,
          minScore,
          onMinScoreChange: setMinScore,
          onSearch: () => {},
        }}
        contextOptionsProps={{
          k,
          onKChange: setK,
          maxChars,
          onMaxCharsChange: setMaxChars,
          includeSources,
          onIncludeSourcesChange: setIncludeSources,
          includeScores,
          onIncludeScoresChange: setIncludeScores,
          structured,
          onStructuredChange: setStructured,
          onGetContext: () =>
            setContext(
              `[ATLAS]\nModule: packages/ui/src/components/trace\n---\n// packages/ui/src/components/trace/stageResolver.ts:222\nexport function pipelineHeadline(input) { ... }`,
            ),
          hasContext: Boolean(context),
        }}
        results={initialResults}
        selectedResult={selected}
        onSelectResult={setSelected}
        assembledContext={context}
        contextMeta={
          context
            ? {
                chunks: [{ source_path: 'stageResolver.ts', section: 'pipelineHeadline', score: 0.94, truncated: false }],
                total_chars: context.length,
                estimated_tokens: Math.ceil(context.length / 4),
              }
            : null
        }
        onCopyContext={() => {}}
      />
    </div>
  );
}

export const WithResultsAndPreview: Story = {
  render: () => <SearchHarness />,
};

export const EmptyState: Story = {
  render: () => <SearchHarness initialQuery="" initialResults={[]} />,
};

export const ContextAssembled: Story = {
  render: () => (
    <SearchHarness
      initialContext={
        '[ATLAS]\nHub: packages/ui/src/components/trace/stageResolver.ts\n---\n// packages/ui/src/components/trace/stageResolver.ts:222-260\nexport function pipelineHeadline(input: PipelineHeadlineInput): PipelineHeadline {\n  ...\n}'
      }
    />
  ),
};
