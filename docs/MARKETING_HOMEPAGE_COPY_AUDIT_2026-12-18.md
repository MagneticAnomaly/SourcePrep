# Marketing homepage copy audit (2026-12-18)

## Scope and constraints

This audit covers the SourcePrep marketing homepage (`websites/apps/marketing`) and shared site footer (`packages/ui/src/components/site/SiteFooter.tsx`). The hero component (`packages/ui/src/components/marketing/heroes/yale.tsx`) and broadsheet layout, spacing, and collapsible drawer mechanics stay unchanged.

## Hero freeze and footer restoration

- Hero (`packages/ui/src/components/marketing/heroes/yale.tsx`, line 22): frozen without edits at `"Give your AI access to the epistemic context it needs to understand your codebase."`
- Footer (`packages/ui/src/components/site/SiteFooter.tsx`, line 82): restored verbatim from `"Local code graph, semantic search, and project memory for AI coding tools."` (introduced in `70b13a525`) back to `"Give your AI access to the epistemic context it needs to understand your codebase."` so the footer tagline matches the frozen hero headline.

## Cross-section overlap resolution

Before locking the final copy, four concepts were assigned to single owning chapters:

- `SQLite`: kept to two natural mentions, Section 03 (`Persistent Agent Memory`) and Section 04 (`GET STARTED` note), removed from Section 04 `techNote`, `calloutNote`, and `llmChoice.summary`.
- `Ollama / BYOK`: owned by Section 04; removed from Section 03 `techNote`.
- `stdio / SSE`: owned by Section 02; removed from Section 04 `techNote`.
- `[STALE]`: owned by Section 03; removed from Section 02 Beat 2, which also conflicted with the Save-button 405 flow in `packages/ui/src/components/console/demo-scripts.ts`.

---

## Section 01: 01 CODE GRAPH

### Goal

Contrast flat text search (`grep`) with SourcePrep's local Rust and Tree-sitter symbol and call graph (8 AST languages plus Markdown), then show in `QueryContextLedger` how returning top hits verbatim alongside caller and neighbor signatures bounds prompt size as repositories grow.

### Keep-vs-revise breakdown

| Location | Field or element | Original copy | Verdict | Reason |
|---|---|---|---|---|
| `broadsheetContent.ts` | `mechanism.kicker` | `CODE GRAPH` | KEEP | Matches `#code-graph` nav anchor and section topic. |
| `broadsheetContent.ts` | `mechanism.headline` | `Run prep before grep.` | KEEP | Locked developer imperative. |
| `broadsheetContent.ts` | `mechanism.lead` | `Grep matches strings one file at a time. SourcePrep maps how your files, symbols, and call chains connect.` | REVISE | Grep searches across files line by line without following imports or callers; clarify that contrast. |
| `broadsheetContent.ts` | `mechanism.techNote` | `Rust + Tree-sitter AST across 8 languages and Markdown` | KEEP | Accurate parser and language count. |
| `broadsheetContent.ts` | `mechanism.techLinks[0]` | `Code Graph docs` (`/how-it-works/code-graph`) | KEEP | Live docs route, consistent with Section 02. |
| `broadsheetContent.ts` | `mechanism.calloutLabel` | `CODE PARSER` | REVISE | Generic label paired with a callout that repeats `techNote`. |
| `broadsheetContent.ts` | `mechanism.calloutValue` | `8 langs` | REVISE | Drops Markdown on mobile (`EpistemicLens.tsx:20`) and duplicates `techNote`. |
| `broadsheetContent.ts` | `mechanism.calloutNote` | `Rust + Tree-sitter AST + Markdown` | REVISE | Verbatim duplicate of `techNote` in the same header row. |
| `broadsheetContent.ts` | `mechanism.ledgerLinks` | `Smart Search`, `Context Compression` | KEEP | Both docs routes exist and match the ledger controls. |
| `EpistemicLens.tsx` | Mobile `openLabel` / `closeLabel` | `Compare query token usage` / `Hide token comparison` | REVISE | `query token usage` reads like API billing rather than prompt size. |
| `contextVizData.ts` | `QUERY_CONTEXT_META.kicker` | `EXPECTED CONTEXT` | REVISE | Statistical phrasing that does not state what the chart compares. |
| `QueryContextLedger.tsx` | Wrapper `aria-label` | `Expected codebase context per coding query across repository sizes` | REVISE | Uses `Expected` from the old kicker; update to match the revised kicker. |
| `contextVizData.ts` | `QUERY_CONTEXT_META.description` | `Codebase tokens pulled into a cross-file prompt as repositories grow — isolating only what SourcePrep compresses.` | REVISE | `isolating only what SourcePrep compresses` is benchmark jargon and uses an em dash. |
| `contextVizData.ts` | `legend.naive` | `Whole-file reads & grep` | KEEP | Matches row label. |
| `contextVizData.ts` | `legend.direct` | `Direct hits + repo map` | KEEP | Matches `prepDetail` breakdown. |
| `contextVizData.ts` | `legend.signatures` | `Caller & neighbor signatures (LOD)` | REVISE | Unexplained `(LOD)` acronym on the homepage. |
| `QueryContextLedger.tsx` | Column headers | `Example codebases` / `Prompt reduction` | KEEP | Clear column labels with honest archetype framing. |
| `QueryContextLedger.tsx` | Row prefix and bar labels | `Example:`, `Whole-file reads`, `SourcePrep` | KEEP | Plain archetype and bar labels. |
| `QueryContextLedger.tsx` | Row `aria-label` | `Example codebase (...): whole-file reads ... versus SourcePrep ...` | KEEP | Accurate screen-reader summary. |
| `contextVizData.ts` | Row 1 (`desktop-utility`) | `Desktop utility`, `24 files · ~5K LOC`, `~88K repo tok`, `~38K tok`, `5 full files + docs`, `~3.4K tok`, `~1K map · 1 full file · 4 caller signatures`, `~11× less` | KEEP | Consistent math and wording. |
| `contextVizData.ts` | Row 2 (`fullstack-web`) | `Full-stack web app`, `99 files · ~55K LOC`, `~660K repo tok`, `~115K tok`, `11 files via grep fan-out`, `~6.8K tok`, `~1K map · 2 full files · 7 neighbor signatures`, `~17× less` | KEEP | Consistent math and wording. |
| `contextVizData.ts` | Row 3 (`massive-monorepo`) core metrics | `Massive monorepo`, `2,400+ files · ~650K LOC`, `~7.9M repo tok`, `~210K+ tok`, `~10.5K tok`, `~20× less` | KEEP | Consistent math. |
| `contextVizData.ts` | Row 3 `naiveDetail` | `20+ hub files & grep dumps` | REVISE | `hub files` is unexplained internal graph jargon. |
| `contextVizData.ts` | Row 3 `prepDetail` | `~1K map · 3 full files · 12+ symbol skeletons` | REVISE | `symbol skeletons` mixes jargon and cycles away from `signatures` used in Rows 1 and 2. |
| `contextVizData.ts` | `QUERY_CONTEXT_META.footnote` | `Measured on local indexes and client-tier MCP budgets (5K–12.5K tokens); host system prompts excluded.` | REVISE | `Measured on ... budgets` is awkward grammar, and `client-tier` is internal jargon. |

