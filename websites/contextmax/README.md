# SourcePrep &times; SubQ Savant Showcase (`websites/contextmax`)

Zero-dependency static showcase for the Subquadratic Contextmaxxing Competition (`subq.ai/contextmax`). Designed to link cleanly from X (`#BuiltWithSavant`) with an embedded `1200x630` OpenGraph card (`assets/og-card.png`).

## Local Preview

Serve over HTTP so `app.js` can fetch `./data/showcase_data.json`:

```bash
python3 -m http.server --directory websites/contextmax 8765
```

Open `http://127.0.0.1:8765/`.

## Refresh Benchmark Data

Re-export live repository scope (`prompt_budget.py`) and captured Phase 155 metrics without editing HTML:

```bash
.venv/bin/python tools/p155_contextmax_export.py --sourceprep-scope-report
```

Once a live `>3M` SourcePrep self-index run and a `128K` capped control complete, pass `--flagship-subq` and `--flagship-capped`:

```bash
.venv/bin/python tools/p155_contextmax_export.py \
  --flagship-subq <subq-capture-dir> \
  --flagship-capped <128k-capture-dir>
```

When `flagship.status` is `"complete"`, `app.js` automatically displays the verified 3.5M flagship metrics card above the Fracture-Beam ladder.

## OpenGraph / Canonical URL Configuration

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
