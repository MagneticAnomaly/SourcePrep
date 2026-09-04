# R2 Findings — Panel Disposition & Internal Audit

**Brief:** R2 — Panel Census & Internal Audit
**Output of:** `docs/Phase150_Dashboard-IA-Redesign/R2_panel-census-internal.md`
**Method:** Read-only source audit of `packages/ui/src/config/panelRegistry.ts`,
`packages/ui/src/types/layout.ts`, `src/prep/dashboard/src/hooks/useDashboardPanels.tsx`,
`src/prep/dashboard/src/App.tsx`, all 24 dashboard hooks, the settings v2
pages, and the panel components. No daemon session; endpoints traced from
`useApiClient` method calls and bare `fetch()` calls in the hooks. Polling
intervals read from `setInterval` sites.
**Read first:** `00_EVIDENCE_baseline.md`.

> **Rule from the brief:** observation and recommendation are in separate
> sections. §1–§5 are observation; §6 (consolidation proposal) and §7
> (taxonomy) are recommendation. Every `kill` names what is lost; every
> `merge` names the target and what survives from each side.

---

## Disagreements with the baseline evidence

The brief requires these to be stated explicitly rather than silently
substituted.

1. **"4 panels render nothing / no content wired" (evidence §1.1) is wrong
   for the current code.** All 29 registry ids have a `panelContent` entry in
   `useDashboardPanels.tsx` (lines 775–1432). The four named —
   `activity-heatmap`, `advisor`, `goalposts`, `roadmap` — each render a real
   component (`ActivityHeatmap`, `AdvisorPanel`, `GoalpostsPanel`,
   `RoadmapPanel`) or a placeholder (`PanelLoading`, "No activity data"). What
   the evidence likely observed is the *placeholder* state: `advisor`/
   `goalposts`/`roadmap` render `<PanelLoading>` until their backing hook
   resolves, and `activity-heatmap` renders "No activity data available yet"
   when `activityData` is null. These are empty *states*, not missing *wiring*.
   The practical consequence is unchanged — a normal user who toggles them on
   sees a loading spinner or an empty message — but the root cause is "hook
   hasn't loaded / panel is devOnly and never shown," not "no content entry."
2. **`activity-heatmap` is wired and has a data source.**
   `useDashboardPanels.tsx:1239` renders `<ActivityHeatmap data={props.activityData} …/>`,
   and `activityData` is fetched in `App.tsx:895` via
   `api.getProjectActivity(pid, 12)`. So it is not "permanently empty" — it is
   empty only before the first build, and it is not `devOnly`, so it is the one
   panel in this group a normal user can toggle on and get real content.

All other baseline facts (census counts, dangling layout ids, sunset markers,
category distribution, dead `getPanelsByCategory`/`AppShell.tabs`, the
file-tree/graph-structure identical detail view, the Tremor situation) were
confirmed against source and are not re-derived below.

---

## §1. Disposition table

The authoritative artifact. One row per registered panel, in registry order.
"Hook" is the `use*System` hook that owns the panel's data; "Endpoints" lists
every API path the hook causes to be fetched (on hydration and/or poll);
"Poll" is the steady-state interval when a project is selected and idle (not
building) unless noted; "Unique data" is what no other panel shows;
"Overlaps" are panel ids reading the same underlying data.

LOC is the React component rendered in `panelContent`, from `wc -l`.

