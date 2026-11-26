---
target: Phase 150 plan — D1b Rev 2 spec + D1b plan + phase composition
total_score: 22
max_score: 40
na_heuristics: 
p0_count: 0
p1_count: 5
target_identity: "file:/Volumes/4TB-BAD/HumanAI/CoDRAG/docs/Phase150_Dashboard-IA-Redesign/D1b_SPEC_panel-grid.md"
target_fingerprint: "sha256:ff12fbc47236409556db3baf1c78ba81da6e6a1518ecf6cb4bf6e3540e6f6857"
target_path: /Volumes/4TB-BAD/HumanAI/CoDRAG/docs/Phase150_Dashboard-IA-Redesign/D1b_SPEC_panel-grid.md
timestamp: 2026-11-17T15-34-56Z
slug: hboard-ia-redesign-d1b-spec-panel-grid-md-ac3a844b
---
# Critique — Phase 150 plan: D1b Rev 2 spec + D1b plan (T0–T18) + phase composition

Method: dual-agent (A: a389c60442d30ae78 · B: a18f499210434c2e1 detector+browser, a913fd8bde9b20b88 claim verification) + progress (a8233a9fdfcb9bb0a) and coverage (a268ad8f652671093) audits, 3-lens adversarial verification of every finding, completeness critic (a005b487dec2ef61a). 241 agents, 0 errors. Workflow run wf_a0fb2653-c43.
Target: docs/Phase150_Dashboard-IA-Redesign/D1b_SPEC_panel-grid.md (Rev 2) + D1b_PLAN_panel-grid.md + composition with shipped D1a and unwritten S2/S3/S4. Assessed design-as-specified (no mock/story/prototype of D1b exists). Detector + browser ran against the live incumbent dashboard (:5274, daemon up).
Date: 2026-11-17. Prior run (2026-11-06, Rev 1 spec only): 27/40 — not like-for-like (this run also scores the plan and phase composition).

## Design Health Score

| # | Heuristic | Score | Key Issue |
|---|---|---|---|
| 1 | Visibility of System Status | 3 | Staleness ages + stale markers per stat; no "daemon unreachable" situation branch; pipeline state on ~8 surfaces with 4+ derivations |
| 2 | Match System / Real World | 2 | "Agent" pane = Paperclip engine config, not the user's coding agent; Scope pane / Coverage strip / Scope rail cell; MONITOR/INSIGHT jargon |
| 3 | User Control and Freedom | 3 | Esc peels one layer, scroll preserved; ops panel is role=complementary so the yield query never matches it; v21 layouts silently discarded |
| 4 | Consistency and Standards | 2 | Cmd+1–9 vs browser tab switch; F6 needs Fn on default macOS; per-region collapse differs; badge numbering has holes |
| 5 | Error Prevention | 1 | No design for Stop rebuild / force_from_start / hover-only Pause; the plan removes the only GitignoreHygieneModal mount |
| 6 | Recognition Rather Than Recall | 3 | Badges, landmarks, skip links good; focus chord invisible |
| 7 | Flexibility and Efficiency | 3 | Strong keyboard model; pipeline actions scattered across ops overlay, stage-row hover, RebuildingRow |
| 8 | Aesthetic and Minimalist Design | 2 | Quiet rule grammar; five chrome strata before content; "is it running" restated on ~6 surfaces |
| 9 | Error Recovery | 2 | Symptom-anchored drawer with log tail is excellent; drawer holds no recovery action |
| 10 | Help and Documentation | 1 | usage-guide deleted, MCP snippet orphaned, no-project EmptyState unchanged; first run stays broken |
| **Total** | | **22/40** | **Acceptable** |

## Design Specificity Verdict

