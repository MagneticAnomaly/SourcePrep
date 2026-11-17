# Claude Code client review: what SourcePrep should take from open-claude-code

Date: 2026-11-17. Part of Phase 154; see [README.md](README.md) for the full document set, which expands every section below. Internal doc: `docs/Phase*` is on the denylist in `tools/build_public_mirror.py`. Section 4.1 describes an unfixed daemon exposure, so keep it internal until that is fixed.

Revised later on 2026-11-17, after the numbered documents 02-13 were written and checked (workflow run `wf_9321eb06-590`). Where this summary and a numbered document disagree, the numbered document is the later and more careful reading. Corrections are made in place and name the document that holds the detail. The most material: C1 is already fixed on local `main`, but not on this branch or on `origin/main`, and CI's Python suite cannot collect; the dominant client name is the Desktop Code tab's, as the review's own Code-tab calls show, but which connection supplies the compact instructions is open (Q25); Claude Code's one-time repeat of read-only and idempotent calls after a dropped connection is documented, for HTTP servers and claude.ai connectors only (Q3); the docs-over-code and line-drift results in section 8 have different causes from those first given; and 5.2a's first reason for anchoring the PreToolUse matcher was wrong for Claude Code. Section 10 lists the identifiers the later documents added.

## Summary

We reviewed `ruvnet/open-claude-code` (OCC) to see what SourcePrep could learn from Claude Code: its architecture, model handling, MCP client, extensibility and release process. OCC itself turned out to be a weak source of code but a useful map. We got the real value by cross-checking OCC against three other sources: the official Claude Code docs and changelog, the decompiled Claude Code 0.2.9 bundle in OCC's `archive/` (used for behaviour only), and SourcePrep's own audit log of real client traffic. Every finding in the first draft went through an adversarial verification pass; facts added in the revision were checked by the writer and checker of the numbered document that found them. Of 106 checked claims, 75 were confirmed, 25 partly confirmed, 1 refuted and 5 could not be verified.

What came out of it:

1. **Claude Code's MCP client gives servers far more to work with than SourcePrep uses.** It defers tool schemas behind ToolSearch and lets a server force-load tools. It answers `roots/list` with the session's directories and supports elicitation. Its hooks can inject up to 10,000 chars of context at session start, on resume, after `/clear` or compaction, and in a forked session, and can call MCP tools directly. Plugins bundle all of that into one install. SourcePrep uses none of it.
2. **Three live defects are critical.** Every swarm coordinator and synthesis call fails with a `NameError` (since 2026-11-15; fixed on local `main` by `c3f74e66`, not yet on this branch or on `origin/main`). Deep enrichment silently empties the semantic index of any project that never set a scope. The daemon is open to DNS rebinding by default, which exposes API keys, file contents and destructive endpoints.
3. **The Python import parser corrupts dependency data.** The default Rust analyzer records `from pathlib import Path` as an import of a SourcePrep file that happens to define `path`. It never detects relative imports. Hub ranking, `prep_impact` and the pre-edit brief are wrong for every Python project, SourcePrep included.
4. **The client that sends most of our traffic is not recognised.** 685 of 1,026 named tool calls come from `local-agent-mode-prep (via mcp-remote …)`, the Desktop Code tab: this review ran in Code-tab sessions, and its own calls are audited under that name (03_CLIENT_CONTRACT.md CC-61, CC-63). Our client table looks for the substring `claude`, so these calls get the generic 24K budget, and their connection is sent the verbose instructions. Yet the review's own sessions received the compact instructions, which need a name containing `claude` or `gemini`. Which connection supplied them is open; settle it before changing the matching rule (Q25).
5. **Four product changes would pay off most.**
   - Answer project selection from `roots/list`, so `PROJECT_SELECTION_AMBIGUOUS` goes away.
   - Ship a Claude Code plugin. Its `SessionStart` hook would re-inject prep context after compaction and in worktrees, where `SOURCEPREP.md` is missing today.
   - Fix the setup instructions, which currently tell Claude Code users to write a file Claude Code never reads.
   - Rewrite the server instructions and set `alwaysLoad` on `prep`.
6. **Copy nothing verbatim from OCC's `v2/src` or `archive/`.** OCC's entry point declares a decompilation basis, so a DCO sign-off cannot cover that code. The scripts that do not touch Anthropic code (test harness, release gating) are clean MIT. They are short, so reimplement them anyway.

No code was changed during this review.

## Fix first

| # | Item | Why | Where | Effort |
|---|---|---|---|---|
| 1 | Bring `c3f74e66` (the hold-helper import, already on local `main`) to this branch and `origin/main`; make CI's Python suite collect; add a ruff `F821` gate after clearing its 20-finding baseline | Every swarm coordinator and synthesis call fails on any tree without `c3f74e66`, and CI never ran the tests that catch it | `src/prep/core/swarm_orchestrator.py:27`, `.github/workflows/security-audit.yml:96`, `src/prep/core/walker.py:25` | S |
| 2 | One tri-state `resolve_included_paths` helper | Deep enrichment empties the code index of unscoped projects | `post_flight.py:208`, `build.py:34-58`, `watch.py:112`, `scope.py:50` | S |
| 3 | Host-header check, default per-install token, redact keys in GET, 0600 config files | DNS rebinding exposes keys, files, destroy endpoints and an SSRF proxy | `src/prep/server.py:213-251`, `config_manager.py:497-499` | M |
| 4 | Fix `extract_import_from` (module name and relative dots); filter doc edges out of impact | Python import graph is wrong, so hubs, impact and pre-edit brief are wrong | `engine/crates/prep-parser/src/python.rs:421-461`, `trace/index.py:566-644` | S |
| 5 | Claude Code setup: `.mcp.json` + `mcpServers`, or `claude mcp add` | Generated config and docs target a file Claude Code ignores | `src/prep/mcp_config.py:81-86`, `packages/ui/src/config/mcpSetup.ts:38-53`, `docs/MCP_ONBOARDING.md` | S |
| 6 | Record the client version and the roots and elicitation flags in the audit log; recognise `local-agent-mode` once Q25 settles which connection supplies the compact instructions | The dominant client gets the wrong budget and instructions | `src/prep/mcp/server.py:161-191, 233-236, 4406-4416` | S |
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

1. Official Claude Code documentation and the public changelog (top entry read: 2.1.326; the CLI that connected through the stdio wrapper on 2026-11-17 was 2.1.325, per 03_CLIENT_CONTRACT.md CC-62). Two independent agents read them.
2. SourcePrep's own telemetry: `~/.local/share/sourceprep/audit_log.db` (`mcp_tool_call` rows) and the launchagent daemon logs, opened read-only. A third source was found after the first draft: the stdio proxy's own log (`.sourceprep/logs/mcp-stdio.log` and three rotations in the main checkout, written through `prep-mcp-wrapper.sh --log-file`), which records each client's name and version at connection time.
3. The decompiled Claude Code 0.2.9 bundle (`archive/open_claude_code/cli.mjs`, about February 2025). Used to understand older real-client behaviour only. Nothing from it is quoted or ported.
4. OCC `v2/src` (about 10K lines of `.mjs`, MIT), its ADRs, tests, release scripts and Claude Code plugin manifest.

Process. Eleven readers mapped OCC by subsystem and mapped SourcePrep's MCP server, distribution surface and LLM layer. One of them checked how SourcePrep indexed OCC, and another built the docs fact sheet. Nine verifiers then tried to refute about 106 claims against current code on this branch (`24e7bac9`); the four most severe were also re-read by hand. Workflow runs `wf_7be955cc-248` and `wf_382effa5-567`. The numbered documents 02-13 were written and checked in a third run, `wf_9321eb06-590`, which corrected several facts in this summary.

## 2. Provenance: what we may take