| id / title | Component (LOC) | Hook | Endpoints | Poll (idle) | Unique data | Overlaps | Answers which question | Verdict | Confidence |
|---|---|---|---|---|---|---|---|---|---|
| `log-console` / Process Logs | `LogConsole` (203) | `useEventStream` | `GET /events` (SSE) | stream (1s reconnect) | Live daemon log lines | — | "What is the daemon doing right now?" | **keep** | High |
| `usage-guide` / Quick Start | `UsageGuidePanel` (127) | none (static) | — | — | MCP tool names + usage examples (static copy) | `mcp-snippet` (config, not examples) | "How do I get started?" | **keep** (candidate for onboarding/empty-state) | High |
| `mcp-snippet` / MCP Setup Snippet | `McpSnippetCard` (146) | inline `fetch` | `GET /mcp/config?ide=…` | on demand | Copy-paste MCP config JSON per IDE | `usage-guide` (examples, not config) | "How do I wire MCP into my IDE?" | **keep** | High |
| `status` / Knowledge Status | `IndexStatusCard` (305) | `useProjectManager` + `useTraceSystem` | `GET /projects/{id}/status`; `GET /projects/{id}/trace/status` | none (hydration only; 5s only while building) | Index chunk counts (code/docs/graph/total), build freshness, auto-rebuild toggle, "Stats stale" badge | `graph-structure`, `index-health` | "Is my knowledge built and fresh?" | **keep** (absorb `index-health`) | High |
| `build` / Rebuild Knowledge | `BuildCard` (72) | `useProjectManager` | `POST /projects/{id}/build` | — | Manual index-build trigger button | `trace-pipeline` (scoped rebuild), Danger Zone rebuild | "Force a rebuild now" | **kill** — redundant; devOnly, not in layout | High |
| `llm-status` / AI Gateway | `AIModelsSettings` (1173) | `useLLMConfig` | `GET /llm/slots/status` (10s); `GET /api/llm/proxy/*` on demand | 10s (slots) | Endpoint CRUD, model slot config, plan dropdown, compute nodes | Settings → AI Models page; `SidebarAIGateway` widget | "Which models are connected?" | **kill as panel** — sunset (Phase 74); sidebar widget + Settings page cover it | High |
| `search` / Search | `SearchPanel` (115) | `useSearchContext` | `POST /projects/{id}/search` | on demand | Semantic search query input + params | `results`, `context-options`, `context-output` (same flow) | "Find code by meaning" | **keep** (absorb the 3 other search panels) | High |
| `context-options` / Context Assembler | `ContextOptionsPanel` (175) | `useSearchContext` | (no extra; reads same state) | — | Context assembly params (k, maxChars, toggles) | `search` (same hook) | "Tune the assembled context" | **kill** — merge into `search` | High |
| `results` / Retrieved Context | `SearchResultsList`+`ChunkPreview` (80+61) | `useSearchContext` | (no extra) | — | Retrieved chunk list + preview pane | `search` (same hook) | "What did search return?" | **kill** — merge into `search` | High |
| `context-output` / Prompt Buffer | `ContextOutput` (110) | `useSearchContext` | `POST /projects/{id}/context` (on demand) | — | Final assembled context string | `search` (same hook) | "Give me the prompt to copy" | **kill** — merge into `search` | High |
| `file-tree` / Knowledge Scope | `FolderTreePanel` (460) | `useFileSystem` + `useScopes` | `GET /projects/{id}/files`; `GET /projects/{id}/path-weights`; `GET /projects/{id}/included-paths`; `GET /projects/{id}/scopes` | none (hydration) | Tree-based scope editing, per-path weights, named scopes, pin files | `graph-structure` (identical detail view), Settings Sources (globs) | "Which files are in my knowledge?" | **keep** (absorb `graph-structure` detail) | High |
| `trace` / Code Graph Explorer | `TraceExplorer` (378) | `useTraceSystem` | `GET /projects/{id}/trace/status`; `POST /trace/search`; `GET /trace/node`; `GET /trace/neighbors`; `POST /trace/build` | none (hydration; 8s only while building) | Interactive trace graph navigation (search nodes, walk neighbors) | `architecture` (different graph, same interaction model) | "How does this code connect?" | **keep** | Medium (clarify vs `architecture`) |
| `deep-analysis` / Deep Analysis | `DeepAnalysisSettings` (310) | `useDeepAnalysis` | `GET /projects/{id}/deep-analysis/status`; `GET /pipeline/budget`; `GET /projects/{id}/token-usage` | none (2s poll only while DA running) | Deep analysis schedule config (mode, budget window) | Settings → Deep Analysis page; `token-budget` | "When does deep analysis run?" | **kill** — duplicate of Settings page | High |
| `trace-pipeline` / Graph Enrichment | `GraphEnrichmentPipeline` (2338) | `useEnrichment` + `usePipelineHealth` + `useTraceSystem` | `GET /pipeline/status` (10s idle / 1s running); `GET /pipeline/health` (10s); `GET /augment/status`; `GET /epistemic/status`; `GET /module/status`; `GET /deepening/status`; `GET /knowledge/status` | 10s (gated on panel visible) | 15-stage pipeline status + run/pause/resume/rebuild controls | `graph-structure` (coverage is pipeline input) | "Where is the pipeline and what's running?" | **keep** (absorb `graph-structure` summary) | High |
| `graph-structure` / Graph Scope | `GraphStructurePanel` (672) | `useTraceSystem` | `GET /projects/{id}/trace/coverage`; `GET /trace/coverage/summary` | none (8s only while building) | Trace coverage summary (traced/stale/untraced/excluded), trace-all/retrace-stale | `status` (freshness), `file-tree` (identical detail view), `index-health` (coverage) | "What's the graph coverage and queue?" | **kill** — summary absorbs into `trace-pipeline`; detail is a duplicate of `file-tree` | High |
| `index-health` / Knowledge Health | `IndexHealthPanel` (269) | `useProjectManager` + `useTraceSystem` + `useEnrichment` | (reads already-fetched state: `/status`, `/trace/coverage`, enrichment statuses) | none | Composite health score + coverage metrics | `status` (same sources), `graph-structure` (coverage) | "How healthy is my knowledge?" | **kill** — merge into `status` | High |
| `atlas` / Codebase Atlas | `AtlasLensContainer` (152) | inline (`useAtlasLens`) | `GET /projects/{id}/atlas` | none (hydration) | Architectural overview / atlas lens (pre-retrieval routing) | `architecture` (interactive diagram) | "What's the high-level architecture?" | **keep** | Medium (clarify vs `architecture`) |
| `token-budget` / Token Budget | `TokenBudgetPanel` (104) | `useDeepAnalysis` | (reads `budgetUsage` from DA hook) | none | Token budget usage vs window | `deep-analysis` (schedule+budget), `trace-pipeline` (pipeline cost) | "Am I over my token budget?" | **keep** (or merge into `trace-pipeline`) | Medium |
| `audit` / Codebase Audit | `AuditPanel` (585) | `useAuditSystem` | `GET /projects/{id}/audit/status`; `GET /audit/findings`; `GET /audit/reports`; `GET /audit/report/{name}` | none (hydration) | Audit findings + reports viewer | `health_scanner` (combines audit+spaghetti), `opportunities` (improvement items) | "What's wrong with my codebase?" | **keep** (absorb `health_scanner`) | High |
| `spaghetti` / Spaghetti Finder | `SpaghettiFinderPanel` (320) | `useSpaghettiSystem` | `GET /projects/{id}/spaghetti` | none (hydration) | Per-file refactor urgency scores (composite) | `health_scanner` (includes spaghetti), `opportunities` (claimed merge target — false) | "Which files need refactoring most?" | **kill** — sunset (Phase 65), devOnly, not in layout; scores not in `opportunities` | High |
| `activity-heatmap` / Knowledge Activity | `ActivityHeatmap` (277) | `App.tsx` (`getProjectActivity`) | `GET /projects/{id}/activity` | none (hydration) | GitHub-style activity heatmap over time | — | "How active is knowledge building?" | **keep** (candidate for Compact/monitor view) | High |
| `goalposts` / Goalposts | `GoalpostsPanel` (574) | `useGoalpostsSystem` | `GET /projects/{id}/goalposts`; `POST /goalposts/generate`; `PATCH /goalposts/intent`; `PATCH /goalposts/proposal`; `POST /goalposts/question` | none (poll only while generating) | AI-generated project milestones/proposals | `advisor` (renders the SAME data) | "What should I build next?" | **defer** — devOnly, sunset, "future revisit" | Medium |
| `health_scanner` / Health Scanner | `HealthScannerPanel` (600) | `useAuditSystem` + `useSpaghettiSystem` | (reads audit + spaghetti state) | none | Combined audit findings + spaghetti files in one view | `audit` (audit), `spaghetti` (spaghetti) | "Show me all health diagnostics" | **kill** — merge into `audit`; devOnly, not in layout | High |
| `advisor` / Advisor | `AdvisorPanel` (462) | `useGoalpostsSystem` | (reads `goalpostsProps.state` — identical to `goalposts`) | none | AI design proposals — **same data as `goalposts`** | `goalposts` (identical props) | "What does the AI recommend?" | **kill** — clone of `goalposts`; devOnly, sunset | High |
| `roadmap` / Roadmap | `RoadmapPanel` (534) | `useRoadmapSystem` | `GET /projects/{id}/roadmap`; `POST /roadmap/generate`; `GET /velocity`; `POST /roadmap/scan-todos`; `POST /roadmap/ethos`; `POST /roadmap/node`; `POST /roadmap/sprint`; GitHub sync | none (poll only while generating) | Visual project timeline, milestones, velocity, GitHub sync | — | "What's the project plan?" | **defer** — devOnly, not in layout; unique, unshipped | Medium |
| `opportunities` / Opportunities | `OpportunitiesPanel` (869) | `useOpportunitiesSystem` | `GET /projects/{id}/opportunities`; `GET /opportunities/summary`; `GET /pipeline/status` (30s, agent status); `POST /opportunities/refresh`; `POST /opportunities/dismiss`; `POST /opportunities/restore`; `POST /opportunities/export` | 30s (agent status, always on) | Unified improvement opportunities (architecture/tech-debt/naming) + SARIF/JSON/CSV export + dismiss/restore | `audit` (findings), `spaghetti` (claimed merge source — false) | "What should I fix, exportable?" | **keep** | High |
| `agent-ops` / Agent Operations | `AgentOpsPanel` (151) | inline `fetch` | `GET /projects/{id}/agents/status`; `GET /paperclip/skill-status`; `POST /paperclip/install-skill`; `POST /paperclip/uninstall-skill`; `POST /agents/{hr,researcher,custodian}/run` | none (hydration) | Agent engine config (HR/Researcher/Custodian), Paperclip skill install, push settings | — | "What are my agents doing?" | **keep** | High |
| `architecture` / Architecture | `ArchitectureDiagramPanel` (67) + `ArchitectureDiagramDetail` (419) | `useArchitectureSystem` | `GET /architecture/summary`; `GET /architecture/graph`; `GET /architecture/notes`; `GET /architecture/state`; `GET /acrs`; `GET /issue-links`; `POST /architecture/note`; `POST /acr`; `POST /issue-link` | none (hydration) | Interactive architecture diagram (xyflow/elk), notes, ACRs, issue links | `atlas` (overview), `trace` (graph nav) | "What does my system look like?" | **keep** | High |
| `concepts` / Concepts | `ConceptsPanel` (538) + `ConceptsDetail` (510) | `useConceptSystem` | `GET /projects/{id}/concepts`; `GET /concepts/stats`; `GET /concepts/questions`; `PATCH /concepts/{id}/{approve,archive,fresh}`; `DELETE /concepts/{id}`; `POST /concepts/question/answer` | none (hydration) | Business rationale, design decisions, domain knowledge (AI-seeded, user-curated) | — | "Why was this designed this way?" | **keep** | High |

