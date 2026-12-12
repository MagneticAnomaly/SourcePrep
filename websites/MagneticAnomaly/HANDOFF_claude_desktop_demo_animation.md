# Handoff: Claude Desktop-Style Demo Animation

**Date:** 2026-11-27
**Status:** Live on main and `feat/portfolio-layout-redesign`; verified in browser
**Related:** replaces the retired terminal (AnimatedCLI) and IDE (AnimatedIDE) animations

## What we are building

A single looping animation on the marketing site (and docs site) showing SourcePrep in
use. It mimics a **Claude Desktop** conversation — not the Claude Code terminal and not
an IDE panel, both of which were tried and abandoned.

The point of the demo: a user asks Claude to fix a bug whose **symptom is in the UI and
cause is in the backend**. SourcePrep's MCP tools run invisibly in the background —
Claude Desktop never renders MCP wire protocol, mangled tool names, or function-call
syntax. The viewer sees Claude answer with exact file names and the one-line fix,
having "just known" the codebase. That's the product pitch: prep the context before
the AI call.

## The demo script

`packages/ui/src/components/console/demo-scripts.ts` exports `claudeDesktopDemo` — one
canonical script:

1. User types: "The Save button on the settings page spins forever — nothing ever
   persists. Find the bug and fix it."
2. Three terracotta dots pulse (the only in-progress indicator)
3. Activity line ticks: `Using prep: Prep: Codebase Context 2s ›` then
   `Using prep: Prep: Code Search 3s ›` — per-call counters
4. Frozen dim line above the reply: `Using prep: Prep: Code Search 2s ›`
5. Reply streams: the settings page calls `PUT /api/settings`, but
   `settings_router.py` only registers `POST` — silent 405, spinner never resolves.
   Added the `PUT` handler.
6. Status bar: `Opus X.X High · Auto ○`

All 26 legacy demo exports (`prepDemos`, `searchRetryReuseDemo`, etc.) are aliases of
this one script so every existing import surface keeps compiling.

## Where the code lives

| Piece | File |
|---|---|
| Engine (window, conversation, composer, status bar) | `packages/ui/src/components/console/AnimatedDesktop.tsx` |
| Script data | `packages/ui/src/components/console/demo-scripts.ts` |
| Tool title map (`Prep: Code Search` etc.) | `packages/ui/src/components/console/mcp-display.ts` |
| Event types | `packages/ui/src/components/console/cli-types.ts` |
| Legacy shims → AnimatedDesktop | `AnimatedCLI.tsx`, `AnimatedIDE.tsx` |
| Marketing placement | `websites/apps/marketing/src/app/page.tsx` ("See It Work" section) |
| Docs-site re-export boundary | `websites/apps/docs/src/components/cli-demos.tsx` |

`AnimatedCLI` and `AnimatedIDE` still exist as thin wrappers rendering
`AnimatedDesktop`, so the ~19 docs/marketing pages that import them need no edits.

## Visual spec (verified against real app screenshots)

Palette: ivory window `#FAF9F5`, oat sidebar `#F0EEE7`, warm hairlines `#E5E2DA`,
text `#3D3D3A`, muted `#8A887F`, terracotta accent `#D97757` (muted variant
`#E8C5B5`).

- **Window**: rounded-2xl, traffic lights top-left over the sidebar
- **Sidebar**: "New chat" with pencil-in-square line icon; "Today" heading with small
  magnifier; chat titles; user chip at bottom
- **User message**: the ONLY bubble — oat `#F0EEE7`, right-aligned, rounded-2xl with
  bottom-right corner squared
- **Assistant response**: plain sans-serif prose flat on the ivory — no avatar, no
  bubble, no bullet
- **In-progress**: exactly one indicator — three terracotta dots (`animate-bounce`,
  160ms stagger) **hanging in the left margin** (absolute, `-left-7` from the text
  column), never inside the text column
- **Activity label**: beside the dots, small muted text `Using prep: Prep: <Tool> Ns ›`
  with live per-call seconds counter; plain `Thinking` only before the first tool call
- **Composer**: white rounded-2xl box; **plus icon left, terracotta send circle,
  microphone far right** (this exact order); placeholder "How can I help you today?"
- **Status bar** under composer: `Opus X.X High · Auto` + plain circle for context
  (no donut chart)
- **Icons**: all thin-stroke line icons, `strokeWidth 1.5`, rounded caps, currentColor

## What to avoid (learned the hard way)

- Do NOT render MCP tool internals: no `mcp__prep__prep`, no JSON-RPC mentions, no
  `prep()` function-call syntax. Tool activity is `Using prep: Prep: <Title>` only.
- Do NOT add a second in-progress indicator — no spinners, no status lines with
  backgrounds, no avatar bullets beside replies. The three dots are the only one.
- Do NOT box the assistant reply or the activity line. Only the user message gets a
  bubble/background.
- No serif fonts. Desktop is sans-serif throughout.
- The dots live in the margin, not the text column.

## Git state

- main: `b4eea67b` and earlier — engine, script, wrappers, marketing page section
- `feat/portfolio-layout-redesign` (portfolio worktree): all of the above merged;
  `@prep/ui` dist rebuilt in both checkouts
- The deployed site (sourceprep.io) is still a stale July bundle — a commit message
  containing `[deploy]` triggers the Netlify publish

## Verification

`npx tsc --noEmit -p packages/ui` and both site projects typecheck clean; the
marketing dev server (:3000) shows the full loop — composer typing → dots + ticking
counter → frozen label → streaming reply → status bar.
