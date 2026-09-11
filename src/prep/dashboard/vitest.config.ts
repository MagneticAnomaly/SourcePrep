/**
 * The dashboard workspace's test runner.
 *
 * Deliberately separate from vite.config.ts: that config carries the dev
 * server's proxy table (14 upstream entries) and its `server.fs.allow` root,
 * none of which a headless test run wants. The @prep/ui aliases are copied
 * from it verbatim — the hooks under test import the package by name, and the
 * workspace symlink resolves to a `dist/` build that is not rebuilt on every
 * source edit.
 *
 * vitest, happy-dom, @vitejs/plugin-react and @testing-library/react resolve
 * from the hoisted node_modules at the worktree root. This workspace does not
 * declare them itself — see the TODO rows at the end of Task 2.
 */
import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

const uiSrcPath = new URL('../../../packages/ui/src', import.meta.url).pathname

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: [
      // Bare import '@prep/ui' -> index.ts
      { find: /^@prep\/ui$/, replacement: `${uiSrcPath}/index.ts` },
      // Sub-path imports '@prep/ui/foo' -> src/foo
      { find: /^@prep\/ui\/(.*)$/, replacement: `${uiSrcPath}/$1` },
    ],
    extensions: ['.ts', '.tsx', '.js', '.jsx', '.json'],
  },
  test: {
    // happy-dom, not node (contract §3): useProjectManager's build poll reads
    // `document.hidden` (useProjectManager.ts:261), and Step 6's test renders
    // a hook with @testing-library/react.
    environment: 'happy-dom',
    // Matches packages/ui/vitest.config.ts:14 — every test file imports
    // describe/it/expect from 'vitest' explicitly.
    globals: false,
    include: ['src/**/*.test.{ts,tsx}'],
    css: false,
  },
})