### Five alternate copy sets (author #19)

#### Set 1: Structural graph mechanics (definitions, references, and imports)

- `lead`: `Grep matches text without following imports or callers. SourcePrep maps definitions, references, and call chains into a local graph.`
- `calloutLabel` / `calloutValue` / `calloutNote`: `STRUCTURE` / `AST Graph` / `Definitions, references & imports`
- `openLabel` / `closeLabel`: `Compare prompt size vs. grep` / `Hide prompt comparison`
- `QUERY_CONTEXT_META.kicker`: `PROMPT SIZE PER TASK`
- `QueryContextLedger` `aria-label`: `Prompt context size per coding task across repository sizes`
- `QUERY_CONTEXT_META.description`: `Tokens added to a cross-file prompt as a repository grows, comparing whole-file grep reads against SourcePrep context.`
- `legend.signatures`: `Caller & neighbor signatures`
- `Row 3 naiveDetail`: `20+ full files via grep`
- `Row 3 prepDetail`: `~1K map · 3 full files · 12+ symbol signatures`
- `footnote`: `Measured on three local indexes under 5K–12.5K per-query MCP budgets, excluding host system prompts.`

#### Set 2: Local index and budget control

- `lead`: `Grep returns flat text matches that force agents to open whole files. SourcePrep traces callers and imports first, returning full source only where it matters.`
- `calloutLabel` / `calloutValue` / `calloutNote`: `LOCAL STORE` / `SQLite` / `Symbols, call graph & embeddings`
- `openLabel` / `closeLabel`: `See prompt savings vs. grep` / `Hide prompt savings`
- `QUERY_CONTEXT_META.kicker`: `CONTEXT PER QUERY`
- `QueryContextLedger` `aria-label`: `Codebase context per query across repository sizes`
- `QUERY_CONTEXT_META.description`: `Context tokens pulled into a multi-file coding task as repo size grows, comparing raw grep reads with graph-selected slices.`
- `legend.signatures`: `Caller & neighbor signatures only`
- `Row 3 naiveDetail`: `20+ full files & grep matches`
- `Row 3 prepDetail`: `~1K map · 3 full files · 12+ neighbor signatures`
- `footnote`: `Measured on local test indexes using 5K–12.5K token MCP query budgets. Host system prompts excluded.`

#### Set 3: Hybrid retrieval (graph + vector)

- `lead`: `Grep finds strings but misses how symbols depend on each other across files. SourcePrep maps imports, definitions, and call chains before your agent reads code.`
- `calloutLabel` / `calloutValue` / `calloutNote`: `RETRIEVAL` / `Graph + Vec` / `Structural edges + semantic hits`
- `openLabel` / `closeLabel`: `Compare context vs. grep` / `Hide comparison`
- `QUERY_CONTEXT_META.kicker`: `PROMPT CONTEXT BUDGET`
- `QueryContextLedger` `aria-label`: `Prompt context budget per coding query across repository sizes`
- `QUERY_CONTEXT_META.description`: `How many codebase tokens a cross-file question pulls into your prompt when an agent reads grep matches vs. graph results.`
- `legend.signatures`: `Signatures for callers & neighbors`
- `Row 3 naiveDetail`: `20+ core files via grep`
- `Row 3 prepDetail`: `~1K map · 3 full files · 12+ caller signatures`
- `footnote`: `Measured on local repositories across 5K–12.5K per-query MCP token limits; system prompts excluded.`

#### Set 4: Terse broadsheet editorial