LLM: partly specific. The truth contract (real PipelineState enum in strips, strip==API invariant aimed at the Phase-145 desync class, no fake OFFLINE agent word, peek allowance from the founder's hand-tuned layout) is product-specific. The composition (rule-divided paned grid, MONITOR/EXPLORE/INSIGHT/ACTIVITY bands, five-KPI rail, 380px slide-over) is category-interchangeable; visual design is out of scope (§10.4), so character survives only inside unchanged pane internals. Missed: the real agent (MCP telemetry + Serve state exist), freshness as "N files changed since last index", the 15-stage pipeline as a glyph, coverage drawn as the code tree.

Deterministic: CLI 4 findings, all false positives (StartupScreen.tsx:118-119 CSS arc spinner). Browser overlay on the live incumbent at 1600×1000 light: 190 findings — undersized-ui-text 102, tiny-text 31 (275 leaf nodes at 10px; 344 text-[10px] + 27 text-[9px] in source; a 9px "Details" button), nested-cards 14 (9 are RGL panel headers D1b deletes), layout-transition 14 (RGL library CSS), line-length 14, low-contrast 13 (ConceptsPanel.tsx:299 hard-coded #94a3b8, 2.6:1), clipped-overflow 1 (FP), bounce-easing 1 (unused token, FP). Dark: 199 incl. ai-color-palette 22 (mostly SVG sub-elements; partial FP). Body font is JetBrains Mono; no h1/h2; landmarks only aside/main. Likely detector miss: stale-daemon amber banner App.tsx:1162 (~2.1:1 hand-computed).
Agreement: D1b's "keep pane internals" + "visual design out of scope" carries the incumbent's 10px type floor and hard-coded contrast failure into the redesign untouched.

## Priority Issues

1. [P1] Grid planned ahead of the chrome and Compact it sits inside; pipeline state on ~8 surfaces. Stub header + second header row below the rail (plan §4-2) breaks the spec's rail-is-header-bottom rule and band formula; four fixed top-0 banners (z-90..100) cover the rail; no task builds the pill invariant 7 needs; no Compact. Fix: write S2 + S4 first; extend today's T8 amendment (327e2cf8, groupRunViewsFrom) to T7's situation cell, the D1a row dot and Compact via one pipelineHeadline(); cross-surface invariant 8. → /impeccable shape
2. [P1] Plan does not survive today's tree. 90 anchors: 75 exact, 12 moved. 37 claims: 25 drifted/false, all 25 confirmed. Gate-breaking: ProjectTabs live (PinnedTextFilesPanel; navigationExports.test.ts:64); AppShell.test.tsx uses tabs=; DesignSystem.stories call site; docs site demos.tsx imports SyncStatusCard + PanelPicker; I16 already ships (invariants.py:587); final grep vs noRgl guard; invariant 7 pill doesn't exist; no §1 baselines recorded. Behavioral: §4-8 Esc yield can't see the ops panel; T2 gates live blueprints wiring (09d9e4cc). T12 collides with uncommitted DEC-8 work (client.ts, mock.ts, GraphEnrichmentPipeline). T0 record a4fe5ee9 not on main. → /impeccable harden
3. [P1] Explore ships hidden and hollow. T1 reads spec §6 "Registry state today" as target → Search/Impact/Architecture hidden; T2 devOnly's Architecture → Explore = Atlas alone; T1 peek sized for hidden Search. results killed with no merge → Search pane is a query box. Graph Scope queue/exclude/Retrace-stale have no task. → /impeccable layout
4. [P1] Pinned "Agent" is the wrong agent: AgentOpsPanel is "Config-only… No operational monitoring" Paperclip engine config (AgentOpsPanel.tsx:1-6), founder-collapsed (00b). Real signal exists: Serve state, mcp_tool_call telemetry (mcp/server.py:4421), GET /projects/{id}/observations (observations.py:85). Fix: AgentOpsPanel → Settings; Agent pane from existing data via one read-only endpoint; two deterministic alerts. → /impeccable shape
5. [P1] Working affordances deleted without a home: status dissolution removes the only GitignoreHygieneModal mount (useDashboardPanels.tsx:860-866; handleBuild gate1, useProjectManager.ts:537-555), lastError, duplicate Auto/Manual; usage-guide deleted; McpSnippetCard orphaned; no calm-state drawer entry. (Reviewer said P0; 2/3 verifiers showed the Pipeline pane's "Initialize Trace Graph" hero survives → P1.) → /impeccable onboard

## Persona Red Flags

Alex: Cmd+1 = browser tab switch; F6 needs Fn; chords to hidden panes undefined; invisible focus chord, no command palette; Pause hover-only, Stop in RebuildingRow, auto-run in left overlay — no keyboard path.
Sam (verified P1–P2): 200% zoom on 1600 target → T0 "nobody should polish", 320px pinned floor leaves ~60px scroll (WCAG 1.4.10); Esc with ops panel open depends on registration order; badges/band labels lack 4.5:1 commitment; drawer modality, focus-on-open, live-region throttling unspecified.
Riley: 0 projects → unchanged EmptyState, no guide, orphaned snippet; daemon dies → five stale markers, stale headline; two tabs → last-writer-wins collapse state; four pipeline derivations can disagree, invariant 8 checks only strip vs API; T10–T15 strips unguarded.

## Minor Observations

Tauri default window 1200×800 (tauri.conf.json:76-77) lands at T1 — first launch never shows the design target. @prep/ui bottom-right toasts (primitives/Toast.tsx:116) overlap the 380px drawer. Zero prefers-reduced-motion rules. Light theme + 14 themes deferred to post-T18. Public docs page documents Panel Picker + Knowledge Status. Band formula omits the kept header row. Scope/Coverage/Scope naming. Entities vanity; Health opaque. Insight leads with demoted Audit. Spec typo "EXPLOSE". Silent v21 discard; no reset-to-defaults.

## Questions to Consider

- Why does a third of the pinned band hold a "not yet available" slot while Serve state and MCP telemetry sit in the daemon?
- Is dashboard search a product or a vestige — and what does the T3/T4 Explore row show if "vestige"?
- What does a new user see and click in the first 60 seconds?
- How many surfaces may state pipeline status, which wins, which invariant proves agreement?
- The 09-08 decision said stories first; the plan puts them at T17. Should the design be seen before 17 tasks build it?
