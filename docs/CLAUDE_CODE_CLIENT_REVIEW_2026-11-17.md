# Claude Code client review: what SourcePrep should take from open-claude-code

Date: 2026-11-17. Internal doc. It is excluded from the public mirror (`docs/*.md` is not on the `tools/build_public_mirror.py` allowlist). Section 4.1 describes an unfixed daemon exposure, so keep it internal until that is fixed.

## Summary

We reviewed `ruvnet/open-claude-code` (OCC) to see what SourcePrep could learn from Claude Code: its architecture, model handling, MCP client, extensibility and release process. OCC itself turned out to be a weak source of code but a useful map. We got the real value by cross-checking OCC against three other sources: the official Claude Code docs and changelog, the decompiled Claude Code 0.2.9 bundle in OCC's `archive/` (used for behaviour only), and SourcePrep's own audit log of real client traffic. Every finding below went through an adversarial verification pass. Of 106 checked claims, 75 were confirmed, 25 partly confirmed, 1 refuted and 5 could not be verified.

What came out of it:

1. **Claude Code's MCP client gives servers far more to work with than SourcePrep uses.** It defers tool schemas behind ToolSearch and lets a server force-load tools. It answers `roots/list` with the session's directories and supports elicitation. Its hooks can inject up to 10,000 chars of context at session start, at resume and after compaction, and can call MCP tools directly. Plugins bundle all of that into one install. SourcePrep uses none of it.
2. **Three live defects are critical.** Every swarm coordinator and synthesis call fails with a `NameError` (since 2026-11-15). Deep enrichment silently empties the semantic index of any project that never set a scope. The daemon is open to DNS rebinding by default, which exposes API keys, file contents and destructive endpoints.
3. **The Python import parser corrupts dependency data.** The default Rust analyzer records `from pathlib import Path` as an import of a SourcePrep file that happens to define `path`. It never detects relative imports. Hub ranking, `prep_impact` and the pre-edit brief are wrong for every Python project, SourcePrep included.
4. **The client that sends most of our traffic is not recognised.** 685 of 1,026 named tool calls come from `local-agent-mode-prep (via mcp-remote …)`, the Desktop Code tab. Our client table looks for the substring `claude`, so these sessions get the generic 24K budget and the verbose instructions.
5. **The biggest product wins:**
   - Answer project selection from `roots/list`, so `PROJECT_SELECTION_AMBIGUOUS` goes away.
   - Ship a Claude Code plugin. Its `SessionStart` hook would re-inject prep context after compaction and in worktrees, where `SOURCEPREP.md` is missing today.
   - Fix the setup instructions, which currently tell Claude Code users to write a file Claude Code never reads.
   - Rewrite the server instructions and set `alwaysLoad` on `prep`.
6. **Copy nothing verbatim from OCC's `v2/src` or `archive/`.** OCC's entry point declares a decompilation basis, so a DCO sign-off cannot cover that code. The scripts that do not touch Anthropic code (test harness, release gating) are clean MIT. They are short, so reimplement them anyway.

No code was changed during this review.

## Fix first

| # | Item | Why | Where | Effort |
|---|---|---|---|---|
| 1 | Import the two hold helpers in the swarm orchestrator; add a ruff `F821` gate | Every swarm coordinator and synthesis call fails today | `src/prep/core/swarm_orchestrator.py:27` | S |
| 2 | One tri-state `resolve_included_paths` helper | Deep enrichment empties the code index of unscoped projects | `post_flight.py:208`, `build.py:34-58`, `watch.py:112` | S |
| 3 | Host-header check, default per-install token, redact keys in GET, 0600 config files | DNS rebinding exposes keys, files, destroy endpoints and an SSRF proxy | `src/prep/server.py:213-251`, `config_manager.py:497-499` | M |
| 4 | Fix `extract_import_from` (module name and relative dots); filter doc edges out of impact | Python import graph is wrong, so hubs, impact and pre-edit brief are wrong | `engine/crates/prep-parser/src/python.rs:421-461`, `trace/index.py:566-644` | S |
| 5 | Claude Code setup: `.mcp.json` + `mcpServers`, or `claude mcp add` | Generated config and docs target a file Claude Code ignores | `src/prep/mcp_config.py:81-86`, `packages/ui/src/config/mcpSetup.ts:38-53`, `docs/MCP_ONBOARDING.md` | S |
| 6 | Recognise `local-agent-mode` and record client version in the audit log | The dominant client gets the wrong budget and instructions | `src/prep/mcp/server.py:161-191, 233-236, 4408` | S |
| 7 | Ask the client for `roots/list`; count only served projects; `working_dir` on all tools | Removes `PROJECT_SELECTION_AMBIGUOUS` for compliant clients | `server.py:3396-3427, 874-942, 5005-5039` + transports | M |
| 8 | Rewrite server instructions; `alwaysLoad` on `prep`; correct the annotations | Instructions are our only text the model sees before tool schemas load; annotations are wrong today | `server.py:224-255`, `mcp_tools.py` | S |
| 9 | Directory-form skill, then a Claude Code plugin with a `SessionStart` hook | The generated skill never loads; prep context is lost at compaction and in worktrees | `rules_generator.py:1217-1266`, new `.claude-plugin/` | M |
| 10 | Close the `resources/read` Serve gate bypass; stop stdio dying on bad input | One is an exposure leak, the other kills the stdio server | `server.py:3585-3588`, `transport.py:95` | S |
| 11 | Pass `concept_id`/`question_id`/`answer` through dispatch; fix two prompt shapes | `prep_concepts` approve, archive and answer can never succeed; two prompts are rejected by the TS SDK | `server.py:4919-4933, 4050-4092, 4218-4262` | S |
| 12 | Shared LLM retry helper; Anthropic auth and path fixes | No Retry-After, no jitter, no 5xx retry; Anthropic setup UX is broken | `src/prep/core/llm_client.py`, `model_readiness.py:657-666`, `api/routers/llm.py` | M |
| 13 | Add `.mjs/.cjs/.mts/.cts` and derive every extension table from one registry | ESM repos are indexed with no code structure | `engine/crates/prep-walker/src/lib.rs:344-370` + 22 other tables | S-M |
| 14 | Index-freshness line in the MCP response header | Stale indexes answer with "high" confidence | `server.py` header (~4951-4977) | S |
| 15 | Real-client contract harness (pinned `claude --print` + mock model API) | Pins the client behaviour everything above depends on | new `tests/client_contracts/` | M |