### Notes on the table

- **"Poll (idle)" = none** for most panels. The majority of hooks fetch once
  on project hydration and do not poll when the pipeline is idle. The only
  steady-state idle polls are listed in §3. This is itself a finding: a
  panel's data goes stale silently when idle, with no refresh until a scope
  event, build, or manual action.
- **`advisor` is a clone of `goalposts`.** Both `panelContent['advisor']`
  (line 1312) and `panelContent['goalposts']` (line 1290) receive the
  identical `goalpostsProps.state` object with the identical prop list. The
  Phase 65 source comment on `advisor` says "functionality merged into
  Opportunities panel." It was not — it renders goalposts data, not
  opportunities data. See §4.
- **`file-tree` and `graph-structure` share an identical detail view.**
  `panelDetails['file-tree']` (line 1467) and `panelDetails['graph-structure']`
  (line 1485) are character-for-character the same `<FileExplorerDetail>` call
  with the same props — confirms evidence §1.2.

---

## §2. The Phase 65 merge — finished or not (§4.4 of the brief)

**Not finished. The claim is false for three of the four panels.**

Phase 65 source comments on `spaghetti`, `health_scanner`, and `advisor` say
"functionality merged into Opportunities panel." Tracing the actual data flow:

| Sunset panel | What it reads | What `opportunities` reads | Subsumed? |
|---|---|---|---|
| `spaghetti` | `useSpaghettiSystem` → `GET /spaghetti` (per-file refactor scores) | `useOpportunitiesSystem` → `GET /opportunities` (categorised improvement items) | **No.** Different endpoints, different data. Opportunities has no per-file refactor-urgency scores. |
| `health_scanner` | `useAuditSystem` + `useSpaghettiSystem` (audit findings + spaghetti files) | `useOpportunitiesSystem` | **No.** Health Scanner combines audit reports + spaghetti; Opportunities has neither. |
| `advisor` | `useGoalpostsSystem` → `GET /goalposts` (AI proposals) | `useOpportunitiesSystem` | **No — and worse.** `advisor` renders the *same* `goalpostsProps.state` as `goalposts`. It is a clone of goalposts, not a merge into opportunities. |
| `goalposts` | `useGoalpostsSystem` → `GET /goalposts` | (not claimed to merge) | n/a — comment says "future revisit with roadmap_layout_concept.png" |

