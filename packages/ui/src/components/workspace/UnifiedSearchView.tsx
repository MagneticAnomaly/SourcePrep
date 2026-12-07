import { useState } from 'react';
import { SlidersHorizontal, Copy, Check, FileText, Sparkles, X } from 'lucide-react';
import { cn } from '../../lib/utils';
import { SearchPanel, type SearchPanelProps } from '../search/SearchPanel';
import { ContextOptionsPanel, type ContextOptionsPanelProps } from '../search/ContextOptionsPanel';
import { SearchResultsList } from '../search/SearchResultsList';
import { ChunkPreview } from '../search/ChunkPreview';
import { ContextOutput, type ContextMeta } from '../search/ContextOutput';
import { Button } from '../primitives/Button';
import type { SearchResult } from '../../types';

export interface UnifiedSearchViewProps {
  searchProps: Omit<SearchPanelProps, 'bare'>;
  contextOptionsProps: Omit<ContextOptionsPanelProps, 'bare'>;
  results: SearchResult[];
  selectedResult: SearchResult | null;
  selectedChunkContent?: string | null;
  onSelectResult: (result: SearchResult) => void;
  onClearSelection?: () => void;
  assembledContext?: string;
  contextMeta?: ContextMeta | null;
  onCopyContext?: () => void;
  className?: string;
}

/**
 * UnifiedSearchView
 *
 * Merges the four previously fragmented search panels (`search`, `results`,
 * `context-options`, `context-output`) into one calm, split Explore › Search
 * workspace while reusing every underlying search component and `useSearchContext`.
 */
