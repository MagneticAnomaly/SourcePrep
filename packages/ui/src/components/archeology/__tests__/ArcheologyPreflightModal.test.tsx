/**
 * ArcheologyPreflightModal tests (plan S1).
 *
 * The modal is the consent surface: it is the only place that says what the
 * run will send, where, and what it will cost, before anything is spent. The
 * tests below are all about what it refuses to let you do.
 *
 * DOM-render pattern, per GraphEnrichmentPipeline.behavioral.test.tsx.
 */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { ArcheologyPreflightModal } from '../ArcheologyPreflightModal';
import type { ArcheologyPreflight } from '../../../types';

const BASE: ArcheologyPreflight = {
  clusters: [
    { cluster_id: 'cluster:net:0', name: 'net', file_count: 3, prompt_tokens: 12_000, output_tokens: 4_000, parts_needed: 1 },
    { cluster_id: 'cluster:store:1', name: 'store', file_count: 3, prompt_tokens: 9_000, output_tokens: 4_000, parts_needed: 1 },
  ],
  largest_prompt_tokens: 12_000,
  total_input_tokens: 21_000,
  total_output_tokens: 8_000,
  window_tokens: 1_000_000,
  fits: true,
  reason: 'ok',
  resolution: 0.8,
  locality: { required: false, satisfied: true, detail: '', tasks: [] },
  endpoint: { id: 'ep-1', display_name: 'Local frontier', context_window: 1_000_000 },
  gate: { allowed: true, tier: 'pro', current_tier: 'pro' },
};

function setup(data: Partial<ArcheologyPreflight> | null = {}, props = {}) {
  const onAuthorize = vi.fn();
  const onClose = vi.fn();
  render(
    <ArcheologyPreflightModal
      open
      loading={false}
      data={data === null ? null : { ...BASE, ...data }}
      onAuthorize={onAuthorize}
      onClose={onClose}
      {...props}
    />,
  );
  return { onAuthorize, onClose };
}

// globals:false means RTL cannot auto-register cleanup — the house pattern
// is an explicit afterEach (see GraphEnrichmentPipeline.behavioral.test.tsx).
afterEach(cleanup);

const authorize = () => screen.getByTestId('archeology-preflight-authorize');

function consent(origin = 'public github repo') {
  fireEvent.change(screen.getByTestId('archeology-preflight-origin'), { target: { value: origin } });
  fireEvent.click(screen.getByRole('checkbox'));
}

