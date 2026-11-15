---
target: D1b panel-grid spec
total_score: 27
max_score: 40
na_heuristics: 
p0_count: 0
p1_count: 5
target_identity: "file:/Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/adjustable-panel-layout-ab3a77/docs/Phase150_Dashboard-IA-Redesign/D1b_SPEC_panel-grid.md"
target_fingerprint: "sha256:0b4c266ecad517f3e4712a5514d8d7897733423faecee75b60789c95a50c031f"
target_path: /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/adjustable-panel-layout-ab3a77/docs/Phase150_Dashboard-IA-Redesign/D1b_SPEC_panel-grid.md
timestamp: 2026-11-06T22-38-52Z
slug: hboard-ia-redesign-d1b-spec-panel-grid-md-ac3a844b
---
# Critique — D1b_SPEC_panel-grid.md (panel-grid spec, design-as-specified)

Method: dual-agent (A: design review · B: deterministic verification)
Target: docs/Phase150_Dashboard-IA-Redesign/D1b_SPEC_panel-grid.md — a specification, not a built interface; assessed design-as-specified.
Detector: one real run against the spec → `[]`, exit 0 (markdown spec, nothing scannable — expected). Assessment B ran D1a-style claim verification against the tree instead (86 tool uses, file:line evidence).
Date: 2026-11-06

## Design Health Score

| # | Heuristic | Score | Key Issue |
|---|---|---|---|
| 1 | Visibility of System Status | 3 | Rail + pinned band deliver it; rail lacks running/stage glance stat and stale-data handling |
| 2 | Match System / Real World | 3 | Question-named panes + denominators strong; band labels are IA vocabulary, not user's |
| 3 | User Control and Freedom | 3 | Esc everywhere; visibility/collapse silently reset on upgrade; no tier pinning |
| 4 | Consistency and Standards | 3 | One grammar; two reflow semantics; Activity changes kind across tiers |
| 5 | Error Prevention | 3 | Defect classes die by construction; action-feedback pattern owned by no spec |
| 6 | Recognition Rather Than Recall | 3 | Labels externalize state; pane location is tier-dependent |
| 7 | Flexibility and Efficiency | 2 | Keyboard spec is one sentence; no accelerators, pane-jump keys, or skip links |
| 8 | Aesthetic and Minimalist Design | 3 | Every element accounted except the empty Agent slot |
| 9 | Error Recovery | 2 | Drawer/empty states are placements, not paths; no symptom→drawer route |
| 10 | Help and Documentation | 2 | Onboarding undefined; first-run is a known-broken mode inheriting nothing |
| **Total** | | **27/40** | **Acceptable** |

## Design Specificity Verdict

Authored for this product — with one conspicuous exception. The monitor/explore partition derives from hand-tuned evidence; the stat rail's denominators resolve this repo's specific labeling problem; the tier cap argues from the product's content set. Exception: the agent-supervision identity is the thinnest part of a design whose primary user is an agent supervisor — Agent pane is lowest-priority, ships as reserved slot, glance content unspecified. Missed: human mirror of the agent freshness envelope (cheap "agent context: fresh · 4m old" rail stat, glance form of T12), no seat for Observations (G1, Critical), Antibodies nowhere (G2), rail's project denominator unstated.

Deterministic: architecture verified buildable — card grammar at PanelChrome.tsx:40, border-subtle exists in tokens AND maps in both Tailwind configs, 14 themes real, zero existing container-query usage (correctly new), container-type seam on AppShell main mechanically sound, all 16 surface-map ids present. Factual defects concentrated in §8 (naming) and registry-state claims (see Priority Issues 4–5).

## What's Working

1. Hybrid scroll model is evidence-derived and gets more defensible under stress; both rejected alternatives named with evidence.
2. Stat rail resolves a multi-year ambiguity with one structural move — denominator on the surface.
3. Focus mode fixes two problems with one primitive — uniform progressive disclosure + arrangement substitute.

