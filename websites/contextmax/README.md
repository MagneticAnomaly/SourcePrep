# SourcePrep &times; SubQ Savant Showcase (`websites/contextmax`)

Zero-dependency static showcase for the Subquadratic Contextmaxxing Competition (`subq.ai/contextmax`). Designed to link cleanly from X (`#BuiltWithSavant`) with an embedded `1200x630` OpenGraph card (`assets/og-card.png`).

## Local Preview

Serve over HTTP so `app.js` can fetch `./data/showcase_data.json`:

```bash
python3 -m http.server --directory websites/contextmax 8765
```

Open `http://127.0.0.1:8765/`.

## Page Structure

1. **Hero Plate**: Shared headline, concise 3-sentence lead, MCP client strip, and 5-row Hero Ledger hydrated from `flagship.subq_run` and the `4m_whole` entry of `flagship.window_runs` (`Largest Savant prompt`, `Source files in that prompt`, `Requests over 256K`, `Requests over 1M`, `Total Savant input`).
2. **01 &middot; How SourcePrep Works (`#how-it-works`)**: 3 plain-English steps beside a vanilla HTML/CSS/JS Claude Desktop demo (`Save button spins forever`, `prep`, `prep_search`, Play/Replay button, `prefers-reduced-motion` support) and a 3-card build-once pipeline strip.
3. **02 &middot; 4M Build Results (`#4m-build`)**: The same 1,076-file snapshot built at four window settings (`256K cap`, `1M cap`, `4M, selected files`, `4M, whole codebase`). Four findings and a one-paragraph note on limits are written directly in `index.html`; the 8-row comparison table is hydrated from `flagship.window_runs` (audit request size, share of the window, files in the audit request, file lengths stated correctly or as a cut's length, line numbers cited, gaps listed, Savant input, wall time), with the same figures in the markup as a fallback.
4. **03 &middot; Telemetry (`#telemetry`)**: The 7 Savant stages (`is_subq && prompt_tokens > 0`) plus `SubQ Savant total`, with `Peak prompt` and inline cache-% progress bars in the Cached column, and a 1-sentence footnote computed from `all_totals - subq_totals`.
5. **04 &middot; Compiled Output (`#artifacts`)**: 4 ARIA tabs hydrated from `showcase_data.json` (`Codebase Atlas`, top 3 `Design Concepts`, `Audit Findings` with Critical/Warning/Info counts and top 3 findings, and `MCP Payloads`).
6. **05 &middot; Reproduce (`#reproduce`)**: SubQ Endpoint Profile, MCP Client Connection (`["mcp"]` with auto-detect and direct-mode note), collapsible exporter command, and repository/docs/research links.

## Refresh Benchmark Data

Export the flagship SourcePrep capture (`--flagship-subq`, the 4M whole-codebase build) and the three comparison builds into `websites/contextmax/data/showcase_data.json` and `websites/apps/marketing/src/config/contextmaxData.json`:

```bash
.venv/bin/python tools/p155_contextmax_export.py \
  --flagship-subq tests/eval/results/p155_subq_benchmark/SourcePrepFrozen_subq-whole_2026-12-18 \
  --flagship-priority tests/eval/results/p155_subq_benchmark/SourcePrepFrozen_subq-large_2026-12-17 \
  --control-1m tests/eval/results/p155_subq_benchmark/SourcePrepFrozen_subq-1m_2026-12-18 \
  --control-256k tests/eval/results/p155_subq_benchmark/SourcePrepFrozen_subq-256k_2026-12-18
```

The three comparison captures are optional. With fewer than two builds `flagship.window_runs` is empty and the page keeps the table in its markup. The table's two report counts (file lengths, line numbers) were made by reading each build's reports against the frozen source, and are recorded by capture label in `_REPORT_CHECKS` in the exporter.

The exporter writes the JSON without `cost_usd`, `requests_over_128k` and `window_ladder` (`_UNPUBLISHED_KEYS`). The page serves this file beside it, and neither page shows a cost or a 128K figure.

When `flagship.status` is `"complete"`, `app.js` hydrates the Hero Ledger (`requests_over_256k`, `requests_over_1m`, `largest_request_tokens`, `prompt_tokens`) and the 7-stage Savant Telemetry table from `flagship.subq_run`, falling back to `frozen_benchmark.subq_run` otherwise.

## OpenGraph / Canonical URL Configuration

The share card is rendered from the same data, with the shared headline, the flagship figures, and the audit request size at 4M, the 1M cap and the 256K cap:

```bash
python3 tools/p155_contextmax_og_card.py
```

It writes `assets/og-card.png` and the marketing site's copy, `websites/apps/marketing/public/images/og-contextmax.png`. It needs Playwright with Chromium and network access to Google Fonts, and it writes nothing when a font fails to load or the text does not fit. The headline (`With SubQ Savant, SourcePrep reads your codebase in 4M context and builds a compact epistemic framework for agents.`) is written out in four places: `hero.headline` in `websites/apps/marketing/src/config/contextmaxMinimalContent.ts` (the page at `sourceprep.io/contextmax`), `HEADLINE` in `tools/p155_contextmax_og_card.py`, `websites/contextmax/index.html`, and `websites/apps/marketing/src/components/broadsheet/ContextmaxShowcase.tsx` (the longer page that `/contextmax` served until 2026-12-18, kept as legacy and not routed). The headline is frozen: it changes only when the project owner asks, in all four places together, and `tests/test_contextmax_headline.py` fails when any of them differs.

`index.html` currently declares `https://sourceprep.io/contextmax/` for `og:url`, `og:image`, and `twitter:image`. If you deploy this directory under a different custom origin (for example a `*.pages.dev` or `*.netlify.app` preview URL), update those three URLs in `websites/contextmax/index.html` before publishing so X card scrapers resolve `assets/og-card.png` from the live host.

## Publish Options

1. **Host on `sourceprep.io/contextmax/` (recommended for brand trust):**
   Copy static assets into `websites/apps/marketing/public/contextmax/` before a `[deploy]` commit (Next.js static assets in `public/` are served verbatim at `/contextmax/index.html` or `/contextmax/`):
   ```bash
   rsync -av --delete --exclude README.md websites/contextmax/ websites/apps/marketing/public/contextmax/
   ```
2. **Standalone Cloudflare Pages deploy:**
   ```bash
   npx wrangler pages deploy websites/contextmax --project-name=sourceprep-contextmax
   ```
3. **Standalone Netlify Drop / CLI deploy:**
   ```bash
   npx netlify-cli deploy --dir=websites/contextmax --prod
   ```
