import { useMemo, useState } from 'react';
import { ReactFlow, Background, Controls, type Edge, type Node } from '@xyflow/react';
import { AlertTriangle, Search } from 'lucide-react';
import type {
  ArcheologyDossier,
  ArcheologyEvidence,
  ArcheologySnapshot,
  ArcheologyTransition,
} from '../../types';
import { cn } from '../../lib/utils';
import { StateNode } from './StateNode';
import { TransitionEdge } from './TransitionEdge';

export interface SubsystemBlueprintsPanelProps {
  snapshot: ArcheologySnapshot | null;
  loading?: boolean;
  /** Shown in the empty state so a project with no snapshot has a way in. */
  onRunArcheology?: () => void;
  className?: string;
}

type TabId = 'states' | 'protocols' | 'reflexion' | 'workarounds';

const TABS: Array<{ id: TabId; label: string }> = [
  { id: 'states', label: 'State machines' },
  { id: 'protocols', label: 'Protocols' },
  { id: 'reflexion', label: 'Reflexion matrix' },
  { id: 'workarounds', label: 'Workarounds' },
];

const nodeTypes = { state: StateNode };
const edgeTypes = { transition: TransitionEdge };

/**
 * SubsystemBlueprintsPanel (plan S3)
 *
 * Reads the archeology snapshot. Every claim the model made carries the
 * deterministic verifier's verdict, and the verdict is always shown: `verified`
 * matched a real parser edge, `plausible` only an inferred one, `absent`
 * matched nothing in the graph at all. A panel that rendered these as flat
 * assertions would launder a guess into a fact.
 */
export function SubsystemBlueprintsPanel({
  snapshot, loading, onRunArcheology, className,
}: SubsystemBlueprintsPanelProps) {
  const [tab, setTab] = useState<TabId>('states');

  if (loading) {
    return <div className="p-6 text-xs text-text-muted" data-testid="blueprints-loading">Reading the snapshot…</div>;
  }

  if (!snapshot || snapshot.dossiers.length === 0) {
    return (
      <div className="p-8 text-center space-y-2" data-testid="blueprints-empty">
        <p className="text-xs text-text-muted">
          No archeology snapshot for this project yet. A snapshot reads every file and
          builds a verified model of each subsystem.
        </p>
        {onRunArcheology && (
          <button
            type="button"
            onClick={onRunArcheology}
            data-testid="blueprints-run"
            className="text-xs font-medium text-primary hover:underline"
          >
            Run archeology…
          </button>
        )}
      </div>
    );
  }

  return (
    <div className={cn('flex flex-col h-full min-h-0', className)} data-testid="blueprints-panel">
      <div className="flex items-center gap-1 px-2 pt-2 border-b border-border">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            data-testid={`blueprints-tab-${t.id}`}
            data-active={tab === t.id ? 'true' : 'false'}
            className={cn(
              'px-2.5 py-1.5 text-[11px] font-medium rounded-t border-b-2 -mb-px transition-colors',
              tab === t.id
                ? 'border-primary text-text'
                : 'border-transparent text-text-muted hover:text-text',
            )}
          >
            {t.label}
          </button>
        ))}
        {snapshot.stale && (
          <span
            data-testid="blueprints-stale"
            className="ml-auto mr-1 inline-flex items-center gap-1 text-[10px] text-warning"
          >
            <AlertTriangle className="w-3 h-3" />
            stale
          </span>
        )}
      </div>

      <div className="flex-1 min-h-0 overflow-auto">
        {tab === 'states' && <StatesTab dossiers={snapshot.dossiers} />}
        {tab === 'protocols' && <ProtocolsTab snapshot={snapshot} />}
        {tab === 'reflexion' && <ReflexionTab snapshot={snapshot} />}
        {tab === 'workarounds' && <WorkaroundsTab dossiers={snapshot.dossiers} />}
      </div>
    </div>
  );
}

// ── verdict ──────────────────────────────────────────────────────────