### What would be lost by deleting the four

- **`spaghetti`**: per-file refactor urgency scores (composite of line count,
  coupling, symbol density, tech debt, epistemic confidence). Not present in
  `opportunities` or `audit`. **Real loss** — but the panel is `devOnly`,
  absent from the default layout, and ships to nobody. The hook
  (`useSpaghettiSystem`) still runs and fetches `GET /spaghetti` on every
  project switch regardless.
- **`health_scanner`**: a combined audit-findings + spaghetti-files view with
  AI handoff. Its data is a strict union of `audit` + `spaghetti`. If `audit`
  survives and `spaghetti` is killed, the audit panel plus a refactor-scores
  view would cover it. **No unique data.**
- **`advisor`**: nothing — it is `goalposts` with a different component skin.
  **Zero unique data.** Deleting it loses nothing that `goalposts` doesn't
  show (assuming `goalposts` survives or is deferred).
- **`goalposts`**: AI-generated milestones/proposals with product-intent
  Q&A. Unique. Its comment does not claim a merge; it says "future revisit."

### Why `opportunities` is still `devOnly` and out of the default layout

`panelRegistry.ts:355` sets `devOnly: true`. It is absent from `DEFAULT_LAYOUT`
(`layout.ts:79`). So the stated merge target ships to nobody — confirmed.
`useOpportunitiesSystem` is still instantiated unconditionally in `App.tsx:355`,
so its `GET /pipeline/status` 30s agent-status poll runs even though no user
sees the panel (see §3).

---

## §3. Duplicate-fetch audit (§4.2 of the brief)

### 3.1 Steady-state idle request rate

A project is selected, no pipeline stage is running, the `trace-pipeline`
panel is visible, the tab is visible. Hooks that fetch once on hydration and
do not poll are excluded (they contribute 0 to steady state). All hooks are
instantiated in `App.tsx` regardless of whether their panel is visible — only
two have a visibility gate (noted).

| Poller | Endpoint | Interval | req/min | Gated on panel visibility? |
|---|---|---|---|---|
| `App.tsx` health | `GET /health` | 5s | 12 | no |
| `App.tsx` scheduler | `GET /compute/scheduler/status` | 10s | 6 | no |
| `useLLMConfig` | `GET /llm/slots/status` | 10s idle / 3s active | 6 | no |
| `useEnrichment` | `GET /pipeline/status` (+ stage statuses while running) | 10s idle (every 10th tick of a 1s interval) | 6 | **yes** — `tracePipelinePanelVisible` |
| `usePipelineHealth` | `GET /pipeline/health` | 10s | 6 | **yes** — `tracePipelinePanelVisible` |
| `useOpportunitiesSystem` | `GET /pipeline/status` | 30s | 2 | no (hook always on; panel is devOnly) |
| `SidebarPipelineQueue` | `GET /system/pipeline-queue` | 10s | 6 | no |
| `App.tsx` license/admin | `GET /license` + admin batch | 1h | ~0 | no |