Effort: S under a day, M one to three days, L more.

## 1. Scope and method

Sources, in order of trust:

1. **Official Claude Code documentation and the public changelog** (top entry read: 2.1.326). Two independent agents read them.
2. **SourcePrep's own telemetry.** `~/.local/share/sourceprep/audit_log.db` (`mcp_tool_call` rows) and the launchagent daemon logs, opened read-only.
3. **The decompiled Claude Code 0.2.9 bundle** (`archive/open_claude_code/cli.mjs`, about February 2025). Used to understand older real-client behaviour only. Nothing from it is quoted or ported.
4. **OCC `v2/src`** (about 10K lines of `.mjs`, MIT), its ADRs, tests, release scripts and Claude Code plugin manifest.

Process. Eleven readers mapped OCC by subsystem and mapped SourcePrep's MCP server, distribution surface and LLM layer. One of them checked how SourcePrep indexed OCC, and another built the docs fact sheet. Nine verifiers then tried to refute about 106 claims against current code on this branch (`24e7bac9`); the four most severe were also re-read by hand. Workflow runs `wf_7be955cc-248` and `wf_382effa5-567`.

## 2. Provenance: what we may take

- **Never touch:** `archive/open_claude_code/cli.mjs` and `assets/claude-code-0.2.9.tgz`. They are Anthropic proprietary: `LICENSE.md:3` says "All rights reserved".
- **Do not copy verbatim:** anything in `v2/src`.
  - `v2/src/index.mjs:6` says the package is "Based on ruDevolution decompilation of Claude Code v2.1.91".
  - `config/settings.mjs:2` and `permissions/checker.mjs:2` carry their own markers.
  - The README calls the code "clean-room", but the same project ran the decompiler. A DCO sign-off cannot certify that we have the right to submit code from it. Take behaviour and ideas, then reimplement from public docs.
- **Clean MIT, no Anthropic content:**
  - `scripts/plugin-e2e.mjs` (real-CLI harness with a mock model)
  - `scripts/package-e2e.mjs`
  - `scripts/registry-install.mjs`, `scripts/publish-verified.mjs`
  - `verifyIntegrity` / `fetchBytes` in `scripts/upstream-source.mjs`
  - `.claude-plugin/*.json`

  These are short, so reimplementing is cheaper than tracking attribution.
- **Third-party:** the vendored `@anthropic-ai/sdk` and ripgrep. If we ever need them, take them from upstream.

Suggested guardrail: add `claude-cli-internal` and `Anthropic PBC. All rights reserved` as denylist markers in `tools/build_public_mirror.py`, so an accidental paste fails CI.

## 3. The Claude Code client contract, and where SourcePrep stands

Each fact below was confirmed in the official docs unless marked otherwise.

| Client behaviour | SourcePrep today | Action |
|---|---|---|
| **Tool deferral.** MCP tools are deferred behind ToolSearch. Only tool names and server `instructions` load at session start. `_meta["anthropic/alwaysLoad"]: true` force-loads a tool. | No `_meta` on any tool. Instructions are 269 chars (compact) or 568 chars (verbose). The compact text names only `prep` and `prep_projects`. | Set `alwaysLoad` on `prep`, and maybe `prep_search`. Make the instructions list every tool with its trigger phrase, trigger words first. |
| **Text limits.** Instructions and upfront tool descriptions are cut at 4,096 chars; deferred descriptions at 16,384. Tool search matches only within those limits. | Well under the limits, so there is room to spend. | As above. Keep the text byte-stable across sessions: tools sit in the cached prefix. |
| **Large results.** A text result over 50,000 chars is saved to a file and replaced with a reference, unless the tool sets `_meta["anthropic/maxResultSizeChars"]` (up to 500K). | First `prep` call targets 75K for `*claude*` clients, with no final cap. Telemetry max is 12,654 chars, so this does not happen in practice. | Add a final hard cap (about 48K) as a guard. |
| **Read-only annotations.** `readOnlyHint` tools run in parallel with other read-only calls. `requiresUserInteraction` forces a permission prompt. | `prep_audit` is marked read-only and idempotent but writes: antibody seeding and status changes, and audit runs. `openWorldHint` is true on local-only tools. Instructions say "all tools are read-only", yet `prep_observe` and `prep_concepts` write. | Correct the annotations and the wording (§4.3). |
| **Roots.** Claude Code answers `roots/list` with the launch directory plus `--add-dir` directories, and sends `roots/list_changed`. | Never sends `roots/list`. Reads non-spec `params.roots` from `initialize`. Daemon-hosted sessions end in `PROJECT_SELECTION_AMBIGUOUS`. | Implement `roots/list` (§5.1a). |
| **Elicitation.** Supported (form and url) in interactive sessions only. | Unused. Ambiguous or unserved project errors tell the agent to go and ask the user. | Elicit a project choice when the capability is advertised (§5.1b). |
| **Transport.** SSE is deprecated in favour of HTTP. Claude Code tries HTTP first, then SSE (2.1.265+). A dropped HTTP/SSE connection is retried 5 times with backoff; a stdio first connect is not retried. | Legacy SSE only (`/mcp/sse` + `/mcp/message`). `transport.py`'s docstring wrongly says "Streamable HTTP". | Add `POST /mcp` Streamable HTTP, after the Host/token fix (§5.1d). |
| **Timeouts.** A call is aborted after 300 s (network) or 1,800 s (stdio) with no response or progress. Progress resets the timer. Calls move to the background after 120 s. | No progress notifications. Audit polling waits up to 30 s. | Send progress on long calls. |
| **Hooks.** `additionalContext` (10,000-char cap per string) works on `SessionStart` (sources `startup`, `resume`, `compact`), `UserPromptSubmit`, `PreToolUse` and `PostToolUse`. Handler types are `command`, `http`, `mcp_tool`, `prompt` and `agent`. **`PostCompact` cannot inject context.** | One manual, opt-in PreToolUse script (`tools/prep_pre_edit_hook.py`). No generator or installer for it. | Plugin hooks (§5.2a). |
| **Plugins.** `.claude-plugin/plugin.json` can bundle `mcpServers`, `skills/`, `agents/`, `hooks/hooks.json` and `userConfig` (`${user_config.KEY}`). | None. | Ship one (§5.2a). |
| **Skills.** Discovered only as `.claude/skills/<name>/SKILL.md`. The tool field is `allowed-tools`. | Generator writes a flat `.claude/skills/prep.md` with `tools:`, which never loads. | Fix (§4.3). |
| **AGENTS.md.** Read natively (2.1.277+) only when no `CLAUDE.md` exists up the tree, otherwise via an `@AGENTS.md` import. `.claude/rules/*.md` always load, and `paths:` frontmatter scopes them. | Appends a pointer to `CLAUDE.md` and `AGENTS.md`. Never uses `.claude/rules/`. | Move to `.claude/rules/` (§5.2b). |
| **Prompts.** MCP prompts appear as `/mcp__prep__<name>`; arguments are split on spaces. | 9 prompts. Two have an invalid shape (§4.3). | Fix, then use them as user entry points. |
| **`list_changed`.** Honoured in interactive sessions. | Advertised for tools, resources and prompts, but never sent. | Send it, or advertise `false`. |
| **`structuredContent`, `outputSchema`, `resource_link`.** Consumption not documented. | Text only. | Keep text results complete. Treat any structured data as extra. |

