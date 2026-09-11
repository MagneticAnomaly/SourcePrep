/**
 * Task 11 guard — the two seams between a finished API client and a dashboard
 * that cannot reach it.
 *
 * 1. The dashboard reaches the API through `useApiClient(): ApiClient`
 *    (api/react.tsx:15), not through the concrete PrepApiClient, so a method
 *    that exists only on the class is unreachable from App.tsx. MockApiClient
 *    `implements ApiClient` (mock.ts:43), so it has to carry them too or the
 *    package stops typechecking — which is why the runtime assertions below are
 *    on the mock rather than on the interface (an interface has no runtime).
 *
 * 2. `ArcheologyPreflight` and `ArcheologyAuthorizeArgs` are erased at runtime,
 *    so their export is checked by reading the barrel's source — the same
 *    technique Task 4 uses in navigationExports.test.ts, and for the same
 *    reason: importing src/index.ts pulls the whole package (@xyflow, @tremor,
 *    react-grid-layout) into a test asking a question about two lines of text.
 *    Step 14's dashboard `tsc` is the real proof that they resolve; this is the
 *    guard that says *why* when it breaks.
 *
 * vitest.config.ts:14 sets `globals: false`, so describe/it/expect are imported.
 */
import { describe, it, expect } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { MockApiClient } from '../mock';

/** `__dirname` here is …/packages/ui/src/api/__tests__. */
const BARREL_LINES = readFileSync(resolve(__dirname, '..', '..', 'index.ts'), 'utf-8')
  .split('\n')
  .map((line) => line.trim());

/** The mock is typed by `implements ApiClient`; this reads it as plain data. */
const mockMembers = () => new MockApiClient() as unknown as Record<string, unknown>;

describe('archeology client surface', () => {
  it('MockApiClient answers getArcheologyPreflight', () => {
    expect(typeof mockMembers().getArcheologyPreflight).toBe('function');
  });

  it('MockApiClient answers runArcheology', () => {
    expect(typeof mockMembers().runArcheology).toBe('function');
  });

  it('the barrel exports ArcheologyPreflight', () => {
    // An exact trimmed-line match, not a substring: `ArcheologyPreflightCluster,`
    // would satisfy a `toContain('ArcheologyPreflight')` and mean nothing. That
    // type really does exist (types.ts:1179), so this is not hypothetical.
    expect(BARREL_LINES).toContain('ArcheologyPreflight,');
  });

  it('the barrel exports ArcheologyAuthorizeArgs', () => {
    expect(BARREL_LINES).toContain('ArcheologyAuthorizeArgs,');
  });
});
