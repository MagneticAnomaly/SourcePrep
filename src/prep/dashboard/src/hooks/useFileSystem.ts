import { useState, useCallback, useEffect, useRef } from 'react'
import { useApiClient, type TreeNode, type PinnedTextFile, type DashboardLayoutApi } from '@prep/ui'

// ── Constants ─────────────────────────────────────────────────

const PINNED_PREFIX = 'pinned:'

/** Pinned files are cached per project — an unkeyed cache was the same
 * cross-project contamination class as the bug-6.1 focus-area leak. */
const pinnedStorageKey = (projectId: string) => `prep_pinned_files:${projectId}`

// ── Helpers ───────────────────────────────────────────────────

function findNode(nodes: TreeNode[], name: string): TreeNode | undefined {
  return nodes.find(n => n.name === name)
}

/**
 * Collects paths of siblings along the path from ancestor to target.
 * Used when breaking an ancestor selection to preserve other children.
 */
function getExplodedPaths(nodes: TreeNode[], ancestorPath: string, targetPath: string): string[] {
  const ancestorParts = ancestorPath.split('/')
  const targetParts = targetPath.split('/')
  
  // Navigate to ancestor node in the tree
  let currentNodes = nodes
  for (const part of ancestorParts) {
    const node = findNode(currentNodes, part)
    if (!node || !node.children) return [] // Should not happen if UI is consistent
    currentNodes = node.children
  }
  
  // Now currentNodes is the children of the ancestor
  // We need to traverse from ancestor end to target
  // ancestorPath = "src", targetPath = "src/a/b"
  // parts relative to ancestor: "a", "b"
  const relativeParts = targetParts.slice(ancestorParts.length)
  const result: string[] = []
  
  let currentBasePath = ancestorPath
  
  for (const part of relativeParts) {
    // Add all siblings that are NOT the current part
    for (const child of currentNodes) {
      if (child.name !== part && child.status !== 'ignored') {
         result.push(`${currentBasePath}/${child.name}`)
      }
    }
    
    // Move down
    const nextNode = findNode(currentNodes, part)
    if (!nextNode || !nextNode.children) break // Target reached or tree incomplete
    currentNodes = nextNode.children
    currentBasePath = `${currentBasePath}/${part}`
  }
  
  return result
}

// ── Dependencies ──────────────────────────────────────────────

interface UseFileSystemDeps {
  /** Optional ref to legacy dashboard layout API for pinned panel management */
  layoutApiRef?: React.RefObject<DashboardLayoutApi | null>
  /** AbortSignal from hydration controller — aborted on project switch */
  signal?: AbortSignal
}

// ── Hook ──────────────────────────────────────────────────────

/**
 * Manages file tree, path weights, knowledge scope (included paths),
 * and pinned files. Self-hydrates on project change.
 */
