import { useState, useCallback, useRef, useEffect } from 'react'
import { useApiClient, type SearchResult, type ContextMeta } from '@prep/ui'

// ── Dependencies ──────────────────────────────────────────────

interface UseSearchContextDeps {
  onError?: (msg: string, variant?: 'error' | 'warning' | 'info' | 'success') => void
}

// ── Hook ──────────────────────────────────────────────────────

/**
 * Manages search query, results, context assembly, and copy-to-clipboard.
 * Self-contained — no project-change hydration needed (search is user-initiated).
 */
export function useSearchContext(selectedProjectId: string | null, { onError }: UseSearchContextDeps = {}) {
  const api = useApiClient()
  const onErrorRef = useRef(onError)
  onErrorRef.current = onError

  // ── Search state ───────────────────────────────────────────
  const [query, setQuery] = useState<string>('')
  const [searchK, setSearchK] = useState<number>(8)
  const [minScore, setMinScore] = useState<number>(0.15)
  const [searchLoading, setSearchLoading] = useState(false)
  const [searchResults, setSearchResults] = useState<SearchResult[]>([])
  const [selectedChunk, setSelectedChunk] = useState<SearchResult | null>(null)

  // ── Context state ──────────────────────────────────────────
  const [contextK, setContextK] = useState<number>(5)
  const [contextMaxChars, setContextMaxChars] = useState<number>(6000)
  const [contextIncludeSources, setContextIncludeSources] = useState(true)
  const [contextIncludeScores, setContextIncludeScores] = useState(false)
  const [contextStructured, setContextStructured] = useState(false)
  const [contextIncludeAtlas, setContextIncludeAtlas] = useState(true)
  const [context, setContext] = useState<string>('')
  const [contextMeta, setContextMeta] = useState<ContextMeta | null>(null)

  // ── Reset results on project switch ─────────────────────────
  // Search is user-initiated, but results are project-specific.
  // Showing stale results from the previous project is confusing.
  useEffect(() => {
    setSearchResults([])
    setSelectedChunk(null)
    setContext('')
    setContextMeta(null)
  }, [selectedProjectId])

  // ── Handlers ────────────────────────────────────────────────

  const handleSearch = useCallback(async (queryOverride?: string) => {
    const effectiveQuery = (typeof queryOverride === 'string' ? queryOverride : query).trim()
    if (!effectiveQuery || !selectedProjectId) return
    setSearchLoading(true)
    try {
      const data = await api.search(selectedProjectId, {
        query: effectiveQuery,
        k: searchK,
        min_score: minScore,
      })
      const results: SearchResult[] = data.results.map((r) => ({
        chunk_id: r.chunk_id,
        source_path: r.source_path,
        span: r.span,
        preview: r.preview,
        score: r.score,
        section: r.section,
        content: r.content,
      }))
      setSearchResults(results)
      setSelectedChunk(results[0] ?? null)
    } catch (e) {
      onErrorRef.current?.(e instanceof Error ? e.message : 'Search failed — is the index built?', 'warning')
    } finally {
      setSearchLoading(false)
    }
  }, [api, minScore, query, searchK, selectedProjectId])

  const handleGetContext = useCallback(async () => {
    if (!query.trim() || !selectedProjectId) return
    try {
      const data = await api.assembleContext(selectedProjectId, {
        query: query.trim(),
        k: contextK,
        max_chars: contextMaxChars,
        include_sources: contextIncludeSources,
        include_scores: contextIncludeScores,
        min_score: minScore,
        structured: contextStructured,
        include_atlas: contextIncludeAtlas,
      })
      setContext(String(data.context || ''))
      if ('chunks' in data && data.chunks) {
        setContextMeta({
          chunks: data.chunks.map((c) => ({
            source_path: c.source_path,
            section: '',
            score: c.score ?? 0,
            truncated: (c as any).truncated ?? false,
            lod: (c as any).lod,
            compression_ratio: (c as any).compression_ratio,
          })),
          total_chars: data.total_chars ?? 0,
          estimated_tokens: data.estimated_tokens ?? 0,
        })
      } else {
        setContextMeta(null)
      }
    } catch (e) {
      onErrorRef.current?.(e instanceof Error ? e.message : 'Couldn\u2019t assemble context.', 'warning')
    }
  }, [api, contextIncludeScores, contextIncludeSources, contextIncludeAtlas, contextK, contextMaxChars, contextStructured, minScore, query, selectedProjectId])

  const handleCopyContext = useCallback(async () => {
    if (!context) return
    try {
      await navigator.clipboard.writeText(context)
    } catch (e) {
      onErrorRef.current?.(e instanceof Error ? e.message : 'Couldn\u2019t copy to clipboard.', 'warning')
    }
  }, [context])

  // ── Reset (called by destroy handlers) ──────────────────────

  const resetSearch = useCallback(() => {
    setSearchResults([])
    setSelectedChunk(null)
    setContext('')
    setContextMeta(null)
  }, [])

  // ── Return ──────────────────────────────────────────────────

  return {
    // Search state
    query, setQuery,
    searchK, setSearchK,
    minScore, setMinScore,
    searchLoading,
    searchResults,
    selectedChunk, setSelectedChunk,
    // Context state
    contextK, setContextK,
    contextMaxChars, setContextMaxChars,
    contextIncludeSources, setContextIncludeSources,
    contextIncludeScores, setContextIncludeScores,
    contextStructured, setContextStructured,
    contextIncludeAtlas, setContextIncludeAtlas,
    context,
    contextMeta,
    // Actions
    handleSearch,
    handleGetContext,
    handleCopyContext,
    resetSearch,
  }
}