- `lead`: `Grep finds isolated lines of text. SourcePrep maps imports, symbol definitions, and call chains into a local dependency graph.`
- `calloutLabel` / `calloutValue` / `calloutNote`: `CONTEXT` / `Full + Sig` / `Top files verbatim, callers as signatures`
- `openLabel` / `closeLabel`: `Show grep vs. SourcePrep tokens` / `Hide token ledger`
- `QUERY_CONTEXT_META.kicker`: `TOKENS PER QUESTION`
- `QueryContextLedger` `aria-label`: `Tokens per coding question across repository sizes`
- `QUERY_CONTEXT_META.description`: `Codebase tokens added per cross-file question as repos scale. SourcePrep keeps top hits full and sends signatures for callers.`
- `legend.signatures`: `Caller & neighbor signatures`
- `Row 3 naiveDetail`: `20+ files pulled via grep`
- `Row 3 prepDetail`: `~1K map · 3 full files · 12+ symbol signatures`
- `footnote`: `Measured on local indexes with 5K–12.5K MCP query budgets; host system prompts excluded.`

#### Set 5: Agent handoff framing

- `lead`: `Text search leaves your agent guessing which files matter and reading entire modules. SourcePrep maps your symbol graph first so queries return targeted code and caller signatures.`
- `calloutLabel` / `calloutValue` / `calloutNote`: `GRAPH SCOPE` / `Cross-file` / `Definitions, callers & imports`
- `openLabel` / `closeLabel`: `Compare grep vs. SourcePrep context` / `Hide context comparison`
- `QUERY_CONTEXT_META.kicker`: `CONTEXT PER QUESTION`
- `QueryContextLedger` `aria-label`: `Context per coding question across repository sizes`
- `QUERY_CONTEXT_META.description`: `Tokens sent per cross-file question across three repository sizes, comparing whole-file grep reads with SourcePrep graph retrieval.`
- `legend.signatures`: `Caller & neighbor signatures`
- `Row 3 naiveDetail`: `20+ full files & grep output`
- `Row 3 prepDetail`: `~1K map · 3 full files · 12+ neighbor signatures`
- `footnote`: `Measured on local indexes under 5K–12.5K token MCP query budgets, excluding host system prompts.`

### Editorial review notes and locked selection (#21)

- Set 1 removes the `techNote` / `callout` duplicate by pairing the Tree-sitter parser note with the graph's three edge types (`Definitions, references & imports`), keeps `AST Graph` legible standalone on mobile, avoids `SQLite` overlap with Section 04 (Set 2) and `Vector + Graph` repetition from the hero (Set 3), avoids cryptic mobile shorthand like `Full + Sig` (Set 4), and avoids a heavy 28-word lead (Set 5).
- Editorial tightening from `#21`: change Set 1's `footnote` from `"Measured on three local indexes..."` to `"Measured on local indexes under 5K–12.5K per-query MCP budgets, excluding host system prompts."` so it does not imply only three indexes exist.
- Locked choice: **Set 1 with the tightened footnote**.

---

## Section 02: 02 BACKGROUND MCP

### Goal

Show that SourcePrep requires no new CLI habits: once connected over MCP, a developer prompts their AI normally and the client pulls connected files and call paths in the background.

### Demo ground truth

In `packages/ui/src/components/console/demo-scripts.ts` (commit `a511132cd`), `claudeDesktopDemo` runs the Save-button bug scenario rather than `verify_webhook_token`:
1. User asks why the Save button on the settings page spins without persisting.
2. Claude calls `prep` (`Prep: Codebase Context`) and reads `api/settings_router.py` and `services/settings_service.py`.
3. Claude calls `prep_search` (`Prep: Code Search`, `query: "settings save flow"`) and reads `components/settings/save_button.tsx`.
4. Claude finds a missing `PUT /api/settings` handler on `settings_router.py` and adds it.

The original Beat 2 copy (`Agent checks blast radius & memory` / `Traces indirect callers, re-exports, and file-linked [STALE] observations before editing.`) came from an earlier script (`0b073df2d`), contradicted the live animation beside it, and duplicated `[STALE]` from Section 03.

### Keep-vs-revise breakdown

