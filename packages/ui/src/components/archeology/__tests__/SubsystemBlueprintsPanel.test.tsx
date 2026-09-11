/**
 * SubsystemBlueprintsPanel tests (plan S3).
 *
 * The panel's job is to show what archeology found *and how much it is worth*:
 * every claim carries the deterministic verifier's verdict, and a panel that
 * dropped the verdict would launder a guess into a fact.
 */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, cleanup } from '@testing-library/react';
import { SubsystemBlueprintsPanel, toGraph, VerdictChip } from '../SubsystemBlueprintsPanel';
import type { ArcheologySnapshot } from '../../../types';

afterEach(cleanup);

const SNAPSHOT: ArcheologySnapshot = {
  dossiers: [
    {
      cluster_id: 'c1',
      name: 'Networking',
      state: 'complete',
      member_files: ['net/a.py', 'net/b.py'],
      state_machine: [
        { state: 'idle', event: 'connect', guard: 'true', action: 'open socket', next_state: 'open',
          evidence: [{ file: 'net/a.py', line: 41 }] },
        { state: 'open', event: 'close', guard: 'refcount == 0', action: 'shutdown', next_state: 'closed',
          evidence: [{ file: 'net/b.py', line: 12 }] },
      ],
      workarounds: [
        { where: 'net/a.py:88', what: 'retries twice on EAGAIN', why: 'kernel bug on this platform',
          evidence: [{ file: 'net/a.py', line: 88 }] },
      ],
      claims: [
        { claim_id: 'c1-1', cluster_id: 'c1', kind: 'calls', statement: 'a calls x',
          source: 'net/a.py', target: 'store/x.py', verdict: 'verified' },
        { claim_id: 'c1-2', cluster_id: 'c1', kind: 'calls', statement: 'a calls ghost',
          source: 'net/a.py', target: 'nowhere.py', verdict: 'absent' },
      ],
    },
    {
      cluster_id: 'c2',
      name: 'Storage',
      state: 'complete',
      member_files: ['store/x.py'],
      state_machine: [],
      workarounds: [{ where: 'store/x.py:3', what: 'double fsync', why: 'ordering guarantee' }],
      claims: [],
    },
  ],
  protocols: [
    { protocol_id: 'x-1', name: 'tick', kind: 'event', ingress_cluster: 'c1', egress_cluster: 'c2',
      verdict: 'verified', evidence: [{ file: 'net/a.py', line: 7 }] },
    { protocol_id: 'x-2', name: 'ghost', kind: 'rpc', ingress_cluster: 'c2', egress_cluster: 'c1',
      verdict: 'absent' },
  ],
  audit: {
    convergences: 1, plausible: 0, absences: 1, divergences: 1, unchecked: 0,
    convergence_rate: 0.5,
    per_cluster: {},
    divergent_edges: [{ cluster_id: 'c1', source: 'net/a.py', target: 'store/x.py', kind: 'imports' }],
  },
  manifest: { finished: '2026-09-08T01:00:00Z', executive: 'two halves' },
  stale: false,
};

const setup = (over: Partial<ArcheologySnapshot> = {}, props = {}) =>
  render(<SubsystemBlueprintsPanel snapshot={{ ...SNAPSHOT, ...over }} {...props} />);