- Never touch anything under `archive/open_claude_code/` (the bundle `cli.mjs`, its `LICENSE.md`, `package.json`, `src/` and `docs/`) or `assets/claude-code-0.2.9.tgz`. They are Anthropic proprietary: `LICENSE.md:3` says "All rights reserved". The archive's `src/` and `docs/` are attributed to OCC's author in git, but `src/package.json` names `@anthropic-ai/claude-code-core` with an Anthropic author and the tree sits under Anthropic's licence, so they get the same treatment. The bundle has been in OCC's history since its second commit, so every clone carries it.
- Do not copy anything in `v2/src` verbatim.
  - `v2/src/index.mjs:6` says the package is "Based on ruDevolution decompilation of Claude Code v2.1.91".
  - Several files carry their own derivation markers: `config/settings.mjs:2`, `config/env.mjs:2`, `permissions/checker.mjs:2`, `tools/registry.mjs:3`, `ui/commands.mjs:2`, `ui/app.mjs:2`, and the six tool files that claim Claude Code's exact behaviour (`read`, `write`, `edit`, `bash`, `grep`, `glob`). 02_PROVENANCE.md lists every marker, including those in the README and ADRs.
  - The README calls the code "clean-room", but the same project ran the decompiler. A DCO sign-off cannot certify that we have the right to submit code from it. Take behaviour and ideas, then reimplement from public docs.
- Clean MIT, with no Anthropic content:
  - `scripts/plugin-e2e.mjs` (real-CLI harness with a mock model)
  - `scripts/package-e2e.mjs`
  - `scripts/registry-install.mjs`, `scripts/publish-verified.mjs`
  - `verifyIntegrity` / `fetchBytes` in `scripts/upstream-source.mjs`
  - `.claude-plugin/*.json` and `skills/`
  - `scripts/release-receipt.mjs`, useful only as an anti-pattern (its gate list is hard-coded, §5.5e)

  These are short, so reimplementing is cheaper than tracking attribution.
- MIT, but built to fetch, extract or decompile Anthropic's package: the rest of `scripts/upstream-source.mjs`, `decompile-and-diff.mjs`, `validate-source.mjs`, `validate-decompile-diff.mjs`, `check-claude-release.sh`, `ai-discovery.mjs`, `analyze-discoveries.sh`, `auto-update-capabilities.mjs`, `format-diff-summary.py` and `scripts/test/decompiler.test.mjs`. Take a generic idea from a description at most, with the decompile purpose removed, and never run the pipeline.
- Third-party code is the vendored `@anthropic-ai/sdk` and ripgrep, plus `yoga.wasm` (no licence evidence in OCC) and the `rudevolution` submodule (pinned at `53af4c0`, not initialised, licence unread). If we ever need any of them, take them from upstream, never from this copy.

Suggested guardrail (02_PROVENANCE.md has the code): add four content markers to `CONTENT_REGEXES` in `tools/build_public_mirror.py`: the Anthropic all-rights-reserved notice, `claude-cli-internal`, Claude Code's internal `tengu_` telemetry names, and `rudevolution`. None occurs in tracked allowlisted files today. The mirror gate alone is not enough: it scans only allowlisted paths, skips files over 2 MiB (a wholesale copy of the 7.6 MB bundle would ship unscanned) and never opens archives. Scan the first 64 KiB of oversized files, deny `claude-code-*.tgz` by path, and add a pre-commit hook that runs the same markers over staged files, plus a size check on staged JS files over 2 MiB.

## 3. The Claude Code client contract, and where SourcePrep stands

Each fact below was confirmed in the official docs unless marked otherwise.

| Client behaviour | SourcePrep today | Action |
|---|---|---|
| **Tool deferral.** MCP tools are deferred behind ToolSearch. Tool names are listed when a server connects (docs); that the server `instructions` also load up front was observed in the review's own sessions rather than found in the docs. `_meta["anthropic/alwaysLoad"]: true` force-loads a tool. | No `_meta` on any tool. Instructions are 269 chars (compact) or 568 chars (verbose). The compact text names only `prep` and `prep_projects`. | Set `alwaysLoad` on `prep`, and maybe `prep_search`. Make the instructions list every tool with its trigger phrase, trigger words first. |
| **Text limits.** Instructions and upfront tool descriptions are cut at 4,096 chars; deferred descriptions at 16,384. Tool search matches only within those limits. | Well under the limits, so there is room to spend. | As above. Keep the text byte-stable across sessions: tools sit in the cached prefix. |
| **Large results.** A text result over 50,000 chars is saved to a file and replaced with a reference, unless the tool sets `_meta["anthropic/maxResultSizeChars"]` (up to 500K). | First `prep` call targets 75K for `*claude*` clients, with no final cap. Telemetry max is 12,654 chars, so this does not happen in practice. | Add a final hard cap (about 48K) as a guard. |
| **Read-only annotations.** `readOnlyHint` tools run in parallel with other read-only calls. A call to a `readOnlyHint` or `idempotentHint` tool that was pending when the connection closed can be repeated once on a new connection, for HTTP servers and claude.ai connectors only (Q3). `requiresUserInteraction` forces a permission prompt. | `prep_audit` is marked read-only and idempotent but writes: antibody seeding and status changes, and audit runs. `openWorldHint` is true on local-only tools. Instructions say "all tools are read-only", yet `prep_observe` and `prep_concepts` write. | Correct the annotations and the wording (§4.3). |
| **Roots.** Claude Code answers `roots/list` with the launch directory plus every directory granted through `--add-dir`, `/add-dir` or `additionalDirectories`, and sends `roots/list_changed` when that set changes. | Never sends `roots/list`. Reads non-spec `params.roots` from `initialize`. Daemon-hosted sessions end in `PROJECT_SELECTION_AMBIGUOUS`. | Implement `roots/list` (§5.1a). |
| **Elicitation.** Supported (form and url) in interactive sessions only. | Unused. Ambiguous or unserved project errors tell the agent to go and ask the user. | Elicit a project choice when the capability is advertised (§5.1b). |
| **Transport.** SSE is deprecated in favour of HTTP. Claude Code tries HTTP first, then SSE (2.1.265+). A dropped HTTP/SSE server is retried up to 5 times with exponential backoff from 1 s, and a first HTTP/SSE connect up to 3 times on transient errors. That a stdio first connect is never retried was stated by one docs reader and not verified (Q8). | Legacy SSE only (`/mcp/sse` + `/mcp/message`). `transport.py`'s docstring wrongly says "Streamable HTTP". | Add `POST /mcp` Streamable HTTP, after the Host/token fix (§5.1d). |
| **Timeouts.** A call is aborted after 300 s (network) or 1,800 s (stdio) with no response or progress. Progress resets the timer. Calls move to the background after 120 s. | No progress notifications. Audit polling waits up to 30 s. | Send progress on long calls. |
| **Hooks.** `additionalContext` (10,000-char cap per string) works on `SessionStart` (sources `startup`, `resume`, `clear`, `compact` and `fork`), `UserPromptSubmit`, `PreToolUse` and `PostToolUse`. Handler types are `command`, `http`, `mcp_tool`, `prompt` and `agent`. **`PostCompact` cannot inject context.** | One manual, opt-in PreToolUse script (`tools/prep_pre_edit_hook.py`). No generator or installer for it. | Plugin hooks (§5.2a). |
| **Plugins.** `.claude-plugin/plugin.json` can bundle `mcpServers`, `skills/`, `agents/`, `hooks/hooks.json` and `userConfig` (`${user_config.KEY}`). | None. | Ship one (§5.2a). |
| **Skills.** Discovered only as `.claude/skills/<name>/SKILL.md`. The tool field is `allowed-tools`. | Generator writes a flat `.claude/skills/prep.md` with `tools:`, which never loads. | Fix (§4.3). |
| **AGENTS.md.** Read natively (2.1.277+) only when no `CLAUDE.md`, `CLAUDE.local.md` or `.claude/CLAUDE.md` exists in the working directory or above it, otherwise via an `@AGENTS.md` import. `.claude/rules/*.md` always load, and `paths:` frontmatter scopes them. | Appends a pointer to `CLAUDE.md` and `AGENTS.md`. Never uses `.claude/rules/`. | Move to `.claude/rules/` (§5.2b). |
| **Prompts.** MCP prompts appear as `/mcp__prep__<name>`; arguments are split on spaces. | 9 prompts. Two have an invalid shape (§4.3). | Fix, then use them as user entry points. |
| **`list_changed`.** Honoured in interactive sessions. | Advertised for tools, resources and prompts, but never sent. | Send it, or advertise `false`. |
| **`structuredContent`, `outputSchema`, `resource_link`.** Consumption not documented. | Text only. | Keep text results complete. Treat any structured data as extra. |