| Location | Field or element | Original copy | Verdict | Reason |
|---|---|---|---|---|
| `broadsheetContent.ts` | `diagnosticSuite.kicker` | `BACKGROUND MCP` | KEEP | Matches `#background-mcp` nav anchor and section framing. |
| `broadsheetContent.ts` | `diagnosticSuite.headline` | `Your AI queries SourcePrep automatically over MCP.` | REVISE | Repeats `queries SourcePrep automatically` verbatim in `lead`. |
| `broadsheetContent.ts` | `diagnosticSuite.lead` | `Connect once. As you work in Claude, Codex, or Cursor, your agent queries SourcePrep automatically.` | REVISE | Duplicates `headline`; `Claude, Codex, or Cursor` also repeated in Beat 1. |
| `broadsheetContent.ts` | `diagnosticSuite.techNote` | `Local MCP server (stdio / SSE) · never edits source files` | KEEP | Concrete transport and read-only boundary. |
| `broadsheetContent.ts` | `diagnosticSuite.techLinks[0]` | `MCP docs` (`/mcp`) | KEEP | Direct route label. |
| `broadsheetContent.ts` | `calloutLabel` / `calloutValue` / `calloutNote` | `INTERFACE` / `MCP` / `Local stdio or SSE server` | KEEP | Matches the callout layout in Sections 01 and 03. |
| `DiagnosticWorkbench.tsx` | Mobile `openLabel` / `closeLabel` | `Watch Claude Desktop demo` / `Hide Claude Desktop demo` | KEEP | Accurate mobile drawer labels. |
| `broadsheetContent.ts` | `diagnosticSuite.railHeader` | `TYPICAL REQUEST` | REVISE | Only Beat 1 is a request; Beats 2 and 3 cover the agent lookup and returned context. |
| `broadsheetContent.ts` | `beats[0].title` | `Ask in your AI tool` | REVISE | Grammar does not match Beats 2 and 3; align into a numbered sequence. |
| `broadsheetContent.ts` | `beats[0].body` | `Ask a refactor or debugging question in Claude, Codex, or Cursor.` | REVISE | Repeats `Claude, Codex, or Cursor` from `lead`. |
| `broadsheetContent.ts` | `beats[1].title` | `Agent checks blast radius & memory` | REVISE | Does not match `claudeDesktopDemo` (`prep` + `prep_search`, no memory call). |
| `broadsheetContent.ts` | `beats[1].body` | `Traces indirect callers, re-exports, and file-linked [STALE] observations before editing.` | REVISE | Orphaned from the `verify_webhook_token` demo and overlaps Section 03's `[STALE]`. |
| `broadsheetContent.ts` | `beats[2].title` | `Budgeted to your client` | REVISE | Passive fragment mismatched with Beats 1 and 2. |
| `broadsheetContent.ts` | `beats[2].body` | `Returns connected files, signatures, and constraints sized to the task and model window.` | REVISE | Align with the 3-step actor sequence and the Save-button demo. |
| `broadsheetContent.ts` | `diagnosticSuite.railLink` | `Context Assembly docs` (`/how-it-works/context`) | KEEP | Direct docs link. |

### Five alternate copy sets (author #18)

#### Set 1: Zero-habit-change workflow (actor -> action sequence)

- `headline`: `Your AI queries the code graph while you work.`
- `lead`: `Connect once over MCP. Ask a normal question in Claude, Codex, or Cursor, and your agent pulls the relevant files and call paths on its own.`
- `railHeader`: `HOW ONE REQUEST RUNS`
- `beats[0]`: `1. You ask in plain English` / `Describe a bug or refactor in your client the same way you already prompt.`
- `beats[1]`: `2. Your agent queries the graph` / `In the background, your client calls SourcePrep to trace UI components and backend handlers.`
- `beats[2]`: `3. SourcePrep returns exact context` / `Connected files, routes, and symbol signatures land in the prompt window sized to the task.`

#### Set 2: Cross-stack demo-anchored (symptom to root cause)

- `headline`: `One MCP connection gives every prompt full-repo context.`
- `lead`: `When a bug spans frontend components and backend routes, your AI checks SourcePrep in the background before it guesses.`
- `railHeader`: `INSIDE A BACKGROUND LOOKUP`
- `beats[0]`: `You describe the symptom` / `Ask why a save button spins forever, or where a handler lives, right in your AI client.`
- `beats[1]`: `Your AI traces the flow` / `It calls SourcePrep's context and search tools to link the UI trigger to the API router.`
- `beats[2]`: `SourcePrep trims to fit` / `Only the matching routes, callers, and signatures enter the context window.`

#### Set 3: Anti-friction ("Stop pasting files")

- `headline`: `Stop pasting files into chat.`
- `lead`: `Wire SourcePrep into your AI client once. Whenever a task needs codebase context, the agent fetches the right symbols over MCP.`
- `railHeader`: `THREE-STEP TURN`
- `beats[0]`: `1. You ask the question` / `Prompt about a broken flow, a missing route, or a refactor inside Claude, Codex, or Cursor.`
- `beats[1]`: `2. Your AI queries SourcePrep` / `The client maps project layout and traces how frontend and server modules connect.`
- `beats[2]`: `3. The model gets scoped files` / `SourcePrep passes back the relevant files and signatures within the token budget.`

#### Set 4: Invisible background infrastructure

- `headline`: `Codebase context without changing how you prompt.`
- `lead`: `Once connected, Claude, Codex, or Cursor treats SourcePrep as a read-only index and calls it whenever a task needs structural facts.`
- `railHeader`: `FROM PROMPT TO FIX`
- `beats[0]`: `You ask about a bug` / `State what is broken in plain language, like a settings form that hangs on save.`
- `beats[1]`: `Your client runs background lookups` / `The agent queries SourcePrep over local MCP to inspect routers, services, and UI handlers.`
- `beats[2]`: `The reply cites real files` / `Your AI grounds its fix in verified paths and routes instead of filename guesses.`

#### Set 5: Protocol-crisp editorial

- `headline`: `Turn normal prompts into structural code lookups.`
- `lead`: `Connect your client once over stdio or SSE. Behind each turn, SourcePrep supplies the connected files and call paths with no manual CLI steps.`
- `railHeader`: `WHAT ONE TURN LOOKS LIKE`
- `beats[0]`: `1. User asks in chat` / `Describe the symptom or change you want, from a spinning button to a handler refactor.`
- `beats[1]`: `2. Client calls SourcePrep MCP` / `The agent checks repository structure and traces the active flow across layers.`
- `beats[2]`: `3. Scoped context powers the fix` / `SourcePrep returns only the connected symbols and callers that fit the model window.`

### Editorial review notes and locked selection (#21)

- Set 1 flows from Section 01 (`code graph` in the headline), resolves both the headline/lead duplication and the `TYPICAL REQUEST` mismatch, stays in second person throughout, and matches `claudeDesktopDemo` (`UI components and backend handlers`) without tying the sidebar to a single UI control name like Set 2 (`save button spins forever`). Set 3 fits desktop chat better than CLI agents and repeats `files`, Set 4 echoes `never edits source files` with `read-only index`, and Set 5 shifts into third person in Beat 1 (`User asks`).
- Locked choice: **Set 1** (verbatim).

