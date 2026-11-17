# Claude Code client contract

Phase 154 · reference · 2026-11-17 · [index](README.md)

This reference records how Claude Code's MCP client behaves from a server author's side, as the Phase 154 review found it on 2026-11-17, and sets each behaviour against what SourcePrep does today. Every entry has four parts: the statement; where it was read and how far it was verified; what SourcePrep does now, with file and line; and what follows for SourcePrep. Section 3 of [SUMMARY.md](SUMMARY.md) is the one-table version. The defects these facts expose are written up in [07_DEFECTS_CRITICAL_HIGH.md](07_DEFECTS_CRITICAL_HIGH.md) and [08_DEFECTS_MEDIUM_LOW.md](08_DEFECTS_MEDIUM_LOW.md). The work they motivate is in [09_OPPORTUNITIES.md](09_OPPORTUNITIES.md) and [10_IMPLEMENTATION_PLAN.md](10_IMPLEMENTATION_PLAN.md).

Entries are numbered CC-01 to CC-63 so that tests and later documents can cite them. These numbers are local to this document. Defect and opportunity IDs (C1, H2, M8, #7, §5.1a and so on) are the canonical ones from SUMMARY.md. Low defects are cited by the numbers L1-L22 that [08_DEFECTS_MEDIUM_LOW.md](08_DEFECTS_MEDIUM_LOW.md) gives SUMMARY.md's section 4.4 list. M27 and L23-L26 are IDs 08 proposes for verifier findings that section 4 had no ID for, and SUMMARY.md's section 10 lists them as proposed. Question numbers (Q1-Q139) are those of [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md).

## Sources and status values

### Sources

Client behaviour comes from the official Claude Code documentation under `code.claude.com/docs/en/` and from the public changelog. The pages read were `mcp.md`, `hooks.md`, `hooks-guide.md`, `plugins-reference.md`, `plugins/manifest-reference.md`, `skills.md`, `sub-agents.md`, `permissions.md`, `memory.md`, `channels.md`, `env-vars.md`, `debug-your-config.md` and `tools-reference.md`. The changelog is `CHANGELOG.md` on the `main` branch of `anthropics/claude-code`. The newest release heading read was 2.1.326, and the headings carry no dates.

Two agents read the docs independently. The first-wave docs reader produced the fact sheet (24 facts, 17 recorded gaps, 18 implications). The client-contract verifier then tried to refute 24 documentation claims (A1-A24) against the docs and 5 telemetry claims (B1-B5) against SourcePrep's audit database. The completeness verifier re-read `memory.md`, `hooks.md`, `skills.md`, `channels.md` and `tools-reference.md` for its N-items. Client identities come from `~/.local/share/sourceprep/audit_log.db` and the launchagent daemon logs under `~/.local/share/sourceprep/launchagent/`, all opened read-only. The adversarial review of this document added a third read-only source, the stdio proxy's log in the main checkout's `.sourceprep/logs/` ([Observed client identities](#observed-client-identities)). A fourth, the Claude Desktop app's log for its `prep` entry (`~/Library/Logs/Claude/mcp-server-prep.log`), was read during consolidation. A docs check made during consolidation re-read `mcp.md`, `hooks.md`, `permissions.md` and `tools-reference.md` on 2026-11-17 for eight open points; entries that use its answers say so. When the Phase 154 documents were reconciled, the same day, the raw text of `mcp.md`, `hooks.md`, `context-window.md` and `env-vars.md` was read in full; entries that use it say "raw read" and cite the matching question in [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md). [01_METHOD.md](01_METHOD.md) describes the runs.

The decompiled Claude Code 0.2.9 bundle in OCC's `archive/` is used here for behaviour only, under the rules in [02_PROVENANCE.md](02_PROVENANCE.md). This document cites its identifiers and line numbers and quotes none of it.

### Fact-sheet items and the entries that restate them

Other documents cite the first-wave fact sheet as "docs fact sheet item N", and a gap it recorded as "unverified item N", meaning the gap noted against item N. Where a CC entry restates an item, cite the CC entry. The fact sheet's 24 items map as below; a "yes" in the gap column marks an item with a recorded gap. Three further gaps are not tied to an item: the summarising fetch of the docs, the summarising fetch of the changelog, and the missing SSE removal date (CC-05).

| Item | Topic | Gap | Entries |
|---|---|---|---|
| 1 | Transports, `claude mcp add`, scopes, environment expansion, managed config | | CC-01 to CC-06 |
| 2 | Reconnection, retries, timeouts, retry of read-only calls on reconnect | yes | CC-07, CC-08, CC-20 |
| 3 | Tool search, `alwaysLoad` | | CC-15, CC-16 |
| 4 | Output limits, `maxResultSizeChars` | yes | CC-27, CC-28 |
| 5 | Length limits | | CC-17 |
| 6 | Server instructions | yes | CC-14 |
| 7 | Annotations, `requiresUserInteraction` | yes | CC-20 to CC-22, CC-53 |
| 8 | Resources | yes | CC-31 |
| 9 | Prompts, server-name normalisation | | CC-30, CC-18 |
| 10 | `list_changed` | | CC-32 |
| 11 | Roots (recorded as a gap; the verifier found it) | yes | CC-10 |
| 12 | Elicitation; sampling gap | yes | CC-11, CC-12 |
| 13 | `structuredContent`, input schema handling, 128-character names | yes | CC-26, CC-19, CC-18 |
| 14 | Channels | yes | CC-55 |
| 15 | Hooks, `headersHelper` environment, plugin tool names in matchers | yes | CC-33 to CC-40, CC-45 |
| 16 | Plugins, `userConfig`, marketplaces | | CC-41 to CC-44 |
| 17 | Skills | yes | CC-46 |
| 18 | Subagents | | CC-47 |
| 19 | MCP permission rules, plugin server rule form | | CC-52 to CC-54, CC-45 |
| 20 | Memory files | | CC-48 to CC-51 |
| 21 | Claude Desktop | yes | CC-60 |
| 22 | Debugging | yes | CC-58 |
| 23 | Environment variables | | CC-59, CC-08 |
| 24 | Changelog | | [Recent MCP-relevant changelog entries](#recent-mcp-relevant-changelog-entries) |

### Status values

| Status | Meaning |
|---|---|
| confirmed | A verifier found the statement in the docs, and the ledger holds it as stated. The ledger id is given. |
| partially | The core held and a detail was corrected. This document uses the corrected form. |
| refuted | The verifier found the statement false. The true statement is given instead. |
| unverified | The ledger marks it unverifiable, or the fact sheet records that no page read documents it. |
| docs reader only | The first-wave fact sheet states it with a docs URL, and no verifier re-checked it. Likely true, but not pinned. |
| checked while writing | Read in the docs on 2026-11-17 while this document was written or revised, including the consolidation docs check and the raw read during reconciliation. Not in the ledger. |
| observed | Seen in SourcePrep's telemetry, in the Claude Desktop app's log for its `prep` entry, or in the review's own agent sessions. |

### Caveats that apply throughout

In the review's runs every page came through a summarising fetch. Several verifier checks say they rest on a fetched summary rather than raw text: client-contract/A4, A8, A9, A12, A14, A15, A16 and A17. The second half of `mcp.md` was available as raw text. Where a page was longer than the fetch window, the rest was not read. That covered the hooks reference beyond about 200,000 characters and `channels-reference.md`, which holds the channel protocol. The fetches also missed sections near the end of the 157 KB `mcp.md`, among them the retry of pending calls on reconnect (CC-20) and the handling of error results (CC-29). The raw read during reconciliation closed those gaps for `mcp.md` and `hooks.md`; `channels-reference.md` stays unread. The changelog bullets also came through a summarising fetch, so their wording is faithful but not verbatim.

SourcePrep line numbers refer to HEAD `fb00de1f`, whose code is identical to `24e7bac9`, the commit the research read. They were spot-checked while writing. Where a ledger entry's line number has drifted, the entry below gives the current one and says so.

## 1. Configuration and scopes

### CC-01. Three scopes, one winning entry per server name

Claude Code keeps MCP server entries in three scopes. Local scope is the default: the entry lives in `~/.claude.json` and applies to the current project only. Project scope is a `.mcp.json` file at the project root, meant to be committed and shared. User scope also lives in `~/.claude.json` and applies to every project. The top-level key is `mcpServers` in every case. When one server name appears in several places, precedence runs local, then project, then user, then plugin-provided servers, then claude.ai connectors. Entries are not merged across scopes, so the winning entry is used whole.

Source and status: `mcp.md`; docs reader only (fact sheet item 1). The verifier of SourcePrep's config output (ledger: distribution/D1) took the file name and key from its brief and found the same statement in this repo's `CLAUDE.md:264`, which says `.claude/mcp.json` is not read and that Claude Code expects the `~/.claude.json` `mcpServers` shape. Precedence order was not re-checked.

SourcePrep today: every Claude Code config file and location SourcePrep publishes is wrong (H2, fix-first #5). The one correct instruction is a CLI note (CC-02).
- `generate_mcp_configs()` emits the `claude-code` entry as file `.claude/mcp.json` with top-level key `servers` (`src/prep/mcp_config.py:81-86`), and its global hint is `~/.claude/ (global)` (line 84). The output is copy-paste only: `prep mcp-config` prints it and `GET /mcp/config` returns it, and nothing writes a client config file.
- The dashboard's setup registry repeats `.claude/mcp.json` and `serverKey: 'servers'`, marks Claude Code as the primary client, and gives `~/.claude/settings.json` as the global location (`packages/ui/src/config/mcpSetup.ts:38-53`, hint at line 44).
- `docs/MCP_ONBOARDING.md:38-62` repeats both mistakes (ledger: distribution/new-2).
- This repo's own tracked `.claude/mcp.json` uses `servers` with an absolute path to `prep-mcp-wrapper.sh`, and there is no root `.mcp.json`.
- The Claude Desktop entry is correct: `claude_desktop_config.json` with `mcpServers` (`mcp_config.py:88-93`).

Implication: a Claude Code user who follows any SourcePrep instruction for project scope gets a file the client never reads, and one who follows the global instruction edits a settings file that does not hold MCP servers. The fix is a root `.mcp.json` with `{"mcpServers": {"prep": …}}` for project scope and a printed `claude mcp add --scope user …` command for user scope, plus a test that pins the file name and key ([07_DEFECTS_CRITICAL_HIGH.md](07_DEFECTS_CRITICAL_HIGH.md), H2).

### CC-02. CLI commands that write the configuration

`claude mcp add` writes an entry. Its forms are `claude mcp add --transport http <name> <url>`, `claude mcp add --transport sse <name> <url>`, and `claude mcp add --transport stdio --env KEY=VAL <name> -- <command> [args...]`, with `--scope local|project|user`. `claude mcp add-json <name> '<json>'` takes a whole entry as a JSON string. `claude mcp list` and `claude mcp get` show entries and their scope. `claude mcp reset-project-choices` clears the user's approvals of `.mcp.json` servers (CC-54). `CLAUDE_CODE_CONFIG_LOCK_WAIT_MS` (v2.1.318) sets how long `add` and `remove` wait for the config lock. Release 2.1.326 replaced the uninformative "Invalid configuration: : Invalid input" error from `add-json` with messages that say what to change.

Source and status: `mcp.md`, `env-vars.md` and the 2.1.326 changelog; docs reader only.

SourcePrep today: the only mention of the CLI is a note in the dashboard registry, `claude mcp add prep -- prep mcp` (`mcpSetup.ts:46-47`). That command is valid. `prep mcp` defaults to `--mode server --auto` (`src/prep/cli.py:703-758`), which is what the generator spells out as `mcp --auto --daemon http://127.0.0.1:8400` (`mcp_config.py:65-72`). It lands in local scope because no `--scope` is given. There is no `prep install` command.

Implication: printing the exact `claude mcp add --scope user prep -- prep mcp --auto --daemon <url>` command is the cheapest correct user-scope instruction. A `prep install claude-code` command that runs it with the user's consent is §5.2d.

### CC-03. Environment expansion in `.mcp.json`

Values in `.mcp.json` may use `${VAR}` and `${VAR:-default}`. The docs example expands both the URL and an `Authorization` header from the environment.

Source and status: `mcp.md`; docs reader only.

SourcePrep today: the generator writes the absolute path of the detected `prep` binary into `command` (`_detect_prep_command`, `mcp_config.py:63`), and the repo's tracked `.claude/mcp.json` holds an absolute path on one machine's external volume.

Implication: a committed `.mcp.json` should name `prep` on `PATH`, or use `${VAR}` expansion for the daemon URL, so the file works on every clone. Once the daemon requires a token (C3, fix-first #3), an HTTP entry can carry `"headers": {"Authorization": "Bearer ${PREP_DAEMON_TOKEN}"}` without committing a secret. This is an inference from the documented syntax; nobody tested it.

### CC-04. Managed configuration

An administrator can deploy `managed-mcp.json`, which takes exclusive control of MCP servers, or `managedMcpServers`, which adds servers alongside the user's own (v2.1.259). The file lives at `/Library/Application Support/ClaudeCode/managed-mcp.json` on macOS, `/etc/claude-code/managed-mcp.json` on Linux and `C:\Program Files\ClaudeCode\managed-mcp.json` on Windows. An allowlist, `allowedMcpServers`, matches URL servers by a `serverUrl` pattern. A pattern with a literal hostname matches only the default port, so a daemon at `http://localhost:8400/*` needs the port written explicitly or a wildcard port. Release 2.1.326 added a message explaining why servers stop loading when `managed-mcp.json` appears mid-session, and changed such a file to take effect at the next check, with a restart needed for full effect.

Source and status: `mcp.md` and the 2.1.326 changelog; docs reader only.

SourcePrep today: no SourcePrep document covers managed deployment.

Implication: Teams and Enterprise installs of a URL-based entry will need the port-matching rule in their admin docs. A stdio entry is matched by command instead; the command-matching rules were not read.

## 2. Transports and connection lifecycle

### CC-05. Transport types

Claude Code supports four transports. `stdio` runs a local process. `http` is the recommended transport for remote servers, and `streamable-http` is accepted as an alias for it. `sse` is deprecated: the docs tell server authors to use HTTP servers instead where available, and give no removal date. `ws` (WebSocket) also exists.

Source and status: `mcp.md`. The SSE deprecation and the HTTP preference are confirmed (ledger: client-contract/A16). The `ws` type and the `streamable-http` alias are docs reader only.

SourcePrep today: SourcePrep serves three MCP endpoints and none of them is Streamable HTTP.
- stdio: `prep mcp` runs a proxy process that forwards to the daemon (`src/prep/mcp/transport.py:45-118`). `prep-mcp-wrapper.sh` runs it from the repo venv.
- Legacy HTTP+SSE inside the daemon: `GET /mcp/sse` plus `POST /mcp/message` (`src/prep/api/routers/mcp_sse.py:94-179`). The module docstring gives the entry `{"type": "sse", "url": "http://127.0.0.1:8400/mcp/sse"}` and explains why it exists: Claude Desktop spawns stdio servers through a helper that disclaims macOS TCC responsibility, so a spawned child cannot read external volumes (`mcp_sse.py:1-16`). The Desktop Code tab reaches this endpoint through the `mcp-remote` bridge (CC-61).
- Standalone `prep mcp --transport http`: legacy SSE on port 8401 (`transport.py:143-254`). The module docstring calls it "Streamable HTTP" (`transport.py:1-2`), which is wrong.

There is no single-endpoint `POST /mcp`, no `Mcp-Session-Id` handling and no `Last-Event-ID` resume.

Implication: SourcePrep's only URL transport is the one Claude Code has deprecated. A native Streamable HTTP endpoint lets CLI users add `--transport http prep http://127.0.0.1:8400/mcp` without the bridge and puts daemon restarts under Claude Code's own reconnect rules (CC-07). It widens the daemon's HTTP surface, so it ships after the Host-header and token fix (C3). See §5.1d. The stdio entry keeps one advantage over any URL entry until roots are in place: the proxy inherits the client's working directory, which is what lets project resolution work without roots today (CC-10), and the proxy process survives daemon restarts. The OCC comparison reader recommended keeping stdio as the Claude Code default for that reason.

### CC-06. HTTP first, SSE as fallback

Claude Code tries HTTP first and falls back to SSE. This needs v2.1.265 or later.

Source and status: `mcp.md`; confirmed (ledger: client-contract/A16).

SourcePrep today: nothing depends on the fallback, because SourcePrep publishes no URL entry for Claude Code at all (CC-01).

Implication: when SourcePrep adds `POST /mcp`, older clients that only speak SSE can still use `/mcp/sse`. Keep both endpoints until the compatibility watch shows no SSE-only clients in the audit log. Exactly which configurations trigger the fallback was not read.

### CC-07. Reconnection and retry

If a remote HTTP or SSE server drops mid-session, Claude Code retries up to five times with exponential backoff, starting at one second and doubling. The first connection to an HTTP or SSE server is retried up to three times on transient errors. A stdio server's first connection is not retried, so a server that is down at startup stays failed until the user runs Reconnect in `/mcp` or restarts. In `claude -p` and Agent SDK sessions, background retries continue for up to about half an hour. Discovery requests (the list calls) retry up to three times. `/mcp reconnect all` needs v2.1.284. Release 2.1.326 made Esc, or Ctrl+C pressed twice, close the wait while a server reconnects, with the reconnect continuing in the background; it also fixed a tool call to a server that an SDK host had just removed reconnecting to it or reporting that it needed authentication.

Source and status: `mcp.md` and the 2.1.326 changelog. The HTTP and SSE retry counts are confirmed (ledger: client-contract/A16). The five-try reconnect with exponential backoff and the three discovery retries (`tools/list`, `prompts/list`, `resources/list`) were checked while writing, in the consolidation docs check. The stdio no-retry rule was not seen by the verifier; the raw read found it, in the list of cases the first-connection retries do not cover. The half-hour background retry is docs reader only. A tool call that was pending when a connection closed is repeated once, on a new connection, but only for tools annotated `readOnlyHint` or `idempotentHint` and only on HTTP servers and claude.ai connectors (CC-20; Q3).

SourcePrep today: SourcePrep's own observations, recorded in CLAUDE.md under "Daemon Keep-Alive" and verified 2026-11-14 against `mcp-remote` 0.16.6, describe the bridge rather than Claude Code. A daemon restart mid-session heals itself, because the bridge's EventSource retries the stream GET every 3 s and repeats the MCP `initialize` handshake. A client started before the daemon does not recover, because the bridge's first connect has no retry. The launchd agent (`scripts/install_launchagent.sh`) exists to fix that ordering, and M13 records that its `KeepAlive=true` defeats the bootstrap's crash-loop guard and stop file. Inside the MCP server, the httpx pool retries once on any transport error except a connect error, which includes a `ReadTimeout` after a POST may already have been applied (`src/prep/mcp/server.py:470-531`; ledger: mcp-protocol/P6; L7). Every new SSE stream builds a fresh `MCPServer` (`mcp_sse.py:68-80`), so a reconnect resets the per-session `_prep_called` flag: the first-call budget boost fires again and the `[tip: call prep]` footer returns (ledger: mcp-output/O5).

Implication: through the stdio wrapper or the bridge, Claude Code sees a stdio server, and neither its HTTP reconnect rules nor its repeat of pending read-only or idempotent calls apply. That is why the launchd ordering fix is needed today. A native HTTP endpoint would let Claude Code's own five-retry reconnect cover daemon restarts. Any state that should survive a reconnect, such as whether `prep` was already called, has to live outside the `MCPServer` instance.

### CC-08. Startup and call timeouts

Several timers apply.
- `MCP_TIMEOUT` sets the server startup timeout in milliseconds (the docs example is `MCP_TIMEOUT=10000` for 10 s). Its default is 30,000 ms, which matches the 30-second startup wait the CLI reference mentions for `-p` with `--mcp-config`.
- `MCP_TOOL_TIMEOUT` sets the tool-call timeout. Unset, it is about 28 hours. A per-server `timeout` field in milliseconds in `.mcp.json` overrides it for that server; it is a hard wall-clock limit that progress does not extend.
- For HTTP, SSE and claude.ai connector servers, a second timer covers each request up to the server's first response byte. It is the greatest of 60 seconds, the server's tool timeout and `MCP_TIMEOUT`; the 28-hour default of an unset `MCP_TOOL_TIMEOUT` does not count. Stdio and WebSocket servers have no such timer.
- `CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT` aborts a call that has sent neither a response nor a progress notification within the idle window: 300,000 ms for HTTP, SSE, WebSocket and claude.ai connector servers, and 1,800,000 ms for stdio. The value is in milliseconds and 0 disables it. It needs v2.1.187, and stdio servers were exempt before v2.1.203.
- A main-conversation call still running after 2 minutes moves to the background as a background task (CC-24). The threshold variable is `CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS` (default 120,000, 0 disables, v2.1.212). `CLAUDE_CODE_DISABLE_MCP_TASK_BACKGROUND=1` (v2.1.304) turns backgrounding off.
- `CLAUDE_CODE_MCP_STARTUP_WAIT_MS` (v2.1.274) sets how long a non-interactive session waits for servers before its first turn; 0 skips the wait.
- MCP startup is non-blocking by default: servers connect in the background and their tools arrive as each finishes. A server whose configuration sets `alwaysLoad: true` makes startup wait for its tools, capped at the 5-second connect timeout (`MCP_CONNECT_TIMEOUT_MS`, default 5,000); a tool's own `_meta` `alwaysLoad` key does not (CC-16).

Source and status: `mcp.md` and `env-vars.md`. The idle windows and the 2-minute backgrounding are confirmed (ledger: client-contract/A15). That progress resets the idle timer is confirmed (ledger: client-contract/A14). The verifier did not find the variable name `CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS` in raw text; the raw read found it in `mcp.md`'s section on automatic backgrounding and in `env-vars.md`. `MCP_TIMEOUT` and its default, `MCP_TOOL_TIMEOUT`, the per-server `timeout` field, the per-request timer, non-blocking startup and `MCP_CONNECT_TIMEOUT_MS` were checked while writing, in the raw read of `mcp.md` and `env-vars.md` (Q8). The startup-wait variable is docs reader only.

SourcePrep today: no handler has a deadline of its own. The MCP server's httpx client times out at 30 s (`server.py:395`), and with the one retry a call can take about 60 s before it fails. `prep_audit` polling loops wait up to 30 × 1 s (`server.py:2471-2475`, `3147-3151`). `handle_initialize` does no daemon round-trip (`server.py:3390-3456`), so startup is bounded by process start. The 60 s `: keepalive` frames on `/mcp/sse` (`mcp_sse.py:45-57`, `PREP_SSE_KEEPALIVE_SEC`) keep the bridge's stream from hitting its body timeout; they are SSE comments, not MCP progress notifications, and do not reset any per-call timer.

Implication: SourcePrep calls stay far below the 300 s idle window in normal operation, so this is not a live failure. Long calls that do exist (cold index loads, audit runs) should send `notifications/progress`, and each handler should stop at an internal deadline of about 45 s with partial results and a retry hint (§5.1e). Which idle window applies depends on how the client's entry is configured, not on the daemon: a stdio entry, including the `mcp-remote` bridge, gets the 30-minute stdio window, and a direct HTTP or SSE entry gets 5 minutes. A direct HTTP entry also gets the 60-second first-byte timer, which the 45 s deadline fits under.

## 3. Initialization and capabilities

### CC-09. `clientInfo` is not documented

The official docs do not state the `clientInfo.name` or version Claude Code sends in `initialize`.

Source and status: `mcp.md`, both halves read; unverified (ledger: client-contract/A18). The observed strings are in [Observed client identities](#observed-client-identities).

SourcePrep today: two decisions key off a case-insensitive substring of `clientInfo.name`. The budget table `_CLIENT_BUDGETS` (`server.py:161-179`) gives any name containing `claude` 50,000 characters, and `_DEFAULT_BUDGET` is 24,000 (line 179); until `prep` has been called, the budget is multiplied by 1.5 and clamped to 80,000 (`server.py:193-212`), and the tier follows the base budget (`server.py:214-222`; tier 1 at 40,000 or more, tier 2 at 22,000 or more, `src/prep/core/context_tier.py:209-213`). `_build_instructions` (`server.py:224-255`) sends the compact instructions when the name contains `claude` or `gemini` (check at lines 233-236). The comment at `server.py:164-166` asserts that Claude Code sends `claude-code` for both Opus and Sonnet. The ledger entries client-contract/new-1 and B2 cite `server.py:33-37` for the instructions check; that range is the end of the import list and the logger setup, and the check is at 233-236.

Implication: matching on an undocumented string fails silently, and it has failed: the client that sends most of SourcePrep's traffic does not contain `claude` (M1, fix-first #6). A protocol-level signal, or one instructions variant for every client, removes the dependency (§5.1c). Recording the client version in the audit row (`server.py:4406-4416`) lets the identity table stay current.

### CC-10. Roots

Claude Code answers `roots/list` with the session's launch directory plus each additional working directory, from `--add-dir`, `/add-dir` or the `additionalDirectories` setting. It sends `notifications/roots/list_changed` when that set changes. `roots/list` is served in every session type, non-interactive ones included.

Source and status: `mcp.md` (roots section); confirmed (ledger: client-contract/A12), from a fetched summary rather than raw text, and checked while writing in the consolidation docs check, which found the sentence that Claude Code answers `roots/list` with the launch directory plus every granted working directory. The page does not name a "roots capability" as such. The first-wave docs reader did not find this and listed it as a gap (fact sheet item 11); the verifier found it. Claude Code 0.2.9 declared empty capabilities, so it did not offer roots (`archive/open_claude_code/cli.mjs:186213-186218`).

SourcePrep today: the server never asks.
- `handle_initialize` reads `params.roots`, `rootUri`, `rootPath` and `workspaceFolders` from the `initialize` request (`server.py:3396-3427`). Its comment, "MCP spec: roots array in params", is wrong: in the spec the client advertises a `roots` capability and the server sends a `roots/list` request. A unit test pins the non-spec shape (`tests/test_mcp_server.py:836-847`).
- The string `roots/list` appears nowhere in `src/prep`. `handle_request` treats a message with an `id` and no `method` as an unknown method (`server.py:5007`, `5039`), so it could not receive a `roots/list` response even if it sent the request.
- Over stdio, the `prep mcp` proxy is a child of the client and inherits its working directory: `use_process_cwd` defaults to true (`server.py:114`, `842`). A CLI session started inside a registered project therefore resolves through the pointer or cwd steps, and a worktree nested under the project path resolves through the prefix match in `_best_project_match` (`server.py:625-626`; ledger: distribution/D4 cites 615-616, which has drifted). A worktree created outside the project path never maps, and a stdio session started outside every registered project falls through like a daemon-hosted one. For daemon-hosted sessions, the Desktop Code tab's path (CC-61), the fall-through below is the normal case.
- In daemon-hosted sessions, `use_process_cwd=False` (`mcp_sse.py:68-80`) makes the cwd `/` (`server.py:842`). With no roots either, resolution falls through to the single-project shortcut, which counts projects whose Serve over MCP is off (`server.py:874-878`, `938-942`). Two registered projects, one served, end in `PROJECT_SELECTION_AMBIGUOUS` (`server.py:944-967`), unless the call passes `project_id` or an absolute `working_dir`, or the daemon's own environment sets `PREP_WORKSPACE` or `PREP_PROJECT`.
- Only `prep` and `prep_search` accept `working_dir` (`src/prep/mcp_tools.py:62`, `165`), and a relative `working_dir` resolves against the daemon's own cwd (`server.py:836`; ledger: mcp-protocol/new-2).
- No local evidence shows that any client ever sent roots in `initialize` params. The audit does not store `initialize` params, and the roots log line is at DEBUG level (`server.py:3429-3430`), so it is absent from the daemon's retained INFO logs (ledger: client-contract/B5). The stdio proxy's own log, `.sourceprep/logs/mcp-stdio.log` in the main checkout (written through `prep-mcp-wrapper.sh --log-file`), does record DEBUG lines from `prep.mcp.server`, and across its four files it holds 668 client-detection lines from 2026-08-20 to 2026-11-17 and not one "Workspace roots from client" line. So no stdio client in that period sent non-spec roots either. Observed while checking this document; not in the ledger.
- The spec-form capability is offered on the Desktop path. The Desktop app's log for its `prep` entry records each `initialize` that `mcp-remote` forwards to the daemon. From 2026-11-09 to 2026-11-17 it holds 41: all 27 from `local-agent-mode-prep (via mcp-remote …)` declare `capabilities.roots` with `listChanged: true`, the 14 from `claude-ai (via mcp-remote …)` declare no roots (CC-63), and none of the 41 declares `elicitation` (CC-11). The daemon therefore receives a roots capability from its dominant client and ignores it. Observed during consolidation; not in the ledger.

Evidence: ledger: mcp-protocol/P7, client-contract/new-2, distribution/new-1. This review's own sessions hit `PROJECT_SELECTION_AMBIGUOUS` on their first `prep` calls (ledger: completeness/N9). They ran in worktrees inside the SourcePrep project path, but their calls are audited under `local-agent-mode-prep (via mcp-remote 0.16.6)` (the `prep` call at 10:02:08 local raised `ProjectSelectionAmbiguousError`), so they took the daemon-hosted fall-through above and the worktree location played no part.

Implication: a spec-compliant client already offers the information SourcePrep needs to pick the project, and SourcePrep discards the chance. Parse `capabilities.roots`, send `roots/list` after `notifications/initialized`, re-query on `notifications/roots/list_changed`, route responses through a pending-request map, count only served projects in the shortcut, and add `working_dir` to all core tools (M2, fix-first #7, §5.1a). The Code-tab client already advertises roots through the bridge. Whether `mcp-remote` relays the daemon's `roots/list` request back to Desktop and returns the answer is Q24: the bridge's proxy loop, read in the npx cache, forwards messages both ways, and what remains is one `roots/list` round trip from the daemon. Until that passes, the Desktop path also needs a workspace hint baked into the generated config (Q27).

### CC-11. Elicitation

Elicitation is supported. Claude Code declares `elicitation: {form: {}, url: {}}` on current connections, or a bare `{}` on older claude.ai connectors. When a server sends `elicitation/create` mid-call, Claude Code shows a terminal dialog with form fields and returns the answer; no configuration is needed. The dialog is served only in interactive terminal sessions. In non-interactive sessions, requests that need input are cancelled. Two hook events wrap it: `Elicitation` fires when a server asks (its matcher is the server name, and exit code 2 declines without showing a dialog), and `ElicitationResult` fires after the user answers and before the response goes back (exit 2 or a `block` decision declines). The Agent SDK exposes an `onElicitation` callback. Release 2.1.325 fixed elicitation cancellations in `-p` headless mode. Release 2.1.326 made Claude aware that a remote server's question was declined when the server then failed the call, and fixed Tab and Shift+Tab not moving between fields in a server's input form, a required field keeping its tick after being emptied, and the Ctrl+C hint on a background MCP task's question.

Source and status: `mcp.md`, `hooks.md` and the changelog. Confirmed (ledger: client-contract/A24 for the capability and the interactive-only rule; completeness/N9 for cancellation in non-interactive sessions). The hook details are docs reader only; the exact input and output fields of the two hooks were not in the text read.

SourcePrep today: unused. The `initialize` result advertises tools, resources and prompts only (`server.py:3444-3448`), and the server has no outbound request machinery (shared with CC-10). When a project is not served, the error tells the agent to have the user turn on Serve over MCP in the dashboard and call again (`server.py:757-776`); an ambiguous project tells it to retry with `project_id` (`server.py:944-967`).

Implication: in an interactive session SourcePrep could ask the user directly: a form with an enum of served projects, or "serve this project now?". Elicit only when the client advertised the capability, and keep the current text otherwise. Turning Serve on after an accepted form is a user-approved write, so it goes through a daemon endpoint. Multi-field forms were awkward to fill before 2.1.326, so keep forms to one field (§5.1b). On the Desktop path the dialog cannot appear whatever the bridge relays: none of the 41 `initialize` messages in the Desktop app's log for its `prep` entry declares `elicitation` (CC-10; Q24), so 5.1b keeps its error text there. Whether the idle timer keeps running while a dialog is open is Q115.

### CC-12. Sampling

No page read documents whether Claude Code supports `sampling/createMessage`.

Source and status: unverified (unverified item 12). Claude Code 0.2.9 bundled the SDK schemas for sampling but declared empty capabilities (`cli.mjs:186217-186218`).

SourcePrep today: unused.

Implication: no SourcePrep plan should depend on sampling.

### CC-13. Protocol version negotiation

The docs read do not say which `protocolVersion` Claude Code requests, and SourcePrep's audit does not store `initialize` params. The Desktop app's log for its `prep` entry does record the forwarded `initialize` messages: all 41 it holds, from both Desktop identities, request `2025-11-25` (CC-10, CC-63). The CLI's requested version is not recorded anywhere the review read. One related rule exists: a custom channel server (CC-55) is not registered if it negotiates MCP protocol revision 2026-07-28.

Source and status: the channel rule is from `mcp.md` and `channels.md`, confirmed (ledger: completeness/N12). The Desktop request is observed in the Desktop log during consolidation, not in the ledger; the CLI's requested version is unknown.

SourcePrep today: `MCP_PROTOCOL_VERSION = "2024-11-05"` (`server.py:66`) sits under a comment that cites spec 2025-11-25 (`server.py:63-64`). `handle_initialize` returns that constant without reading the client's requested version (`server.py:3442-3443`), and the response also carries an `instructions` field that the 2024-11-05 revision does not define (ledger: mcp-protocol/P5).

Implication: echo the client's version when SourcePrep supports it, and otherwise return the newest supported version (L1). Today the Desktop path asks for 2025-11-25 and the daemon answers 2024-11-05; what `mcp-remote` then passes back to Desktop was not checked. If SourcePrep ever ships a channel, it must not negotiate 2026-07-28 for that server while the rule above stands.

### CC-14. Server instructions

A server's `instructions` string is shown to the model at session start. With tool search on (CC-15), it is one of only two things a server contributes before any schema loads; the other is the list of tool names. The docs advise using instructions to say what the server does and when Claude should search for its tools, much like a skill description, and to put trigger words near the start, because tool search matches on the first part of the text. Instructions longer than 4,096 characters are cut, not rejected, and Claude sees only the text before the cut. `CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH` (v2.1.280) replaces both description limits with one value. Before v2.1.296 the shorter limit was 2,048 characters. Where in the prompt the instructions are placed is not documented.

Source and status: `mcp.md`. The 4,096 cap and the override are confirmed (ledger: client-contract/A5). That instructions and tool names load at session start is confirmed, with the note that the verifier found "lists the server's tool names" rather than the exact sentence (ledger: client-contract/A1). Placement is unverified (unverified item 6). Observed: in the review's agent sessions, including the one that wrote this document, the instructions appear in the system context under a heading for MCP server instructions, and they are the 269-character compact variant, although those sessions' tool calls are audited under a name that is sent the verbose variant (CC-63).

SourcePrep today: `_build_instructions` (`server.py:224-255`) has two variants. The compact one, for names containing `claude` or `gemini`, is 269 characters: it says all tools are read-only and safe to auto-approve, tells the agent to call `prep` first, and names only `prep` and `prep_projects`. The verbose one, for every other name, is 568 characters and also names `prep_search`, `prep_impact` and `prep_audit` (ledger: mcp-output/O2). The docstring justifies the compact variant by saying Claude Code and Gemini already carry the detailed guidance in their rules files. Since Phase 151, the tracked rules files hold only a 78-word pointer to a gitignored `SOURCEPREP.md` (`src/prep/core/rules_generator.py:871-894`), and CC-49 shows Claude Code often does not load the file that holds the pointer. Both variants call every tool read-only, which is false for `prep_observe`, `prep_concepts` and `prep_audit` (CC-20).

Implication: the instructions are the only SourcePrep text the model sees before tool schemas load, and the compact variant uses about 7% of the 4,096 characters available. Write one variant for every Claude client: trigger words first, all seven tools with one line each, a note that schemas load through ToolSearch, and a truthful read/write split. Keep it byte-stable across sessions, because it sits in the cached prompt prefix (§5.1c, fix-first #8).

## 4. Tool loading

### CC-15. Tool search defers MCP tool schemas

Tool search is on by default. MCP tool definitions are deferred: when a server connects, Claude is told the tool names, and full schemas load on demand through the ToolSearch tool. `ENABLE_TOOL_SEARCH` controls it. Unset, every MCP tool is deferred. `auto` or `auto:N` is a threshold mode in which tools load upfront while their definitions total under N% of the context window (default 10%). `false` turns it off. `CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS` keeps tool search off and cannot be overridden by `ENABLE_TOOL_SEARCH`. Denying the ToolSearch tool also loads every MCP tool upfront. Tool search applies to Opus 4, Sonnet 4, Haiku 4.5 and later models (Opus 4.5, Sonnet 4.5, Haiku 4.5 and later on Agent Platform); earlier models load all MCP tools upfront. Through a gateway set with `ANTHROPIC_BASE_URL`, tool search is passed through, and since v2.1.305 Claude Code retries without it when a gateway rejects it. Tool search matches Claude's query against tool descriptions and names, reading only the first 16,384 characters of a deferred description and 4,096 of an upfront one. Release 2.1.326 fixed tool search sometimes loading another server's tool when asked for a tool by its exact name.

Source and status: `mcp.md`, `env-vars.md` and the 2.1.326 changelog. Deferral, on-demand loading and upfront loading for `alwaysLoad` tools are confirmed (ledger: client-contract/A1). The environment variables, model list and gateway behaviour are docs reader only. How ToolSearch scores matches is not documented. Observed: in the review's sessions the deferred tools appeared as a list of names such as `mcp__prep__prep_search`, and a call needed a `select:` ToolSearch first. The ToolSearch tool in those sessions accepts `select:<name>` and keyword queries, with `+term` requiring a term in the tool name.

SourcePrep today: seven tools, all deferred, none with `_meta` (CC-16). Descriptions run from 320 to 553 characters, 2,702 in total, and the full `tools/list` JSON is about 16 KB (`mcp_tools.py:25-518`).

Implication: in a fresh Claude Code session the model must first decide to search for a SourcePrep tool before it can call one, and the only SourcePrep text it has seen is the instructions and the tool names. That makes the instructions and the first part of each description the discovery surface. It also means the "call `prep` first" habit costs a ToolSearch round-trip, which `alwaysLoad` removes (§5.1c).

### CC-16. `alwaysLoad` exempts a tool from deferral

A server marks a tool for upfront loading by setting `_meta["anthropic/alwaysLoad"]: true` in its `tools/list` entry. The configuring user can override this: `"alwaysLoad": false` in the server's config keeps all of that server's tools deferred (v2.1.287). A server-level `"alwaysLoad": true` config field exists for every server type. That config field makes session startup wait for the server's tool list, capped at the 5-second connect timeout. The per-tool `_meta` key does not: the docs say startup does not wait for the server because of it.

Source and status: `mcp.md` ("Mark a tool to load upfront or stay deferred", "Exempt a server from deferral"); confirmed (ledger: client-contract/A2). The verifier noted the original claim omitted the user override. That only the config field holds startup was checked while writing, in the raw read (Q8); earlier versions of this entry said any server with upfront tools did.

SourcePrep today: no core tool has a `_meta` key, and no `anthropic/` key exists anywhere in `src/prep` (ledger: mcp-output/O1, O2). The `LEGACY_TOOLS` table (from `mcp_tools.py:598`) carries a non-standard `_meta` with icons, but it is kept for tests and never listed to clients.

Implication: set `alwaysLoad` on `prep`, and perhaps `prep_search`; leave the rest deferred so their schemas cost nothing until used. The per-tool key does not hold startup, so a slow cold start delays SourcePrep's tools rather than losing them; only a user who sets the server-level field makes startup wait. `tools/list` should still stay instant and static, and it is today: `handle_tools_list` returns a constant (`server.py:3471-3473`). How long a cold start of the stdio proxy from an external volume takes, and so whether it would pass the 5-second cap under the server-level field, the review did not measure (Q8).

### CC-17. Length limits on descriptions

Server instructions and the description of a tool that loads upfront are cut at 4,096 characters. The description of a tool loaded through tool search is cut at 16,384. Text past the cut is dropped, not rejected, and tool search matches only within the limit. `CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH` (positive integer, v2.1.280) replaces both defaults. Before v2.1.296 the shorter limit was 2,048. Skill listings have their own cap of 1,536 characters for `description` plus `when_to_use` (CC-46).

Source and status: `mcp.md`; confirmed (ledger: client-contract/A5).

SourcePrep today: every description and both instructions variants are far under every limit (CC-14, CC-15).

Implication: there is room to add trigger words, but the first part of each text is what matters for matching. Put the searchable terms first. A contract test should fail if instructions exceed 4,096 characters (§5.5b).

### CC-18. Tool naming and length

Claude Code names MCP tools `mcp__<server>__<tool>`. Server names are normalised: any character outside `A-Z a-z 0-9 _ -` becomes `_`. A tool whose full name exceeds 128 characters is left out of the request. A server named `anthropic-skills` is reserved and its prompts are not exposed. `CLAUDE_AGENT_SDK_MCP_NO_PREFIX=1` drops the `mcp__` prefix in the Agent SDK only. Tools from a server bundled in a plugin are named `mcp__plugin_<plugin-name>_<server-name>__<tool-name>`, with the same character replacement (CC-45).

Source and status: `mcp.md`, `hooks.md`, `permissions.md`. The `mcp__<server>__<tool>` form is observed in the review's sessions and was also the 0.2.9 form (`cli.mjs:186293`). The 128-character rule, the normalisation and the reserved name are docs reader only. The plugin form was unverified in the ledger, because the verifier read `plugins-reference.md`, did not find it there, and did not fetch the plugin components page (ledger: client-contract/A20). It was checked while writing, in the consolidation docs check, on `mcp.md` and `permissions.md` (CC-45).

SourcePrep today: the server name is `prep`. The longest listed name is `mcp__prep__prep_concepts` or `mcp__prep__prep_projects`, 24 characters. Thirteen legacy aliases still dispatch but are not listed (`mcp_tools.py:562-589`), so Claude Code, which calls only listed tools, cannot reach them. Under the plugin form, a plugin named `sourceprep` with a server named `prep` would produce names such as `mcp__plugin_sourceprep_prep__prep_concepts`, 42 characters.

Implication: length is not a risk. The plugin form matters because permission rules and hook matchers are written against full names: the `mcp__prep` allow rule SourcePrep recommends (CC-52) does not match plugin-provided tools. The real-client harness should still print the names a plugin-installed server gets, as a regression check (§5.5c).

### CC-19. Input schema handling

A tool whose input schema the Claude API rejects is dropped from the tools sent; the server's other tools stay available, and the debug log records that the API refused the tool's input schema. Before 2.1.326, a tool whose schema had a root `anyOf` or `oneOf` showed Claude only the first branch's form of an argument. From 2.1.326 every branch is shown, and text such as `42` can arrive as a number where another branch takes one.

Source and status: `mcp.md` and the 2.1.326 changelog; docs reader only. Observed: in the review's sessions, and again while writing this document, the schemas that ToolSearch loaded for `mcp__prep__prep` and `mcp__prep__prep_search` give `max_chars` and `k` as `"type": "number"`, carry a draft-07 `$schema` key and list properties alphabetically. `mcp_tools.py` declares those fields `"integer"` (lines 49-52, 124-133). The main checkout at `aa92ae04` declares the same, and no version of the file since the package rename declared them `"number"`, so a stale daemon is not the explanation. Something between the server and the model rewrites the schema; whether that is Claude Code, the Agent SDK or the `mcp-remote` bridge is not known (Q40). The same layer drops empty `required` arrays: `prep` declares `"required": []` (`mcp_tools.py:91`) and its loaded schema has no `required` key, while `prep_search` keeps `["query"]` (`mcp_tools.py:176`; [11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md)). The review sessions' calls travel over `mcp-remote` (CC-63), so the bridge is one candidate on this path.

SourcePrep today: the declared schemas and the dispatch code disagree (ledger: mcp-output/O6). `prep_impact` declares `required: []` though its handler rejects a call with neither `file_path` nor `symbol`. `prep_audit`'s action enum lacks `roadmap`, which dispatch handles. Handlers read undeclared arguments: `tier`, `antibody_id` and `status` on `prep_audit`; `limit`, `trace_expand` and `compression` on `prep_search`; `node_id`, `edge_kinds` and `max_nodes` on `prep_impact`; `created_by` on `prep_observe`. `prep_concepts` declares `concept_id`, `question_id` and `answer` and dispatch never forwards them (M7). `prep_audit` advertises a `synthesize` parameter that does nothing. Apart from M7, these are L11 to L14.

Implication: Claude sees only the declared schema, so undeclared parameters are unusable from Claude Code and declared-but-dropped ones fail. O6's fix sketch expresses the `prep_impact` requirement as a root `anyOf`; clients before 2.1.326 would then show only the first branch, so a description sentence ("pass file_path or symbol") is the safer carrier. Handlers that take integers should accept a number such as `5.0`, since the client may present the field as a number. A contract test should validate every input schema and diff each dispatch branch's argument reads against it (§5.5b).

## 5. Tool calls

### CC-20. Annotations

Claude Code honours two standard annotations, each set to `true` in the tool's `tools/list` entry. `readOnlyHint` marks a tool as changing nothing, and Claude Code runs its calls in parallel with other read-only calls. `idempotentHint` marks a tool that can change something but is safe to call again with the same arguments. Either annotation marks the tool as safe to call twice: when a connection closes while a call to such a tool is pending, Claude Code can repeat the call once, on a new connection. The repeat applies only to HTTP servers and claude.ai connectors. A call it does not repeat can fail with "connection closed before the tool call was answered". Whether `readOnlyHint` changes permission prompts or plan mode is not documented. `destructiveHint`, `openWorldHint` and `title` are not described in the pages read.

Source and status: `mcp.md`, section "Mark tools that are safe to call twice", which holds both annotations. Parallelism is confirmed; the permission and plan-mode effects are undocumented (ledger: client-contract/A10, partially; Q2). The repeat on reconnect was recorded by the first-wave docs reader, but the verifier (A10) and the consolidation docs check both missed it, and earlier versions of this entry called it unverified. The raw read during reconciliation found it in that section, which sits near the end of the 157 KB page, past where the summarising fetches stopped (Q3, answered). Two separate rules retry a request once after an authentication failure: after a 401 or 403 when a `headersHelper` is configured (CC-40), and after an OAuth token refresh. Claude Code 0.2.9 predates annotations: it marked every MCP tool as not read-only and needing permission, and a batch containing any MCP call ran serially (`cli.mjs:186028-186052`, `192858`).

SourcePrep today: the annotations misstate side effects (M6; ledger: mcp-output/O3).
- `prep_audit` is annotated read-only, idempotent and open-world (`mcp_tools.py:310`), but `action="antibodies"` seeds and saves the antibody store when it is empty and, with the undeclared `antibody_id` and `status`, updates antibody status (`server.py:2741-2778`). `action="verify"` POSTs `/projects/{id}/audit`, which starts an audit run, then polls up to 30 s (`server.py:3135-3147`).
- `prep` is annotated idempotent (`mcp_tools.py:93`), but each call drains the daemon-wide alert queue shared by every SSE session (`server.py:1611-1627`).
- Every tool's project resolution can POST `/projects` to auto-register a folder that holds `.sourceprep/` but is not registered (`server.py:642-690`, `880-890`). This is a narrow edge case.
- `openWorldHint` is true on six tools that only call the loopback daemon; only `prep_projects` has it false (`mcp_tools.py:93, 178, 226, 310, 383, 498, 516`).
- `prep_observe` and `prep_concepts` are correctly marked not read-only (lines 383, 498), which contradicts "all tools are read-only" in the instructions (`server.py:240`, `247`) and the generated rules text (`rules_generator.py:718`, `888`).
- The hidden `prep_build` alias starts a build and has no annotations, but it is not listed, so Claude Code cannot call it.

The fact sheet's implication that SourcePrep's tools are all read-only and should all be marked `readOnlyHint: true` is superseded by these findings; it also counted six tools where there are seven.

Implication: a read-only annotation buys parallel execution, which is the right outcome for `prep_search` and `prep_impact`, and either annotation buys a repeat on reconnect. On a tool that writes, both are false promises: an `action="verify"` call pending when an HTTP connection drops would be repeated and start a second audit run, and a `prep` call lost with the connection may already have drained the alert queue, so its repeat would come back without those alerts. The repeat does not reach SourcePrep today, because Claude Code sees both the stdio wrapper and the `mcp-remote` Desktop path as stdio servers; it will once SourcePrep serves Streamable HTTP (§5.1d, CC-05). SourcePrep's own retry of a POST after a `ReadTimeout` (CC-07; L7) is a second path to the same duplicate. The rule for M6 stands: never mark a writing tool read-only or idempotent. Correct the flags, split mutating `prep_audit` actions out or mark the tool not read-only, set `openWorldHint: false` on local tools, and reword the instructions (fix-first #8).

### CC-21. `requiresUserInteraction` forces a prompt

`_meta["anthropic/requiresUserInteraction"]: true` in a `tools/list` entry forces the permission prompt on every call. Only JSON `true` counts; other values are ignored. There is no "don't ask again", allow rules do not skip it, and the prompt still appears in `acceptEdits`, `auto` and `bypassPermissions` modes. In non-interactive runs with `--permission-prompt-tool`, an allow becomes a deny. Hooks cannot approve such tools in plan mode.

Source and status: `mcp.md` and `hooks.md`; confirmed (ledger: client-contract/A11).

SourcePrep today: not used.

Implication: none of the current tools should carry it. It fits any future tool that grants exposure, such as a tool that turns Serve over MCP on for a project.

### CC-22. Parallel calls arrive concurrently

Because read-only calls run in parallel (CC-20), a server receives several `tools/call` requests from one turn without waiting for the first to finish. Release 2.1.326 fixed parallel calls reading another call's saved result when two long results arrived in the same millisecond (issue 105138), a bug that only touched results large enough to be saved to a file (CC-27).

Source and status: `mcp.md` and the 2.1.326 changelog; parallelism confirmed (ledger: client-contract/A10).

SourcePrep today: the stdio proxy awaits each request before reading the next line (`transport.py:80-109`), so parallel calls queue and a `ping` or `notifications/cancelled` waits behind a running call (M5; ledger: mcp-protocol/P2). The same loop dies on one malformed line, because its parse-error branch imports `PARSE_ERROR` from `errors.py`, which does not define it (`transport.py:91-101`; M4, fix-first #10). The daemon SSE path and the standalone HTTP path start each message as its own task (`mcp_sse.py:178`, `transport.py:244`) and do run concurrently. Concurrency exposes a race: `_prep_called` is set only when `prep` returns (`server.py:4537`), so a `prep_search` issued in the same turn as `prep` still gets the `[tip: call prep]` footer (ledger: mcp-output/O5; L10).

Implication: run each stdio request as its own task with a map from request id to task (§5.1i), and set the "prep was called" state when the call starts, not when it ends.

### CC-23. Progress notifications

A tool call that sends neither a response nor a progress notification within the idle window is aborted (CC-08). Progress notifications therefore reset the idle timer.

Source and status: `mcp.md`; confirmed (ledger: client-contract/A14). Whether Claude Code sends a `progressToken` with each call was not read; it is Q5.

SourcePrep today: no handler sends progress, and no code reads a `progressToken` ([06_SOURCEPREP_BASELINE.md](06_SOURCEPREP_BASELINE.md)). The plumbing exists: each transport sets `_notification_callback` (`server.py:128`; `transport.py:77`, `187`; `mcp_sse.py:108`), which today only carries `notifications/resources/updated`.

Implication: emit `notifications/progress` from calls that can run long, using the existing callback (§5.1e).

### CC-24. Backgrounding after two minutes

A call still running after 2 minutes moves to the background as a background task, and the session continues. Claude receives the task id at once, and the result arrives as a task notification when the call settles. Only main-conversation calls move: calls from subagents, calls to IDE servers and calls in non-interactive mode stay in the foreground (the last unless `CLAUDE_AUTO_BACKGROUND_TASKS=1`), and a call waiting on an open elicitation dialog moves only after the dialog closes. The per-call timeouts still apply in the background.

Source and status: `mcp.md`; confirmed (ledger: client-contract/A15). The delivery of the result, the exceptions and the timeouts in the background were checked while writing, in the raw read (`mcp.md`, "Automatic backgrounding of long tool calls").

SourcePrep today: no SourcePrep call is expected to run that long (CC-08).

Implication: keep calls well under two minutes; an internal deadline of about 45 s with a partial result is the plan (§5.1e).

### CC-25. Cancellation

The docs read do not say whether Claude Code sends `notifications/cancelled` when the user interrupts a call. In 0.2.9 the bundled MCP SDK sent `notifications/cancelled` when its own 60-second request timeout fired or a request was aborted (`cli.mjs:185193`, `185340-185356`), but the application passed no abort signal into tool calls, so a user interrupt did not cancel the server's work (`cli.mjs:186326`).

Source and status: unverified for the current client.

SourcePrep today: `handle_request` returns `None` for every message without an `id` (`server.py:5011-5015`), so `notifications/cancelled` is ignored on every transport. Over stdio it cannot even be read during a call (CC-22). The code assumes cancellation happens only at session teardown (`server.py:1266-1268`).

Implication: honour `notifications/cancelled` once stdio dispatch is concurrent (§5.1i). The real-client harness should record whether the current client sends it (§5.5c; Q5).

## 6. Results

### CC-26. One text block is the safe result shape

The docs read do not document whether Claude Code consumes `structuredContent`, `outputSchema` or `resource_link` content in tool results.

Source and status: `mcp.md`, both halves read, no match; unverified (ledger: client-contract/A13). 0.2.9 converted image blocks to base64 image blocks and passed every other block, `resource` blocks included, through to the API unchanged (`cli.mjs:186334-186345`).

SourcePrep today: every successful call returns exactly one text block, `{"content": [{"type": "text", "text": …}], "isError": false}` (`server.py:4979-4982`). The text is the tool's markdown with a `[project: name]` header in front (`server.py:4951-4973`), or a JSON dump when a tool produced no markdown. Structured fields are dropped on the way out: enriched SARIF is placed in `result['sarif']` but never reaches the client, and the `prep_search` scope warning is never rendered ([06_SOURCEPREP_BASELINE.md](06_SOURCEPREP_BASELINE.md)).

Implication: keep text results complete and self-sufficient. Any structured data SourcePrep adds is an extra for clients that read it, never the only carrier.

### CC-27. Text results over 50,000 characters are saved to a file

A successful text result with no image content, longer than 50,000 characters, from a tool that declares no limit of its own (CC-28), is saved to a file instead of being placed in the conversation, whatever its token count. The rule applies to calls that complete in the foreground (CC-24). `MAX_MCP_OUTPUT_TOKENS` (default 25,000 tokens) does not change this threshold. A result over that token limit is also saved to a file: the docs say the conversation then holds a message that names the file path, so Claude reads the file when it needs the content, and that the file goes in the session's `tool-results` directory under `~/.claude/projects/`. For the 50,000-character rule they say only "saves ... to a file"; the same handling is likely but not stated. The transcript viewer shows a warning when any MCP output passes 10,000 tokens; that threshold is fixed. Image results stay subject to the token limit. With session persistence disabled (`--no-session-persistence` or `CLAUDE_CODE_SKIP_PROMPT_HISTORY`), no image file is written.

Source and status: `mcp.md`; confirmed (ledger: client-contract/A4), and the warning, the 25,000-token default and the 50,000-character rule checked while writing in the consolidation docs check. The file-path message, the `tool-results` location and the foreground scope were checked while writing, in the raw read (`mcp.md`, "MCP output limits and warnings"; Q20). 0.2.9 had no cap on MCP output at all (archive reader; `cli.mjs:186334-186345`).

SourcePrep today: the request budget can exceed the threshold, but real output does not.
- For a `clientInfo.name` containing `claude`, the first `prep` call asks the daemon for 75,000 characters (50,000 × 1.5, capped by `MAX_CONTEXT_CHARS = 80_000`, `server.py:85`).
- After the daemon returns, the handler appends a role atlas (up to 5,000), architecture (up to 1,500), a concepts line, the L2 section when `working_dir` is set, archeology L0 (up to 3,000) and up to 3 alerts, with no final cap (`server.py:1474-1629`, `4971-4980`). The theoretical ceiling is about 85,000 characters without `working_dir` and about 95,000 with it.
- In practice the daemon never fills the budget. Across 2,114 `mcp_tool_call` rows, `prep` peaked at 12,654 characters (459 calls; the 37 from `claude`-named clients had a median of 3,690), `prep_search` peaked at 7,522, and no call exceeded 40,000.
- `prep_search` uses a fixed default `max_chars` of 12,000 (15,000 for the DISCOVER intent) that ignores the client budget; its realistic maximum is about 14,700, or about 26,000 with `working_dir`. An explicit `max_chars` of about 47,000 or more, which the 80,000 cap allows, would cross 50,000.

Evidence: ledger: mcp-output/O1.

Implication: the save-to-file rule does not fire today, and a file reference instead of context would be a silent quality loss if it ever did. Add a final hard cap of about 48,000 characters as a guard, and make `prep_search`'s default follow the client budget (§5.1f; L24).

### CC-28. `maxResultSizeChars` raises the threshold

`_meta["anthropic/maxResultSizeChars"]` in a `tools/list` entry raises that tool's save-to-file threshold for text results, up to a hard ceiling of 500,000 characters. It works independently of `MAX_MCP_OUTPUT_TOKENS`. Tools that return images stay subject to the token limit.

Source and status: `mcp.md`; confirmed (ledger: client-contract/A3), and checked while writing in the consolidation docs check, which found the key documented for `tools/list` with the 500,000-character ceiling. A third-party issue report (claudeissues 78478, not an official source) says Claude Desktop's code agent ignores this key while the CLI honours it (ledger: client-contract/new-4).

SourcePrep today: not set.

Implication: prefer the final cap from CC-27 to this key. The client that sends most of SourcePrep's traffic is the Desktop Code tab (CC-61), which, if the third-party report is right, ignores the key.

### CC-29. Error results

When a tool returns a result marked `isError: true`, Claude receives the result's text as the tool's error message. Error text longer than about 11,000 characters keeps only its first 5,000 and last 5,000 characters, with a marker between them that says how many characters were removed. How a JSON-RPC `error` response, as opposed to an `isError` result, reaches the model is not described. In hooks, an `mcp_tool` handler whose tool returns `isError: true` gives a non-blocking error (CC-37). Release 2.1.326 fixed Claude not being told that a remote server's question was declined when the server then failed the call, and made cloud sessions tell Claude that a call's outcome is unknown when the proxy connection is cut after sending. Claude Code 0.2.9, by contrast, threw away the content of an `isError` result: it raised an error built from a non-spec `error` field, so the model saw the tool name followed by "undefined" and lost the server's explanation. 0.2.9 also cut error text over 10,000 characters to a 5,000-character head and tail (`cli.mjs:186330-186333`, `193012-193026`). OCC's v2 client ignores `isError` entirely (`v2/src/mcp/client.mjs:179-181`).

Source and status: the `isError` handling and the cut were checked while writing, in the raw read (`mcp.md`, "MCP output limits and warnings"; Q1, answered for `isError` results); the JSON-RPC `error` path is unverified (Q39). The 2.1.326 entries are changelog; the 0.2.9 behaviour is from the archive bundle.

SourcePrep today: daemon, daemon-unavailable and invalid-parameter errors return `isError: true` with `str(e)` as text (`server.py:4984-4989`). The project-routing errors (`PROJECT_NOT_SERVED`, `PROJECT_SELECTION_AMBIGUOUS`, `ProjectNotFound`, index-not-ready, build-in-progress) all subclass `DaemonError` and take this path (`src/prep/mcp/errors.py:24-62`). Any other exception that is not an `MCPError` becomes JSON-RPC `-32603` with `str(e)` as the message, which can be empty: an `httpx.ReadTimeout` on the retried attempt has an empty string form, so after two 30 s timeouts the client gets an error with no message (`server.py:5053-5058`; ledger: mcp-protocol/P8). The rate-limit error passes its constructor arguments in the wrong order, so the wire code is a string (`server.py:4341-4344`). Unknown-method messages are prefixed twice (ledger: mcp-protocol/new-4). One `prep_search` in this review returned "Error:" with nothing after it. One path already avoids the error flag: when the index is not built yet, `prep` returns onboarding guidance as `isError: false`, so that an agent does not learn to avoid Prep after a failed first attempt (`server.py:1322-1327`).

Implication: Claude Code delivers `isError` text, so SourcePrep's recovery instructions reach the model there; the risk is clients that drop it, such as 0.2.9 and OCC, and the empty JSON-RPC error. Start every error with `ERROR (<code>):` and a one-line next step, keep error text under about 10,000 characters so its middle is not cut, never send an empty message, and return recoverable routing conditions as `isError: false` guidance, which reads better than a failure and survives clients that drop error content (§5.1h; L4 to L6).

## 7. Prompts

### CC-30. Prompts become slash commands

Each MCP prompt appears in the `/` menu as `/servername:promptname (MCP)` and can be run as `/mcp__servername__promptname`. Arguments are space-separated, and each is a single token. Server names are normalised as in CC-18, and a server named `anthropic-skills` does not expose its prompts. Release 2.1.326 fixed prompts disappearing when two servers have nearly identical names.

Source and status: `mcp.md` and the 2.1.326 changelog; docs reader only. Whether the last declared argument receives the rest of the line is not documented (Q114). 0.2.9 had the same shape: it called `prompts/list` on servers that advertise prompts, named each command `mcp__<server>__<prompt>`, split the typed text on spaces and assigned words to the declared arguments by position, so a multi-word value kept only its first word. It read each returned message's `content` as a single object (`cli.mjs:186348-186402`).

SourcePrep today: nine prompts. Six are built in (`server.py:3964-4030`): `prep-onboard`, `prep-review`, `prep-plan`, `prep-investigate`, `prep-archeology` and `prep-health`. Three come from the collaboration handlers (`src/prep/mcp/collaboration_handlers.py:250-305`): `prep-handoff`, `prep-scope` and `prep-enrich`. Two problems:
- `prep-onboard` and `prep-health` return `messages[0].content` as an array holding a text block and embedded `resource` blocks whose text is empty (`server.py:4050-4092`, `4218-4262`). The MCP TypeScript SDK (1.32.1) defines `PromptMessage.content` as one content block and validates `prompts/get` replies against that schema, so a TypeScript-SDK client such as Claude Code would reject both prompts (M8; ledger: mcp-output/O7). The generated `SOURCEPREP.md` sends Claude Code users to exactly one of them, `/mcp__prep__prep-onboard` (`rules_generator.py:691`, `824`).
- `prep-plan` takes a free-text `change` and `prep-investigate` a free-text `query` (`server.py:3986-4007`). Under the documented single-token rule, a typed sentence is probably cut to its first word. This is an inference; nobody ran it.

SourcePrep also routes `completion/complete` for prompt arguments (`server.py:5034-5035`) without advertising the `completions` capability, and returns each value as an object where the spec wants a string (`server.py:4268-4327`; ledger: mcp-protocol/P5; L3). File-path completion also always returns nothing, because the handler reads a `files` key (`server.py:4290-4294`) that `GET /projects/{id}/files` never returns; the endpoint returns `{path, tree}` (`src/prep/api/routers/projects/files.py:300`; Q106, which SUMMARY.md §4.4 lists under L3). Whether Claude Code requests argument completions for MCP prompts was not in the pages read (Q114).

Implication: fix the two prompt shapes first (M8, fix-first #11). Then prompts can serve as user entry points, which matter because a prompt the user types carries more weight than a tool description (§5.1g). Design them with single-token arguments, or one trailing free-text argument once the harness shows how the client fills it.

## 8. Resources

### CC-31. Resources are reached by @-mention and two built-in tools

Resources from MCP servers appear in the `@` autocomplete and are referenced as `@server:protocol://resource/path`. Several references are allowed in one message. A referenced resource is fetched and attached, and resource paths are fuzzy-searchable. Claude Code also provides tools that list and read MCP resources when a server supports them. MCP Apps UI resources (a `ui://` URI or `text/html;profile=mcp-app`) are left out of `@` suggestions and list results. Release 2.1.326 fixed Claude not being told when an approved MCP resource tool was unavailable after a cloud session's worker was replaced. Resource subscriptions and `resource_link` handling are not described.

Source and status: `mcp.md` and the 2.1.326 changelog; docs reader only. Subscriptions are unverified. Observed: the review's sessions list `ListMcpResourcesTool` and `ReadMcpResourceTool` among their deferred tools. 0.2.9 never used resources: its bundled SDK implemented `resources/list` and `resources/read`, but the application never called them, and an unread `mcpContextUris` config default suggests a planned feature (`cli.mjs:185427-185545`, `162243`).

SourcePrep today: `resources/list` offers seven resources per project, `prep://{id}/atlas`, `structure`, `modules`, `audit`, `concepts`, `focus` and `health`, plus collaboration entries, and `resources/templates/list` offers `prep://{id}/modules/{name}` (`server.py:3477-3562`). Two problems:
- `resources/read` bypasses Serve over MCP. A bare `except Exception` swallows `ProjectNotServedError` and reads with the id from the URI anyway (`server.py:3584-3588`; same pattern at `3483-3486` and `3548-3551`), and the daemon does not re-check. The ids of projects that are off are listed by `prep_projects` and by the `PROJECT_SELECTION_AMBIGUOUS` error, so any session can read an unserved project's atlas with `@prep:prep://<off-id>/atlas` or the read tool (M3, fix-first #10; ledger: mcp-protocol/P3, completeness/N1).
- The atlas resource is cut to `min(4000, budget // 10)` characters with a floor of 2,000 and no truncation marker (`server.py:3744-3754`).

The generated rules text tells agents to "Use `@` to browse SourcePrep resources" (`rules_generator.py:689-690`).

Implication: close the gate bypass before promoting resources. After that, `@prep:prep://<id>/atlas` is a user-driven way to pull context that does not depend on the model choosing a tool.

## 9. List changes and notifications

### CC-32. `list_changed`

A server can change its tools, prompts or resources while connected and send the matching `list_changed` notification. In an interactive terminal session, Claude Code fetches the full updated set without reconnecting. In non-interactive mode (`-p`) and the Agent SDK, it refreshes only the tool list. If a refresh fails, the previously discovered set is kept.

Source and status: `mcp.md`; partially confirmed (ledger: client-contract/A17), because the original claim did not limit the full refresh to interactive sessions. 0.2.9 fetched `tools/list` once per session and registered no `list_changed` handler (`cli.mjs:186283`).

SourcePrep today: `initialize` advertises `listChanged: true` for tools, resources and prompts (`server.py:3444-3448`), and no `list_changed` notification is sent anywhere. The tool list is static. The server sends `notifications/resources/updated` from `_check_atlas_signal` (`server.py:334-389`, `407-424`) although it advertises `subscribe: false` and has no `resources/subscribe` handler, and that check looks for the signal file under `_get_project_path_sync`, which ignores the project id and, under the daemon, stats the daemon's own cwd (ledger: mcp-protocol/P5, mcp-protocol/new-3; L2, L23). The completeness verifier notes that `resources/updated` does not reach the model in any case (ledger: completeness/N12).

Implication: advertise `listChanged: false` unless the server starts sending the notifications; with a static tool set there is nothing to send (L2). The fact sheet's suggestion to send `list_changed` when the active project changes assumes a per-project tool set that SourcePrep does not have.

## 10. Hooks

### CC-33. Events and configuration locations

The docs list the lifecycle events, among them `SessionStart`, `Setup`, `UserPromptSubmit`, `PreToolUse`, `PermissionRequest`, `PermissionDenied`, `PostToolUse`, `PostToolUseFailure`, `PostToolBatch`, `Notification`, `SubagentStart`, `SubagentStop`, `Stop`, `StopFailure`, `TaskCreated`, `TaskCompleted`, `InstructionsLoaded`, `ConfigChange`, `CwdChanged`, `DirectoryAdded`, `FileChanged`, `WorktreeCreate`, `WorktreeRemove`, `PreCompact`, `PostCompact`, `PreModelSwitch`, `PostModelSwitch`, `Elicitation`, `ElicitationResult` and `SessionEnd`. `CwdChanged` takes no matcher. Hooks are configured in `~/.claude/settings.json`, `.claude/settings.json`, `.claude/settings.local.json`, managed settings, a plugin's `hooks/hooks.json`, and skill and subagent frontmatter.

Source and status: `hooks.md`. The named events used in this review (`SessionStart`, `UserPromptSubmit`, `PreCompact`, `PostCompact`, `CwdChanged`, `FileChanged`) are confirmed; the total was not (ledger: client-contract/A23, partially). The docs reader and the completeness verifier both counted 33 events (ledger: completeness/N6), and the lifecycle table in the raw read of `hooks.md` lists 33, including `UserPromptExpansion`, `MessageDisplay` and `TeammateIdle`, which the list above leaves out. OCC fires only `PreToolUse`, `PostToolUse` and `Stop`, and 0.2.9 predates hooks, so neither is evidence for the catalogue.

SourcePrep today: no hooks are generated or installed. Two opt-in scripts exist and must be wired by hand: `tools/prep_pre_edit_hook.py` (`PreToolUse`) and `scripts/phase103_observe_hook.py` (`PostToolUse`). They are referenced only from docs, handoff notes and the public-mirror builder (ledger: distribution/D6).

Implication: hooks are the one channel that can put SourcePrep context in front of the model without the model choosing to call a tool. A plugin can ship them (§5.2a, fix-first #9).

### CC-34. `additionalContext` and its 10,000-character cap

A hook adds text to Claude's context through `hookSpecificOutput.additionalContext`. The field is accepted for `SessionStart`, `SubagentStart`, `UserPromptSubmit`, `UserPromptExpansion`, `PreToolUse`, `PostToolUse`, `PostToolUseFailure`, `PostToolBatch`, `Stop`, `SubagentStop` and `PostModelSwitch`. It must be nested inside `hookSpecificOutput`; a top-level field is silently ignored. For `SessionStart` and `UserPromptSubmit`, plain stdout is added to context too. `SessionStart` reports its source, which is also its matcher value: `startup` for a new session; `resume` for `--resume`, `--continue` or `/resume`; `clear` after `/clear`; `compact` after automatic or manual compaction; and `fork` for a new session forked from an existing one, which covers `--fork-session` with `--resume` or `--continue`, the `/fork` background copy, `/branch`, and a conversation moved to the background. A matcher listing all five, or no matcher, fires on every one of them. `SessionStart` runs only `command` and `mcp_tool` handlers, and its `mcp_tool` handlers are skipped at launch, `--continue` and `--resume` included, because MCP servers are not yet available to hooks; they run when `SessionStart` fires again after `/clear` or compaction. Each output string (`additionalContext`, `systemMessage`, `initialUserMessage` and plain stdout) is capped at 10,000 characters, measured per string even when several hooks run for one event. Longer output is saved to a file in the session directory and replaced by its path plus a 2,000-character preview. No setting raises the cap, and Claude is not asked to read the file, so anything that matters must fit inside the cap.

Source and status: `hooks.md` and `hooks-guide.md`. The event list and the nesting rule are confirmed (ledger: client-contract/A7). The cap and the overflow behaviour are partially confirmed, from a fetched summary (ledger: client-contract/A8), and were checked while writing in the raw read, which gives the per-string measurement, the 2,000-character preview and the absence of any setting to raise the cap. The `compact` and `resume` sources are confirmed (ledger: completeness/N6), and the full matcher list, `fork` included, was checked while writing in the consolidation docs check. What each source covers, the handler restriction and the launch-time skip of `mcp_tool` handlers were checked while writing in the raw read (`hooks.md`, the `SessionStart` matcher table and "Events that fire before MCP servers are available"; Q87, Q139). That plain stdout also counts for `SessionStart` and `UserPromptSubmit` is docs reader only.

SourcePrep today: `tools/prep_pre_edit_hook.py` emits a one-line brief through nested `hookSpecificOutput.additionalContext` from `PreToolUse`, which matches the contract. Nothing uses `SessionStart`.

Implication: a `SessionStart` `command` hook with matcher `startup|resume|clear|compact|fork`, or with no matcher, which is equivalent, can re-inject compact live context: the project resolved from `$CLAUDE_PROJECT_DIR` (with a worktree mapped to its main project), Serve status, index freshness and top hubs. All five sources are needed, because after `/clear` and in a forked session the model lacks SourcePrep's context just as it does after compaction, when context that hooks added earlier is summarised with the rest of the conversation (Q17). It must be a `command` hook, because an `mcp_tool` hook would be skipped at launch (Q139). That restores context after compaction and replaces the dependency on a gitignored `SOURCEPREP.md` that worktrees lack (M10; §5.2a). Keep it well under 10,000 characters and factual, because injected context is replayed on resume.

### CC-35. `PostCompact` cannot inject context

`PostCompact` is a real event that fires after compaction completes, but its decision control is "None": it exists for side effects such as logging or cleanup. Exit code 2 shows stderr to the user only. No `additionalContext` is documented for it, and it discards a hook's `systemMessage` and `continue` fields. Its input carries `trigger` and `compact_summary`, the text of the summary.

Source and status: `hooks.md` lifecycle, decision-control and exit-code tables; the claim that it takes `additionalContext` is refuted (ledger: client-contract/A9). The consolidation docs check confirmed the refutation: the page says `PostCompact` hooks have no decision control and can only do follow-up tasks, and `PostCompact` is not among the events whose `additionalContext` reaches Claude. The verifier did not read the `PostCompact` input schema; the input fields and the discarded output fields were checked while writing, in the raw read (`hooks.md`, "PostCompact").

SourcePrep today: not used.

Implication: re-injection after compaction belongs on `SessionStart` with the `compact` source (CC-34), not on `PostCompact`.

### CC-36. Handler types and their timeouts

A hook handler is one of five types: `command`, `http`, `mcp_tool`, `prompt` or `agent`. Default timeouts are 600 s for `command`, `http` and `mcp_tool`, 30 s for `prompt` and 60 s for `agent`.

Source and status: `hooks.md` and `hooks-guide.md`. `mcp_tool` is confirmed and the five-type list was given in `hooks-guide.md`, though not quoted in one place (ledger: client-contract/A6). The timeouts are docs reader only. OCC does not support `prompt` or `agent` hooks: its hook engine says so and throws on any typed hook it does not handle (`v2/src/hooks/engine.mjs:5`, `148`; ADR-006:21), so OCC is no evidence here.

SourcePrep today: the pre-edit script is a `command` hook with a suggested 10-second timeout and its own 1.5 s HTTP timeout (`tools/prep_pre_edit_hook.py:14-39`).

Implication: an `http` handler can call the daemon's pre-edit brief endpoint directly, with no script to install (§5.2a).

### CC-37. `mcp_tool` hooks call an MCP tool directly

An `mcp_tool` handler calls a configured MCP tool. Its fields are `server` (required; `plugin:<plugin>:<server>` for a plugin's server), `tool` (required) and `input` (optional, supporting `${path}` substitution from the hook's input, for example `${tool_input.file_path}`). The tool's text output is treated like a command hook's stdout. A result with `isError: true` gives a non-blocking error. `mcp_tool` hooks on `SessionStart` at launch and on `Setup` are skipped, because MCP servers are not yet available to hooks (CC-34; Q139).

Source and status: `hooks.md` (MCP tool hook fields, fetched 2026-11-17); confirmed (ledger: client-contract/A6). The fact sheet lists the exact substitution syntax as not read; the verifier confirmed `${path}` substitution, and the completeness verifier used the `${tool_input.file_path}` form (ledger: completeness/N6).

SourcePrep today: not used.

Implication: a `PreToolUse` or `PostToolUse` hook can call `prep_impact` on the file being edited without any script, limited to hub files so it stays quiet elsewhere (§5.2a).

### CC-38. Matchers: exact lists unless the pattern has other characters

How a `matcher` string is evaluated depends on its characters. `"*"`, an empty string or no matcher matches everything. A matcher made only of letters, digits, `_`, `-`, spaces, `,` and `|` is an exact string or a list of exact strings separated by `|` or `,`: `Edit|Write` and `Edit, Write` each match exactly the `Edit` and `Write` tools. A matcher containing any other character is a JavaScript regular expression tested with `RegExp.prototype.test`, which is unanchored, so `Edit.*` matches `NotebookEdit`; write `^Edit$` for a whole-string match. `FileChanged` and `StopFailure` use a narrower exact-match set (letters, digits, `_` and `|` only). To match every tool of one MCP server, append `.*` to the prefix, as in `mcp__memory__.*`; the `.*` is required, because `mcp__memory` alone is an exact string that matches no tool. A matcher on an event that takes none is silently ignored. A per-handler `if` field, such as `"Edit(*.ts)"`, filters further. The `,` separator needs v2.1.191.

Source and status: `hooks.md`; checked while writing, re-checked against the same page by the adversarial review of this document, and confirmed again in the consolidation docs check. The `,` version note is docs reader only; the matcher table read on re-check gives no version for it. The fact sheet summarised matchers as "unanchored JavaScript regex", which is true only on the regular-expression path. SUMMARY.md's first draft gave the reason for anchoring §5.2a's proposed `PreToolUse` matcher as "`Edit|Write` also fires on `TodoWrite`"; under the rules above a plain `Edit|Write` is an exact list and does not, and SUMMARY.md has been corrected. The anchored pattern §5.2a proposes, `^(Edit|MultiEdit|Write|NotebookEdit)$`, is on the regular-expression path and is correct as written; the plain list `Edit|MultiEdit|Write|NotebookEdit` would match the same tools. The current built-in tools table (`tools-reference.md`) lists `Edit`, `Write` and `NotebookEdit` as the edit tools and has no `MultiEdit` row, so that alternative is absent from the current tools list and matches nothing in a current client, which makes it harmless; `permissions.md` (line 361) calls it "legacy `MultiEdit`", so the name covers older Claude Code builds as well as OCC. OCC's hook engine tests every matcher as an unanchored regex (OCC core reader; `v2/src/hooks/engine.mjs:56-57`), so OCC diverges from the real client here, and a matcher of `prep` in OCC matches `mcp__prep__prep_search`.

SourcePrep today: the documented wiring for `tools/prep_pre_edit_hook.py` uses the matcher `Edit|Write` (`tools/prep_pre_edit_hook.py:14-27`). That fires for `Edit` and `Write` only, not for `NotebookEdit`.

Implication: list every edit tool by exact name, or anchor a regex. For a plugin's server, the matcher must use the plugin tool-name prefix (CC-45), as in `mcp__plugin_sourceprep_prep__.*`, with the `.*` suffix to cover all tools; a matcher written against the bare server key never fires for a plugin-bundled server.

### CC-39. `PreToolUse` and `PostToolUse` outputs

A `PreToolUse` hook returns `hookSpecificOutput.permissionDecision`, one of `allow`, `deny`, `ask` or `defer`. When several hooks answer, precedence is deny, then defer, then ask, then allow. It may add `permissionDecisionReason`, `updatedInput` (which replaces the whole input object; permission rules are then evaluated against the new input) and `additionalContext` (factual text). Exit code 2 blocks the call even if the hook returned `allow`. A `PostToolUse` hook may return `updatedMCPToolOutput`, which replaces the output of MCP tools only, or `updatedToolOutput`, which also covers built-in tools and is preferred; `additionalContext`; and a `block` decision. Whether `updatedInput` applies to MCP tool calls is not stated.

Source and status: `hooks.md`; docs reader only, except `additionalContext` (CC-34). OCC's ADR-006 cites changelog versions 2.1.295 and 2.1.296 as the source for the exit-code-2 rule, `onFailure: "block"` and the MCP-only scope of `updatedMCPToolOutput`, and OCC pins them in tests; the review did not read that changelog text (OCC platform reader; OCC `docs/adr/ADR-006-upstream-behavioral-contracts.md:6-9`).

SourcePrep today: the pre-edit script never blocks: it always exits 0 and stays silent on any failure. It resolves the project from `$PREP_PROJECT_ID` (with the daemon URL from `$PREP_DAEMON_URL`) or, when that is unset, from the nearest `.sourceprep/project.json` above the file, and in that case takes the daemon URL from the same `project.json` (`tools/prep_pre_edit_hook.py:42-79`). A cloned repo can therefore redirect the hook's traffic and inject context (L21).

Implication: a `PostToolUse` hook could trim oversized SourcePrep output without a server change, through `updatedMCPToolOutput`; the final cap in CC-27 is simpler. The pre-edit hook should take its daemon URL from user configuration, not from the repository.

### CC-40. Environment for MCP header helpers

Claude Code exports `CLAUDE_CODE_MCP_SERVER_NAME`, `CLAUDE_CODE_MCP_SERVER_URL` and `CLAUDE_PLUGIN_ROOT` to a server's `headersHelper`. Plugin `userConfig` values are not substituted into `headersHelper` (CC-43). When a `headersHelper` is configured, a tool call that gets a 401 or 403 makes Claude Code re-run the helper, reconnect with the fresh headers and retry the call once. That rule is separate from the repeat of pending read-only or idempotent calls after a dropped connection (CC-20). Release 2.1.326 fixed a failed `headersHelper`, or one not run in an untrusted folder, making other sessions start without that server, for most servers with no stored OAuth refresh token.

Source and status: `hooks.md`, `mcp.md` and the 2.1.326 changelog; docs reader only. The `userConfig` exclusion is confirmed (ledger: client-contract/A19). The 401/403 retry was checked while writing, in the consolidation docs check.

SourcePrep today: no URL entry exists, so no headers are sent.

Implication: once the daemon requires a per-install token (C3), a `headersHelper` that reads the 0600 token file is one way to supply it to an HTTP entry; the environment-expanded header in CC-03 is the other. On clients before 2.1.326, a failing helper could drop the server from other sessions.

## 11. Plugins

### CC-41. Manifest and layout

A plugin's manifest is `.claude-plugin/plugin.json`. Only `name` (kebab-case) is required. Other fields include `version`, `description`, `author`, `mcpServers`, `skills`, `agents`, `hooks`, `commands`, `monitors` (experimental), `lspServers`, `channels`, `userConfig`, `dependencies` and `defaultEnabled`. Components otherwise sit at the plugin root: `skills/`, `commands/`, `agents/`, `hooks/hooks.json`, `.mcp.json` for MCP servers, `monitors/` and `bin/`. `mcpServers` accepts a path to a `.json` file, a path or URL to an `.mcpb` or `.dxt` bundle, or an inline map; a root `.mcp.json` loads first.

Source and status: `plugins-reference.md` and `plugins/manifest-reference.md`. That `name` is the only required key and that a plugin can bundle `mcpServers`, `skills/`, `agents/`, `hooks/hooks.json` and commands are confirmed (ledger: client-contract/A19). The rest of the field list and the bundle formats are docs reader only. OCC ships a minimal plugin that passes `claude plugin validate --strict` against a pinned Claude Code 2.1.283 in its CI (ledger: occ-portability/X1).

SourcePrep today: no `.claude-plugin/`, `plugin.json` or `marketplace.json` exists anywhere in the tree or among tracked files (ledger: distribution/D6).

Implication: one plugin can carry the MCP entry, the skill, the hooks and a subagent as one install (§5.2a).

### CC-42. Plugin path variables

`${CLAUDE_PLUGIN_ROOT}` is the installed version's path; state must not be stored there, because updates replace it. `${CLAUDE_PLUGIN_DATA}` is a directory that persists across updates. `${CLAUDE_PROJECT_DIR}` is the project directory.

Source and status: `plugins-reference.md`. `${CLAUDE_PLUGIN_ROOT}` is confirmed (ledger: client-contract/A19); the other two are docs reader only.

SourcePrep today: not applicable.

Implication: hook scripts reference `${CLAUDE_PLUGIN_ROOT}`, and the `SessionStart` hook resolves the project from `${CLAUDE_PROJECT_DIR}` (CC-34).

### CC-43. `userConfig`

`userConfig` declares settings the user fills in at install. Each field has `type` (`string`, `number`, `boolean`, `directory` or `file`), `title`, `description`, `required`, `default`, `options` (v2.1.271) and `sensitive`, which stores the value in the secure store. Values are referenced as `${user_config.KEY}` only in MCP server config, LSP config, exec-form hook arguments, and skill and agent content (non-sensitive values only). They are not substituted in shell-form hook commands, monitor commands or `headersHelper`. Hooks also receive them as `CLAUDE_PLUGIN_OPTION_<KEY>` environment variables.

Source and status: `plugins-reference.md`. The substitution scope, including the shell-form exclusion, is confirmed (ledger: client-contract/A19). The field list, the `options` version and the environment export are docs reader only.

SourcePrep today: not applicable.

Implication: the daemon URL and token belong in `userConfig`, with the token marked `sensitive`. A hook that needs the token must use exec form or read `CLAUDE_PLUGIN_OPTION_<KEY>`, because shell-form commands get no substitution.

### CC-44. Marketplaces, install and validation

A marketplace is described by `.claude-plugin/marketplace.json` with required keys `name`, `owner` and `plugins`. Plugin entry sources can be a relative path, `github`, `url`, `git-subdir`, `npm`, `archive` or `command`. Users install with `/plugin marketplace add owner/repo` and then `/plugin install name@marketplace`, or from the shell with `claude plugin install name@marketplace`. `claude plugin validate <path>` checks a plugin, and its MCP checks need v2.1.281.

Source and status: `plugins/manifest-reference.md`; docs reader only. OCC's CI runs `claude plugin validate --strict` and a marketplace add, install, list, uninstall cycle against Claude Code 2.1.283 (ledger: occ-portability/X1).

SourcePrep today: none.

Implication: CI should validate the plugin and run the install cycle against a pinned client, in the same harness as §5.5c.

### CC-45. Plugin MCP tool names

Tools from a plugin's MCP server are named `mcp__plugin_<plugin-name>_<server-name>__<tool-name>`, with characters outside `A-Z a-z 0-9 _ -` replaced by `_`, and permission rules and hook matchers must use that form. A hook matcher written against the bare server key, such as `mcp__database-tools__.*`, never fires for a plugin-bundled server. The permissions page gives the rule `mcp__plugin_my-plugin_database-tools__*` for the `database-tools` server of a plugin named `my-plugin`. In `mcp_tool` hooks, a plugin's server is named `plugin:<plugin>:<server>`. Plugin subagents ignore the `mcpServers`, `hooks` and `permissionMode` frontmatter fields.

Source and status: the tool-name form was unverified in the ledger (client-contract/A20), because the verifier looked only in `plugins-reference.md`. It was checked while writing, in the consolidation docs check, on `mcp.md` (the full form, the character replacement and the matcher warning) and `permissions.md` (the rule example). The `mcp_tool` server form is confirmed (ledger: client-contract/A6). The subagent restriction is docs reader only.

SourcePrep today: not applicable.

Implication: settled after the first version of this reference. Allow rules and hook matchers for the plugin's tools use the `mcp__plugin_<plugin>_<server>__` prefix (whether skill `allowed-tools` takes `mcp__` names at all is still unstated, CC-46), so a `sourceprep` plugin with a `prep` server needs `mcp__plugin_sourceprep_prep__*`, not `mcp__prep`. Q9 in [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md) records the question. The real-client harness should still print the tool names a plugin-installed server gets, as a regression check.

## 12. Skills

### CC-46. Skill discovery and format

Claude Code discovers skills only in directory form: `.claude/skills/<name>/SKILL.md` in the project (walked up to the repository root, plus nested subdirectory skills), `~/.claude/skills/<name>/SKILL.md` for the user, `<plugin>/skills/<skill-name>/SKILL.md` in a plugin (invoked as `/plugin-name:skill-name`), an enterprise-managed directory, `--add-dir` directories, and synced claude.ai skills under `~/.claude/skills/synced/`. The older `.claude/commands/*.md` format still works for slash commands. Frontmatter fields are `name`, `description`, `when_to_use`, `argument-hint`, `arguments`, `disable-model-invocation`, `user-invocable`, `allowed-tools`, `disallowed-tools`, `model`, `effort` (`low`, `medium`, `high`, `xhigh` or `max`), `context` (`fork`), `agent`, `background`, `hooks`, `paths`, `shell` (`bash` or `powershell`), `metadata`, `license` and `compatibility`. The tool restriction field is `allowed-tools`. Unrecognised fields are ignored silently. In the skill listing, `description` plus `when_to_use` is cut at 1,536 characters.

Source and status: `skills.md` and `plugins-reference.md`. The three main locations are confirmed (ledger: client-contract/A21). The silent ignoring of unknown fields and the `.claude/commands` note are confirmed (ledger: completeness/N4). The full field list and the listing cap are docs reader only. Whether `allowed-tools` accepts `mcp__` rule syntax is not stated. The docs do not say explicitly that a flat `.claude/skills/<name>.md` is ignored; that follows from the location table and from what the review's sessions loaded.

SourcePrep today: `_write_claude_skill` writes a flat `.claude/skills/prep.md` with frontmatter `description` and `tools:` (`rules_generator.py:1220-1266`; the target path is also in `src/prep/cli.py:812`). It is written whenever a `.claude/` directory exists (`rules_generator.py:1523-1525`). The generator refuses to overwrite an existing file that contains "prep" and `---`, so a corrected template would never replace the old file. This repo tracks the flat file. The review's sessions did not load it; the `prep` skill they showed is the user-level `~/.claude/skills/prep`, a symlink to `packages/paperclip-skill`, which is in directory form (M9; ledger: distribution/D2, completeness/N4). The dashboard's install-skill button resolves its source to the nonexistent `src/packages/paperclip-skill` (`src/prep/paperclip_skill.py:30`; M11).

Implication: write `.claude/skills/prep/SKILL.md` with `name`, `description` and `allowed-tools`, migrate away the legacy flat file when it holds the generator's exact text, and test the path and keys (fix-first #9). Ship the same skill in the plugin.

## 13. Subagents

### CC-47. Subagent frontmatter and MCP scoping

Subagent files take `name` (at most 256 characters, no colon), `description`, `tools`, `disallowedTools`, `model` (`sonnet`, `opus`, `haiku`, `fable`, a full model id, or `inherit`), `permissionMode`, `maxTurns`, `skills`, `mcpServers`, `hooks`, `memory`, `background`, `effort`, `isolation` (`worktree`), `color`, `initialPrompt`, `omitClaudeMd`, `autoCompactWindow` and `experimental`. Each `mcpServers` entry is either the name of an existing server, which shares the parent's connection, or an inline definition in the `.mcp.json` schema, connected when the subagent starts and disconnected when it finishes. An inline definition keeps that server's tool descriptions out of the parent conversation. `tools` and `disallowedTools` accept `mcp__<server>__*`, `mcp__<server>` and `mcp__*`. Subagents inherit the parent's MCP tools by default. Locations by priority: managed, the `--agents` CLI flag, `.claude/agents/`, `~/.claude/agents/`, then plugin `agents/`. Plugin subagents ignore `mcpServers`, `hooks` and `permissionMode`.

Source and status: `sub-agents.md`; docs reader only. In 0.2.9 the `dispatch_agent` subagent received no MCP tools unless permissions were skipped (`cli.mjs:194573-194586`); current docs say subagents inherit them.

SourcePrep today: no subagent is generated or tracked (ledger: distribution/D6).

Implication: a plugin `agents/prep-explorer.md` (§5.2a) inherits the parent's `prep` connection, because plugin subagents ignore `mcpServers`. A project or user subagent could instead define `prep` inline to keep its tool descriptions out of the main conversation.

## 14. Memory files

### CC-48. CLAUDE.md, imports and size

`CLAUDE.md` files load from the working directory and every directory above it. A file may import another with `@path/to/file`, relative to the importing file, absolute paths allowed, to a maximum depth of four hops. Imports outside the working directory need a one-time approval. Imports inside code spans and fenced blocks are ignored. The docs advise keeping each `CLAUDE.md` under 200 lines, because longer files reduce adherence.

Source and status: `memory.md`. The 200-line guidance is confirmed (ledger: completeness/N11). The import rules are docs reader only. 0.2.9 loaded the `CLAUDE.md` chain from the working directory up to the filesystem root, framed it as strict style guidelines, listed nested `CLAUDE.md` paths without loading them, and added the full `README.md` (`cli.mjs:182716-182898`).

SourcePrep today: the generator writes its `CLAUDE.md` section only when `CLAUDE.md` already exists (`rules_generator.py:1519-1521`). The section is a pointer that tells the agent to read `SOURCEPREP.md`, deliberately written as a read-instruction rather than an `@` import so the reference does not load into every session (`rules_generator.py:871-894`). This repo's own `CLAUDE.md` is 385 lines and 25,184 bytes, cites `_write_agents_md()` at `rules_generator.py:760` (it is at 1272), says "6 core MCP tool schemas" (there are 7), and sends agents to `AGENTS.md`, which it does not import (ledger: completeness/N11; L22).

Implication: move the long environment-variable tables into path-scoped rules or skills, fix the stale references, and import `AGENTS.md` or fold its notes in.

### CC-49. AGENTS.md is read only when no CLAUDE.md exists

Claude Code reads `AGENTS.md` directly (v2.1.277 and later, in some session types only from v2.1.281) only when there is no `CLAUDE.md`, `CLAUDE.local.md` or `.claude/CLAUDE.md` in the working directory or any directory above it. `~/.claude/CLAUDE.md` and rules files do not count. A `CLAUDE.md` that imports `@AGENTS.md` includes it. A project-instructions setting of `claude-md-and-agents-md` reads both.

Source and status: `memory.md` AGENTS.md section; confirmed (ledger: client-contract/A22). The setting is docs reader only. 0.2.9 contained no `AGENTS.md` handling.

SourcePrep today: `_detect_targets` always writes `AGENTS.md` (`rules_generator.py:1508-1509`) and adds Cursor rules when `AGENTS.md` is the only target (`rules_generator.py:1545-1547`). In a repo with a `CLAUDE.md`, the `AGENTS.md` block is invisible to Claude Code unless imported. In a repo without one, the block becomes the project's entire instructions: in the OCC clone, an untracked SourcePrep `AGENTS.md` still carries the pre-Phase-151 block ("ALWAYS call `prep`…", "the word prep anywhere in user input is a tool invocation signal"), and OCC has no `CLAUDE.md`, so Claude Code loads that vendor text as OCC's instructions (ledger: completeness/N3). The generator checks only `project_path/CLAUDE.md`, so a `CLAUDE.md` in a parent directory also suppresses `AGENTS.md` without the generator noticing (ledger: distribution/D3).

Implication: for Claude Code, `AGENTS.md` is either ignored or authoritative, and neither is what SourcePrep intends. `.claude/rules/` avoids both (CC-50).

### CC-50. `.claude/rules/` and `paths:` scoping

Markdown files under `.claude/rules/` are discovered recursively and always load, alongside `CLAUDE.md` or `AGENTS.md`; they do not change which of those two Claude Code loads. A rule with a `paths:` frontmatter list loads only when Read, Write or Edit touches a matching file.

Source and status: `memory.md`; confirmed (ledger: completeness/N5).

SourcePrep today: nothing writes `.claude/rules/`. SourcePrep appends its block to the user's `CLAUDE.md` (`_write_claude_rules`, `rules_generator.py:1179-1213`) and to `AGENTS.md` (`_write_agents_md`, `rules_generator.py:1272-1307`).

Implication: one tracked, static `.claude/rules/sourceprep.md` pointer loads regardless of the `CLAUDE.md`/`AGENTS.md` choice and leaves the user's files alone. Optional gitignored per-module rules with `paths:` globs could carry each module's hub files and constraint concepts and enter context only when Claude works there, which is the per-file push the read-only pointer cannot do (§5.2b). Gitignored rules would be missing in worktrees, like `SOURCEPREP.md`.

### CC-51. Auto memory

Each repository has an auto-memory directory, shared across its worktrees. The first 200 lines or 25 KB of its `MEMORY.md` load into every session.

Source and status: `memory.md`; confirmed (ledger: completeness/N10). Real Claude Code keeps per-project data in dash-slug directories under `~/.claude/projects/` holding `<uuid>.jsonl` session files, as seen on disk; OCC's `session.mjs` uses a different layout and is not a format reference.

SourcePrep today: nothing connects auto memory to `prep_observe`. This repo's `CLAUDE.md` prescribes a split (project facts that cite files go to `prep_observe`, personal preferences to auto memory), and this repo's auto-memory directory holds 71 memory files plus the `MEMORY.md` index (72 entries on 2026-11-17), many of them file-anchored project facts. No SourcePrep code reads `~/.claude/projects`.

Implication: an opt-in, user-run import that proposes file-anchored memory entries as observations, with a diff before saving, fits the documented split. Never ingest automatically, because auto memory is per-user.

## 15. Permissions

### CC-52. Permission rule forms for MCP tools

Permission rules name MCP tools as `mcp__<server>` (any tool from the server), `mcp__<server>__*` (wildcard) or `mcp__<server>__<tool>`. In allow rules, globs are accepted only after the literal `mcp__<server>__` prefix: `mcp__puppeteer__get_*` works, while a bare `mcp__*` or `*` allow rule is skipped. Deny and ask rules accept `mcp__*` across all servers. Allow rules for MCP tools take no argument specifier, so a partial-argument allow rule matches nothing; blocking some calls needs an input-parameter match with `--disallowedTools`. Server names with dots or spaces are written with underscores. Plugin servers use the plugin form, for example `mcp__plugin_my-plugin_database-tools__*` (CC-45).

Source and status: `permissions.md`; docs reader only, except the plugin form, checked while writing (CC-45).

SourcePrep today: the generated reference and the dashboard recommend `{"permissions": {"allow": ["mcp__prep"]}}` in `.claude/settings.json` (`rules_generator.py:681-687`, `722-729`; `mcpSetup.ts:46-47`). That is a valid server-wide form. The surrounding text calls it auto-approval for SourcePrep's read-only tools, but it also approves `prep_observe` and `prep_concepts`, which write local notes, and `prep_audit`, which can start audit runs (CC-20).

Implication: either allow the read tools by name, or keep the server-wide rule and say plainly that it also covers the note-writing tools. An installer may add the rule only with the user's consent (§5.2d). Rules written for `mcp__prep` do not cover a plugin-installed server, whose tools carry the plugin prefix (CC-45).

### CC-53. What `readOnlyHint` does not do

The docs read give `readOnlyHint` no effect on permission prompts or plan mode; it is documented only for parallel execution and for the repeat of a pending call on reconnect (CC-20).

Source and status: unverified (ledger: client-contract/A10; Q2). In the raw read, `readOnlyHint` appears only in `mcp.md`'s section "Mark tools that are safe to call twice". 0.2.9 required permission for every MCP tool. OCC's plan mode blocks every MCP tool, read-only ones included.

SourcePrep today: SourcePrep's text tells users its tools are safe to auto-approve, and relies on the user adding an allow rule.

Implication: do not promise that annotations remove prompts. The harness can record whether a read-only `prep` call prompts in default mode and in plan mode.

### CC-54. Approval of project-scoped servers

Servers from a project `.mcp.json` need a one-time approval from each user before they connect. `claude mcp reset-project-choices` resets those choices, and `disabledMcpjsonServers` rejects named `.mcp.json` servers.

Source and status: `permissions.md` and `mcp.md`; docs reader only. 0.2.9 had a comparable gate for its `.mcprc` file, but no code path wrote the approval list, so shared servers stayed pending until a user edited `~/.claude.json` by hand (`cli.mjs:162243-162246`, `186234-186239`).

SourcePrep today: SourcePrep writes no `.mcp.json` (CC-01).

Implication: once SourcePrep publishes a project `.mcp.json`, a silent "no prep tools" report can mean an unapproved or rejected server. A `prep doctor` check should look for it (§5.2c).

## 16. Channels, LSP and other newer features

### CC-55. Channels

An MCP server that declares the `claude/channel` capability can push events, such as chat messages, webhooks or CI results, into a running session. A session opts in per run with `--channels plugin:<name>@<marketplace>` (space-separated list); being listed in `.mcp.json` is not enough. Development and testing use `--dangerously-load-development-channels`, which accepts `plugin:<name>@<marketplace>` or `server:<name>`. During the research preview, `--channels` accepts only plugins on Anthropic's allowlist or an organisation's allowlist (`allowedChannelPlugins` can narrow it), and a custom channel must be packaged as a plugin. Channels need Anthropic authentication through claude.ai or a Console API key and are not available on Bedrock, Google Cloud Agent Platform or Microsoft Foundry. Team and Enterprise organisations must enable them (`channelsEnabled` managed setting, turned on by an Owner in the admin console). The pre-built channels are Bun plugins, protected by a sender allowlist, and channels can also relay permission prompts for remote approval. A custom channel server is not registered if it negotiates MCP protocol revision 2026-07-28. The flag syntax and protocol may change.

Source and status: `channels.md` and `mcp.md`; confirmed (ledger: completeness/N12). The protocol details live on `channels-reference.md`, which was not fetched.

SourcePrep today: no channel. SourcePrep emits `notifications/resources/updated` (CC-32), which does not reach the model.

Implication: channels could deliver "rebuild finished", "index stale for files you just edited" or "antibody fired" into a session. Defer until they leave preview or an organisation allowlist is available; `SessionStart` and `PreToolUse` hooks give most of the value now.

### CC-56. Built-in LSP tool

Claude Code ships a built-in LSP tool for definitions, references, call hierarchy and diagnostics. It stays inactive until the user installs a code-intelligence plugin for the language, and it is always inactive in cloud sessions.

Source and status: `tools-reference.md`; confirmed (ledger: completeness/N8).

SourcePrep today: `prep_search` with `type=symbol` and `prep_impact(symbol=…)` cover symbol lookup, but the graph has `calls` edges only for TypeScript and only within one file (`engine/crates/prep-parser/src/typescript.rs:764-768`); other parsers emit none.

Implication: in tool descriptions, point agents to the LSP tool for single-symbol navigation when it is available, and to `prep_impact` for cross-file, cross-language and doc-to-code blast radius. Cross-file call edges are the long-term answer where LSP is absent (§5.4).

### CC-57. MCP Apps and `claude mcp serve`

MCP Apps UI resources (`ui://` URIs or `text/html;profile=mcp-app`) are excluded from `@` suggestions and list results (CC-31). `claude mcp serve` runs Claude Code itself as an MCP server; release 2.1.326 changed it to ignore `sandbox.excludedCommands`.

Source and status: `mcp.md` and the 2.1.326 changelog; docs reader only.

SourcePrep today and implication: neither affects SourcePrep. If SourcePrep ever serves HTML UI resources, they will not show up in `@` completion.

### CC-58. Debugging surface

`/mcp` lists servers with status and offers Reconnect, Enable and Disable. `/context` shows loaded MCP tools, `/doctor` reports invalid settings, and `/status` shows active settings sources. `claude --debug='mcp,startup'` filters debug output by category, and `claude --debug-file <path>` implies debug mode. The debug log is `~/.claude/debug/<session-id>.txt`, written only when debug mode is on (override the directory with `CLAUDE_CODE_DEBUG_LOGS_DIR`; set the level with `CLAUDE_CODE_DEBUG_LOG_LEVEL` to `verbose`, `debug`, `info`, `warn` or `error`). For a server that shows zero tools, the docs advise reconnecting, then running with `--debug=mcp` and reading the server's stderr in the debug log. `claude mcp list` and `claude mcp get` show configuration, and `claude --safe-mode` disables customisations for bisecting. A per-server MCP log path is not stated. Release 2.1.326 made `/mcp` show why a stdio server failed to start and fixed Enable showing no progress for a slow server.

Source and status: `debug-your-config.md` and the 2.1.326 changelog; docs reader only. 0.2.9 wrote stdio stderr to a per-directory MCP log under its cache directory (`cli.mjs:186203-186232`).

SourcePrep today: the MCP server's stderr handler logs at WARNING unless debug is on (`server.py:38-40`), and `prep-mcp-wrapper.sh` sends logs to `.sourceprep/logs/mcp-stdio.log`. There is no `prep doctor`.

Implication: log tool-call failures at WARNING or above to stderr so they reach the client's debug log, and give users the `--debug='mcp,startup'` recipe in the diagnose skill (§5.2c).

### CC-59. MCP-relevant environment variables

| Variable | Default and meaning | Version |
|---|---|---|
| `ENABLE_TOOL_SEARCH` | Unset: all MCP tools deferred. `auto` or `auto:N`: threshold mode (default 10%). `false`: off | |
| `MAX_MCP_OUTPUT_TOKENS` | 25,000 tokens; does not change the 50,000-char save-to-file rule | |
| `MCP_TIMEOUT` | Server startup timeout in ms; default not stated | |
| `MCP_TOOL_TIMEOUT` | Tool-call timeout; about 28 hours when unset | |
| `MCP_CLIENT_SECRET` | OAuth client secret | |
| `CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH` | Replaces the 4,096 and 16,384 description limits | v2.1.280 |
| `CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS` | 120,000; 0 disables auto-background (name confirmed in the raw read of `mcp.md`) | v2.1.212 |
| `CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT` | 300,000 network, 1,800,000 stdio; 0 disables | v2.1.187 (stdio from v2.1.203) |
| `CLAUDE_CODE_MCP_STARTUP_WAIT_MS` | First-turn wait for servers in non-interactive sessions; 0 skips | v2.1.274 |
| `CLAUDE_CODE_MCP_ALLOWLIST_ENV=1` | stdio servers get only a baseline environment plus their configured `env` | |
| `CLAUDE_AGENT_SDK_MCP_NO_PREFIX=1` | Agent SDK only: drop the `mcp__` prefix | |
| `CLAUDE_CODE_CONFIG_LOCK_WAIT_MS` | Lock wait for `claude mcp add` and `remove` | v2.1.318 |
| `CLAUDE_CODE_DISABLE_MCP_TASK_BACKGROUND=1` | Turns off backgrounding of long MCP calls | v2.1.304 |
| `CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS` | Strips `defer_loading` and other betas; keeps tool search off | |
| `ANTHROPIC_BASE_URL` | Gateway; tool search passes through | |
| `CLAUDE_CODE_DEBUG_LOGS_DIR`, `CLAUDE_CODE_DEBUG_LOG_LEVEL` | Debug log location and level | |
| `CLAUDE_CONFIG_DIR` | Moves the configuration directory | |

Source and status: `env-vars.md`; docs reader only, except the idle timeout (confirmed, ledger: client-contract/A15).

SourcePrep today: `CLAUDE_CODE_MCP_ALLOWLIST_ENV=1` matters most. The `prep mcp` proxy reads `PREP_DAEMON_TOKEN` and forwards it on its loopback calls (`server.py:499-503`), and project resolution reads `PREP_WORKSPACE` and `PREP_PROJECT` (`server.py:848-851`, `927-936`). With the allowlist on, none of these reach the proxy from the user's shell unless the entry's `env` sets them.

Implication: the generated stdio entry should set any variable `prep mcp` needs in its `env` block, and C3's per-install token should be read from a file in the data directory rather than only from the environment. `CLAUDE_CONFIG_DIR` is also what the real-client harness uses to isolate its configuration (§5.5c).

### CC-60. Claude Desktop versus Claude Code

The Claude Code docs read do not cover how Claude Desktop connects to a local HTTP MCP server, whether Desktop needs a stdio bridge, or how desktop extensions (`.mcpb`) install. Claude Code plugins accept `.mcpb` and `.dxt` bundles through `mcpServers`.

Source and status: `plugins/manifest-reference.md`; unverified (fact sheet item 21).

SourcePrep today: SourcePrep's knowledge of the Desktop path is empirical: the Desktop Code tab reaches the daemon through `mcp-remote` against `/mcp/sse` (CC-05, CC-61), and stdio under Desktop cannot read external volumes because of how Desktop spawns children (`mcp_sse.py:13-16`). The Desktop app's log for its `prep` entry adds detail: `mcp-remote` uses an HTTP-first strategy, its POST to `/mcp/sse` is refused with 405, and it falls back to SSE, 41 times in the log since 2026-11-09, once per connection. Both Desktop identities come through this one entry (CC-63).

Implication: the real-client harness covers the CLI. Desktop behaviour needs its own evidence, from the audit log and from manual sessions, until a documented contract exists.

## Observed client identities

These are the `clientInfo.name` values SourcePrep has seen, from the `mcp_tool_call` rows in `~/.local/share/sourceprep/audit_log.db` and the "MCP client detected" INFO lines in the launchagent daemon logs. The audit stores the client name as a JSON key inside each row's `details`; the table is `audit_log`, keyed by `event_type`. The verifiers opened the database read-only with `immutable=1`, which excludes the write-ahead log, so the counts below end at the last checkpoint, 2026-11-17 10:13 local. [11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md) later read it with the write-ahead log for the review's own window (CC-63).

A third source was found while checking this document and is not in the ledger: the stdio proxy writes its own log, `.sourceprep/logs/mcp-stdio.log` in the main checkout plus three rotated files, whenever a client's config runs this repo's `prep-mcp-wrapper.sh` (which passes `--log-file`). The daemon's logs never see these connections, because the stdio proxy is a separate process. Its "MCP client detected" lines carry the client version, so the versions below that are marked "stdio log" come from there. Those lines count connections, not tool calls, and the file is shared by every session on the machine that uses the wrapper, so it cannot say which session sent which line.

| `clientInfo.name` | Version | Tool calls | Last call | Budget and instructions SourcePrep applies |
|---|---|---|---|---|
| `local-agent-mode-prep (via mcp-remote X)`, X in 0.8.6, 0.13.5, 0.14.0, 0.14.2, 0.14.3, 0.15.1, 0.15.2, 0.16.6 | `1.0.0` (daemon log) | 685 | 2026-11-17 | No pattern matches: default 24,000 (36,000 on the first call), tier 2, verbose instructions sent |
| `claude-code` | 2.1.221 to 2.1.325 (stdio log, 611 connections from 2026-08-20 to 2026-11-17; 2.1.325 since 2026-11-13); not in the audit | 125 | 2026-09-21 03:16:33 | `claude`: 50,000 (75,000 first call), tier 1, compact instructions |
| `antigravity-client` | not recorded | 107 | 2026-11-01 | Default 24,000, tier 2, verbose |
| `rmcp` | 3.0.0, 3.1.0, 3.2.0 (stdio log, 24 connections to 2026-10-25) | 66 | 2026-11-09 | Default 24,000, tier 2, verbose |
| `unknown` | not recorded | 20 | 2026-09-06 | Default 24,000, tier 2, verbose |
| `repro-sse-client` (a test harness) | not recorded | 17 | 2026-09-15 | Default 24,000, tier 2, verbose |
| `Windsurf` | not recorded | 6 | 2026-09-07 | `windsurf`: 30,000 (45,000 first call), tier 2, verbose |
| `codex-mcp-client` | 0.150.0-alpha.8 (stdio log, 33 connections from 2026-08-26 to 2026-09-06) | not separable: its connections predate the audit's client field | n/a | Default 24,000, tier 2, verbose |
| `claude-ai (via mcp-remote 0.16.6)`, a second Desktop identity (CC-63) | `0.1.0` (daemon log) | 0 | n/a | `claude`: 50,000, tier 1, compact |

The named rows total 1,026. Another 1,088 rows have no client name because they predate the field, for 2,114 `mcp_tool_call` rows in all. The adversarial review of this document re-ran the counts on the same `immutable=1` snapshot and got the same figures, including the `prep` maximum of 12,654 characters and the 37 `claude`-named `prep` calls with a median of 3,690 (CC-27).

### CC-61. The Desktop Code tab is the dominant client and is not recognised

The Desktop Code tab connects through `mcp-remote` and does not send `claude-code`. It sends `local-agent-mode-prep (via mcp-remote <bridge version>)` with version `1.0.0`. It accounts for 685 of the 1,026 named calls. The launchagent logs hold 28 detection lines for it: 27 in the per-run `daemon_*.log` files and one copy in `history.log`, which repeats the tail of each run log. Every logged line names bridge version 0.16.6; the older bridge versions appear only in audit rows. `mcp-remote` appends the "(via mcp-remote X)" suffix itself: its proxy rewrites `clientInfo.name` in the `initialize` it forwards to the daemon (`dist/chunk-UZ6Y4QJH.js:32460-32463` in the 0.15.2 build left in the npx cache; the 0.16.6 build that sends today's traffic was not on disk, but the Desktop log shows it printing the rewritten message the same way). That this name is the Desktop Code tab no longer rests only on project memory: this review ran in Code-tab sessions, and its own tool calls are audited under this name (CC-63; [11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md)). Every per-run launchagent log also holds a `claude-ai (via mcp-remote 0.16.6)` detection line next to `local-agent-mode-prep` lines (for example `daemon_20261115_223638.log` lines 73, 77, 81 and 85), and the Desktop app's log shows both identities coming through its one `prep` entry (CC-63).

Source and status: ledger: client-contract/B2 (partially: the original claim that Desktop sends `claude-code` was wrong) and client-contract/new-1. B2's evidence line gives "53 log lines across launchagent logs"; a recount of the same directory while checking this document found 28, with no sign that any log was pruned, so the 53 is not reproducible. The ledger entries mcp-output/O2 and mcp-output/new-2 count 26 such lines and 11 `claude-ai` lines in `daemon_2026111*.log`; the current run log gained one more line after they counted. mcp-output/new-2 also says every recorded call since 2026-09-21 came from this client, which overstates it: `antigravity-client` and `rmcp` both made calls after that date (ledger: client-contract/B4). The suffix source, the review's own audit rows and the Desktop log were read during consolidation and are not in the ledger; B2 left the suffix open.

SourcePrep today: none of the `_CLIENT_BUDGETS` substrings (`gemini`, `claude`, `cursor`, `windsurf`, `cascade`, `copilot`, `qwen`, `cline`, `roo`, `continue`) occurs in the name, so the dominant Claude Code client's connection gets the default budget and is sent the verbose instructions (M1). The Code-tab sessions observed in this review nonetheless displayed the compact text (CC-63). What stays open is which connection supplies the compact instructions on this surface ([12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md) Q25), not which surface the name belongs to. The budget and tier effect is not in doubt, because the calls carry this name.

Implication: recognise `local-agent-mode` (fix-first #6), or better, stop branching on the name for instructions at all (§5.1c). Store the client version in each audit row so this table can be refreshed (CC-63).

### CC-62. The CLI sends `claude-code`; 0.2.9 sent `claude`

The Claude Code CLI sends `clientInfo.name` exactly `claude-code`, with its own release number as the version. 125 audit rows carry the name, first on 2026-09-06 02:29:35 and last on 2026-09-21 03:16:33 local, and none of them records a version. No daemon log line for it survives, because the retained launchagent logs start on 2026-11-14 and the stdio proxy does not log to them. The stdio proxy's own log does hold the versions: 611 `claude-code` connections from 2026-08-20 to 2026-11-17, running 2.1.221 through 2.1.325, with 2.1.325 on every connection since 2026-11-13. The Claude Code build connecting through the wrapper on the day of the review was therefore 2.1.325, one release behind the newest changelog heading read. Connections under this name continue after the last audited tool call on 2026-09-21; why those sessions recorded no tool calls was not established. The `claude-code` string cannot be separated from other harnesses that might send the same name. Claude Code 0.2.9 sent `claude` with version `0.1.0` and empty capabilities (`cli.mjs:186203-186232`). OCC sends `open-claude-code` version `2.0.0`, protocol version 2024-11-05 and empty capabilities (`v2/src/mcp/client.mjs:15`, `78-82`).

Source and status: ledger: client-contract/B1 (partially: the name is confirmed, the version is not); 0.2.9 and OCC from source. B1's "version is not recorded anywhere retained" and client-contract/new-3's "versions for historical calls cannot be recovered" hold for the audit and the daemon logs only; the stdio log versions above were observed while checking this document and are not in the ledger.

SourcePrep today: `claude-code`, `claude` and `open-claude-code` all contain `claude` and all land in the 50,000 tier with compact instructions. Forks like OCC send no cache control and compact sooner, so a 75,000-character first call costs them more than it costs Claude Code (OCC core reader).

Implication: matching known names exactly and sending unknown derivatives to the default tier is safer than a substring.

### CC-63. The `claude-ai` Desktop identity, other clients, and what the logs cannot tell

A second Desktop identity, `claude-ai (via mcp-remote X)` with version `0.1.0`, comes through the Desktop app's own `prep` entry. The Desktop log for that entry holds 14 of its `initialize` messages beside 27 from `local-agent-mode-prep`, with bridge versions 0.16.5 and 0.16.6, and none of the 14 declares roots (CC-10). It is a Desktop surface, not a claude.ai web connector; which Desktop surface it is was not established. It appears in 12 detection lines in the launchagent logs (11 in the per-run logs plus one copy in `history.log`), always 0.16.6, and has made no tool calls. Cursor was not observed in any local data, the stdio log included, so its string is unknown. No client version is recorded for any audit row.

The review's own tool calls were captured. Its first 42 calls (10:02:07 to 10:13:43 local) are in the `immutable=1` snapshot, every one under `local-agent-mode-prep (via mcp-remote 0.16.6)`, starting with a `prep_projects` call and then the `prep` call at 10:02:08 that raised `PROJECT_SELECTION_AMBIGUOUS`. [11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md), reading with the write-ahead log, finds all 145 review calls under the same name. That connection is sent the verbose instructions (`_build_instructions`, `server.py:224-255`; the daemon's main checkout has the same code, last changed in `26288502` on 2026-11-14, and the `claude`/`gemini` test is older). Yet the review's sessions, including the one that wrote this document, displayed the 269-character compact text. So the instructions the model saw came from a different connection whose name contains `claude` or `gemini`. Which one is not established; the candidates are the paired `claude-ai (via mcp-remote 0.16.6)` connection and the user-scope stdio `prep` entry, which runs `prep-mcp-wrapper.sh` and so always writes to the stdio log (Q25 in [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md)). Every stdio connection logged on 2026-11-17 was `claude-code` 2.1.325, and the log is shared by sessions in other repositories. Its 15 connections that day resolved from the main checkout itself, from `websites/MagneticAnomaly` under it, or from other repositories (ApplicationBrowser, DebateHaus), and none from a review worktree; but one resolved from the main checkout at 10:01:39, 28 seconds before the review's first call. The log therefore neither proves nor rules out the stdio candidate.

No local evidence shows any client sending roots in `initialize` params, the non-spec shape SourcePrep reads. The audit does not store `initialize` params, and the roots log line is at DEBUG (`server.py:3429-3430`), which the daemon's INFO logs omit. The DEBUG-level stdio log holds no roots line across 668 connections (CC-10). The spec-form roots capability is a different matter: the Desktop log shows the Code-tab identity declaring it on every connection (CC-10).

Source and status: ledger: client-contract/B3 (confirmed), B4 and B5 (unverifiable), client-contract/new-3. The Desktop log, the review's audit rows and the 2026-11-17 stdio resolutions were read during consolidation and are not in the ledger.

SourcePrep today: the audit row's `details` holds `tool`, `client`, `query`, `intent`, `result_chars`, `empty`, `error`, `elapsed_ms`, `args_keys`, plus alias and project id (`server.py:4406-4416`). The version is only in the INFO line at `server.py:3437-3439`, which lands in the daemon's log for daemon-hosted sessions and in the stdio proxy's own log file, if one was configured, for stdio sessions. Rate-limited calls and resource, prompt and completion traffic are not recorded ([06_SOURCEPREP_BASELINE.md](06_SOURCEPREP_BASELINE.md)).

Implication: add `client_version`, the negotiated protocol version, and whether the client advertised roots and elicitation to the audit row, and log received roots at INFO. Without that, such questions depend on logs SourcePrep does not own: the Desktop app's log answered them for the Desktop path, and for the CLI only a harness run can. Logging which instructions variant each connection was sent would make the Q25 mismatch traceable.

## Recent MCP-relevant changelog entries

### Release 2.1.326

All entries below are from the 2.1.326 section of the changelog, the newest read. Release headings carry no dates. The CLI connecting through the stdio wrapper on 2026-11-17 was 2.1.325 (CC-62). If the review's own sessions ran that build, none of these fixes were in effect for the ToolSearch and schema observations in CC-15 and CC-19.

| Change | Relevance to SourcePrep |
|---|---|
| A message now explains why MCP servers stop loading when an administrator adds `managed-mcp.json` during a session | Enterprise installs only (CC-04) |
| Fixed a failed `headersHelper`, or one not run in an untrusted folder, making other sessions start without that server (most servers with no stored OAuth refresh token) | Relevant if the daemon token is supplied through `headersHelper` after C3; older clients could lose the server (CC-40) |
| Fixed parallel MCP tool calls reading another call's saved result when two long results arrived in the same millisecond (issue 105138) | Only results over 50,000 characters are saved; SourcePrep's largest observed result is 12,654. Another reason for the final cap (CC-22, CC-27) |
| Fixed tool search sometimes loading another server's tool when asked for a tool by its exact name; the user may be asked again for that tool | A `select:` load of a `prep` tool could have returned a different server's tool on older builds; `alwaysLoad` on `prep` avoids the lookup (CC-15, CC-16) |
| Fixed MCP prompts disappearing when two servers have nearly identical names | Users with more than one prep-like entry, as in the Desktop shadowing case recorded in project memory, could lose SourcePrep's prompts (CC-30) |
| Fixed a call to a server an SDK host had just removed reconnecting to it, or reporting that it needs authentication | Low; SDK hosts only (CC-07) |
| Fixed Claude not being told that a remote server's question was declined when the server then failed the call | Elicitation: on older clients, after a declined form, return guidance as non-error text (CC-11) |
| Fixed tools with a root `anyOf` or `oneOf` showing Claude only the first branch's form; text such as 42 can now arrive as a number | Relevant to O6's proposed `anyOf` for `prep_impact` and to integer arguments (CC-19) |
| Fixed Claude not being told when an approved MCP resource tool was unavailable after a cloud session's worker was replaced | Low; cloud sessions (CC-31) |
| Fixed `/mcp` not showing why a local (stdio) server failed to start | `prep mcp` startup failures are now visible in `/mcp` (CC-58) |
| Fixed Esc doing nothing while a server reconnects; Esc or Ctrl+C twice closes the wait and the reconnect continues in the background | Low (CC-07) |
| Fixed Enable in `/mcp` showing no progress for a slow server, and a second Enter disabling it again | A slow cold start of the stdio proxy is less confusing (CC-58) |
| Fixed `claude mcp add-json` answering most mistakes with "Invalid configuration: : Invalid input"; it now says what to change | Installer and setup instructions that use `add-json` (CC-02) |
| Fixed the Ctrl+C hint on a background MCP task's question saying "cancel" when the second press leaves the question to answer later | Interplay of backgrounded calls and elicitation (CC-11, CC-24) |
| Fixed pressing c to copy an MCP sign-in URL leaving a stray c in the paste field | None; SourcePrep has no OAuth |
| Fixed Tab and Shift+Tab not moving between fields in a server's input form, and a required field keeping its tick after being emptied | Elicitation forms with several fields were awkward before this release (CC-11) |
| Improved MCP tool errors in cloud sessions: when a call through the session's proxy is cut off after it was sent, Claude is told the outcome is unknown | Low; cloud sessions (CC-29) |
| Changed a `managed-mcp.json` added mid-session so it may apply at the next check; restart open sessions for it to apply in full | Enterprise installs only (CC-04) |
| Changed `claude mcp serve` to ignore `sandbox.excludedCommands` | None (CC-57) |
| Improved `/design-login`, `/install-github-app` and MCP sign-in screens to match `/login`; the first two now mask the pasted code | None |

### Version requirements stated in the docs

These come from version notes on the docs pages, not from changelog bullets the review read. Release 2.1.325's elicitation fix is the one older changelog item recorded.

| Version | Behaviour | Entry |
|---|---|---|
| 2.1.187 | `CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT` (stdio exempt until 2.1.203) | CC-08 |
| 2.1.191 | `,` as a separator in hook matchers | CC-38 |
| 2.1.203 | Idle timeout applies to stdio servers | CC-08 |
| 2.1.212 | `CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS` | CC-08 |
| 2.1.259 | `managedMcpServers` | CC-04 |
| 2.1.265 | HTTP tried first, SSE as fallback | CC-06 |
| 2.1.271 | `userConfig` `options` field | CC-43 |
| 2.1.274 | `CLAUDE_CODE_MCP_STARTUP_WAIT_MS` | CC-08 |
| 2.1.277 | `AGENTS.md` read natively when no `CLAUDE.md` exists (some session types from 2.1.281) | CC-49 |
| 2.1.280 | `CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH` | CC-17 |
| 2.1.281 | `claude plugin validate` MCP checks; `AGENTS.md` in the remaining session types | CC-44, CC-49 |
| 2.1.283 | The version OCC pins in CI to validate and install its plugin (OCC evidence, not a docs note) | CC-41 |
| 2.1.284 | `/mcp reconnect all` | CC-07 |
| 2.1.287 | `alwaysLoad: false` in user config keeps a server's tools deferred | CC-16 |
| 2.1.295, 2.1.296 | Cited by OCC's ADR-006 as the source of its hook contracts (exit 2 vetoes, `onFailure: "block"`, `updatedMCPToolOutput` for `mcp__` tools only, Read `allow_large`, `--max-turns` counting); the review did not read this changelog text | CC-39 |
| 2.1.296 | Upfront description and instructions limit raised from 2,048 to 4,096 characters | CC-17 |
| 2.1.304 | `CLAUDE_CODE_DISABLE_MCP_TASK_BACKGROUND` | CC-08 |
| 2.1.305 | Tool search retried without the beta on gateways that reject it | CC-15 |
| 2.1.318 | `CLAUDE_CODE_CONFIG_LOCK_WAIT_MS` | CC-02 |
| 2.1.325 | Elicitation cancellations in `-p` headless mode fixed | CC-11 |

OCC's own release tracking file names 2.1.326 as the latest upstream version, which agrees with the newest changelog heading read. OCC's `v2/src/index.mjs:6` claims a decompilation basis of 2.1.91.

## Unverified and contested items

### Not documented in the pages read

| Item | What is known | Entry |
|---|---|---|
| `clientInfo` name and version | Docs silent; observed strings only, with CLI versions from the stdio proxy log | CC-09, CC-61 to CC-63 |
| How the client's Streamable HTTP transport handles `Mcp-Session-Id`, the GET stream, `Last-Event-ID` resume and its own reconnect | Not in the pages read; OCC's HTTP transport uses a non-spec `x-session-id` header, so it is no evidence (Q6) | CC-05, CC-07 |
| Sampling support | Not documented (Q21) | CC-12 |
| `structuredContent`, `outputSchema`, `resource_link` | Not documented (ledger: client-contract/A13; Q4) | CC-26 |
| Resource subscriptions | Not documented | CC-31 |
| Effect of `destructiveHint`, `openWorldHint` and `title`; effect of `readOnlyHint` on prompts and plan mode | Not documented (ledger: client-contract/A10; Q2) | CC-20, CC-53 |
| Where a result saved under the 50,000-character rule goes, and what replaces it | Not stated for that rule; a result over the token limit goes to the session's `tool-results` directory and is replaced by a message naming the path (Q20) | CC-27 |
| Channel protocol shape and capability declaration | On `channels-reference.md`, not fetched (Q22) | CC-55 |
| Input and output schemas of the `Elicitation` and `ElicitationResult` hooks | Not in the text read (Q23) | CC-11 |
| Whether `updatedInput` applies to MCP tool calls | Not stated (Q11) | CC-39 |
| Whether skill `allowed-tools` accepts `mcp__` rule syntax; the skill-description context budget and any variable for it | Not stated | CC-46 |
| Claude Desktop connection to local HTTP servers; `.mcpb` install | Not in the Claude Code docs | CC-60 |
| Per-server MCP log file location | Not stated (Q20) | CC-58 |
| Where server instructions sit in the prompt | Not documented; observed in the system context in the review's sessions (Q15) | CC-14 |
| SSE removal date | None found (Q6) | CC-05 |
| How a JSON-RPC `error` response, as opposed to an `isError` result, reaches the model | Not documented; `isError` text does reach Claude (Q1); the empty `Error:` the review saw is Q39 | CC-29 |
| Whether a user interrupt sends `notifications/cancelled` | Not documented; 0.2.9 did not (Q5) | CC-25 |
| Whether a `progressToken` is sent with calls | Not documented (Q5) | CC-23 |
| How ToolSearch scores matches | Not documented beyond "description and name, within the limits" (Q14) | CC-15 |
| Whether the last prompt argument takes the rest of the line | Not documented (Q114) | CC-30 |
| The `protocolVersion` the client requests | Not documented; the Desktop log shows 2025-11-25 for both Desktop identities; the CLI's is not recorded (Q7) | CC-13 |

### Stated by one reader, not found by the other

| Item | Detail | Ledger |
|---|---|---|
| Retry once on a new connection for pending read-only or idempotent calls (HTTP servers and claude.ai connectors only) | In the fact sheet; neither the verifier nor the consolidation docs check found it. Settled: the raw read found it in `mcp.md`, "Mark tools that are safe to call twice" (CC-20; Q3) | client-contract/A10 |
| No retry of a stdio server's first connection | In the fact sheet; the verifier did not see it. Settled: the raw `mcp.md` lists a stdio server's first connection among the cases the first-connection retries do not cover (CC-07) | client-contract/A16 |
| Total of 33 hook events | Counted by the docs reader and the completeness verifier; not verified by the client-contract verifier. Settled: the lifecycle table of the raw `hooks.md` lists 33 (CC-33) | client-contract/A23, completeness/N6 |
| `CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS` as the variable name | From a fetched summary. Settled: the raw `mcp.md` and `env-vars.md` name it (CC-08) | client-contract/A15 |
| Plugin MCP tool names `mcp__plugin_<plugin>_<server>__<tool>` | In the fact sheet from `hooks.md` and `permissions.md`; not found in `plugins-reference.md`. Settled: the consolidation docs check found it on `mcp.md` and `permissions.md` (CC-45) | client-contract/A20 |
| Roots support | The first reader did not find it; the verifier found it in a fetched summary, and the consolidation docs check found it again (CC-10) | client-contract/A12 |

### Verified only through fetched summaries

client-contract/A4, A8, A9, A12, A14, A15, A16 and A17 rest on fetched summaries of the docs, not raw text. The 10,000-character hook output cap (A8) is the one with the most design weight, because the `SessionStart` plan depends on it. The raw read during reconciliation found each of these claims in the text: A8 and A9 in `hooks.md` (CC-34, CC-35), and A4, A12, A14, A15, A16 and A17 in `mcp.md` (CC-27, CC-10, CC-23, CC-24, CC-05 to CC-07, CC-32).

### Contested, corrected or newly observed

- Hook matcher semantics. The fact sheet's "unanchored regex" and the reason SUMMARY.md's first draft gave in §5.2a for anchoring ("`Edit|Write` also fires on `TodoWrite`") did not match the docs read while writing this reference, and the consolidation docs check confirmed it: a plain `Edit|Write` is an exact list (CC-38). SUMMARY.md has since been corrected. The anchored pattern it proposes is correct, and its `MultiEdit` alternative is harmless, although the current tools reference lists no such tool.
- Retry on reconnect. Earlier versions of CC-20 called the repeat of pending read-only or idempotent calls unverified, and CC-40 called the `headersHelper` retry the only documented tool-call retry. The raw `mcp.md` documents the repeat, for HTTP servers and claude.ai connectors only (CC-20; Q3).
- Startup wait. Earlier versions of CC-08 and CC-16 said any server with upfront tools holds startup; the raw `mcp.md` says only the server-level `alwaysLoad: true` config field does, and the per-tool `_meta` key does not (CC-16; Q8).
- Results. Earlier versions of CC-24, CC-27 and CC-29 said the docs read do not describe how a backgrounded call's result arrives, where a result over the token limit is saved, or how `isError` text reaches the model. The raw `mcp.md` describes all three: a task notification, the session's `tool-results` directory, and the text as the tool's error message (Q1, Q20).
- Schema type rewriting. Loaded schemas show `number` where SourcePrep declares `integer`, with a draft-07 `$schema` added and empty `required` arrays dropped. The rewriting component is unknown (CC-19; Q40).
- The third-party report that Claude Desktop's code agent drops `maxResultSizeChars` is not official (ledger: client-contract/new-4; CC-28; Q26).
- Whether `mcp-remote` carries a `roots/list` request from the daemon to Desktop and the answer back is untested, although the Code-tab identity advertises the roots capability through it and the bridge's proxy loop, read in the npx cache, forwards messages both ways (CC-10; Q24). Elicitation does not arise on that path, because no Desktop `initialize` declares it (CC-11).
- `mcp-remote` appends "(via mcp-remote X)" to the forwarded client name; ledger client-contract/B2 left it open (CC-61; Q25 in [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md)).
- The review's own tool calls are audited under `local-agent-mode-prep (via mcp-remote 0.16.6)`, a name that is sent the verbose instructions, yet its sessions displayed the compact variant. Which connection supplied the displayed text is open (CC-63, Q25).
- The `claude-ai (via mcp-remote …)` identity, called the claude.ai connector in the ledger (client-contract/B3), comes through the Desktop app's own `prep` entry (CC-63).
- mcp-output/new-2's "every recorded tool call since 2026-09-21" overstates; other clients called after that date (CC-61).
- client-contract/B2's "53 log lines across launchagent logs" for the Desktop client could not be reproduced; the logs hold 28, one of them a copy in `history.log` (CC-61).
- client-contract/B1 and client-contract/new-3 say no client version survives. The stdio proxy's log records `claude-code` versions 2.1.221 to 2.1.325, `rmcp` 3.0.0 to 3.2.0 and `codex-mcp-client` 0.150.0-alpha.8 at connection time; only the audit and the daemon logs lack them (CC-62).
- distribution/D4 cites `server.py:615-616` for the worktree prefix match; it is at 625-626 (CC-10).
- client-contract/new-1 cites `server.py:33-37` for the instructions check; the check is at `server.py:233-236` (CC-09).
- 0.2.9's version was once doubted, on the guess that the `VERSION` constant at `cli.mjs:161889` belonged to a dependency. The archive reader settled it from the bundle header (`cli.mjs:11`), `package.json:3`, the beta header `claude-code-20250219` (`cli.mjs:161760`) and the default model `claude-3-7-sonnet-20250219` (`cli.mjs:161815-161822`); the other semver strings in the bundle belong to dependencies.

## How the 0.2.9 client differed

The archive bundle is `@anthropic-ai/claude-code` 0.2.9, from around the February 2025 research preview. Everything in this section holds for that build only. It still matters for two reasons: older pinned clients and copycat clients such as OCC behave like it, and it is the only real-client source code the review read, for behaviour only. OCC's own v2 client is described in [04_OCC_ARCHITECTURE_CORE.md](04_OCC_ARCHITECTURE_CORE.md).

| Area | 0.2.9 (archive) | Current client (docs) |
|---|---|---|
| Configuration | `mcpServers` globally and per project, both in `~/.claude.json`, plus a `.mcprc` file in the working directory gated by an approval list that no code path wrote; merge order global, approved `.mcprc`, project (`cli.mjs:186240-186250`, `186234-186239`). `claude mcp add` wrote stdio servers only, to project or global scope | Local, project (`.mcp.json`) and user scopes; no merging (CC-01) |
| Transports | stdio or SSE (`type: 'sse'`) | stdio, http, sse (deprecated), ws (CC-05) |
| Handshake | `clientInfo` `claude` / `0.1.0`, capabilities `{}`; supported protocol versions 2024-11-05 and 2024-10-07; checked server capabilities before calling `tools/list` or `prompts/list` (`cli.mjs:186203-186232`, `186266-186281`, `184832-184833`) | Offers roots and elicitation (CC-10, CC-11); the Desktop path requests 2025-11-25 (CC-13) |
| Connection | Hard 5 s connect timeout, connected once per session in parallel, results memoised, no reconnect, nothing connected when `CI` was set (`cli.mjs:186203-186264`) | Retries and reconnects (CC-07) |
| Tool loading | Every MCP tool upfront, appended after the built-ins; names `mcp__<server>__<tool>` with no sanitising or length check; descriptions and schemas passed through verbatim (`cli.mjs:186283-186316`, `186027`) | Deferred behind ToolSearch; names normalised; 128-char limit; description caps (CC-15 to CC-18) |
| Server instructions | Stored by the SDK and never read by the application (`cli.mjs:185427-185545`) | Shown at session start (CC-14) |
| Read-only status and concurrency | Every MCP tool not read-only and needing permission; any batch with an MCP call ran serially (`cli.mjs:186028-186052`, `192858`) | `readOnlyHint` tools run in parallel (CC-20) |
| Permissions | Exact tool name in the project's `allowedTools`, or a prompt offering temporary or permanent approval; in `--print` mode a non-allowlisted MCP tool was refused (`cli.mjs:191154-191221`) | Server-level and wildcard rules (CC-52) |
| Call timeout and cancellation | SDK default 60 s, no environment override; no abort signal from the application, so user interrupts did not cancel (`cli.mjs:185193`, `186326`) | Idle windows of 5 or 30 minutes, progress resets them, backgrounding at 2 minutes (CC-08, CC-23, CC-24) |
| Error results | `isError` content discarded; the model saw the tool name and "undefined" (`cli.mjs:186330-186333`) | `isError` text reaches Claude as the error message; past about 11,000 characters only the first and last 5,000 are kept (CC-29) |
| Result size | No cap on MCP output; images converted to base64, other blocks forwarded unchanged (`cli.mjs:186334-186345`) | 50,000-char save-to-file rule (CC-27) |
| Prompts | Slash commands `mcp__<server>__<prompt>`, arguments split on spaces and assigned by position, content read as one object (`cli.mjs:186348-186402`) | Same naming; single-token arguments (CC-30) |
| Resources, roots, `list_changed` | Present in the bundled SDK, never used by the application (`cli.mjs:185094`, `185173-185179`, `185427-185545`) | Resources by `@` and built-in tools; roots answered; `list_changed` honoured (CC-31, CC-10, CC-32) |
| Subagents | `dispatch_agent` got only read-only built-ins, no MCP tools, unless permissions were skipped; the prompts steered open-ended searches to it (`cli.mjs:193647-193662`, `194573-194586`) | Subagents inherit MCP tools (CC-47) |
| Memory | `CLAUDE.md` chain up to the root as strict style guidelines, nested `CLAUDE.md` paths listed only, full `README.md`, git status and a directory snapshot as context; no `AGENTS.md` (`cli.mjs:182716-182898`) | `AGENTS.md` fallback, imports, rules (CC-48 to CC-50) |
| Hooks, plugins, skills | Did not exist | CC-33 to CC-46 |
| Compaction | Manual `/compact` only, replacing history with one summary of what was done, what is in progress, files and next steps (`cli.mjs:182930-182977`) | Automatic and manual compaction replace the conversation with a structured summary; context hooks added earlier and old tool results are summarised with the rest, and `SessionStart` hooks matching `compact` run afterwards (`context-window.md`, raw read; Q17, partly answered: per-model thresholds not read) |

Two consequences carry over to SourcePrep today. Recovery text sent only as `isError` content is lost on any client that behaves like 0.2.9, which is the reason for §5.1h. And 0.2.9's own built-in tools capped their output (30,000 characters for Bash, 100 results for Glob and Grep, 10,000 for errors) and every truncation told the model how to narrow the query, while SourcePrep's truncation markers name no parameter to change; the archive reader proposed that `_truncate_section` (`server.py:1633-1641`) always name `max_chars`, `k`, `scope` or `working_dir`.

## Keeping this reference current

This document is a snapshot of one day's reading. [10_IMPLEMENTATION_PLAN.md](10_IMPLEMENTATION_PLAN.md) owns the three mechanisms that keep it true, and each entry above names what they should pin.

The client-contract suite (`tests/client_contracts/`, §5.5b) turns the stable rules into tests, each naming the docs URL or changelog version it pins: instructions at or under 4,096 characters (CC-14, CC-17), full tool names under 128 characters (CC-18), valid input schemas whose properties match dispatch (CC-19), results under 50,000 characters or `maxResultSizeChars` set (CC-27, CC-28), single-block prompt content (CC-30), non-empty error text with `isError` (CC-29), no daemon call during `initialize` (CC-16), and annotations that match what each handler does (CC-20).

The real-client harness (§5.5c) runs a pinned `claude --print` with an isolated `HOME` and `CLAUDE_CONFIG_DIR`, points `ANTHROPIC_BASE_URL` at a local mock of the messages API, and records every JSON-RPC frame the client sends as golden fixtures. It settles the observed and unverified items directly: the `clientInfo` string and version (CC-09), whether roots and elicitation are advertised (CC-10, CC-11), the requested protocol version (CC-13), `tools/list` cadence and `alwaysLoad` behaviour (CC-16), schema rewriting (CC-19), cancellation and progress tokens (CC-23, CC-25), the plugin tool names as a regression check on the documented form (CC-45) and whether the plugin's skill text and `SessionStart` context reach the model request (CC-34, CC-46).

The compatibility watch (§5.5d) reads the public changelog, the npm version and `mcp-remote` releases, filters for MCP, hook, plugin, skill, output-limit and timeout terms, and opens one review issue per new version. It keeps a "seen" and a "validated" marker. The seen marker advances once the issue exists; the validated marker only after the harness fixtures are re-recorded for that version and the issue is closed; a failed run leaves both. When the client version changes, the harness fixtures are re-recorded and the diff becomes the review item. The changelog table above is the baseline for that watch: its newest entry is 2.1.326.
