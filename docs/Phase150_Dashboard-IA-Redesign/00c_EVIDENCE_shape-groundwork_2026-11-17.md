# Phase 150 — Shape Groundwork Evidence, 2026-11-17

**What this is:** verified repo evidence gathered before the impeccable `init` (PRODUCT.md) and `shape` passes for **S4 Compact**, **S2 chrome**, and the **Agent pane** — the next steps decided in the README decision log on 2026-11-17. Read-only workflow `wf_44dd2aa1-aa6`: five explorers (E1 product truth, E2 Compact data, E3 agent signals, E4 chrome inventory, E5 visual world) plus fact-checkers. **110 claims checked; 105 held; 5 corrected (below).** Each claim is marked CONFIRMED (read in a source) or INFERRED (reasoning).

**Status of the product-truth section:** these are *candidate* PRODUCT.md facts from repo evidence. They are not approved; PRODUCT.md is written only after Eric's answer round.

---

## Headline findings

- **The desktop app — Compact's intended home — cannot be built or run today.** `src-tauri/binaries/` is empty (the `prep-daemon` sidecar is missing); `devPath` is `http://localhost:5174` while Vite serves `:5274` (`cf5877ea`); the newest built `Info.plist` (Feb 2026) still carries the dead codename. Tauri is **v1** (1.8.3) with one window, no multi-window, no tray, no always-on-top, no `minWidth`, and no `minimumSystemVersion` (container queries need Safari 16+).
- **In the desktop app the pipeline queue likely shows empty:** `SidebarPipelineQueue` uses a raw `fetch` with no Bearer token (`SidebarPipelineQueue.tsx:167-169`), while a sidecar-launched daemon enforces `PREP_DAEMON_TOKEN` (`server.py:236-252`, `main.rs:109-112`). INFERRED; unverified because the shell does not run.
- **Agent telemetry is per-project only in part.** `audit_log.db` `mcp_tool_call` rows: 874 of 1,121 current-schema rows attributed to a project; routing failures (205 `ProjectSelectionAmbiguousError`) are recorded with `project_id` NULL; legacy rows (before 2026-09-06) carry no project. Client identity per MCP session is recorded. **"Connected" is not detectable** for stdio clients; the only signal is the age of the last call.
- **"Fresh" has four competing definitions** in code and spec (pipeline coverage, `stale_count`, CodeIndex `last_build_at`, a composite); the D1b spec (§4.1) and plan (T7) disagree; four different "last build" timestamps for one project fall within two hours.
- **49 crashed runs exist across 9 project ids and are rendered nowhere;** surfacing them naively would raise months-old alerts.
- **No `pipelineHeadline()` exists;** `resolveRow` is a local closure in `GraphEnrichmentPipeline.tsx:1129`; STALLED is undefined in REFERENCE §7.
- **35 chrome elements, 3 toast systems (one dead), 4 fixed `top-0` banners, an unused `--z-*` token scale.**

## Fact-check corrections

| Explorer | Claim (abridged) | Correction |
|---|---|---|
| E1 / Operating Context | A daemon stall freezes the entire dashboard; UI/API desync class accounts for 7 of 17 Phase 145 findings | The freeze part holds. But R3 says the 7 of 17 findings are T1 ('is the pipeline running, which stage') answered wrongly. These are cross-surface stage-state disagreements. R3 does not call them a general 'UI/API desync class'. Cite the 7/17 to T1, not T6. |
| E1 / Capabilities and Constraints | 1. Six MCP tools with listed roles | There are seven core tools. prep_projects is the seventh: it lists registered projects and their Serve status. The marketing DEMO_TABS shows six tool tabs plus a seventh 'IDE Agent' tab, which is not a tool. |
| E1 / Evidence on Hand | 3-20x compression and <100ms latency appear on marketing but are not surfaced in the dashboard | Both figures appear on the marketing page, and no panel shows an aggregate compression or latency metric. Compression is surfaced in part, though: packages/ui CitationBlock shows a per-citation compression ratio ('N.Nx' when the ratio is above 1.05) inside ContextViewer. So 'not surfaced' should read 'no aggregate metric; compression appears only per citation in the context viewer; latency is not shown'. Also, R3 G6  |
| E2 / items | 1 fresh | The 5s poll at useProjectManager.ts:400-437 runs only while the selected project reports building=true and the client did not start that build (the guard is at :405-406). It is not a steady 5s poll. Status is otherwise fetched on demand (:259, :300, :497). The /status payload also has a `sync` key (watch.py:63). `observations` is included only when total>0 (watch.py:65-66). The rest holds: deriveStatus order (:21-28) |
| E2 / items | 4 alerts | Partly wrong. The sub-claim 'No unified alert source exists' is overstated. src/prep/core/alert_queue.py is an in-memory AlertQueue for immune-system (antibody) alerts. immune_watcher.py:87 pushes to it and mcp/server.py:1613-1614 drains it into prep() responses. It is agent-facing, not exposed to the dashboard. The barrier items hold: STALE_THRESHOLD is 60 min (BarrierIndicator.tsx:6, :22-24) and 'Pipeline appears s |

---

## E1 — Candidate product truth (for PRODUCT.md; unapproved)

**Platform:** `web` — The dashboard is a React/Vite web app (src/prep/dashboard, components in packages/ui) that talks to the daemon's HTTP API at :8400 (CLAUDE.md Architecture). It runs in a browser through `prep ui` ("Open the dashboard in your browser", README.md GUI section). It is also wrapped in Tauri v1: src/prep/dashboard/src-tauri/tauri.conf.json has devPath http://localhost:5174, distDir ../dist, productName "SourcePrep", a default window of 1200x800 that can be resized and has no minimum size, and a bundled externalBin binaries/prep-daemon. A native wrapper around a web app still counts as web. One nuance: Phase 150 defines Compact as "a small window shape for the desktop app ... not a browser breakpoint" (Phase150 README decision log, 2026-09-04). The web codebase therefore has to serve both a browser tab and a desktop window, with tiers based on container size (D1b T0–T4). That is still the web platform, not adaptive native. The VS Code extension webview (packages/vscode) is a probe that the team has not committed to (README decision log, 2026-09-04).

### Users

The primary user is a developer who works alongside AI coding agents (Claude Code, Cursor, Windsurf, Codex, Copilot and others over MCP) on their own machine. They run SourcePrep so the agent starts from a structural map of the codebase, not from grep. The dashboard is the place where that person, as a human, supervises things. The task model segments by situation, not by persona.

- First run: no index yet. They need to get it built and connect their IDE.
- Steady state: the agent is working and the user is mostly not looking. They need ambient confidence about four things: is it fresh, is it running, is the agent connected and getting good context, are there any alerts.
- Active build: they watch pipeline progress, cost, and LLM capacity.
- Incident: something stalled, so they need logs and state right away.
- Explore (weekly): search, blast radius, audit, design rationale.

The only users observed so far are the founder dogfooding the product and the agents themselves. The product is in closed beta. Teams and Enterprise buyers (team leads, admins) are on the pricing page as "coming soon" and are not dashboard users today.

<details><summary>Claims and sources</summary>

- **CONFIRMED** — The dashboard is the local single-user dashboard and belongs to the open-source surface. Multi-tenant org features (SSO, RBAC, audit-log storage) live in a separate proprietary backend. *(CHARTER.md 'What is open source and what is not')*
- **CONFIRMED** — Tasks are segmented by situation (first run, steady state, active build, incident, explore), and personas are deliberately not invented. *(docs/Phase150_Dashboard-IA-Redesign/R3_task-model-jtbd.md:98,200; R3_FINDINGS_task-model.md §2)*
- **CONFIRMED** — The steady-state user supervises an agent, not a build. *(Phase150 README decision log 2026-09-08 (Compact definition); R3_FINDINGS §4)*
- **CONFIRMED** — SourcePrep is in closed beta. The CTAs request beta access by email, and the beta-mode flag defaults to ON. *(websites/apps/marketing/src/app/pricing/page.tsx ('SourcePrep is in closed beta'); websites/apps/marketing/src/lib/beta.ts)*
- **INFERRED** — Most of the evidence base for the task model comes from founder dogfooding, Phase 145 findings, and smoke assertions. No external user research exists. *(R3_FINDINGS provenance labels [O]/[S]/[I]; R3_task-model-jtbd.md:200 excludes 'user research with actual humans')*
- **CONFIRMED** — Teams and Enterprise are not available yet (they show 'Coming soon' and 'Join the waitlist'). *(websites/apps/marketing/src/app/pricing/page.tsx Teams/Enterprise cards)*

</details>

### Product Purpose

SourcePrep is the prep step before any AI call. It builds a persistent, local index of a codebase: a structural graph of imports, call chains and symbols, plus semantic embeddings and optional LLM enrichment. It then serves bounded, source-cited context to AI coding agents over MCP, so the agent starts from the whole picture instead of keyword guesses.

The dashboard exists so that the human can trust what the agent is getting. It shows whether the index is fresh, whether the pipeline is running, whether the agent is connected and getting good context, and whether anything needs attention. It also lets the user explore what SourcePrep knows: search, impact, atlas, audit and concepts. It is a set of answers to known questions, not a canvas of panels.

<details><summary>Claims and sources</summary>

- **CONFIRMED** — The tagline is 'SourcePrep: prep the context before any AI call'. It builds a persistent semantic index and serves bounded, source-cited context on demand. *(README.md intro; pyproject.toml description)*
- **CONFIRMED** — The marketing body says: 'Run prep before grep'. The agent otherwise orients itself by opening files and grepping 'one guess at a time'. *(websites/apps/marketing/src/app/page.tsx:45-50)*
- **CONFIRMED** — The thesis of Phase 150 is that the dashboard is 'a panel container that has been mistaken for a product' and should become 'an answer to a set of questions'. *(docs/Phase150_Dashboard-IA-Redesign/README.md opening + 'Why this phase exists')*
- **CONFIRMED** — The Compact truth contract covers four things: fresh, running, agent-connected-and-getting-good-context, and active alerts. *(Phase150 README decision log 2026-09-08 and 2026-11-17)*
- **CONFIRMED** — 'Is my agent connected and getting good context?' is not answered anywhere in the dashboard today. The human cannot see what the agent was told. *(R3_FINDINGS T12, gaps G1/G8)*

</details>

### Positioning

SourcePrep adds to the agent tools a developer already uses; it does not replace them. It is one MCP server that every client picks up.