**Idle aggregate: ~44 req/min (~0.73 req/s)** across 6 distinct endpoints.
With the `trace-pipeline` panel hidden, the two gated pollers drop
(`/pipeline/status` from enrichment + `/pipeline/health` = −12 req/min) →
~32 req/min.

### 3.2 The duplicate: `/pipeline/status` is polled by two independent hooks

- `useEnrichment` polls `GET /pipeline/status` every 10s idle (via
  `refreshStageDataFromPipeline`, `useEnrichment.ts:908`) — gated on the
  trace-pipeline panel being visible.
- `useOpportunitiesSystem` polls `GET /pipeline/status` every 30s for agent
  status (`useOpportunitiesSystem.ts:140,154`) — **not gated**, and the
  opportunities panel is `devOnly` and absent from the default layout, so this
  poll runs for every user even though nobody sees its result.

Two independent hooks, two independent intervals, same endpoint. The
opportunities poll exists only to read `ps.agent` — a single field — and could
subscribe to the enrichment hook's already-fetched status instead.

### 3.3 Visibility gating is the exception, not the rule

Only `useEnrichment` and `usePipelineHealth` check panel visibility
(`tracePipelinePanelVisible`, threaded from `App.tsx:388`). The other ~18
hooks fetch on hydration unconditionally, and the always-on pollers
(`useLLMConfig`, `useOpportunitiesSystem`, `SidebarPipelineQueue`, scheduler,
health) run regardless of whether their panel is on screen. This is both a
performance finding and an IA finding: a panel's hook is composed at the App
root, not at the panel, so closing a panel does not stop its data fetches.

### 3.4 Hooks that fetch on every project switch but never poll when idle

These contribute to switch-time burst but not steady state. Several back
panels that are `devOnly`/unshipped still pay this cost on every project
switch: `useSpaghettiSystem`, `useGoalpostsSystem`, `useRoadmapSystem`,
`useOpportunitiesSystem`, `useArchitectureSystem`, `useConceptSystem`. Their
panels are never shown to a normal user, but their hydration fetches fire
anyway.

---

## §4. The §3.2 contradiction (Graph Scope vs Knowledge Status)

**Classification: different-source-of-truth bug (primary) + stale-state bug
(secondary).** Filed as a separate defect:
[`FINDING_status-no-idle-recovery.md`](FINDING_status-no-idle-recovery.md).

Short version: `Knowledge Status` reads `GET /projects/{id}/status` via
`useProjectManager`, which fetches once on project switch (with a 2-attempt
retry) and **has no idle re-poll** — its only periodic poll runs while
building and self-cancels when the build finishes (`useProjectManager.ts:268`).
If both hydration retries fail (the code comments anticipate the daemon being
busy), `projectStatus` stays `null`, the "Stats stale" badge arms, and nothing
re-fetches until a scope event or build. `Graph Scope` reads
`GET /trace/coverage` + `/trace/status` via `useTraceSystem`, which succeeded,
so it shows real 99.5% coverage. The "0 Total" alongside "31.9k Graph" is an
initialisation artifact: `IndexStatusCard` zeroes `total_documents` from the
null `projectStatus` else-branch while sourcing the Graph cell from a
different, healthy hook (`traceStatus.counts.nodes`).

---

## §5. Settings-vs-panel duplication (§4.5 of the brief)

### 5.1 Scope configuration — three surfaces

| Surface | What it edits | Mechanism | Can do that others cannot |
|---|---|---|---|
| Settings → Sources & Scope (`Sources.tsx`, 505 LOC) | `include_globs`, `exclude_globs`, `use_gitignore`, `max_file_bytes`, `hard_limit_bytes` | `handleProjectConfigChange` → debounced autosave to project config | Raw glob text editing, `.gitignore` toggle, size limits, auto-detect stack, presets |
| `file-tree` panel (`FolderTreePanel`, 460 LOC) | `includedPaths`, `pathWeights`, `excludedPaths`, named scopes, pinned files | `handleToggleInclude` → `updateIncludedPaths`/`addScopeFiles`; `handleToggleExclude` → `updateTraceIgnore` + `applyVendorProposals` | Tree navigation, per-path weights, named scopes (Phase 120), pin files, see live coverage impact |
| `graph-structure` panel (`GraphStructurePanel`, 672 LOC) | trace exclude patterns | `onAddExcludePattern`/`onRemoveExcludePattern` → `updateTraceIgnore` | See coverage summary (traced/stale/untraced), trace-all/retrace-stale. **Detail view is a byte-for-byte duplicate of `file-tree`'s detail.** |