### Who actually connects (audit log, read-only)

| `clientInfo.name` | Calls | Last seen | Matches our client table? |
|---|---|---|---|
| `local-agent-mode-prep (via mcp-remote 0.8.6 … 0.16.6)` (Desktop / Code tab), version `1.0.0` | 685 | 2026-11-17 | **No.** Falls to the 24K default budget and verbose instructions. |
| `claude-code` (CLI) | 125 | 2026-09-21 | Yes (50K budget) |
| `antigravity-client` | 107 | 2026-11-01 | No |
| `rmcp` | 66 | 2026-11-09 | No |
| `claude-ai (via mcp-remote 0.16.6)` | connects; no tool calls | n/a | Yes |
| `Windsurf` | 6 | 2026-09-07 | Yes |

The audit row does not store the client version (`server.py:4408`), and nothing records whether a client sent roots. The `roots` log line is at DEBUG level. Both are worth fixing so we can keep this table current.

## 4. Verified defects

Severity is the verifier's rating after the refute pass.

### 4.1 Critical

**C1. Every swarm coordinator and synthesis call fails.**
- `swarm_orchestrator.py:27` imports `HoldAwareMixin` and `HoldPausedError` only.
- Lines 407-408 call `hold_paused_for_llm` and `raise_hold_paused_for_llm`. Both are defined in `src/prep/services/pipeline/holds.py:159` and `:96`, but are never imported here.
- The `NameError` is raised in the worker thread and caught at 443-451. The call returns `(None, 0)` and logs a WARNING with a traceback.
- Effect: coordinators fall back to an empty plan, and synthesis to the raw-worker union (`concepts_synthesis_failed`).
- Introduced by `8d67ff94` (2026-11-15), which is on this branch.
- `tests/test_swarm_orchestrator.py` drives the real `_llm_call_with_timeout` and should fail. Either those suites did not run before the commit, or they mock past the call.
- Fix: one import line. Then add ruff `F821` (undefined name) to CI or pre-commit; it would have caught this.

**C2. Deep enrichment empties the semantic index of every project that never set a scope.**
- `post_flight.py:208` computes `included_paths = sorted(compute_index_membership(project_id))`.
- `compute_index_membership` (`project_helpers.py:692-708`) returns an empty set when no scope exists. `index.py:412-433` treats `[]` as "embed nothing", and `index.py:716-760` then writes an empty index (`mode="empty_scope"`) over the previous one.
- This runs after every deep-enrichment group (`orchestrator.py:3308-3309`). No project-creation path writes `included_paths`.
- `projects/build.py:34-58` already handles this correctly: a never-touched scope means the whole repo. That logic was fixed once, on the manual path only.
- Live evidence: OCC's `.sourceprep/manifest.json` shows `build.mode: "empty_scope"`, `files_total: 0`.
- Fix: one helper that returns `None` for a scope that was never set, used by post-flight, build and the watcher. Add a regression test.

**C3. The daemon is exposed to DNS rebinding and to cross-site simple requests by default.**

What is wrong:
- `src/prep/server.py:213-251` has CORS plus a token check that runs only when `PREP_DAEMON_TOKEN` is set. Only the Tauri launcher sets it; `prep serve` and the launchagent do not.
- Nothing validates the `Host` header.
- After rebinding, a web page is same-origin with the daemon.

What that page can do:
- `GET /global/config` and `GET /settings` return saved LLM API keys.
- `GET /projects/{id}/file` returns any file the project globs allow, with no `.gitignore` check. With `POST /projects` (any existing directory) plus `PUT /projects/{id}` (include globs), this becomes an arbitrary-file read.
- Exfiltrate source: `PUT /global/config` repoints an LLM endpoint, and a body-less `POST /projects/{id}/pipeline/rebuild` then sends source code and the bearer key to the attacker. Body-less POSTs like that run cross-site even without rebinding.
- Destroy data with `DELETE /projects/{id}/index/destroy`.
- Get a full MCP session: `/mcp/sse` accepts a request with no `Origin`, which is what a same-origin GET sends, and `/mcp/message` has no origin check.
- Use `/api/llm/proxy/*` to fetch arbitrary URLs and read the responses (SSRF).

