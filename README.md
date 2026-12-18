<p align="center">
  <img src="docs/assets/prep-github-header.png" alt="SourcePrep" width="100%">
</p>

<h2 align="center"><em>Local code graph, semantic search, and project memory <br>for AI coding tools.</em></h2>

<p align="center">
  <a href="LICENSE"><img alt="License: Apache-2.0" src="https://img.shields.io/badge/license-Apache--2.0-blue.svg"></a>
  <img alt="Python" src="https://img.shields.io/badge/python-3.11+-blue.svg">
  <img alt="Rust" src="https://img.shields.io/badge/rust-stable-orange.svg">
  <img alt="MCP" src="https://img.shields.io/badge/MCP-native-purple.svg">
</p>

**SourcePrep: run `prep` before `grep`.** Local codebase intelligence and persistent project memory for AI coding agents.

AI coding tools waste turns grepping blind across unfamiliar files, missing indirect callers and repeating past mistakes across sessions. SourcePrep builds a persistent structural code graph (Rust + Tree-sitter) and local ONNX vector index on your machine, then serves token-budgeted, source-cited context over the Model Context Protocol (MCP).

### Core capabilities

- **Structural Code Graph** — Rust + Tree-sitter AST parsing across 8 code languages (`Python`, `TypeScript`/TSX, `JavaScript`, `Go`, `Rust`, `Java`, `C`, `C++`) plus Markdown, tracking symbols, imports, and call chains for blast-radius analysis (`prep_impact`).
- **Semantic & Intent-Aware Search** — local ONNX embeddings (`nomic-ai/nomic-embed-text-v1.5`) and query-intent routing across `locate`, `explain`, `rationale`, `trace`, `example`, `compare`, and `discover`.
- **Token-Budgeted Context Assembly** — structural LOD compression (`3–20×` on code) returns full code for direct hits and compact signatures for neighbor callers and dependents, sized to your model window.
- **Persistent Agent Memory (`[STALE]` drift detection)** — file-linked observations (`prep_observe`) and architectural constraints (`prep_concepts`) persist in local SQLite and automatically flag `[STALE]` when linked code changes.
- **Codebase Audits & Lint Enrichment** — 11 deterministic structural analyzers plus SARIF/linter enrichment (`prep_audit`) for `ruff`, `eslint`, `semgrep`, and `CodeQL`.
- **MCP for AI Tools** — 7 MCP tools (`prep`, `prep_search`, `prep_impact`, `prep_audit`, `prep_observe`, `prep_concepts`, `prep_projects`) for Claude Code, OpenAI Codex, Gemini CLI, Cursor, Devin Desktop (Windsurf), Antigravity, VS Code + GitHub Copilot, Zed, Cline, and JetBrains.
- **Local-First & Safe on Your Code** — your index, AST graph, embeddings, and SQLite memory stay on your machine. SourcePrep never edits your source files or runs shell commands; `prep_observe` and `prep_concepts` save notes to SourcePrep's own local store.

---

## CLI + MCP Quickstart

### CLI (daemon mode)

```bash
# 1) Start the daemon (default: 127.0.0.1:8400)
prep serve

# 2) Register a repo
prep add /path/to/your/repo

# 3) Build the index
prep build

# 4) Semantic search
prep search "authentication middleware"

# 5) Assemble token-budgeted context
prep context "explain the login flow" --max-chars 12000
```

### MCP (editor and CLI agent integration)

```bash
# Start MCP in server mode (connects to the running daemon over stdio by default)
prep mcp --auto

# Or run HTTP/SSE transport
prep mcp --transport http --port 8401

# Generate client configuration snippet
prep mcp-config --ide claude-code
```