**The split that matters:** Settings writes `exclude_globs` (project config);
`file-tree`/`graph-structure` write `trace.ignore_patterns` (a different
config field) *and* `exclude_globs` via `applyVendorProposals`
(`useDashboardPanels.tsx:656-668`). The code explicitly calls both endpoints
"so the toggle has unified exclude-from-everything semantics." Two config
fields, three UIs, a manual dual-write to keep them in sync — a latent
source-of-truth split.

### 5.2 Reset / destroy — three surfaces

| Surface | Operations | Scope options |
|---|---|---|
| Settings → Danger Zone (`DangerZone.tsx`, 353 LOC) | Rebuild, Reset, Recover-from-snapshot | Rebuild: all/sync/enrichment; Reset: all/enrichment/finalize/code-index; Recover: per-stage |
| Settings → Selective Reset (`SelectiveReset.tsx`, 108 LOC, developer scope) | Reset Atlas, Reset Group Reasoning, Reset Deep Enrichment | Atlas / group-reasoning / deep-enrichment (6-10) |
| `build` panel (`BuildCard`, 72 LOC, devOnly) | Manual rebuild | Index build only (`POST /projects/{id}/build`) |

**Overlap:** Danger Zone "Reset Enrichment" (6-15) overlaps Selective Reset
"Reset Deep Enrichment" (6-10) — the latter is a subset. The `build` panel's
"rebuild" is a different operation (code-index build via `buildProject`) than
Danger Zone's "rebuild" (pipeline rebuild via `rebuildPipeline`/`triggerRebuild`),
but both are labelled "rebuild" — a naming collision. The `build` panel is
`devOnly` and not in the layout, so the collision only affects dev-mode users.

---

## §6. Consolidation proposal (recommendation)

### 6.1 Headline: 29 → 18 (16 active + 2 deferred)

Eleven panels are killed or absorbed. Two are deferred behind the dev flag for
a future decision. Sixteen survive as active panels.

### 6.2 Merge map

| Killed / absorbed panel | Target | What survives from each side |
|---|---|---|
| `context-options` | `search` | The k/maxChars/toggle controls become a collapsible "Context options" section inside the consolidated search panel. Same hook (`useSearchContext`), no data change. |
| `results` | `search` | The chunk list + preview pane become the search results section. Same hook. |
| `context-output` | `search` | The assembled-context output becomes a "Copy prompt" section. The `POST /context` call stays. |
| `index-health` | `status` | The composite health score + coverage metrics fold into Knowledge Status as a "Health" row. `index-health` reads the same `projectStatus` + `traceCoverage` + enrichment state — no new fetch needed. |
| `graph-structure` (summary) | `trace-pipeline` | The coverage summary (traced/stale/untraced/excluded) + trace-all/retrace-stale controls move to the top of Graph Enrichment as the "queue" section. Coverage is pipeline input state; it belongs with the pipeline. |
| `graph-structure` (detail) | `file-tree` | The detail view is already a duplicate of `file-tree`'s detail. Delete it; the expand action on the coverage summary opens `file-tree`'s detail instead. |
| `health_scanner` | `audit` | The combined audit+spaghetti view folds into Audit as a "file scores" tab. Audit already owns the audit findings; the spaghetti scores become a tab inside it. |
| `build` | Danger Zone + `trace-pipeline` | The manual rebuild button is redundant with the Phase 117 scoped rebuild controls in `trace-pipeline` and Danger Zone. devOnly, not in layout. |
| `llm-status` (panel) | Settings → AI Models + `SidebarAIGateway` | The panel and its detail overlay both render `AIModelsSettings` — the same component as the Settings page. The sidebar widget is the live view (Phase 119). Sunset (Phase 74). |
| `deep-analysis` (panel) | Settings → Deep Analysis | The panel renders `DeepAnalysisSettings` — the same component as the Settings page. Duplicate. |
| `advisor` | (delete) | It is a clone of `goalposts` (identical `goalpostsProps.state`). Nothing unique. |

### 6.3 Deferred (keep in registry behind dev flag, not in default layout)

| Panel | Reason to defer, not kill |
|---|---|
| `goalposts` | Unique AI-milestones data. Source comment says "future revisit with roadmap_layout_concept.png." Not a merge candidate. |
| `roadmap` | Unique timeline/velocity/GitHub-sync data. Unshipped but substantial (534 LOC component, 290 LOC hook). Distinct from `goalposts`. |

### 6.4 Surviving active set (16)

`log-console`, `usage-guide`, `mcp-snippet`, `status` (+health),
`search` (+context flow), `file-tree` (+graph-structure detail),
`trace`, `trace-pipeline` (+graph-structure summary), `atlas`,
`token-budget`, `audit` (+health_scanner), `activity-heatmap`,
`agent-ops`, `architecture`, `concepts`, `opportunities`.

### 6.5 What this does not decide

- Whether `trace` and `architecture` should merge (both are graph-navigation
  surfaces over different graphs). They share an interaction model but not
  data. Left for D1.
- Whether `atlas` and `architecture` should merge (overview vs interactive
  diagram). Left for D1.