Related:
- `ui_config.json` and `prep_settings.db` hold the keys in plaintext with mode 0644.
- Gemini keys travel in URL query strings.

Fix:
- `TrustedHostMiddleware` (`127.0.0.1`, `localhost`, `[::1]`, `tauri.localhost`).
- A default per-install token in `data_dir`, mode 0600, read by the MCP server and dashboard.
- Redact `api_key` in GET responses; write config files 0600.
- Send the Gemini key in `x-goog-api-key`.
- Origin allowlist on state-changing routes.

### 4.2 High

**H1. The Python import graph is wrong in the default Rust analyzer.**
- `extract_import_from` (`engine/crates/prep-parser/src/python.rs:421-461`) has two bugs:
  - It assigns `module_name` from every `dotted_name` child, so `from M import a, b` records `b`.
  - It counts `.` tokens among direct children, but tree-sitter-python puts the dots inside `relative_import > import_prefix`. Relative imports are therefore never detected.
- The resulting `ext:<Name>` nodes are matched case-insensitively against a global public-symbol table (`prep-graph/src/lib.rs:476-488`). On disk:
  - 184 `from pathlib import Path` edges point at `src/prep/core/swarm_event_logger.py`, which has a method named `path`.
  - 24 `typing.List` edges point at `role_overrides_store.py`.
- `prep_impact` on `llm_client.py` misses 11 of its 21 code importers. It also counts 16 markdown `references` edges as dependents: `trace/index.py:566-644` has no edge-kind filter, while `pre_edit.py:40` already excludes `references`, `links_to` and `contains`.
- The Python fallback analyzer (`python_analyzer.py:144-150`) is correct but is not the default engine.
- Fix:
  - `child_by_field_name("module_name")`, plus dots read from `import_prefix`.
  - Add Rust tests for `from a.b import c, D` and `from .x import y`.
  - Default `get_impact_graph` to exclude doc edge kinds.
- Hub ranking, impact and the pre-edit brief all improve for every Python repo.

**H2. Claude Code setup points at a file and key Claude Code never reads.**
- `mcp_config.py:81-86` emits `.claude/mcp.json` with `{"servers": …}`.
- `packages/ui/src/config/mcpSetup.ts:38-53` repeats it, and marks it the primary path.
- `docs/MCP_ONBOARDING.md:38-62` repeats it. Its "global" hint, `~/.claude/settings.json`, is also wrong: user-scope servers live in `~/.claude.json`, written by `claude mcp add --scope user`.
- This repo's own tracked `.claude/mcp.json` has the same shape.
- Fix:
  - Project scope: a root `.mcp.json` with `{"mcpServers": {"prep": …}}`.
  - User scope: print the exact `claude mcp add` command.
  - Add a test that pins the shape.

### 4.3 Medium

