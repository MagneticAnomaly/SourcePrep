# R1 Findings — Competitive Patterns

**Author:** R1 research agent. **Date:** 2026-09-04.
**Brief:** [`R1_competitive-teardowns.md`](R1_competitive-teardowns.md).
**Baseline:** [`00_EVIDENCE_baseline.md`](00_EVIDENCE_baseline.md).

> **Method note.** All findings are from public sources: product docs,
> engineering blogs, changelogs, design-system sites, GitHub issues/PRs,
> and published redesign post-mortems. Screenshots were not captured;
> structural claims are sourced from text. Where a claim is inferred
> rather than stated by the source, it is marked **[inference]**.
> Products change — all observations are dated to the source's
> publication date where possible.

---

## 1. Summary table

| Product | Tier / audience | Default-view items | Monitor/explore split | Arrangeable | Density control | Source + date |
|---|---|---|---|---|---|---|
| **Sourcegraph** | Enterprise code intelligence; large teams | Search bar + results sidebar + file tree (3 zones) | Routes (search vs. code view vs. insights) | **No** — fixed layouts per page type | No density toggle; two design modes (code-page high-density vs. web-app standard) | Sourcegraph handbook, design guidelines; changelog "Svelte UI refresh" (2025) |
| **Linear** | SaaS PM for startups/scale-ups; single-user to enterprise | Sidebar (nav) + main view (issues list/board) + optional detail panel (3 zones) | Routes (views: list, board, cycles, roadmap, dashboard) | **No** — fixed IA, no panel rearrangement | No density toggle; density is baked into the design (compact by philosophy) | Linear blog "How we redesigned the Linear UI" (2024); "Dashboards best practices" (2025); ideaplan.io case study |
| **Sentry** | Error monitoring; dev teams to enterprise | Issue stream (fixed) + sidebar filters; dashboards are a separate route | **Hybrid**: fixed issue stream (monitor) + configurable dashboards (explore) | **Hybrid** — issue stream is fixed; dashboards are widget-arrangeable | No density toggle on issue stream; dashboards have widget-level config | Sentry docs "Dashboards" (accessed 2026-09); docs "Custom dashboards" |
| **Grafana** | Observability; enterprise operators | Empty dashboard (no default content) or user-created dashboard | No built-in monitor/explore split; dashboards are the product | **Yes** — fully arrangeable grid + free-form canvas | Yes — "High Density Mode" auto-activates on large screens; density = spacing only, not content | Grafana docs "Dashboards"; GitHub issues #63175, #62493; blog "Canvas panel" (2024); blog "Interactive Learning" (2024) |
| **Datadog** | Observability; enterprise ops teams | No fixed default — user creates or clones a dashboard | Dashboard types: Dashboards (grid), Timeboards (real-time), Screenboards (free-form) | **Yes** — 12-column grid with widget arrangement | Yes — "High Density Mode" on large screens; density = layout only, not content | Datadog docs "Dashboards"; docs "Configure"; GitHub "effective-dashboards" guidelines |
| **Vercel** | Deployment platform; individual devs to teams | Project list → project overview (production status + preview deployments + git info) | Routes (overview vs. deployments vs. logs vs. settings) | **No** — fixed page layouts | No density toggle; "denser layout" was a one-time redesign, not a user control | Vercel blog "Dashboard redesign"; changelog "Redesigned Deployments List" (2024) |
| **PostHog** | Product analytics; startups to enterprise | Sidebar nav (products) + main content area; recently restructured with folders + shortcuts | Routes (each product is a separate route: insights, dashboards, feature flags, etc.) | **No** — fixed IA; dashboards within the product are insight-tile arrangeable but not free-form | No density toggle; "scene layout" overhaul (2025) added collapsible side panel, not density | PostHog blog "Redesigned nav menu" (2025); GitHub PRs #29689, #34504 (2025) |
| **Honeycomb** | Observability; engineering teams | Query Builder (fixed) + results; Boards are a separate surface | **Hybrid**: Query Builder (explore) vs. Boards (monitor) | **Hybrid** — Query Builder is fixed; Boards have arrangeable panels | No density toggle; density is baked in | Honeycomb docs "Boards"; blog "Dashboards or Launchpads"; blog "Design as Infrastructure" |

### Compact / ambient surfaces