export function VerdictChip({ verdict }: { verdict: string }) {
  const tone =
    verdict === 'verified' ? 'bg-success/15 text-success border-success/30'
      : verdict === 'plausible' ? 'bg-primary/15 text-primary border-primary/30'
      : verdict === 'absent' ? 'bg-error/15 text-error border-error/30'
      : 'bg-surface-raised text-text-muted border-border';
  return (
    <span
      data-verdict={verdict}
      title={
        verdict === 'verified' ? 'Matches a parser edge in the real graph'
          : verdict === 'plausible' ? 'Matches only an inferred edge'
          : verdict === 'absent' ? 'Matches no edge in the graph — treat as unproven'
          : 'This kind of claim has no edge form to check against'
      }
      className={cn('inline-block rounded px-1.5 py-0.5 text-[10px] font-medium border', tone)}
    >
      {verdict}
    </span>
  );
}

function Evidence({ evidence }: { evidence?: ArcheologyEvidence[] }) {
  if (!evidence?.length) return null;
  return (
    <span className="text-[10px] text-text-muted font-mono">
      {evidence.map((e, i) => (
        <span key={`${e.file}:${e.line}:${i}`}>
          {i > 0 && ', '}
          {e.file}{e.line != null ? `:${e.line}` : ''}
        </span>
      ))}
    </span>
  );
}

// ── tab 1: state machines ────────────────────────────────────────────

function StatesTab({ dossiers }: { dossiers: ArcheologyDossier[] }) {
  const withMachines = dossiers.filter((d) => (d.state_machine?.length ?? 0) > 0);
  const [selectedId, setSelectedId] = useState<string>(withMachines[0]?.cluster_id ?? '');
  const [picked, setPicked] = useState<ArcheologyTransition | null>(null);

  const current = withMachines.find((d) => d.cluster_id === selectedId) ?? withMachines[0];

  const { nodes, edges } = useMemo(
    () => toGraph(current?.state_machine ?? []),
    [current],
  );

  if (withMachines.length === 0) {
    return (
      <p className="p-6 text-xs text-text-muted" data-testid="blueprints-no-machines">
        No subsystem in this snapshot has a state machine. That is a finding, not a gap —
        not every subsystem is a state machine.
      </p>
    );
  }

  return (
    <div className="flex h-full min-h-0" data-testid="blueprints-states">
      <div className="w-44 shrink-0 border-r border-border overflow-auto">
        {withMachines.map((d) => (
          <button
            key={d.cluster_id}
            type="button"
            onClick={() => { setSelectedId(d.cluster_id); setPicked(null); }}
            data-testid={`blueprints-machine-${d.cluster_id}`}
            data-active={d.cluster_id === current?.cluster_id ? 'true' : 'false'}
            className={cn(
              'w-full text-left px-2 py-1.5 text-[11px] border-b border-border/50 truncate',
              d.cluster_id === current?.cluster_id ? 'bg-primary/10 text-text' : 'text-text-muted hover:bg-surface-raised',
            )}
          >
            {d.name}
            <span className="block text-[10px] opacity-70">{d.state_machine.length} transitions</span>
          </button>
        ))}
      </div>

      <div className="flex-1 min-w-0 min-h-[320px]" data-testid="blueprints-graph">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          edgeTypes={edgeTypes}
          fitView
          proOptions={{ hideAttribution: true }}
          onEdgeClick={(_e, edge) => setPicked((edge.data as unknown as { transition: ArcheologyTransition })?.transition ?? null)}
        >
          <Background />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>

      {picked && (
        <div className="w-64 shrink-0 border-l border-border p-3 space-y-2 overflow-auto" data-testid="blueprints-transition-detail">
          <Row label="From" value={picked.state} />
          <Row label="Event" value={picked.event} />
          <Row label="Guard" value={picked.guard || 'true'} />
          <Row label="Action" value={picked.action} />
          <Row label="To" value={picked.next_state} />
          <div>
            <span className="block text-[10px] text-text-muted uppercase tracking-wide">Evidence</span>
            <Evidence evidence={picked.evidence} />
          </div>
        </div>
      )}
    </div>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <span className="block text-[10px] text-text-muted uppercase tracking-wide">{label}</span>
      <span className="block text-[11px] text-text break-words">{value || '—'}</span>
    </div>
  );
}