| ID | Defect | Evidence | Effort |
|---|---|---|---|
| M1 | Desktop / Code-tab client unrecognised: `local-agent-mode-prep (via mcp-remote X)` matches no `_CLIENT_BUDGETS` key. It gets the 24K budget and verbose instructions. | `server.py:161-191`, `233-236`; audit log | S |
| M2 | Roots never requested. The single-project shortcut counts unserved projects, so one served + one off project ends AMBIGUOUS. Only `prep` and `prep_search` accept `working_dir`, and a relative `working_dir` resolves against the daemon's cwd. | `server.py:3396-3427`, `874-942`, `836`; `mcp_sse.py:68-80` | M |
| M3 | `resources/read` bypasses Serve-over-MCP: a broad `except` swallows `ProjectNotServedError` and reads from the URI's id. The daemon does not re-check. `prep_projects` and the AMBIGUOUS error both list off-project ids. | `server.py:3585-3588`; same pattern at `3483-3486`, `3548-3551` | S |
| M4 | stdio dies on one malformed line: `transport.py:95` imports `PARSE_ERROR` from `errors.py`, which does not define it. A JSON batch raises before `handle_request`'s `try` (`server.py:5005-5009`). | `transport.py:91-118` | S |
| M5 | stdio is serial: no parallel calls, and `ping` and `notifications/cancelled` are unread during a call. Cancellation is unsupported on every transport. | `transport.py:80-109`; `server.py:5011-5015` | M |
| M6 | Annotations misstate side effects (§3). Readonly/idempotent calls may be retried once on a dropped connection, so `prep_audit action=verify` can start a duplicate audit. | `mcp_tools.py`; `server.py:2742-2778`, `3137-3142` | S |
| M7 | `prep_concepts` approve, archive and answer can never succeed: dispatch drops `concept_id`, `question_id` and `answer`. | `server.py:4919-4933` vs `2211-2253` | S |
| M8 | `prep-onboard` and `prep-health` return message `content` as an array with empty embedded resources. The MCP TS SDK validates `PromptMessage.content` as one block and rejects them. | `server.py:4050-4092`, `4218-4262` | S |
| M9 | The generated skill never loads: flat `.claude/skills/prep.md` with `tools:`. The generator also refuses to overwrite an existing file, so a corrected template would never land. | `rules_generator.py:1217-1266` | S |
| M10 | Worktrees: `SOURCEPREP.md` and `.sourceprep/` are gitignored and written only at the registered path. The tracked pointer then claims "this project has not been indexed on this machine yet", which is false in every worktree session. | `rules_generator.py:890-893`; this worktree | M |
| M11 | `paperclip_skill.py:30` resolves to the nonexistent `src/packages/paperclip-skill`, so the dashboard's install-skill button fails. Wheels would not ship the skill either. | `paperclip_skill.py:30` | S |
| M12 | A2A: three of four skills import `_handle_prep_*` from `prep.mcp_server`, which does not exist, so they always return a placeholder. A handler is built per request, so `tasks/get` never finds anything. A missing `project_id` falls back to the first project and bypasses the Serve gate. | `a2a/handler.py:246, 315, 339`; `opportunities.py:368-372` | S |
| M13 | LaunchAgent `KeepAlive=true` respawns after the crash-loop guard and after the stop file, defeating both. CLAUDE.md names the wrong script (`daemon_watchdog.sh`; it actually runs `launchagent_bootstrap.sh`). | `install_launchagent.sh:107-110`; `launchagent_bootstrap.sh` | S |
| M14 | LLM retries: 429 waits a linear 5 s then 10 s, with no jitter and no Retry-After. 5xx is not retried. Azure, Google and LM Studio never retry. `CloudRateLimitError` is defined but never raised. | `llm_client.py:25-43, 399, 883-900, 1029-1056` | M |
| M15 | Anthropic readiness, model list and test send `Authorization: Bearer`, request `/models` without `/v1`, and `test-model` has no Anthropic branch. | `model_readiness.py:657-666`; `llm.py:1296-1304, 1552-1561, 1615` | S |
| M16 | Swarm coordinator and synthesis calls pass no `num_predict`, so output is capped at 2,048 tokens while merging up to 200 workers. Masked today by C1. | `swarm_orchestrator.py:417-425`; `llm_client.py:611` | S |
| M17 | Budgets are dead code. `BudgetThrottle.record_usage` has no callers. `check_budget` has no callers and reads `llm_api_call` events nobody writes. Token aggregation is always 0. | `pipeline_budget.py:61-97`; `budget_enforcement.py:62`; `audit_log.py:351-365` | S |
| M18 | Concept generate/validate swarms: `as_completed(timeout)` inside `with ThreadPoolExecutor` throws away finished results and does not bound wall time. Transport errors such as 429 archive a concept as REJECT. | `concept_generate_swarm.py:261`; `concept_validate_swarm.py:118-151` | S |
| M19 | `.mjs/.cjs/.mts/.cts` are unsupported: no `detect_language` arm and not in the default include globs. Only 2 of 24 extension tables cover any of them. | `prep-walker/src/lib.rs:344-370`; `trace/models.py:16` | S-M |
| M20 | Relative TS/JS specifiers are keyed globally and resolved from the first importer only, so `./utils` in two directories mis-wires. | `prep-graph/src/lib.rs:497-579` | S |
| M21 | Markdown `./sub/x.md` links resolve against the repo root, and edges to missing targets are kept: 28% of OCC's edges are phantoms, which become fake atlas hubs. | `prep-parser/src/markdown.rs:449-478` | S |
| M22 | `**/.*` is in every Python default exclude and is re-added on each policy load, so `.github/` and other dot-dirs are never indexed. | `repo_policy.py:177, 205-213` | S |
| M23 | No freshness signal in MCP responses; only the `prep://{id}/health` resource has it. The atlas is never regenerated after generator fixes, because staleness only tracks source churn. Already tracked as Phase 136 Part 06, open since 2026-05-17. | `server.py:4951-4977`; `atlas/generator.py:1728-1753`; `search.py:256-284` | S |
| M24 | Secrets: committed non-dot config is indexed and served verbatim. Examples: `credentials.json`, service-account JSON, `*.tfvars`, `prod.env`, k8s Secret manifests. The secret scan defaults to `off`, and the Rust walker's include overrides beat `.gitignore`. | `config_manager.py:41-178`; `team_config.py:209`; `ignore-0.4.23/src/dir.rs:376-389` | S |
| M25 | The default `prep_search` path (`structured=True`) rebuilds context without the "TREAT AS DATA" fence or `sanitize_output`. | `search.py:452-456`, `1492-1500`, `1556-1560` | M |
| M26 | Indexing a repo edits its tracked `.gitignore`. For third-party clones it also writes the old "ALWAYS call prep" AGENTS.md block, a `.cursor/rules` file for a repo with no Cursor setup, and 5.7 MB of `.sourceprep/` that is neither tracked nor ignored. | `rules_generator.py` `_ensure_gitignore_entry`, `_detect_targets`; OCC `git status` | M |

### 4.4 Low

- **Protocol hygiene:**
  - `protocolVersion` is pinned to `2024-11-05` under a comment that says spec 2025-11-25.
  - `list_changed` is advertised but never sent; `resources/updated` is sent without a subscription.
  - The `completions` capability is not advertised, and completion values are dicts where the spec wants strings (`server.py:64-66, 3442-3448, 4268-4327`).
- **Errors:**
  - The rate-limit error passes its arguments in the wrong order, so the wire code is a string (`server.py:4341-4344`).
  - Exceptions with an empty `str()` reach the client as "Error:" with nothing after it (`5053-5058`).
  - `MethodNotFound` messages are prefixed twice.
- **Retries:** POST and PATCH are retried after a `ReadTimeout`, so writes can be duplicated (`server.py:470-531`).
- **Origin checks:** the standalone HTTP transport's Origin check is prefix-based, so `localhost.evil.com` passes (`transport.py:136`). `POST /mcp/message` has no Origin check.
- **Output front-matter:** before the first citation, `prep_search` emits a project header, two overlapping concept blocks, and subsystem, query-terms and confidence lines. The `[tip: call prep]` footer races with parallel calls because `_prep_called` is only set when `prep` returns (`server.py:4537`).
- **Schema drift:**
  - `prep_impact` declares `required []`.
  - `prep_audit` handles `roadmap`, which is not in its enum.
  - Parameters such as `antibody_id`, `status`, `tier`, `limit`, `trace_expand`, `compression`, `node_id`, `edge_kinds` and `max_nodes` are used but not declared.
  - `synthesize` is advertised but does nothing.
