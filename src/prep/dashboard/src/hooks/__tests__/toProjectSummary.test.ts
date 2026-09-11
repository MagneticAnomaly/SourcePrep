/**
 * The row indicator strip reads ProjectSummary, so the mapping from the list
 * endpoint's payload is the contract the whole strip rests on.
 *
 * auto_rebuild_enabled is *configured intent*, not live watcher state: the
 * watcher is started from the global localStorage flag prep_index_auto_rebuild
 * (useTraceSystem.ts:136, reaching this hook as deps.indexAutoRebuild ->
 * indexAutoRebuildRef at :100-101, read at :381), never from this config key.
 * The test names below say "configured" for that reason (contract §6).
 *
 * Amendment A1 adds pipeline_mode: the backend refuses to enable auto-build
 * for a reverse_engineer project (crud.py:377-383), so the panel toggle must
 * be disabled for those. pipeline_mode comes from config.pipeline_mode, which
 * the list endpoint already ships (project_to_dict, project_helpers.py:79).
 */
import { describe, it, expect } from 'vitest'
import type { ProjectListItem, ProjectStatus } from '@prep/ui'
import { toProjectSummary } from '../useProjectManager'

const base: ProjectListItem = {
  id: 'p1',
  name: 'Demo',
  path: '/tmp/demo',
  mode: 'standalone',
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  activity_status: 'active',
}

const withConfig = (config: Record<string, unknown>): ProjectListItem =>
  ({ ...base, config } as unknown as ProjectListItem)

const freshStatus = {
  building: false,
  stale: false,
  index: { exists: true, total_chunks: 42, last_build_at: '2026-01-02T00:00:00Z' },
} as unknown as ProjectStatus

describe('toProjectSummary auto_rebuild_enabled', () => {
  it('is true when auto-build is configured on', () => {
    const s = toProjectSummary(withConfig({ auto_rebuild: { enabled: true } }), null, false)
    expect(s.auto_rebuild_enabled).toBe(true)
  })

  it('is false when auto-build is configured off', () => {
    const s = toProjectSummary(withConfig({ auto_rebuild: { enabled: false } }), null, false)
    expect(s.auto_rebuild_enabled).toBe(false)
  })

  it('is false when the project ships no config at all', () => {
    const s = toProjectSummary(base, null, false)
    expect(s.auto_rebuild_enabled).toBe(false)
  })
})

describe('toProjectSummary pipeline_mode (Amendment A1)', () => {
  it('is production when the config says so', () => {
    const s = toProjectSummary(withConfig({ pipeline_mode: 'production' }), null, false)
    expect(s.pipeline_mode).toBe('production')
  })

  it('is reverse_engineer when the config says so', () => {
    const s = toProjectSummary(withConfig({ pipeline_mode: 'reverse_engineer' }), null, false)
    expect(s.pipeline_mode).toBe('reverse_engineer')
  })

  it('defaults to production when the config ships no pipeline_mode', () => {
    const s = toProjectSummary(base, null, false)
    expect(s.pipeline_mode).toBe('production')
  })
})

describe('toProjectSummary status_known', () => {
  it('is false when no status has ever been fetched for this project', () => {
    const s = toProjectSummary(base, null, false)
    expect(s.status_known).toBe(false)
    expect(s.status).toBe('pending')
  })

  it('is true once a status exists, even for an unselected project', () => {
    const s = toProjectSummary(base, freshStatus, false)
    expect(s.status_known).toBe(true)
    expect(s.status).toBe('fresh')
  })

  it('is true while the project is building, before any status arrives', () => {
    const s = toProjectSummary(base, null, true)
    expect(s.status_known).toBe(true)
    expect(s.status).toBe('building')
  })
})