---

## Section 03: 03 DASHBOARD & MEMORY

### Goal

Show the human-facing control plane and cross-session memory layer: managing multiple repositories in one local dashboard, adjusting folder search weights, watching incremental file-watcher syncs, catching stale agent observations (`[STALE]`), and running architectural rules and blast-radius audit triage.

### Keep-vs-revise breakdown

| Location | Field or element | Original copy | Verdict | Reason |
|---|---|---|---|---|
| `broadsheetContent.ts` | `immuneSystem.kicker` | `DASHBOARD & MEMORY` | KEEP | Matches `#dashboard-memory` nav and both section halves. |
| `broadsheetContent.ts` | `immuneSystem.headline` | `Manage multiple repositories and keep agent memory current.` | KEEP | Clear, active, covers multi-repo control and memory freshness. |
| `broadsheetContent.ts` | `immuneSystem.lead` | `Add repos, tune Path Weights, and check index health in the local dashboard. The file watcher handles updates.` | REVISE | `Path Weights` is internal jargon without explaining folder search boosting/muting. |
| `broadsheetContent.ts` | `immuneSystem.techNote` | `Local/private LLMs (Ollama) or cloud/BYOK APIs (Ollama Cloud, Anthropic, OpenAI, Google) · Local code index` | REVISE | Duplicates Section 04 `llmChoice` and omits Section 03 mechanics (file watcher and enrichment). |
| `broadsheetContent.ts` | `techLinks[0]` | `Dashboard` (`/dashboard`) | KEEP | Clear label and target. |
| `broadsheetContent.ts` | `techLinks[1]` | `Path Weights` (`/guides/path-weights`) | REVISE | Replace internal jargon label with plain wording while keeping `href`. |
| `broadsheetContent.ts` | `techLinks[2]` | `Graph Enrichment` (`/how-it-works/graph-enrichment`) | KEEP | Matches dashboard panel and docs title. |
| `broadsheetContent.ts` | `calloutLabel` / `calloutValue` / `calloutNote` | `DRIFT CHECK` / `[STALE]` / `Flags observations when linked files change` | KEEP | Concrete artifact token and immediate explanation. |
| `broadsheetContent.ts` | `narrative[0]` | `Persistent Agent Memory` / `File-linked observations persist across sessions in SQLite and automatically flag [STALE] when a commit modifies those files.` | KEEP | Concrete mechanism and natural single `SQLite` mention. |
| `broadsheetContent.ts` | `narrative[1].heading` | `Concept System, Guardrails & Audit Enrichment` | REVISE | Three topics in one heading; `Concept System` is opaque internal jargon. |
| `broadsheetContent.ts` | `narrative[1].body` | `Attach testable architectural rules to code, and enrich ruff, semgrep, or CodeQL findings with blast-radius risk and SARIF output.` | REVISE | `SARIF output` is unexplained jargon and misses the plain outcome for linter triage. |
| `broadsheetContent.ts` | `deepDiveLinks[0].label` | `Context Scaling (1M–4M)` (`/how-it-works/graph-enrichment#context-scaling`) | REVISE | Unitless `1M–4M`; clarify `tokens` and model window. |
| `broadsheetContent.ts` | `deepDiveLinks[1].label` | `Concepts & MCP docs` (`/mcp`) | REVISE | Reintroduces `Concepts` jargon; relabel around rules and memory MCP tools. |
| `broadsheetContent.ts` | `deepDiveLinks[2]` | `Audit Enrichment docs` (`/guides/audit-enrichment`) | KEEP | Matches docs title. |
| `broadsheetContent.ts` | `dashboardTitle` | `Dashboard UI` | KEEP | Literal column header. |
| `broadsheetContent.ts` | `dashboardCaption` | `Multi-project index status, Path Weights, and graph enrichment in the local dashboard.` | REVISE | Overlaps `headline` and `lead`, repeats `Path Weights`, and ignores visible details in `og-image-dashboard.png`. |
| `broadsheetContent.ts` | `dashboardAlt` | `SourcePrep local dashboard showing multi-project index status, knowledge sources, and graph enrichment` | KEEP | Accurate alt text. |
| `MemorySystemPlate.tsx` | Mobile `openLabel` / `closeLabel` | `View dashboard & memory details` / `Hide dashboard & memory` | KEEP | Clear, parallel mobile labels. |

### Five alternate copy sets (author #20)

#### Set 1: Plain-spoken operator (direct and concrete)

- `lead`: `Add repositories, boost or mute folders in search, and check index health in the local dashboard while the file watcher syncs changes.`
- `techNote`: `Automatic file watcher · background graph enrichment · local code index`
- `techLinks[1].label`: `Folder & file weighting`
- `narrative[1].heading`: `Architectural Rules & Audit Triage`
- `narrative[1].body`: `Attach testable codebase rules to modules, and rank ruff, semgrep, or CodeQL findings by how many callers they affect.`
- `deepDiveLinks[0].label`: `Model window scaling (1M–4M tokens)`
- `deepDiveLinks[1].label`: `Rules & memory MCP tools`
- `dashboardCaption`: `Folder search weights (×0.6, ×1.0), Fast Sync and Deep Enrichment stages, stale file counts, and live process logs.`

#### Set 2: Freshness and trust first (state-integrity angle)

