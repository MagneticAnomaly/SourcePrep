# Deep Dive: Sourcebot (`sourcebot-dev/sourcebot`) vs. Prep

## Purpose

This document provides an exhaustive technical, architectural, and business analysis of **Sourcebot** ([github.com/sourcebot-dev/sourcebot](https://github.com/sourcebot-dev/sourcebot)), a fast-growing self-hosted code search and agent context platform. 

The goal is to evaluate Sourcebot’s architecture, licensing, agent integration model, and market positioning to extract concrete product insights and strategic differentiators for Prep.

---

## Executive Summary

| Dimension | Prep (CoDRAG) | Sourcebot (`sourcebot-dev/sourcebot`) |
| :--- | :--- | :--- |
| **Primary Positioning** | Local-First Semantic Context & Trace Epistemology Engine | Self-Hosted Multi-Repo Code Search & Agent Context Layer |
| **Target Scale** | Active developer workspace / repository | Org-wide multi-repo estate (100 to 10,000+ repos) |
| **Search Technology** | **ONNX Semantic Vector Embeddings** (`nomic-embed`) + AST Symbol Graph + FTS | **Zoekt** (Go-based trigram regex search) |
| **Symbol Intelligence** | **Tree-sitter AST Graph** + LLM-inferred call edges + LOD Capsule Context | **Universal Ctags** (v6.1.0 regex/tag-based definitions & references) |
| **Agent Integration** | Local native daemon via MCP (`prep`, `prep_search`, `prep_impact`, etc.) | Streamable HTTP MCP Server (`/api/mcp`) with OAuth 2.0 & Bearer API Keys |
| **Context Delivery** | **5-Level LOD Compression** (Signatures, docstrings, skeletal outlines, capsule summaries) | Raw file chunks (up to 500 lines) and raw grep match lines |
| **Graph / Impact Analysis** | **Trace Graph**, Hub Files, Blast Radius Analysis (`prep_impact`), Epistemic Health | None (linear symbol reference lists only; no architectural graph) |
| **Runtime Footprint** | Lightweight native daemon (Rust + Python), embedded SQLite / ONNX, zero external DBs | Heavy single-container stack: Docker, Redis, PostgreSQL (Prisma), Zoekt daemon, Next.js |
| **Business / Licensing** | 100% local developer companion; open local core | **Dual License:** FSL-1.1-ALv2 + Proprietary `ee/`; **MCP server paywalled at $20/user/mo** |
| **Backing & Stage** | Independent local-first innovation | Y Combinator, Liquid 2 Ventures, Pioneer Fund; Seed stage (~3.9k GitHub stars) |

---

## 1. Company & Product Profile

- **Product:** Sourcebot
- **Company:** Taqla Inc. (San Francisco, CA)
- **Founders:** Michael Sukkarieh, Jack Minnetian
- **Investors:** Y Combinator (YC), Liquid 2 Ventures, Pioneer Fund
- **Traction:** ~3.9k GitHub stars, 364 forks, 1,450+ commits. Enterprise adopters cited on marketing site include NVIDIA, Red Hat, Shutterstock, SeatGeek, Arista Networks, and Chip.
- **Mission:** Positioned as the modern, self-hosted, agent-ready alternative to **Sourcegraph** and **OpenGrok**, targeting enterprises moving away from legacy on-prem code search or cloud-locked code hosts.

---

## 2. Architecture & Technical Breakdown

Sourcebot is distributed primarily as a single Docker image (also deployable on Kubernetes via Helm chart) orchestrated internally by `supervisord`.

```
                    ┌─────────────────────────────────────────┐
                    │      Sourcebot Docker Container         │
                    │                                         │
                    │  ┌──────────────┐      ┌──────────────┐ │
                    │  │   Next.js    │◄────►│ Node Backend │ │
                    │  │  Web Server  │      │    Worker    │ │
                    │  │  (Port 3000) │      │   (BullMQ)   │ │
                    │  └──────┬───────┘      └──────┬───────┘ │
                    │         │                     │         │
                    │         ▼                     ▼         │
                    │  ┌──────────────┐      ┌──────────────┐ │
                    │  │  PostgreSQL  │      │    Redis     │ │
                    │  │   (Prisma)   │      │ (Job Queue)  │ │
                    │  └──────────────┘      └──────────────┘ │
                    │                                         │
                    │  ┌────────────────────────────────────┐ │
                    │  │          Zoekt RPC Server          │ │
                    │  │  - Trigram Search Shards           │ │
                    │  │  - Universal Ctags v6.1.0 Index    │ │
                    │  └────────────────────────────────────┘ │
                    └─────────────────────────────────────────┘
                                      ▲
                                      │ Code Host Sync
                                      ▼
         [GitHub / GitLab / Bitbucket / Azure DevOps / Gerrit / Gitea]
```

### Key Subsystems:
1. **Zoekt Code Search Engine:**
   - Vendors Google/Sourcegraph's open-source `zoekt` engine (written in Go).
   - Indexes text and code into trigram shards for high-speed sub-millisecond regex queries across gigabytes of source code.
2. **Universal Ctags (v6.1.0):**
   - Bundled and executed by Zoekt during repository indexing.
   - Generates line-oriented tags for definitions. Symbol references are extracted via lexical queries across Zoekt shards.
3. **Backend Worker (BullMQ + Redis):**
   - Asynchronously clones, fetches, and syncs git repositories from external code hosts.
   - Enforces per-repo execution locks to prevent concurrent index corruption.
   - Syncs user permissions from GitHub/GitLab/Bitbucket so search results respect repository access control.
4. **Web UI & API Layer (Next.js):**
   - TypeScript/React interface offering code search, code viewer with git blame, branch switching, and chat UI.
   - Provides an OpenAPI-documented REST API (`packages/web/src/openapi`).
5. **Database (Prisma + PostgreSQL):**
   - Stores users, sessions, connections, repository metadata, skills, and chat threads.

---

## 3. Agent Integration & MCP Architecture

Sourcebot has pivoted aggressively toward **"AI Code Context"** as its primary commercial value proposition, marketing itself as the context layer for coding agents like Cursor, Claude Code, Windsurf, and OpenAI Codex.

### Transport & Protocol
- **Transport:** Streamable HTTP (`/api/mcp`) according to the MCP specification.
- **Authentication:**
  - **OAuth 2.0 with Dynamic Client Registration (RFC 7591):** Clients like Cursor and Claude Code automatically register, trigger a browser auth grant, and obtain 1-hour access tokens + 90-day refresh tokens.
  - **API Key:** Fallback `Authorization: Bearer <key>` header.
- **Permission Boundary:** All tool queries run under the authenticated user's permission scope, filtering out repositories the developer cannot access.

### Exposed MCP Tools (Catalog)

| Tool Name | Engine | Functionality |
| :--- | :--- | :--- |
| `grep` | Zoekt | Regex search across repositories and branches with path and glob filters. |
| `find_symbol_definitions` | Ctags / Zoekt | Resolves where a symbol is defined in a repository. |
| `find_symbol_references` | Ctags / Zoekt | Resolves usages of a symbol across a repository. |
| `read_file` | Git / Filesystem | Reads up to 500 lines of file source at a specified offset. |
| `list_tree` | Git | Traverses file and directory hierarchy up to depth 10 (max 10k entries). |
| `list_repos` | DB | Paginated discovery of indexed repositories. |
| `list_commits` | Git | Queries commit history with author, date, and message filters. |
| `list_branches` | Git | Lists indexed branches with head SHAs and timestamps. |
| `glob` | Git / FS | Matches filepaths matching glob expressions across repos. |
| `get_diff` | Git | Two-dot ref comparison returning structured unified diffs. |
| `ask_codebase` | LLM Agent | Delegates a high-level question to Sourcebot's internal agent loop, returning answers with citations. |
| `create_skill` / `update_skill` / `list_skills` | DB | Personal/shared slash-command skills for the agent. |

---

## 4. Business Model & Licensing Strategy

Sourcebot utilizes an aggressive **open-core / Fair Source** monetization model designed to capture enterprise AI spend:

### 1. License Distribution
- **Functional Source License (FSL-1.1-ALv2):** Core code outside `ee/` is source-available and free for internal non-competing use. Converts to Apache 2.0 after 2 years.
- **Enterprise Edition (`ee/`):** Commercial proprietary license requiring paid seats. In the open-source repository, `ee/` contains only the license text; actual enterprise code is closed-source.

### 2. Pricing Tiers

| Tier | Price | Included Capabilities |
| :--- | :--- | :--- |
| **Basic** | **Free** | Core Zoekt code search UI, file viewer, git blame, community support. <br>*(**Excluded:** Code navigation, Ask Sourcebot, MCP server, SSO, permission sync)* |
| **Pro** | **$20/user/mo** | **Agent MCP server**, **Ask Sourcebot**, **Code navigation (Ctags defs/refs)**, SSO, permission sync, audit logs. |
| **Enterprise** | **Custom** | Offline air-gapped license key (`SOURCEBOT_EE_LICENSE_KEY`), custom MSA, dedicated Slack, SLAs. |

### Critical Commercial Insight for Prep:
**Sourcebot explicitly gates MCP server access behind its $20/user/month Pro tier.** 
They treat agentic context not as a free CLI convenience, but as their primary enterprise monetization anchor. This is strong external validation that organizations will pay per-seat subscriptions for tools that feed accurate repository context to Cursor and Claude Code.

---

## 5. In-Depth Comparison: Sourcebot vs. Prep

### A. Search: Lexical Trigram (Zoekt) vs. Native Semantic (Prep ONNX)
- **Sourcebot (Zoekt):** Extraordinary at finding exact identifiers, regexes, and known strings across thousands of repositories. However, it is fundamentally **lexical**. If an agent searches for *"where do we handle session invalidation?"*, Zoekt returns nothing unless those exact words are in the code.
- **Prep:** Embeds code with `nomic-embed-text` running locally via ONNX Runtime. Prep understands conceptual intent, synonymy, and architectural meaning without requiring exact keyword matches, while still supporting FTS when exact matches are needed.

### B. Understanding: Ctags Tags vs. Trace Graph Epistemology
- **Sourcebot (Universal Ctags):** Produces flat, heuristic tags based on regex parsing. It lacks true AST syntax tree awareness, has no concept of call-hierarchy depth, and cannot construct an execution flow graph or calculate structural blast radius.
- **Prep:** Uses **Tree-sitter AST parsing** coupled with continuous graph enrichment. Prep builds a true Directed Trace Graph, calculates hub files, measures epistemic understanding scores, and computes blast radius via `prep_impact`.

### C. Context Window Efficiency: Raw Excerpts vs. LOD Compression
- **Sourcebot:** The MCP server returns raw 500-line file chunks or lists of grep lines. When an agent calls `read_file` on 5 related files, it consumes 5,000–10,000 tokens of raw source, quickly overflowing context windows and degrading model attention.
- **Prep:** Built around **Level of Detail (LOD) Compression**. Prep returns synthesized capsule context—signatures, docstrings, type outlines (LOD 1–3)—expanding to full bodies (LOD 0) only on the specific focus node. This allows agents to understand 50 interconnected components within the same token budget Sourcebot spends on 3 files.

### D. Deployment & Scope: Multi-Repo Server vs. Local-First Workspace Companion
- **Sourcebot:** Solves the **macro problem**: *“I have 2,000 repos across GitHub and GitLab; my agent needs to look up an API contract in another repo.”* Requires setting up infrastructure, Redis, Postgres, and Docker.
- **Prep:** Solves the **micro/depth problem**: *“I am actively refactoring this repository; my agent needs deep, zero-latency cognitive understanding of every type, edge, impact, and module boundary.”* Zero configuration, sub-millisecond local queries, 100% offline privacy.

---

## 6. Strategic Takeaways & Actionable Opportunities for Prep

> **Roadmap status:** takeaways 2 and 3 are tracked as **FED-1** (cross-project/federated context, P2) and **AUTH-5** (OAuth 2.0 + DCR for remote MCP, P3) in `../Phase06_Team_And_Enterprise/MASTER_ENTERPRISE_TODO.md` (Sprint 9) and `ENTERPRISE_FEATURES_PLAN.md` (§3E). Takeaways 1 and 4 are pricing/positioning inputs, not build items.

### 1. Validate the $20/seat Context Layer Market
Sourcebot’s pricing validates Prep’s market opportunity: enterprise teams recognize that IDE agents alone cannot see beyond what is locally open. Packaging high-fidelity code context as an MCP server commands real willingness to pay ($20–$40/user/mo).

### 2. The Multi-Repo / Federated Search Gap
Prep's main architectural boundary is the single local workspace. When a developer asks an agent about external services, Prep cannot answer unless those repositories are indexed locally.
- **Opportunity:** Consider a **"Federated Prep"** or **"Workspace Clusters"** feature where Prep can link multiple repositories or query an external indexing node for cross-repo symbols.

### 3. Adopt OAuth 2.0 Dynamic Client Registration (RFC 7591) for Remote MCP
Sourcebot’s implementation of Streamable HTTP MCP with RFC 7591 dynamic OAuth registration is best-in-class for remote agent connectivity. If Prep deploys a team daemon or cloud sync endpoint, adopting this pattern allows zero-config connection in Cursor and Claude Code without manual token copying.

### 4. Position Prep’s "Cognitive Synthesis" vs. Sourcebot’s "Remote Grep"
Sourcebot is essentially a remote `ripgrep + ctags` proxy for agents. Agents still have to do all the heavy lifting: search, parse, jump, read, stitch context together, and blow their context windows.
Prep must hammer this positioning:
> *"Sourcebot gives your agent a telescope to look at remote files. Prep gives your agent a pre-computed cognitive map of your architecture with 5-level LOD compression."*
