/**
 * The row indicators read projects[].config. handleSaveConfig is the write path
 * the Settings "Live updates" toggle uses
 * (settings/v2/pages/TraceIndexing.tsx:53-63), and it used to leave projects[]
 * untouched — so the indicator kept the pre-save value until a reload.
 *
 * The refetch is preferred over an optimistic merge because the server can
 * rewrite what it was sent: PUT /projects/{id} forces auto_rebuild.enabled =
 * False whenever the effective pipeline_mode is reverse_engineer
 * (src/prep/api/routers/projects/crud.py:384-394), and refuses the write
 * outright when it is being turned on (:377-383, HTTP 400).
 */
import * as React from 'react'
import { describe, it, expect, vi } from 'vitest'
import { renderHook, act, waitFor } from '@testing-library/react'
import { ApiClientProvider, type ApiClient, type ProjectListItem, type ProjectStatus } from '@prep/ui'
import { useProjectManager } from '../useProjectManager'

const project = (enabled: boolean): ProjectListItem =>
  ({
    id: 'p1',
    name: 'Demo',
    path: '/tmp/demo',
    mode: 'standalone',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
    activity_status: 'active',
    config: {
      include_globs: ['**/*.ts'],
      exclude_globs: [],
      max_file_bytes: 400_000,
      use_gitignore: true,
      trace: { enabled: false },
      auto_rebuild: { enabled, debounce_ms: 5000 },
    },
  } as unknown as ProjectListItem)

const idleStatus = {
  building: false,
  stale: false,
  index: { exists: true, total_chunks: 1 },
} as unknown as ProjectStatus

describe('handleSaveConfig', () => {
  it('reconciles projects[] so the row indicator is not stale', async () => {
    // The stub server flips the stored value when the PUT lands, so a stale
    // projects[] and a reconciled one are distinguishable.
    let enabled = false
    const api = {
      listProjects: vi.fn(async () => ({ projects: [project(enabled)], total: 1 })),
      getProject: vi.fn(async () => ({ project: project(enabled) })),
      getProjectStatus: vi.fn(async () => idleStatus),
      updateProject: vi.fn(async () => {
        enabled = true
        return { project: project(true) }
      }),
    } as unknown as ApiClient

    const wrapper = ({ children }: { children: React.ReactNode }) =>
      React.createElement(ApiClientProvider, { client: api, children })

    const { result } = renderHook(() => useProjectManager({ onError: () => {} }), { wrapper })

    await act(async () => {
      await result.current.refreshProjects()
    })
    await waitFor(() => expect(result.current.selectedProjectId).toBe('p1'))
    await waitFor(() => expect(result.current.configLoadedFor).toBe('p1'))
    expect(result.current.projectSummaries[0].auto_rebuild_enabled).toBe(false)

    // The toggle is an edit (onProjectChange), then App's debounced save.
    act(() => {
      const cfg = result.current.projectConfig
      result.current.handleProjectConfigChange({ ...cfg, auto_rebuild: { ...cfg.auto_rebuild, enabled: true } })
    })
    await act(async () => {
      await result.current.handleSaveConfig()
    })
    await waitFor(() =>
      expect(result.current.projectSummaries[0].auto_rebuild_enabled).toBe(true),
    )
    expect(api.listProjects).toHaveBeenCalledTimes(2)
  })
})