- `lead`: `Register repositories, prioritize which folders appear first in search, and watch incremental re-indexing run automatically as files change.`
- `techNote`: `File watcher + incremental local index · background enrichment queue`
- `techLinks[1].label`: `Search folder weights`
- `narrative[1].heading`: `Codebase Rules & Blast-Radius Audits`
- `narrative[1].body`: `Bind design constraints directly to code, and score ruff, semgrep, or CodeQL alerts by structural impact before an agent fixes them.`
- `deepDiveLinks[0].label`: `Enrichment scaling (1M–4M tokens)`
- `deepDiveLinks[1].label`: `Memory & audit MCP tools`
- `dashboardCaption`: `Knowledge Sources tree with per-folder weights, enrichment progress, traced vs. stale counts, and live console logs.`

#### Set 3: Control-plane and triage (governance angle)

- `lead`: `Steer what your agents see across projects. Set folder search priorities, inspect index health, and let the file watcher sync edits automatically.`
- `techNote`: `Local SQLite store · live file watcher · multi-stage enrichment`
- `techLinks[1].label`: `Search priority weights`
- `narrative[1].heading`: `Guardrails & Risk-Ranked Audits`
- `narrative[1].body`: `Record architectural rules alongside the files they govern, and prioritize ruff, semgrep, or CodeQL warnings by dependent count and hub risk.`
- `deepDiveLinks[0].label`: `1M–4M token window scaling`
- `deepDiveLinks[1].label`: `MCP tools reference`
- `dashboardCaption`: `Per-folder search multipliers (×0.6, ×1.0), Fast Sync and Deep Enrichment status, and repository trace coverage.`

#### Set 4: Minimalist / high-signal

- `lead`: `Add repos, weight key folders higher in search, and check index health locally. The file watcher updates on every save.`
- `techNote`: `File watcher · background enrichment · local index`
- `techLinks[1].label`: `Folder weighting`
- `narrative[1].heading`: `Guardrails & Risk Triage`
- `narrative[1].body`: `Link testable architecture rules to code, and rank ruff, semgrep, or CodeQL findings by structural blast radius.`
- `deepDiveLinks[0].label`: `Token scaling (1M–4M)`
- `deepDiveLinks[1].label`: `Rules & memory MCP docs`
- `dashboardCaption`: `Folder weights, Fast Sync and Deep Enrichment stages, stale file tracking, and process logs.`

#### Set 5: Workflow-aligned

- `lead`: `Choose which directories count most in search, monitor background enrichment, and keep each repo's index current via the file watcher.`
- `techNote`: `Automatic file watcher · background graph enrichment · local SQLite`
- `techLinks[1].label`: `Search weights`
- `narrative[1].heading`: `Rules, Guardrails & Risk Triage`
- `narrative[1].body`: `Verify architectural constraints against your codebase, and turn flat ruff, semgrep, or CodeQL reports into a blast-radius-ranked fix queue.`
- `deepDiveLinks[0].label`: `Window scaling (1M–4M tokens)`
- `deepDiveLinks[1].label`: `Memory & rules over MCP`
- `dashboardCaption`: `Live workspace view with folder search weights, file trace coverage, enrichment stages, and console logs.`

### Editorial review notes and locked selection (#21)

- Set 1 replaces internal jargon (`Path Weights`, `Concept System`, `SARIF`, unitless `1M–4M`) with plain descriptions (`boost or mute folders in search`, `by how many callers they affect`, `Model window scaling (1M–4M tokens)`). `og-image-dashboard.png` visually displays `×0.6`, `×1.0`, `FAST SYNC`, `DEEP ENRICHMENT`, `stale` counts, and `Process Logs`, so `dashboardCaption` maps directly to the screenshot without repeating `headline` or `lead`.
- `Architectural Rules & Audit Triage` was kept over Set 4's `Guardrails & Risk Triage` so the heading pairs directly with `Rules & memory MCP tools` and `Audit Enrichment docs`. Sets 3 and 5 repeat `SQLite` in `techNote` immediately above `narrative[0].body`.
- Locked choice: **Set 1** (verbatim).

---

## Section 04: 04 LLMS, MCP & INSTALL

### Goal

Close the broadsheet architecture narrative before the Get Started CTA strip and footer by answering runtime, model, and client questions: one Apache 2.0 local daemon on macOS or Windows (Linux planned), choice of local Ollama or cloud BYOK APIs (Ollama Cloud, Anthropic, OpenAI, Google), and 7 MCP tools shared across editors and CLI agents while indexes, embeddings, and project memory stay in local SQLite.

### Keep-vs-revise breakdown