- **Citations:** they carry a path but no line range. Chunk spans exist but are dropped twice on the way out (`index.py`, `search.py:391-450`).
- **LLM client:**
  - No prompt caching for Anthropic.
  - The `batch_profiles.py` regexes misread dotted Claude ids (`\\.` in raw strings).
  - `concept_validate_swarm` hardcodes a pool of 5.
  - Ollama Cloud using the user's tier is deliberate (no rate headers, ollama#15663), so record it as a concept rather than "fix" it.
- **`.tsx` grammar:** `.tsx` is parsed with the plain TypeScript grammar.
- **Pre-edit hook:** it takes the daemon URL from the repo's `.sourceprep/project.json`, so a cloned repo can redirect the hook's traffic and inject context.
- **CLAUDE.md:** this repo's file is 385 lines against Claude Code's "under ~200" guidance. It points to `_write_agents_md` at `:760` (actually `:1272`), says "6 core tools" (there are 7), and sends agents to `AGENTS.md`, which Claude Code does not load here.

## 5. Opportunities

### 5.1 MCP server

**a. Resolve the project from the client's roots.**
- Claude Code answers `roots/list` with its launch directory and `--add-dir` directories, and notifies on change.
- To use that:
  - Parse `capabilities.roots` from `initialize`.
  - After `notifications/initialized`, send `roots/list`; re-query on `notifications/roots/list_changed`.
  - Route responses (an `id` with no `method`) to a pending-request map.
  - Count only served projects in the single-project shortcut.
  - Add `working_dir` to all core tools.
- This removes the commonest failure we hit ourselves; this review session ran into `PROJECT_SELECTION_AMBIGUOUS` within its first `prep` call.
- Open question: whether mcp-remote relays server-to-client requests for the Desktop path. Test it before relying on roots there. For daemon-hosted sessions, also accept a workspace hint baked into the generated config (`?workspace=` or a header).

**b. Elicit instead of erroring.** When the client advertises elicitation and the project is ambiguous or not served, ask with a form: an enum of served projects, or "serve this project now?". Turning Serve on after an accepted form is a user-approved write, so route it through a daemon endpoint. Uses the same request plumbing as (a).

**c. Instructions that do the discovery work.** The instructions string is the one SourcePrep text the model sees before tool schemas load.
- Use up to the 4,096 chars available.
- Lead with trigger words.
- Name all seven tools, one line each.
- Say that schemas load via ToolSearch.
- State the read/write split truthfully.
- Pair this with `alwaysLoad` on `prep`, so the orientation call never needs a ToolSearch step first.
- Use one variant for every Claude client, which also removes the dependency on fragile name matching.

**d. Streamable HTTP (`POST /mcp`) on the daemon.**
- SSE is deprecated, and Claude Code tries HTTP first. A native endpoint lets CLI users run `claude mcp add --transport http prep http://127.0.0.1:8400/mcp` without the mcp-remote bridge, and recovers from daemon restarts through Claude Code's own reconnect.
- Accept requests with or without `Mcp-Session-Id`.
- Ship it only after C3, because it widens the daemon's HTTP surface.

**e. Progress and deadlines.** Emit `notifications/progress` on calls that may run long, such as cold index loads and audit runs. Give every handler an internal deadline of about 45 s that returns partial results plus "still warming, retry in N s", instead of hitting the client's idle or background thresholds.

**f. Shape output for how agents consume it.**
- Put a one-line digest in the first ~150 chars, for example `[project: X] 12 dependents · hub · 3 concepts`. Compaction-like trimming keeps only the head of a result.
- Emit one concepts block, after the citations.
- Cite `path:Lstart-end`: Claude Code's edit tools require a Read first, and a narrow `offset`/`limit` read is cheaper than a whole file. The span data already exists.
- Make `prep_search`'s default `max_chars` follow the client budget, and add a final cap.

**g. Prompts as user entry points.** After fixing M8, offer `/mcp__prep__orient`, `/mcp__prep__impact` and similar. A user-typed prompt carries more weight than a tool description, which works around the model's preference for its built-in search tools. Use single-token arguments or one trailing free-text argument.

**h. Error text that survives careless clients.**
- Some clients drop `isError` content; Claude Code 0.2.9 did, and OCC does today.
- Start every error with `ERROR (<code>):` and a one-line next step.
- Return recoverable routing conditions as `isError: false` guidance text.

**i. Concurrency.** Run each stdio request as its own task, keep a map of request id to task, and honour `notifications/cancelled`.

### 5.2 Distribution

**a. A Claude Code plugin.** One `/plugin install` gives the user:

- `.claude-plugin/plugin.json` with `mcpServers`: the HTTP URL once 5.1d exists, the stdio wrapper until then. `userConfig` holds the daemon URL and token, with the token marked `sensitive`.
- `skills/prep/SKILL.md`, directory form, with `allowed-tools` listing the read tools.
- `hooks/hooks.json`:
  - `SessionStart` with matcher `startup|resume|compact`. Injects up to 10,000 chars of live context: the project resolved from `$CLAUDE_PROJECT_DIR`, mapping a worktree to its main project; Serve status; index freshness; top hubs. This replaces the dependency on a gitignored `SOURCEPREP.md` and re-injects context after compaction. `PostCompact` cannot inject context, so it is the wrong hook for this.
  - `PreToolUse` with an anchored matcher `^(Edit|MultiEdit|Write|NotebookEdit)$`. An `http` hook to the daemon's pre-edit brief, or an `mcp_tool` hook calling `prep_impact`, limited to hub files. Matchers are unanchored regex, so `Edit|Write` also fires on `TodoWrite`.
- `agents/prep-explorer.md`, a read-only codebase-explorer subagent that calls `prep` first and returns cited findings.
- CI: run `claude plugin validate --strict` and an install, list and uninstall cycle against a pinned client, in the same harness as §5.5b.

**b. `.claude/rules/` instead of editing user files.**
- Write one tracked, static `.claude/rules/sourceprep.md` pointer, and stop appending to `CLAUDE.md` or `AGENTS.md` for Claude Code.
- Optionally, add gitignored per-module rules with `paths:` frontmatter that carry hub files and constraint concepts. They load only when Claude touches matching files, which gives targeted context for free.

