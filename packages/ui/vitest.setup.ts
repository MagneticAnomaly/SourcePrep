import '@testing-library/jest-dom/vitest';

// @xyflow/react measures its container on mount. happy-dom implements
// neither ResizeObserver nor DOMMatrix, and reports 0x0 for every element, so
// a React Flow canvas throws on render without these. Added with the
// archeology blueprints panel (2026-09-10) — the first React Flow component
// under test; the architecture diagram components have no tests yet and will
// need the same three.
if (!globalThis.ResizeObserver) {
  globalThis.ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver;
}

if (!globalThis.DOMMatrixReadOnly) {
  globalThis.DOMMatrixReadOnly = class {
    m22 = 1;
    constructor(_t?: string) {}
  } as unknown as typeof DOMMatrixReadOnly;
}

for (const prop of ['offsetHeight', 'offsetWidth'] as const) {
  const existing = Object.getOwnPropertyDescriptor(HTMLElement.prototype, prop);
  if (!existing?.get) {
    Object.defineProperty(HTMLElement.prototype, prop, {
      configurable: true,
      get() {
        return parseFloat(this.style?.height ?? '') || 400;
      },
    });
  }
}