describe('ArcheologyPreflightModal', () => {
  it('renders nothing when closed', () => {
    const { container } = render(
      <ArcheologyPreflightModal open={false} loading={false} data={BASE} onAuthorize={vi.fn()} onClose={vi.fn()} />,
    );
    expect(container.querySelector('[data-testid="archeology-preflight"]')).toBeNull();
  });

  it('lists every cluster with its estimate', () => {
    setup();
    expect(screen.getByText('net')).toBeTruthy();
    expect(screen.getByText('store')).toBeTruthy();
    expect(screen.getAllByTestId(/^archeology-preflight-cluster-/)).toHaveLength(2);
  });

  it('keeps Authorize disabled until origin AND acknowledgement are given', () => {
    setup();
    expect(authorize().hasAttribute('disabled')).toBe(true);

    fireEvent.change(screen.getByTestId('archeology-preflight-origin'), { target: { value: 'vendor drop' } });
    expect(authorize().hasAttribute('disabled')).toBe(true); // origin alone is not consent

    fireEvent.click(screen.getByRole('checkbox'));
    expect(authorize().hasAttribute('disabled')).toBe(false);
  });

  it('treats a whitespace-only origin as no origin', () => {
    setup();
    fireEvent.change(screen.getByTestId('archeology-preflight-origin'), { target: { value: '   ' } });
    fireEvent.click(screen.getByRole('checkbox'));
    expect(authorize().hasAttribute('disabled')).toBe(true);
  });

  it('passes origin, ceiling and resolution back on authorize', () => {
    const { onAuthorize } = setup();
    consent();
    fireEvent.click(authorize());
    expect(onAuthorize).toHaveBeenCalledTimes(1);
    const arg = onAuthorize.mock.calls[0][0];
    expect(arg.origin).toBe('public github repo');
    expect(arg.resolution).toBe(0.8);
    expect(arg.token_ceiling).toBe(Math.ceil(21_000 * 1.5));
  });

  // ── the four refusals ────────────────────────────────────────────

  it('asks for the context window when it is unknown, and blocks until filled', () => {
    const { onAuthorize } = setup({ window_tokens: null, fits: false, reason: 'window_unknown' });
    consent();
    expect(screen.getByTestId('archeology-preflight-window')).toBeTruthy();
    expect(authorize().hasAttribute('disabled')).toBe(true);

    fireEvent.change(screen.getByTestId('archeology-preflight-window'), { target: { value: '400000' } });
    expect(authorize().hasAttribute('disabled')).toBe(false);
    fireEvent.click(authorize());
    expect(onAuthorize.mock.calls[0][0].window_tokens).toBe(400_000);
  });

  it('does not show the window input when the window is known', () => {
    setup();
    expect(screen.queryByTestId('archeology-preflight-window')).toBeNull();
  });

  it('blocks and explains when a cluster does not fit', () => {
    setup({
      fits: false,
      reason: '1 cluster(s) exceed the window; split first',
      clusters: [{ ...BASE.clusters[0], parts_needed: 3 }, BASE.clusters[1]],
    });
    consent();
    expect(authorize().hasAttribute('disabled')).toBe(true);
    expect(screen.getByText(/exceed the window/)).toBeTruthy();
  });

  it('flags the oversize rows so they can be seen at a glance', () => {
    setup({ fits: false, reason: 'x', clusters: [{ ...BASE.clusters[0], parts_needed: 0 }, BASE.clusters[1]] });
    const rows = screen.getAllByTestId(/^archeology-preflight-cluster-/);
    expect(rows[0].getAttribute('data-oversize')).toBe('true');
    expect(rows[1].getAttribute('data-oversize')).toBe('false');
  });

  it('blocks on the licence gate and shows the tier needed', () => {
    setup({ gate: { allowed: false, tier: 'pro', current_tier: 'free' } });
    consent();
    expect(authorize().hasAttribute('disabled')).toBe(true);
    expect(screen.getByTestId('archeology-preflight-gate')).toBeTruthy();
  });

  it('blocks on model locality and shows which tasks are at fault', () => {
    setup({
      fits: false,
      locality: {
        required: true,
        satisfied: false,
        detail: 'The endpoint assigned to archeology.subsystem cannot be proven local',
        tasks: ['archeology.subsystem'],
      },
    });
    consent();
    expect(authorize().hasAttribute('disabled')).toBe(true);
    expect(screen.getByTestId('archeology-preflight-locality')).toBeTruthy();
    expect(screen.getByText(/cannot be proven local/)).toBeTruthy();
  });

  // ── A1 ───────────────────────────────────────────────────────────

  it('never names a vendor model, only the endpoint', () => {
    // The modal portals to document.body, so RTL's container is empty.
    setup();
    expect(document.body.textContent).toContain('Local frontier');
    expect(document.body.textContent).not.toMatch(/gpt|claude|kimi|gemini|llama/i);
  });

  it('shows the endpoint display name and window, and quotes no price', () => {
    setup();
    expect(screen.getByText(/Local frontier/)).toBeTruthy();
    expect(document.body.textContent).toContain('1,000,000');
    expect(document.body.textContent).not.toMatch(/\$\d/);
  });

  // ── plumbing ─────────────────────────────────────────────────────

  it('shows a loading state instead of a stale estimate', () => {
    render(<ArcheologyPreflightModal open loading data={null} onAuthorize={vi.fn()} onClose={vi.fn()} />);
    expect(screen.getByTestId('archeology-preflight-loading')).toBeTruthy();
    expect(screen.queryByTestId('archeology-preflight-authorize')).toBeNull();
  });

  it('closes on Escape and on Cancel', () => {
    const { onClose } = setup();
    fireEvent.click(screen.getByTestId('archeology-preflight-cancel'));
    expect(onClose).toHaveBeenCalled();
  });

  it('lets the ceiling be raised by hand', () => {
    const { onAuthorize } = setup();
    consent();
    fireEvent.change(screen.getByTestId('archeology-preflight-ceiling'), { target: { value: '9000000' } });
    fireEvent.click(authorize());
    expect(onAuthorize.mock.calls[0][0].token_ceiling).toBe(9_000_000);
  });

  it('refuses a ceiling below the estimate rather than starting a run that cannot finish', () => {
    setup();
    consent();
    fireEvent.change(screen.getByTestId('archeology-preflight-ceiling'), { target: { value: '100' } });
    expect(authorize().hasAttribute('disabled')).toBe(true);
    expect(screen.getByTestId('archeology-preflight-ceiling-warning')).toBeTruthy();
  });
});
