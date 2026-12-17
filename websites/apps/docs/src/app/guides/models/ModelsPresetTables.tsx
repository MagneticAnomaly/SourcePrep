"use client";

import { RECOMMENDED_MODELS, STACK_PRESETS } from '@prep/ui';

const SLOT_TABLE_ROWS = [
  {
    key: 'small',
    tier: 'Tier 2',
    label: 'Single / Fast Model',
    purpose: 'File cataloguing, intent routing, and tagging; acts as fallback if Thinking Model is unset.',
  },
  {
    key: 'large',
    tier: 'Tier 2',
    label: 'Thinking Model',
    purpose: 'Deep file enrichment, module clustering, and swarm workers.',
  },
  {
    key: 'code',
    tier: 'Tier 3',
    label: 'Code Model (Optional)',
    purpose: 'Code-specialized inferred-edge discovery; inherits from Fast Model if unset.',
  },
  {
    key: 'coordinator',
    tier: 'Tier 3',
    label: 'Swarm Coordinator (Optional)',
    purpose: 'Cluster routing and module synthesis; inherits from Thinking Model by default.',
  },
  {
    key: 'frontier_archeology',
    tier: 'Tier 4',
    label: 'Subsystem Archeologist (Optional)',
    purpose: 'Large-context worker analyzing full structural subsystems during Deep Codebase Archeology.',
  },
  {
    key: 'frontier_archeology_coordinator',
    tier: 'Tier 4',
    label: 'Archeology Coordinator (Optional)',
    purpose: 'Protocol synthesis and verification across subsystem blueprints; inherits from Subsystem Archeologist by default.',
  },
] as const;

function splitRecommendations(models: string[] = []): { primary: string; localAlt: string } {
  const cloud = models.filter((m) => m.includes(':cloud'));
  const local = models.filter((m) => !m.includes(':cloud'));
  return {
    primary: cloud.join(', ') || models[0] || '—',
    localAlt: local.join(', ') || '—',
  };
}

export function ModelsPresetTables() {
  return (
    <>
      <div className="my-6 overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-border text-left text-text">
              <th scope="col" className="py-2 pr-4 font-medium">Preset</th>
              <th scope="col" className="py-2 font-medium">Behavior</th>
            </tr>
          </thead>
          <tbody className="text-text-muted">
            {STACK_PRESETS.map((preset) => (
              <tr key={preset.value} className="border-b border-border/50">
                <td className="py-2 pr-4 font-semibold text-text whitespace-nowrap">{preset.label}</td>
                <td className="py-2">{preset.description}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <p>
        When matching endpoint models, the AI Gateway selects from the recommended preset list below (rendered directly from <code>@prep/ui</code>):
      </p>

      <div className="my-6 overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-border text-left text-text">
              <th scope="col" className="py-2 pr-4 font-medium">Slot</th>
              <th scope="col" className="py-2 pr-4 font-medium">Cloud preset</th>
              <th scope="col" className="py-2 pr-4 font-medium">Local fallback</th>
              <th scope="col" className="py-2 font-medium">Role</th>
            </tr>
          </thead>
          <tbody className="text-text-muted">
            {SLOT_TABLE_ROWS.map((row) => {
              const recs = splitRecommendations(RECOMMENDED_MODELS[row.key]);
              return (
                <tr key={row.key} className="border-b border-border/50">
                  <td className="py-2 pr-4 font-semibold text-text">
                    <div>{row.label}</div>
                    <div className="text-xs font-normal text-text-subtle">{row.tier}</div>
                  </td>
                  <td className="py-2 pr-4 font-mono text-xs">{recs.primary}</td>
                  <td className="py-2 pr-4 font-mono text-xs">{recs.localAlt}</td>
                  <td className="py-2 text-xs">{row.purpose}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </>
  );
}