- Whether `token-budget` should fold into `trace-pipeline` (budget is pipeline
  cost) or stay standalone. Left for D1.
- Whether `usage-guide` should become an onboarding/empty-state rather than a
  panel. Left for D1.

---

## §7. Taxonomy proposal (§4.6, provisional pending R3)

Derived from the surviving panels' actual data sources and the questions they
answer, not from the existing `status`/`search`/`context`/`config` labels
(which are 17/4/4/4 and read by nothing — evidence §1.1).

| Proposed category | Panels | Unifying question |
|---|---|---|
| **Pipeline** | `trace-pipeline`, `status`, `token-budget`, `activity-heatmap` | "Is it built, is it running, what did it cost?" |
| **Scope** | `file-tree` | "What's in my knowledge?" |
| **Explore** | `search`, `trace`, `atlas`, `architecture` | "Find and navigate code" |
| **Insight** | `audit`, `concepts`, `opportunities` | "What should I know or fix?" |
| **Operate** | `agent-ops`, `log-console`, `mcp-snippet`, `usage-guide` | "Run and configure the tool" |
| **Deferred** (dev only) | `goalposts`, `roadmap` | (future) |

This is 4/1/4/3/4/2 — no category dominates. The existing `category` field is
written 29 times and read zero times for UI (evidence §1.1), so adopting this
taxonomy is a write-only change until `PanelPicker` and `getPanelsByCategory`
are wired to use it.

**Where this may disagree with R3:** R3 derives a task model (JTBD). If R3's
tasks cluster differently — e.g. it separates "monitor" (is it fresh/running)
from "build" (run/rebuild the pipeline) — the Pipeline category above should
split. That disagreement is itself a finding for D1.

---

## §8. Bug list (observation, separated from design opinions)

Genuine defects found during the audit. The contradiction is filed separately;
the rest are noted here for D1/future phases.

1. **`/status` has no idle recovery poll** — Knowledge Status can stay
   permanently zeroed after a transient hydration failure. Filed as
   [`FINDING_status-no-idle-recovery.md`](FINDING_status-no-idle-recovery.md).
2. **`/pipeline/status` is double-polled** — `useEnrichment` (10s, gated) and
   `useOpportunitiesSystem` (30s, ungated, panel is devOnly) both poll the
   same endpoint independently (§3.2).
3. **DevOnly/unshipped hooks fetch on every project switch** —
   `useSpaghettiSystem`, `useGoalpostsSystem`, `useRoadmapSystem`,
   `useOpportunitiesSystem` hydrate for panels a normal user never sees
   (§3.4). `useOpportunitiesSystem` additionally polls every 30s.
4. **`advisor` is a clone of `goalposts`** — identical props, different
   component. The Phase 65 comment claims a merge into `opportunities` that
   never happened (§2).
5. **Scope config has two write targets** — Settings writes `exclude_globs`;
  `file-tree`/`graph-structure` write `trace.ignore_patterns` + `exclude_globs`
  via a manual dual-write to stay in sync (§5.1). A latent source-of-truth
   split.
6. **"Rebuild" names two different operations** — `build` panel =
  code-index build (`buildProject`); Danger Zone = pipeline rebuild
  (`rebuildPipeline`/`triggerRebuild`). Same label, different semantics (§5.2).
