# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

The dashboard is a React/Vite web app (`src/prep/dashboard`, components in `packages/ui`). It runs in a browser tab (`prep ui`) and inside a Tauri v1 desktop wrapper that bundles the daemon. A native wrapper around a web app is still the web platform.

## Users

The primary user is **an individual developer who works alongside AI coding agents** (Claude Code, Cursor, Windsurf, Codex, Copilot and other MCP clients) on their own machine. They run SourcePrep so their agent starts from a structural map of the codebase instead of grep. The dashboard is where that person, as a human, supervises the result.

Work is organised by situation, not persona:

- **First run** — nothing is indexed yet; they need a built index and a connected IDE.
- **Steady state** — the agent is working and they are mostly not looking; they need ambient confidence that the index is fresh, the pipeline is running or idle as expected, the agent is connected and getting good context, and nothing needs attention.
- **Active build** — they watch pipeline progress, cost and LLM capacity.
- **Incident** — something stalled or failed; they need state and logs immediately.
- **Explore** (weekly) — search, blast radius, audit, design rationale.

The product is in closed beta. The only observed users are the founder dogfooding it and the agents themselves. Teams and Enterprise buyers (team leads, admins) appear on the pricing page as "coming soon" and are not designed for yet.

## Product Purpose

SourcePrep is the prep step before any AI call. It builds a persistent, local index of a codebase — a structural graph of imports, call chains and symbols, semantic embeddings, and optional LLM enrichment — and serves bounded, source-cited context to AI coding agents over MCP, so the agent starts from the whole picture instead of keyword guesses.

The dashboard exists so the human can **trust what the agent is getting**: whether the index is fresh, whether the pipeline is running, whether the agent is connected and getting good context, and whether anything needs attention — and so they can explore what SourcePrep knows (search, impact, atlas, audit, concepts). It is a set of answers to known questions, not a canvas of panels.

## Positioning

SourcePrep adds to the agent tools a developer already uses; it does not replace them. One MCP server serves every client.

- Against cloud codebase indexers, it is **local-first**: code and indexes stay on the machine by default; cloud LLMs are opt-in, bring-your-own-key.
- Against local structural and search tools, it competes on a structural graph combined with semantic search, continuous enrichment, drift detection and token efficiency.
- It is **Apache-2.0 open source**. Paid tiers sell convenience and infrastructure, never capability.

The vendor knows the data model (a code index), so the dashboard is opinionated — closer to Linear, Vercel or Sentry's issue stream than to arrangeable canvases like Grafana or Datadog.

## Operating Context

- Runs on the developer's machine: a Python daemon on `127.0.0.1:8400` hosts the Rust engine, the MCP server and the HTTP API. The dashboard is a browser tab or the Tauri desktop app.
- It is usually a secondary, half-visible window beside an IDE or terminal where an agent is working.
- Builds can be long (45–90 minutes per rebuild on large repos) and the enrichment pipeline calls LLMs; Ollama Cloud is the primary target, with local models and BYOK frontier APIs supported. Stalls, daemon restarts and a daemon that is down are normal conditions the UI must survive.
- Supported OSes: macOS, Windows and Linux, self-distributed. Nothing is publicly released yet, so all three are named together (decided 2026-12-18). Build state: `release.yml` builds the macOS and Windows desktop installers and its Linux desktop job is still commented out; the engine wheel and the headless Docker image already build on Linux. The Microsoft Store is planned. The Mac App Store is never an option — sandboxing blocks the filesystem access the indexer needs.

## Capabilities and Constraints

