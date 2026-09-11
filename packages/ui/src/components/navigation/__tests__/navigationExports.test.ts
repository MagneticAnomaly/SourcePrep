/**
 * Task 4 guard — the navigation export surface (contract §3).
 *
 * The two `from './components/navigation';` lines in packages/ui/src/index.ts are
 * one replacement owned by this task and re-edited by nobody, so every symbol
 * Tasks 6, 7 and 8 need has to be named there now. Two halves:
 *
 *   1. A real import through the navigation sub-barrel, which proves the modules
 *      resolve and the values exist at runtime.
 *   2. A source read of the root barrel, which proves those same names reach
 *      `@prep/ui`. It is a source read rather than an import because importing
 *      `src/index.ts` pulls the entire package — @xyflow, @tremor,
 *      react-grid-layout, react-syntax-highlighter — into a test that is asking
 *      a question about two lines of text. It is also matched on text, not on
 *      line number, so it survives any drift above it.
 *
 * vitest.config.ts sets `globals: false`, so describe/it/expect are imported.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import * as navigation from '../index';

/** `__dirname` here is …/src/components/navigation/__tests__. */
const ROOT_BARREL = readFileSync(
  resolve(__dirname, '..', '..', '..', 'index.ts'),
  'utf8',
);

/** `^export {` does not match `export type {`, so the two lines stay separate. */
function exportedNames(pattern: RegExp): string[] {
  const body = pattern.exec(ROOT_BARREL)?.[1];
  if (body === undefined) return [];
  return body.split(',').map((n) => n.trim()).filter(Boolean);
}

const VALUE_EXPORTS = exportedNames(
  /^export \{([^}]*)\} from '\.\/components\/navigation';$/m,
);
const TYPE_EXPORTS = exportedNames(
  /^export type \{([^}]*)\} from '\.\/components\/navigation';$/m,
);

describe('navigation sub-barrel', () => {
  it('resolves ProjectRowIndicators', () => {
    expect(typeof navigation.ProjectRowIndicators).toBe('function');
  });

  it('resolves both operations-panel components', () => {
    expect(typeof navigation.ProjectOperationsPanel).toBe('function');
    expect(typeof navigation.ProjectOperationsSections).toBe('function');
  });

  it('pins the panel element id contract §2 names', () => {
    expect(navigation.PROJECT_OPERATIONS_PANEL_ID).toBe('project-operations-panel');
  });
});

describe('root package barrel (src/index.ts)', () => {
  it('names every new navigation value on one export line', () => {
    for (const name of [
      'Sidebar',
      'ProjectList',
      'ProjectTabs',
      'AppShell',
      'SidebarAIGateway',
      'SidebarPipelineQueue',
      'ProjectRowIndicators',
      'ProjectOperationsPanel',
      'PROJECT_OPERATIONS_PANEL_ID',
      'ProjectOperationsSections',
    ]) {
      expect(VALUE_EXPORTS).toContain(name);
    }
  });

  it('names every new navigation type on one export line', () => {
    for (const name of [
      'ProjectListProps',
      'ProjectRowIndicatorsProps',
      'ProjectOperationsPanelProps',
      'ProjectOperationsSectionsProps',
    ]) {
      expect(TYPE_EXPORTS).toContain(name);
    }
  });

  it('does not re-export PriorityLevel from the navigation line', () => {
    // It already leaves src/index.ts from the types block near the top. A
    // second export of the same name is a duplicate-identifier compile error.
    expect(VALUE_EXPORTS).not.toContain('PriorityLevel');
    expect(TYPE_EXPORTS).not.toContain('PriorityLevel');
  });
});