For the full CLI reference and flags, see [docs.sourceprep.io/cli/commands](https://docs.sourceprep.io/cli/commands).

### GUI (Local Dashboard)

SourcePrep includes a local `WorkspaceShell` dashboard (`prep ui` or `http://127.0.0.1:8400/ui`):

- **Overview** — project freshness, Understanding Score, module segments, and hub files.
- **Knowledge Scope** — included/excluded globs, Graph Scope queues, Path Weights, and pinned files.
- **Explore** — Search, Impact, Atlas, Architecture, and Blueprints views.
- **Knowledge Health** — Audit findings, Opportunities, and Concepts, alongside the 15-stage `PipelineDock` and `Logs` / `AI & Budget` auxiliary pane.

```bash
# Open the dashboard in your browser
prep ui
```

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────────┐
│                             SourcePrep                                  │
├─────────────────────────────────────────────────────────────────────────┤
│  Dashboard (WorkspaceShell — browser via `prep ui` or Tauri desktop)    │
│  ├── Left Rail: Projects, AI Gateway, Theme, Settings                   │
│  ├── Stage Views: Overview · Knowledge Scope · Explore · Health         │
│  └── PipelineDock (15 stages) + Right Pane (Logs, AI & Budget, MCP)     │
├─────────────────────────────────────────────────────────────────────────┤
│  HTTP API (FastAPI @ 127.0.0.1:8400) & MCP Server (stdio / SSE)         │
│  ├── /projects/*           Project lifecycle, scope, search, context    │
│  ├── /projects/{id}/pipeline/*  15-stage pipeline controls              │
│  ├── /projects/{id}/trace/*     Code Graph, impact, and audit           │
│  └── /llm/* · /compute/*   Local Ollama / LM Studio & cloud BYOK        │
├─────────────────────────────────────────────────────────────────────────┤
│  Core Engine (Python 3.11+ & Rust crates)                               │
│  ├── ProjectRegistry & SQLite  Projects, observations, concepts, logs   │
│  ├── NativeEmbedder (ONNX)     nomic-embed-text-v1.5 + Ollama tiers     │
│  ├── prep-parser / prep-walker Rust Tree-sitter AST + Markdown scanner  │
│  ├── LODExtractor              Structural code compression (LOD 0–5)    │
│  └── LLMCoordinator            Local Ollama/LM Studio or cloud BYOK     │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## Key Features

### Multi-Project Management
- Manage multiple local repositories under one local daemon with zero capability paywalls (`CHARTER.md`).
- Switch projects in the dashboard rail, via `--project` on CLI commands, or dynamically via `prep_projects` over MCP.

### Index Storage Modes
- **Standalone mode** (default): Index stored in `~/.local/share/sourceprep/projects/` (`PREP_DATA_DIR`).
- **Embedded mode**: Index stored inside the repository's `.sourceprep/` directory (`prep add /path/to/repo --mode embedded`).
- **Custom mode**: Index stored at an explicit `--index-path` (`prep add /path/to/repo --mode custom --index-path /path`).

### 15-Stage Pipeline (`Fast Sync -> Deep Enrichment -> Finalize`)
1. **Fast Sync (1–5):** `STRUCTURAL` (Rust Tree-sitter + Markdown parsing), `INFERRED_EDGES`, `CATALOGUE`, `VALIDATION`, `KNOWLEDGE`.
2. **Deep Enrichment (6–10):** `ENRICHMENT`, `GROUP_REASONING`, `CLUSTERING`, `DEEPENING`, `DEEP_KNOWLEDGE` — computes each node's **Understanding Score** (0.0–1.0) and decays scores automatically when code changes.
3. **Finalize (11–15):** `ATLAS`, `RULES` (`AGENTS.md`, `.cursor/`, `.windsurf/`, etc.), `CONCEPTS`, `AUDIT` (11 deterministic structural analyzers), `ANTIBODIES`.

### Local and Cloud BYOK LLM Integration
- **Built-in ONNX Embeddings:** `nomic-ai/nomic-embed-text-v1.5` runs locally on CPU with automatic CoreML, CUDA, or DirectML acceleration when available.
- **Optional Ollama Code Embeddings:** `manutic/nomic-embed-code` (code-specialized) or `nomic-embed-text` (general text).
- **Structural Compression:** Built-in LOD (`LOD 0` through `LOD 5`, including `LOD 2.5`) requires no LLM or GPU.
- **LLM Reasoning & Enrichment:** Runs on your choice of local/private LLMs via Ollama or LM Studio, or cloud/BYOK APIs (`Ollama Cloud`, `Anthropic`, `OpenAI`, `Google`) directly under your own keys — never proxied and never marked up.

---

## SubQ Savant (4M Context Window)

SourcePrep sizes each pipeline prompt from the context window of the model that runs the stage (`src/prep/core/prompt_budget.py`). With Subquadratic's `subq-savant-1.4` (4,194,304 tokens) in the **Deep reasoning** role, the audit stage sends every indexed file, whole, in one request whenever the codebase fits.

### Setup

1. Start the daemon and open the dashboard: `prep serve`, then `http://127.0.0.1:8400/ui`.
2. In **Settings → AI Models**, under **Providers**, add an endpoint:

   | Field | Value |
   |---|---|
   | Provider | OpenAI-compatible |
   | Endpoint URL | `https://api.subq.ai/v1` |
   | API key | your Subquadratic key |

3. Under **Models**, set **Deep reasoning** (`large_model`) to `subq-savant-1.4`. The other roles keep the models you already use.
4. Register a repository with `prep add /path/to/your/repo`, then start a full pipeline build from the dashboard's pipeline dock or over HTTP (`prep list` prints the project id):

   ```bash
   curl -X POST http://127.0.0.1:8400/projects/<project-id>/pipeline/rebuild
   ```

SourcePrep reads the model's window and output limit from its catalog (`src/prep/data/model_capabilities_catalog.json`), so neither is set by hand. Requests go from your daemon to Subquadratic under your own key. See [docs.sourceprep.io/guides/models](https://docs.sourceprep.io/guides/models) for the model roles.

### What the window changes

- **250,000 tokens and up:** the audit prompt carries a priority selection of source files, each cut at 30,000 characters. Below that it carries the atlas, module summaries and findings, and no source.
- **1,000,000 tokens and up:** the audit sends every indexed file whole when they all fit, and the priority selection when they do not (`WHOLE_SOURCE_MIN_WINDOW` in `src/prep/core/audit/synthesizer.py`).
- **Parallel calls:** `PrefixCacheGate` sends one shared prefix first, so the calls that follow read it from Subquadratic's prompt cache.

### Measured on SourcePrep's own code

One frozen 1,076-file snapshot of this repository was built four times with `subq-savant-1.4` in Deep reasoning: twice at the full 4M window, once capped at 1M and once capped at 256K.

| Same snapshot, `subq-savant-1.4` | 4M, whole codebase | 4M, selected files | 1M cap | 256K cap |
|---|---:|---:|---:|---:|
| Largest audit request, tokens | 3,224,974 | 2,343,604 | 740,035 | 139,432 |
| Share of the window | 76.9% | 55.9% | 70.6% | 53.2% |
| Files in the audit request, of 1,071 | 1,071, whole | ~680, cut | 106, cut | 7, cut |
| File lengths stated correctly / as a cut's length | 35 / 0 | 7 / 9 | 4 / 1 | 6 / 3 |
| Line numbers cited in the reports | 0 | 1 | 13 | 17 |
| Gaps listed | 66 | 39 | 20 | 30 |
| Savant input, tokens | 51.03M | 43.74M | 48.22M | 16.79M |
| Build wall time, minutes | 158 | 210 | 165 | 155 |

The 4M whole-codebase build made 729 Savant requests, 64.6% of their input read from cache. Ten were over 256K tokens and four, all audit calls, were over 1M.

Each build ran once. The gap counts do not follow the window, and the per-file defects in every report come from the enrichment stage, which reads each file whole at any size. Whole files go in without line numbers, because the numbered prompt is about 4.2M tokens, so the whole-codebase reports cite none. The first 4M build predates the whole-file audit and sent a priority selection.

The page at [sourceprep.io/contextmax](https://sourceprep.io/contextmax) shows the same figures with the per-stage usage, and [`docs/Phase155_UltraLongContextScaling/15_CONTEXTMAX_COMPETITION_PLAN_2026-12-17.md`](docs/Phase155_UltraLongContextScaling/15_CONTEXTMAX_COMPETITION_PLAN_2026-12-17.md) is the run record.

---

## Installation

### Prerequisites
- **OS:** macOS 11+ or Windows 10+ (Linux planned).
- **Build from source:** Python 3.11+, Node 20+, and a Rust toolchain (installing prebuilt local wheels requires Python 3.11+ only).
- **Optional LLM:** Local Ollama / LM Studio, or a BYOK cloud API key.

### Desktop App and Package Managers
Signed macOS/Windows desktop installers (`sourceprep.io/download`) and Homebrew / winget packages are **closed beta / coming soon**. **PyPI wheels are not published yet** (`pip install prep` is not live).

### Build and Install from Source

```bash
# Build the Python wheel (includes the bundled web dashboard) and Rust engine wheel
scripts/build_wheel.sh                    # -> dist/prep-<version>-py3-none-any.whl
(cd engine && maturin build --release)    # -> engine/target/wheels/prep_engine-<version>-*.whl

# Install both wheels into your Python environment
pip install dist/prep-*.whl engine/target/wheels/prep_engine-*.whl

# Start the daemon and open the dashboard at http://127.0.0.1:8400/ui
prep serve
```

### Optional Local Embeddings with Ollama

```bash
# Pull an Ollama embedding model (optional — built-in ONNX v1.5 works out of the box)
ollama pull manutic/nomic-embed-code   # code-specialized
# or: ollama pull nomic-embed-text     # general text

# Download/verify the built-in ONNX model manually
prep models
```

---

## CLI Reference

Run `prep --help` or `prep <command> --help` for full flag documentation, or read the complete reference at [docs.sourceprep.io/cli/commands](https://docs.sourceprep.io/cli/commands).

### Core Commands

```bash
# Daemon & UI
prep serve [--host 127.0.0.1] [--port 8400] [--reload]
prep ui [--port 8400]
prep version

# Project lifecycle
prep add <path> [--name "Name"] [--mode standalone|embedded|custom] [--index-path <path>]
prep list
prep remove <project-id> [--purge]   # alias: prep delete
prep relink <path> [--project <id>] [--yes]
prep prune [--project <id>]
prep reset [--project <id>] [--yes]

# Index, search & context
prep status [<project-id>]
prep build [<project-id>] [--full]
prep search "query" [--project <id>] [-k 10] [--min-score 0.15]
prep context "query" [--project <id>] [--role <role>] [--max-chars 12000] [--raw]
prep models
prep config [key] [value]

# MCP & IDE rules
prep mcp [--mode server|direct] [--transport stdio|http] [--host 127.0.0.1] [--port 8401] [--auto]
prep mcp-config [--ide claude-code|claude|codex|cursor|vscode|jetbrains|windsurf|gemini|antigravity|zed|all]
prep rules-regenerate [--ide <target>] [--path <dir>] [--project <id>] [--dry-run]
prep trust {list|status|approve|revoke}

# Reporting & CI
prep activity [--project <id>] [--weeks 12] [--json]
prep coverage [--project <id>]
prep overview [--project <id>] [--weeks 12]
prep drift [--project <id>]
prep flow [--project <id>]
prep opportunities [--project <id>] [--category <cat>] [--refresh]
prep sync-headless [options]
```

*(Agent & Paperclip alpha commands `hr-*`, `research-*`, `custodian-*`, `agents`, and `agents-discover` are documented at [docs.sourceprep.io/cli/commands](https://docs.sourceprep.io/cli/commands).)*

---

## Configuration and Storage

SourcePrep does not use a `~/.config/prep/config.yaml` file. Configuration is stored as:

- **Global app & AI settings:** `~/.local/share/sourceprep/ui_config.json` (and via `prep config [key] [value]`).
- **Project registry & metadata:** `~/.local/share/sourceprep/registry.db` (SQLite).
- **Per-project index policy:** `repo_policy.json` inside the project index directory.
- **Embedded pointer & team config:** `.sourceprep/project.json` and `.sourceprep/team_config.json` inside a repository.

### Key Environment Variables

| Env var | Default | Purpose |
|---|---|---|
| `PREP_DATA_DIR` | `~/.local/share/sourceprep/` | Base data directory for registry, indexes, and logs. |
| `PREP_HOST` / `PREP_PORT` | `127.0.0.1` / `8400` | Daemon bind address and port. |
| `PREP_DAEMON_URL` | `http://127.0.0.1:8400` | Daemon URL used by CLI and MCP server-mode clients. |
| `PREP_ENGINE` | `auto` | Indexing engine selector (`auto`, `rust`, `python`). |
| `OLLAMA_HOST` | `http://localhost:11434` | Local Ollama endpoint URL. |
| `PREP_TIER` | (from license) | Override tier in development (`free`, `pro`, `team`, `enterprise`); requires `PREP_DEV_MODE=1`. |

See [docs.sourceprep.io/cli/config](https://docs.sourceprep.io/cli/config) for the full environment variable and config reference.

---

## Development

### Project Structure

```
SourcePrep/
├── src/prep/
│   ├── cli.py                  # Typer CLI entry point
│   ├── server.py               # FastAPI daemon & static dashboard host
│   ├── mcp/                    # MCP stdio & SSE server
│   ├── core/                   # Indexing, Rust bridge, embeddings, LOD, audit
│   ├── services/               # Pipeline orchestration, config, remote sync
│   ├── api/routers/            # FastAPI routers
│   └── dashboard/              # Local Vite/React WorkspaceShell dashboard
├── engine/crates/              # Rust workspace (prep-parser, prep-walker, etc.)
├── packages/
│   ├── ui/                     # Shared @prep/ui component library & Storybook
│   ├── vscode/                 # VS Code extension
│   └── paperclip-plugin-prep/  # Alpha Paperclip integration plugin
├── websites/apps/              # docs, marketing, payments, support Next.js apps
├── tests/                      # Python & integration test suite
└── pyproject.toml
```

### Running in Development

```bash
# Terminal 1: Python backend
source .venv/bin/activate
uvicorn prep.server:app --reload --port 8400

# Terminal 2: Dashboard dev server
cd src/prep/dashboard
npm run dev
```

### Testing

```bash
pytest tests/
npm --prefix packages/ui test
```

---

## Related Projects

- **[Ollama](https://ollama.com/)** — Local LLM and embedding serving
- **[Model Context Protocol](https://modelcontextprotocol.io)** — Open protocol spoken by SourcePrep's MCP server

---

## License

SourcePrep is free and open source software, licensed under the **Apache License 2.0**. See [LICENSE](LICENSE) for the full text. The [NOTICE](NOTICE) file lists third-party attributions.

Contributions are welcome. By submitting a contribution you agree to the [Developer Certificate of Origin](https://developercertificate.org/) — certify your commits with `git commit -s`. See [CONTRIBUTING.md](CONTRIBUTING.md) for how to get started, and [SECURITY.md](SECURITY.md) for vulnerability reporting.