7. **Baseline disagreement:** all 29 panels have content wired (contrary to
   evidence §1.1's "4 render nothing"). The four render placeholder/empty
   states, not missing wiring. Flagged per the brief's rule (top of this doc).

---

## §9. What was not verified

- **No live daemon session.** Endpoints and poll intervals are traced from
  source (`useApiClient` method names + `setInterval` sites), not observed on
  the wire. The api-client method→URL mapping was inferred from method names
  (e.g. `getProjectStatus` → `GET /projects/{id}/status`); a few bare
  `fetch()` calls in `useDashboardPanels.tsx` and `useConceptSystem.ts` were
  read directly.
- **No measurement of the switch-time fetch burst** (all hydration fetches
  firing at once on project change). §3.4 notes it qualitatively; quantifying
  it needs a live session.
- **No verification of whether `goalposts`/`roadmap` data is actually
  populated** by the backend for a real project — their hooks run, but their
  endpoints may return empty without the generate action.


---

## Reviewer feedback — 2026-09-04, appended post-run

**From:** the phase's coordinating session. **Appended after this document
was written. Nothing above has been edited or removed.**

### Why this section exists

You ran between roughly 03:04 and 03:11 while the briefs were being
revised underneath you. Two changes landed during or after your run that
you could not have seen. Neither invalidates this document, but both
change how `D1` should read parts of it.

**1. Three decisions were made (README decision log, 2026-09-04):**

- **Free-form drag-and-drop arrangement: removed.**
- **Per-user layout persistence: removed.**
- **Compact = a small window shape for the desktop app**, carrying a
  reduced information set. The VS Code panel (~320px) is *interesting,
  not decided* — `D1` probes it, does not design it.

**2. The hidden panels are unfinished work, not a product signal.**
Eric, verbatim:

> *"hidden panels are things I didn't ask for, half built ideas and
> partial plans eventually rolled into other plans, none are prepared
> for users and are behind the dev build."*

So the 19 non-default panels are development residue — speculative
features and superseded partial plans. Their absence from the
hand-tuned layout (`00b`) says **nothing** about user need in either
direction. See `00b` §3.3 (rewritten) and `00_EVIDENCE` §1.3 (new).

**Correction to the "behind the dev build" half:** it holds for only
**8** of the 19. The other **11 appear in an ordinary user's panel
picker** — `usage-guide`, `search`, `context-options`, `results`,
`context-output`, `trace`, `deep-analysis`, `index-health`,
`token-budget`, `activity-heatmap`, `architecture`. That gating gap is a shipping-quality defect, independently fixable.

**Retraction — the baseline was wrong, and R2 caught it.** An earlier
version of this block claimed `activity-heatmap` also had "no content
wired" and rendered an empty panel. That is false. **All 29 registry ids
have a `panelContent` entry.** The baseline's extraction pattern missed
four panels written as ternaries
(`'activity-heatmap': props.activityData ? (…) : (…)`).
`activity-heatmap` is wired, has a real data source
(`GET /projects/{id}/activity`, fetched at `App.tsx:895`) and a proper
empty state. Retracted in `00_EVIDENCE` §1.1. **Where your document
repeated the "no content wired" claim from the baseline, it inherits
this error — please correct it.** The dev-gating gap itself stands and
is independently verified.

### Specific to R2 — two things changed, one tension to resolve

**1. Your kill verdicts are reinforced, not threatened.** You killed on
duplication and merge grounds. Eric's correction adds an independent
reason: most of what you killed was never finished or intended to ship.
The posture for the 19 non-default panels is now **assume delete;
require a positive argument to keep** — which is close to where you
already landed. Where you hedged on a non-default panel, you can harden.

**2. You now own a new, independently shippable change set: the
dev-gate call.** For each of the 11 ungated panels listed above,
recommend `devOnly: true` or removal from the registry. Present it as
its own small diff sketch, not folded into the consolidation proposal —
it can ship ahead of any redesign. Please also file the
`activity-heatmap` empty-panel case as a `FINDING_*.md`; it is a live
user-facing defect, not a design opinion. (Your
`FINDING_status-no-idle-recovery.md` is exactly the right shape.)

**3. Tension to resolve — `graph-structure`.** You verdict it **kill**,
splitting it: summary → `trace-pipeline`, detail → `file-tree`. That is
defensible, but note `00b` §1: **Graph Scope is the single panel Eric
enlarged most (+73%, height 15 → 26)** — the strongest signal in the
only real usage evidence we have. `00b` §3.5 reads that enlargement as
"it holds an unbounded queue list, and lists want height."

This is not necessarily a contradiction — a redistribution can preserve
the content while killing the container. But it needs to be argued
explicitly rather than passed over. Please add a short section stating
where the Queue list lands, at what height, and why that serves the need
Eric was manually compensating for. If the answer is "it doesn't fit in
`trace-pipeline`", that is an argument for keeping the panel.

### Content review — 2026-09-04

**Verdict: accept, and this is the strongest document in the set.**

**Your disagreement was right and mine was wrong.** I re-ran the
extraction: 29 content keys, 29 registry ids, zero unwired. The
ternary-form entries defeated my pattern. The baseline is retracted and
credits you. This is exactly the behaviour the brief asked for —
flagging a disagreement with your own measurement rather than silently
substituting — and it caught a real error that had already propagated
into two commits and three documents.

**Citations spot-checked and verified exactly:**
- `useOpportunitiesSystem.ts:140,154` — the 30s `getPipelineStatus`
  agent poll is there, reading only `ps.agent`. Confirmed.
- `useDashboardPanels.tsx:656-668` — the `applyVendorProposals`
  dual-write is there, with the comment explaining the unified
  exclude semantics. Confirmed.

One refinement: that opportunities poll *is* gated on
`document.hidden` (an F-11 tab-visibility guard). Your table's column
asks about *panel* visibility, so the "no" is correct as written — but
`D1` should know the tab guard exists so the 44 req/min figure is
understood as "visible tab, idle".

**Findings `D1` must not lose:**
- **~44 req/min idle across 6 endpoints**, and hooks composed at the App
  root so closing a panel does not stop its fetches. That is an IA
  argument, not just a perf one — it says the panel is not the unit of
  data ownership, which any redesign has to fix.
- **A devOnly panel nobody can see polls every 30s for every user.**
- **The `exclude_globs` / `trace.ignore_patterns` dual-write** is a
  latent source-of-truth split behind three UIs. Flag it to `D1` as a
  reason the three scope surfaces must collapse, not merely be tidied.
- `FINDING_status-no-idle-recovery.md` is exactly the right shape:
  root-caused, severity-rated, read-only. More like that, please.

**Still outstanding:** the `graph-structure` tension raised in the
feedback section above. It is the one verdict in your table that
collides with `00b`, and it needs the Queue-list answer before `D1` can
act on it.