export function UnifiedSearchView({
  searchProps,
  contextOptionsProps,
  results,
  selectedResult,
  selectedChunkContent,
  onSelectResult,
  onClearSelection,
  assembledContext,
  contextMeta,
  onCopyContext,
  className,
}: UnifiedSearchViewProps) {
  const [optionsOpen, setOptionsOpen] = useState(false);
  const [previewTab, setPreviewTab] = useState<'chunk' | 'prompt'>('chunk');
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    if (!onCopyContext) return;
    onCopyContext();
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div
      data-testid="unified-search-view"
      className={cn('h-full flex flex-col min-h-0 bg-surface', className)}
    >
      {/* Top query bar + collapsible context assembler controls */}
      <div className="px-6 py-4 border-b border-border space-y-3 bg-background/30 shrink-0">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-text">Search</h2>
          <div className="flex items-center gap-2">
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => setOptionsOpen((v) => !v)}
              aria-expanded={optionsOpen}
              className="h-8 px-2.5 text-xs gap-1.5"
            >
              <SlidersHorizontal className="w-3.5 h-3.5" aria-hidden="true" />
              Context Assembler
            </Button>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => {
                contextOptionsProps.onGetContext();
                setPreviewTab('prompt');
              }}
              disabled={contextOptionsProps.disabled || !searchProps.query.trim()}
              className="h-8 px-2.5 text-xs gap-1.5"
            >
              <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
              Assemble context
            </Button>
            {assembledContext && onCopyContext && (
              <Button
                type="button"
                size="sm"
                variant="default"
                onClick={handleCopy}
                className="h-8 px-2.5 text-xs gap-1.5"
              >
                {copied ? (
                  <Check className="w-3.5 h-3.5" aria-hidden="true" />
                ) : (
                  <Copy className="w-3.5 h-3.5" aria-hidden="true" />
                )}
                {copied ? 'Copied' : 'Copy prompt'}
              </Button>
            )}
          </div>
        </div>

        <SearchPanel {...searchProps} bare />

        {optionsOpen && (
          <div className="pt-3 border-t border-border-subtle">
            <ContextOptionsPanel {...contextOptionsProps} bare />
          </div>
        )}
      </div>

      {/* Split results list + chunk/prompt preview */}
      <div className="flex-1 min-h-0 grid grid-cols-1 lg:grid-cols-2 divide-y lg:divide-y-0 lg:divide-x divide-border overflow-hidden">
        {/* Left: Results list */}
        <div className="min-h-0 overflow-y-auto p-5">
          {results.length === 0 ? (
            <div className="h-full min-h-[240px] flex flex-col items-center justify-center text-center px-6 py-10">
              <FileText className="w-8 h-8 text-text-subtle mb-3" aria-hidden="true" />
              <p className="text-sm font-medium text-text">
                {searchProps.query.trim() ? 'No matching chunks yet' : 'Search your codebase by meaning'}
              </p>
              <p className="text-xs text-text-muted mt-1 max-w-sm">
                Ask how a subsystem works, locate where an invariant is enforced, or assemble
                source-cited context for your agent.
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              <div className="flex items-center justify-between text-xs text-text-muted">
                <span>
                  {results.length} result{results.length === 1 ? '' : 's'}
                </span>
                <span>Click a result to preview</span>
              </div>
              <SearchResultsList
                results={results}
                selectedId={selectedResult?.chunk_id ?? null}
                onSelect={(res) => {
                  onSelectResult(res);
                  setPreviewTab('chunk');
                }}
              />
            </div>
          )}
        </div>

        {/* Right: Chunk preview / Assembled prompt buffer */}
        <div className="min-h-0 flex flex-col bg-background/20">
          <div
            role="tablist"
            aria-label="Preview mode"
            className="flex items-center gap-1 px-4 border-b border-border bg-surface shrink-0"
          >
            <button
              type="button"
              role="tab"
              aria-selected={previewTab === 'chunk'}
              onClick={() => setPreviewTab('chunk')}
              className={cn(
                'relative px-3 py-2 text-xs font-medium transition-colors',
                previewTab === 'chunk'
                  ? 'text-primary after:content-[""] after:absolute after:inset-x-1 after:bottom-0 after:border-b-2 after:border-primary'
                  : 'text-text-muted hover:text-text',
              )}
            >
              Retrieved Context
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={previewTab === 'prompt'}
              onClick={() => setPreviewTab('prompt')}
              className={cn(
                'relative px-3 py-2 text-xs font-medium transition-colors',
                previewTab === 'prompt'
                  ? 'text-primary after:content-[""] after:absolute after:inset-x-1 after:bottom-0 after:border-b-2 after:border-primary'
                  : 'text-text-muted hover:text-text',
              )}
            >
              Prompt Buffer
              {contextMeta?.estimated_tokens != null && (
                <span className="ml-1.5 font-mono text-text-muted tabular-nums">
                  ~{contextMeta.estimated_tokens.toLocaleString()}t
                </span>
              )}
            </button>
            {previewTab === 'chunk' && selectedResult && onClearSelection && (
              <button
                type="button"
                data-testid="search-preview-close"
                onClick={onClearSelection}
                aria-label="Clear chunk selection"
                title="Clear chunk selection"
                className="ml-auto inline-flex items-center justify-center w-7 h-7 rounded-md text-text-muted hover:text-text hover:bg-surface-raised transition-colors shrink-0 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <X className="w-4 h-4" aria-hidden="true" />
              </button>
            )}
          </div>

          <div className="flex-1 min-h-0 overflow-y-auto p-5">
            {previewTab === 'chunk' ? (
              <ChunkPreview
                bare
                content={selectedChunkContent ?? selectedResult?.preview ?? null}
                sourcePath={selectedResult?.source_path}
                section={selectedResult?.section ?? undefined}
                placeholder="Select a search result to inspect its source chunk"
              />
            ) : assembledContext ? (
              <ContextOutput bare context={assembledContext} meta={contextMeta} />
            ) : (
              <div className="h-48 flex items-center justify-center text-xs text-text-muted border border-dashed border-border rounded-lg">
                Click &ldquo;Assemble context&rdquo; to generate a bounded, source-cited prompt buffer.
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