**c. `prep doctor` and a diagnose skill.** One command that checks:
- daemon health and port
- launchagent state
- Claude configs (`~/.claude.json`, `.mcp.json`) contain prep with a valid transport
- the cwd or worktree resolves to a project, and its Serve status
- `SOURCEPREP.md` freshness
- skill format
- the permission allow rule

It covers every silent failure mode CLAUDE.md documents. Pair it with a `sourceprep-diagnose` skill an agent can follow; OCC's `/doctor` plus `occ-diagnose` skill is the pattern.

**d. An installer.** Add `prep install claude-code`. With the user's consent it runs `claude mcp add`, optionally adds a permission allow rule for the read tools, and writes the rules pointer.

**e. External-repo mode.** For repos the user does not own:
- Keep the index outside the tree (standalone mode).
- Write no rules files unless asked.
- Put ignore entries in `.git/info/exclude` (via `git rev-parse --git-path info/exclude`), never in the tracked `.gitignore`.
- Always drop a `.sourceprep/.gitignore` for logs, sqlite and npy files.

### 5.3 LLM pipeline

These come from the real client's documented behaviour, reimplemented from scratch. OCC itself implements none of it on its live path.

- **One retry helper for every provider branch:**
  - Retry 408, 409, 429, 5xx and connection errors.
  - Honour `retry-after` (seconds or HTTP-date) and `x-should-retry`.
  - Back off exponentially from 0.5 s, capped at 32 s, with full jitter.
  - Release the request-gate slot while sleeping.
  - When retries are exhausted, raise `CloudRateLimitError` carrying `retry_after`, and have the orchestrator catch it.
  - Replace `(None, 0)` with a typed failure: `timeout`, `rate_limited`, `overloaded`, `bad_request`, `parse` or `length`.
- **Typed partial results on budget exhaustion.** Swarm wall caps and token caps end in `budget_exhausted{kind, done, remaining}`, never an error that throws away gathered work.
- **Real accounting.** Price input, output, cache-read and cache-write tokens separately from response `usage` at the call site. Wire `record_usage` and `record_token_usage`. Otherwise delete the budget UI that claims enforcement.
- **Prompt caching for Anthropic BYOK.** Mark the system block `ephemeral`, plus the stable prefix of swarm worker prompts. The grounding text is rebuilt per worker today (`concept_generate_swarm.py:244-248`).
- **Per-call telemetry.** Record duration with and without retries, attempt number, time to first token, request id, stop reason, and cached versus uncached tokens. `dogfood_report.py` can then tell queueing from retries from server time.
- **One model registry.** One record per model: aliases, provider, locality, context window, max output, four-class price and capabilities. Use a bundled file the user can edit; no phone-home. OCC's four disagreeing price tables are the anti-example.
- **Explicit per-stage `num_predict`** for the coordinator and synthesis.

### 5.4 Indexing quality

- **One canonical extension-to-language registry.** Derive it from Rust `prep_engine.detect_language`; every Python and Rust table reads from it. Add a parametrised test that each table covers the ESM and CJS extensions.
- **Version stamps.** Stamp `trace_manifest.json` with a parser-table version and `atlas.json` with a generator version. A mismatch marks the index stale, so parser and generator fixes reach existing projects.
- **Drop or demote edges to missing targets** before degree, chain and impact calculations.
- **Allowlist `.github/`** and the other kept dot-dirs, and add `*.yml`/`*.yaml` under them.
- **Cross-file call edges** (L). Only TypeScript emits `calls` edges today, and only within a file. Short term, tell agents in the tool descriptions to use Claude Code's LSP tool for single-symbol navigation when it is available, and `prep_impact` for cross-file, cross-language and doc-to-code blast radius.
- **Churn-weighted hub ranking (low).** The real client picks "core files" by git modification count. Blending churn into centrality would surface files people actually work in.

### 5.5 Testing and release process

**a. Static gate.** ruff `F821` (undefined names), and mypy on the touched modules, in CI.

**b. Claude Code client-contract suite** (`tests/client_contracts/`). Each test names the docs URL or changelog version it pins. It checks:
- instructions ≤ 4,096 chars
- tool name plus `mcp__prep__` prefix < 128 chars
- input schemas validate
- results under 50K, or `maxResultSizeChars` set
- prompt message shape
- error text present with `isError`
- `initialize` makes no daemon call
- annotations match what the handlers do

**c. Real-client harness.**
- Run a pinned `claude --print` with an isolated `HOME` and `CLAUDE_CONFIG_DIR`. Point `ANTHROPIC_BASE_URL` at a local mock of `/v1/messages` (JSON and SSE) and `/v1/messages/count_tokens` that scripts one `tool_use` for `mcp__prep__prep`.
- Record every JSON-RPC frame the client sends: `initialize` `clientInfo`, capabilities (roots, elicitation) and `tools/list` cadence. Store them as golden fixtures.
- Also assert that the plugin's skill text and `SessionStart` context reach the model request.
- OCC's `scripts/plugin-e2e.mjs` shows the shape. Reimplement it in Python.

**d. Compatibility watch.**
- A scheduled job reads the public Claude Code `CHANGELOG.md`, the npm version and mcp-remote releases. It filters for MCP, hook, plugin, skill, output-limit and timeout terms, and opens one review issue.
- Keep two markers, "seen" and "validated". The validated marker advances only after the issue exists, so a failed run retries.
- LLM triage, if any, is advisory and proposals-only. It never edits code.
- When the client version changes, re-record the harness fixtures; the diff becomes the review item.

**e. Release gating.**
- Build once and test the installed artifact.
- Write a receipt whose gate list comes from real step outcomes. OCC hard-codes its gate list, which makes it a claim rather than evidence.
- Publish that exact artifact, then verify the registry digest and do a clean install afterwards. For `prep-engine` wheels, compare the PyPI digests.