| Location | Field or element | Original copy | Verdict | Reason |
|---|---|---|---|---|
| `broadsheetContent.ts` | `ecosystem.kicker` | `LLMS, MCP & INSTALL` | KEEP | Matches `#llms-mcp-install` and the chapter's three blocks. |
| `broadsheetContent.ts` | `ecosystem.headline` | `Connects to any MCP-compatible editor or CLI agent.` | REVISE | Covers only column 2 (MCP clients), overlaps Section 02, and omits LLM choice and local daemon. |
| `broadsheetContent.ts` | `ecosystem.lead` | `Run one local daemon on macOS or Windows (Linux planned). Connected tools share the same index.` | REVISE | Keep OS support; drop `Connected tools share the same index` (duplicated in `mcpClients.summary`). |
| `broadsheetContent.ts` | `ecosystem.techNote` | `Local SQLite storage · stdio / SSE MCP` | REVISE | `Local SQLite` repeats 4 times across Section 04, and `stdio / SSE` duplicates Section 02. |
| `broadsheetContent.ts` | `ecosystem.techLinks[0]` | `IDE & CLI setup docs` (`/mcp`) | KEEP | Clear label and target. |
| `broadsheetContent.ts` | `calloutLabel` / `calloutValue` | `LICENSE` / `Apache 2.0` | KEEP | Concise label and trust signal. |
| `broadsheetContent.ts` | `ecosystem.calloutNote` | `Open source · Local SQLite` | REVISE | `Local SQLite` is unrelated to `LICENSE` and repeats the storage detail. |
| `ProtocolMatrix.tsx` | Mobile `openLabel` / `closeLabel` | `See LLM options & supported editors` / `Hide LLM & editor details` | REVISE | `editors` omits CLI agents (Claude Code, OpenAI Codex). |
| `broadsheetContent.ts` | `llmChoice.badge` | `Model choice` | KEEP | Concise column label. |
| `broadsheetContent.ts` | `llmChoice.title` | `Local/private or cloud/BYOK LLMs` | REVISE | Slash-heavy spec shorthand. |
| `broadsheetContent.ts` | `llmChoice.summary` | `Run completely privately on local Ollama models, or bring your own API keys for Ollama Cloud, Anthropic, OpenAI, or Google. Your code index and SQLite store stay on your machine.` | REVISE | `completely` is filler, and the `SQLite store` sentence duplicates `dispatchNote`. |
| `broadsheetContent.ts` | `mcpClients.badge` | `MCP standard` | KEEP | Pairs with `Model choice`. |
| `broadsheetContent.ts` | `mcpClients.title` | `One MCP server across your editors` | REVISE | `editors` omits CLI tools and overlaps Section 02. |
| `broadsheetContent.ts` | `mcpClients.summary` | `Connect Claude Code, OpenAI Codex, Cursor, Antigravity, Devin Desktop, VS Code + Copilot, and any MCP-compatible tool to the same local daemon and shared index.` | REVISE | Tighten to remove restatement of `lead` while keeping all six named clients. |
| `broadsheetContent.ts` | `mcpClients.link` | `MCP setup guides` (`/mcp`) | KEEP | Clear link label. |
| `broadsheetContent.ts` | `dispatchLabel` | `GET STARTED` | KEEP | Matches hero CTA column label. |
| `broadsheetContent.ts` | `dispatchNote` | `Indexes, embeddings, and observations stay in local SQLite on your machine.` | REVISE | Best single placement for `local SQLite` beside the CTA; clarify `observations` as `project memory`. |
| `ProtocolMatrix.tsx` | CTA buttons and secondary links | `Request Beta Access` / `Download SourcePrep`, `MCP Setup Docs`, `FAQ →`, `How it works →`, `Compare →`, `GitHub Discussions →` | KEEP | Clear action buttons and navigation paths. |

### Five alternate copy sets (author #17)

#### Set 1: Architectural thesis (local daemon for models and clients)

- `headline`: `One local daemon for your models and every AI client.`
- `lead`: `Install on macOS or Windows (Linux planned). Choose how models run and connect every coding tool you use.`
- `techNote`: `7 MCP tools · Ollama or BYOK · Single background daemon`
- `calloutNote`: `Open source · Runs locally`
- `openLabel` / `closeLabel`: `See LLM options & MCP clients` / `Hide LLM & client details`
- `llmChoice.title`: `Local Ollama or your own API keys`
- `llmChoice.summary`: `Run privately on local Ollama models, or bring your own API keys for Ollama Cloud, Anthropic, OpenAI, or Google.`
- `mcpClients.title`: `One server across your editors and CLIs`
- `mcpClients.summary`: `Connect Claude Code, OpenAI Codex, Cursor, Antigravity, Devin Desktop, VS Code + Copilot, and any MCP-compatible tool to the same local index.`
- `dispatchNote`: `Code indexes, embeddings, and project memory stay in local SQLite on your machine.`

#### Set 2: Local-first ownership

- `headline`: `Run the index locally with the models and editors you already use.`
- `lead`: `SourcePrep runs as a single daemon on macOS or Windows (Linux planned), separating where your index lives from which LLM or client queries it.`
- `techNote`: `7 MCP tools · Background daemon · Local index`
- `calloutNote`: `Open source · Self-hosted`
- `openLabel` / `closeLabel`: `See model providers & MCP clients` / `Hide model & client details`
- `llmChoice.title`: `Private local models or cloud BYOK`
- `llmChoice.summary`: `Use local Ollama when code cannot leave your laptop, or plug in your own API keys for Ollama Cloud, Anthropic, OpenAI, or Google.`
- `mcpClients.title`: `Every MCP client on one shared index`
- `mcpClients.summary`: `Wire Claude Code, OpenAI Codex, Cursor, Antigravity, Devin Desktop, VS Code + Copilot, or any MCP-compatible client into one local daemon.`
- `dispatchNote`: `Indexes, embeddings, and agent memory live in a single local SQLite file.`

#### Set 3: Portability and zero re-indexing