export function useFileSystem(selectedProjectId: string | null, deps: UseFileSystemDeps) {
  const api = useApiClient()

  // ── State ───────────────────────────────────────────────────

  const [pathWeights, setPathWeights] = useState<Record<string, number>>({})
  const [fileTree, setFileTree] = useState<TreeNode[]>([])
  const [includedPaths, setIncludedPaths] = useState<Set<string>>(() => {
    // Phase 151 (Halbert bug 6.1): the legacy localStorage cache was not
    // keyed by project, so one project's focus areas leaked into every
    // other project's dashboard state — and from there, via the next
    // scope toggle, into their server configs. The server is the only
    // source of truth now; purge the stale keys once.
    try {
      localStorage.removeItem('prep_included_paths')
      localStorage.removeItem('prep_included_paths_version')
    } catch { /* private mode / storage disabled */ }
    return new Set()
  })
  // Mirror of includedPaths so toggle/persist logic can read the current
  // set synchronously (outside React state updaters).
  const includedPathsRef = useRef<Set<string>>(new Set())
  const setIncludedPathsSync = useCallback((next: Set<string>) => {
    includedPathsRef.current = next
    setIncludedPaths(next)
  }, [])
  // Review fix (Phase 151 scrutiny): revision guard + hydration flag.
  // - includedRevisionRef bumps on every user mutation, so a slow
  //   hydration response cannot clobber an optimistic toggle.
  // - hydrationFailedRef is true until hydration succeeds for the
  //   current project; while true, a toggle must merge with fresh
  //   server truth before its full-replace PUT — otherwise a failed
  //   hydration (daemon briefly down) would persist a set derived from
  //   the empty reset state and erase the project's stored focus areas.
  const includedRevisionRef = useRef(0)
  const hydrationFailedRef = useRef(true)
  const [pinnedPaths, setPinnedPaths] = useState<Set<string>>(new Set())
  const [pinnedFiles, setPinnedFiles] = useState<PinnedTextFile[]>([])
  // The selection as of the latest render (fetchFileTree, handleLoadChildren).
  const latestProjectIdRef = useRef<string | null>(selectedProjectId)
  latestProjectIdRef.current = selectedProjectId

  // ── Reset on project change ─────────────────────────────────
  // Phase 89: Clear stale file tree from previous project to prevent
  // cross-project data contamination during project switch.
  // Phase 151 (Halbert bug 6.1): includedPaths resets too — a stale
  // selection from the previous project persisted into the next
  // project's config on the next scope toggle.
  useEffect(() => {
    setFileTree([])
    setPathWeights({})
    setIncludedPathsSync(new Set())
    // Invalidate in-flight hydration for the previous project and force
    // the next toggle to re-sync with server truth before persisting.
    includedRevisionRef.current++
    hydrationFailedRef.current = true
  }, [selectedProjectId, setIncludedPathsSync])

  // ── File tree handlers ──────────────────────────────────────

  // Phase 145 review (dash-2): an answer for a project that is no longer
  // the selection is dropped. useTraceSystem's completion refreshes (+2 to
  // +15 s) and useProjectManager's build polls call this with the project
  // they ran on, after a switch too: A's tree landed in B's FolderTree, and
  // Knowledge Scope toggles on it saved A's paths as B's focus areas.
  const fetchFileTree = useCallback(async (projId: string, signal?: AbortSignal) => {
    const stale = () => signal?.aborted || latestProjectIdRef.current !== projId
    try {
      const data = await api.getProjectFiles(projId)
      if (stale()) return
      const newRoots = data.tree as TreeNode[]

      setFileTree((prev) => {
        // Strip stale status/chunks from nodes (used when preserving old
        // children that were NOT refreshed by the API response).
        function stripStatus(nodes: TreeNode[]): TreeNode[] {
          return nodes.map(node => {
            const { status, chunks, ...rest } = node as TreeNode & { chunks?: number }
            if (rest.children) {
              return { ...rest, children: stripStatus(rest.children) }
            }
            return rest
          })
        }

        // Recursive Deep Merge: Preserve loaded children from previous state
        // if new state (roots) doesn't have them. This prevents wiping out
        // the loaded tree structure on background refreshes.
        function mergeNodes(oldNodes: TreeNode[], newNodes: TreeNode[]): TreeNode[] {
          return newNodes.map(newNode => {
            const oldNode = oldNodes.find(n => n.name === newNode.name && n.type === newNode.type)
            
            if (oldNode) {
              // If new node has explicit children, recursively merge them
              if (newNode.children && newNode.children.length > 0) {
                 return { 
                   ...newNode, 
                   children: mergeNodes(oldNode.children || [], newNode.children) 
                 }
              }
              // If new node has NO children (or empty) but old node had children,
              // preserve the old children structure but strip stale status/chunks
              // (backend didn't confirm their status in this response).
              if (oldNode.children && oldNode.children.length > 0) {
                return { ...newNode, children: stripStatus(oldNode.children) }
              }
            }
            return newNode
          })
        }
        return mergeNodes(prev, newRoots)
      })
    } catch {
      if (!stale()) setFileTree([])
    }
  }, [api])

  const handleLoadChildren = useCallback(async (path: string): Promise<TreeNode[]> => {
    if (!selectedProjectId) return []
    let children: TreeNode[]
    try {
      const data = await api.getProjectFiles(selectedProjectId, path, 2)
      children = data.tree as TreeNode[]
    } catch {
      return []
    }
    // Answered after a switch, the children are another project's (dash-2,
    // as fetchFileTree above): merged here and by FolderTree, A's showed
    // under B's folder of the same path. Refused rather than [], which
    // FolderTree would show as the folder loaded and empty.
    if (latestProjectIdRef.current !== selectedProjectId) {
      throw new Error('The selected project changed while the folder loaded.')
    }

    // Update local fileTree state with new children so we have full knowledge for selection logic
    setFileTree((prev) => {
      // Deep-clone and merge children into the node at path
      function mergeInto(nodes: TreeNode[], segments: string[], idx: number): TreeNode[] {
        return nodes.map((n) => {
          if (n.name === segments[idx]) {
            if (idx === segments.length - 1) {
              // Found target — set children, clear has_children flag
              return { ...n, children, has_children: undefined }
            }
            if (n.children) {
              return { ...n, children: mergeInto(n.children, segments, idx + 1) }
            }
          }
          return n
        })
      }
      const segments = path.split('/')
      return mergeInto(prev, segments, 0)
    })

    return children
  }, [api, selectedProjectId])

  // ── Path weight handler ─────────────────────────────────────

  const handlePathWeightChange = useCallback((path: string, weight: number | null) => {
    if (!selectedProjectId) return
    setPathWeights((prev) => {
      const next = { ...prev }
      if (weight === null) {
        delete next[path]
      } else {
        next[path] = weight
      }
      // Persist to backend (fire-and-forget)
      api.updatePathWeights(selectedProjectId, next).catch(() => {})
      return next
    })
  }, [api, selectedProjectId])

  // ── Index inclusion handlers (knowledge scope) ──────────────

  const handleToggleInclude = useCallback((paths: string[], action: 'add' | 'remove') => {
    // Any user mutation outranks an in-flight hydration response.
    includedRevisionRef.current++

    const mutate = (base: Set<string>): Set<string> => {
      const next = new Set(base)
      for (const path of paths) {
        if (action === 'add') {
          next.add(path)
          // Remove any existing descendants (cleanup - parent covers them)
          const prefix = path + '/'
          for (const existing of next) {
            if (existing.startsWith(prefix)) {
              next.delete(existing)
            }
          }
        } else {
          // 1. Check for Ancestor (to explode if needed)
          let ancestorFound: string | null = null
          const parts = path.split('/')
          for (let i = parts.length - 1; i >= 1; i--) {
            const ancestor = parts.slice(0, i).join('/')
            if (next.has(ancestor)) {
              ancestorFound = ancestor
              break
            }
          }
          if (ancestorFound) {
            next.delete(ancestorFound)
            const pathsToKeep = getExplodedPaths(fileTree, ancestorFound, path)
            pathsToKeep.forEach(p => next.add(p))
          }
          // 2. Remove the path itself (always try)
          next.delete(path)
          // 3. Remove any descendants (always try)
          const prefix = path + '/'
          for (const existing of next) {
            if (existing.startsWith(prefix)) {
              next.delete(existing)
            }
          }
        }
      }
      return next
    }

    const applyAndPersist = (base: Set<string>, persist: boolean) => {
      const next = mutate(base)
      setIncludedPathsSync(next)
      if (persist && selectedProjectId) {
        // Full canonical set replace — the server is the only source of
        // truth; no localStorage cache (Phase 151, Halbert bug 6.1).
        api.updateIncludedPaths(selectedProjectId, [...next]).catch(() => {})
      }
    }

    if (hydrationFailedRef.current && selectedProjectId) {
      // Hydration never succeeded for this project (daemon was down at
      // switch, or a toggle won the race). The base set may be empty or
      // partial — merging fresh server truth before the full-replace
      // PUT is what keeps a failed hydration from erasing the
      // project's stored focus areas.
      api.getIncludedPaths(selectedProjectId).then((data) => {
        hydrationFailedRef.current = false
        const merged = new Set<string>([...(data.included_paths ?? []), ...includedPathsRef.current])
        applyAndPersist(merged, true)
      }).catch(() => {
        // Server unreachable: update the UI only. Persisting a set
        // derived from possibly-unhydrated state would erase focus
        // areas we never saw; the PUT would fail anyway.
        applyAndPersist(includedPathsRef.current, false)
      })
    } else {
      applyAndPersist(includedPathsRef.current, true)
    }

    // Phase 24: Notify scope orchestrator about knowledge scope changes
    if (selectedProjectId && paths.length > 0) {
      if (action === 'add') {
        api.addScopeFiles(selectedProjectId, paths).catch(() => {})
      } else {
        api.removeScopeFiles(selectedProjectId, paths).catch(() => {})
      }
    }
  }, [api, selectedProjectId, fileTree, setIncludedPathsSync])

  const clearIncludedPaths = useCallback(() => {
    includedRevisionRef.current++
    setIncludedPathsSync(new Set())
    // Explicit user intent — persist even if hydration failed.
    if (selectedProjectId) {
      api.updateIncludedPaths(selectedProjectId, []).catch(() => {})
    }
  }, [api, selectedProjectId, setIncludedPathsSync])

  // ── Pinned file handlers ────────────────────────────────────

  const handlePinFile = useCallback((path: string) => {
    setPinnedPaths((prev) => {
      const next = new Set(prev)
      next.add(path)
      // Per-project cache (review fix): the legacy unkeyed
      // 'prep_pinned_files' leaked pins across projects.
      if (selectedProjectId) {
        localStorage.setItem(pinnedStorageKey(selectedProjectId), JSON.stringify([...next]))
      }
      return next
    })
    // Add as a dashboard panel
    const panelId = `${PINNED_PREFIX}${path}`
    deps.layoutApiRef?.current?.addPanel(panelId, { height: 8, w: 6 })
  }, [deps.layoutApiRef, selectedProjectId])

  const handleUnpinFile = useCallback((pathOrPanelId: string) => {
    const path = pathOrPanelId.startsWith(PINNED_PREFIX)
      ? pathOrPanelId.slice(PINNED_PREFIX.length)
      : pathOrPanelId
    const panelId = `${PINNED_PREFIX}${path}`
    setPinnedPaths((prev) => {
      const next = new Set(prev)
      next.delete(path)
      if (selectedProjectId) {
        localStorage.setItem(pinnedStorageKey(selectedProjectId), JSON.stringify([...next]))
      }
      return next
    })
    setPinnedFiles((prev) => prev.filter((f) => f.id !== path))
    deps.layoutApiRef?.current?.removePanel(panelId)
  }, [deps.layoutApiRef, selectedProjectId])

  const handleLoadFileContent = useCallback(async (path: string): Promise<string> => {
    if (!selectedProjectId) throw new Error('No project selected')
    const data = await api.getProjectFileContent(selectedProjectId, path)
    return data.content
  }, [api, selectedProjectId])

  // ── Hydration: fetch tree + path weights + included paths on project change ──

  // Pinned files load per project (review fix: no cross-project pins).
  useEffect(() => {
    setPinnedPaths(() => {
      try {
        const key = selectedProjectId ? pinnedStorageKey(selectedProjectId) : null
        const stored = key ? localStorage.getItem(key) : null
        return stored ? new Set(JSON.parse(stored)) : new Set()
      } catch { return new Set() }
    })
    // Purge the legacy unkeyed cache once per session.
    try { localStorage.removeItem('prep_pinned_files') } catch { /* storage disabled */ }
  }, [selectedProjectId])

  useEffect(() => {
    if (!selectedProjectId) return
    const signal = deps.signal
    void fetchFileTree(selectedProjectId, signal)
    api.getPathWeights(selectedProjectId).then((data) => {
      if (signal?.aborted) return
      setPathWeights(data.path_weights ?? {})
    }).catch(() => { if (!signal?.aborted) setPathWeights({}) })
    const revisionAtRequest = includedRevisionRef.current
    api.getIncludedPaths(selectedProjectId).then((data) => {
      if (signal?.aborted) return
      // Sync server truth unconditionally — including the empty set.
      // Keeping state when the server returns 0 paths is how one
      // project's focus areas leaked into the next project's config
      // (Phase 151, Halbert bug 6.1).
      //
      // Revision guard: if the user toggled while this response was in
      // flight, the toggle's optimistic set is authoritative — a stale
      // pre-toggle snapshot must not revert it (and then get persisted
      // by the next toggle).
      if (includedRevisionRef.current !== revisionAtRequest) return
      hydrationFailedRef.current = false
      setIncludedPathsSync(new Set(data.included_paths ?? []))
    }).catch(() => {
      // Hydration failed: keep the (reset) state, and force the next
      // toggle to merge with server truth before persisting.
      if (signal?.aborted) return
      hydrationFailedRef.current = true
    })
  }, [api, selectedProjectId, fetchFileTree])

  // ── Sync pinned paths to dashboard layout ───────────────────

  useEffect(() => {
    if (!deps.layoutApiRef?.current) return
    for (const path of pinnedPaths) {
      const panelId = `${PINNED_PREFIX}${path}`
      deps.layoutApiRef.current.addPanel(panelId, { height: 8, w: 6 })
    }
  }, [pinnedPaths, deps.layoutApiRef])

  // ── Fetch content for pinned files when paths or project change ──

  useEffect(() => {
    if (!selectedProjectId || pinnedPaths.size === 0) {
      setPinnedFiles([])
      return
    }
    let cancelled = false
    const fetchAll = async () => {
      const results: PinnedTextFile[] = []
      for (const path of pinnedPaths) {
        try {
          const data = await api.getProjectFileContent(selectedProjectId, path)
          if (cancelled) return
          results.push({
            id: path,
            path,
            name: path.split('/').pop() ?? path,
            content: data.content,
          })
        } catch {
          if (cancelled) return
          results.push({
            id: path,
            path,
            name: path.split('/').pop() ?? path,
            content: `// Failed to load ${path}`,
          })
        }
      }
      if (!cancelled) setPinnedFiles(results)
    }
    void fetchAll()
    return () => { cancelled = true }
  }, [api, selectedProjectId, pinnedPaths])

  // ── Return ──────────────────────────────────────────────────

  return {
    // State
    fileTree,
    pathWeights,
    includedPaths,
    pinnedPaths,
    pinnedFiles,
    // Handlers
    fetchFileTree,
    handleLoadChildren,
    handlePathWeightChange,
    handleToggleInclude,
    clearIncludedPaths,
    handlePinFile,
    handleUnpinFile,
    handleLoadFileContent,
  }
}