The provenance reader also reported problems in `release.yml`: an undefined `needs.get-version`, smoke checks that only warn, and `cancel-in-progress` on releases. These were not re-verified in this pass.

## 6. Anti-patterns to avoid

Both OCC and SourcePrep have these. Some come from OCC alone.

- **Tested but never wired in.** OCC has `RateLimiter`, `PromptCache`, sessions, checkpoints and a scheduler, all unit-tested and none on the live path. SourcePrep has `CloudRateLimitError`, `BudgetThrottle.record_usage`, `check_budget`, the immune `alert_queue` producer, and `tool_status`/`tool_hi` in server mode. Rule: at least one test per feature goes through the real call path, unmocked.
- **Regex denylists as security.** OCC's injection check is easy to bypass. Its sensitive-path list is case-sensitive (`.ENV` passes on APFS) and ignores symlinks. Its SSRF check passes `[::ffff:127.0.0.1]`, NAT64 addresses, `localhost.` and `*.nip.io`, and the fetcher then follows redirects without re-checking. If SourcePrep's `/api/llm/proxy/*` endpoints stay, resolve the host, check it with `ipaddress`, and re-check on every redirect hop.
- **Weak routing signals.** OCC's cost cascade judges success by "the API call did not throw", and its complexity score is a substring keyword heuristic. If SourcePrep ever escalates from a small to a large model slot, escalate on verified failures only: a JSON parse failure, a validation rejection, a `length` stop.
- **Compaction that breaks message pairing.** OCC's compactor keeps the last six messages and can drop the `tool_use` that a kept `tool_result` belongs to. Any trimming SourcePrep does in prompts must cut on tool-call/result boundaries.
- **Claims without evidence.** Examples: OCC's receipts list gates that never ran, its README calls the code "clean-room", and its "1,008 unit tests" is an assertion count (617 static assertion sites, no test functions).
- **Silently overriding an explicit user choice.** OCC's cascade replaces a user's `--model`.
- **Unpinned `npx -y`.** OCC runs package commands with no version pin.

## 7. OCC as a reference: what to trust

- **Mirrors upstream (backed by changelog-sourced tests):**
  - Hook contracts: exit code 2 blocks, `onFailure: "block"`, `updatedMCPToolOutput` applies only to `mcp__` tools.
  - `Read` `allow_large`.
  - `--max-turns` counts every model request.
  - The plugin and skill layout, validated against real Claude Code 2.1.283.
- **OCC's own invention:**
  - The optimize cascade.
  - Subagent caps of 10 turns, depth 2 and 4 background agents.
  - The whole release pipeline.
- **Stub or partial:**
  - MCP client: no `mcp__` namespacing; tools never deferred; ToolSearch is a substring filter. Its SSE transport POSTs to the stream URL and so cannot talk to SourcePrep. It ignores `instructions`, `isError` and non-text content.
  - Prompt caching and retries are not wired.
  - `SessionStart` is never fired; `additionalContext` is ignored.
  - `AGENTS.md` is never read.

OCC is useful for reading how a Claude-Code-shaped loop is put together, and for finding the gaps listed above in less careful clients. Use the official docs and a real-client harness as the source for any contract SourcePrep depends on.

## 8. Dogfood findings

All found while using `prep` tools during this review. Consolidated copies are saved with `prep_observe` under the `dogfood:` prefix.

- **OCC indexed with no code structure.** All 96 `.mjs` files are file nodes with `language: null`. The atlas hubs are `.txt`/`.md` files and phantom paths such as `~/.claude/settings.json`. `TESTS:` lists `test.mjs/`. Symbol search found nothing for `createAgentLoop`, `McpClient` or `ContextManager`. `prep_impact` reported no dependents for `registry.mjs`, which has three importers. (M19, M21, M23)
- **Stale index, confident answers.** The OCC index dates from 2026-08-26, and the repo moved twice after that. `prep_search` answered with "high" confidence from summaries that are now false, with no staleness hint. (M23)
- **Docs over code.** Several code questions about SourcePrep returned Phase planning docs and no code. Examples: client budget detection, SSE project resolution, AIMD concurrency, Retry-After parsing. The query-terms diagnostic flagged `clientinfo` as not found, which looks like a camelCase tokenisation miss. Already tracked as Phase 136 Part 01, still open.
- **Stale line numbers in worktrees.** Symbol hits in this worktree were 18-29 lines off. The index is built from the main checkout.
- **`prep_impact` inflated and incomplete.** Doc edges inflate the dependent list, and 11 of 21 code importers of `llm_client.py` are missing. (H1)
- **`[tip: call prep]` after `prep` was called.** The flag is set only when `prep` returns, so parallel calls in the same turn race it.
- **`PROJECT_SELECTION_AMBIGUOUS` from inside a registered worktree.** The daemon-hosted session had no cwd, and the server never asks for roots, so it had nothing to route on. (M2, §5.1a)
- **One `prep_search` returned `Error:` with an empty body.** (§4.4)
- **What worked well:**
  - LOCATE routing: `where is handle_initialize` found the exact method in both server modes.
  - OCC "where is X" searches put the right file first, with accurate LLM summaries.
  - The README summary noticed OCC's contradictory test counts on its own.

## 9. Open questions

- Does mcp-remote relay server-to-client requests (`roots/list`, `elicitation/create`) between the daemon and Desktop? The roots and elicitation plans for the Desktop path depend on it. Test it in the §5.5c harness.
- Does current Claude Code consume `structuredContent`, `outputSchema` or `resource_link`? This is undocumented, so keep text complete.
- Are read-only or idempotent calls retried once on reconnect? This was stated by one docs reader but not found by the second.
- Is the plugin MCP tool name really `mcp__plugin_<plugin>_<server>__<tool>`? This was not confirmed, and it matters for permission rules and hook matchers in a plugin.
- A third-party report says the Desktop code agent ignores `anthropic/maxResultSizeChars`. Not official.
- The `release.yml` issues in §5.5e need a look.