/** 5-tuples → a React Flow graph. Entry/terminal states are derived, never declared. */
export function toGraph(transitions: ArcheologyTransition[]): { nodes: Node[]; edges: Edge[] } {
  const states = Array.from(new Set(transitions.flatMap((t) => [t.state, t.next_state]))).filter(Boolean);
  const targets = new Set(transitions.map((t) => t.next_state));
  const sources = new Set(transitions.map((t) => t.state));

  const nodes: Node[] = states.map((s, i) => ({
    id: s,
    type: 'state',
    // A simple serpentine; elkjs layout is a later refinement, and a wrong
    // layout is easier to fix than a wrong graph.
    position: { x: (i % 4) * 180, y: Math.floor(i / 4) * 110 },
    data: { label: s, isEntry: !targets.has(s), isTerminal: !sources.has(s) },
  }));

  const edges: Edge[] = transitions.map((t, i) => ({
    id: `t${i}`,
    source: t.state,
    target: t.next_state,
    type: 'transition',
    data: { event: t.event, guard: t.guard, action: t.action, transition: t },
  }));

  return { nodes, edges };
}

// ── tab 2: protocols ─────────────────────────────────────────────────

function ProtocolsTab({ snapshot }: { snapshot: ArcheologySnapshot }) {
  const names = useMemo(
    () => Object.fromEntries(snapshot.dossiers.map((d) => [d.cluster_id, d.name])),
    [snapshot.dossiers],
  );

  if (snapshot.protocols.length === 0) {
    return <p className="p-6 text-xs text-text-muted" data-testid="blueprints-no-protocols">No cross-subsystem protocols were found.</p>;
  }

  return (
    <table className="w-full text-[11px]" data-testid="blueprints-protocols">
      <thead className="bg-surface-raised text-text-muted sticky top-0">
        <tr>
          <th className="text-left font-medium px-3 py-1.5">Protocol</th>
          <th className="text-left font-medium px-3 py-1.5">Kind</th>
          <th className="text-left font-medium px-3 py-1.5">From → To</th>
          <th className="text-left font-medium px-3 py-1.5">Verdict</th>
        </tr>
      </thead>
      <tbody>
        {snapshot.protocols.map((p) => (
          <tr key={p.protocol_id} className="border-t border-border" data-testid={`blueprints-protocol-${p.protocol_id}`}>
            <td className="px-3 py-1.5 text-text">
              {p.name}
              <Evidence evidence={p.evidence} />
            </td>
            <td className="px-3 py-1.5 text-text-muted">{p.kind}</td>
            <td className="px-3 py-1.5 text-text-muted">
              {names[p.ingress_cluster] ?? p.ingress_cluster} → {names[p.egress_cluster] ?? p.egress_cluster}
            </td>
            <td className="px-3 py-1.5"><VerdictChip verdict={p.verdict} /></td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// ── tab 3: the Reflexion matrix ──────────────────────────────────────

function ReflexionTab({ snapshot }: { snapshot: ArcheologySnapshot }) {
  const { dossiers, audit } = snapshot;

  // cluster × cluster, cell = verified claims running between them.
  const owner = useMemo(() => {
    const m: Record<string, string> = {};
    for (const d of dossiers) for (const f of d.member_files ?? []) m[f] = d.cluster_id;
    return m;
  }, [dossiers]);

  const counts = useMemo(() => {
    const m: Record<string, Record<string, number>> = {};
    for (const d of dossiers) {
      for (const c of d.claims ?? []) {
        if (c.verdict !== 'verified') continue;
        const to = owner[c.target ?? ''] ?? d.cluster_id;
        m[d.cluster_id] ??= {};
        m[d.cluster_id][to] = (m[d.cluster_id][to] ?? 0) + 1;
      }
    }
    return m;
  }, [dossiers, owner]);

  const divergent = useMemo(() => {
    const s = new Set<string>();
    for (const e of audit?.divergent_edges ?? []) {
      s.add(`${e.cluster_id}→${owner[e.target] ?? e.cluster_id}`);
    }
    return s;
  }, [audit, owner]);

  return (
    <div className="p-3 space-y-3" data-testid="blueprints-reflexion">
      {audit && (
        <div className="flex flex-wrap gap-3 text-[11px]">
          <Tally label="verified" value={audit.convergences} verdict="verified" />
          <Tally label="plausible" value={audit.plausible} verdict="plausible" />
          <Tally label="absent" value={audit.absences} verdict="absent" />
          <Tally label="unchecked" value={audit.unchecked} verdict="unchecked" />
          <span className="text-text-muted">
            {Math.round((audit.convergence_rate ?? 0) * 100)}% convergence ·{' '}
            {audit.divergences} edge{audit.divergences === 1 ? '' : 's'} no claim covers
          </span>
        </div>
      )}

      <div className="overflow-auto">
        <table className="text-[10px] border-collapse">
          <thead>
            <tr>
              <th className="p-1 text-left text-text-muted font-medium sticky left-0 bg-surface">from ╲ to</th>
              {dossiers.map((d) => (
                <th key={d.cluster_id} className="p-1 text-text-muted font-medium max-w-[80px] truncate" title={d.name}>
                  {d.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {dossiers.map((row) => (
              <tr key={row.cluster_id}>
                <th className="p-1 text-left text-text-muted font-medium sticky left-0 bg-surface max-w-[120px] truncate" title={row.name}>
                  {row.name}
                </th>
                {dossiers.map((col) => {
                  const n = counts[row.cluster_id]?.[col.cluster_id] ?? 0;
                  const isDivergent = divergent.has(`${row.cluster_id}→${col.cluster_id}`);
                  return (
                    <td
                      key={col.cluster_id}
                      data-testid={`blueprints-cell-${row.cluster_id}-${col.cluster_id}`}
                      data-divergent={isDivergent ? 'true' : 'false'}
                      title={isDivergent ? 'The graph has edges here that no claim covers' : undefined}
                      className={cn(
                        'p-1 text-center border border-border/50 tabular-nums min-w-[32px]',
                        isDivergent && 'bg-warning/20 text-warning font-semibold',
                        !isDivergent && n > 0 && 'bg-success/10 text-success',
                        !isDivergent && n === 0 && 'text-text-muted/40',
                      )}
                    >
                      {n || '·'}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function Tally({ label, value, verdict }: { label: string; value: number; verdict: string }) {
  return (
    <span className="inline-flex items-center gap-1">
      <VerdictChip verdict={verdict} />
      <span className="text-text tabular-nums font-medium">{value}</span>
      <span className="sr-only">{label}</span>
    </span>
  );
}

// ── tab 4: workarounds ───────────────────────────────────────────────

function WorkaroundsTab({ dossiers }: { dossiers: ArcheologyDossier[] }) {
  const [q, setQ] = useState('');
  const rows = useMemo(() => {
    const all = dossiers.flatMap((d) => (d.workarounds ?? []).map((w) => ({ ...w, cluster: d.name })));
    const needle = q.trim().toLowerCase();
    if (!needle) return all;
    return all.filter((w) =>
      `${w.where} ${w.what} ${w.why} ${w.cluster}`.toLowerCase().includes(needle),
    );
  }, [dossiers, q]);

  return (
    <div className="p-3 space-y-2" data-testid="blueprints-workarounds">
      <label className="flex items-center gap-1.5 rounded border border-border bg-background px-2 py-1">
        <Search className="w-3 h-3 text-text-muted" />
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search workarounds…"
          data-testid="blueprints-workaround-search"
          className="flex-1 bg-transparent text-[11px] text-text outline-none"
        />
      </label>

      {rows.length === 0 ? (
        <p className="text-xs text-text-muted py-4" data-testid="blueprints-no-workarounds">
          {q ? 'Nothing matches that.' : 'No workarounds were recorded.'}
        </p>
      ) : (
        <ul className="space-y-1.5">
          {rows.map((w, i) => (
            <li
              key={`${w.where}-${i}`}
              data-testid="blueprints-workaround"
              className="rounded border border-border bg-surface-raised px-2 py-1.5"
            >
              <div className="flex items-baseline gap-2">
                <span className="text-[11px] font-medium text-text">{w.what}</span>
                <span className="text-[10px] text-text-muted">{w.cluster}</span>
              </div>
              <p className="text-[11px] text-text-muted">{w.why}</p>
              <div className="text-[10px] text-text-muted font-mono">{w.where}</div>
              <Evidence evidence={w.evidence} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