describe('SubsystemBlueprintsPanel', () => {
  it('renders four tabs', () => {
    setup();
    for (const t of ['states', 'protocols', 'reflexion', 'workarounds']) {
      expect(screen.getByTestId(`blueprints-tab-${t}`)).toBeTruthy();
    }
  });

  it('offers a way in when there is no snapshot', () => {
    const onRunArcheology = vi.fn();
    render(<SubsystemBlueprintsPanel snapshot={null} onRunArcheology={onRunArcheology} />);
    fireEvent.click(screen.getByTestId('blueprints-run'));
    expect(onRunArcheology).toHaveBeenCalled();
  });

  it('treats an empty dossier list as no snapshot', () => {
    render(<SubsystemBlueprintsPanel snapshot={{ ...SNAPSHOT, dossiers: [] }} />);
    expect(screen.getByTestId('blueprints-empty')).toBeTruthy();
  });

  it('shows the stale flag when the tree has moved', () => {
    setup({ stale: true });
    expect(screen.getByTestId('blueprints-stale')).toBeTruthy();
  });

  // ── state machines ───────────────────────────────────────────────

  it('lists only subsystems that actually have a state machine', () => {
    setup();
    expect(screen.getByTestId('blueprints-machine-c1')).toBeTruthy();
    expect(screen.queryByTestId('blueprints-machine-c2')).toBeNull(); // Storage has none
  });

  it('says so plainly when nothing has a state machine', () => {
    setup({ dossiers: [{ ...SNAPSHOT.dossiers[1] }] });
    expect(screen.getByTestId('blueprints-no-machines')).toBeTruthy();
  });

  it('builds a graph from the 5-tuples, deriving entry and terminal states', () => {
    const { nodes, edges } = toGraph(SNAPSHOT.dossiers[0].state_machine);
    expect(nodes.map((n) => n.id)).toEqual(['idle', 'open', 'closed']);
    expect(edges).toHaveLength(2);
    expect((nodes[0].data as any).isEntry).toBe(true);    // nothing transitions into idle
    expect((nodes[0].data as any).isTerminal).toBe(false);
    expect((nodes[2].data as any).isTerminal).toBe(true); // nothing leaves closed
    expect((nodes[1].data as any).isEntry).toBe(false);
  });

  it('carries the whole transition onto its edge so a click can show it', () => {
    const { edges } = toGraph(SNAPSHOT.dossiers[0].state_machine);
    expect((edges[1].data as any).transition.guard).toBe('refcount == 0');
  });

  // ── protocols ────────────────────────────────────────────────────

  it('shows every protocol with its verdict', () => {
    setup();
    fireEvent.click(screen.getByTestId('blueprints-tab-protocols'));
    const rows = screen.getByTestId('blueprints-protocols');
    expect(rows.querySelectorAll('[data-verdict]')).toHaveLength(2);
    expect(screen.getByTestId('blueprints-protocol-x-1').querySelector('[data-verdict="verified"]')).toBeTruthy();
    expect(screen.getByTestId('blueprints-protocol-x-2').querySelector('[data-verdict="absent"]')).toBeTruthy();
  });

  it('names the subsystems rather than their cluster ids', () => {
    setup();
    fireEvent.click(screen.getByTestId('blueprints-tab-protocols'));
    expect(screen.getByTestId('blueprints-protocol-x-1').textContent).toContain('Networking → Storage');
  });

  // ── reflexion matrix ─────────────────────────────────────────────

  it('counts verified claims between subsystems, and marks divergent pairs', () => {
    setup();
    fireEvent.click(screen.getByTestId('blueprints-tab-reflexion'));
    // c1's one verified claim targets store/x.py, which belongs to c2.
    expect(screen.getByTestId('blueprints-cell-c1-c2').textContent).toContain('1');
    expect(screen.getByTestId('blueprints-cell-c1-c2').getAttribute('data-divergent')).toBe('true');
    expect(screen.getByTestId('blueprints-cell-c2-c1').getAttribute('data-divergent')).toBe('false');
  });

  it('does not count an absent claim as a connection', () => {
    setup();
    fireEvent.click(screen.getByTestId('blueprints-tab-reflexion'));
    // the absent claim targets nowhere.py, which is in no cluster
    expect(screen.getByTestId('blueprints-cell-c1-c1').textContent).toBe('·');
  });

  it('shows the audit tallies with their verdict chips', () => {
    setup();
    fireEvent.click(screen.getByTestId('blueprints-tab-reflexion'));
    const panel = screen.getByTestId('blueprints-reflexion');
    expect(panel.querySelector('[data-verdict="verified"]')).toBeTruthy();
    expect(panel.querySelector('[data-verdict="absent"]')).toBeTruthy();
    expect(panel.textContent).toContain('50% convergence');
  });

  // ── workarounds ──────────────────────────────────────────────────

  it('lists workarounds across every subsystem and filters them', () => {
    setup();
    fireEvent.click(screen.getByTestId('blueprints-tab-workarounds'));
    expect(screen.getAllByTestId('blueprints-workaround')).toHaveLength(2);

    fireEvent.change(screen.getByTestId('blueprints-workaround-search'), { target: { value: 'fsync' } });
    expect(screen.getAllByTestId('blueprints-workaround')).toHaveLength(1);

    fireEvent.change(screen.getByTestId('blueprints-workaround-search'), { target: { value: 'zzz' } });
    expect(screen.getByTestId('blueprints-no-workarounds')).toBeTruthy();
  });

  it('searches the why, not just the what', () => {
    setup();
    fireEvent.click(screen.getByTestId('blueprints-tab-workarounds'));
    fireEvent.change(screen.getByTestId('blueprints-workaround-search'), { target: { value: 'kernel bug' } });
    expect(screen.getAllByTestId('blueprints-workaround')).toHaveLength(1);
  });

  // ── verdicts ─────────────────────────────────────────────────────

  it('gives each verdict its own chip and a plain-language title', () => {
    render(
      <div>
        <VerdictChip verdict="verified" />
        <VerdictChip verdict="plausible" />
        <VerdictChip verdict="absent" />
        <VerdictChip verdict="unchecked" />
      </div>,
    );
    expect(document.querySelectorAll('[data-verdict]')).toHaveLength(4);
    expect(screen.getByText('absent').getAttribute('title')).toMatch(/unproven/);
    expect(screen.getByText('plausible').getAttribute('title')).toMatch(/inferred/);
  });
});
