# SourcePrep &times; SubQ Savant Showcase (`websites/contextmax`)

Zero-dependency static showcase for the Subquadratic Contextmaxxing Competition (`subq.ai/contextmax`). Designed to link cleanly from X (`#BuiltWithSavant`) with an embedded `1200x630` OpenGraph card (`assets/og-card.png`).

## Local Preview

Serve over HTTP so `app.js` can fetch `./data/showcase_data.json`:

```bash
python3 -m http.server --directory websites/contextmax 8765
```

Open `http://127.0.0.1:8765/`.

## Page Structure

1. **Hero Plate**: Shared headline, concise 3-sentence lead, MCP client strip, and 4-row Hero Ledger hydrated from `flagship.subq_run` / `flagship.capped_run`.
2. **01 &middot; How SourcePrep Works (`#how-it-works`)**: 3 plain-English steps beside a vanilla HTML/CSS/JS Claude Desktop demo (`verify_webhook_token`, `prep_impact`, `prep_observe` `[STALE]` note, Play/Replay button, `prefers-reduced-motion` support) and a 3-card build-once pipeline strip.
3. **02 &middot; 4M vs 128K Benchmark (`#4m-vs-128k`)**: Four verified output differences (`615` priority source files, `185`/`172` vs `9`/`7` symbols, `39` gaps + `8` ASCII dependency diagrams, `_llm_helpers.py` &amp; `roadmap.py` findings), compact 5-row comparison table, and 2-sentence disclosure written directly in `index.html` from `docs/Phase155_UltraLongContextScaling/15_CONTEXTMAX_COMPETITION_PLAN_2026-12-17.md`.
4. **03 &middot; Telemetry (`#telemetry`)**: The 7 Savant stages (`is_subq && prompt_tokens > 0`) plus `SubQ Savant total`, with `Peak prompt` and inline cache-% progress bars in the Cached column, and a 1-sentence footnote computed from `all_totals - subq_totals`.
5. **04 &middot; Compiled Output (`#artifacts`)**: 4 ARIA tabs hydrated from `showcase_data.json` (`Codebase Atlas`, top 3 `Design Concepts`, `Audit Findings` with Critical/Warning/Info counts and top 3 findings, and `MCP Payloads`).
6. **05 &middot; Reproduce (`#reproduce`)**: SubQ Endpoint Profile, MCP Client Connection (`["mcp"]` with auto-detect and direct-mode note), collapsible exporter command, and repository/docs/research links.

## Refresh Benchmark Data

Export flagship SourcePrep captures (`--flagship-subq` and `--flagship-capped`) into `websites/contextmax/data/showcase_data.json` and `websites/apps/marketing/src/config/contextmaxData.json`:

```bash
.venv/bin/python tools/p155_contextmax_export.py \
  --flagship-subq tests/eval/results/p155_subq_benchmark/SourcePrepFrozen_subq-large_2026-12-17 \
  --flagship-capped tests/eval/results/p155_subq_benchmark/SourcePrepFrozen_subq-128k_2026-12-17
```

When `flagship.status` is `"complete"`, `app.js` hydrates the Hero Ledger and the 7-stage Savant Telemetry table from `flagship.subq_run` (and `flagship.capped_run` for the 128K-capped largest request row), falling back to `frozen_benchmark.subq_run` otherwise.

## OpenGraph / Canonical URL Configuration

The share card is rendered from the same data, with the shared headline and the flagship figures:

```bash
python3 tools/p155_contextmax_og_card.py
```

It writes `assets/og-card.png` and the marketing site's copy, `websites/apps/marketing/public/images/og-contextmax.png`. It needs Playwright with Chromium and network access to Google Fonts, and it writes nothing when a font fails to load or the text does not fit. The headline (`With SubQ Savant, SourcePrep reads your codebase in 4M context and builds a compact epistemic framework for agents.`) is shared across `HEADLINE` in `tools/p155_contextmax_og_card.py`, `websites/contextmax/index.html`, and `websites/apps/marketing/src/components/broadsheet/ContextmaxShowcase.tsx`; update all three together if it changes.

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