| Product | Surface | Default-view items | Arrangeable | Density control | Source + date |
|---|---|---|---|---|---|
| **Raycast** | macOS launcher; single users | Search bar + result list (2 zones) | **No** — fixed layout, extension API enforces consistency | No toggle; density is absolute (50ms launch, minimal padding) | Raycast docs "User Interface"; blakecrosley.com design guide; shadcn.io design system |
| **VS Code sidebars** | IDE; developers | Activity bar (icons) + sidebar panel (tree view) (2 zones) | **Hybrid** — views can be dragged/reordered within sidebar, but structure is fixed | **Yes** — `window.density.layout: "compact"` added 2025 (PR #332330); reduces inter-card gaps, not content | GitHub PR microsoft/vscode#332330 (2025); issue #325759 |
| **GitHub Actions** | CI/CD; dev teams | Workflow list → run summary → job logs (route-based drill-down) | **No** — fixed page layouts per route | No density toggle; run view is denser than workflow list by design, not by user control | GitHub blog "Improving navigation for Actions" (2024); docs "Using workflow run logs" |
| **Netlify** | Hosting; individual devs to teams | Site list → site overview (deploy status + build info) | **No** — fixed page layouts | No density toggle; status badges are a separate ambient surface | Netlify docs "Monitor builds"; docs "Status badges" |

---

## 2. The arrangeable-canvas verdict

### 2.1 The hypothesis

> *Arrangeable canvases survive in products where the user's data model
> is unknown to the vendor (Grafana, Datadog, Retool — arbitrary
> metrics), and are abandoned where the vendor knows what the user
> needs to see (Linear, Sentry, Vercel). SourcePrep is in the second
> category: we know what a code index is.*

### 2.2 What the evidence says

**The hypothesis is largely confirmed, with one important nuance.**

**Products that kept arrangeable canvases:**

- **Grafana** — fully arrangeable. The vendor does not know what
  metrics you collect; the dashboard *is* the data model. The cost is
  documented onboarding friction: Grafana built "Interactive Learning"
  (in-product guided tutorials), "Grafana Assistant" (AI chat agent for
  navigation and dashboard creation), and a "Product DNA" document to
  unify the onboarding flow across Cloud and on-prem — all because the
  empty-canvas starting point is too hard for new users. Multiple
  GitHub issues (#63175, #62493, #58218) track the effort of making
  the empty dashboard approachable. **[Source: Grafana blog
  "Interactive Learning" (2024); blog "AI for Grafana onboarding"
  (2024); GitHub issues #63175, #62493.]**

- **Datadog** — arrangeable, but with strong opinionated defaults.
  Datadog provides out-of-the-box dashboards for common integrations
  (Kubernetes, RUM, etc.) and "Powerpacks" (templated widget groups)
  to standardize monitoring patterns across teams. The 12-column grid
  is the layout, but the content is pre-curated. This is the "hybrid
  with strong defaults" pattern: arrangement is possible but not
  required. **[Source: Datadog blog "Powerpacks" (2024); docs
  "Dashboards"; GitHub "effective-dashboards" guidelines.]**

- **Honeycomb** — arrangeable Boards, but the primary investigation
  surface (Query Builder) is fixed. Boards are explicitly framed as
  "debugging launchpads" — curated entry points, not free-form
  canvases. The arrangement is panel-reordering within a Board, not
  arbitrary drag/resize. **[Source: Honeycomb blog "Dashboards or
  Launchpads"; docs "Boards".]**

**Products that abandoned arrangeable canvases:**

- **Linear** — completely fixed IA. No panel rearrangement, no
  plugin marketplace, no custom fields at launch. Co-founder Jori
  Lallo: "We design it so that there's one really good way of doing
  things. Flexible software lets everyone invent their own workflows,
  which eventually creates chaos as teams scale." The product
  explicitly chose to serve 80% of teams well rather than 100%
  configurably. **[Source: ideaplan.io case study; buildorbit.studio
  blog; Linear blog "How we redesigned the Linear UI" (2024).]**

- **Vercel** — fixed page layouts. The dashboard redesign was a
  one-time opinionated pass: production status, preview deployments,
  git connection, logs. No user arrangement. The "denser layout" for
  the deployments list was a design decision, not a user toggle.
  **[Source: Vercel blog "Dashboard redesign"; changelog "Redesigned
  Deployments List" (2024).]**

- **Sourcegraph** — fixed layouts per page type. Two design modes
  (code-page vs. web-application) are defined in the design handbook,
  but neither is user-arrangeable. The Svelte UI refresh (2025)
  introduced a vertical sidebar navigation and redesigned file tree,
  all fixed. **[Source: Sourcegraph handbook, design guidelines;
  changelog "Svelte UI refresh" (2025).]**

- **PostHog** — fixed IA. The 2025 navigation overhaul replaced the
  "ever-growing list of products" with a folder structure + shortcuts
  system. The blog post is titled "Breaking: Local engineers outraged
  as PostHog removes its beloved clutter." Products are routes, not
  panels. Within a product (e.g., dashboards), insights are
  tile-arrangeable but not free-form. **[Source: PostHog blog
  "Redesigned nav menu" (2025); GitHub PRs #29689, #34504.]**

- **Raycast** — fixed layout, enforced by the extension API. All
  extensions use the same UI components (List, Grid, Detail, Form,
  ActionPanel). Third-party extensions "feel indistinguishable from
  built-in features" because the API does not allow custom layouts.
  **[Source: Raycast docs "User Interface"; blakecrosley.com design
  guide.]**

- **GitHub Actions** — fixed route-based drill-down: workflow list →
  run summary → job logs. The 2024 navigation redesign added local
  navigation and grouped reusable workflows, but did not introduce
  arrangement. **[Source: GitHub blog "Improving navigation for
  Actions" (2024).]**

- **Netlify** — fixed page layouts. Status badges are a separate
  ambient surface (SVG images for READMEs), not a configurable
  dashboard. **[Source: Netlify docs "Monitor builds"; docs "Status
  badges".]**

### 2.3 The nuance

The hypothesis is cleanest as a binary, but the evidence reveals a
**spectrum**, not a switch:

1. **Fully arrangeable** (Grafana): the canvas is the product. The
   vendor cannot predict content. Onboarding cost is high and
   permanently engineered against.

2. **Arrangeable with opinionated defaults** (Datadog, Honeycomb):
   arrangement is possible but pre-curated content exists. The
   defaults are the primary experience; arrangement is power-user
   escape hatch.

3. **Fixed IA, configurable within routes** (Sentry, PostHog): the
   page structure is fixed, but content within a page (widgets,
   insights, filters) can be configured. This is the most common
   pattern in the sample.

4. **Fully fixed** (Linear, Vercel, Sourcegraph, Raycast, GitHub
   Actions, Netlify): no user arrangement at any level. The vendor
   owns the information architecture completely.

**SourcePrep's position:** We know what a code index is — we are in
category 4 by the hypothesis. But the current dashboard is in category
1 (fully arrangeable, no defaults that matter). The evidence suggests
the move should be to category 3 or 4, not category 2. Datadog's
"Powerpacks" pattern is the closest analog if any arrangement is
retained: pre-built widget groups that can be added but not
deconstructed.

### 2.4 Evidence against the hypothesis

One data point complicates the clean split:

- **Sentry** operates in a domain where the vendor *does* know what
  the user needs (errors, performance, releases), yet maintains
  configurable dashboards alongside a fixed issue stream. The
  rationale appears to be that different teams within the same org
  need different cross-project views — the vendor knows the *domain*
  but not the *team's specific operational priorities*. **[Source:
  Sentry docs "Dashboards", "Custom dashboards".]**

  This suggests the hypothesis should be refined: the vendor needs to
  know not just the domain but the *specific user's operational
  context*. SourcePrep is a single-developer tool (or small team)
  where the operational context is largely uniform — the index is the
  index. Sentry's hybrid model is driven by multi-team org
  complexity that SourcePrep does not have.

---

## 3. Patterns worth stealing

### 3.1 Linear: opinionated IA as a moat

**What:** Linear refused configurability at the atomic level (issue
properties, labels, workflow) while allowing flexibility at higher
levels (projects, team structure). The result is a product where
"every workspace works the same way" and the team can "optimize the
entire experience end-to-end."

**Why it fits SourcePrep:** SourcePrep's 29 panels are the equivalent
of Jira's 3,000 plugins — accumulated flexibility that serves no
specific workflow. The evidence pack shows 4 panels with no content, 5
marked "Sunset" but still registered, and a category field written 29
times and read zero times. Linear's approach suggests: pick the
workflow, build it well, delete the rest.

**Cost:** Deleting configurability is a product decision, not an
engineering one. It means giving up the "but power users might want
it" argument. Linear accepted that "teams with specialized workflows
that Jira plugins could handle sometimes found Linear too rigid."

**Source:** ideaplan.io case study; buildorbit.studio blog; Linear
blog "How we redesigned the Linear UI" (2024).

### 3.2 Honeycomb: dashboards as launchpads, not destinations

**What:** Honeycomb explicitly distinguishes "wallboards" (static
status displays for a NOC) from "debugging launchpads" (curated entry
points that signpost where to investigate). Each panel on a Board is
"a link to launch into more questions or further investigation." The
dashboard is the *first stop*, not the *destination*.

**Why it fits SourcePrep:** SourcePrep's Standard view is an explore
surface. The current panels are dead-end displays — they show data but
rarely link to deeper investigation (only 7 of 29 have a details
view). Honeycomb's model says every panel should be a launchpad: click
to drill into the query, the file, the trace, the audit finding.

**Cost:** Every panel needs a click-through target. This is
engineering work for the 22 panels that currently lack details views,
but it is also a design constraint: if a panel has no deeper view to
link to, it may not belong on the dashboard.

**Source:** Honeycomb blog "Dashboards or Launchpads."

### 3.3 Sentry: widget → explorer drill-down

**What:** Each Sentry dashboard widget has an ellipsis menu that opens
it in a dedicated explorer (Errors, Traces, Logs, Replays, Metrics).
Widgets also have an "expanded widget viewer" mode with enhanced
filtering, sorting, and pagination. The widget is a summary; the
explorer is the detail.

**Why it fits SourcePrep:** This is the concrete implementation of
Honeycomb's launchpad pattern. SourcePrep's details overlay (7 of 29
panels) is a weaker version of this. Sentry's pattern of opening a
*separate explorer route* rather than an overlay is more scalable —
the explorer can have its own URL, its own filters, its own history.

**Cost:** Requires defining an explorer route for each panel that
deserves to survive. Some panels (e.g., "Quick Start") are not
explorable and should probably not be panels at all.

**Source:** Sentry docs "Dashboards" (accessed 2026-09).

### 3.4 Vercel: status-first project overview

**What:** Vercel's project overview leads with the two things that
matter: production deployment status and preview deployments. The
deployment list was redesigned to be denser (more items visible) with
environments grouped by status. Browser tab icons reflect deployment
status (queued, building, error, ready).

**Why it fits SourcePrep:** This is exactly the Compact view's
mandate: "is it fresh, is it running, is anything broken." Vercel
proves that a status-first overview does not need to be a dashboard
with widgets — it can be a list with status indicators. The browser
tab icon pattern is worth stealing for the Tauri desktop shell or
even for the document title.

**Cost:** Minimal. This is a layout decision, not an architecture
decision. The data already exists (pipeline status, index health,
trace coverage).

**Source:** Vercel blog "Dashboard redesign"; changelog "Redesigned
Deployments List" (2024).

### 3.5 Datadog: Powerpacks (templated widget groups)

**What:** Datadog's Powerpacks are saved groups of widgets that can
be added to any dashboard as a unit. They are scoped, configurable via
variables, and updates sync across all instances. The preset
Powerpacks (Kubernetes, RUM, security) encode monitoring best
practices in composable blocks.

**Why it fits SourcePrep:** If SourcePrep retains any form of panel
arrangement, Powerpacks are the right model. Instead of 29 individual
panels, define 3–4 "packs" (e.g., "Index Health" = status + graph
scope + trace pipeline; "Search Workflow" = search + results +
context assembler + prompt buffer). Users add packs, not individual
panels. This solves the naming collision problem (§5 below) by
grouping related panels under a single label.

**Cost:** Requires defining the packs and their variable scopes. Some
panels (e.g., "Process Logs") may not fit any pack and would need to
stand alone or be cut.

**Source:** Datadog blog "Powerpacks" (2024); docs "Powerpacks best
practices."

### 3.6 Raycast: fixed extension UI as consistency guarantee

**What:** Raycast's extension API provides exactly four top-level
components (List, Grid, Detail, Form) and one interaction model
(ActionPanel). Third-party extensions cannot customize the layout —
they can only provide data. The result is that all extensions "feel
indistinguishable from built-in features."

**Why it fits SourcePrep:** SourcePrep's panel registry is the
opposite: each panel can render arbitrary content in an arbitrary
layout. The 29 panels have no shared component contract beyond
`PanelChrome`. Raycast's model suggests defining a small set of panel
*types* (list, detail, chart, status) and constraining all panels to
use them. This would eliminate the "4 panels with no content" problem
(a panel type that requires content would fail to register without
it).

**Cost:** A panel type system is a refactor of the panel contract. It
is also a constraint on future panels — but that is the point.

**Source:** Raycast docs "User Interface"; blakecrosley.com design
guide.

### 3.7 PostHog: shortcuts replace the ever-growing product list

**What:** PostHog replaced its static navigation (every product
visible to every user) with a shortcuts system: users pin what
matters to them, and the full product list is available via a
searchable Products menu. The blog post frames this as solving
"cluttered" and "messy" — the exact words users used to describe the
old nav.

**Why it fits SourcePrep:** SourcePrep's panel picker (20 items, flat,
unsearchable, 256px dropdown) is the equivalent of PostHog's old
ever-growing product list. The fix is not a better picker — it is a
shortcuts model: the default view shows what most users need, and the
picker is a searchable menu for the rest. PostHog's "expanded view"
that overlays the sidebar to show metadata is also worth noting.

**Cost:** A shortcuts/pinning system is moderate engineering. It also
requires deciding what the default shortcuts are — which is the IA
decision this phase is supposed to make.

**Source:** PostHog blog "Redesigned nav menu" (2025).

### 3.8 VS Code: compact density as a separate axis

**What:** VS Code's 2025 "Modern UI" introduced a `window.density.layout`
setting with `"default"` and `"compact"` values. Compact mode reduces
inter-card gaps, uses a compact activity bar, and optionally uses
compact tab bars — but does not change *what* is shown. Density is
orthogonal to content.

**Why it fits SourcePrep:** Phase 150 has already decided that Compact
= reduced information set, not a density toggle. But the VS Code
pattern confirms that a *separate* density axis is warranted. The
Standard view could have a density toggle (spacing/type) that does not
change content, while Compact changes content. These are two
orthogonal axes, and VS Code validates the separation.

**Cost:** A density toggle is a token/spacing-scale change, not an
architecture change. It should be deferred until after the IA is
decided.

**Source:** GitHub PR microsoft/vscode#332330 (2025); issue #325759.

---

## 4. Patterns to avoid

### 4.1 Grafana: empty canvas as the starting point

**Failure mode:** Grafana's default dashboard is empty. The user must
know what data source to connect, what panel to add, and what query to
write before they see anything. This is documented as a persistent
onboarding problem: Grafana built Interactive Learning, Grafana
Assistant, empty-state landing pages, and a Product DNA document — all
to solve the problem that the empty canvas creates.

**Lesson for SourcePrep:** The current dashboard's 10 visible panels
(3 of which are collapsed stubs) is a weak default. The fix is not
better onboarding for the panel picker — it is a strong default view
that answers the user's first question without configuration.

**Source:** Grafana GitHub issues #63175, #62493; blog "Interactive
Learning" (2024); blog "AI for Grafana onboarding" (2024).

### 4.2 Grafana: arrangement as the primary organizing principle

**Failure mode:** When arrangement is the primary organizing
principle, no one owns the information architecture. Dashboards
proliferate, go stale, and stop being trusted. Grafana's response is
to add more tooling (Assistant, templates) rather than to constrain
the canvas.

**Lesson for SourcePrep:** The evidence pack shows `toGridLayout()`
groups panels by position and stacks each group independently,
creating 288px and 156px holes that no panel can fill. The layout
engine is doing IA work it cannot do. Replacing it with a fixed
hierarchy eliminates this class of problem entirely.

**Source:** Evidence pack §2.1, §2.4; Grafana docs "Dashboards."

### 4.3 The "everything is a panel" trap

**Failure mode:** When every question gets its own panel, the panel
count grows faster than the screen can accommodate, and related
panels are not grouped. SourcePrep's 29 panels (17 in one category,
4 with no content, 5 marked "Sunset") is this trap. PostHog
explicitly identified the same pattern: "As we move beyond 10
products and look toward a future where we have 50+ products, we
decided it was time to rethink how we navigate PostHog."

**Lesson for SourcePrep:** The panel is the wrong unit of
organization. The unit should be the *task* or *question*, and panels
should be grouped under tasks. PostHog's move from a flat product
list to a folder/shortcut structure is the analog.

**Source:** PostHog blog "Redesigned nav menu" (2025); evidence pack
§1, §1.1.

### 4.4 Linear's anti-pattern (for completeness): refusing all flexibility too early

**Failure mode:** Linear's approach works because they had a clear
vision of the target workflow from day one. If the vendor's opinion
is wrong, the rigidity becomes a prison. Linear accepted this
trade-off explicitly ("teams with specialized workflows sometimes
found Linear too rigid").

**Lesson for SourcePrep:** The risk is low because SourcePrep's
domain (code intelligence) is well-defined. But the lesson is to
have the opinion *first* and enforce it, not to remove flexibility
and hope the opinion emerges. R3 (task model) should define the
opinion; R1's evidence says the opinion should exist.

**Source:** ideaplan.io case study; buildorbit.studio blog.

---

## 5. Naming precedents

### 5.1 The problem

From the evidence pack (§1.2):
- Four `Knowledge *` panels: Status, Scope, Health, Activity.
- Three graph panels: Graph Scope, Graph Enrichment, Code Graph Explorer.
- `file-tree` ("Knowledge Scope") and `graph-structure` ("Graph Scope")
  render the identical component with identical props — two names, one
  detail view.
- The search flow is split across four panels with sequential
  dependency, all `visible: false` by default.

### 5.2 How others solved similar collisions

**Sourcegraph** uses two design modes ("code pages" vs. "web
application") to separate contexts. Within code pages, "panels
clearly segment content and tools from the code." The naming is
functional, not prefixed: "Search," "File Tree," "References" — each
name is the *action* or *noun* the user came for, not a category
prefix. **[Source: Sourcegraph handbook, design guidelines.]**

**Linear** names views by the *workflow stage* (Triage, Cycles,
Roadmap, Projects, Issues), not by data type. A "Dashboard" is a
separate concept from a "View." The naming encodes the task, not the
data source. **[Source: Linear docs "Dashboards"; blog "Dashboards
best practices" (2025).]**

**Honeycomb** uses "Boards" (not "Dashboards") to signal that the
surface is a curated launchpad, not a wallboard. Within a Board,
panels are "Query panels," "SLO panels," "Text panels" — the type is
a suffix, not a prefix. **[Source: Honeycomb docs "Boards".]**

**Sentry** uses dataset-based naming: widgets are configured by
selecting a dataset (Errors, Spans, Logs, Issues, Releases, Metrics).
The widget's name is the query, not the dataset. **[Source: Sentry
docs "Widget Builder".]**

### 5.3 Concrete renaming ideas

**Principle:** Name panels by the *question they answer*, not by the
data source. Drop the `Knowledge` prefix — it is the equivalent of
naming every file in a project `Project_*`.

| Current name | Current id | Proposed name | Rationale |
|---|---|---|---|
| Knowledge Status | `status` | Index Status | Answers "is the index fresh?" — not "what is the status of knowledge" |
| Knowledge Scope | `file-tree` | Tracked Files | Answers "which files are in the index?" |
| Knowledge Health | `index-health` | Index Health | Already the right idea; just drop "Knowledge" |
| Knowledge Activity | `activity-heatmap` | Activity Heatmap | Drop the prefix; if it ever gets content, the name stands alone |
| Graph Scope | `graph-structure` | *Merge with Tracked Files* | Same component, same props — one panel, not two |
| Graph Enrichment | `trace-pipeline` | Enrichment Progress | Answers "how far along is enrichment?" — distinct from trace exploration |
| Code Graph Explorer | `trace` | Graph Explorer | Drop "Code" — it is the only graph explorer |
| Search | `search` | Search | Keep |
| Retrieved Context | `results` | Search Results | More direct; or merge into Search as a results pane |
| Context Assembler | `context-options` | Context Options | Or merge into the search flow as a step |
| Prompt Buffer | `context-output` | Prompt Preview | "Buffer" is jargon; "Preview" is the action |
| Process Logs | `log-console` | Logs | Drop "Process" — there is one process |
| Rebuild Knowledge | `build` | Rebuild Index | "Knowledge" → "Index" throughout |
| Quick Start | `usage-guide` | *Remove from dashboard* | Not a panel; belongs in onboarding or docs |
| MCP Setup Snippet | `mcp-snippet` | MCP Setup | Drop "Snippet" — it is a setup action, not a snippet viewer |
| AI Gateway | `llm-status` | AI Gateway | Keep (already renamed in the UI title) |
| Codebase Atlas | `atlas` | Atlas | Drop "Codebase" — it is the only atlas |
| Codebase Audit | `audit` | Audit | Drop "Codebase" — it is the only audit |
| Token Budget | `token-budget` | Token Budget | Keep |
| Agent Operations | `agent-ops` | Agent Ops | Keep, or "Agents" if shorter |
| Concepts | `concepts` | Concepts | Keep |
| Architecture | `architecture` | Architecture | Keep |
| Spaghetti Finder | `spaghetti` | *Remove (sunsetted)* | Phase 65 sunset, still registered |
| Health Scanner | `health_scanner` | *Remove (sunsetted)* | Phase 65 sunset, merged into Opportunities |
| Advisor | `advisor` | *Remove (sunsetted)* | Phase 65 sunset, merged into Opportunities |
| Goalposts | `goalposts` | *Remove (sunsetted)* | Phase 65 sunset |
| Roadmap | `roadmap` | *Remove (no content)* | Registered with no content wired |
| Opportunities | `opportunities` | Opportunities | Keep if it ships; currently devOnly and unseen |
| Deep Analysis | `deep-analysis` | Deep Analysis | Keep |

**Search flow consolidation:** The four-panel search flow (Search →
Retrieved Context → Context Assembler → Prompt Buffer) should be a
single "Search" surface with steps or panes, not four independent
panels. Linear's model of a single view with internal state is the
precedent; Sentry's widget-to-explorer drill-down is the interaction
model.

---

## 6. Open questions

### 6.1 Sentry's hybrid model: is it relevant to a single-user tool?

Sentry maintains both a fixed issue stream and configurable dashboards
because different teams in the same org need different cross-project
views. SourcePrep is primarily a single-developer or small-team tool.
**Could not determine** whether SourcePrep's users have
Sentry-like multi-project monitoring needs that would justify a
configurable dashboard alongside a fixed monitor view. R3 (task model)
should answer this.

### 6.2 Datadog's Powerpacks: does the pack model work for non-metrics data?

Datadog's Powerpacks encode monitoring best practices for
infrastructure metrics. SourcePrep's panels are a mix of status,
search, and configuration — not homogeneous metric widgets.
**Could not determine** whether the pack model transfers cleanly.
**[Inference:** the grouping principle transfers even if the widget
types differ — "Index Health" as a pack of status + graph scope +
enrichment progress is conceptually identical to Datadog's "Kubernetes
Pods Overview" pack.]**

### 6.3 Linear's dashboards: adoption data

Linear reports that "the median workspace creates just two dashboards,
and adoption drops off quickly beyond that." **Could not determine**
whether this is because dashboards are new (launched July 2025) or
because users genuinely prefer the fixed views. If the latter, it
supports the hypothesis that opinionated IA reduces the need for
configurable dashboards even in a product that offers them.

### 6.4 VS Code compact density: shipping status

The `window.density.layout: "compact"` setting was added in PR #332330
(2025) but appears to be part of the "Modern UI" feature flag.
**Could not determine** whether it has shipped to stable or is still
behind a flag. The principle (density as a separate axis) is valid
regardless of shipping status.

### 6.5 Raycast's 50ms constraint: is it relevant to a web dashboard?

Raycast's 50ms launch constraint is a native-app performance budget.
SourcePrep's dashboard is a web application with ~20 concurrent
polling hooks. **Could not determine** whether a similar speed budget
is achievable or necessary. The evidence pack (§8) notes that
performance was not measured. R4 (layout engine) may address this.

### 6.6 PostHog's scene layout: is the collapsible side panel pattern transferable?

PostHog's 2025 "scene layout" overhaul (PR #34504) introduced a
collapsible side panel that portals content from the scene, with
responsive behavior at >1300px. **Could not determine** from public
sources whether this pattern improved user outcomes or was
aesthetically motivated. The structural idea (a side panel that
appears on demand for detail, leaving the main view uncluttered) is
relevant to SourcePrep's details overlay pattern, but the
implementation quality could not be assessed.

---

## Appendix: Source inventory

| Source | Type | Date accessed |
|---|---|---|
| Sourcegraph handbook — design guidelines | Design system docs | 2026-09-04 |
| Sourcegraph changelog — "Svelte UI refresh" | Product blog | 2025 (publication) |
| Sourcegraph changelog — "A rebuilt Sourcegraph UI" | Product blog | 2025 (publication) |
| Sourcegraph blog — "Meet the new Sourcegraph UI" | Product blog | 2023 (publication) |
| Linear blog — "How we redesigned the Linear UI" | Design post-mortem | 2024 (publication) |
| Linear blog — "A calmer interface for a product in motion" | Design refresh | 2025 (publication) |
| Linear blog — "Dashboards best practices" | Product guidance | 2025 (publication) |
| Linear docs — "Dashboards" | Product docs | 2026-09-04 |
| ideaplan.io — "Linear: How Opinionated Design Beat Feature Parity" | Case study | 2025 (publication) |
| buildorbit.studio — "How Linear Built a $1.25B Product by Saying No" | Case study | 2025 (publication) |
| Sentry docs — "Dashboards", "Custom dashboards", "Widget Builder" | Product docs | 2026-09-04 |
| Grafana docs — "Dashboards", "Canvas" | Product docs | 2026-09-04 |
| Grafana blog — "Canvas panel in Grafana" | Product blog | 2024 (publication) |
| Grafana blog — "Interactive Learning" | Product blog | 2024 (publication) |
| Grafana blog — "AI for Grafana onboarding" | Product blog | 2024 (publication) |
| Grafana GitHub issues — #63175, #62493, #58218 | Engineering | 2024-2025 |
| Grafana GitHub PR — #92797 (DashboardScene multi-layout) | Engineering | 2024 (publication) |
| Datadog docs — "Dashboards", "Configure" | Product docs | 2026-09-04 |
| Datadog blog — "Powerpacks" | Product blog | 2024 (publication) |
| Datadog GitHub — "effective-dashboards" guidelines | Engineering guide | 2026-09-04 |
| Vercel blog — "Dashboard redesign" | Product blog | 2023 (publication) |
| Vercel changelog — "Redesigned Deployments List" | Changelog | 2024 (publication) |
| Vercel changelog — "Find deployments faster with redesigned filters" | Changelog | 2025 (publication) |
| Vercel docs — "Managing Deployments" | Product docs | 2026-09-04 |
| PostHog blog — "Redesigned nav menu" | Product blog | 2025 (publication) |
| PostHog GitHub PRs — #29689, #29899, #34504 | Engineering | 2025 (publication) |
| PostHog changelog — "Array 1.30.0" (Lemonade redesign) | Changelog | 2022 (publication) |
| Honeycomb docs — "Boards", "Manage Boards", "Query" | Product docs | 2026-09-04 |
| Honeycomb blog — "Dashboards or Launchpads" | Engineering blog | 2026-09-04 |
| Honeycomb blog — "Design as Infrastructure" | Design system blog | 2026-09-04 |
| Raycast docs — "User Interface" | Developer docs | 2026-09-04 |
| blakecrosley.com — "Raycast: The Art of Productivity UI" | Design analysis | 2025 (publication) |
| shadcn.io — Raycast Design System | Design system spec | 2026-09-04 |
| aiskill.market — "Dev Tool Design Systems" | Design analysis | 2025 (publication) |
| GitHub blog — "Improving navigation for GitHub Actions" | Product blog | 2024 (publication) |
| GitHub docs — "Using workflow run logs" | Product docs | 2026-09-04 |
| GitHub changelog — "The Actions Tab Gets a New Look" | Changelog | 2019 (publication) |
| Netlify docs — "Monitor builds", "Status badges" | Product docs | 2026-09-04 |
| VS Code GitHub PR — microsoft/vscode#332330 | Engineering | 2025 (publication) |
| VS Code GitHub issue — microsoft/vscode#325759 | Engineering | 2025 (publication) |
| VS Code docs — "Extension guidelines" | Developer docs | 2026-09-04 |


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

### Specific to R1

- Your teardown of arrangeable-vs-fixed is now **explanatory rather than
  decisive** — the decision is made. The part that stays fully live is
  the **substitution question**: what did products that removed
  arrangement give power users instead (saved views, pinning, filters,
  per-route defaults)? If that is thin in the current draft, it is the
  highest-value thing you could add.
- Your naming precedents remain fully in scope. The four `Knowledge *`
  and three graph panels still need resolving, and `D1` was told to
  produce a rename table.

### Note

This document was accidentally included in commit `a07e2215`, whose
message does not mention it. No content was altered — only the commit
attribution is misleading. Flagged for the record.

### Content review — 2026-09-04

**Verdict: accept.** Well structured, and §2.4 ("evidence against the
hypothesis") is the mark of honest work — you argued against your own
thesis before concluding. The eight patterns and four anti-patterns are
concrete enough for `D1` to cite.

- **Highest-value section for `D1`:** §3.8 (VS Code: compact density as
  a *separate axis*) and §3.4 (Vercel: status-first overview). Both bear
  directly on the Standard/Compact split, which is now a settled product
  decision rather than an open question.
- **§5 naming precedents** are the deliverable `D1` was explicitly told
  to produce a rename table from. Make sure it resolves all four
  `Knowledge *` and all three graph panels by name.
- **One inherited error:** your disposition table lists `roadmap` as
  *"Remove (no content)"*. That came from the baseline claim retracted
  above — `roadmap` **is** wired. Its case for removal rests on being
  `devOnly`, unshipped and unfinished, not on missing content. Please
  correct the stated reason; the verdict may well stand.