- `headline`: `Install once and use it from every AI coding tool.`
- `lead`: `One background daemon serves macOS and Windows (Linux planned), so switching between editors or models never means re-indexing your repos.`
- `techNote`: `7 MCP tools · Single daemon · Zero re-indexing across tools`
- `calloutNote`: `Open source · Permissive license`
- `openLabel` / `closeLabel`: `See supported LLMs & MCP clients` / `Hide LLM & client details`
- `llmChoice.title`: `Switch between local Ollama and cloud APIs`
- `llmChoice.summary`: `Pair the graph with local Ollama models for offline work, or supply your own keys for Ollama Cloud, Anthropic, OpenAI, or Google.`
- `mcpClients.title`: `Shared context for editors and CLI agents`
- `mcpClients.summary`: `Claude Code, OpenAI Codex, Cursor, Antigravity, Devin Desktop, VS Code + Copilot, and other MCP clients all query the same local daemon.`
- `dispatchNote`: `Your index, embeddings, and memory stay on disk in local SQLite.`

#### Set 4: Ultra-lean spec editorial

- `headline`: `One local server for your LLMs and coding agents.`
- `lead`: `Runs on macOS and Windows (Linux planned). Pick local or cloud models, then attach any MCP client.`
- `techNote`: `7 MCP tools · Apache-2.0 daemon · Ollama or BYOK`
- `calloutNote`: `Open source · Local daemon`
- `openLabel` / `closeLabel`: `See LLM & MCP client support` / `Hide LLM & client support`
- `llmChoice.title`: `Local Ollama or cloud BYOK`
- `llmChoice.summary`: `Run inference locally via Ollama, or connect your own keys for Ollama Cloud, Anthropic, OpenAI, or Google.`
- `mcpClients.title`: `One daemon across editors and CLIs`
- `mcpClients.summary`: `Works with Claude Code, OpenAI Codex, Cursor, Antigravity, Devin Desktop, VS Code + Copilot, and any tool that speaks MCP.`
- `dispatchNote`: `Indexes, embeddings, and memory stay in local SQLite on your machine.`

#### Set 5: Action / deployment ready

- `headline`: `Bring your own LLM and connect your existing AI tools.`
- `lead`: `Deploy one local daemon on macOS or Windows (Linux planned) to share a single codebase index across your models and clients.`
- `techNote`: `7 MCP tools · Local SQLite · Ollama or BYOK`
- `calloutNote`: `Open source · Self-hosted`
- `openLabel` / `closeLabel`: `See LLM options & supported clients` / `Hide LLM & client details`
- `llmChoice.title`: `Run local Ollama or bring your own API key`
- `llmChoice.summary`: `Enrich your graph with local Ollama models, or connect Ollama Cloud, Anthropic, OpenAI, or Google using your own API keys.`
- `mcpClients.title`: `Supported editors and CLI agents`
- `mcpClients.summary`: `Point Claude Code, OpenAI Codex, Cursor, Antigravity, Devin Desktop, VS Code + Copilot, or any MCP-compatible client at the same daemon.`
- `dispatchNote`: `Your code index, embeddings, and agent memory stay on your machine.`

### Editorial review notes and locked selection (#21)

- Set 1 states the full section scope in the headline (`models and every AI client`), surfaces `7 MCP tools`, limits `local SQLite` to the single risk-reversal line next to the CTA, and replaces `editors` with `editors and CLIs` and `MCP clients`.
- Editorial tightenings from `#21`:
  - `lead`: shorten `"connect every coding tool you use"` to `"connect your coding tools"` to remove the echo with `"every AI client"` in `headline`.
  - `techNote`: change `"7 MCP tools · Ollama or BYOK · Single background daemon"` to `"7 MCP tools · Local Ollama or cloud BYOK"` to avoid repeating `daemon` below `headline` and `Runs locally` in `calloutNote`.
- Locked choice: **Set 1 with the tightened `lead` and `techNote`**.

---

## Pass 2 cleanup (2026-12-18)

The hero (`packages/ui/src/components/marketing/heroes/yale.tsx`) and footer (`packages/ui/src/components/site/SiteFooter.tsx`) were left unchanged.

* Removed four redundant header bars and one row prefix: `diagnosticSuite.railHeader` ("HOW ONE REQUEST RUNS") in `DiagnosticWorkbench.tsx`, `immuneSystem.dashboardTitle` ("Dashboard UI") in `MemorySystemPlate.tsx`, `ecosystem.llmChoice.badge` ("Model choice") and `ecosystem.mcpClients.badge` ("MCP standard") in `ProtocolMatrix.tsx`, and the `Example:` span in `QueryContextLedger.tsx` (all four object fields were also removed from `broadsheetContent.ts`).
* Trimmed filler words and shorthand in `broadsheetContent.ts`: updated Beat 1 to `"1. Use your agent as usual"` and `"Describe a bug or new feature in your client."`, and cut redundant modifiers (`once`, `normal`, `on its own`, `In the background,`, `Automatic`, `automatically`, `every`, `privately`, `bring your own`, and repeated `local`).
* Replaced the `, comparing ...` participial clause in `QUERY_CONTEXT_META.description` (`contextVizData.ts`) with a colon, and rewrote the screen-reader paragraph in `page.tsx` to drop `local/private` and `BYOK`.
* Converted the two left-column titles in `MemorySystemPlate.tsx` from styled `<div>` tags to `<h3>` headings matching Sections 01 and 04, set `first:pt-0` on beats in `DiagnosticWorkbench.tsx`, set `mt-0` on both `<h3>` elements and `mt-16` on the Get Started strip in `ProtocolMatrix.tsx`, and set body paragraphs in both components to `text-text-muted`.
* Updated the third legend `<dt>` in `QueryContextLedger.tsx` from `"LOD signature rule"` to `"Caller and neighbor signature rule"`.
