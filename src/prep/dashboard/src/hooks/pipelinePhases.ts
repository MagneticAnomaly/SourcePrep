/**
 * Group phases that keep the dashboard's running flags set (SYNC_RUNNING,
 * the trace `building` flag): the run is working a stage or waiting
 * between stages. Narrower than S1's ACTIVE_STATES (`ACTIVE_PHASES` in
 * `@prep/ui` stageResolver): a CANCELLING run drops its flags. REFERENCE
 * §1, "Active" vocabulary.
 */
export const RUNNING_FLAG_PHASES: ReadonlySet<string> = new Set(['running', 'queued', 'pausing'])
