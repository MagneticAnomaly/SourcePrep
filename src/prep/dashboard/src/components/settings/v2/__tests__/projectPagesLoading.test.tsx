/**
 * The project pages edit the selected project's config, so they only get one
 * once it is that project's: App withholds projectConfigTyped until
 * useProjectManager's configLoadedFor names the selection. While the config
 * loads, useProjectManager's placeholder is DEFAULT_CONFIG, and an edit made
 * on it was saved to the project as its globs, trace and auto-run. The Deep
 * Analysis page gets the schedule under the same gate: until then it is the
 * defaults or the global (the last-edited project's), and an edit saved it
 * whole over the project's own. Once the load has failed (useProjectManager
 * retries it twice), the pages say so and offer a Retry.
 *
 * `cleanup` is called by hand: vitest.config.ts sets `globals: false`.
 */
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, it, expect, afterEach, vi } from 'vitest'
import { render, cleanup, fireEvent } from '@testing-library/react'
import { renderSettingsPage, type PageHostProps } from '../pages'

afterEach(cleanup)

const host = (over: Partial<PageHostProps>) => ({
  activeProjectId: null,
  projectName: null,
  projectConfigTyped: null,
  projectSaving: false,
  onProjectChange: () => {},
  ...over,
}) as PageHostProps

describe('project settings pages while the selected project\'s config loads', () => {
  for (const page of ['sources', 'trace-indexing'] as const) {
    it(`${page}: shows a loading state with nothing to edit`, () => {
      const { container, getByText } = render(
        <>{renderSettingsPage(page, host({ activeProjectId: 'B', projectName: 'B' }))}</>,
      )
      expect(getByText(/loading/i)).toBeTruthy()
      expect(container.querySelector('input, textarea, select, button')).toBeNull()
    })

    it(`${page}: still asks for a project when none is selected`, () => {
      const { getByText } = render(<>{renderSettingsPage(page, host({}))}</>)
      expect(getByText(/select a project/i)).toBeTruthy()
    })
  }

  it('deep-analysis: shows a loading state with nothing to edit', () => {
    const { container, getByText } = render(
      <>{renderSettingsPage('deep-analysis', host({ activeProjectId: 'B', projectName: 'B', deepAnalysisSchedule: null }))}</>,
    )
    expect(getByText(/loading/i)).toBeTruthy()
    expect(container.querySelector('input, textarea, select, button')).toBeNull()
  })

  for (const page of ['sources', 'trace-indexing', 'deep-analysis'] as const) {
    it(`${page}: once the load has failed, says so and offers a Retry, nothing else`, () => {
      // The load toast sends the user here: re-selecting the selected
      // project does nothing, so without it the page said "Loading" for good.
      const onRetry = vi.fn()
      const { container, getByText, getByRole } = render(
        <>{renderSettingsPage(page, host({
          activeProjectId: 'B', projectName: 'B', deepAnalysisSchedule: null,
          projectConfigLoadFailed: true, onRetryProjectConfig: onRetry,
        }))}</>,
      )
      expect(getByText(/couldn’t load/i)).toBeTruthy()
      expect(container.querySelectorAll('input, textarea, select, button')).toHaveLength(1)
      fireEvent.click(getByRole('button', { name: /retry/i }))
      expect(onRetry).toHaveBeenCalledTimes(1)
    })
  }

  it('App hands the pages the load failure and the retry', () => {
    const app = readFileSync(resolve(__dirname, '../../../../App.tsx'), 'utf-8')
    expect(app).toMatch(/projectConfigLoadFailed: configLoadFailed,/)
    expect(app).toMatch(/onRetryProjectConfig: retryConfigLoad,/)
  })

  it('App hands the pages a config only once it is the selected project\'s', () => {
    const app = readFileSync(resolve(__dirname, '../../../../App.tsx'), 'utf-8')
    expect(app).toMatch(
      /projectConfigTyped: selectedProjectId && configLoadedFor === selectedProjectId \? projectConfig : null/,
    )
    expect(app).toMatch(
      /deepAnalysisSchedule: selectedProjectId && configLoadedFor !== selectedProjectId \? null : deepAnalysisSchedule/,
    )
  })
})