- Against cloud codebase indexers (Greptile, Cursor's built-in indexing), it is local-first: code stays on the machine by default, and cloud LLMs are opt-in BYOK.
- Against local structural and search tools (GitNexus, Serena, bloop, Grepai, Vexp and others), it competes on structural graph plus semantic search, continuous enrichment, drift detection, and token efficiency.
- It is Apache-2.0 open source. Paid tiers sell convenience and infrastructure, never capability.

As a dashboard, it should behave like the opinionated tools where the vendor knows the data model (Linear, Vercel, Sentry's issue stream), not like Grafana or Datadog canvases.

<details><summary>Claims and sources</summary>

- **CONFIRMED** — Marketing says: 'We don't replace your tools — we make them better', and 'One MCP server, every client'. *(websites/apps/marketing/src/app/about/page.tsx; page.tsx Integrations section)*
- **CONFIRMED** — The comparison with Greptile is cloud upload versus local-first. 'Code never leaves your machine by default — cloud LLMs are strictly opt-in (BYOK)'. *(websites/apps/marketing/src/app/compare/prep-vs-greptile/page.tsx)*
- **CONFIRMED** — The competitor matrix names GitNexus, Serena, Understand-Anything, bloop, Grepai, Empirica and Vexp. Its axes include graph construction, search, context delivery, token efficiency, LLM augmentation, continuous enrichment and drift detection. *(packages/ui/src/components/marketing/CompetitorMatrix.tsx:20-27,60-359)*
- **CONFIRMED** — Arrangeable canvases survive only where the vendor does not know the data model. SourcePrep knows what a code index is, so it belongs with Linear, Vercel and Sentry. *(docs/Phase150_Dashboard-IA-Redesign/R1_FINDINGS_competitive-patterns.md §2.1-2.2)*
- **CONFIRMED** — Paid tiers add convenience (signed installers, hosted team infrastructure, support), never capabilities. *(pricing/page.tsx header copy; CHARTER.md 'No capability paywalls in the engine')*

</details>

### Operating Context

The product runs on the developer's own machine. A Python daemon on 127.0.0.1:8400 hosts the Rust engine, the MCP server and the HTTP API. The dashboard is either a browser tab (`prep ui`, dev server :5174) or the Tauri desktop app, which bundles the daemon and opens a 1200x800 resizable window.

Users glance at it beside an IDE or terminal where an agent is working, so it is often a secondary, half-visible window. That is why Compact is designed as a small desktop window shape.

Builds can be long. Large repos take 45-90 minutes per rebuild, and the enrichment pipeline calls LLMs. The primary target is Ollama Cloud; local models and BYOK frontier APIs are also supported. As a result, stalls, daemon restarts and a daemon that is down are normal conditions the UI must survive.

Supported OSes today are macOS and Windows, self-distributed. Linux and the Microsoft Store are planned. The Mac App Store will never be supported, because sandboxing blocks the filesystem access the indexer needs.

<details><summary>Claims and sources</summary>

- **CONFIRMED** — The daemon runs on :8400, the dashboard on :5174, and the Tauri HTTP scope is limited to http://127.0.0.1:8400/*. *(CLAUDE.md Key Ports; src/prep/dashboard/src-tauri/tauri.conf.json allowlist.http.scope)*
- **CONFIRMED** — The Tauri window is 1200x800 and resizable with no min size. The daemon ships as externalBin binaries/prep-daemon. *(src/prep/dashboard/src-tauri/tauri.conf.json windows[0], bundle.externalBin)*
- **CONFIRMED** — The app starts the background daemon automatically. Power users can run `prep serve` instead. *(websites/apps/docs/src/app/getting-started/page.tsx (file has uncommitted edits from another session))*
- **CONFIRMED** — Compact is a real desktop window shape, not a browser breakpoint. *(Phase150 README decision log 2026-09-04)*
- **CONFIRMED** — A daemon stall freezes the entire dashboard. The UI/API desync class accounts for 7 of 17 Phase 145 findings. *(R3_FINDINGS T1, T6 (145 finding 2m))*
- **CONFIRMED** — Ollama Cloud is the primary LLM target. Local LLMs are secondary. *(founder memory project_llm_strategy.md (2026-05-14); marketing page.tsx:231-232 'Any LLM — Ollama (local or cloud), or frontier APIs')*
- **INFERRED** — macOS and Windows are supported today. Linux and the MS Store are planned. The Mac App Store is never possible. *(founder memory project_distribution_channels.md; NOT yet reconciled with hero 'MAC / WIN / LINUX' (packages/ui/src/components/marketing/heroes/yale.tsx:27))*
- **INFERRED** — Large repos take 45-90 minutes per rebuild. *(founder memory project_phase145_uat_baseline_strategy.md)*
- **INFERRED** — The dashboard is usually a secondary window beside an IDE, not a focused full-screen app. *(Derived from R3 §2.2 steady-state ('user mostly not looking') and the Compact window decision)*

</details>

### Capabilities and Constraints

The six MCP tools are:
- `prep`: orientation
- `prep_search`: semantic search with intent routing
- `prep_impact`: blast radius
- `prep_audit`: structural findings plus SARIF enrichment
- `prep_observe`: persistent agent memory
- `prep_concepts`: design rationale and antibodies

The dashboard parallels these with monitor surfaces (stat rail, pipeline, scope or coverage, agent) and explore surfaces (Search, Impact, Atlas, Architecture, Audit, Concepts). Settings covers MCP connection, AI Gateway, token budget and projects.

Per project there are two toggles: Serve over MCP (exposure only) and Auto-run (drives every pipeline gate). There is a single Run button. The Agent pane will be built from existing data: Serve state, `mcp_tool_call` telemetry, and GET /projects/{id}/observations.

Constraints:
- Free-form arrangement and per-user layout persistence are removed.
- New panels land devOnly until placed.
- Pause All is deferred until Phase 148's S0 exists.
- Project register and remove are CLI-only today.
- Antibodies, SARIF enrichment, observations and 'what my agent received' have no UI yet.
- Pipeline progress and stage state have a history of being wrong, so every stat needs one owning endpoint.

Terminology: SourcePrep in UI, prep in code. Also: Serve over MCP, Auto-run, Pipeline (Sync → Enrich → Finalize), Coverage (formerly Graph Scope strip), Knowledge Status, Atlas, Concepts, Observations, Immune System/antibodies, Standard (explore) vs Compact (monitor).

<details><summary>Claims and sources</summary>

- **CONFIRMED** — There are six MCP tools, with the roles listed above. *(CLAUDE.md 'SourcePrep MCP Tools'; marketing page.tsx:11-17 DEMO_TABS)*
- **CONFIRMED** — Serve over MCP is exposure only. auto_rebuild.enabled drives every gate, and there is one Run button. *(Phase150 README retroactive rows 2026-09-11, 2026-09-16)*
- **CONFIRMED** — A project that is not served returns PROJECT_NOT_SERVED with instructions to turn on Serve over MCP in the dashboard. *(src/prep/mcp/server.py:760-775)*
- **CONFIRMED** — The Agent pane will read Serve state, mcp_tool_call telemetry and GET /projects/{id}/observations. It will raise two deterministic alerts. *(Phase150 README decision log 2026-11-17; src/prep/api/routers/observations.py:85; src/prep/mcp/server.py:4421)*
- **CONFIRMED** — Drag arrangement and layout persistence are removed. New panels are devOnly until placed (S7). *(Phase150 README decision log 2026-09-04, 2026-09-08)*
- **CONFIRMED** — Pause All is deferred. Compact ships without it until S0 exists. *(Phase150 README decision log 2026-11-17)*
- **CONFIRMED** — The following have no dashboard UI: observations (G1), antibodies (G2), action feedback (G3), project CRUD (G4), SARIF (G5), and the agent payload view (G8). *(R3_FINDINGS §5)*
- **CONFIRMED** — The 'one owning endpoint per stat' rule exists to remove the Phase 145 desync class. *(Phase150 README decision log 2026-11-07 (per-pane state strips))*
- **CONFIRMED** — The code still gates the Free tier at 3 projects and gates archeology at Pro (MONTHLY). Its docstring prices ($7/month, $79 perpetual) differ from the pricing page. *(src/prep/core/feature_gate.py:1-16,44-69; src/prep/api/routers/projects/crud.py:61-70)*
- **CONFIRMED** — Brand is SourcePrep in UI-facing text and prep in code identifiers. *(founder memory project_brand_split.md; tauri.conf.json productName 'SourcePrep')*

</details>

### Brand Commitments

- **Name.** The product is SourcePrep in all human-facing text. Code identifiers (CLI, MCP tool names, env vars, packages) stay `prep`. CoDRAG and RunPrep are dead names and never appear.
- **Voice.** Lead with the plain-language outcome, for example "better context for your AI" or "is it fresh, is it running". Jargon such as epistemic, stage counts like "15-stage", and AST is supporting detail for technical readers, never the headline.
- **Hero.** The marketing home hero and tagline are off-limits for autonomous edits. Flag changes; don't make them.
- **Licensing and trust.** Apache-2.0 permanently, with contributions under DCO and no CLA. There is no source-available flip and no capability paywall in the engine.
- **Privacy.** The local-first promise stands: code and indexes stay on the machine, and the desktop app and daemon send no telemetry or phone-home. A cloud LLM is the user's opt-in BYOK.
- **Platform claims.** Never claim the Mac App Store. Linux is "planned", not "experimental".

<details><summary>Claims and sources</summary>

- **CONFIRMED** — Marketing copy leads with a plain-language outcome. Jargon is supporting detail only. *(founder memory feedback_marketing_voice.md (2026-04-21). The repo partly agrees: the marketing body leads with 'Run prep before grep' (page.tsx:47))*
- **CONFIRMED** — The home hero is off-limits for autonomous edits. *(founder memory feedback_do_not_touch_hero.md)*
- **CONFIRMED** — The hero headline itself uses 'epistemic context', which is in tension with the voice rule. The memory says to flag it for review, not rewrite it. *(packages/ui/src/components/marketing/heroes/yale.tsx:22; README.md tagline; feedback_marketing_voice.md)*
- **CONFIRMED** — Apache-2.0 is permanent, contributions use DCO not CLA, there is no source-available flip, and there are no capability paywalls. *(CHARTER.md (draft status noted); docs/Phase142_OSS-First/LICENSING_RECOMMENDATION.md:11-15; LICENSE; NOTICE)*
- **CONFIRMED** — The desktop app and the local prep daemon ship no telemetry, crash reporting or behavioral tracking. Open-source builds make no license calls. *(websites/apps/marketing/src/app/security/page.tsx)*
- **CONFIRMED** — The copyright holder is Magnetic Anomaly LLC. *(NOTICE line 2)*
- **CONFIRMED** — CoDRAG and RunPrep are dead codenames that must not be used. *(founder memory feedback_codrag_is_stale_codename.md, feedback_no_dead_codename_legacy.md)*

</details>

### Evidence on Hand

No customer, usage or revenue data exists in the repo. The product is in closed beta.

What does exist:
- A measured live audit of the dashboard: 59% canvas fill at 1600x1000, 29 registered panels, 184/727px truncation, and three backend endpoints that no frontend consumes.
- 17 Phase 145 pipeline-UI findings. 7 of them are the question "is it running" answered wrongly.
- Founder dogfooding.
- `mcp_tool_call` telemetry and `dogfood:` observations, rolled up by tools/dogfood_report.py.
- Two impeccable critiques: D1b Rev 1 scored 27/40, and the plan review on 2026-11-17 scored 22/40 with 5 P1s.

Three marketing figures are asserted but not surfaced or measured in the product: "3–20× structural compression", "<100ms search latency", and "MAC / WIN / LINUX". Treat them as claims, not evidence.

<details><summary>Claims and sources</summary>

- **CONFIRMED** — The audit measured 59% fill, 29 panels, 184px of a 727px string visible, and 0 consumers for /pipeline/history, /pipeline/runs/{id} and /observations/stats. *(docs/Phase150_Dashboard-IA-Redesign/README.md 'Why this phase exists' (from 00_EVIDENCE_baseline.md))*
- **CONFIRMED** — 7 of 17 Phase 145 findings are T1 answered wrongly. *(R3_FINDINGS T1)*
- **CONFIRMED** — The critique scores were Rev 1 at 27/40 and the 2026-11-17 review at 22/40 with 5 verified P1s. *(Phase150 README decision log 2026-11-07, 2026-11-17; .impeccable/critique/ snapshots)*
- **CONFIRMED** — Per-call MCP telemetry is written to the audit log and swept with dogfood observations. *(CLAUDE.md Dogfooding section; src/prep/core/dogfood_report.py:5,90-97)*
- **CONFIRMED** — The 3–20× compression and <100ms latency figures appear on marketing but are not surfaced in the dashboard. *(marketing page.tsx:219-228; R3_FINDINGS G6)*
- **INFERRED** — No customer counts, testimonials or usage metrics exist in the repo sources reviewed. *(Absence across README, marketing about/pricing/security, Phase150 docs)*

</details>

### Product Principles

1. **Answer questions, not panels.** Layout follows the ranked task list. The vendor knows the data model, so there is no arrangeable canvas.
2. **Truth before decoration.** Each stat has one owning endpoint and is built from the real PipelineState enum. A wrong "running" or "fresh" is worse than none, and the truth surface (the stat rail) is never covered.
3. **Monitor and explore are different jobs.** The monitor answer is one glanceable line; the detail lives in focus. Compact is a reduced information set, not a squeezed Standard.
4. **Supervise the agent, not just the build.** The human should be able to see what the agent is being served and whether it is working.
5. **One hop from symptom to evidence.** A failing stat or row opens the incident drawer anchored to it. Healthy states stay quiet.
6. **Every manual action gets visible feedback.** A silent failure is the worst outcome.
7. **Never ship a placeholder as a headline.** Unfinished things stay devOnly. Defer a branch rather than show "No agent connected" forever.
8. **Local-first and honest.** Never imply data leaves the machine, and never claim a capability the product cannot show.

<details><summary>Claims and sources</summary>

- **CONFIRMED** — The dashboard should answer a set of questions, and arrangement cannot do the job of IA. *(Phase150 README thesis; R1_FINDINGS §2)*
- **CONFIRMED** — Each stat gets one owning endpoint and a per-pane state strip built from PipelineState. The stat rail survives focus, the drawer and scrolling. *(Phase150 README decision log 2026-11-07)*
- **CONFIRMED** — Compact is a reduced information set, and the monitor and explore treatments differ for T1. *(Phase150 README decision log 2026-09-04; R3_FINDINGS §3 awkward case 6)*
- **CONFIRMED** — The incident drawer opens from symptoms, and healthy stats are inert. *(Phase150 README decision log 2026-11-07)*
- **CONFIRMED** — Action feedback is a pattern, not a panel (G3). *(R3_FINDINGS §3 awkward case 3, §5 G3)*
- **CONFIRMED** — The 'No agent connected' placeholder was refuted as a permanent headline, and new panels stay devOnly. *(Phase150 README decision log 2026-11-07 (situation cell), 2026-09-08 (S7))*
- **INFERRED** — The wording and ordering of these principles is a synthesis. The underlying decisions are recorded; the principle names are not. *(Synthesis of the above)*

</details>

### Accessibility & Inclusion

No formal accessibility standard or public statement exists. The working bar the team already applies is WCAG 2.x, enforced per component:
- 1.4.11 non-text contrast of 3:1 on both themes. D1a has tests for this.
- 1.4.3 text contrast of 4.5:1.
- 1.4.10 reflow at 200% zoom.
- prefers-reduced-motion. A token-level block exists.

Light theme is the default and must pass on its own, not only in dark. A keyboard model is decided: Cmd/Ctrl+1–9 pane jumps, F6 landmark cycling, and one Esc state machine.

Known open gaps:
- At 200% zoom the layout drops into the unpolished T0 tier.
- F6 needs Fn on a Mac.
- Cmd+1–9 collides with browser tab switching.
- Badges and band labels have no 4.5:1 commitment.
- 275 visible text elements are at 10px.
- A hard-coded #94a3b8 at 2.6:1 is in ConceptsPanel.tsx:299.

<details><summary>Claims and sources</summary>

- **CONFIRMED** — WCAG 1.4.11 at 3:1 against both grounds is a contract, with D1a tests for StatusBadge. *(docs/Phase150_Dashboard-IA-Redesign/D1a_CONTRACT_project-ops-panel.md:110; D1a_PLAN:2871,3208)*
- **CONFIRMED** — The light theme is the app default. *(src/prep/dashboard/src/App.tsx:153 (prep_ui_mode ?? 'light'))*
- **CONFIRMED** — The 200% zoom drop to T0, F6 needing Fn, the Cmd+1–9 collision and the missing 4.5:1 commitment for badges are verified gaps. *(02_REVIEW_2026-11-17_plan-critique.md §3.6)*
- **CONFIRMED** — A reduced-motion media query exists in the token layer. *(packages/ui/src/tokens/index.css:319)*
- **CONFIRMED** — The keyboard model is Cmd/Ctrl+1–9, F6, and an Esc state machine. *(Phase150 README decision log 2026-11-07)*
- **INFERRED** — 275 text elements are at 10px, and #94a3b8 at 2.6:1 is in ConceptsPanel.tsx:299. *(Relayed assistant context from the prior turn. Not re-measured in this pass)*
- **CONFIRMED** — No accessibility statement exists on the marketing or docs sites. *(grep for wcag/accessib across websites/apps/marketing/src and websites/apps/docs/src (only hit is unrelated security/page.tsx:191))*

</details>

### Open product-truth questions

- **Is the dashboard's primary user only the individual developer supervising their own agents, or also team leads, admins, or operators of agent swarms?** — This decides whether Compact, the Agent pane and alerts are tuned to one developer's agent or to oversight of many agents and projects. It also decides whether multi-project, org, or audit views belong in the dashboard's IA at all.
  - Candidates: Individual developer only. The CHARTER says 'local single-user dashboard', and the org features are in the proprietary backend.; Individual developer now, with team leads later. Teams and Enterprise ('Role-based access and audit logs') are on the pricing page as 'coming soon'.; Also orchestrators of autonomous agents. The README calls SourcePrep 'intelligence for autonomous agents and codebase orchestration', and Paperclip/AgentOps exist, though AgentOpsPanel is moving to Settings.
- **What are the real tier limits: unlimited free projects with no paywalls, or a 3-project Free cap with archeology on Pro?** — The dashboard surfaces slot limits ('locked' projects, PROJECT_NOT_SERVED). Upgrade prompts and locked states are product truth that PRODUCT.md must state correctly.
  - Candidates: The pricing page and CHARTER are canonical: unlimited projects and no capability gates. feature_gate.py:44-69 is legacy to remove.; The Free 3-project cap remains a distribution-tier limit, and the pricing copy is updated.; Archeology's tier is undecided. feature_gate.py:66 says 'Provisionally Pro — not ruled on yet'.
- **Is there a required accessibility conformance target, such as WCAG 2.1 AA or 2.2 AA, or is the per-component working bar enough?** — The 200% zoom/T0 tier, keyboard aliases, 10px text and 4.5:1 badge fixes need a stated bar to tell blocking defects from polish. Enterprise or regulated buyers named on the compare page (finance, healthcare, defense) may also require a stated standard.
  - Candidates: WCAG 2.2 AA for the dashboard, which formalizes the 1.4.3/1.4.10/1.4.11 checks already in use.; Best-effort AA with no public statement until Teams/Enterprise ship.; Per-component contracts only, as in D1a today.
- **Is 'epistemic context' still the canonical positioning phrase, or should plain-language outcome wording lead everywhere except the protected hero?** — This sets the vocabulary for the dashboard UI copy, empty states and onboarding, and for PRODUCT.md's positioning line. The hero, README and docs home use 'epistemic', while the voice rule and the marketing body lead with 'Run prep before grep'.
  - Candidates: Keep 'epistemic context' as the strategic phrase in the hero and README only. Product UI uses plain language such as 'fresh', 'running' and 'what your agent sees'.; Retire it in favor of 'structural map / better context for your AI'. This needs the founder's explicit go-ahead because of the hero rule.; Undecided. The memory says 'flag for his review rather than blanket-rewriting'.
- **Which surfaces are first-class for the dashboard: the Tauri desktop app only, or also the browser (`prep ui`) and the VS Code webview? And is Linux in scope?** — Compact is defined as a desktop window shape, but the same React app runs in a browser where Cmd+1–9 collides with tab switching, and the hero claims MAC / WIN / LINUX while distribution notes say Linux is only planned.
  - Candidates: The desktop app (macOS and Windows) is primary. The browser is a dev and power-user fallback. VS Code is a probe only (README 2026-09-04).; Browser and desktop are equal, so keyboard and tier rules must work in both.; Linux is 'planned', and the hero's 'MAC / WIN / LINUX' (yale.tsx:27) is a parked inaccuracy for the founder to resolve.

---

## E2 — Compact data dossier

### `fresh`

- **Source:** CONFIRMED: GET /projects/{id}/status (src/prep/api/routers/projects/watch.py:25-68) → client useProjectManager.projectStatuses. Only the selected project is polled, every 5s (useProjectManager.ts:425-437). ProjectSummary.status comes from deriveStatus (useProjectManager.ts:21-28), in the order building > stale > fresh > pending. CONFIRMED: GET /projects/{id}/trace/coverage/summary (trace_routes/query.py:174-191, 30s cache at :171) is pipeline coverage. CONFIRMED: PipelineStatus.last_runs.<group>.finished_at and live group finished_at (types.ts:1165-1255). CONFIRMED: stages.atlas.stale / generated_at and archeology.stale in /pipeline/status. CONFIRMED: the branch name arrives only on SSE pipeline_status events (orchestrator.py:2135-2193), rendered as the branch chip at App.tsx:1457-1466. CONFIRMED live: GET /pipeline/status does not include a branch key.
- **Fields:** /status: building, stale, stale_since, stale_count, index.{exists,total_chunks,last_build_at,last_error,build.*}, trace.{enabled,exists,counts,last_build_at,degraded}, watch.{enabled,state,stale,pending,pending_paths_count}, observations.{total,stale}. The fields watch.next_rebuild_at, last_event_at and last_rebuild_at are in the type (types.ts:148-159) but absent from the live payload. coverage/summary: total, traced, untraced, pending_embedding, stale, excluded, coverage_pct, last_build_at, edge_counts. SSE-only: branch, branch_state.transition_from (shown only within 5 min of a switch).
- **Derivation:** CONFIRMED: 'N files changed since last index' already exists as /status.stale_count. check_index_staleness (services/project_helpers.py:449-597, 30s cache at :55) counts files in include/exclude globs, restricted to config.included_paths when that list is set, whose mtime is newer than built_at. built_at is trace_manifest finished_at when trace.enabled is true, and otherwise the CodeIndex built_at. No new endpoint is needed for a count. INFERRED: Compact needs one rule choosing which 'last build' to show. The spec's rail Freshness is 'pipeline coverage, with last-build time' (D1b §4.1). Plan T7 builds its calm line from index.last_build_at (D1b_PLAN Task 7), which is the CodeIndex/manual-scope build, not the pipeline. A defensible derivation: fresh = no active run AND stale_count==0 AND coverage untraced==0, with the age taken from max(last_runs.*.finished_at).
- **Ranges:** CONFIRMED live 2026-11-17, 6 of 23 projects sampled: stale_count was 0 for 5 projects and 1 for one; last build ages ran from 2 days (2026-11-15) to about 83 days (2026-08-26). The watcher is disabled for 22/23 projects (auto_rebuild.enabled true for only 1), so pending_paths_count is effectively always 0. /status latency was 0.09-9.5s (the cold path is a filesystem walk); coverage/summary took 0.017s cached. SourcePrep coverage: 2333/2358 traced, 15 untraced, 10 pending embedding, 99.4%. SourcePrep alone has four different 'last build' times on 2026-11-01 (UTC): index 16:58, coverage 15:31, last_runs fast 16:05, deep 16:55, finalize 17:05.
- **States:** never built: index.exists false, trace.exists false, every last_runs entry null, all three groups null (CONFIRMED fields; INFERRED combination); building: status.building or any_running (CONFIRMED); stale: status.stale true with stale_count>0 and stale_since (CONFIRMED); fresh: !stale && index.exists (deriveStatus, CONFIRMED); watcher debouncing or pending: watch.state debouncing/building/throttled (CONFIRMED type; never observed live because watchers are off); status unreachable: markPollFailure → projectStatusUnreachable, 'stats stale' (CONFIRMED useProjectManager.ts:262-272); paused mid-run while /status reports fresh: Applifier has deep_enrichment paused at deepening, yet stale is false and stale_count 0 (CONFIRMED live); daemon down or restarting: no data. The 30s staleness cache is in memory and lost on restart (INFERRED); no project: no source
- **Gaps:** CONFIRMED: freshness semantics split on trace.enabled. SourcePrep has trace.enabled false, so stale_count compares 2 included doc files against the CodeIndex rather than its 33,631-node graph.; CONFIRMED: the count is mtime-based. INFERRED: touch or git checkout inflate it, deletions are not counted, and the 30s cache delays changes.; CONFIRMED: coverage 'stale' means 'modified in the last run per changeset' (core/trace/coverage.py:192-201), not 'changed since'. Only 'untraced' approximates new files.; CONFIRMED: no git HEAD or commit drift signal. Only the branch name is available, and only over SSE.; CONFIRMED: the GET /projects list carries no status fields (status, chunk_count and last_build_at are null live). Cross-project freshness therefore needs N /status calls at up to about 9s each.; CONFIRMED: spec/plan mismatch. The D1b §4.1 rail uses pipeline coverage; plan T7 uses index.last_build_at.; CONFIRMED: M3d watcher decisions and consecutive_trigger_failures (commit 8c6dcd33) are not live. The running daemon predates the commit; /health code.changed lists prep/core/watcher.py.

### `running`

- **Source:** CONFIRMED: GET /projects/{id}/pipeline/status, consumed by useEnrichment → enrichmentReducer (PIPELINE_DURABLE action carries last_runs and zero_output_stages, useEnrichment.ts:139,348). CONFIRMED: SSE /events 'pipeline_status' events, keyed by project_id for every project (packages/ui/src/hooks/useEventStream.ts:66-70). CONFIRMED: the canonical client resolver is packages/ui/src/components/trace/stageResolver.ts (groupRunViewsFrom + resolveStageState). CONFIRMED: non-pipeline builds (index_build, trace_build, knowledge_build) appear only as ProgressManager tasks, through SSE 'progress' events and /system/pipeline-queue (queue.py, the '1b' block).
- **Fields:** PipelineGroupRun ×3 (fast_sync, deep_enrichment, finalize): phase, current_stage, current_stage_index, total_stages, started_at, finished_at, error, stage_results, stage_errors, is_queued, transition_seq, run_ordinal, boot_id. Also any_running, last_runs, zero_output_stages, barrier{active,age_seconds,reason,scope}, snapshot_superseded, crashed_runs, scheduler, archeology.
- **Derivation:** CONFIRMED rule: Phase 145 roadmap M5 says Compact's 'running/fresh' vocabulary must use the resolver's states. The 02 review §3.1 asks for one pipelineHeadline() built on groupRunViewsFrom, shared by the situation cell, sidebar row dot, strip and Compact. CONFIRMED: pipelineHeadline() does not exist (no grep hits). INFERRED: a headline needs only GroupRunViews: pick the group whose phase is in ACTIVE_PHASES or 'paused', and report its phase, currentStage and the index/total from the live run. Per-row states need the panel's 'cold' states, which come from compute*State over many stage status props, so Compact cannot call resolveStageState for rows without those inputs.
- **Ranges:** CONFIRMED: 3 groups × 5 stages (live total_stages=5), 15 in all. Live 2026-11-17 across all projects: 0 running and 1 paused (Applifier deep_enrichment at deepening, index 3 of 5, about 2.3h elapsed). From /pipeline/history medians across 3 projects: fast_sync 9s / 33s / 256s (max 2344s); deep_enrichment 90s / 966s / 1138s (max 4071s); finalize 35-67s, with one outlier of 38236s. /pipeline/status latency was 2.0-3.3s live. useEnrichment polls every 1s and does real work only while running, otherwise every ~10s (useEnrichment.ts:976-1018).
- **States:** idle / never built: all groups null, last_runs null (CONFIRMED); queued: phase 'queued' / is_queued; the row indicator also shows 'queued behind an exclusive project' (CONFIRMED); running, pausing (CONFIRMED enum); paused: any_running is false while paused, since PAUSED is not in ACTIVE_PHASES (CONFIRMED stageResolver.ts:64-70, live Applifier); cancelling, cancelled, completed (CONFIRMED); failed: phase 'failed' plus stage_results 'failed' and stage_errors → row 'error' (CONFIRMED); recovering: in the enum (state_machine.py:174, same at HEAD) but unreachable per REFERENCE §6.7; DEC-6 plans to delete it (CONFIRMED); rebuilding: barrier.reason=='rebuild' promotes running/queued to 'rebuilding' (CONFIRMED stageResolver.ts:219-222); STALLED: client-inferred only and not defined anywhere. REFERENCE has 0 matches for 'stalled' (CONFIRMED); snapshot_superseded body: the dashboard drops it (CONFIRMED types.ts); daemon restarting: SSE retries every 3s; partial runs hydrate as PAUSED (CONFIRMED useEventStream.ts, REFERENCE §6.6)
- **Gaps:** CONFIRMED: no shared pipelineHeadline(), and STALLED is undefined in REFERENCE §7. Plan T8 requires that definition before shipping.; CONFIRMED: the spec's examples are not backed by the payload. 'Fast sync 3/10 · 41%' assumes a 10-stage denominator where groups are 5. 'Queued · 2 ahead' needs a queue position, but only wait_seconds exists. A percent would have to come from stage-level progress in stages.* (INFERRED).; CONFIRMED: useEnrichment polling is gated on panel visibility (useEnrichment.ts:969-970) and document.hidden. A Compact surface without the pipeline panel stops polling unless the T10 gate inversion lands or SSE alone is trusted.; CONFIRMED: pause origin (user, hold, or global) is not exposed in S1 to_dict (Phase 148 SCRUTINY S0-D11). Only the queue items' is_held/held_reason is available.; CONFIRMED: resolveRow is a local closure inside GraphEnrichmentPipeline.tsx:1129, not exported.

### `agent`

- **Source:** Summary pointer; another agent covers telemetry in depth. CONFIRMED sources: (1) Serve-over-MCP = activity_status from GET /projects ('active'|'inactive'|'locked', services/project_helpers.py:230-260, driven by config.active; the MCP gate is at mcp/server.py:712-760; the toggle is at ProjectOperationsPanel.sections.tsx:208-214). (2) mcp_tool_call rows in <data_dir>/audit_log.db, written by MCPServer._audit_mcp_call (mcp/server.py:4369-4426); no HTTP read endpoint exists. (3) GET /projects/{id}/observations (observations.py:85-114), /observations/stats (:117-122), and observations stats embedded in /status. (4) Live MCP SSE sessions in the in-memory _sessions dict (api/routers/mcp_sse.py:60), which is not exposed and not per project.
- **Fields:** Telemetry rows record tool, client, query[:200], intent, result_chars, empty, error (exception class name), elapsed_ms, args_keys and alias, plus the row's project_id and timestamp (CONFIRMED mcp/server.py:4406-4425). Observation stats hold total, stale, fresh and by_category.
- **Derivation:** CONFIRMED decision (README 2026-11-17): one read-only endpoint built from Serve state, telemetry and observations, with two deterministic alerts: 'not served over MCP' (activity_status != 'active') and 'the agent's last N searches returned nothing' (a trailing run of prep_search rows with empty=true for the project). INFERRED: 'connected' can only be approximated today by the age of the last tool call. Live SSE session count would need a new endpoint, and stdio clients ('prep mcp --auto' per /mcp/config) never create SSE sessions.
- **Ranges:** CONFIRMED live: 9 of 23 projects served. 2212 telemetry rows since about 2026-07-20: 164 in 24h, 217 in 7 days, spread over 4 projects plus a null bucket, all from one client (mcp-remote 0.16.6). 1336 rows (60%) have a null project_id, 1088 of them legacy rows without a 'tool' key. The longest consecutive empty-prep_search streak per project ranges from 2 to 22 (Applifier 22). 7-day latency: p50 1.7s, p95 64.7s. Top errors: ProjectSelectionAmbiguousError 206, ReadTimeout 16, DaemonError 15, ProjectNotServedError 14. Observations per project range from 0 to 67.
- **States:** served and recently active (CONFIRMED data); served but idle: no calls for hours or days (CONFIRMED: last-call ages run from 0h to 1739h); not served (inactive) (CONFIRMED); locked/archived (CONFIRMED); agent calls failing to resolve a project: ProjectSelectionAmbiguousError / ProjectNotServedError (CONFIRMED telemetry); empty-search streak (CONFIRMED telemetry); daemon down: the agent receives DaemonUnavailableError (CONFIRMED telemetry)
- **Gaps:** CONFIRMED: no HTTP endpoint for mcp_tool_call rows.; CONFIRMED: the project list is not polled; refreshProjects runs only after mutations (useProjectManager.ts:248-255 and call sites), so Serve changes made elsewhere go unseen.; CONFIRMED: PipelineStatus.agent is the Phase 66 Pi-agent gate, a different 'agent' and a naming hazard.; CONFIRMED: 60% of telemetry rows carry no project_id, so per-project alerts miss most failed resolutions.; INFERRED: N for the empty-search alert is undecided; observed streaks are typically 2-4 with a 22 outlier.

### `alerts`

- **Source:** No unified alert source exists (CONFIRMED); each alert is exposed separately. (1) Daemon down: App.tsx:71-130 sets isDaemonUnhealthy after 3 consecutive /health failures at 5s, shown as a banner at App.tsx:1203-1208; before connection, StartupScreen polls /health every 1s for 30s (StartupScreen.tsx:17-63). (2) Daemon running stale code: /health code.{stale,changed_count,changed} (system.py:75-90; client.ts:70-84), banner at App.tsx:1182-1201. (3) Over project limit: App.tsx:986-988 (free tier 1), banner at :1161-1181. Locked/archived: activity_status 'locked' with a row lock icon. (4) Barrier stuck: barrier.{active,age_seconds,reason}; isBarrierStale above 60 min (BarrierIndicator.tsx:6,22-25); the reason watchdog_heartbeat_stale reads 'Pipeline appears stalled' (:91). (5) Failed stage or group: stage_results 'failed' and stage_errors give row 'error'; phase 'failed'. (6) Zero-output stages: zero_output_stages give row 'warning'. (7) Crashed runs: crashed_runs in /pipeline/status and GET /pipeline/crashed. (8) LLM endpoint: /llm/slots/status slot.status 'unreachable' (SidebarAIGateway.tsx:96-97,256-272; polled 3s/10s at useLLMConfig.ts:280-293); scheduler nodes state in {probing, locked, backing_off, recovering} plus locked_until. (9) Pipeline health: GET /projects/{id}/pipeline/health {stuck_runs, warnings[]} in HealthBadge (GraphEnrichmentPipeline.tsx:~2122). (10) Status poll failures (projectStatusUnreachable). (11) Budget: GET /projects/{id}/pipeline/budget. (12) Update available: UpdateBanner, Tauri only. (13) Agent alerts: decided, not built.
- **Fields:** health.code.*; pipeline status barrier.*, crashed_runs[].{run_id,group,status,current_stage,started_at,last_heartbeat,error,stage_results,checkpoint_path}; stage_errors; zero_output_stages; llm slots.*.status; scheduler.nodes.*.{state,locked_until,discovered_ceiling}; pipeline/health.{stuck_runs,warnings}; budget.{tokens_used,max_tokens,remaining,window_minutes}.
- **Derivation:** INFERRED: Compact needs one selector, liveAlerts(), that unions the sources above with a deterministic priority. Spec rule (D1b §4.3, CONFIRMED): the header pill badge must equal the number of live alert triggers. Thresholds must be picked: barrier staleness (60 min exists), crash age cutoff (none exists), N empty searches.
- **Ranges:** CONFIRMED live: 49 crashed runs across 9 project ids, dated 2026-05-18 to 2026-09-08. One of those ids (8e34abfa…) is not in the registry. SourcePrep alone has 9. Barrier inactive. stuck_runs 0, warnings []. 1 of 5 scheduler nodes in 'recovering', with locked_until already in the past. Budget max_tokens 0 (unlimited), remaining -1. /health code.stale is true with changed_count 10 (dev daemon). All LLM slots connected.
- **States:** daemon down / reconnecting (CONFIRMED); daemon running older code (CONFIRMED). INFERRED: this is dev-only, since a packaged sidecar's sources never change.; over limit / locked (CONFIRMED); barrier stuck >60 min / heartbeat stale (CONFIRMED); stage failed / group failed (CONFIRMED); zero-output warning (CONFIRMED); crashed run awaiting action (CONFIRMED data; never rendered); LLM endpoint unreachable / node locked or backing off (CONFIRMED); budget exhausted (CONFIRMED endpoint; no live example); not served over MCP / empty-search streak (decided, not built)
- **Gaps:** CONFIRMED: crashedRuns is collected (useTraceSystem.ts:161,272,820) but no .tsx renders it. REFERENCE §6.7 still mentions a 'crashed-runs banner' that does not exist. Surfacing crashed_runs naively would show 9 months-old crashes for SourcePrep.; CONFIRMED: the four banners are separate `fixed top-0` divs at z 95/96/100 plus UpdateBanner, with no BannerStack (S2 territory).; CONFIRMED: /system/pipeline-queue drops failed runs (queue.py _EXCLUDED_STATES), so no cross-project failure signal exists.; CONFIRMED: BarrierIndicator.tsx carries uncommitted rollback-confirmation work (DEC-8), so the barrier alert's action is in flux.; CONFIRMED: the M3d watcher trigger-failure counters are not served by the running daemon.

### `project-identity`

- **Source:** CONFIRMED: GET /projects returns {projects[{id,name,path,mode,config,created_at,updated_at,activity_status}], total} (crud.py:40-49). The client maps it to ProjectSummary (useProjectManager.ts:34-60). selectedProjectId lives in useProjectManager state (:125), is not persisted, and auto-selects the first non-locked project in registry order (:385-396). Branch comes from SSE only (App.tsx:1457-1466). The no-project state is EmptyState 'No Project Selected' (App.tsx:1479-1484).
- **Fields:** id, name, path, mode, activity_status, config.priority_level, config.auto_rebuild.enabled, config.pipeline_mode; client-side status/status_known; SSE branch and branch_state.
- **Derivation:** INFERRED: Compact must show name plus a disambiguator (path tail or branch), because names collide case-insensitively. Selection must be shared or persisted across windows if Compact is a separate webview. Otherwise a new Compact window auto-selects projects[0], not the project the user is working in.
- **Ranges:** CONFIRMED live: 23 registered projects; 9 served, 14 inactive, 1 with auto-run on; 22 embedded and 1 standalone. Names are up to 23 chars and paths up to 75 chars. 'Halbert' and 'halbert' are both registered, at different paths. Project names can differ from directory names. INFERRED design range: 0 / 1 / ~15-23 projects.
- **States:** no projects: EmptyState (CONFIRMED); projects exist, none selected (CONFIRMED path); selected and served / inactive (CONFIRMED); locked/archived: not selectable (CONFIRMED useProjectManager.ts:385-396); selected project deleted elsewhere: selection nulled (CONFIRMED :463,:686); two windows disagreeing on selection (INFERRED risk)
- **Gaps:** CONFIRMED: no persisted selection.; CONFIRMED: no daemon signal for 'the project my agent is in'. MCP auto-detects per session, and 206 ProjectSelectionAmbiguousError rows show this often fails. INFERRED: the last telemetry project_id is the only proxy.; CONFIRMED: branch is SSE-only, so it is absent until a pipeline_status event arrives.

### `cross-project-queue`

- **Source:** CONFIRMED: GET /system/pipeline-queue (src/prep/api/routers/queue.py:190-217, builder from :220). It merges S1 runs from pipeline_orchestrator._runs, ProgressManager build tasks, and scheduler-queued entries. Consumed by SidebarPipelineQueue through a raw fetch on a 10s poll plus an immediate refetch on SSE queue_changed (SidebarPipelineQueue.tsx:162-205), with per-item pause/resume/cancel (:215-282). Also CONFIRMED: GET /compute/scheduler, GET /pipeline/crashed (all projects), and SSE pipeline_status for every project (useEventStream.ts:66-70).
- **Fields:** queue[].{project_id, project_name, group, phase, current_stage, started_at, elapsed_seconds, wait_seconds, priority, compute_node, concurrent_workers, is_swarm, is_held, held_reason, state}; nodes{max_concurrent, dynamic_capacity, current_load, in_flight_requests, current_limit, discovered_ceiling, locked_until, aimd_mode, state}; ghost_locks_purged.
- **Derivation:** CONFIRMED available: 'what is the daemon doing across all projects' is answerable today from one cheap call (0.11s live) plus SSE. INFERRED: Compact can show a count of running/paused/queued items and the top item without per-project calls. Freshness across projects is not cheap (see fresh).
- **Ranges:** CONFIRMED live: 1 item (Applifier, paused, about 8350s elapsed), 5 scheduler nodes (embedding 2, local ollama 1, cloud ollama 10, two endpoint nodes at 1, one 'recovering'), 0 ghost locks. INFERRED: the typical range is 0-3 items; Phase 145 baseline guidance says multi-project concurrency is rare.
- **States:** empty: idle (CONFIRMED); running / pausing / recovering (sorted first), paused, queued, cancelling (CONFIRMED _PHASE_ORDER); held: is_held / held_reason (CONFIRMED); timeout fallback: returns an empty queue (CONFIRMED queue.py:213-217); daemon down: fetch fails silently (CONFIRMED SidebarPipelineQueue.tsx:177-178)
- **Gaps:** CONFIRMED: completed, idle, cancelled and failed runs are excluded, so failures vanish from the cross-project view.; CONFIRMED: the 3s timeout returns {queue:[], scheduler:{}} instead of 'nodes', so an empty answer is indistinguishable from a timeout (Phase 148 SCRUTINY S0-D11).; CONFIRMED: the GET has side effects (purge_ghost_locks, sm.reconcile_if_settled).; CONFIRMED: phase is raw S1, not resolver output. M5/I4 requires the queue to show every S1-queued group.; CONFIRMED: no queue-position field.; CONFIRMED + INFERRED: the raw fetch sends no Authorization header (SidebarPipelineQueue.tsx:167-169), while the daemon enforces Bearer auth whenever PREP_DAEMON_TOKEN is set (server.py:236-252), which the Tauri sidecar launch sets (main.rs:109-112). So in the desktop app the queue likely 401s and shows empty.

### Tauri shell

- **version:** CONFIRMED: Tauri v1. tauri 1.8.3, tauri-runtime-wry 0.14.11, wry 0.24.11 and tao 0.16.10 (src-tauri/Cargo.lock:3644-3720,3875,5244); tauri-build "1" (Cargo.toml). Frontend: @tauri-apps/api ^1.6.0 and @tauri-apps/cli ^1.6.3 (dashboard/package.json:25-26). Cargo features: shell-open, http-all, process-command-api, updater. INFERRED: v1 is the maintenance line since Tauri v2 went stable, so any substantial window, tray or multi-window work invites the v1→v2 migration question.
- **windowConfig:** CONFIRMED (tauri.conf.json tauri.windows[0]): a single window with no label (defaults to 'main'; main.rs:86 calls get_window("main")). title 'SourcePrep', width 1200, height 800, resizable true, fullscreen false. Not set: minWidth/minHeight, maxWidth, decorations (default true), alwaysOnTop, titleBarStyle, center or x/y. Debug builds open devtools on start (main.rs:83-88). Allowlist: all false, with only shell.open and http (scope 127.0.0.1:8400).
- **multiWindow:** CONFIRMED not configured: one window entry and no WindowBuilder in main.rs. The JS window API is unavailable because the allowlist has no 'window' section and Cargo has no window-* features. INFERRED supported: Tauri v1 can create windows from the config windows[] array or with tauri::WindowBuilder in Rust. Each window is its own webview, so it runs its own polling loops (health 5s, status 5s, enrichment 1s, LLM 3/10s, queue 10s) and its own SSE stream. Windows share one origin, and therefore localStorage. CONFIRMED: selectedProjectId is not persisted, so a second window auto-selects the first non-locked project. CONFIRMED: tauri-plugin-single-instance is a Cargo dependency but never registered in main.rs.
- **alwaysOnTop:** CONFIRMED not set. INFERRED supported in v1 through the window config field 'alwaysOnTop' or Window::set_always_on_top from Rust. JS access would need allowlist window.setAlwaysOnTop plus the matching Cargo feature. INFERRED relevance: the dashboard's loops skip work when document.hidden (App.tsx:88, useEnrichment.ts:980, useLLMConfig.ts:287, SidebarPipelineQueue.tsx:191). WKWebView can report an occluded or minimized window as hidden, so an always-on-top Compact window keeps polling where an occluded one would stall. SSE is not gated.
- **trayOrMenubar:** CONFIRMED absent: no 'system-tray' Cargo feature and no tauri.systemTray config. INFERRED supported in v1: SystemTray needs the 'system-tray' feature and systemTray config, and iconAsTemplate gives a macOS menubar icon. A popover-style menubar window is not a core primitive; it needs a positioned borderless window, for example the plugins-workspace v1 positioner. Adding a tray would also have to change the current RunEvent::Exit sidecar-kill lifecycle (main.rs:143-156), because a tray app usually survives window close.
- **resizeAndMinSize:** CONFIRMED: resizable with no minimum, so the user can shrink the window into D1b's T0 (<720px content column). The default 1200×800 with the 280px sidebar gives a 920px content column, which is T1 (also stated in the 02 review §5/T9 and TODO step 1). With the sidebar collapsed to 64px (Sidebar.tsx w-16) the column is 1136px, which is T2. INFERRED: a Compact window needs its own min/max size, and the spec must say whether shrinking the main window below a threshold switches to Compact or stays degraded T0.
- **webkitAndContainerQueries:** CONFIRMED: no minimumSystemVersion is set (tauri.conf.json bundle.macOS has none), and no @container or container-type exists in code today (grep: 0). INFERRED: the Tauri v1 default minimumSystemVersion is 10.13. wry renders with the system WKWebView, whose engine version follows the installed Safari. Container size queries need Safari 16.0+, and the dvh used in D1b plan T9's band clamp needs Safari 15.4+. macOS 10.13-10.15 top out below Safari 16 and so cannot render the D1b/Compact CSS. macOS 11/12 can, if Safari 16+ is installed. macOS 13+ ships with it. R4 §5.2 says 'only unsupported target is Monterey or older (Safari 15.x)'; Monterey and Big Sur with Safari updates are in fact supported. Windows (WebView2/Chromium) is fine; Linux WebKitGTK needs a recent 2.4x. Recommendation: set minimumSystemVersion (11.0 or 13.0) when container queries land. Build health (CONFIRMED): src-tauri/binaries/ is empty, so the externalBin prep-daemon is missing. The newest built Info.plist (Feb 2026) still carries the dead codename (INFERRED: the shell has not been built since the rename). devPath is http://localhost:5174 while Vite now serves 5274 (vite.config.ts; commit cf5877ea8), so `tauri dev` loads the wrong port. 02 review §1 and TODO record that the Tauri shell has never been observed.

### Phase 145 resolver

- **api:** CONFIRMED (packages/ui/src/components/trace/stageResolver.ts, committed and clean). Exports: groupRunViewsFrom(live, lastRuns, legacy) → GroupRunViews; resolveStageState(cold, stageId, ctx) → StageState; helpers positionalAnchor(group), livePausedStage(group), hasTerminalVerdict(stageId, views), groupKeyForStage(stageId), normalizeVerdict(raw); constants ACTIVE_PHASES {queued, running, pausing, cancelling, recovering} and POSITIONAL_PHASES {queued, running, pausing, paused, cancelling}. There is no exported 'resolveRow'. resolveRow is a local closure in GraphEnrichmentPipeline.tsx:1129 that wraps resolveStageState with the panel's groupViews, isRebuilding and zeroOutputSet. A shared pipelineHeadline() does not exist (grep: 0). The 02 review §3.1 and TODO step 1 call for one, so that the situation cell, sidebar row dot, strip and Compact cannot disagree. Plan Task 8 amendment, 2026-11-17 (commit 327e2cf8, D1b_PLAN line 226): stripConfig.pipelineStrip(ps) must not derive state from the raw payload. It must be built from groupRunViewsFrom(ps.fast_sync/deep_enrichment/finalize, ps.last_runs, …) and ps.zero_output_stages, so strip and panel rows read one source. STALLED must be defined in REFERENCE §7 before it ships (it is not there today), and a test must assert that strip and panel show the same state for the same payload.
- **inputs:** groupRunViewsFrom takes three inputs. (1) live: PipelineGroupRuns, i.e. the fast_sync/deep_enrichment/finalize PipelineGroupRun|null from /pipeline/status or SSE. (2) lastRuns: PipelineLastRuns (S10 journal verdicts, all null while any group is active). (3) legacy: per-group {phase, currentStage} props, used only when live is undefined (Storybook and old tests). Rules: a live run wins; a solo finalize-stage run (run.group !== key) contributes verdicts only (A6); journal views are suppressed whenever any live group is in ACTIVE_PHASES (A4, client mirror of the backend rule). resolveStageState takes cold: StageState from the panel's compute*State over many stage-status props, stageId, and ctx {group: GroupRunView, isRebuilding (barrier.reason==='rebuild' via isPipelineRebuilding), zeroOutput (stageId in zero_output_stages)}. In the panel, App.tsx (:491-497, :1059-1064) passes pipelineGroups, pipelineLastRuns, zeroOutputStages and the legacy phase props from useEnrichment/enrichmentReducer into GraphEnrichmentPipeline, which builds groupViews (:1123-1127) and calls resolveRow once per stage row (:1283-1417).
- **outputs:** GroupRunViews = Record<'fast_sync'|'deep_enrichment'|'finalize', {phase?, currentStage? (by NAME), stageResults?, source?: 'live'|'journal'}>. resolveStageState returns one of 'disabled'|'waiting'|'queued'|'running'|'rerunning'|'rebuilding'|'complete'|'stale'|'error'|'idle'|'not_built'|'warning' (GraphEnrichmentPipeline.tsx:193). Order: (1) a terminal verdict wins: failed→error; completed or restored→complete, or warning if zero-output, or cold warning/stale is kept; skipped→complete if cold was running or pending; user_stopped→idle if cold was running or pending. (2) Positional rules apply to live runs only: phase completed→complete; same stage→queued when the phase is queued; downstream→not_built; upstream running→complete. (3) Otherwise cold. (4) The rebuild promotion turns running/queued into rebuilding. INFERRED for Compact: group-level phase, currentStage and verdicts are enough for a headline. Row-level states need the panel's cold inputs, so Compact should consume a pipelineHeadline() derived from GroupRunViews rather than re-deriving rows.

### What existing specs say

- **d1bRail:** CONFIRMED (D1b_SPEC §4.1-4.2, Rev 2): the stat rail is top chrome, one line directly under the app header across the content column (D-g). It sits outside every cover layer, so it stays visible when banded, focused, with the drawer open, and deep-scrolled. It has five stats, each with its denominator on the surface: Freshness ('pipeline coverage, with last-build time'), Entities (chunk count), Scope (manual Code/Docs scope, explicitly not pipeline coverage), Health (index-health composite), and Budget (tokens vs budget; visible during builds, dimmed when idle). At T1 and below it compresses in a fixed order: denominators drop to state words, then stats collapse into the situation cell. Truth hardening: never color-alone (text+icon); every stat shows its last-successful-fetch age and a stale marker past a threshold; the rail is an aria-live region for build start/stop and health transitions. Plan T7 (D1b_PLAN:204-220) builds it from existing App state with no new polling, and only when a project is selected. The 02 review rules T7 Blocked pending S2 (header rows, banner stack, daemon-down headline, one pipelineHeadline()). CONFIRMED mismatch: plan T7's calm line reads index.last_build_at (CodeIndex), while the spec's Freshness is pipeline coverage. D1b §10.4: Compact 'may adopt the rail and strips — that is S4's call'.
- **d1bSituation:** CONFIRMED (D1b_SPEC §4.3, decision D-l): one cell in the rail's right segment shows the single current headline, by deterministic priority: (1) active alert, i.e. the alerting pane or stat plus a one-word state; (2) active build, drawn from the real PipelineState enum (IDLE, QUEUED, RUNNING, PAUSING, PAUSED, CANCELLING, CANCELLED, COMPLETED, FAILED, RECOVERING) plus client-inferred STALLED, e.g. 'Fast sync 3/10 · 41%', 'Paused · stage 4', 'Queued · 2 ahead'; (3) freshness headline 'Idle · index fresh'. The agent branch sits between alert and build and was specified inert until G1/G8. The 2026-11-17 README decision supersedes that: the agent branch goes live with two deterministic alerts. Division of labor: rail cells hold standing stats, the situation cell holds the synthesis, and strips hold pane answers; the cell never repeats another cell's string. S2 seam: the header activity pill's badge must equal the live alert-trigger count. CONFIRMED discrepancies: groups have total_stages 5, not 10; no queue-position field backs 'Queued · 2 ahead'; RECOVERING is unreachable (REFERENCE §6.7, DEC-6 deletion); STALLED is undefined in REFERENCE.
- **d1bT0Compact:** CONFIRMED (D1b_SPEC §2.2): T0 is a content column under 720px, 1 column, typically a window under 1000px or a VS Code webview, and its rule is 'Degraded stack (§3.5). Route to Compact (S4).' §3.5: T0 exists so the app never breaks; it is not a design target, narrow surfaces should route to Compact, and nobody should polish T0. Monitor band at T0: Pipeline fills the band; Scope and Agent relocate to Monitor Overflow (§3.2). The plan's out-of-scope list repeats 'T0 polish' and leaves S4 unprescribed (D1b_PLAN:459-470). The 02 review §3.6 notes that 200% zoom on the 1600px target lands in T0 with only about 60px of scroll under the 320px pinned floor (WCAG 1.4.10). INFERRED tension: the README defines Compact as a deliberate small desktop window shape (2026-09-04 decision log), while D1b routes to Compact by width. Whether narrow means Compact automatically is undecided.
- **r3Verdict:** CONFIRMED (R3_FINDINGS §4): the README's three-question Compact was **amended**. 'Is it fresh?' (T2) and 'Is it running?' (T1, the #1 task by frequency×urgency) were confirmed. 'Is anything broken?' (T6) was reframed: it is incident-triggered, so the monitor version is a binary 'are there any active alerts right now?'. 'Is my agent connected and getting good context?' (T12) was added; it was not answered anywhere at the time. Argument: the steady-state user supervises an agent rather than watching a build, so the original set describes a pipeline operator and would yield a squeezed Standard. Related gaps: G1 (no observations UI) and G8 (no 'what did my agent receive' view), both rated Critical/High. Eric confirmed this on 2026-09-08, merged with Phase 148's Pause All as the one control. Pause All was deferred on 2026-11-17.
- **phase148Status:** CONFIRMED: S0 is not built. v1 (PROPOSAL_global-orchestrator-state-machine.md, 2026-09-08) was superseded by v2 (PROPOSAL_…-v2.md, draft 2026-11-14, baseline 46ad74e9). SCRUTINY_v2 (2026-11-17) gave the verdict 'needs a v3', not ready for external review or implementation. It lists 3 critical defects: S0-D1, the admission gate runs after a start's destructive writes and its refusal reads as PIPELINE_UP_TO_DATE; S0-D2, a scheduler-level gate cannot hold queued runs; S0-D3, rebuilds need a parked successor. It also lists 6 important defects (S0-D4 to D9) and 2 minor (S0-D10, D11), and 7 questions for Eric (roadmap DEC-9). Compact-relevant items: S0-D8, Pause All does not cover archeology or CodeIndex builds although Phase 150 made it Compact's one control; S0-D11, the /system/pipeline-queue timeout returns empty data and pause_origin is not exposed, so the UI cannot show 'paused by Pause All'. The README carries a 2026-10-06 rebase banner (M4): the Serve/Build split was already delivered by auto-run single authority, and pause_all cannot pause QUEUED runs (no (QUEUED, PAUSE) transition). The Phase 150 decision of 2026-11-17 lifts the 09-08 merge gate and defers Pause All: Compact ships without it until S0 exists. The last Phase 148 doc commit is d567811f.

### Open decisions for the S4 spec

- **Window model: what Compact physically is on the desktop**
  - Options: A separate second Tauri window labelled 'compact' (WindowBuilder or a config entry). The main window stays Standard and both run at once. / The main window switches into a Compact mode and resizes; one webview, one set of polling loops. / A system-tray or menubar icon with a popover window (adds the system-tray feature and a positioned borderless window). / Width-routed: any surface whose content column falls below T0's 720px renders Compact automatically, including the browser dashboard and a future VS Code webview.
  - Evidence: README decision log 2026-09-04 says Compact is 'a small window shape for the desktop app', which D1 brief §3.2 describes as a shape someone deliberately puts the app into and leaves running beside the editor. D1b §2.2/§3.5 route T0 to Compact. CONFIRMED: Tauri v1.8.3 has one window, no tray, and no JS window allowlist (tauri.conf.json, Cargo.toml). INFERRED: option A doubles the per-window polling load (the R2 baseline was about 44 req/min idle), and option C changes the exit and sidecar lifecycle (main.rs:143-156).
- **Entry trigger: explicit user choice or automatic below a width**
  - Options: Explicit only: a menu item or shortcut such as 'Compact window'. A narrow Standard stays degraded T0. / Automatic below a threshold, for example a content column under 720px. / Automatic, with a user-visible toggle back to Standard.
  - Evidence: D1b §3.5 says narrow surfaces 'should route to Compact', but the 2026-09-04 decision frames Compact as a deliberate shape. 02 review §3.6: 200% zoom at 1600px drops into T0. Automatic routing would put zoomed and low-vision users into the reduced monitor set (INFERRED a11y risk). CONFIRMED: the main window has no minWidth, so users can reach T0.
- **Project scope: the selected project only, all projects, or a hybrid**
  - Options: The single selected project: fresh, running, agent and alerts for that project only. / All projects: a cross-project list of what is running, paused or queued, plus counts of stale or alerting projects. / Hybrid: the selected project's four answers plus one cross-project line ('daemon: 1 paused · 0 queued').
  - Evidence: D1 brief §3.2 and the R6 reviewer lean yes on the cross-project queue ('close to the purest monitor question'). CONFIRMED data asymmetry: the cross-project running data is cheap (/system/pipeline-queue 0.11s plus SSE pipeline_status for every project). Cross-project freshness costs N /status calls at 0.09-9.5s each, because the project list has no status fields. Live there are 23 projects, 9 served. CONFIRMED: selection is not persisted (useProjectManager.ts:125,385-396), so a separate Compact window cannot know the 'current' project without shared state.
- **Interactivity: monitor-only or a few actions, given that Pause All is deferred**
  - Options: Monitor-only, plus 'Open full app' and drill-through into the incident drawer. / Per-run controls through existing endpoints: pause, resume and cancel on the active run (as SidebarPipelineQueue already does), and discarding crashed runs. / Add Run/Update for the selected project (routed through handleBuild so the gitignore gate runs; review §3.5). / Reserve a slot for Pause All and leave it empty or hidden until Phase 148's S0 v3 ships.
  - Evidence: README 2026-11-17: Pause All deferred, Compact ships without it. Phase 148 SCRUTINY S0-D8: Pause All would not cover archeology or CodeIndex builds. CONFIRMED: per-item pause, resume and cancel exist in SidebarPipelineQueue.tsx:215-282. The per-project pause/resume endpoints are POST /projects/{id}/pipeline/pause|resume.
- **Which 'fresh' definition Compact states, and how it handles trace-disabled projects**
  - Options: Pipeline coverage: coverage_pct and untraced from /trace/coverage/summary, with an age from max(last_runs.*.finished_at). This matches D1b §4.1. / The changed-file count: /status stale_count ('N files changed since last index'). / CodeIndex: index.last_build_at, which is what plan T7 currently uses. / A composite: stale_count==0 AND untraced==0 AND no active run.
  - Evidence: CONFIRMED live (SourcePrep): four different 'last build' timestamps within 2 hours. stale_count measures only the 2 included doc files when trace.enabled is false (project_helpers.py:466-555). Coverage 'stale' means 'modified in the last run' (coverage.py:192-201). The spec and the plan disagree.
- **Alert set, priority and thresholds**
  - Options: A minimal set: daemon down, failed stage or group, stuck barrier (over 60 min), LLM slot unreachable, not served over MCP, and an empty-search streak of N or more. / Also include crashed runs, with an age cutoff or a 'discard all' action, plus zero-output warnings, budget exhaustion and the stale-daemon-code banner (dev builds only). / Treat the stale-code and over-limit banners as S2 chrome, not Compact alerts.
  - Evidence: CONFIRMED live: 49 crashed runs across 9 project ids (one not in the registry), the newest from 2026-09-08. They are currently rendered nowhere, so surfacing them naively would show months-old alerts. /health code.stale is true on the dev daemon. INFERRED: it never fires for a packaged sidecar. Empty-search streaks observed: 2-22. Spec rule: the pill badge equals the live trigger count (D1b §4.3).
- **What 'agent connected' means**
  - Options: The Serve-over-MCP flag only (activity_status). Cheap, but describes config, not connection. / The age of the last mcp_tool_call for the project, within a window such as 'active in the last 15 min'. Needs the new read-only endpoint. / The live MCP SSE session count. Needs a new endpoint, is not per project, and misses stdio clients.
  - Evidence: CONFIRMED: _sessions is an in-memory dict in mcp_sse.py:60 and is not exposed. Telemetry exists only in audit_log.db (mcp/server.py:4369-4426). 60% of rows carry no project_id, and ProjectSelectionAmbiguousError appears 206 times. The README decision of 2026-11-17 commits to one read-only endpoint.
- **Window dimensions, min/max size and always-on-top default**
  - Options: Narrow column, about 320-400px wide: shared with a future VS Code panel (D1 brief §3.3: ~320px; R6 options A/C: 300-400px). / A small landscape strip, about 480-640 × 200-320. / Always-on-top on by default, off by default, or a user toggle.
  - Evidence: D1 brief §3.2: 'One screen. No scrolling.', with dimensions to be specified and justified. CONFIRMED: the Tauri default 1200×800 lands at T1 (TODO step 1, 02 review T9), and the main window has no minWidth. INFERRED: WKWebView reports an occluded window as hidden, and the loops skip work on document.hidden, so always-on-top affects data freshness as well as visibility.
- **Does Compact reuse D1b primitives or get a bespoke MonitorView**
  - Options: Adopt the stat rail, situation cell and state strips (allowed by D1b §10.4). / A purpose-built <MonitorView> made of panel summaries (R4 §3 recommendation, approach 3). / A shared pipelineHeadline() / liveAlerts() selector layer under both.
  - Evidence: D1b §10.4: 'Compact (S4) may adopt the rail and strips — that is S4's call'. R4_FINDINGS line 119 recommends Standard as full panels and Compact as a MonitorView of summaries. The 02 review §3.1 requires a single pipelineHeadline() across all surfaces.
- **Desktop platform floor and the Tauri version before building window features**
  - Options: Set bundle.macOS.minimumSystemVersion to 11.0 and require Safari 16+, or to 13.0 (Ventura ships Safari 16). / Keep the implicit v1 default and ship a fallback layout without container queries or dvh. / Migrate to Tauri v2 before adding tray or multi-window, or stay on v1.
  - Evidence: CONFIRMED: no minimumSystemVersion is set, and @container is not used yet. INFERRED: the v1 default of 10.13 predates Safari 16, which container queries need (dvh needs 15.4). CONFIRMED shell health: the binaries/ sidecar is missing, devPath 5174 does not match Vite's 5274, the last Info.plist build is from Feb 2026, and single-instance is never registered.
- **Data plumbing: polling vs SSE for an always-visible monitor**
  - Options: Rely on SSE pipeline_status and queue_changed (covers every project, not visibility-gated), plus a slow health poll. / Invert the polling gates to 'project selected' (D1b plan T10 §4-5) and accept the request load. / Add an aggregate read-only endpoint (one call for fresh, running, agent and alerts per project).
  - Evidence: CONFIRMED: useEnrichment's poll is gated on panel visibility (useEnrichment.ts:969-970), and every loop also skips on document.hidden. SidebarPipelineQueue's raw fetch sends no Bearer token (SidebarPipelineQueue.tsx:167-169), while a sidecar-launched daemon enforces one (server.py:236-252, main.rs:109-112). INFERRED: the desktop queue would come back empty. /status latency reaches 9.5s cold.

---

## E3 — Agent signals

- **telemetry.store:** SQLite file <data_dir>/audit_log.db. data_dir() is $PREP_DATA_DIR if set, else ~/.local/share/sourceprep/ (CONFIRMED: audit_log.py:_ensure_init calls data_dir()/'audit_log.db'; no explicit init() caller anywhere in src/prep; CLAUDE.md 'Daemon State Location'). Opened in WAL mode (audit_log.py init: PRAGMA journal_mode=WAL). On this machine it is 26.2 MB, plus a 4.2 MB -wal file; data_dir is on the internal disk, not the USB volume. Every process that calls record() auto-opens its own connection to the same file: the daemon, each SSE session's in-daemon MCPServer, and each separate stdio `prep mcp` process.
- **telemetry.table:** audit_log (shared with llm_call, unicode_injection_detected, suspicious_llm_output, dogfood_probe and other events). Rows have event_type='mcp_tool_call'. Indexes on timestamp DESC, event_type, severity and project_id (CONFIRMED audit_log.py:_create_tables).
- **telemetry.columns:** id INTEGER PK, timestamp REAL (epoch s), event_type TEXT, severity TEXT (written as lowercase 'info' for these rows), message TEXT ('MCP tool called: <tool>'), details TEXT JSON, project_id TEXT nullable, user TEXT (always NULL here). The details JSON for current-schema rows (written since 2026-09-06, commit 0e34120d6) holds: tool (canonical name), alias (only when a legacy name was used), client (MCP initialize clientInfo.name), query (first non-empty of args query/task/symbol/file_path, truncated to 200 chars, NOT redacted), intent (prep_search's detected intent), result_chars, empty (bool, heuristic), error (exception class name or null), elapsed_ms (MCP-side wall time), args_keys (sorted arg names, values not stored). Legacy rows (2026-07-20 to 2026-09-06) carry only {metadata:{tool,args_keys}} with no project or client (CONFIRMED server.py:4369-4427; dogfood_report.py:89-118; read-only query on a scratchpad copy).
- **telemetry.perProject:** partial
- **telemetry.perProjectEvidence:** CONFIRMED server.py:4490-4491 and 4953-4958: project_id = the call's explicit project_id arg, or else the id resolved after a successful call. The audit is written in the finally block at server.py:4970-4980. Consequences: (a) A call that fails during implicit routing (pointer, roots or cwd) is recorded with project_id NULL. This covers ProjectSelectionAmbiguousError (205 rows, all NULL), ProjectNotFoundError and DaemonUnavailable. A not-served refusal is attributed only when the agent passed project_id explicitly: all 14 ProjectNotServedError rows had project_id in args_keys. (b) prep_projects is global by design and is always NULL (23 rows). (c) An explicit project_id is stored raw and unvalidated. The DB contains 'aaa78a44-…fe5' and '…fe6' (typos of the real Halbert id …fe7) and names like 'applivation' and 'ApplicationBrowser'. (d) Test-fixture ids 'proj_test' (14 rows) and 'proj_override' (1 row) with client 'unknown' are in the real DB from 2026-09-06. INFERRED: a test leaked into the live data_dir. Counts from a read-only copy: 2209 mcp_tool_call rows in total; 1121 current-schema rows, of which 874 are attributed and 247 are NULL; all 1088 legacy rows are NULL.
- **telemetry.clientIdentity:** Yes, per MCP session (CONFIRMED). The value is MCPServer._client_name, set from initialize clientInfo.name (server.py:3433-3440, default 'unknown'). There is one MCPServer per SSE session (mcp_sse.py:66-80) and one per stdio process, so attribution is per-session and correct. clientInfo.version is captured in _client_version but NOT written to telemetry. Values seen (current-schema rows): 'local-agent-mode-prep (via mcp-remote 0.8.6…0.16.6)' (~780 rows across versions, INFERRED: Claude desktop Code tab through mcp-remote), 'claude-code' 125, 'antigravity-client' 107, 'rmcp' 66 (INFERRED: a Rust-SDK client such as Codex CLI, unverified), 'unknown' 20, 'repro-sse-client' 17 (test harness), 'Windsurf' 6. The names are free-form, so a display-name mapping table is needed (INFERRED).
- **telemetry.retention:** None (CONFIRMED). AuditLog.purge_before() exists (audit_log.py, 'EA-K4') but has no caller anywhere in src/prep, so the table grows without bound. The oldest mcp_tool_call row is 2026-07-20 17:56 UTC. llm_call rows (82,062) dominate the file size. No rotation, VACUUM or WAL checkpoint policy beyond SQLite defaults.
- **telemetry.writePath:** MCPServer.handle_tools_call (server.py:4429ff) → finally: self._audit_mcp_call(...) (server.py:4970) → get_audit_log().record('mcp_tool_call', ..., project_id=resolved_pid, **details) (server.py:4420). This is best-effort: all exceptions are swallowed. The rate-limit check (server.py:4459, _check_rate_limit) raises before the try, so rate-limited calls are NOT recorded. Unchanged in the working tree: src/prep/mcp/server.py has no uncommitted edits; last commit 26288502 (2026-11-14).
- **telemetry.readPathsToday:** (1) POST /admin/audit-log (settings.py:539-560): filters by event_type, severity, since, until, limit and offset, with NO project_id filter, though AuditLog.query supports one. Its only UI consumer is client.getSecurityEvents (packages/ui/src/api/client.ts:1810, an uncommitted file), which requests all event types. (2) GET /admin/audit-log/export (settings.py:565-575) dumps up to 10k events including raw query text. (3) The offline CLI tools/dogfood_report.py → prep.core.dogfood_report (_mcp_calls normaliser at :89-118, which already handles legacy rows). No per-project aggregate endpoint exists. The /projects/{id}/token-usage endpoint (routers/projects/telemetry.py:17) is LLM token telemetry from prep_token_telemetry.db, not MCP calls. No tier gate on these routes was found (settings.py router has no Depends), although feature_gate.py:60 lists 'audit_log' as ENTERPRISE.
- **telemetry.sampleRowShape:** {id: 84644, timestamp: 1794929564.x (2026-11-17 15:32:44 UTC), event_type: 'mcp_tool_call', severity: 'info', message: 'MCP tool called: prep_search', project_id: 'f1636374-…' (SourcePrep), user: null, details: {tool: 'prep_search', client: 'local-agent-mode-prep (via mcp-remote 0.16.6)', query: '<85 chars, redacted here>', intent: 'explain', result_chars: 4722, empty: false, error: null, elapsed_ms: 18210.4, args_keys: ['exclude_paths','k','max_chars','project_id','query','type']}}. An empty example, row 84643: intent 'locate', result_chars 176, empty: true, elapsed_ms 80.4.

- **observations:** GET /projects/{project_id}/observations?query=&file_path=&limit=10&include_stale=true&as_of= (observations.py:85-111). GET /projects/{project_id}/observations/stats (observations.py:114-120). — list: {success, data:{observations:[{id, project_id, content, category, created_at, stale, file_path?, symbol_fqn?, trace_node_id?, updated_at?, stale_reason?, created_by?, visibility? (only if not 'shared'), valid_from?, valid_to?}], count}, error}. stats: {success, data:{total, stale, fresh, by_category:{<cat>: n}}, error}. Live GET for SourcePrep: total 67, stale 0, fresh 67, by_category {bug:56, decision:7, note:1, pattern:3}. The stats response has NO last_at or created_by breakdown. — Observations are agent-written notes saved through MCP prep_observe(action='save') (server.py:~4903 passes created_by=args.get('created_by')) or through POST /projects/{id}/observations. They are stored in <data_dir>/prep_observations.db, anchored to files, marked stale when anchors change, and used for dogfood: reports (CONFIRMED). As an 'agent connected' signal they are weak and redundant. Every MCP save already produces an mcp_tool_call row with tool='prep_observe' (66 such rows). Observations cannot be told apart from dashboard or HTTP saves. created_by is agent-supplied and optional: 118 of 125 rows are NULL, the rest are 'halbert' (5) and 'claude-opus-4.8' (2), so they do not identify the client (CONFIRMED). Recommendation (INFERRED): use them for a 'what your agents have noted' content strip (count, fresh/stale, newest few, dogfood-bug count), not for connectivity. README:80 records that /observations/stats has 0 frontend consumers today.
- **serve:** project.config.active (bool, default True), surfaced as the derived activity_status 'active'|'inactive'|'locked' by get_project_activity_status (services/project_helpers.py:230-259). Archived means 'locked'. On paid tiers the value is active/inactive from config.active. On the Free tier it comes from slot allocation (active or locked). — read: GET /projects and GET /projects/{id} (crud.py:40, :291) include activity_status. Live: SourcePrep f1636374 = 'active'; 13 of 23 projects are 'inactive'. Dashboard: ProjectOperationsPanel.sections.tsx:176-177 reads project.activity_status (default 'active'; on Pro a stale 'locked' is shown as 'inactive'), and :208-215 renders the 'Serve over MCP' ControlRow with checked={status==='active'}. That file has no uncommitted edits. — write: Toggle → onSetActive → PUT /projects/{id} with config.active (crud.py:297-330 detects the old/new config.active change). Archive and unarchive also write it (crud.py:670-716). Daemon-side gate: MCPServer._require_served (server.py:735-777) runs on every resolution path through _resolve_project_id (server.py:779-793). It GETs /projects/{id}, treats activity_status None or 'active' as served (_served_tag, server.py:711-717), and otherwise raises ProjectNotServedError (a DaemonError subclass, mcp/errors.py:54) with a PROJECT_NOT_SERVED message. It fails open if the lookup fails.
- **connected clients:** partial — SSE clients: yes, in daemon memory only, with no endpoint. mcp_sse.py:59 holds a module-level _sessions: {sessionId: {queue, server: MCPServer}}. An entry is added on GET /mcp/sse (:94-109) and removed when the stream ends (:146-147), so len(_sessions) is the number of live SSE sessions right now. Each session's MCPServer exposes _client_name, _client_version and _initialize_roots (workspace URIs from initialize). Mapping a session to a project means matching those roots against project paths (INFERRED). The roots may be empty for clients that send none (e.g. Antigravity, per the PREP_WORKSPACE comment at server.py:849-851). No session-open timestamp or last-activity time is stored. Stdio clients (`prep mcp`, used by Claude Code CLI, Cursor and others) run as separate processes. They reach the daemon over HTTP with only an IPC Bearer token (server.py:500-511) and no client-identifying header, so the daemon cannot see them as connected. Recent activity is the only proxy for both kinds: MAX(timestamp) of mcp_tool_call rows per project and client in audit_log.db. That shows 'used recently', not 'connected'. A connected but idle agent and a disconnected one look the same. INFERRED: the honest label is 'Last agent call: 12 min ago (Claude Code)'. A 'Live SSE sessions: N' line could be added from _sessions as a small extension.

### Alert feasibility

| Alert | Feasible | Computation |
|---|---|---|
| Not served over MCP: agents can't see this project | yes | served = activity_status in (None, 'active'), the same rule as MCPServer._served_tag (server.py:711-717), using get_project_activity_status(project_id) (project_helpers.py:230). Alert when not served. Use 'locked' for the archived or Free-slot wording, matching _require_served's two messages (server.py:760-768). This is deterministic and needs no telemetry. Optional enrichment: COUNT of ProjectNotServedError rows with project_id=? in the window ('an agent asked N times'). This counts only calls where the agent passed an explicit project_id. |
| The agent's last N searches returned nothing | yes | SELECT details FROM audit_log WHERE event_type='mcp_tool_call' AND project_id=? AND json_extract(details,'$.tool')='prep_search' ORDER BY timestamp DESC LIMIT N. Fire when all N have empty=true and error IS NULL. Reset on the first non-empty call. Suggested N=3, possibly within a recency bound such as 24 h so a stale streak does not linger. Caveats: (a) empty is heuristic (_result_is_empty: count==0, empty results/dependents lists, or marker strings, server.py:4348-4367); (b) only rows from 2026-09-06 onward carry the flag; (c) a search that failed implicit routing has NULL project_id and is invisible here. Today open-claude-code shows a 27% empty rate over 51 searches, so N=3 consecutive is a reasonable bar (INFERRED). |
| No agent calls in the last X hours | partial | MAX(timestamp) WHERE event_type='mcp_tool_call' AND project_id=?. Computing it is trivial, but the meaning is ambiguous. It cannot separate 'agent disconnected' from 'user not coding', and calls that failed routing (ProjectSelectionAmbiguousError, 205 rows, all NULL project_id) make a misrouted agent look like silence. INFERRED recommendation: show it as a neutral state ('Last agent call 3 d ago · Claude Code'), not as an alert. Upgrade it only if live SSE sessions exist and mcp_sse._sessions roots match this project while no calls are recorded. |
| Agent calls are slow (p50 latency high) | yes | Load details.elapsed_ms for prep_search (or all tools) with project_id=? in the window. Compute p50 and p90 in Python and alert when p50 exceeds a threshold with n >= a minimum (e.g. n>=10). elapsed_ms is MCP-side wall time including the daemon loopback, so it reflects what the agent experiences. Caveats: it includes embedder cold start after PREP_EMBED_IDLE_RELEASE_SEC (3-6 s) and contention while the pipeline runs, so the threshold needs tuning or the alert should be suppressed during an active rebuild (INFERRED). Today SourcePrep's prep_search p50 is 15.0 s and p90 70.8 s over 7 days, so this would fire. It is not deterministic, so per the 2026-11-17 decision it belongs in the pane, not the Compact alert slot. |

### Other signals

- CONFIRMED: real latency data for the 'is it good context' story. prep_search over the last 7 days: SourcePrep (f1636374) n=55, p50 15.0 s, p90 70.8 s, 5 empty; open-claude-code (4c7c7f1f) n=51, p50 3.7 s, p90 16.9 s, 14 empty (27%); Applifier (7cdea5e4) n=6, p50 4.3 s. A latency alert would fire for SourcePrep today. INFERRED cause: embedder cold start and pipeline contention.
- CONFIRMED: error-type distribution is a strong 'agent cannot reach this project' signal. ProjectSelectionAmbiguousError has 205 rows, all with NULL project_id. These are agents whose workspace could not be routed to any project. Today it cannot be shown per project. It could be shown as a global 'N agent calls could not pick a project' notice.
- CONFIRMED: the intent field (locate, explain, trace, rationale, discover) lets the pane show the empty rate per intent. The LOCATE→EXPLAIN auto-fallback (server.py ~4569-4598) means a recorded empty LOCATE call means both paths failed, or the query was single-token.
- CONFIRMED: result_chars gives a 'context delivered' volume per call. That supports a 'how much context did agents get today' tile.
- CONFIRMED: GET /projects/{id} activity_status plus the 14 explicit-id ProjectNotServedError rows support 'an agent asked for this project N times while it was off' when the agent passed project_id.
- CONFIRMED: dogfood_probe audit rows (46, last 2026-09-06) hold the synthetic per-project probe scorecard (context, hub_files, locate, impact, search). They could seed a 'known-good queries' health check, but they are stale.
- CONFIRMED: AgentOpsPanel's 'MCPConnectionCard' is mis-named. It shows Paperclip skill install status (GET /paperclip/skill-status, MCPConnectionCard.tsx:1-45; useDashboardPanels.tsx:439-447), not MCP client connectivity. The Agent pane must not reuse it as a 'connected' signal.
- CONFIRMED: the dashboard already has an MCP config snippet resolver (useDashboardPanels.tsx ~466, /mcp/config per IDE). The Agent pane's 'not served' and 'no calls yet' empty states can link to it.

### Privacy

- CONFIRMED: details.query stores raw agent input truncated to 200 chars with NO redaction (server.py:4398-4407). The value is the first of query, task, symbol or file_path. prep's `task` arg is the agent's free-text task description, which can paraphrase user prompts, paste code or include secrets.
- CONFIRMED: the pre-embed secret scan (dc49c83c, src/prep/core/secret_scan.py + core/index.py) applies only to content being indexed, never to telemetry. Its helpers can be reused at read time: secret_scan._redact (secret_scan.py:52) over content_sanitizer.BUILTIN_SECRET_PATTERNS, plus detect_secrets.
- CONFIRMED: the raw query text already leaves the DB through GET /admin/audit-log/export (settings.py:565-575) and POST /admin/audit-log. The daemon binds 127.0.0.1 by default (server.py:1355, cli.py:223), so this is local-only unless the user changes --host.
- INFERRED, safe to show locally without redaction: tool, intent, empty, error class, elapsed_ms, result_chars, timestamp, client name, args_keys (argument names only, no values).
- INFERRED, show only after redaction and behind an explicit expand: the query preview. Run _redact, cap at ~80 chars, and never include it in the Compact item, the notifications, or any Teams Sync or S3 upload path. The Teams Sync S3 upload already has a known source-leak issue per project memory. Never add the endpoint's output to an exported bundle by default.
- CONFIRMED: observation content is agent free text and can contain code. It is already served unredacted by GET /projects/{id}/observations. The Agent pane should show category and count, with content previews truncated.
- INFERRED: no retention means old raw queries persist indefinitely. A purge_before schedule (method exists, no caller) or a query-text TTL is a privacy follow-up.

### Endpoint sketch

```
GET /projects/{project_id}/agent-activity?window_hours=24&recent=10 (read-only; new router file, e.g. api/routers/projects/agent_activity.py). Sources: get_project_activity_status (project_helpers.py:230); audit_log.db rows with event_type='mcp_tool_call' AND project_id=? AND timestamp>=since, read through AuditLog.query(project_id=…), which already supports the filter, with normalisation reused from dogfood_report._mcp_calls; observation_store.get_stats plus get_recent(limit=1) for last_at. Optional extension: count of mcp_sse._sessions whose server._initialize_roots contain the project path. Percentiles are computed in Python, since SQLite has no percentile function.

Response (ok envelope):
{
  "project_id": "f1636374-…",
  "served": {"activity_status": "active"|"inactive"|"locked", "served": true, "reason": null|"serve_off"|"archived_or_slot"},
  "window": {"since": 1794843164.0, "until": 1794929564.0, "hours": 24},
  "activity": {
    "last_call_at": 1794929564.2 | null,
    "last_client": "local-agent-mode-prep (via mcp-remote 0.16.6)",
    "calls": 42, "by_tool": {"prep_search": 30, "prep": 8, "prep_impact": 4},
    "errors": 1, "by_error": {"ReadTimeout": 1},
    "empty": 6, "empty_rate": 0.14,
    "search": {"calls": 30, "empty": 5, "empty_rate": 0.17, "by_intent": {"locate": {"calls": 12, "empty": 4}},
               "latency_ms": {"p50": 14992, "p90": 70801}},
    "latency_ms": {"p50": 3100, "p90": 41000},
    "result_chars_total": 182340,
    "consecutive_empty_searches": 0,
    "not_served_refusals": 0
  },
  "clients": [{"name": "claude-code", "display": "Claude Code", "calls": 12, "last_call_at": 1794929000.0}],
  "recent": [{"at": 1794929564.2, "tool": "prep_search", "intent": "locate", "empty": true, "error": null,
              "elapsed_ms": 80.4, "result_chars": 176, "client": "…", "query_preview": "<redacted, ≤80 chars>"}],
  "observations": {"total": 67, "fresh": 67, "stale": 0, "by_category": {"bug": 56, "decision": 7, "note": 1, "pattern": 3}, "last_at": 1794923160.7},
  "live_sse_sessions": 1 | null,
  "alerts": [{"id": "not_served", "severity": "warning", "message": "Not served over MCP. Agents can't see this project."},
             {"id": "empty_search_streak", "severity": "warning", "message": "The agent's last 3 searches returned nothing.", "n": 3}],
  "coverage": {"unattributed_calls_in_window": 4, "telemetry_since": 1788670295.0,
               "note": "Calls that failed to pick a project are not counted here."}
}

Compact 'agent' item (derived from the same response, so no second endpoint): {state: "not_served"|"degraded"|"active"|"idle"|"never", last_call_at, last_client_display, top_alert_id}. Precedence: not_served > empty_search_streak > slow > active (call within window) > idle (calls exist, none in window) > never (no rows). Per the 2026-11-17 decision, only the two deterministic alerts drive the Compact alert slot.
```

### AgentOpsPanel relocation

AgentOpsPanel (packages/ui/src/components/agents/AgentOpsPanel.tsx; mounted as 'agent-ops' in src/prep/dashboard/src/hooks/useDashboardPanels.tsx:988 and :1494) mixes three things of different scope, so it should be split rather than moved whole (INFERRED from CONFIRMED wiring). (1) The global Paperclip pieces go to Settings › Integrations (pages/Integrations.tsx, GLOBAL_PAGES 'integrations' in routeParser.ts; it currently holds only an 'AI Gateway' row, and its description is already 'Connected IDEs and the AI Gateway'). These are MCPConnectionCard, which is really the Paperclip skill install from GET /paperclip/skill-status and is global per the comment at useDashboardPanels.tsx:438, and PushSettings. Add a 'Paperclip' Section there. Rename MCPConnectionCard's heading to 'Paperclip skill' so it is not confused with MCP client connectivity. PushSettings is component-local useState only (useDashboardPanels.tsx:425) and is not persisted; fix that or drop it in the move. (2) The engine rows (HR Agent, Researcher, Custodian) are per-project: they fetch /projects/{id}/agents/status (useDashboardPanels.tsx:427-436) and POST per-project runs. They fit a project-scope page. Options are a new PROJECT_PAGES entry such as 'agents' ('Agent engines'), or a Section on 'deep-analysis' (DeepAnalysis.tsx, the existing project page for LLM-driven work). The README decision (2026-11-17) does not choose between these; Eric should pick. (3) The Integrations page should also host the per-IDE MCP config snippet (the /mcp/config resolver at useDashboardPanels.tsx ~466), which the 'not served' and 'never' empty states of the Agent pane can deep-link to (?settings=integrations).

### Gaps

- Implicit-routing failures are unattributed. Calls that fail before a project is resolved get project_id NULL (server.py:4490-4491, 4953-4958): 205 ProjectSelectionAmbiguousError rows, ProjectNotFoundError, and implicit ProjectNotServedError. Fix: on routing failure, record the candidate roots or working_dir, or the matched project id, before raising. Without it, 'agent can't reach this project' is invisible in a per-project view.
- An explicit project_id is recorded unvalidated. The DB holds typo ids (aaa78a44-…fe5/fe6) and names ('applivation'). The endpoint should filter to registered ids, and the writer could normalise.
- Test pollution: 'proj_test' and 'proj_override' rows (client 'unknown', 2026-09-06) are in the live audit_log.db. Some test wrote to the real data_dir. The endpoint must ignore unregistered project ids, and the test should be isolated.
- No retention: AuditLog.purge_before has no caller, so raw query text is kept forever. A schedule or a query-text TTL is needed.
- No redaction of details.query at write time. A read-time redaction pass is needed before any UI shows query previews.
- Clients are not detectable as connected. SSE sessions live only in mcp_sse._sessions, with no timestamps and no endpoint. Stdio clients cannot be seen by the daemon (no identifying header). 'Connected' can only be approximated as 'last call N min ago'.
- _client_version is captured but not written to telemetry. There is no display-name mapping for free-form clientInfo names (e.g. 'local-agent-mode-prep (via mcp-remote 0.16.6)', 'rmcp').
- No existing per-project read endpoint. POST /admin/audit-log lacks a project_id filter and is a POST. A new GET endpoint is required. Also confirm whether it should be tier-gated (feature_gate.py:60 lists audit_log as ENTERPRISE, while the existing /admin routes appear ungated). This is a product decision.
- The empty flag is heuristic (marker strings and count==0) and is not validated against relevance. 'Got good context' beyond 'non-empty' (e.g. whether the agent used the result) has no signal today.
- Rate-limited calls are not recorded (_check_rate_limit raises before the audited try block, server.py:4459).
- Observations carry no reliable author or client (created_by is NULL on 118 of 125). /observations/stats has no last_at, so the endpoint needs observation_store.get_recent(limit=1) or a small stats addition.
- Cross-process consistency: stdio `prep mcp` processes write the audit DB directly. If a client launches them with a different PREP_DATA_DIR than the daemon, their calls are invisible to the daemon's endpoint (INFERRED, unverified).
- Latency thresholds for a 'slow' alert are unvalidated. They need suppression during an active pipeline run, which would read pipeline status from src/prep/services/pipeline/*, where uncommitted edits from another session exist.
- The AgentOps engine-row destination (a new project page or Deep Analysis) is undecided in the README decision log.

---

## E4 — Chrome inventory

| Element | Location | Position | z | Trigger | Actions | Portaled | Collisions |
|---|---|---|---|---|---|---|---|
| StartupScreen (connecting / initializing) | src/prep/dashboard/src/components/StartupScreen.tsx:85-178; early return at src/prep/dashboard/src/App.tsx:1145-1154 | fixed inset-0. It replaces the whole App tree: App returns only this element, so no banner, toast mount or UpdateBanner renders while it shows (CONFIRMED App.tsx:1145). | z-50 | !isConnected // loading (App.tsx:1145). Polls GET /health every 1s for up to 30s (StartupScreen.tsx:25-63). | None | No. It is the sole App output; only ToastProvider's empty stack is a sibling (main.tsx:33-35). | None in-app. INFERRED: because UpdateBanner is not mounted in this state, a Tauri build whose daemon never comes up cannot be offered an update. This is the first of two daemon-down designs; the second is the red banner after connect. |
| StartupScreen (failed) | src/prep/dashboard/src/components/StartupScreen.tsx:181-210 | fixed inset-0, centered card | z-50 | 30s /health timeout (StartupScreen.tsx:48-50) | Retry Connection, Quit App (window.close) | No (sole App output) | None. The pre-connect daemon-down state is full-screen; the post-connect state is a z-100 banner (App.tsx:1203). Nothing designs them as one state (CONFIRMED). |
| App Toast (dashboard-local) | src/prep/dashboard/src/components/Toast.tsx:90-109; mounted App.tsx:1159; state App.tsx:135-138 | fixed bottom-6 left-1/2 -translate-x-1/2, w-[90vw] max-w-lg (512px) | z-[100] | showToast(): 13 call sites in App.tsx, and passed as onError into hooks (App.tsx:249, :576). Auto-dismiss after 3-6s by variant (Toast.tsx:34-61). | Close (X) only. No role or aria-live (CONFIRMED by grep), so screen readers do not hear it. | No (inside #root) | INFERRED from z-values: it sits beneath SettingsOverlay (z-110, portaled), so errors raised from Settings, such as Danger Zone resets that route through useTraceSystem onError → showToast (App.tsx:576), are hidden while the overlay is open. INFERRED arithmetic: its right edge (W/2+256) overlaps the future 380px right drawer when the window is narrower than about 1272px, by 36px at the Tauri default of 1200. It does not touch the top rail. |
| ToastProvider stack (shared primitive) | packages/ui/src/components/primitives/Toast.tsx:112-157; mounted src/prep/dashboard/src/main.tsx:33-35 (wraps App) | fixed bottom-4 right-4, max-w-sm (384px), stacked flex-col | z-[9999] | useToast().push. Its only consumer is useCancelToast (packages/ui/src/hooks/useCancelToast.ts:28), used by SidebarPipelineQueue's cancel button (SidebarPipelineQueue.tsx:241). Default duration 12s; durationMs 0 makes it sticky. | Optional action button ('Switch to Manual', which PUTs auto_config), Dismiss. It sets role=alert or role=status (CONFIRMED). | No (a sibling of App inside #root) | CONFIRMED same corner as the Settings FAB (bottom-4 right-4); the FAB is z-40 and sits beneath it. INFERRED: it falls exactly inside the bottom of the future 380px right-edge drawer. At equal z-9999, the portaled modals (body children after #root) paint over it by DOM order. |
| ErrorToast (dead) | src/prep/dashboard/src/components/ErrorToast.tsx:29-46 | fixed bottom-6 left-1/2 -translate-x-1/2 | z-[100] | Never. Nothing imports it (CONFIRMED by grep across dashboard and packages/ui). | Close | No | Dead code. It occupies the same slot as the App Toast. Delete it during S2. |
| UpdateBanner (available / downloading / ready / error) | src/prep/dashboard/src/components/UpdateBanner.tsx:126 (error), :152 (downloading/ready), :175 (available); mounted App.tsx:1160 | fixed inset-x-0 top-0 (spans the sidebar and canvas); overlays content without pushing it down | z-[90] | Tauri only (isTauri, UpdateBanner.tsx:18). checkUpdate runs 5s after mount, then every 30 minutes (:47-58). | What's new (link), Update & Restart, Retry, Dismiss | No | Covered by the other three top-0 banners (z-95/96/100) at the same coordinates (CONFIRMED). INFERRED: covers the sidebar brand header, the collapse toggle (Sidebar.tsx:91-112) and the top of <main>, and would cover the future header and rail. CONFIRMED content defect: 'What's new' links to github.com/MagneticAnomaly/SourcePrep-MCP/releases (UpdateBanner.tsx:185), while the updater endpoint is MagneticAnomaly/SourcePrep (src/prep/dashboard/src-tauri/tauri.conf.json:66-68). |
| Project-limit banner | src/prep/dashboard/src/App.tsx:1161-1181 | fixed inset-x-0 top-0 | z-[95] | isOverProjectLimit, meaning more than 1 project on the free tier (App.tsx:986-988), and not dismissed (session-only state, App.tsx:185) | Upgrade to Pro (openSettingsAt('license')), Dismiss | No | Fully hidden under the stale-daemon (z-96) and daemon-lost (z-100) banners at identical coordinates (CONFIRMED). No role=alert. INFERRED: the 'updates are paused' claim needs re-checking against the 2026-09-16 auto-run contract and the Phase 148 README rebase note ('there is no Free tier'). |
| Stale-daemon banner | src/prep/dashboard/src/App.tsx:1182-1202 (data-testid stale-daemon-banner); state :73-77, :94 | fixed inset-x-0 top-0 | z-[96] | GET /health code.stale && changed_count > dismissedAt && !isDaemonUnhealthy | Dismiss (stays dismissed until the changed-file count grows) | No | Covers the project-limit and update banners (CONFIRMED). Live now: GET /health at about 15:55Z on 2026-11-17 returned code.stale=true, changed_count=10 (CONFIRMED). INFERRED: the dev dashboard is therefore showing this banner over the sidebar header unless someone dismissed it. It is a developer-only concern rendered for every user. |
| Daemon-lost banner | src/prep/dashboard/src/App.tsx:1203-1208; health loop :81-131 | fixed inset-x-0 top-0 | z-[100] | isDaemonUnhealthy after 3 consecutive /health failures 5s apart, roughly 15s to detect (App.tsx:84, :102-104, :122). Checks are skipped while document.hidden, and the fail count resets when the tab becomes visible again (:90, :110-118). | None | No | Covers every other banner (CONFIRMED). INFERRED: hidden beneath SettingsOverlay (z-110) while that is open. It has no role=alert. Today it is the only daemon-down signal after connect; the rail has no daemon-down branch (02_REVIEW §4). |
| SettingsOverlay | src/prep/dashboard/src/components/settings/v2/SettingsOverlay.tsx:57-102; mounted App.tsx:1209-1280 | Portal to document.body, fixed inset-0, full-screen panel with a backdrop | z-[110] | ?settings=<page> URL param. Opened by the FAB, the ⌘, / Ctrl+, shortcut (App.tsx:269-286), project-limit 'Upgrade', AddProjectModal onUpgrade, and openSettingsAt (App.tsx:161-166). | Close (X, backdrop click, Esc, ⌘,). Settings › 'Open AI Gateway' closes the overlay and dispatches prep:open-ai-gateway → openDetails('llm-status') (App.tsx:222-229, :685-690). role=dialog aria-modal. | Yes | INFERRED from z-values: it masks all banners and the z-100 App Toast, so feedback and daemon-loss are invisible while it is open. INFERRED: the InfoTooltip portal (z-50) paints beneath it, so tooltips used on its own pages are hidden (Sources.tsx:499, DangerZone.tsx:347). Esc runs on a window listener; ConfirmDialog stops propagation first. |
| Settings FAB | src/prep/dashboard/src/App.tsx:1281-1290 | fixed bottom-4 right-4 | z-40 | Always visible after connect | Opens Settings at 'sources' when a project is selected, otherwise 'appearance' | No | CONFIRMED: sits under the ToastProvider stack (same corner, z-9999), the details overlay (z-50) and the full-screen modals. INFERRED: falls inside the future 380px drawer's footprint. D1b_PLAN §4-2 / T6 (:80, :196) moves it into the header. |
| Background image layer | src/prep/dashboard/src/App.tsx:1291-1297 | fixed inset-0, opacity-10, pointer-events-none | z-[-1] | bgImage set (localStorage prep_bg_image; Settings › Appearance) | None | No | INFERRED from CSS painting order: a negative-z positioned layer paints beneath in-flow blocks, so AppShell's opaque bg-background root (AppShell.tsx:44) probably hides it entirely. Under the paned 'one continuous surface' grammar it needs a keep-or-delete decision. |
| AppShell frame (header slot absent) | packages/ui/src/components/navigation/AppShell.tsx:43-71; App.tsx:1298-1486 | In-flow flex h-screen overflow-hidden. Sidebar column, then main column containing [tabs slot] and a content region (relative, :62) with <main> (overflow-auto p-6, :64) and the overlay sibling (:68). | none (not a stacking context today) | Always after connect | None | No | INFERRED: because of h-screen, an in-flow BannerStack placed above AppShell would push it past the viewport. The root must become a flex child of a 100dvh column, and --chrome-h must include the banners. D1b_PLAN T9 (:244) adds container-type: inline-size to the content region (:62). That makes the region the containing block and a stacking context for every non-portaled fixed descendant (D1b §2.1 caveat; the stacking-context consequence is INFERRED from the CSS Containment spec). |
| Sidebar (brand header, collapse toggle, resize handle, footer) | packages/ui/src/components/navigation/Sidebar.tsx:80-141; App.tsx:1300-1350 | In-flow, h-full. w-16 when collapsed, otherwise 240-480px (default 280, localStorage prep_sidebar_width). The resize handle is absolute right-0 (:127). | Resize handle z-10 (in the root context; the aside has no z-index) | Always | Collapse/expand (persisted, App.tsx:140-145), drag to resize (mouse only, no keyboard) | No | INFERRED: every top-0 banner covers the brand row and the collapse toggle. The h-16 brand row needs to align with whatever app header S2 defines (D1b §1.2 draws the header over the content column only). |
| ProjectList (rows, Add Project, extraActions slot) | packages/ui/src/components/navigation/ProjectList.tsx:273-361 (rows :75-268); App.tsx:1311-1349 | In-flow in the sidebar. The list scrolls; the beforeActions block and the Add Project row are pinned below it (:324-358). | Row content z-10/z-20 (local) | Always | Select (name button), unarchive on a locked row, ops-panel trigger (SlidersHorizontal, aria-expanded), Add Project → AddProjectModal, extraActions slot (PanelPicker) | No | No positional conflicts. Per the D1a review the queue and gateway seam in beforeActions is load-bearing (D1a_REVIEW §7). |
| SidebarPipelineQueue | packages/ui/src/components/navigation/SidebarPipelineQueue.tsx:301-470; mounted App.tsx:1315-1318 via ProjectList beforeActions | In-flow, pinned below the project list. Not mounted when the sidebar is collapsed (App.tsx:1313). | none | Expanded sidebar | Pause, Resume, Priority cycle none→boost→exclusive (no confirmation), Cancel/Dismiss (no confirmation; feedback through the ToastProvider). Data comes from a raw fetch of GET /system/pipeline-queue every 10s plus an SSE queueVersion refetch (:160-205), which bypasses the api client. INFERRED: the Tauri apiKey is therefore not sent. | No | None positional. R6 Option 2 and D1b §5.2 point it at a header pill plus drawer. D1a declared 'the queue is not moving' (D1a_REVIEW §7; D1a_PLAN:508-523), and D1b_PLAN:455 leaves it untouched. |
| SidebarAIGateway (expanded) | packages/ui/src/components/navigation/SidebarAIGateway.tsx:200-335; App.tsx:1319-1322 (beforeActions) | In-flow below the queue | none | Expanded sidebar | Toggle section (persisted). 'Open AI Gateway details' (:239) → layoutApiRef.openDetails('llm-status'). | No | INFERRED: D1b §6 (spec :419) kills the llm-status panel, so this action, the collapsed-rail click and Settings' onOpenAiGateway all dangle. There is no reduced-motion handling for the pulse. |
| SidebarAIGateway (collapsed rail) | packages/ui/src/components/navigation/SidebarAIGateway.tsx:149-195; App.tsx:1303-1309 (Sidebar footer) | In-flow in the sidebar footer. The worker-count superscript is absolute -top-1 -right-2 (:185). | none | Collapsed sidebar | Click → openDetails('llm-status') | No | Same dangling-target issue as the expanded view |
| PanelPicker dropdown | packages/ui/src/components/layout/PanelPicker.tsx:72-178; App.tsx:1336-1348 (ProjectList extraActions) | Dropdown fixed via inline style from getBoundingClientRect (:37-54). Backdrop fixed inset-0 (:89). | Dropdown 50 (inline); backdrop z-40 | 'Panels' button when the sidebar is expanded and the layout is ready | Toggle panel; Refit; Reset (window.confirm, :65); Copy/Paste layout (window.alert, ModularDashboard.tsx:92-112) | No | INFERRED: the backdrop (z-40) sits below the ops panel (z-45), so the ops panel stays clickable with the picker open. Retired by D1b (D1b_PLAN T10; R6 review). |
| ProjectOperationsPanel | packages/ui/src/components/navigation/ProjectOperationsPanel.tsx:109-148; sections ProjectOperationsPanel.sections.tsx:206-414; mounted App.tsx:1352-1394 via the AppShell overlay | absolute inset-y-0 left-0, w-[22rem] (352px), inside the content region (AppShell.tsx:62, :68). Starts at the sidebar's right edge. | z-[45] | opsProjectId, toggled from a row trigger (App.tsx:149, :1333-1335). It binds to its own project, not the selection. | Toggle Serve and Auto-run; set priority and pipeline mode; launch archeology preflight; Archive/Unarchive/Delete through ConfirmDialog; Close (X, Esc, trigger). Esc uses a document listener that yields when any [role=dialog],[role=alertdialog] exists, then calls stopImmediatePropagation (:68-85). role=complementary, non-modal, focus moves to the heading. | No | INFERRED: covers the left 352px of the canvas or monitor band. If the rail lives in the header slot, the panel starts below it. Opened together with the 380px drawer in a 920px content column (Tauri 1200 − 280 sidebar), it leaves about 188px. CONFIRMED: AddProjectModal has no role=dialog, so Esc closes the ops panel behind it. Uncommitted, another session: RebuildRollbackConfirmation's inline role="dialog" (packages/ui/src/components/trace/RebuildRollbackConfirmation.tsx:147, untracked) makes this panel's Esc inert while it shows. D1b_PLAN §4-8 wrongly assumes the dialog query matches this panel (02_REVIEW §3.2). |
| ConfirmDialog (archive / delete project) | packages/ui/src/components/primitives/ConfirmDialog.tsx:72-129; used ProjectOperationsPanel.sections.tsx:372-414 | Portal to body, fixed inset-0 with a backdrop | z-[9999] | Archive or Delete in the ops panel | Cancel, Confirm. Esc runs on the document with stopPropagation. role=alertdialog aria-modal. | Yes | None positional |
| SyncStatusCard | packages/ui/src/components/team/SyncStatusCard.tsx:57-106; mounted App.tsx:1398-1418 | In-flow at the top of <main>, above ModularDashboard; scrolls with the canvas | none | projectStatus.sync present and sync.enabled | 'Sync Now' (api.syncNow + toast, App.tsx:1401-1416). This is the only Sync Now control in the app (CONFIRMED). | No | Pushes the grid down (about 120px per R6 §5.2). Duplicates TeamSyncIndicator. Deletion is planned (D1b §10.3; D1b_PLAN:264-266). CONFIRMED: TeamSyncIndicator has no click handler, so deleting the card as planned removes Sync Now. |
| ModularDashboard header row (headerRight cluster host) | packages/ui/src/components/layout/ModularDashboard.tsx:222-243; headerRight App.tsx:1432-1475 | In-flow at the top of <main> (mb-4); scrolls away with the canvas | none | Always rendered for a selected project, because headerRight is always a <div> (CONFIRMED App.tsx:1433). INFERRED: when all three badges return null, it leaves an empty row. | See the child elements | No | D1b_PLAN §4-2 (:80) keeps this as a second row below the rail. That contradicts D1b §4.3 ('rail is the header's bottom edge') and the TODO for 2026-11-17 step 2 (the identity cluster moves into the header, no second row). |
| ArcheologyFreezeBadge + quick-action popover | packages/ui/src/components/archeology/ArcheologyFreezeBadge.tsx:87-173; App.tsx:1434-1456 | The badge is in-flow in headerRight. The popover is position:fixed via inline style (top = rect.bottom+6, right = innerWidth − rect.right; :40-50). The backdrop is fixed inset-0 (:125). | Popover 50 (inline); backdrop z-40 | status.enabled (the archeology block of /pipeline/status) | View Subsystem Blueprints (openDetails 'subsystem-blueprints'); Copy MCP Agent Prompt Snippet (clipboard + App toast); Re-Run Archeology Snapshot… (preflight modal). No Esc handler and no menu role. | No (CONFIRMED) | INFERRED from CSS containment: once T9 puts container-type on the content region, both popover and backdrop re-anchor to that container. The popover shifts down by the container's top offset, and the backdrop no longer covers the sidebar or header. INFERRED: the right-anchored popover opens over the 380px drawer. The backdrop (z-40) sits below the ops panel (z-45). |
| Git branch chip | src/prep/dashboard/src/App.tsx:1457-1472 | In-flow in headerRight | none | pipelineEvents[selected].branch (SSE) | None (title tooltip only) | No | Needs the badge-tray admission rule. No reduced-motion handling. |
| TeamSyncIndicator + hover tooltip | packages/ui/src/components/team/TeamSyncIndicator.tsx:70-102; App.tsx:1473 | Pill in-flow in headerRight. The tooltip is portaled, fixed below the pill (:86-101). | Tooltip z-50 | sync.enabled | None. Hover only: no tabIndex or onClick, so it cannot be reached by keyboard (CONFIRMED). | Tooltip yes; pill no | Duplicates SyncStatusCard. INFERRED: the z-50 tooltip sits beneath the banners and the Settings overlay. |
| No-project EmptyState | src/prep/dashboard/src/App.tsx:1478-1485 | In-flow in <main> | none | !selectedProject | Add Project | No | D1b_PLAN T7 shows only the Settings button in the header in this branch. 02_REVIEW §3.5 requires an onboarding redesign. |
| AddProjectModal | packages/ui/src/components/project/AddProjectModal.tsx:89-...(:98); mounted App.tsx:1488-1499 | fixed inset-0 with a backdrop, at App root | z-50 | Add Project (sidebar or EmptyState) | Add, Close (X or backdrop), Upgrade → Settings › License | No (but mounted at App root, so containment does not affect it) | CONFIRMED: no role=dialog, no aria-modal, no Esc handler. INFERRED: top-0 banners (z-90 to 100) paint over its upper region, and an Esc keypress closes the ops panel behind it. |
| ArcheologyPreflightModal | packages/ui/src/components/archeology/ArcheologyPreflightModal.tsx:109-145; App.tsx:1501-1507 | Portal to body, fixed inset-0 | z-[9999] | preflightOpen, from the ops-panel launcher or the freeze badge's Re-run | Authorize, Close. Esc runs on the document with stopPropagation (:70-80). role=dialog. | Yes | None positional |
| ModularDashboard details overlay (chrome-launched) | packages/ui/src/components/layout/ModularDashboard.tsx:315-351 (Esc :162-173, body scroll lock :175-182) | fixed inset-0, full-screen, inside <main> (non-portaled) | z-50 (content z-10 local) | layoutApi.openDetails(id). Chrome callers: SidebarAIGateway ('llm-status'), the Settings prep:open-ai-gateway event, the freeze badge ('subsystem-blueprints'), and pane chrome. | Close (X, backdrop, Esc on a window listener). role=dialog aria-modal. | No | Covers the sidebar, the FAB and the ops panel. INFERRED: the banners (z-90 to 100) overlay its header. D1b §2.1 notes it re-anchors to the content column under containment. INFERRED: D1b_PLAN T10 (:263) relocates it to App root until T11, so during that window it covers the new header and rail, against D-g. |
| BugReportModal (LogConsole) | packages/ui/src/components/console/BugReportModal.tsx:181-410; launcher LogConsole.tsx:145-153; mounted LogConsole.tsx:165-170 inside the 'log-console' panel (useDashboardPanels.tsx:738) | Portal to document.body (CONFIRMED :409), fixed inset-0 | z-[9999] | Bug icon in the LogConsole toolbar | Submit (POST https://support.sourceprep.io/api/bug-report, :9 and :123), download report, mailto fallback. role=dialog. | Yes | INFERRED: Esc runs on a document listener without stopPropagation (:55-63), so one keypress also closes a window-level overlay (details or Settings) behind it. CONFIRMED: it is portaled, so 02_REVIEW §5's T9 claim that BugReportModal re-anchors under containment is wrong. Its launcher lives in log-console, which becomes incident-drawer content (D1b §6, spec :414). |
| GitignoreHygieneModal (Gate 1) | packages/ui/src/components/project/GitignoreHygieneModal.tsx:74-181; mounted inside the 'status' panel content (src/prep/dashboard/src/hooks/useDashboardPanels.tsx:860-866) | Portal to body, fixed inset-0 | z-[9999] | gateState === 'gate1' from handleBuild | Fix first, Force exclude, Continue. Esc with stopPropagation. role=dialog. | Yes | Its mount host, the 'status' panel, dissolves into the rail (D1b §9), so the mount must move to App root (02_REVIEW §3.5). |
| InfoTooltip (shared) | packages/ui/src/components/primitives/InfoTooltip.tsx:100-120 | Portal to body, fixed, positioned at the trigger | z-50 | Hover or focus of an info icon | None | Yes | INFERRED: renders beneath SettingsOverlay (z-110) and every z-9999 modal, so tooltips on the Settings Sources and Danger Zone pages are invisible. |
| Native window.alert / window.confirm | packages/ui/src/components/layout/PanelPicker.tsx:65; ModularDashboard.tsx:92-112; packages/ui/src/components/project/FolderTreePanel.tsx:207 | Browser or OS dialog | n/a (native) | Layout reset, copy and paste; deleting a scope | OK/Cancel | n/a | INFERRED risk: the Tauri allowlist has no `dialog` entry (tauri.conf.json:13-24), so behavior in the desktop app is unverified. The layout uses die with the PanelPicker; FolderTreePanel's use remains. |
| RebuildRollbackConfirmation inline 'dialog' (UNCOMMITTED, another session) | packages/ui/src/components/trace/RebuildRollbackConfirmation.tsx:147 (untracked file) | In-flow box inside the pipeline panel | none | Rebuild rollback confirmation (DEC-8 work) | Confirm or cancel the rollback | No | Depends on uncommitted code. role="dialog" on a non-modal box matches ProjectOperationsPanel's dialog query, which disables the panel's Esc. It would do the same to any focus-layer machine that adopts that query (02_REVIEW §3.2). The drawer needs a rollback incident class. |

### z-index ladder

The order as used today. Everything is in the root stacking context unless marked; neither AppShell nor any ancestor sets a z-index or transform outside the grid (CONFIRMED).

- z-[-1]: background image layer (App.tsx:1294). INFERRED: hidden under AppShell's opaque bg.
- auto/0: AppShell frame, sidebar, <main> content, in-flow headerRight row, SyncStatusCard, EmptyState.
- z-10: Sidebar resize handle (Sidebar.tsx:127); RGL resize handles (packages/ui/src/styles/index.css:45). The ProjectList row z-10/z-20 and the details overlay's inner z-10 are local.
- Inside each react-grid-layout item: every panel sits in a transform containing block today. DashboardGrid.tsx:111 sets useCSSTransforms; node_modules/react-grid-layout/build/utils.js:667-679 sets transform: translate (CONFIRMED). Non-portaled fixed elements inside panels are therefore already re-anchored to their grid item, for example OpportunitiesPanel backdrops at z-40 (OpportunitiesPanel.tsx:517, :757). This is pre-existing, not new with container-type.
- z-40: Settings FAB (App.tsx:1287); PanelPicker backdrop (PanelPicker.tsx:89); ArcheologyFreezeBadge backdrop (:125).
- z-[45]: ProjectOperationsPanel (ProjectOperationsPanel.tsx:115).
- z-50: ModularDashboard details overlay (:317); AddProjectModal (:98); ArcheologyFreezeBadge popover (inline, :48); PanelPicker dropdown (inline, :49); InfoTooltip (portaled, :103); TeamSyncIndicator tooltip (portaled, :89); StartupScreen (:85, :182), which renders alone.
- z-[90]: UpdateBanner (UpdateBanner.tsx:126/152/175).
- z-[95]: project-limit banner (App.tsx:1162).
- z-[96]: stale-daemon banner (App.tsx:1185).
- z-[100]: daemon-lost banner (App.tsx:1204); App Toast (Toast.tsx:93); dead ErrorToast (:32).
- z-[110]: SettingsOverlay (portaled; SettingsOverlay.tsx:59).
- z-[9999]: ToastProvider stack (primitives/Toast.tsx:116, in #root); portaled modals ConfirmDialog (:75), ArcheologyPreflightModal (:112), GitignoreHygieneModal (:79), BugReportModal (:185) and the unmounted InitExcludeReviewModal (:105). At equal z the portaled modals beat the toast stack by DOM order (INFERRED).

A token scale exists but has zero consumers: packages/ui/src/tokens/index.css:150-157 defines --z-dropdown 50, sticky 60, modal-backdrop 70, modal 80, popover 90, toast 100, tooltip 110. A grep for var(--z- finds no uses, and neither Tailwind config extends zIndex (CONFIRMED). The tokens contradict actual use: tooltips are at 50, below the 110 Settings overlay, and modals are at 9999.

Inversions that break today (INFERRED from the values): tooltip < Settings; toast and daemon-lost banner < Settings; all four banners share top-0, so only the highest is visible.

Planned change: D1b_PLAN T9 puts container-type: inline-size on the content region (AppShell.tsx:62), and T7 gives StatRail its own container. Per the CSS Containment spec this makes each a containing block and a stacking context (INFERRED). Every non-portaled fixed descendant then re-anchors to it and its z-index is capped by the container: the freeze-badge popover and backdrop, the details overlay, and the ops panel's z-45. A root-level z-40 FAB would then paint above a z-50 overlay inside the container.

### Toast systems

- 1. Dashboard-local Toast: src/prep/dashboard/src/components/Toast.tsx:90-109, mounted App.tsx:1159, one-slot state at App.tsx:135-138. Renders fixed bottom-6 center at z-[100], non-portaled, dark hex colors only, no ARIA. Fed by 13 showToast calls in App.tsx plus onError in hooks (App.tsx:249, :576). CONFIRMED.
- 2. Shared ToastProvider: packages/ui/src/components/primitives/Toast.tsx:112-157, mounted at src/prep/dashboard/src/main.tsx:33-35. Renders fixed bottom-4 right-4 at z-[9999] as a stack, with an action button, sticky mode and role alert/status. Its only consumer is useCancelToast (hooks/useCancelToast.ts:28) → SidebarPipelineQueue cancel (:241). CONFIRMED.
- 3. ErrorToast: src/prep/dashboard/src/components/ErrorToast.tsx:29-46, fixed bottom-6 center z-[100]. Dead, with zero importers. CONFIRMED.
- 4. Native window.alert/confirm used as feedback and confirmation: ModularDashboard.tsx:92-112 (copy/paste layout), PanelPicker.tsx:65 (reset layout), FolderTreePanel.tsx:207 (scope delete). Desktop behavior is unverified because the Tauri allowlist has no dialog entry (INFERRED).
- Placement conflicts: system 1 sits beneath SettingsOverlay (z-110), so it is hidden for actions taken in Settings (INFERRED). It overlaps the planned 380px drawer when the window is narrower than about 1272px (INFERRED). System 2 sits on the Settings FAB and inside the drawer's bottom area (INFERRED). D1b §10.3 says only 'Toasts stay'. D1b_PLAN:470 leaves the toast merge and R3 G3 (no action feedback) open.

### Requirements on the chrome from other docs

| Status | Source | Requirement |
|---|---|---|
| LIVE. No app header exists today: AppShell's `tabs` slot is never passed (CONFIRMED App.tsx:1298), headerRight scrolls with <main>, and the four fixed top-0 banners would cover the header and rail (02_REVIEW §3.1). | D1b_SPEC_panel-grid.md §1.2 (and D-g, README decision log 2026-11-07) | Chrome stack, top to bottom: the app header (S2's surface), then the stat rail directly under it, spanning the content column. The rail survives focus mode, the drawer and deep scroll; the focus layer begins below it. The scroll container is the content column below the rail. The header and rail never scroll away, and the sidebar never scrolls the page. |
| LIVE. The rail's content is D1b's; its placement and compression inside the header is S2's. | D1b_SPEC §4.1-4.2 | The rail is one line of five denominated stats. It compresses at T1 and below (denominators drop to state words, then stats fold into the situation cell). It is never color-alone, shows per-stat staleness, is an aria-live region, and is a named landmark with one tab stop. |
| LIVE, and reinforced on 2026-11-17: TODO.md 'Decided 2026-11-17' step 2 says the identity cluster moves into the header, with no second row. This contradicts D1b_PLAN §4-2 and T7 (:80), which keep headerRight as a row below the rail, so the plan needs a refresh. | D1b_SPEC §4.3 + §10.4 | S2 must adopt the rail as the header's bottom edge. |
| LIVE, but unbuilt and untasked: no pill exists in code, and D1b_PLAN T15's invariant 7 assumes one (02_REVIEW §3.2). TODO step 2 adds a calm-state drawer entry. | D1b_SPEC §4.3 (S2 seam) | The header activity pill is the aggregate drawer entry and an always-present handle. Its badge count must equal the number of live alert triggers. |
| SUPERSEDED by README decision log 2026-11-17. The Agent pane is built from existing data, and the agent branch goes live with two alerts: 'not served over MCP' and 'the agent's last N searches returned nothing'. Those alerts count toward the pill badge. mcp_tool_call telemetry has no API consumer today, only src/prep/core/dogfood_report.py and dogfood_probe.py (CONFIRMED by grep), so the planned read-only endpoint is a prerequisite. | D1b_SPEC §4.3 / D-l (agent branch inert until G1/G8) | The situation cell skips the agent branch until the G1/G8 endpoints ship. |
| LIVE. T12, the log-tail endpoint, is BLOCKED on another session's uncommitted DEC-8 rollback work (02_REVIEW §5). The review adds a rollback incident class. | D1b_SPEC §5.2 (incident drawer routing) | A 380px right-edge slide-over above the paned surface. It opens anchored from failing or stale Freshness/Health (to stage state and log tail), a FAILED/STALLED stage row or strip (to the log tail), and budget exhaustion (to the token ledger). The header pill opens the drawer root. Healthy stats are inert, and logs are drawer content, not panes. |
| LIVE, with 02_REVIEW §3.2/§3.6 corrections. The machine must model the ops panel explicitly, because it is role=complementary and the dialog query does not match it. F6 needs a Mac alias. Cmd+1-9 collides with browser tab switching. | D1b_SPEC §8 / D-k | Esc peels one layer per press (drawer, then focus, then inert), owned by one focus-layer state machine (normal / focus / drawer / focus+drawer). Cmd/Ctrl+1-9 jump to panes, F6 cycles band landmarks, and a skip-link strip appears on the first Tab. |
| LIVE. The toast clause is underspecified: there are two live toast systems (see toastSystems). | D1b_SPEC §10.3 (occupants of <main>) | SyncStatusCard is deleted. The headerRight cluster (freeze badge, branch chip, TeamSync) moves to S2. The no-project EmptyState becomes onboarding. The Settings FAB moves to the header. 'Toasts stay (they compose above chrome)'. |
| Drawer and pill are LIVE through D1b §5.2/§4.3. Moving the queue out of the sidebar is UNDECIDED: D1a took the queue and gateway off the table ('The queue is not moving', D1a_REVIEW §7; D1a_PLAN:508-523), D1b_PLAN:455 leaves SidebarPipelineQueue untouched, and TODO S1c says beforeActions stays load-bearing 'until the queue moves (S2/S3)'. R6's '⚡' glyph conflicts with Phase 148 §7.4's no-emoji iconography rule. | R6_FINDINGS_sidebar-queue.md Part II §2, Option 2 | A header activity pill: in calm state 'All pipelines idle · 0 in queue'; when active, a pulsing pill with project, stage n/N and queued count. It opens a 380px Activity Drawer with active and queued runs, node AIMD meters, and Pause, Resume, Cancel (with confirmation) and Priority controls. |
| BannerStack is LIVE. The header project switcher is SUPERSEDED by the two-left-panels directive (README 2026-09-10 row; D1a_ADDENDUM §1). The priority list is incomplete: a fourth banner (stale-daemon, App.tsx:1182) exists now. | R6_FINDINGS Part II §4 (chrome architecture) | A BannerStack in normal flow that pushes the viewport down, with priority daemon-lost > project-limit > update, above a 48px top bar: logo, project switcher, active run, sync, settings. |
| LIVE. TODO 2026-11-17 step 2 says it replaces the four fixed top-0 banners. | .handoff/HANDOFF-PHASE150-DASHBOARD-IA-SIDEBAR-2026-09-08.md §4 directive 1 | One BannerStack component in normal document flow replaces the top-0 banners. |
| The delete is LIVE (D1b_PLAN T10 :264-266). The popover with Sync Now is in no plan task, and TeamSyncIndicator is hover-only (CONFIRMED). The plan's deletion therefore removes the only Sync Now control, which is a gap. | Handoff §4 directive 2 (+ R6 §4.2) | Delete SyncStatusCard. Keep TeamSyncIndicator in the header, and have it open a sync-details popover with commit, time behind and Sync Now. |
| LIVE. D1b_PLAN §4-2 and T6 move it into the header slot. | Handoff §4 directive 3 | Move the Settings FAB into the top header or the navigation rail. |
| DEFERRED. S0 was never built: no code (grep) and GET /system/global/state returns 404 (CONFIRMED 2026-11-17). S0 v2 is scrutinized as needing a v3 pending DEC-9 (SCRUTINY_v2; Phase148 README 'Proposal status'). README 2026-11-17 says 'Pause All is deferred'. The banner-replacement clause is SUPERSEDED: Phase 150 owns banner composition (README 2026-09-08; v2 'API and dashboard contract'). | Phase148 PROPOSAL v1 §7.1 / §7.3 (GlobalControlBar) | A persistent top bar showing system mode (Running/Degraded/Paused) with LLM/Emb/Rust resource toggles and Pause/Resume All. It 'replaces the three competing banners', and Pause All is Compact's primary control. |
| SUPERSEDED by auto-run single authority (README 2026-09-16 row; v2 'Scope' drops serve/build). Serve over MCP and Auto-run already live in the ops panel (ProjectOperationsPanel.sections.tsx:206-236). | Phase148 PROPOSAL v1 §7.2 | Per-project Serve/Build pills on each sidebar row. |
| DEFERRED. It binds the future control-bar slot, and v3 may change it. | Phase148 PROPOSAL v2 'API and dashboard contract' | When S0 lands, the chrome renders S0 status from GET /system/global/state, from the status added to /system/pipeline-queue, and from the SSE event global_state_changed, using its generation to discard older events. It must never derive global mode from the selected project's panel. |
| DEFERRED / open (S2/S3) | Phase148 resource toggles placement (TODO 'Research still open') | Decide whether the resource toggles live in SidebarAIGateway or the header spine. |
| LIVE: 'proposed, M5 (Phase 150 queue)' (REFERENCE_canonical-pipeline-behavior.md:495). The backend already emits every S1 run except completed, idle, cancelled and failed, and adds scheduler-only entries deduplicated per project (src/prep/api/routers/queue.py:49, 228-307; CONFIRMED). The pill count and drawer list must therefore render the queue unfiltered. The I4 harness check does not exist yet. | Phase145 ROADMAP_state-ownership_2026-10-06.md §4 M5 (invariant I4) | The rebuilt queue surface must show every group whose S1 phase is queued, not only what the scheduler reports. |
| DEFERRED, together with M4/S0 | Phase145 ROADMAP §4 M5 (control bar) | The global control bar reads S0. |
| LIVE. 02_REVIEW §3.1 extends it to one pipelineHeadline() shared by the situation cell, pill, row dot and Compact. | Phase145 ROADMAP §4 M5 + D1b_PLAN T8 amendment | Compact's running/fresh vocabulary uses the resolver's states; resolveRow is the only path to a row state; the strip derives from groupRunViewsFrom. |
| LIVE. 'Stories first' was restored on 2026-11-17 (README). | README decision log 2026-09-08 (S0 of the reorientation, S8) | Phase 150 owns the chrome: one header, one sidebar, one Compact. Storybook is the spec home for BannerStack, GlobalControlBar, rail and drawer. |
| LIVE. Neither 02_SPEC_chrome-layer.md nor 04_SPEC_compact.md exists yet (CONFIRMED from the directory listing). | TODO.md 'Decided 2026-11-17' steps 1-2 | S4 Compact is written first as the truth contract. S2 must then also cover a daemon-down headline, a badge-tray admission rule, a calm-state drawer entry, and toast placement relative to the 380px drawer. |
| LIVE (the onboarding step). It touches the chrome through the first-run card's placement and the EmptyState header. | 02_REVIEW_2026-11-17 §3.5 | Move McpSnippetCard into Settings › Connect and onto a first-run card. Mount GitignoreHygieneModal at App root. Redesign the no-project empty state. |
| No decision since 2026-09-08 and no code (grep for run-report found nothing). Treat as DEFERRED or unknown. | 01_REORIENTATION_2026-09-08 §2.1 (archeology claimant) | The archeology S5 run-report row is a chrome claimant. |

### Decisions the S2 spec must make

- Header extent and anatomy: decide whether the header spans only the content column (D1b §1.2 diagram) or the full width. It must align with the sidebar's h-16 brand row (Sidebar.tsx:91-112). Decide what sits left and what sits right, the header height that feeds --chrome-h, and what the header shows in the no-project branch (D1b_PLAN T7 shows only Settings there).
- Badge-tray admission rule: decide which of ArcheologyFreezeBadge (whose long label 'Archeology Snapshot: Complete (Frozen)' is a problem at T1), the branch chip (pulsing 'Restored') and TeamSyncIndicator get in, the maximum count, overflow behavior, compression at T1 and below, and keyboard reachability (TeamSyncIndicator is hover-only today).
- BannerStack: define the priority across all four banners (daemon-lost, project-limit, stale-daemon, update). Decide whether stale-daemon is developer-only, since it shows to all users and is live now. Define dismissal persistence, ARIA roles (none today), and the maximum visible count. AppShell's h-screen root (AppShell.tsx:44) must become a flex child, and --chrome-h must include banner height so D1b's band clamp (D1b_PLAN T9) does not overflow.
- Daemon-down as one state: today there are two designs, the pre-connect full-screen StartupScreen and the post-connect red banner after about 15s. Decide how the rail and situation cell read during an outage (02_REVIEW §4: no daemon-down branch), and how the Settings overlay (z-110) affects the banner's visibility.
- Activity pill semantics: D1b §4.3 sets badge = live alert triggers, while R6 counts queue items. Reconcile the two numbers. Decide whether the pill is cross-project and the situation cell per-project, and its calm/active/queued/paused/failed copy. It must count S1-queued groups (I4) and come from one pipelineHeadline() shared with the cell and row dot (02_REVIEW §3.1). Replace R6's '⚡' glyph and the queue's emoji node glyphs (SidebarPipelineQueue.tsx:340-349) under the no-emoji rule.
- Drawer root and the queue: decide whether SidebarPipelineQueue (including the node AIMD meters) moves into the drawer root, which reopens the D1a 'queue is not moving' ruling with S3. Decide whether cross-project Pause, Cancel and Priority gain the confirmations R6 §3.3 asked for, and what the calm-state drawer entry shows.
- Coexistence of the left ops panel (352px, z-45) and the right drawer (380px): in a 920px content column (Tauri 1200 − 280 sidebar) about 188px remains (INFERRED). Choose mutual exclusion, push, or overlay. Settle Esc order between them, and between the ops panel and the focus-layer machine, given the panel is role=complementary.
- Escape and modal semantics across chrome: AddProjectModal has no role=dialog or Esc; BugReportModal's Esc does not stop propagation; Settings and details use window listeners. A single rule is needed. The uncommitted DEC-8 RebuildRollbackConfirmation's inline role="dialog" disables the dialog-query approach (that depends on uncommitted code).
- Toast system: merge the App Toast, the ToastProvider and the dead ErrorToast, and replace native alert/confirm (Tauri has no dialog allowlist). Placement must avoid the 380px drawer (bottom-right toasts sit inside it, and bottom-center overlaps below about 1272px) and must not sit beneath the Settings overlay (z-100 < z-110). Also needed: light-mode colors (hex-dark today), a queue instead of a single slot, a live-region policy that does not double-announce with the rail's aria-live, and an answer to R3 G3's action-feedback finding.
- z-index ladder: adopt or rewrite the unused --z-* token scale (tokens/index.css:150-157) and retire the ad-hoc 9999s. Fix tooltips (z-50) rendering beneath Settings (z-110) and the modals. Require every fixed-position chrome popover and backdrop to portal: the ArcheologyFreezeBadge popover and backdrop and the PanelPicker are non-portaled today. This matters because T9's content-region container and T7's StatRail container re-anchor and z-cap non-portaled fixed descendants.
- Details overlay to focus-mode transition: D1b_PLAN T10 relocates the full-screen details overlay to App root until T11. In that window it covers the header and rail, against D-g. Either S2 or the plan refresh must close that window.
- Sync Now has no home: deleting SyncStatusCard (T10) removes the only Sync Now control. TeamSyncIndicator needs a click popover (handoff §4.2) or an explicit decision to drop the action.
- AI Gateway details target dies: SidebarAIGateway (expanded and collapsed) and Settings' onOpenAiGateway all call openDetails('llm-status') (App.tsx:222-229, :1307, :1321), which D1b §6 kills. A new home is needed: the drawer, Settings › Diagnostics, or R6's 'header health indicator'. The Phase 148 resource toggles may land in the same place.
- Bug report entry: its only launcher is the LogConsole toolbar (LogConsole.tsx:145-153). Once log-console becomes drawer content, decide whether Bug Report is a drawer action or a header or help-menu item.
- Settings entry: confirm the header button placement (T6). The ⌘, shortcut stays (App.tsx:269-286); check it against the new Cmd+1-9 and F6 map and the skip-link strip. Decide whether the skip-link strip and F6 cycle include the chrome landmarks (header, rail, drawer, sidebar).
- Global control-bar slot: decide whether to reserve header space for S0 status and Pause All, or design the header to accept them later. The v2 contract (GET /system/global/state, SSE generation) is the binding interface once v3 lands.
- Compact interplay: Tauri opens at 1200×800 with no minWidth or minHeight (tauri.conf.json:71-79), which lands at T1. S4 decides the information set; S2 must define how the header, banners, pill and rail compress there, and whether Compact has the drawer and ops panel at all.
- Content truth in banners: the project-limit copy ('updates and syncing are paused', 'Upgrade to Pro') needs checking against the auto-run single-authority contract and the OSS licensing state (INFERRED). The UpdateBanner 'What's new' URL points at the SourcePrep-MCP repo while the updater uses SourcePrep (CONFIRMED mismatch). In Tauri, its <a target=_blank> does not use the allowlisted shell.open.
- Data path for pill and drawer: SidebarPipelineQueue uses raw fetch to /system/pipeline-queue, bypassing the api client (and, INFERRED, the Tauri apiKey). Its 10s poll is not gated on visibility the way the rail's will be. The new chrome should read through PrepApiClient and the same SSE queueVersion.
- Background image layer (z-[-1]) is probably invisible under AppShell's opaque background (INFERRED). Decide whether it survives the paned grammar.
- Reduced motion and contrast in chrome: the animate-pulse elements (AI Gateway 'N active', the collapsed-rail dots, the branch 'Restored' dot) have no reduced-motion handling, and 10px chrome text (queue rows, gateway model lines) has no 4.5:1 commitment (02_REVIEW §3.6).

---

## E5 — Incumbent visual world (for new-work's visual-authority step)

### character

As built, the dashboard is a slate-blue developer console that runs light by default. Its body text is monospace (JetBrains Mono, or the system monospace when webfonts are blocked) and its headings are IBM Plex Sans. Its default size is 12px, with a heavy secondary layer of 10px uppercase, tracked labels and metadata. Surfaces are flat white or slate panels separated by 1px hairlines, with small radii (4-8px), faint shadows, and a single blue primary. Status is shown with translucent tinted chips, pills and round icon bubbles in a raw Tailwind palette: amber for stale, blue, sky or cyan for running, emerald for fresh, purple for queued and red for errors. Motion is limited to spinners and pulses. Under that consistent default sit a well-built semantic token layer and 11 alternate themes, alongside dark-tuned status tones, hex-coloured islands and a dashboard build that does not generate every class the component library assumes.

### tokens

Two-layer CSS-variable system in packages/ui/src/tokens/index.css, consumed through Tailwind. CONFIRMED.

1) Raw scales on :root
- Type sizes --text-xs..5xl (:42-52), leading (:55-60), weights (:63-66).
- Spacing --space-0..24 on a 4px base (:73-96).
- Radius --radius-none..full, with sm 4 / md 6 / lg 8 / xl 12px (:102-111).
- Shadows --shadow-sm..2xl/inner/none (:117-125).
- Motion --duration-instant/fast 150/normal 200/slow 300/slower 500 and --ease-default/in/out/in-out/bounce (:131-143).
- Z scale --z-base..tooltip, 0-110 (:149-158).

2) Semantic colours (:168-222, with a .dark / [data-theme="dark"] block at :228-285)
- Values are bare HSL triplets, so they are consumed as hsl(var(--x)) or hsl(var(--x) / a).
- Names: background, foreground, surface, surface-raised, border, border-subtle, text, text-muted, text-subtle, muted, muted-foreground, primary, primary-hover, primary-muted.
- Status: success "(Fresh)", warning "(Stale)", error, info "(Building)", each with a -muted at 15% alpha (:204-218).
- Aliases built from those: primary-foreground, secondary, accent, destructive, input (= var(--background), var(--surface-raised), var(--text), var(--error), var(--border)) (:195-202).
- Focus: ring (:221). A global rule sets every border colour to hsl(var(--border)) (:291-295).

The file still calls itself "placeholder values" to update "after selecting a visual direction" (:10-13, :164-165). CONFIRMED.

Tailwind mapping
- packages/ui/tailwind.config.js:101-155 maps every semantic colour, adds font families sans/mono/heading (:157-161), radius sm/DEFAULT/md/lg/xl to the tokens (:168-177), shadow sm/md/lg/xl (:178-189), duration fast/normal/slow (:190-194), Tremor aliases (:71-100) and an 'indeterminate' keyframe (:195-203).
- The dashboard's own config (src/prep/dashboard/tailwind.config.js:79-160) is a reduced copy. It has no secondary, accent or input colours, no primary.foreground, no 'heading' font family and no keyframes. CONFIRMED.
- Effect: the CSS the dashboard dev server serves (GET :5274/src/index.css) has no .font-heading, .bg-secondary, .bg-accent, .border-input or .animate-indeterminate rules. CONFIRMED.
- Radius 2xl/3xl and shadow DEFAULT/2xl are not mapped, so rounded-2xl, shadow and shadow-2xl use Tailwind's own values, not the tokens. INFERRED from config.

### themes

Mechanism (CONFIRMED)
- Each theme is a [data-prep-theme='x'] rule plus a .dark[data-prep-theme='x'] rule, in packages/ui/src/styles/themes/direction-*.css.
- themes/index.css:15-25 imports 11 of them: a, b, d, f, g, h, j, k, l, m, n. Its header says c, e and i were "Removed (styles only, Heroes kept)" (:7-8).
- Settings › Appearance (src/prep/dashboard/src/components/settings/v2/pages/Appearance.tsx:11-27) offers 15 options:
  - Default
  - A Slate Developer
  - B Deep Focus
  - C Signal Green
  - D Warm Craft
  - E Neo-Brutalist
  - F Swiss Minimal
  - G Glass-Morphic
  - H Retro-Futurism
  - M Retro Aurora
  - N Retro Mirage
  - I Studio Collage
  - J Yale Grid
  - K Inclusive Focus
  - L Enterprise Console
- Choosing C, E or I sets an attribute that no loaded CSS matches, so the page falls back to the root token values. INFERRED.
- D1b_SPEC:96 and :612 say "14 themes". In practice 11 are loaded, and Default equals A.

How a theme is applied (CONFIRMED)
- App.tsx:646-655 toggles the .dark class on <html> and sets data-prep-theme to the chosen letter, mapping 'none' to 'a' (:650).
- It persists localStorage keys prep_ui_mode and prep_ui_theme, and saves ui_preferences to the daemon global config with a 500ms debounce (:657-667). That config is read back at startup (:843-847).
- Defaults are mode 'light' (:152-154) and theme 'none' (= A) (:155-157).
- Storybook defaults to dark mode with theme a (.storybook/preview.tsx:184, :202). Its toolbar lists the same 14 letters plus "Default (Tokens only)".

What themes override, besides colour (CONFIRMED)
- Radius in c, d, e, f, g, h, i, j, k, l, m, n. f and j set 0px; g sets 12-48px; k sets 8-32px.
- Shadows: hard offsets in e and i, none in f, glows in h, m and n.
- Fonts (see the fonts field).
- Tremor card styling (.tremor-Card-root) in f, g, h, j, k, l, m, n.
- H, M and N are dark even in their "light" variant.
- Variables no component reads: --grid-color (j), --spacing-unit (l). Theme k's --focus-ring-* are used only by its own focus rule.

### fonts

What is declared (CONFIRMED)
- Root tokens (tokens/index.css:24-28):
  - --font-sans = 'JetBrains Mono', ui-monospace, 'Cascadia Code', 'Fira Code', Consolas, monospace. The body font is monospace.
  - --font-mono = the same stack.
  - --font-heading = 'IBM Plex Sans', system-ui...
- The comment at :19-20 still says "Default: Inter + JetBrains Mono" and is out of date.
- body uses var(--font-sans) at line-height var(--leading-normal) (:297-302).
- h1, h2, h4, h5 and h6 use --font-heading (:30-32). h3 is pinned to mono (:34-36). Non-test source has 81 <h3> against 13 <h1>, 13 <h2> and 26 <h4>, so most section titles render in mono.
- code, kbd, pre and samp use mono (:305-310).
- Button carries a 'font-heading' class (primitives/Button.tsx:8). The dashboard's Tailwind config has no heading family and the served CSS has no .font-heading rule. So buttons render in IBM Plex Sans in Storybook but inherit JetBrains Mono in the app. CONFIRMED class absent; rendering INFERRED.

Per-theme fonts (CONFIRMED)

| Theme | Sans | Mono |
|---|---|---|
| a, m | inherit JetBrains Mono | inherit JetBrains Mono |
| b | IBM Plex Sans | IBM Plex Mono |
| d | DM Sans | DM Mono |
| f | Inter | JetBrains Mono |
| g | Quicksand | Fira Code (not imported) |
| h, n | Share Tech Mono | Share Tech Mono |
| j | Public Sans | JetBrains Mono |
| k | Atkinson Hyperlegible | JetBrains Mono |
| l | IBM Plex Sans | IBM Plex Mono |

Loading
- All fonts come from Google Fonts @import URLs: tokens/index.css:22 (11 families including Orbitron, Playfair Display and Space Mono), styles/index.css:1, direction-b.css:1 and direction-d.css:1. The repo has no @font-face rule and no bundled font files. CONFIRMED.
- The Tauri CSP (src-tauri/tauri.conf.json:61) is default-src 'self' with style-src 'self' 'unsafe-inline' and allows no fonts.googleapis.com or fonts.gstatic.com origin. INFERRED: the desktop build blocks the webfonts and falls back to ui-monospace (SF Mono on macOS) for body text and system-ui for headings.

### typeScaleInUse

Method: occurrence counts in non-test, non-story .tsx under packages/ui/src/components (198 files) and src/prep/dashboard/src (24 files), 222 files in all. Counts are identical at HEAD for the dirty files (GraphEnrichmentPipeline, EndpointManager, PlanDropdown), so nothing here depends on uncommitted code. CONFIRMED.

Counts (with the number of files in brackets)
- text-[8px]: 1 (SidebarAIGateway.tsx:185)
- text-[9px]: 27 (13 files)
- text-[10px]: 338 (72 files). It is 344 if the 6 in-directory stories are counted, which matches 02_REVIEW:69-70.
- text-[11px]: 71 (38)
- text-[13px]: 3
- text-xs (12px): 721 (156)
- text-sm (14px): 331 (136)
- text-base: 15
- text-lg: 46
- text-xl: 15
- text-2xl: 23
- text-3xl: 5
- text-4xl: 6
- No text-tremor-* size classes.
- The web-only folders (marketing, site, docs, console) account for 13 of the [10px], 2 of the [9px] and 8 of the [11px].

Inline font sizes outside Tailwind: fontSize appears in 4 files (ConceptsDetail 30, ConceptsPanel 23, RoadmapTimeline 6, CodeViewer 1). Values include 10px ×17, 11px ×10, 12px ×10, 13px ×12, and a few 9, 8 and 7.

Heaviest [10px] files: EnterpriseAdminPanel 27, AIModelsSettings 17, RoadmapPanel 17, OpportunitiesPanel 17, GoalpostsPanel 15, AdvisorPanel 14, GraphEnrichmentPipeline 13, DiagramSidebar 13.
Heaviest [9px] files: EndpointManager 8, OpportunitiesPanel 5, GraphEnrichmentPipeline 3.

The working scale as built
- 12px (text-xs) is the default UI size.
- 10px is the secondary size: metadata, progress percentages, band labels.
- 14px is body and labels.
- 18px and up appear only on headings and empty states.

Recurring idiom: an "eyebrow" band label, text-[10px] font-semibold text-text-muted uppercase tracking-wider (GraphEnrichmentPipeline.tsx:2128, :2227, :2300). 72 sub-11px uppercase strings and 38 text-xs uppercase strings exist.

Weights: font-medium 423, font-semibold 203, font-bold 95. Also uppercase 126, tracking-wide 111, tracking-wider 55, tabular-nums 42, font-mono 184 (redundant, since the body is already mono).

None of the --text-* token variables is referenced anywhere (0 var() uses).

### spacingAndDensity

Tailwind's default 4px scale everywhere. The --space-* tokens are never referenced (0 var() uses). CONFIRMED.

Most-used values (CONFIRMED)
- gap: gap-2 435, gap-1.5 158, gap-1 136, gap-3 107, gap-4 69.
- padding: px-3 182, px-2 149, py-2 148, py-0.5 135, py-1.5 119, px-4 109, p-4 90, p-3 88, py-1 90, px-1.5 70.
- space-y: space-y-2 64, space-y-3 51, space-y-1 43.

Representative rhythms (CONFIRMED)
- Panel chrome header: px-3 py-2 min-h-[40px] (layout/PanelChrome.tsx:50). Panel body: bg-surface, padding left to each panel.
- Pipeline stage row (GraphEnrichmentPipeline.tsx:850-862):
  - The row is dense: py-0.5 px-1 gap-3.
  - It has a 32px round icon bubble with a 1px vertical connector line (:853).
  - The label is text-xs semibold (:868); detail lines are text-[10px] and [9px] (:970-1013).
- IndexStatusCard: rows of gap-2 with a mt-2 controls row and my-2.5 dividers (:139-217), and a 2×2 stat grid of gap-y-3 gap-x-6 text-sm (:221).
- Project row indicators: a fixed 6-column grid of 14px cells with gap-1, or 3 columns when collapsed (ProjectRowIndicators.tsx:110-116, :65). Dots are 10px (StatusBadge.tsx:72-73).
- Settings:
  - SettingRow is generous: py-4 gap-6 with a fixed 260px control column (settings/SettingRow.tsx:37, :54).
  - Section is px-6 rounded-lg border-border-subtle bg-surface-raised/30 (settings/Section.tsx:18).

Overall density (INFERRED): a dense, IDE-like dashboard (small type and 2-6px gaps) beside airy settings pages.

Icons: lucide-react in 144 of 222 files. Common sizes are w-3.5 h-3.5 (201), w-4 h-4 (149) and w-3 h-3 (143). CONFIRMED.

Layout is width-driven. Only 2 responsive md: prefixes appear across trace, dashboard, navigation and layout. CONFIRMED.

### radiusShadowBorders

Radius usage (CONFIRMED)
- rounded (the default, var(--radius-md) = 6px) 285
- rounded-full 187: pills, dots, stage bubbles, the pill Button variant
- rounded-md 160
- rounded-lg 143 (8px): the panel shell in PanelChrome.tsx:40 and settings Sections
- rounded-xl 23
- rounded-sm 12
- rounded-none 10
- rounded-2xl 7 and rounded-3xl 2, which are not token-mapped
- 5 arbitrary 1-3px radii, used as glyph shapes in the StatusBadge dot (StatusBadge.tsx:99-117)

Shadow usage (CONFIRMED)
- shadow-sm 53: panels (PanelChrome.tsx:40 'bg-surface border border-border shadow-sm rounded-lg') and cards (IndexStatusCard.tsx:137)
- shadow-lg 42: toasts, banners, popovers
- shadow (not tokenized) 23
- shadow-md 12
- shadow-xl 11
- shadow-2xl 10, not tokenized (ConfirmDialog.tsx:84)
- shadow-none 11
- shadow-primary 7, a coloured glow
- Dark mode raises shadow opacity (tokens:281-284).

Borders (CONFIRMED)
- A 1px hairline is the main divider: border 642 and border-border 550, compared with border-border-subtle 28. Directional borders: border-b 118, border-t 69, border-r 21.
- Status surfaces follow one recipe: a 10% tinted background, a /30 or /40 tinted border and a coloured label. Examples: GraphEnrichmentPipeline.tsx:709-722, StatusBadge.tsx:26-59, Button pill tones (Button.tsx:39-41) and the IndexStatusCard rebuild pill (:171-180).

Computed contrast, theme A light (CONFIRMED by calculation from the token values)
- --border against --surface: 1.33:1.
- --border-subtle against --surface: 1.18:1; against --background: 1.12:1.
- These matter for D1b's rule contrast floor (D1b_SPEC:97-100).

Focus (CONFIRMED)
- The global :focus-visible draws a 2px outline in --ring with offset 2 (tokens:313-316).
- Button and Select swap that for ring-2 ring-primary ring-offset-2 (Button.tsx:8, Select.tsx:7).
- Theme k forces a 3px black or white outline with !important (direction-k.css:51-55).

### statusColorsAndSemantics

Tokens exist, but most status rendering bypasses them.

Defined tokens (tokens/index.css:204-218): success = Fresh (green 142°), warning = Stale (amber 38°), error (red 0°), info = Building (sky 199°), each with a -muted at 15% alpha. Both Tailwind configs map them. CONFIRMED.

Usage (CONFIRMED)
- Semantic utilities: success 208, warning 155, error 179, info 49, primary 631.
- Raw Tailwind palette colours: 958 occurrences in 75 files: amber 261, red 151, blue 129, zinc 121, emerald 82, purple 40, green 31, slate 27, violet 26.

Status vocabularies in use (CONFIRMED)

(1) StatusBadge pill (status/StatusBadge.tsx:26-59; StatusState has 8 values)
- fresh: emerald
- stale: amber
- building: sky, with animate-pulse
- paused: amber, the same as stale
- error: red
- pending, cancelled (line-through) and disabled (opacity-60): neutral surface-raised
- The comment at :17-25 records that this deliberately uses palette -300 shades rather than tokens, which gives up theme remapping.

(2) StatusBadge dot (:106-118)
- Solid fills chosen by measurement, plus a glyph axis:
  - disc: fresh emerald-600, paused violet-500, disabled zinc-500
  - square: stale amber-600, building cyan-600 with motion-safe spin, cancelled fuchsia-600
  - diamond: pending slate-500, error red-600
- Contrast is asserted by scripts/check-dot-contrast.mjs (:82-89).

(3) Pipeline stage STATE_STYLES (GraphEnrichmentPipeline.tsx:709-722, 12 states)
- disabled, not_built, idle: neutral
- waiting: amber
- queued: purple, with a pulsing clock
- running and rebuilding: blue, with a spinner
- rerunning: purple
- stale: amber
- complete: the success token
- warning: orange
- error: red
- paused: forced to amber (:858)
- Last-run age shows red-400/70 when old and amber-400/70 when aging (:1003-1008).

(4) IndexStatusCard (:171-180)
- Initialize: primary. Stale rebuild: raw amber-500. Fresh: the success token.
- The categorical chunk colours (Code blue, Docs success-green, Graph purple, :223-283) reuse status hues.

(5) Concepts: 11 category colours as hex (ConceptsPanel.tsx:85-95).

(6) Toasts: two separate systems, both dark-only (primitives/Toast.tsx:122-125; dashboard components/Toast.tsx:28-56 with bg-[#2a1215] and similar).

What each meaning looks like as built (INFERRED from the above)
- Stale is consistently amber.
- Running or building has four hues: sky in the badge, blue in stage rows, cyan in the dot, and sky for the info token.
- Fresh or complete is emerald in the badge, token green in stage rows and emerald-600 in the dot.
- Paused is amber in pills and stage rows but violet in the dot.

Light-mode contrast, computed on white with a 10% tint (CONFIRMED by calculation)
- Badge text: emerald-300 1.39:1, amber-300 1.34:1, sky-300 1.51:1, red-300 1.67:1. On the dark surface the same tones reach 7.2-8.7:1.
- Stage-row -400 tones: about 1.5-2.4:1.
- Theme A-light tokens used as text: success 2.30, warning 2.14, info 2.85, error 3.78 (StatusBadge.tsx:85-86 states the same).
- These tones were tuned for dark mode, but light is the app default (App.tsx:153).

### motion

Tokens (CONFIRMED)
- Duration and easing tokens exist (tokens:131-143).
- Only duration fast/normal/slow is mapped into Tailwind (ui tailwind.config.js:190-194; dashboard :157-161), and those utilities have 0 uses.
- --ease-* is never referenced.
- Components use raw values instead: duration-500 14, duration-150 12, duration-200 10, duration-300 7, ease-in-out 8, ease-out 4.

Transitions (CONFIRMED): transition-colors 206, transition-all 69, transition-opacity 19, transition-transform 10.

Keyframes and animations
- Tailwind defaults (CONFIRMED): animate-spin 72, animate-pulse 39, animate-ping 2, animate-bounce 1. The served dashboard CSS contains only the spin, pulse, ping and bounce keyframes.
- The packages/ui 'indeterminate' keyframe (tailwind.config.js:195-203) is absent from the dashboard config and from its served CSS. CONFIRMED.
- prep-drawer-slide-in (styles/index.css:154-160) is not loaded by the dashboard. CONFIRMED.
- StartupScreen.tsx:87-106 defines inline <style> keyframes: loading-slide, loading-float, loading-glow, loading-pulse-fast.
- tailwindcss-animate is not installed (styles/index.css:152-153; packages/ui/package.json). The 15 'animate-in' uses and their fade-in, zoom-in-95 and slide-in-from-* classes generate nothing. Examples: ConfirmDialog.tsx:84, GraphEnrichmentPipeline.tsx:2078. CONFIRMED absent from served CSS.

Reduced motion
- One global kill switch (tokens/index.css:318-327) sets every animation and transition to 0.01ms with an iteration count of 1. CONFIRMED.
- INFERRED: that iteration count freezes the infinite spinners and pulses on their first frame rather than offering a static alternative.
- Only one component opts in explicitly: the StatusBadge dot's building state uses motion-safe:animate-spin (StatusBadge.tsx:113). The badge's building state still uses a plain animate-pulse (:37). CONFIRMED.
- Motion is used to signal state, not for choreography: spinners mean running, pulse means queued or building. INFERRED.

### primitives

packages/ui/src/components/primitives/index.ts exports the following. CONFIRMED.

- Button (Button.tsx), built with cva:
  - Variants and use counts in non-test source: default 24, destructive 4, outline 59, secondary 9, ghost 66, link 1, pill 11.
  - Sizes: default h-10 px-4, sm h-9 px-3, lg h-11 px-8, icon h-10 w-10, icon-sm h-7 w-7. A pill at the default size is h-7 px-3 text-xs.
  - Tones (pill only): default, success (token), warning (raw amber-400).
  - Props: loading (shows a Loader2 spinner), icon, asChild (Radix Slot).
  - The base class includes text-sm font-medium font-heading rounded-md.
  - Dashboard caveat: the outline, secondary and ghost variants rely on bg-secondary, bg-accent, hover:bg-accent and border-input, which the dashboard's Tailwind build does not generate. CONFIRMED classes absent; visual effect INFERRED.
- Select: native element; variants default and ghost; sizes default h-10, sm h-9 text-xs, lg h-11.
- SearchableSelect, Toggle (bg-primary when on, bg-muted when off), Checkbox, NumberField, StepperNumberInput, PathInput.
- InfoTooltip, SlidingSwitch2 and SlidingSwitch3 (active segment bg-primary/20), ConfirmDialog.
- SettingsSection, SettingsRow, TagListEditor.
- BudgetPill (ok / warning / danger; the only primitive using dark: variants, :43), BudgetPreview, PanelLoading.
- Toast with ToastProvider (variants error, warn, info).

Related building blocks outside primitives (CONFIRMED)
- settings/Section and settings/SettingRow, which duplicate SettingsSection and SettingsRow and are the pair used by the v2 Settings pages (Appearance.tsx:1).
- patterns/EmptyState, LoadingState, ErrorState.
- layout/PanelChrome (the panel shell), DashboardGrid (react-grid-layout).
- status/StatusBadge (badge and dot variants, plus the STATUS_DOT_BASE export), StatusCard, BuildProgress, ProgressIndicator.
- trace/StageProgressBar.

There is no first-party Badge, Card or Tabs primitive. Tremor fills those gaps in 23 files: Badge 12, Flex 12, Card 11, Text 10, Title 7, TextInput 3. Radix use is limited to @radix-ui/react-slot. CONFIRMED.

### darkLight

Mechanism (CONFIRMED)
- Both Tailwind configs use darkMode 'class'.
- Token swap happens under .dark or [data-theme="dark"] (tokens:228). The dashboard sets only the class (App.tsx:648-649). Storybook sets both (preview.tsx decorator).
- Each theme has its own .dark[data-prep-theme] block.
- Dark styling comes almost entirely from swapping tokens: only 25 dark: utility variants exist, across 11 files.
- The default is light (App.tsx:153). The app does not follow prefers-color-scheme; the only matchMedia call is in the marketing SiteHeader.tsx:84.
- Storybook defaults to dark (preview.tsx:184).

Theme A dark, computed against --surface (CONFIRMED by calculation)
- text 14.2:1, text-muted 5.8, text-subtle 5.5, primary 4.1, success 7.9, warning 7.6, error 3.9, info 6.2, border 1.46.

Theme A light (CONFIRMED by calculation)
- text 17.9, text-muted 5.07, text-subtle 5.03.
- direction-a.css:9-10 sets both muted and subtle to 45% lightness, so the muted/subtle two-step hierarchy almost disappears in the default theme. The root tokens kept them at 47% and 63%.

Parts that ignore mode or are tuned only for dark (CONFIRMED in source; light-mode result INFERRED)
- StatusBadge pill -300 tones
- Stage-row -400 tones
- Both toast systems
- ConceptsPanel and ConceptsDetail: 108 inline style={{}} blocks with hex colours such as #e2e8f0 and #94a3b8, and only 6 classNames
- The dashboard Toast's bg-[#hex] backgrounds

Cascade note (INFERRED): theme rules load after the root tokens with equal specificity. A variable a theme sets in its light block but not in its dark block therefore keeps the light value in dark mode. Examples: --border-subtle stays at 95% lightness in F-dark and 92% in J-dark and L-dark.

### Debts

- Sub-11px text: 338 text-[10px] (72 files), 27 text-[9px] (13 files), 1 text-[8px] (SidebarAIGateway.tsx:185) and 71 text-[11px], plus inline fontSize values of 10px, 9px, 8px and 7px in the Concepts and RoadmapTimeline components. 02_REVIEW:69-70 also measures 275 rendered 10px leaf nodes. CONFIRMED.
- Hard-coded hex: 214 occurrences in 16 files. The largest are ConceptsDetail (51), ConceptsPanel (46) and the console demos. ConceptsPanel.tsx:299 sets color '#94a3b8', which computes to 2.56:1 on white. The dashboard Toast.tsx:29-56 uses bg-[#2a1215] and similar. CONFIRMED.
- Raw Tailwind palette colours appear 958 times in 75 files, against 591 semantic success, warning, error and info utilities. Status hues are therefore not themable. StatusBadge.tsx:17-25 states this trade-off. CONFIRMED.
- Light-mode contrast (light is the app default): StatusBadge pill text at 1.3-1.7:1, stage-row -400 tones at about 1.5-2.4:1, and the success, warning and info tokens as text at 2.30, 2.14 and 2.85:1 in theme A light. Computed from source values. CONFIRMED.
- Theme A light gives --text-muted and --text-subtle the same 45% lightness (direction-a.css:9-10), so the muted/subtle hierarchy collapses in the default theme. CONFIRMED.
- Tailwind config drift: the dashboard config has no heading font, no secondary, accent or input colours, no primary.foreground and no indeterminate keyframe. The CSS it serves therefore has no .font-heading, .bg-secondary, .bg-accent, .border-input or .animate-indeterminate rules (CONFIRMED via GET :5274/src/index.css). Button's font-heading class and the outline, secondary and ghost hover backgrounds have no effect in the app but work in Storybook (effect INFERRED).
- The dashboard never loads packages/ui/src/styles/index.css; its own index.css:1-3 imports only the tokens, themes and keyboard-css. The custom-scrollbar class (24 uses), hide-scrollbar, the react-resizable handle styles, prep-drawer-slide-in and the number-spinner reset are therefore Storybook-only. CONFIRMED absent from served CSS.
- Variables that do not exist: styles/index.css:99-108, :145 and :149 use var(--color-text-muted) and var(--color-border), and archeology/TransitionEdge.tsx:33 uses var(--color-primary) and var(--color-border). The tokens are named --text-muted, --border and --primary and hold bare HSL triplets. ProjectRowIndicators.tsx:163 notes that --color-primary does not exist. CONFIRMED.
- tailwindcss-animate is not installed, so the 15 animate-in, fade-in, zoom-in-95 and slide-in-from-* uses generate nothing (styles/index.css:152-153, ConfirmDialog.tsx:84, GraphEnrichmentPipeline.tsx:2078). CONFIRMED.
- The theme picker offers C, E and I, whose CSS is not imported (themes/index.css:7-8 and 15-25, against Appearance.tsx:15, :18 and :23). They fall back to the root tokens. D1b_SPEC:96 and :612 say '14 themes' but 11 are loaded, and Default maps to A (App.tsx:650). CONFIRMED.
- Invalid declarations in theme CSS: border '2px solid var(--border)' (direction-k.css:59), border-top '2px solid var(--primary)' (direction-l.css:50), and hsla(var(--primary), 0.3) (direction-h.css:47, direction-m.css:39). Each variable holds a bare HSL triplet, so the browser drops the declaration. INFERRED.
- Theme dark blocks omit variables set in their light blocks, so light values carry into dark mode. For example, --border-subtle stays at 95% lightness in F-dark. INFERRED from the cascade.
- Unused tokens: --space-*, --z-*, the --text-* sizes, the font-weight variables, --ease-*, --duration-* (mapped in Tailwind but used 0 times), --radius-2xl/3xl/full, --shadow-2xl/inner, plus the theme-only --grid-color and --spacing-unit. Components hard-code z-[9999] (7), z-[90], z-[100] and z-[110]. CONFIRMED.
- Fonts: 11+ Google Fonts families load for every user regardless of theme (tokens:22). The repo has no local @font-face. The Tauri CSP allows only 'self' for styles and fonts (tauri.conf.json:61), so the desktop app likely falls back to ui-monospace and system-ui (INFERRED). Theme g names Fira Code, which is never imported. The comment at tokens:19-20 is out of date. CONFIRMED.
- Reduced motion is a single global kill switch (tokens:318-327) that sets the iteration count to 1, which freezes spinners (INFERRED). Only the StatusBadge dot opts into motion-safe, and the badge's building state pulses regardless (StatusBadge.tsx:37). CONFIRMED.
- Duplicate primitives: SettingsSection and SettingsRow (primitives) alongside settings/Section and SettingRow, and two toast systems (primitives/Toast.tsx and the dashboard's components/Toast.tsx), both dark-only. CONFIRMED.
- App.tsx:1162 draws white text on bg-amber-500/90, which computes to about 2.15:1. It is the over-project-limit banner; 02_REVIEW:73 calls it the stale-daemon banner. CONFIRMED.
- Storybook defaults to dark mode (preview.tsx:184) while the app defaults to light (App.tsx:153). Stories viewed at their defaults therefore hide light-mode contrast failures. INFERRED.