## Priority Issues

- [P1] Monitor band guarantees visibility, not glance-ability. Fix: monitor-pane glance contract — one-line state strip above each pane's scroll region (Pipeline: "Fast sync 3/10 · 41%"; Scope: "12.4k files · 3 stale"; Agent: "connected · last context 4m ago").
- [P1] Agent pane is a placeholder in the product's most expensive real estate. Fix: specify glance content now; conditional third seat (Pipeline | Scope widen to 2-up until first connect).
- [P1] Stat rail inherits no truth hardening. Fix: text+icon states never color-alone; last-fetch age + stale marker; aria-live for build transitions.
- [P1] §8 naming table: 6 of 12 "Was called" names do not exist (registry: Search, Code Graph Explorer, Knowledge Scope, Concepts, Opportunities, Knowledge Activity — not Smart Search, Trace Graph, File Explorer, Concept Library, Improvement Opportunities, Activity Heatmap). panelRegistry.ts:110,166,154,397,346,278.
- [P1] Three devOnly registry-state claims false today: subsystem-blueprints has NO devOnly flag (ships to all users; S7 rule not in force); architecture has NO flag (prescription only); opportunities IS devOnly — seated in every default insight template without noting un-gating work.
- [P2] Keyboard and Esc semantics under-specified: no keyboard entry to focus, no focus-landing/SR-announcement spec, Esc precedence (drawer vs focus) unstated, no skip links/band landmarks.
- [P2] §9.1 mis-cites R4 §7.3 (which argued the opposite on honoring visibility/collapse); needs explicit override rationale.
- [P2] Material determinstic defects: "13 killed/absorbed" is 11 (accounts for 32 of 30 ids); ~45KB gz restates R4's estimate as fact + omits CSS imports in App.tsx:61-62 and .storybook/preview.tsx:6-7; §9.3 omits SyncStatusCard, headerRight cluster, EmptyState, FAB, and container-type re-anchoring the fixed details overlay; sidebar rail is 64px not ~56px; §9.2 invariants 1/5 exceed harness capabilities (no resize, no keyboard).

## Persona Red Flags

- Alex (power user): keyboard path to focus is Tab-through-everything; no "focus current pane" accelerator; tier auto-switching relocates panes on sidebar drag/dock with no indicator; no tier pinning.
- Sam (keyboard + SR): 16 panes one document, no skip links; focus-mode activation semantics unspecified; Esc doubly bound, precedence never stated; rule-only division can vanish at 200% zoom — needs contrast floor; rail states lack non-color encoding.

## Cognitive Load

3 of 8 checklist failures (moderate): chunking (5 stats in one rail group — Entities is the cut candidate); pane-level hierarchy (band priority only in left-to-right order); working memory (pane location is a function of tier, held with no wayfinding aid). First five seconds served well; failure lands on second context (resize, dock, second window).

## Under-Varied Decisions (→ options round)

1. Stat-rail placement: band-top (covered by focus) vs chrome-survives-focus vs bottom status bar.
2. Monitor band height: full viewport vs capped band letting explore peek vs one adjustable scalar.
3. Explore geometry at T2: pinwheel vs literal 3-column vs natural-height flow (§7 body rule implies natural height; fixed-fr pinwheel contradicts it). Explore-first vs Insight-first ordering unweighed for the returning user.
4. Tier boundaries: asserted ~340px floor vs derived from actual pane minimums; T2's 360px span seats both 1280-laptop and 1600-target.
5. Collapsed-pane reflow: in-place stub (siblings re-flow widths) vs trailing-edge tray vs collapse-as-hide + overflow affordance.
6. Scroll-region band ordering: Explore→Insight→Activity vs Insight-first vs Activity-as-divider.
7. Incident path: header-pill-only door vs monitor-band-as-trigger (symptom→drawer one hop).
8. Keyboard/Esc model: unspecified entry, precedence, landmarks, jump keys.