- **Seven MCP tools:** `prep` (orientation), `prep_search` (semantic search with intent routing), `prep_impact` (blast radius), `prep_audit` (structural findings and SARIF enrichment), `prep_observe` (persistent agent memory), `prep_concepts` (design rationale and immune-system antibodies), `prep_projects` (registered projects and their Serve status).
- **Per-project controls:** *Serve over MCP* (exposure only — whether agents can see the project) and *Auto-run* (the single authority for every pipeline gate), plus one Run button.
- **Pipeline:** three groups — Sync, Enrich, Finalize — of five stages each. Pipeline state has a documented history of being shown wrongly (7 of 17 Phase 145 findings are "is it running" answered wrong), so every displayed status has one owning source.
- **Agent signals:** per-call MCP telemetry (tool, client, intent, empty result, latency, result size) exists locally; most calls are attributable to a project. Whether a client is connected right now is not detectable for stdio clients; recent activity is the honest proxy.
- **Tiers:** the app is the same on every license tier. Paid tiers add signed installers, auto-updates and hosted team services, never capabilities (decided 2026-07-17; carried out in code 2026-11-26).
- **Undecided product facts:** whether "epistemic context" remains the lead positioning phrase.
- **Terminology:** SourcePrep (user-facing) vs `prep` (code, CLI, MCP tools, packages); Serve over MCP; Auto-run; Pipeline (Sync → Enrich → Finalize); Coverage; Atlas; Concepts; Observations; Immune System / antibodies; Standard (explore surface) vs Compact (monitor surface).

## Brand Commitments

- **Name:** SourcePrep in all human-facing text; `prep` in code identifiers. CoDRAG and RunPrep are dead names and never appear.
- **Voice:** lead with the plain-language outcome ("is it fresh", "what your agent sees", "better context for your AI"). Jargon — epistemic, stage counts, AST — is supporting detail for technical readers, never the headline.
- **Marketing home hero and tagline** are off-limits for autonomous edits; suggest, don't change.
- **Licensing:** Apache-2.0 permanently, contributions under DCO, no CLA, no source-available flip, no capability paywall.
- **Privacy:** code and indexes stay on the machine; the desktop app and daemon send no telemetry or phone-home. Cloud LLM use is the user's opt-in.
- **Platform claims:** never claim the Mac App Store. Name macOS, Windows and Linux together; do not single Linux out as "planned" (decided 2026-12-18).

## Evidence on Hand

- No customer, usage or revenue data exists; the product is in closed beta.
- Measured dashboard audit and design reviews: `docs/Phase150_Dashboard-IA-Redesign/` (baseline evidence, hand-tuned layout, R1–R6 research, two impeccable critiques: D1b Rev 1 at 27/40, the plan review at 22/40).
- 17 Phase 145 pipeline-UI reliability findings (`docs/Phase145_Pipeline-UI-Reliability/`).
- Local MCP call telemetry and `dogfood:` observations, rolled up by `tools/dogfood_report.py`.
- Marketing figures "3–20× structural compression" and "<100ms search latency" are claims, not measured in the product; compression is shown only per citation in the context viewer. Do not present them as evidence.

## Product Principles

1. **Answer questions, not panels.** Layout follows the ranked task list; there is no arrangeable canvas.
2. **Truth before decoration.** Every status has one owning source and uses the real pipeline vocabulary. A wrong "running" or "fresh" is worse than none; the truth surface is never covered.
3. **Monitor and explore are different jobs.** The monitor answer is one glanceable line; depth lives behind it. Compact is a reduced information set, not a squeezed Standard.
4. **Supervise the agent, not just the build.** The human can see whether the agent is served, active and getting useful results.
5. **One hop from symptom to evidence.** A failing state opens its evidence; healthy states stay quiet.
6. **Never ship a placeholder as a headline.** Unfinished work stays behind the developer gate.
7. **Local-first and honest.** Never imply data leaves the machine; never claim a capability the product cannot show.

## Accessibility & Inclusion

**Target: WCAG 2.2 AA** for the dashboard, in both light and dark themes (light is the default and must pass on its own). Contrast (1.4.3 text 4.5:1, 1.4.11 non-text 3:1), reflow at 200% zoom (1.4.10), keyboard operability with visible focus, and `prefers-reduced-motion` are blocking requirements, not polish. Meaning is never conveyed by color alone.