### Who actually connects (audit log and client logs, read-only)

| `clientInfo.name` | Version | Calls | Last call | Matches our client table? |
|---|---|---|---|---|
| `local-agent-mode-prep (via mcp-remote 0.8.6 … 0.16.6)`, the Desktop Code tab (the review's own Code-tab calls are audited under it; 03_CLIENT_CONTRACT.md CC-61, CC-63) | `1.0.0` (daemon log) | 685 | 2026-11-17 | **No.** Falls to the 24K default budget and verbose instructions. |
| `claude-code` (CLI) | 2.1.221 to 2.1.325 (stdio log: 611 connections from 2026-08-20 to 2026-11-17; 2.1.325 since 2026-11-13) | 125 | 2026-09-21 | Yes (50K budget) |
| `antigravity-client` | not recorded | 107 | 2026-11-01 | No |
| `rmcp` | 3.0.0 to 3.2.0 (stdio log) | 66 | 2026-11-09 | No |
| `unknown` | not recorded | 20 | 2026-09-06 | No |
| `repro-sse-client` (test harness) | not recorded | 17 | 2026-09-15 | No |
| `Windsurf` | not recorded | 6 | 2026-09-07 | Yes |
| `codex-mcp-client` | 0.150.0-alpha.8 (stdio log: 33 connections from 2026-08-26 to 2026-09-06) | not separable (before the audit's client field) | n/a | No |
| `claude-ai (via mcp-remote 0.16.6)` | `0.1.0` (daemon log) | 0 | n/a | Yes |

The named rows total 1,026 of the 2,114 `mcp_tool_call` rows in the read-only snapshot (up to the 10:13 checkpoint on 2026-11-17); the other 1,088 predate the client field. `claude-code` keeps connecting after its last audited call, and why those sessions recorded no calls is not established. The review's own sessions received the compact instructions, yet every call in the review window is recorded as `local-agent-mode-prep`; which connection supplied the instructions is open (Q25).

The audit row stores neither the client version nor a session id (`server.py:4406-4416`). The version appears only in the INFO "MCP client detected" line (`server.py:3437-3439`), which lands in the daemon log for daemon-hosted sessions and, for stdio sessions run through `prep-mcp-wrapper.sh`, in the stdio proxy's own log. That log is shared by every session on the machine and counts connections, not calls. Nothing in the audit records whether a client sent roots, and the roots line is DEBUG; the DEBUG-level stdio log holds no "Workspace roots from client" line across 668 connections since 2026-08-20, so no stdio client sent non-spec roots either. Recording `client_version` and the roots and elicitation flags in the audit row (#6) keeps this table current. 03_CLIENT_CONTRACT.md has the detail.

## 4. Verified defects

Severity is the verifier's rating after the refute pass.

### 4.1 Critical

**C1. Every swarm coordinator and synthesis call fails.**
- `swarm_orchestrator.py:27` imports `HoldAwareMixin` and `HoldPausedError` only.
- Lines 407-408 call `hold_paused_for_llm` and `raise_hold_paused_for_llm`. Both are defined in `src/prep/services/pipeline/holds.py:159` and `:96`, but are never imported here.
- The `NameError` is raised in the worker thread and caught at 443-451. The call returns `(None, 0)` and logs a WARNING with a traceback.
- Effect: coordinators fall back to an empty plan, and synthesis to the raw-worker union (`concepts_synthesis_failed`).
- Introduced by `8d67ff94` (2026-11-15), which is on this branch and reached `origin/main` the same day (push of `411e3ffd`, then merge `5864bc6e`).
- Already fixed on local `main` by `c3f74e66` (2026-11-17 10:24), which imports both helpers and repairs three other tests `8d67ff94` broke. It is not on this branch and not on `origin/main` (`5864bc6e`). A daemon started before the fix reached its checkout still runs the broken module.
- `tests/test_swarm_orchestrator.py` catches it: `test_coordinator_produces_plan`, `test_synthesis_produces_cross_group_insights` and `test_full_swarm_happy_path` go through the real `_llm_call_with_timeout`, mock nothing past it, and fail on the broken tree. They were not among the suites the commit reports, and CI could not run them: the Security Audit workflow's Python job (`.github/workflows/security-audit.yml:96`) stops at collection with 268 errors, 266 of them `No module named 'prep_engine'` (265 through the module-level import at `src/prep/core/walker.py:25`) and 2 a missing `playwright`. The workflow's twelve most recent runs, back to 2026-09-21, are eleven failures and one cancellation, so a red result carried no signal.
- Fix: the import (`c3f74e66`). Then make the CI suite collect (build `prep_engine` or install the wheel `engine-wheels.yml` builds, and handle `playwright`), and add ruff `F821` to CI and pre-commit. The gate cannot start as a hard failure: `ruff check --select F821 src/prep` reports 20 findings on this branch, 2 of them C1, one a latent runtime `NameError` at `src/prep/core/index.py:277` and three in unreachable code at `src/prep/mcp_config.py:158-160`; fix or baseline them first (§5.5a, 07_DEFECTS_CRITICAL_HIGH.md).

**C2. Deep enrichment empties the semantic index of every project that never set a scope.**
- `post_flight.py:208` computes `included_paths = sorted(compute_index_membership(project_id))`.
- `compute_index_membership` (`project_helpers.py:692-708`) returns an empty set when no scope exists. `index.py:412-433` treats `[]` as "embed nothing", and `index.py:716-760` then writes an empty index (`mode="empty_scope"`) over the previous one.
- This runs after every deep-enrichment group (`orchestrator.py:3307-3308`). No project-creation path writes `included_paths`.
- `projects/build.py:34-58` already handles this correctly: a never-touched scope means the whole repo. That logic was fixed once, on the manual path only.
- Live evidence: OCC's `.sourceprep/manifest.json` shows `build.mode: "empty_scope"`, `files_total: 0` (attributing it to post-flight is inferred; that run's pipeline logs were not read, Q30). On the review machine 11 of the 17 embedded-mode manifests show `empty_scope`; 6 of those projects have no `included_paths` key, which is C2's precondition (named scopes were not checked). The defect dates from merge `57706547` (2026-04-28), which dropped the `or None` that protected unscoped projects. SourcePrep's own two-file CodeIndex is not a C2 case: its scope is set explicitly to two Phase READMEs (§8).
- Fix: one `resolve_included_paths` helper that returns `None` for a scope never set, used by post-flight, `build.py`, the watcher (`watch.py:112`, which today also ignores named scopes) and the scope path (`scope.py:50`, which collapses `None` to `[]` like post-flight). Make automatic builds refuse to replace a populated index with an empty one, say `code index empty (scope)` in the response header (#14), and queue a one-time rebuild for existing victims. Add a regression test that captures the raw argument; the shared `dummy_project` fixture models only the cleared state. Whether deleting the last named scope means "never set" or "cleared" is a product decision.

**C3. The daemon is exposed to DNS rebinding and to cross-site simple requests by default.**

What is wrong:
- `src/prep/server.py:213-251` has CORS plus a token check that runs only when `PREP_DAEMON_TOKEN` is set. Only the Tauri launcher sets it; `prep serve` and the launchagent do not.
- Nothing validates the `Host` header.
- After rebinding, a web page is same-origin with the daemon.
- Without rebinding, the CORS policy (`server.py:213-233`) admits every `localhost` and `127.0.0.1` port with credentials, so script in a page served by any local web server can read every GET response and pass preflight for writes.
- Live check on the review machine (read-only): the launchagent daemon runs with no `PREP_DAEMON_TOKEN`, a request with `Host: attacker.example:8400` got 200 from `/health`, and `GET /global/config` under that Host returned a saved endpoint with a non-empty `api_key` (presence only).

What that page can do:
- `GET /global/config` and `GET /settings` return saved LLM API keys.
- `GET /projects/{id}/file` returns any file the project globs allow, with no `.gitignore` check. With `POST /projects` (any existing directory) plus `PUT /projects/{id}` (include globs), this becomes an arbitrary-file read.
- Exfiltrate source: `PUT /global/config` repoints an LLM endpoint, and a body-less `POST /projects/{id}/pipeline/rebuild` then sends source code and the bearer key to the attacker. Body-less POSTs like that run cross-site even without rebinding.
- Destroy data with `DELETE /projects/{id}/index/destroy`.
- Get a full MCP session: `/mcp/sse` accepts a request with no `Origin`, which is what a same-origin GET sends, and `/mcp/message` has no origin check.
- Use `/api/llm/proxy/*` as an SSRF primitive. The routes do call `is_safe_url` (`llm.py:162-198`), but `provider` comes from the caller and defaults to `ollama` (`llm.py:236-240`), for which the guard admits any host except two literal metadata names. For other providers a DNS failure counts as safe and `requests` re-resolves at connect, and redirects are followed without a re-check. `/proxy/test` returns the first 100 characters of a non-200 body.

Related:
- `ui_config.json` and `prep_settings.db` hold the keys in plaintext with mode 0644.
- `audit_log.db` (the query text of every MCP call) and `registry.db` are 0644 as well, with their `-wal` and `-shm` files.
- Gemini keys travel in URL query strings, so a failed Gemini call puts the key into exception text. That text reaches log lines, the token-exempt `GET /events` stream (which carries every INFO-and-above log line; `server.py:239` exempts it) and proxy error bodies, and the `x-api-key` and `api-key` headers would follow a cross-host redirect (proposed M27, §10).

Fix (07_DEFECTS_CRITICAL_HIGH.md has the layered design):
- A loopback Host allowlist (`127.0.0.1`, `localhost`, `::1`, plus `PREP_ALLOWED_HOSTS`) as the outermost middleware, with its own `host:port` parser. Starlette's `TrustedHostMiddleware` splits on the first `:` and misreads `[::1]:8400`, and `tauri.localhost` is an Origin, not a Host. About 61 test files build a `TestClient` with Host `testserver` and need a conftest change.
- A default per-install token in `data_dir`, mode 0600, read by the MCP server and dashboard.
- Redact `api_key` in GET responses; write config files 0600.
- Send the Gemini key in `x-goog-api-key`.
- Origin allowlist on state-changing routes, an exact CORS origin list instead of any localhost port, and the same check on `POST /mcp/message`.
- One `safe_fetch` for every LLM proxy and test route: explicit provider, a vetted resolved address, no redirects, no raw body text.
- A key-scrubbing `logging.Filter` attached to every handler: those on the root logger, `BroadcastLogHandler` included (`server.py:54-64`), and the per-run DEBUG `FileHandler` that `PipelineFileLogger` adds to the `prep` logger (`pipeline_logger.py:83-94`). Alternatively, install the scrubbing once through `logging.setLogRecordFactory`. A filter on a logger itself never sees records propagated from child loggers. Also scrub `str(e)` in API errors.
- Order: Host, Origin, file modes and key hygiene first; redaction with its dashboard change, and `safe_fetch` alongside it; the per-install token last, in warn mode for one release before enforce.

### 4.2 High

**H1. The Python import graph is wrong in the default Rust analyzer.**
- `extract_import_from` (`engine/crates/prep-parser/src/python.rs:421-461`) has two bugs:
  - It assigns `module_name` from every `dotted_name` child, so `from M import a, b` records `b`.
  - It counts `.` tokens among direct children, but tree-sitter-python puts the dots inside `relative_import > import_prefix`. Relative imports are therefore never detected.
- The resulting `ext:<Name>` nodes are matched case-insensitively against a global public-symbol table (`prep-graph/src/lib.rs:476-488`). On disk:
  - 184 `from pathlib import Path` edges point at `src/prep/core/swarm_event_logger.py`, which has a property named `path` (`:70-71`). Of the 208 `imports` edges into that file only one is real, and SourcePrep's own atlas lists it as one of five hub files (`SOURCEPREP.md:116` in the main checkout).
  - 24 `typing.List` edges point at `role_overrides_store.py`.
- `prep_impact` on `llm_client.py` misses 11 of its 21 code importers. It also counts 16 markdown `references` edges as dependents: `trace/index.py:566-644` has no edge-kind filter, while `pre_edit.py:41` already excludes `references`, `links_to` and `contains`.
- The Python fallback analyzer (`python_analyzer.py:144-150`) is correct but is not the default engine.
- Fix:
  - `child_by_field_name("module_name")`, plus dots read from `import_prefix`.
  - Add Rust tests for `from a.b import c, D` and `from .x import y`.
  - Default `get_impact_graph` to exclude doc edge kinds.
  - Restrict `prep-graph`'s Strategy 3 leaf-symbol lookup: 23 of the bogus edges come from `node:path`, `path` and `os.path` specifiers that the parser already records correctly, so the parser fix alone leaves them. Never resolve `node:` or non-first-party specifiers through the symbol table, and drop symbol names defined in more than one file.
  - Stamp a parser version into `trace_manifest.json` so existing graphs rebuild (§5.4).
- Hub ranking, impact and the pre-edit brief all improve for every Python repo.

**H2. Claude Code setup points at a file and key Claude Code never reads.**
- `mcp_config.py:81-86` emits `.claude/mcp.json` with `{"servers": …}`.
- `packages/ui/src/config/mcpSetup.ts:38-53` repeats it, and marks it the primary path.
- `docs/MCP_ONBOARDING.md:38-62` repeats it. Its "global" hint, `~/.claude/settings.json`, is also wrong: user-scope servers live in `~/.claude.json`, written by `claude mcp add --scope user`.
- This repo's own tracked `.claude/mcp.json` has the same shape. It was added in `856f6e61` (2026-04-01). `b390ecb7` and `6b6cdfb8` (both 2026-06-23) added a server to it and reverted that after finding Claude Code did not read it; the lesson reached `CLAUDE.md:264` but not the generators. The public docs site renders the same `MCP_TOOLS` entries (`websites/apps/docs/src/app/mcp/terminal/page.tsx:4`).
- Fix:
  - Project scope: a root `.mcp.json` with `{"mcpServers": {"prep": …}}`.
  - User scope: print the exact `claude mcp add` command.
  - Add a test that pins the shape.

### 4.3 Medium

| ID | Defect | Evidence | Effort |
|---|---|---|---|
| M1 | The dominant client is unrecognised: `local-agent-mode-prep (via mcp-remote X)`, the Desktop Code tab (its review calls are audited under this name; 03 CC-61, CC-63), matches no `_CLIENT_BUDGETS` key. Its connection gets the 24K budget and verbose instructions; which connection supplied the compact instructions the review's sessions saw is Q25. | `server.py:161-191`, `233-236`; audit log | S |
| M2 | Roots never requested. The single-project shortcut counts unserved projects, so one served + one off project ends AMBIGUOUS. Only `prep` and `prep_search` accept `working_dir`, and a relative `working_dir` resolves against the daemon's cwd. | `server.py:3396-3427`, `874-942`, `836`; `mcp_sse.py:68-80` | M |
| M3 | `resources/read` bypasses Serve-over-MCP: a broad `except` swallows `ProjectNotServedError` and reads from the URI's id. The daemon does not re-check. `prep_projects` and the AMBIGUOUS error both list off-project ids. | `server.py:3585-3588`; same pattern at `3483-3486`, `3548-3551` | S |
| M4 | stdio dies on one malformed line: `transport.py:95` imports `PARSE_ERROR` from `errors.py`, which does not define it. A JSON batch raises before `handle_request`'s `try` (`server.py:5005-5009`). | `transport.py:91-118` | S |
| M5 | stdio is serial: no parallel calls, and `ping` and `notifications/cancelled` are unread during a call. Cancellation is unsupported on every transport. | `transport.py:80-109`; `server.py:5011-5015` | M |
| M6 | Annotations misstate side effects (§3). SourcePrep's own HTTP helper retries a POST after a `ReadTimeout` (`server.py:470-531`; §4.4), so `prep_audit action=verify` can start a duplicate audit. Claude Code also repeats a pending call to a `readOnlyHint` or `idempotentHint` tool once on a new connection after a connection closes, for HTTP servers and claude.ai connectors (Q3). That does not reach today's stdio wrapper or the mcp-remote Desktop path, which the client sees as a stdio server, but it will once 5.1d serves Streamable HTTP; never mark a writing tool read-only or idempotent. The generated rules also offer a blanket `mcp__prep` allow rule, which approves the writing tools (`rules_generator.py:721-727`). | `mcp_tools.py`; `server.py:2742-2778`, `3137-3142` | S |
| M7 | `prep_concepts` approve, archive and answer can never succeed: dispatch drops `concept_id`, `question_id` and `answer`. | `server.py:4919-4933` vs `2211-2253` | S |
| M8 | `prep-onboard` and `prep-health` return message `content` as an array with empty embedded resources. The MCP TS SDK validates `PromptMessage.content` as one block and rejects them. | `server.py:4050-4092`, `4218-4262` | S |
| M9 | The generated skill never loads: flat `.claude/skills/prep.md` with `tools:`. The generator also refuses to overwrite an existing file, so a corrected template would never land. | `rules_generator.py:1217-1266` | S |
| M10 | Worktrees: `SOURCEPREP.md` and `.sourceprep/` are gitignored and written only at the registered path. The tracked pointer then claims "this project has not been indexed on this machine yet", which is false in every worktree session. | `rules_generator.py:890-893`; this worktree | M |
| M11 | `paperclip_skill.py:30` resolves to the nonexistent `src/packages/paperclip-skill`, so the dashboard's install-skill button fails. Wheels would not ship the skill either. | `paperclip_skill.py:30` | S |
| M12 | A2A: three of four skills import `_handle_prep_*` from `prep.mcp_server`, a backward-compatible re-export module that defines no such functions, so they always return a placeholder. A handler is built per request, so `tasks/get` never finds anything. A missing `project_id` falls back to the first project and bypasses the Serve gate. | `a2a/handler.py:246, 315, 339`; `opportunities.py:352-354, 363-365` (first-project fallback), `368-372` (per-request handler) | S |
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

[08_DEFECTS_MEDIUM_LOW.md](08_DEFECTS_MEDIUM_LOW.md) numbers these items L1-L22 in the order below, one ID per sub-bullet, or per bullet where a bullet has none. It also proposes M27 and L23-L26 for verifier findings this summary had no ID for (§10). [10_IMPLEMENTATION_PLAN.md](10_IMPLEMENTATION_PLAN.md) schedules all of them.

- Protocol hygiene:
  - `protocolVersion` is pinned to `2024-11-05` under a comment that says spec 2025-11-25.
  - `list_changed` is advertised but never sent; `resources/updated` is sent without a subscription.
  - The `completions` capability is not advertised, and completion values are dicts where the spec wants strings (`server.py:64-66, 3442-3448, 4268-4327`). File-path completion also always returns nothing, because `handle_completion` reads a `files` key (`server.py:4290-4294`) that `GET /projects/{id}/files` never returns (it returns `{path, tree}`, `files.py:300`).
- Error reporting:
  - The rate-limit error passes its arguments in the wrong order, so the wire code is a string (`server.py:4341-4344`).
  - Exceptions with an empty `str()`, such as an `httpx.ReadTimeout` on the retried daemon request, reach the client as a JSON-RPC -32603 error with an empty message (`5053-5058`). That is the likely source of the bare "Error:" agents saw (§8); the link was not checked against the client.
  - `MethodNotFound` messages are prefixed twice.
- POST and PATCH are retried after a `ReadTimeout`, so writes can be duplicated (`server.py:470-531`).
- The standalone HTTP transport's Origin check is prefix-based, so `localhost.evil.com` passes (`transport.py:136`). `POST /mcp/message` has no Origin check.
- Before the first citation, `prep_search` emits a project header, two overlapping concept blocks, and subsystem, query-terms and confidence lines.
- The `[tip: call prep]` footer reappears after `prep` for three reasons: `_prep_called` is set only when `prep` returns (`server.py:4537`), so parallel calls in the same turn race it; every `GET /mcp/sse` builds a new `MCPServer` (`mcp_sse.py:68-80`), so each mcp-remote reconnect resets it; and a `prep` call that raised never sets it.
- Schema drift between tool schemas and handlers:
  - `prep_impact` declares `required []`.
  - `prep_audit` handles `roadmap`, which is not in its enum.
  - Parameters such as `antibody_id`, `status`, `tier`, `limit`, `trace_expand`, `compression`, `node_id`, `edge_kinds` and `max_nodes` are used but not declared.
  - `synthesize` is advertised but does nothing.
- Citations carry a path but no line range. Chunk spans exist but are dropped twice on the way out (`index.py`, `search.py:391-450`).
- LLM client:
  - No prompt caching for Anthropic.
  - The `batch_profiles.py` regexes misread dotted Claude ids (`\\.` in raw strings).
  - `concept_validate_swarm` hardcodes a pool of 5.
  - Ollama Cloud using the user's tier is deliberate (no rate headers, ollama#15663), so record it as a concept rather than "fix" it.
- `.tsx` is parsed with the plain TypeScript grammar.
- The pre-edit hook takes the daemon URL from the repo's `.sourceprep/project.json` whenever `PREP_PROJECT_ID` is unset (`tools/prep_pre_edit_hook.py:54`, `:74-79`), so a cloned repo can redirect the hook's traffic and inject context. It also sends only an `Accept` header (`:94`), so with `PREP_DAEMON_TOKEN` set the daemon answers 401 and the hook goes silent. Its documented matcher `Edit|Write` (`:20`) misses `NotebookEdit`, although the script reads `notebook_path` (`:69`). It also misses `MultiEdit` on older clients that have it; the current Claude Code tools reference does not list `MultiEdit`.
- This repo's CLAUDE.md is 385 lines against Claude Code's "under ~200" guidance. It points to `_write_agents_md` at `:760` (actually `:1272`), says "6 core tools" (there are 7), and sends agents to `AGENTS.md`, which Claude Code does not load here. It also gives the dashboard dev port as 5174 (`CLAUDE.md:71`, `:78`, `:136`, `:266`), where `scripts/dev.sh:49` and the Vite config (`src/prep/dashboard/vite.config.ts:21`) use 5274 (which port is canonical is Q138), and names `daemon_watchdog.sh` as the LaunchAgent's script (M13).

## 5. Opportunities

[09_OPPORTUNITIES.md](09_OPPORTUNITIES.md) numbers the unlettered bullets of 5.3 and 5.4 as 5.3.1-5.3.7 and 5.4.1-5.4.6, and adds 5.6.1-5.6.36 for candidates not listed here.

### 5.1 MCP server

**a. Resolve the project from the client's roots.**
- Claude Code answers `roots/list` with its launch directory and `--add-dir` directories, and notifies on change.
- To use that:
  - Parse `capabilities.roots` from `initialize`.
  - After `notifications/initialized`, send `roots/list`; re-query on `notifications/roots/list_changed`.
  - Route responses (an `id` with no `method`) to a pending-request map.
  - Count only served projects in the single-project shortcut.
  - Add `working_dir` to all core tools.
- This removes the commonest failure we hit ourselves; this review session ran into `PROJECT_SELECTION_AMBIGUOUS` within its first `prep` call. It is also the commonest error in the audit log: 206 of the 2,217 `mcp_tool_call` rows written up to the end of the review (9.3%), on 47 distinct days (11_DOGFOOD_FINDINGS.md).
- Open question: whether mcp-remote relays server-to-client requests for the Desktop path (Q24). Test it before relying on roots there. For daemon-hosted sessions, also accept a workspace hint baked into the generated config (`?workspace=` or a header).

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
- Once SourcePrep serves HTTP, Claude Code's documented one-time repeat of a pending `readOnlyHint` or `idempotentHint` call after a dropped connection applies to it (Q3), so correct the annotations first (M6).
- Accept requests with or without `Mcp-Session-Id`.
- Ship it only after C3, because it widens the daemon's HTTP surface.

**e. Progress and deadlines.** Emit `notifications/progress` on calls that may run long, such as cold index loads and audit runs. Give every handler an internal deadline of about 45 s that returns partial results plus "still warming, retry in N s", instead of hitting the client's idle or background thresholds.

**f. Shape output for how agents consume it.**
- Put a one-line digest in the first ~150 chars, for example `[project: X] 12 dependents · hub · 3 concepts`. Claude Code's compaction is documented as summarisation: it replaces the conversation, old tool results included, with a structured summary (`context-window.md`, "What survives compaction"; Q17, partly answered). The page describes no cutting of old results to their first characters; that is OCC's micro-compaction, which cuts string results over 200 characters to the first 100 (`v2/src/core/context-manager.mjs:100-103`). The digest-first rule is therefore a layout preference for a reader scanning results, not a guard against trimming. The per-model threshold, and whether any tool results are cleared before the summary, are still open (Q17).
- Emit one concepts block, after the citations.
- Cite `path:Lstart-end`: Claude Code's edit tools require a Read first, and a narrow `offset`/`limit` read is cheaper than a whole file. The span data exists for doc chunks, which are emitted verbatim. For code files the daemon replaces each chunk with a file-level extraction at every LOD (the whole file at LOD 0, a skeleton above; `search.py:403-412`), so code citations need per-symbol line numbers from the trace nodes.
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
  - `SessionStart` with matcher `startup|resume|clear|compact|fork`, all five documented sources (omitting the matcher is equivalent). Injects up to 10,000 chars of live context: the project resolved from `$CLAUDE_PROJECT_DIR`, mapping a worktree to its main project; Serve status; index freshness; top hubs. This replaces the dependency on a gitignored `SOURCEPREP.md` and re-injects context after compaction. After `/clear` and in a forked session the model lacks SourcePrep's context in the same way. A fork is any new session forked from an existing one: `--fork-session` with `--resume` or `--continue`, the `/fork` background copy, `/branch`, or a conversation moved to the background. Make it a `command` hook: `SessionStart` supports only `command` and `mcp_tool` handlers and skips `mcp_tool` ones at launch (Q139). `PostCompact` cannot inject context, so it is the wrong hook for this.
  - `PreToolUse` with an anchored matcher `^(Edit|MultiEdit|Write|NotebookEdit)$`. An `http` hook to the daemon's pre-edit brief, or an `mcp_tool` hook calling `prep_impact`, limited to hub files. Claude Code reads a matcher made only of letters, digits, `_`, `-`, spaces, `,` and `|` as a list of exact tool names, and any other matcher as an unanchored JavaScript regular expression. The anchored form and the plain list `Edit|MultiEdit|Write|NotebookEdit` therefore match the same tools, and either is correct. Today's documented `Edit|Write` (§4.4) misses `NotebookEdit`. The current tools reference lists `Edit`, `Write` and `NotebookEdit` as the edit tools and has no `MultiEdit`; keeping `MultiEdit` in the matcher is harmless and covers older clients that still have it. OCC's hook engine compiles every matcher as an unanchored regex, so there `Edit|Write` does also match `TodoWrite`; Claude Code does not behave that way (03_CLIENT_CONTRACT.md CC-38).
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

These borrow behaviour from the real client as seen in its public changelog and in the archived 0.2.9 bundle (read for behaviour only), reimplemented from scratch. The retry rules (`x-should-retry`, `retry-after-ms`, the 0.5-32 s backoff) come from that bundle, so record a public source for each, such as provider documentation or an open-source SDK, before adopting it (Q65). OCC itself implements none of it on its live path.

- One retry helper for every provider branch:
  - Retry 408, 409, 429, 5xx and connection errors.
  - Honour `retry-after` (seconds or HTTP-date) and `x-should-retry`.
  - Back off exponentially from 0.5 s, capped at 32 s, with full jitter.
  - Release the request-gate slot while sleeping.
  - When retries are exhausted, raise `CloudRateLimitError` carrying `retry_after`, and have the orchestrator catch it.
  - Replace `(None, 0)` with a typed failure: `timeout`, `rate_limited`, `overloaded`, `bad_request`, `parse` or `length`.
- Return typed partial results when a budget runs out. Swarm wall caps and token caps end in `budget_exhausted{kind, done, remaining}`, never an error that throws away gathered work.
- Account for real usage. Price input, output, cache-read and cache-write tokens separately from response `usage` at the call site. Wire `record_usage` and `record_token_usage`. Otherwise delete the budget UI that claims enforcement.
- Cache prompts for Anthropic BYOK. Mark the system block `ephemeral`, plus the stable prefix of swarm worker prompts. The grounding text is rebuilt per worker today (`concept_generate_swarm.py:244-248`).
- Record per-call telemetry: duration with and without retries, attempt number, time to first token, request id, stop reason, and cached versus uncached tokens. `dogfood_report.py` can then tell queueing from retries from server time.
- Keep one model registry, with one record per model: aliases, provider, locality, context window, max output, four-class price and capabilities. Use a bundled file the user can edit; no phone-home. OCC's four disagreeing price tables are the anti-example.
- Set an explicit per-stage `num_predict` for the coordinator and synthesis.

### 5.4 Indexing quality

- Keep one canonical extension-to-language registry. Derive it from Rust `prep_engine.detect_language`; every Python and Rust table reads from it. Add a parametrised test that each table covers the ESM and CJS extensions.
- Stamp `trace_manifest.json` with a parser-table version and `atlas.json` with a generator version. A mismatch marks the index stale, so parser and generator fixes reach existing projects.
- Drop or demote edges to missing targets before degree, chain and impact calculations.
- Allowlist `.github/` and the other kept dot-dirs, and add `*.yml`/`*.yaml` under them.
- Add cross-file call edges (L). Only TypeScript emits `calls` edges today, and only within a file. Short term, tell agents in the tool descriptions to use Claude Code's LSP tool for single-symbol navigation when it is available, and `prep_impact` for cross-file, cross-language and doc-to-code blast radius.
- Weight hub ranking by churn (low priority). The real client picks "core files" by git modification count. Blending churn into centrality would surface files people actually work in.

### 5.5 Testing and release process

**a. Static gate.** ruff `F821` and `E9` (undefined names, syntax errors), and mypy on the touched modules, in CI and a pre-commit hook. Start from a baseline: the check reports 20 undefined names in 11 files today (2 are C1, `index.py:277` is a latent runtime `NameError`, `mcp_config.py:158-160` is unreachable code, and the rest are annotations that belong under `TYPE_CHECKING`). Fix or baseline them, then fail on any new finding. Run it as its own CI job, which needs only ruff; the Python test job cannot collect today (C1).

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
- Keep two markers. The "seen" marker advances only after the review issue exists, in a serialised concurrency group; the "validated" marker advances only after the §5.5c fixtures were re-recorded for that version and the issue was closed. A failed run leaves both alone, so the next run retries.
- LLM triage, if any, is advisory and proposals-only. It never edits code.
- When the client version changes, re-record the harness fixtures; the diff becomes the review item.

**e. Release gating.**
- Build once and test the installed artifact.
- Write a receipt whose gate list comes from real step outcomes. OCC hard-codes its gate list, which makes it a claim rather than evidence.
- Publish that exact artifact, then verify the registry digest and do a clean install afterwards. For `prep-engine` wheels, compare the PyPI digests.

Problems in `release.yml`, confirmed against the file after this summary was first written: `cancel-in-progress: true` for releases (`:12`); release notes that interpolate `needs.get-version.outputs.previous_tag` although the file has a single job, `build-and-release` (`:19`, `:132`); a link to a root `CHANGELOG.md` that does not exist (`:134`); no test step before the build beyond an import check of the engine wheel (`:77`); a macOS smoke step that fails only on a missing app bundle and only warns on a missing sidecar; and a Windows smoke step that never fails and looks for the MSI under a doubled `target/release/release` path (`:183`). Whether these are already known is Q69.

## 6. Anti-patterns to avoid

Both OCC and SourcePrep have these. Some come from OCC alone.

- Features are tested but never wired in. OCC has `RateLimiter`, `PromptCache`, sessions, checkpoints and a scheduler, all unit-tested and none on the live path. SourcePrep has `CloudRateLimitError`, `BudgetThrottle.record_usage`, `check_budget`, the immune `alert_queue` producer (`immune_watcher` is imported only by its test), `tool_status`, `tool_hi`, `tool_audit` (the only consumer of `prep_audit`'s `synthesize`) and `tool_trace_coverage` in server mode, and `_project_has_rules_file` (`server.py:257`), which no production code calls while 13 test sites in seven files patch it. Rule: at least one test per feature goes through the real call path, unmocked.
- Regex denylists stand in for security. OCC's injection check is easy to bypass. Its sensitive-path list is case-sensitive (`.ENV` passes on APFS) and ignores symlinks, and it is applied only to Edit, Write, Read and MultiEdit, so Grep, Glob, NotebookEdit and Bash never reach it. Its SSRF check passes `[::ffff:127.0.0.1]`, NAT64 addresses, `localhost.` and `*.nip.io`, and the fetcher then follows redirects without re-checking. If SourcePrep's `/api/llm/proxy/*` endpoints stay, resolve the host, check it with `ipaddress`, and re-check on every redirect hop.
- Routing signals are weak. OCC's cost cascade judges success by "the API call did not throw", and its complexity score is a substring keyword heuristic. If SourcePrep ever escalates from a small to a large model slot, escalate on verified failures only: a JSON parse failure, a validation rejection, a `length` stop.
- Compaction breaks message pairing. OCC's compactor keeps the last six messages and can drop the `tool_use` that a kept `tool_result` belongs to. Any trimming SourcePrep does in prompts must cut on tool-call/result boundaries.
- Claims go without evidence. Examples: OCC's release receipt prints a hard-coded list of seven gates and checks none of them (`scripts/release-receipt.mjs:14`); on the nightly path those gates do run earlier in the same fail-fast job, so the list is true only by its position, and it omits a gate that did run (the plugin E2E) and the gates that run after it. Its README calls the code "clean-room". Its "1,008 unit tests" is at most a count of executed assertions: `v2/test/test.mjs` has no test functions and 617 static assertion sites, which loops bring to about 1,030 executions (nothing was run).
- An explicit user choice is silently overridden: OCC's cascade replaces a user's `--model`.
- Package commands run unpinned: OCC runs `npx -y` with no version pin.

## 7. OCC as a reference: what to trust

- Mirrors upstream, according to OCC's changelog-sourced tests (this review did not re-check each against Anthropic's docs; `--max-turns` in particular is unverified):
  - Hook contracts: exit code 2 blocks, `onFailure: "block"`, `updatedMCPToolOutput` applies only to `mcp__` tools.
  - `Read` `allow_large`.
  - `--max-turns` counts every model request.
  - The plugin and skill layout, validated against real Claude Code 2.1.283.
- OCC's own invention:
  - The optimize cascade.
  - Subagent caps of 10 turns, depth 2 and 4 background agents.
  - The whole release pipeline.

  Being OCC's own does not make the first two portable. They live in `v2/src`, and `v2/src/index.mjs:6` puts the whole package under the decompilation umbrella, so reimplement them from description only (§2; 02_PROVENANCE.md). The release scripts follow §2's split between clean MIT and decompile tooling.
- Stub or partial:
  - MCP client: no `mcp__` namespacing; tools never deferred; ToolSearch is a substring filter. Its SSE transport POSTs to the stream URL and so cannot talk to SourcePrep. It ignores `instructions`, `isError` and non-text content. Its Streamable HTTP transport returns the whole JSON-RPC envelope on the plain-JSON path, so `tools/list` registers no tools there. Subagents never receive MCP tools: the Agent tool builds the child from a fresh built-in-only registry (`tools/agent.mjs:65-66`; both checked while writing 04_OCC_ARCHITECTURE_CORE.md, not in the ledger).
  - Prompt caching and retries are not wired.
  - `SessionStart` is never fired; `additionalContext` is ignored.
  - `AGENTS.md` is never read.

OCC is useful for reading how a Claude-Code-shaped loop is put together, and for finding the gaps listed above in less careful clients. Use the official docs and a real-client harness as the source for any contract SourcePrep depends on.

## 8. Dogfood findings

All found while using `prep` tools during this review. Consolidated copies are saved with `prep_observe` under the `dogfood:` prefix: five during the review, and two more on 2026-11-17 while the documents were checked. Of those two, `2601997d7f5e` records the context-mode search timeouts, and `b60d07cccd90` corrects the cause `5a9d139d39b8` gave for the docs-over-code results (the two-file `included_paths` scope) and records the `_result_is_empty` gap that hides `prep_impact` results such as "Nodes: 1 | Edges: 0" from `dogfood_report.py`'s empty count. Four of the first five still need amending: `0b29a91f9247` and `adf028811227` point at this file's old path (`docs/CLAUDE_CODE_CLIENT_REVIEW_2026-11-17.md`), `10a214222bc7` attributes the line drift to the worktree, and `5a9d139d39b8` gives the ranking cause, which `b60d07cccd90` corrects without editing it. 11_DOGFOOD_FINDINGS.md has the full record.

- OCC was indexed with no code structure. All 96 `.mjs` files are file nodes with `language: null`. The atlas hubs are `.txt`/`.md` files and phantom paths such as `~/.claude/settings.json`. `TESTS:` lists `test.mjs/`. Symbol search found nothing for `createAgentLoop`, `McpClient` or `ContextManager`. `prep_impact` reported no dependents for `registry.mjs`, which has three importers. (M19, M21, M23)
- A stale index gave confident answers. The OCC index dates from 2026-08-26, and the repo moved twice after that. `prep_search` answered with "high" confidence from summaries that are now false, with no staleness hint. (M23)
- Code questions got docs (the docs-over-code result). Every SourcePrep code question in context mode returned the same two planning docs and no code (client budget detection, SSE project resolution, AIMD concurrency, Retry-After parsing). The cause is scope, not demonstrated ranking bias: SourcePrep's registry sets `included_paths` to exactly `docs/Phase136_Dogfood-fixes/README.md` and `docs/Phase145_Pipeline-UI-Reliability/README.md`, and its CodeIndex (built 2026-11-01) holds those two files, 80 chunks, no code. `clientinfo ✗` is correct for that scope, since the term appears in neither file. The product gap is that `prep_search` never says its code index covers two files (M23). Phase 136 Part 01 stays open on its own May evidence; this review neither confirms nor refutes it.
- Line numbers were stale (the line-drift result). Symbol hits were 18-29 lines off. The SourcePrep trace graph was built on 2026-11-01 from the main checkout, and the offsets are the edits since then: at `a060b6a4` (2026-10-29) the symbols sit exactly at the indexed lines. A main-checkout session would see the same drift; what a worktree adds is that the session cannot tell which snapshot the index describes. (M23, #14)
- `prep_impact` was inflated and incomplete. Doc edges inflate the dependent list, and 11 of 21 code importers of `llm_client.py` are missing. (H1)
- `[tip: call prep]` appeared after `prep` was called. The flag is set only when `prep` returns, so parallel calls in the same turn race it; an mcp-remote reconnect (a new `MCPServer` per `GET /mcp/sse`) resets it, and a failed `prep` never sets it. The audit log has no session id, so which cause applied here is unknown. (L10)
- `PROJECT_SELECTION_AMBIGUOUS` came back from inside a registered worktree. The daemon-hosted session had no cwd, and the server never asks for roots, so it had nothing to route on. (M2, §5.1a)
- Sixteen SourcePrep context searches timed out. In the review window, 16 SourcePrep `prep_search` calls in context mode failed after 35-91 s (15 `ReadTimeout`, 1 `ReadError`); agents saw "Connection closed", "Request timed out" or a bare "Error:". The MCP server's 30 s httpx timeout plus one retry explains the failures at about 60 s; six others are untraced. A probe made while writing 11 reproduced a 65 s `ReadTimeout` with no other tool call in flight. Why SourcePrep context search is slow is not established; the empty "Error:" text is the empty-message path in §4.4. (L5; Q39, Q119)
- What worked well:
  - LOCATE routing: `where is handle_initialize` found the exact method in both server modes.
  - OCC "where is X" searches put the right file first, with accurate LLM summaries. Those answers came from the knowledge-index fallback over 241 LLM summaries, because OCC's CodeIndex is empty (C2); SourcePrep's own searches ran against its two-doc CodeIndex instead, which is why OCC search looked better.
  - The README summary noticed OCC's contradictory test counts on its own.

## 9. Open questions

[12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md) is the full register, Q1-Q139. Q1-Q76 were open at the end of the review and Q77-Q113 were answered during it. Q114-Q138 were added while the documents were checked, and Q1, Q3, Q9, Q12, Q18, Q33 and Q139 were answered then.

- Does mcp-remote relay server-to-client requests (`roots/list`, `elicitation/create`) between the daemon and Desktop? The roots and elicitation plans for the Desktop path depend on it. Test it in the §5.5c harness. (Q24)
- Which connection supplies the compact instructions in a Desktop Code-tab session? `local-agent-mode-prep` is the Code tab, since the review's own calls are audited under it, but that connection is sent the verbose text, so the compact text the review's sessions saw came from another connection. Settle it before changing #6's matching rule. (Q25)
- Does current Claude Code consume `structuredContent`, `outputSchema` or `resource_link`? This is undocumented, so keep text complete. (Q4)
- Why are SourcePrep's context-mode searches so slow? Completed calls took a median of 18.1 s against an 80-chunk index, and 16 failed after 35-91 s (§8). No profile was taken. (Q119)
- A third-party report says the Desktop code agent ignores `anthropic/maxResultSizeChars`. Not official. (Q26)
- Which layer re-serialises tool schemas between the daemon and the model (`integer` shown as `number`, a draft-07 `$schema` added, empty `required` arrays dropped)? (Q40)
- The `release.yml` problems in §5.5e are confirmed (Q109); whether they are already known, and where to fix them, is Q69.

Answered since the first draft:

- Plugin MCP tools are named `mcp__plugin_<plugin-name>_<server-name>__<tool-name>`, with characters outside `A-Z`, `a-z`, `0-9`, `_` and `-` replaced by `_`, and a hook matcher written against the bare server key never fires for a plugin-bundled server (Claude Code MCP docs; Q9). The plugin's allow rules, matchers and `allowed-tools` in §5.2a must use that form.
- Read-only and idempotent calls are retried after a dropped connection, within limits. Claude Code can repeat a call that was pending when a connection closed, once, on a new connection, for tools whose `tools/list` annotations set `idempotentHint` or `readOnlyHint` to `true`, and only for HTTP servers and claude.ai connectors; a call it does not repeat can fail with "connection closed before the tool call was answered" (Claude Code MCP docs, "Mark tools that are safe to call twice"; Q3). The second docs reader and an earlier revision of this summary found no such retry, because the summarising fetches missed that section of a 157 KB page. The retry does not reach today's stdio wrapper or the mcp-remote Desktop path, which is a stdio server to the client, but it will once 5.1d serves Streamable HTTP. M6's rule stands: never mark a writing tool read-only or idempotent.
- Compaction replaces the conversation, old tool results included, with a structured summary, and `SessionStart` hooks matching `compact` run afterwards (Claude Code context-window docs; Q17, partly answered). The per-model threshold, and whether any tool results are cleared before the summary, are still open; §5.1f has the consequence.

## 10. Identifiers added by later documents

This summary owns the defect, fix-first and opportunity IDs. The later documents added these:

- L1-L22 (08): §4.4's items, numbered in order.
- M27 (proposed, 08): API keys reach logs, the token-exempt `GET /events` stream and API error bodies, and key-bearing headers follow cross-host redirects. Medium until C3's Gemini header change lands, low after. Fixed with C3's key-hygiene layer (§4.1; 10_IMPLEMENTATION_PLAN.md task 1.6).
- L23-L26 (proposed, 08): L23, `_get_project_path_sync` ignores the `project_id` it is given; L24, no final size cap on tool results, and `prep_search`'s default size ignores the client budget; L25, SourcePrep-internal instructions and a SourcePrep-anchored concept ship to every client repo; L26, this repo tracks `.claude/scheduled_tasks.lock` and a worktree gitlink.
- 5.3.1-5.3.7, 5.4.1-5.4.6 and 5.6.1-5.6.36 (09), as described under §5.
- CC-01 to CC-63 (03), the Claude Code client facts.
- WP0 to WP8 and their tasks (10), with a table that maps every ID to its task.
- DF1 to DF16 and DQ1 to DQ19 (11), the index-dogfood findings and graded probe queries. DF5, DF9, DF10, DF11, DF13, DF15 and DF16 have no ID here and were not re-checked by a verifier; 10 schedules DF5 and DF9 and holds the rest until they are verified.
- Q1 to Q139 (12): Q114-Q138 were added while the documents were checked; Q1, Q3, Q9, Q12, Q18, Q33, Q77-Q113 and Q139 are answered (§9).

The ledger (13) is generated verbatim from the verifiers' output. Its known errors are listed in its Errata section, and its entries are never rewritten.
