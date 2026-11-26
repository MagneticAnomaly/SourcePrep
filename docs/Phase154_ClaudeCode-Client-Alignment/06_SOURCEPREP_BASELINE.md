# SourcePrep baseline at commit 24e7bac9

Phase 154 · explanation · 2026-11-17 · [index](README.md)

This is SourcePrep's state before any Phase 154 change, on the three surfaces the review covered: the MCP server, the channels that put SourcePrep in front of agents, and the LLM layer behind the enrichment pipeline. The rest of the document set measures against it. [07_DEFECTS_CRITICAL_HIGH.md](07_DEFECTS_CRITICAL_HIGH.md) and [08_DEFECTS_MEDIUM_LOW.md](08_DEFECTS_MEDIUM_LOW.md) expand the verified defects, [09_OPPORTUNITIES.md](09_OPPORTUNITIES.md) the opportunities, and [10_IMPLEMENTATION_PLAN.md](10_IMPLEMENTATION_PLAN.md) says what changes and in what order.

## Reading this baseline

### Where the facts come from

Three first-wave readers built the inventory, one each for the MCP surface, the distribution surface and the LLM layer ([01_METHOD.md](01_METHOD.md) describes the process). Nine second-wave verifiers then tried to refute the claims that mattered most. Their verdicts are in [13_VERIFICATION_LEDGER.md](13_VERIFICATION_LEDGER.md) and are cited here as "ledger: cluster/id". Where a verifier corrected a reader, this document uses the corrected statement and names the correction. Claims no verifier tested are marked "not re-verified"; they rest on one reader's reading of the code plus the spot checks made while writing this document.

The research ran against commit `24e7bac9`. The branch head adds only Phase 154 documents: `git diff 24e7bac9 HEAD` is empty for `src/`, `scripts/`, `tools/`, `packages/`, `engine/`, `pyproject.toml`, `.claude/`, `.cursor/`, `CLAUDE.md` and `AGENTS.md`. Line numbers were re-checked at the branch head. Where a reader's number was off by a line or two, this document gives the current one.

### Vocabulary

Status in the inventory tables is one of three words. "Implemented" means the capability works as intended. "Partial" means it exists but is incomplete, misdirected, or contradicted by other code. "Missing" means there is no code for it.

Severity is the first-wave reader's rating, followed by the ledger's rating when a verifier re-rated the claim. The ledger rating wins.

"Maps to" names the identifier a weakness carries elsewhere in the set: defects C1-C3, H1-H2 and M1-M26 from SUMMARY.md; low defects L1-L26 and M27 as numbered in [08_DEFECTS_MEDIUM_LOW.md](08_DEFECTS_MEDIUM_LOW.md); fix-first items #1-#15; and opportunities 5.1a-i, 5.2a-e, 5.3.1-5.3.7, 5.4.1-5.4.6, 5.5a-e and 5.6.N as numbered in [09_OPPORTUNITIES.md](09_OPPORTUNITIES.md). L1-L22 are the items of SUMMARY section 4.4's low list; M27 and L23-L26 are proposed by 08 for verifier findings SUMMARY's defect lists left without an ID, and SUMMARY section 10 lists them as proposed. SUMMARY's section 5.3 is one list, which 09 splits into 5.3.1-5.3.7, and 5.6.N entries are 09's own. "Not in SUMMARY" means the weakness is real but the condensed review did not carry it; an 08 or 09 identifier after it says where the rest of the set picked it up. Open questions are cited as Q1-Q139 from [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md).

"This session" in a reader's evidence means the review sessions themselves. They ran in Claude Code in the Desktop app's Code tab, inside git worktrees under `.claude/worktrees/`, with SourcePrep connected through the daemon's SSE endpoint. Facts about Claude Code's own behaviour (tool deferral, roots, hooks, file locations, timeouts) come from the official documentation and are set out in [03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md). This document uses them only to explain effects. The readers' notes on the quality of `prep` tool answers are in [11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md); the few that serve as evidence for a status claim are cited where they are used.

## 1. MCP server

### 1.1 What the server is

SourcePrep's MCP server is a hand-written JSON-RPC dispatcher. It is not built on the MCP SDK. `src/prep/mcp/server.py` is 5,064 lines. Its class `MCPServer` holds per-session state, routes methods in `handle_request` (server.py:5005-5059), and answers every tool call by calling the daemon's REST API over loopback HTTP through one pooled `httpx.AsyncClient` with a 30 s timeout (server.py:395). The tool schemas live separately in `src/prep/mcp_tools.py` (1,097 lines). A second, older implementation, direct mode (`src/prep/mcp_direct.py`, 679 lines), runs the index in-process with no daemon.

Server mode runs under three hosts, and each host creates its own `MCPServer`:

1. The stdio proxy. `prep mcp` (cli.py:702-758, default `--mode server --auto`) starts it through `src/prep/mcp_server.py`. This repo's `prep-mcp-wrapper.sh` runs it with a log file under `.sourceprep/logs/`. The read loop is `run_stdio` in `src/prep/mcp/transport.py:45-118`.
2. The daemon-hosted legacy HTTP+SSE endpoint, `GET /mcp/sse` plus `POST /mcp/message` (`src/prep/api/routers/mcp_sse.py:94-179`), mounted in the daemon at `src/prep/server.py:887`. Claude Desktop reaches it through the mcp-remote bridge. The router's docstring explains why: a stdio server spawned by Claude Desktop is attributed to its own interpreter under macOS TCC and cannot read external volumes (mcp_sse.py:11-16).
3. The standalone `prep mcp --transport http`, a second legacy SSE server on port 8401 (transport.py:143-254).

`handle_request` routes ten methods: `initialize`, `tools/list`, `tools/call`, `resources/list`, `resources/templates/list`, `resources/read`, `prompts/list`, `prompts/get`, `completion/complete` and `ping`. Every message without an id returns `None` (server.py:5011-5015); even `notifications/initialized` is a bare `pass`. Anything else with an id raises `MethodNotFoundError`. That covers `logging/setLevel`, `resources/subscribe`, and responses to server-initiated requests: a message with an id and no method is treated as method `''` and rejected (ledger: mcp-protocol/P7).

### 1.2 Capability inventory

#### Handshake and client identification

| Capability | Status | Evidence | Notes |
|---|---|---|---|
| Protocol version negotiation | partial | server.py:63 comment "MCP Protocol Constants (spec 2025-11-25)"; server.py:66 `MCP_PROTOCOL_VERSION = "2024-11-05"`; server.py:3442-3443 returns it without reading `params["protocolVersion"]`; mcp_direct.py:30 pins the same value; tests/test_mcp_server.py:96-115 assert only the constant | Only 2024-11-05 is ever returned, whatever the client asks for. The client's `capabilities` object is never stored, so no later feature can be gated on a negotiated version. The result carries `instructions`, which 2024-11-05 does not define (ledger: mcp-protocol/P5). |
| `serverInfo` | partial | server.py:3449-3452 `{name: "prep", version: "2.0.0"}`; pyproject.toml:7 `version = "0.1.0"`; mcp_direct.py:409-412 `{name: "prep-direct", version: "0.1.0"}` | No `title`. The version is hard-coded and unrelated to the package version, and the two modes disagree on name and version. |
| Advertised capabilities | partial | server.py:3444-3448 `tools.listChanged: true`, `resources: {subscribe: false, listChanged: true}`, `prompts.listChanged: true`; mcp_direct.py:406-408 `tools.listChanged: false` only | No `list_changed` notification is ever sent. `completion/complete` is served (server.py:5034-5035) but `completions` is not advertised. No `logging` capability. |
| Instructions string | implemented | server.py:224-255 `_build_instructions`: compact branch when the client name contains "claude" or "gemini" (233-244, 269 chars), verbose branch otherwise (245-255, 568 chars) | Both texts are quoted in 1.3. The compact one appeared verbatim in the review sessions' system context. Both say all tools are read-only, which the annotations contradict. Direct mode sends no instructions (mcp_direct.py:403-413). |
| Client identification and context budgets | implemented | server.py:3433-3440 stores `clientInfo.name` and `version` and logs them at INFO; `_CLIENT_BUDGETS` server.py:161-179; first substring match in dict order wins (181-191); first `prep` call gets x1.5 (193-212), clamped to `MAX_CONTEXT_CHARS` 80,000 (85); tier from the base budget (214-222, context_tier.py:209-213); role-atlas cap `max(4000, base // 10)` (1492) | Matching is a substring test. `_client_version` is stored and never used. The client that makes most real tool calls, the Desktop Code tab, matches no key (ledger: client-contract/B2). The budget table is in 1.3. |

#### Tools and results

| Capability | Status | Evidence | Notes |
|---|---|---|---|
| `tools/list`: the tool set | partial | mcp_tools.py:25-518 `_CORE_TOOLS` (7 tools); `TOOLS` appends the dev alias `prep_context` only when `PREP_DEV_MODE` is set (13, 549-551); server.py:3471-3473 returns `{"tools": TOOLS}` and ignores `cursor` | Descriptions total 2,702 chars; the full `tools/list` JSON is about 16 KB. Per tool, description chars and property count: `prep` 389, 7; `prep_search` 330, 11 (required `query`); `prep_impact` 336, 6; `prep_audit` 553, 12; `prep_observe` 320, 11; `prep_concepts` 368, 16; `prep_projects` 406, 0. Titles exist only as `annotations.title`. No `outputSchema`, no `_meta` on any served tool (only the never-served `LEGACY_TOOLS` carry a non-standard `_meta.icons`, mcp_tools.py:612-618), no pagination. The list never varies by project or client. 13 legacy aliases still dispatch but are not listed (mcp_tools.py:562-589). |
| Annotations | partial | mcp_tools.py:93, 178, 226, 310: `prep`, `prep_search`, `prep_impact`, `prep_audit` readOnly, idempotent and openWorld true; 383, 498: `prep_observe` and `prep_concepts` readOnly false, idempotent false; 516: `prep_projects` readOnly true, openWorld false | `prep_audit` writes. Every tool's project resolution can register a project. `prep` drains a shared alert queue, so it is not idempotent. openWorldHint is true on tools that only call the loopback daemon. The hidden `prep_build` alias starts builds and has no annotations (ledger: mcp-output/O3). Detail in 1.4. |
| Schema accuracy against dispatch | partial | mcp_tools.py:224 `prep_impact` has `required: []`; 252 `prep_audit` action enum lacks `roadmap`; dispatch reads undeclared arguments at server.py:4568, 4692-4693, 4752-4759, 4862-4873, 4903 | Confirmed by ledger: mcp-output/O6, which also found the reverse: `prep_concepts` declares `concept_id`, `question_id` and `answer`, and dispatch never forwards them. `max_chars`, `k`, `max_hops`, `limit` and `max_findings` are declared `integer`. The schemas the review session loaded through ToolSearch showed `number` for these, with an added draft-07 `$schema` key and properties in alphabetical order, so a converter between the daemon and the model re-serialises them; a different daemon build is ruled out, and which component converts is open (Q40 in [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md)). |
| `tools/call` content types | partial | server.py:4970-4982 return one text block with `isError: false`. When a handler sets `_to_markdown`, only that text is sent and the rest of the result dict is dropped; otherwise the text is `json.dumps(result, indent=2)` with a `_project` key | No `structuredContent`, `resource_link`, embedded resource or image. Enriched SARIF (server.py:2909-2914, 3023-3028), `scope_warning` (1104-1107) and intent metadata (4703-4708, 4533-4534) never reach the client. |
| Error model | partial | server.py:4984-4989 turn `DaemonUnavailableError`, `DaemonError` and `InvalidParamsError` into `isError: true` text; errors.py:24-62 make every project and index error a `DaemonError`; an unknown tool raises `MethodNotFoundError` (-32601); any other exception becomes JSON-RPC -32603 with message `str(e)` (server.py:5053-5058) | The full mapping is in 1.3. The rate-limit error passes its constructor arguments in the wrong order (ledger: mcp-protocol/P8). |
| Response size control | partial | server.py:85 cap 80,000; 1068-1069 and 1335-1336 reject a larger `max_chars`; `_truncate_section` (1633) cuts the role atlas and architecture sections; archeology_lod.py:28 caps L0 at 3,000; fixed list caps elsewhere: 25 concepts (2379-2380), impact `max_nodes=30` (1912), 50 neighbour edges (1859), 20 refactor files (3062) | Sections are appended after the daemon's budget and there is no final cap (ledger: mcp-output/O1). Realistic sizes are in 1.3. |
| `[project: …]` header and citations | implemented | server.py:4951-4973 prepend `[project: <name>]` or `[project: <first 8 chars of id>…]` to markdown results (a JSON-dump result gets a `_project` key instead), skipped for `prep_projects`; the name comes from `_get_project_name` (692-708), an extra `GET /projects/{id}` | Citations on the MCP search path read `[<section> \| @<path> \| lod=N]` with no line range (ledger: mcp-output/O8). Error responses carry no header. A call without `project_id` resolves the project a second time just to build the header. |
| Timeouts | partial | server.py:395 30 s client timeout; 470-483 count `ReadTimeout` as a stale connection and retry once, so one call can take about 60 s; 2471-2475 and 3147-3151 poll an audit run up to 30 times at 1 s | No per-tool deadline. |
| Cancellation (`notifications/cancelled`) | missing | server.py:5011-5015 ignore every notification; mcp_sse.py:170-178 start fire-and-forget tasks with no request-id map; transport.py:82-109 cannot even read a cancel while a stdio call runs | The comment at server.py:1266-1268 assumes cancellation happens only at session teardown. |
| Progress notifications | missing | no `progressToken` handling anywhere in server.py | `_notification_callback` (server.py:128, wired by transport.py:75-77 and mcp_sse.py:105-108) could carry progress; nothing uses it for that. |

#### Other protocol surface

| Capability | Status | Evidence | Notes |
|---|---|---|---|
| Logging (`logging/setLevel`, `notifications/message`) | missing | no capability (server.py:3444-3448), no route (5017-5039); logs go only to stderr or a rotating file (38-59) | |
| Server-emitted notifications | partial | `notify_resource_changed` (server.py:407-424) sends `notifications/resources/updated`; `_check_atlas_signal` (334-389) fires it from every `prep` call (through `tool_context`, 1346) when the mtime of `atlas_updated.signal` grows | No `*/list_changed` is ever sent, although three are advertised. `resources/updated` is sent although `subscribe` is false and no subscribe handler exists. The signal is looked for in the wrong place: `_get_project_path_sync` (319-332) returns the first initialize root or the process cwd whatever the project, and standalone-mode index directories, where post_flight.py:43 writes the signal, are never checked (ledger: mcp-protocol/new-3). |
| Resources | partial | `resources/list` (server.py:3477-3544): `prep://{pid}/atlas`, `structure`, `modules`, `audit`, `concepts`, `focus`, `health`, plus the collaboration entries `memory/{role}`, `agents/{role}/findings` and `delta` (collaboration_handlers.py:18-53); one template `prep://{pid}/modules/{name}` (3546-3562); `resources/read` (3564-3644) | A failed resolution lists `prep://default/...` URIs (3483-3486). The `{role}` URIs are templates listed as concrete resources. Read errors become "(Resource unavailable: ...)" text. `resources/read` bypasses the Serve-over-MCP gate (3584-3588; ledger: mcp-protocol/P3). The atlas resource is cut to `min(4000, budget // 10)` chars with a 2,000 floor and no truncation marker (3746-3754). No subscribe or unsubscribe. |
| Prompts | partial | `_PROMPTS` server.py:3964-4030: `prep-onboard`, `prep-review`, `prep-plan`, `prep-investigate`, `prep-archeology`, `prep-health`; collaboration_handlers.py:250-305: `prep-handoff`, `prep-scope`, `prep-enrich` | `prep-onboard` (4050-4092) and `prep-health` (4218-4262) return message content as an array that includes embedded resources whose text is empty. The MCP TypeScript SDK rejects that shape (ledger: mcp-output/O7). The other seven send one content object. |
| `completion/complete` | partial | server.py:4268-4327 complete `file_path` (from `GET /projects/{id}/files`), template module names, and concept titles for `query` | Values are `{"value": ...}` dicts where the spec wants strings (4294, 4307, 4322). `hasMore` is `len >= 20` although the query branch caps at 10 (4327). The capability is not advertised. File-path completion always returns nothing: it reads a `files` key (4290-4291) that the endpoint never returns, since it answers `{path, tree}` (api/routers/projects/files.py:300); SUMMARY section 4.4 lists this under L3 (Q106). |
| `ping` | implemented | server.py:5036-5037; mcp_direct.py:523 | Over stdio a ping waits behind any running call. |
| `roots/list` (server to client) | missing | server.py:3396-3427 read `params.roots`, `rootUri`/`rootPath` and `workspaceFolders` from `initialize` (the code comment calls the first "MCP spec"); no outbound request machinery exists; tests/test_mcp_server.py:836-847 pin the non-spec shape; `_uri_to_path` (3459-3469) does no percent-decoding and does not handle Windows drive URIs | Claude Code answers `roots/list` with its launch directory and `--add-dir` directories ([03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md)); SourcePrep never asks (ledger: mcp-protocol/P7, client-contract/new-2). The roots log line is at DEBUG (server.py:3429-3430), so the daemon's INFO logs cannot show whether any client sent roots in `initialize` (ledger: client-contract/B5). The stdio proxy's DEBUG log, which would show it, holds no "Workspace roots from client" line across 668 connections from 2026-08-20 to 2026-11-17 ([03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md) CC-10). |
| `sampling/createMessage`, `elicitation/create` | missing | no occurrence in server.py | Ambiguous and unserved projects raise errors (944-964, 759-777) that tell the agent to go and ask the user (ledger: completeness/N9). |

#### Routing, transports and runtime

| Capability | Status | Evidence | Notes |
|---|---|---|---|
| Project resolution | implemented | server.py:795-964 `_resolve_project_id_unchecked`; the Serve-over-MCP gate `_require_served` (735-777) runs after it | Order, and why it fails for daemon-hosted sessions, in 1.3. |
| stdio transport (server-mode proxy) | partial | transport.py:45-118 read one line in an executor, then await `handle_request` before reading the next | Serial. One malformed JSON line kills the process: the parse-error branch imports `PARSE_ERROR` from errors.py (transport.py:95), which does not define it (the constant lives at server.py:70). A JSON batch raises `AttributeError` at server.py:5007, before the `try` (ledger: mcp-protocol/P1, P2). |
| Direct mode | partial | mcp_direct.py:415-416 list all 7 tools; 418-506 dispatch `prep_status`, `prep_build`, `prep_search`, `prep` (no arguments routes to `tool_hi`, 433-441), `hi_prep`, `prep_concepts` (get and save only) and `prep_projects`; 508-545 handle only `initialize`, `tools/list`, `tools/call` and `ping`; 495-498 always return raw JSON; 638-679 an `asyncio.StreamReader` loop that survives parse errors | `prep_impact`, `prep_audit` and `prep_observe` return "Unknown tool" with `isError`. CLAUDE.md says no-argument `prep` is broken in direct mode; that is out of date. The remaining drift: three of seven listed tools fail, and there are no instructions, resources, prompts or project header. Not re-verified. |
| Daemon-hosted legacy SSE | partial | mcp_sse.py:94-151: `GET /mcp/sse` builds one `MCPServer` per session (`_new_session_server`, 68-80, `use_process_cwd=False`), sends an `endpoint` event naming `/mcp/message?sessionId=<uuid4 hex>`, then messages as `event: message` with no `id:` field; `: keepalive` comment every 60 s (45-57, 113-135, `PREP_SSE_KEEPALIVE_SEC`, 0 disables); POST (154-179) returns 404 for an unknown session, 400 for bad JSON, else 202 and runs the work in `create_task`; Origin checked on GET only (83-98); daemon token middleware active only when `PREP_DAEMON_TOKEN` is set (src/prep/server.py:235-251); CORS regex for localhost and 127.0.0.1 on any port with credentials (217-233); `MCPServer` forwards the token on its loopback calls (server.py:499-503) | No Streamable HTTP, `Mcp-Session-Id`, `Last-Event-ID`, session cap or Host check. Task handles are not kept, and responses to closed sessions go onto dead queues. Calls run concurrently. |
| Standalone `prep mcp --transport http` | partial | transport.py:143-254 `GET /sse` plus `POST /message` on :8401 with the same keepalive pump (196-209); `TrustedOriginMiddleware` (121-140); `MCPServer` built without `use_process_cwd=False` (179-183); docstring (1-2) says "stdio and Streamable HTTP" | Opt-in. Uses its own cwd even for remote clients. The Origin check falls back to a prefix match. |
| Per-call telemetry | implemented | server.py:4369-4428 `_audit_mcp_call` writes an `mcp_tool_call` row with tool, client, query (first of query, task, symbol, file_path, 200 chars), intent, result_chars, empty, error type, elapsed_ms, args_keys, alias and project_id; it runs in `finally` (4990-5000), so failures are recorded; audit_log.py:142-147 open SQLite at `data_dir()/audit_log.db`, which the stdio process opens directly | Not recorded: rate-limited calls (they raise before the `try`, 4447), resources, prompts and completion traffic, client version, protocol version, and any session id (ledger: client-contract/new-3). |
| Ambient context: immune alerts | partial | server.py:1611-1627 drain `alert_queue` into a "## Recent Warnings" section; alert_queue.py:25-68 is a process-global deque, 3 alerts per drain; immune_watcher.py:27 `evaluate_changes` is the only producer (push at :87) | `evaluate_changes` has no non-test caller, so the section never appears. `reset_session` (alert_queue.py:60) has no callers. |
| Ambient context: refresh hints | partial | server.py:4737-4744, 4809-4816, 4882-4889 append "[tip: Call `prep` (no args)...]" to `prep_search`, `prep_impact` and `prep_audit` until `_prep_called` (127) is set, which happens only at 4537; lines "[Subsystem focus ...]", "[retrieval confidence ...]" and "[query terms: ...]" (1134-1198) | The tip keeps appearing after `prep` was called, for three reasons (ledger: mcp-output/O5; see 1.4). Atlas freshness reaches the client only through `resources/updated`, never in-band. |
| Ambient context: dedupe and session memory | partial | `prep_search` accepts `exclude_paths` (mcp_tools.py:118-123) and passes it to `/context` (server.py:1090-1091); `prep` does not accept it; session state is roots, client name and version, `_prep_called`, the notification callback, atlas mtimes, the httpx client and the in-flight map (server.py:118-137) | The server keeps no record of what it already sent. Deduplication depends on the agent passing `exclude_paths`. |
| Concurrency model | partial | one pooled httpx client per `MCPServer`, lock-guarded (390-396); in-flight coalescing of identical `prep` calls (1241-1310); stdio serial, SSE concurrent; synchronous file reads on every `prep` call (1600-1609, archeology_lod.py:57-85); synchronous SQLite queries (1643-1696); in-process stores mixed with HTTP (2296-2298, 2643-2645, 2732-2778); observation_store.py:219-233 lazily open `data_dir` SQLite even from a separate stdio process; rate limit 120 calls per 60 s per `MCPServer` (4329-4346) | Blocking I/O runs on the event loop. Under the daemon that is the same loop that answers the server's own loopback calls. |
| Token estimation | implemented | index.py:1698, 1993, 2074 `total_chars // 4`; passed through in the result dict and never shown (server.py:1708-1710) | Character counts only; all budgets are in characters. |
| Client behaviour evidence | implemented | Claude Code 0.2.9 bundle: archive/open_claude_code/package.json:3; cli.mjs:186213-186218, 186293, 186330-186346, 186358-186395. OCC v2 client: v2/src/mcp/client.mjs:15, 79-81, 179-181, 210-211, 236-251 | The 0.2.9 bundle is real Claude Code but early: it sent clientInfo name "claude" with empty capabilities, named tools `mcp__<server>__<tool>`, turned prompts into slash commands, and dropped `isError` text. OCC's client is its own partial work; its SSE transport cannot talk to SourcePrep. Current-client behaviour: [03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md). |

### 1.3 How the pieces fit

#### From `initialize` to the first result

`initialize` does three things. It collects workspace roots from the non-spec `params.roots`, `rootUri`/`rootPath` and `workspaceFolders` fields. It records the client's name and version and logs them at INFO. It returns the fixed protocol version, the advertised capabilities, `serverInfo` and an instructions string. The client name then drives four separate behaviours through substring matching: the base character budget, the 1.5x first-call boost, the context tier the daemon uses for hub selection and LOD thresholds, and which instructions variant is sent.

The two instructions variants, verbatim from server.py:238-255 (ledger: mcp-output/O2):

- Compact, 269 chars, for names containing "claude" or "gemini": "Prep provides structural codebase intelligence. All tools are read-only and safe to auto-approve. Call `prep` at the start of every task for orientation. Every response starts with `[project: name]`; if that is not your repo, call `prep_projects` and pass `project_id`."
- Verbose, 568 chars, for everyone else: "Prep maps how your codebase is connected -- modules, dependencies, hub files, and architectural patterns. All tools are read-only. Call `prep` at the start of every task for structural overview. Use `prep_search` for code queries with dependency expansion. Use `prep_impact` before changes to see what breaks. Use `prep_audit` for codebase health findings. Every response starts with `[project: name]`; if that is not your repo, call `prep_projects` to list registered projects and pass `project_id`. Categories: code structure, architecture, dependencies, navigation."

The rationale in the docstring is that clients with their own rules file (Claude Code reads CLAUDE.md, Gemini reads GEMINI.md) already carry detailed guidance, so they get the short text. That reasoning predates tool deferral. In current Claude Code, MCP tool schemas are deferred behind ToolSearch, and the instructions string is the only SourcePrep text the model sees before it loads a schema. The compact variant names two of the seven tools and gives no loading hint. Both texts are far below Claude Code's 4,096-char cap ([03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md)).

The budget table (server.py:161-179) and the tier thresholds (context_tier.py:209-213):

| Substring in `clientInfo.name` | Base budget (chars) | Tier |
|---|---|---|
| `gemini`, `claude` | 50,000 | 1 |
| `cursor`, `windsurf`, `cascade` | 30,000 | 2 |
| `copilot`, `qwen` | 24,000 | 2 |
| `cline`, `roo`, `continue` | 20,000 | 2.5 |
| no match (default) | 24,000 | 2 |

A base of 40,000 or more is tier 1 and 22,000 or more is tier 2; below that is tier 2.5. The first `prep` call in a session multiplies the base by 1.5, capped at 80,000, so a "claude" client's first call asks the daemon for 75,000 chars and an unmatched client's for 36,000.

The audit log shows which clients actually call the tools (ledger: client-contract/B1-B4, read-only queries of `~/.local/share/sourceprep/audit_log.db`). The Desktop Code tab sends `local-agent-mode-prep (via mcp-remote X)` with version `1.0.0`, with bridge versions 0.8.6 through 0.16.6; mcp-remote appends the suffix. That this name is the Code tab is corroborated by the review itself, which ran in Code-tab sessions and whose own tool calls are audited under it ([03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md) CC-61, CC-63). It accounts for 685 of the 1,026 `mcp_tool_call` rows that carry a client name, through 2026-11-17, and it matches no key, so it gets the 24,000 default, tier 2 and the verbose instructions. The Claude Code CLI sends exactly `claude-code`: 125 rows between 2026-09-06 and 2026-09-21, matched to 50,000. Other names are `antigravity-client` (107 rows), `rmcp` (66), `Windsurf` (6), the test harness `repro-sse-client` (17) and `unknown` (20); 1,088 older rows predate the client field. A second Desktop identity, `claude-ai (via mcp-remote 0.16.6)` with version `0.1.0`, appears in 12 daemon log lines and makes no tool calls. Despite its name it is not a claude.ai web connector: the Desktop app's log for its one `prep` entry (`~/Library/Logs/Claude/mcp-server-prep.log`) holds 14 `initialize` messages from it beside 27 from `local-agent-mode-prep` (03 CC-63). The code comment at server.py:164-166 says Claude Code sends `claude-code`, which holds for the CLI only.

One observation does not fit neatly. The review sessions ran in the Code tab and received the compact instructions, so the connection that supplied them carried a name containing "claude". The review's own tool calls are settled: they are audited under `local-agent-mode-prep (via mcp-remote 0.16.6)`, 42 rows from 10:02:07 to 10:13:43 local in the immutable snapshot, all 145 in [11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md)'s read of the write-ahead log, and, in a copy read with its write-ahead log while checking this document, all 155 from the review's first call to 14:10 local (all 179 that day). That name is sent the verbose text. The compact text therefore came from another connection. The candidates are the paired `claude-ai (via mcp-remote 0.16.6)` Desktop connection, which appears beside `local-agent-mode-prep` in every launchagent log, and a user-scope stdio `claude-code` connection; which one is not established (03 CC-63; Q25 in [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md)). What Q25 still holds open is which connection supplies the compact instructions, not which surface `local-agent-mode-prep` is.

On each `tools/call`, `handle_tools_call` (server.py:4430) first applies the rate limit, then maps legacy names through `TOOL_ALIASES`, then dispatches by name. A handler resolves the project, applies the Serve-over-MCP gate, calls the daemon through `_request_with_retry`, and builds markdown. The response assembly then adds the project header and wraps the text in one content block, and `_audit_mcp_call` writes the telemetry row whatever happened.

#### Project resolution

Resolution runs fresh on every call, with no caching, so a workspace switch is never routed stale. The order in the code (server.py:795-964) is:

1. An explicit `project_id` argument (817-823).
2. The CLI `--project` pin (817-823).
3. A `.sourceprep/project.json` pointer, looked for in this order: initialize roots, the client's `working_dir` (which must exist as a directory; a relative path resolves against the server process's cwd at 836), the process cwd (only when `use_process_cwd` is true), and `PREP_WORKSPACE` (833-864). The pointer is read only in that exact directory, with no walk up to ancestors (project_registry.py:506).
4. Auto-registration of any `.sourceprep/` folder found in roots, `working_dir` or cwd, through `POST /projects` (880-890).
5. A longest-path match against initialize roots (910-915).
6. A path match against `working_dir`, else cwd: exact, subfolder or parent, with ties treated as ambiguous (917-924, scoring in `_best_project_match` 593-640).
7. `PREP_PROJECT`, by id or name (926-936).
8. The single-project shortcut, when exactly one project is registered (938-942).
9. `PROJECT_SELECTION_AMBIGUOUS`, with the full project list and "ACTION REQUIRED" text (944-964).

Steps 1 to 3 need no daemon call. After step 3 and before step 4, the server fetches `GET /projects` (867) and keeps projects whose `activity_status` is `active` or `inactive` (874-878). "Inactive" means Serve over MCP is off. After resolution, `_require_served` (735-777) lets the call through when the status is `active` or missing, or when the status lookup fails, and blocks every other status. Its docstring says it blocks only `inactive` and `locked`, which are the statuses that occur in practice (`_served_tag`, 711-717). The docstring at 805-815 lists a different order from the code: in the code, pointers found in roots are checked before pointers in `working_dir`.

A daemon-hosted session almost never gets past step 8 on its own (ledger: mcp-protocol/P7):

- It has no roots, because clients do not put roots in `initialize` params and the server never sends `roots/list`.
- Its cwd is deliberately disabled. `mcp_sse.py` builds the server with `use_process_cwd=False` so the daemon's own launch directory is not mistaken for the client's workspace; cwd becomes `/` (server.py:842) and the cwd steps are skipped (619-620).
- `PREP_WORKSPACE` and `PREP_PROJECT` are read from the daemon's environment, so they are global and usually unset.
- The single-project shortcut counts inactive projects. One served project plus one switched-off project is therefore "ambiguous". Locked projects are excluded from the count.

The call resolves only when it passes `project_id`, or passes an absolute `working_dir`. Only `prep` and `prep_search` accept `working_dir` (mcp_tools.py:62, 165); `prep_impact`, `prep_audit`, `prep_observe` and `prep_concepts` do not. A relative `working_dir`, which is what the schema's own example shows (mcp_tools.py:62-69), resolves against the daemon's cwd and can route to whatever project the daemon was launched in (ledger: mcp-protocol/new-2). The ambiguity error is actionable: it lists ids and tells the agent to retry with `project_id`. The review session that verified this hit `PROJECT_SELECTION_AMBIGUOUS` on its first `prep_search` from inside a registered worktree, and the error text listed the ids and paths of 15 switched-off projects (ledger: completeness/N1).

Git worktrees nested under the project directory map to the parent project through `_best_project_match`, which scores a path that starts with `<project path>/` at 1000 plus the length of the project path (server.py:625-626). That works only when the server sees the worktree path: the process cwd in stdio mode, an agent-supplied `working_dir`, or initialize roots. A worktree created outside the project directory never maps. When it does map, answers come from the parent checkout's index, not the worktree's branch (ledger: distribution/D4).

#### What a result looks like

A `prep_search` result on the default path (EXPLAIN, EXAMPLE and COMPARE intents with a trace index) is emitted in this order (ledger: mcp-output/O4):

1. `[project: <name>]`.
2. The MCP layer's `[Related concepts:]` block with at most two bullets, from `/concepts/search`, which returns any non-archived concept, seeds and triage items included.
3. `[Subsystem focus: <top-level dir>/ -- n/m results in this area]`, only when at least 60% of hits and at least two share a first path segment. In this repo that segment is usually just `src/`.
4. `[query terms: t✓ … | t✗ …]`.
5. `[retrieval confidence: high|medium|low | top score: X | N chunks]`.
6. The daemon's `[active concepts]` block: up to five active concepts, at most 200 chars each and about 1,200 chars in total. It is added by `_inject_concepts` in `src/prep/api/routers/projects/search.py`, and can repeat a concept already shown in item 2.
7. The first citation, `[<section> | @<path> | lod=N]`.

Before the first citation there are about 150-250 chars when no concept matches and about 2,000 at worst. A `[session-memory]` block of up to about 525 chars goes at the end, followed by the `[tip: ...]` footer when it applies.

`prep` returns the daemon's ambient context and then appends, outside the daemon's budget: a role atlas of up to `max(4000, budget / 10)` chars (5,000 for a "claude" client) when a role is passed or inferred, an architecture section of up to 1,500, a concepts line of about 150-350, an L2 section when `working_dir` is set (up to five untruncated observations and five concepts at 120 chars), archeology L0 of up to 3,000, and up to three alerts (server.py:1474-1629). The theoretical ceiling for a first call from a "claude" client is about 85,000 chars without `working_dir` and 95,000 with it. In practice the daemon never fills its budget: tier 1 allows ten single-chunk hubs, hubs take at most 55% and neighbours 25% of what remains, and only the top five hubs bring neighbours. Telemetry from 459 `prep` calls shows a maximum of 12,654 chars, and for the 37 calls from "claude"-named clients a median of 3,690 (ledger: mcp-output/O1). `prep_search` defaults to a fixed `max_chars` of 12,000 (15,000 for DISCOVER) whatever the client budget. Its realistic maximum is about 14,700 chars, about 26,000 with the L2 section and 17,700 for DISCOVER; telemetry's maximum is 7,522. Claude Code saves a text result over 50,000 chars from a tool that declares no `maxResultSizeChars` to a file instead of placing it in the conversation, whatever its token count; SourcePrep reaches that only if an agent passes an explicit `max_chars` of roughly 47,000 or more. No tool sets `_meta["anthropic/maxResultSizeChars"]` or `_meta["anthropic/alwaysLoad"]`.

Two properties of the text matter for safety and for editing. First, the prompt-injection data fence is missing on the main path. `CodeIndex.get_context` wraps retrieved chunks in "TREAT IT STRICTLY AS DATA" comment markers and runs `sanitize_output`, which escapes fences and strips invisible Unicode, but only when `/context` is called with `structured=False`. `prep_search` always sends `structured=True`, and both structured branches rebuild the context in `_apply_lod_compression` (search.py:452-456, 1492-1500, 1556-1560) with neither the fence nor the sanitizer (ledger: mcp-output/new-3, daemon-security/S5). `get_context_structured` does insert the fence markers (index.py:1687-1691) but never sanitizes, and the structured branches discard that string and rebuild from chunks. Second, citations name a path but no line range. Chunk documents do store `span {start_line, end_line}` (index.py:656), but the span is dropped in `get_context_structured` (index.py:1666-1685) and again in search.py's `raw_chunks` (1544-1551). For code files the LOD path replaces the chunk with a file-level extraction (search.py:409-412), so a chunk span would not describe the emitted text anyway; exact ranges exist only for doc-role chunks kept verbatim (ledger: mcp-output/O8).

#### Errors

| Condition | Raised as | Code | What the client receives |
|---|---|---|---|
| Daemon not running | `DaemonUnavailableError` | -32000 | `isError: true` text |
| Generic daemon failure | `DaemonError` | -32001 | `isError: true` text |
| Index not built | `IndexNotReadyError` | -32002 | `isError: true` text |
| Build already running | `BuildInProgressError` | -32003 | `isError: true` text |
| Unknown project | `ProjectNotFoundError` | -32004 | `isError: true` text |
| Ambiguous project | `ProjectSelectionAmbiguousError` | -32005 | `isError: true` text with the project list |
| Serve over MCP off | `ProjectNotServedError` | -32006 | `isError: true` text naming the dashboard toggle |
| Bad arguments inside a tool call | `InvalidParamsError` | -32602 | `isError: true` text |
| Unknown tool or method | `MethodNotFoundError` | -32601 | JSON-RPC error; the message is prefixed twice, "Method not found: Unknown tool: x" (ledger: mcp-protocol/new-4) |
| Rate limit (120 calls per 60 s) | `MCPError(-32000, msg)`, arguments reversed against the `(message, code)` signature at errors.py:8 | the message string | JSON-RPC error whose `code` is the string "Rate limit exceeded: 120 calls per 60s" and whose message is "-32000" |
| Raw httpx error after the one retry, or any other exception | escapes to `handle_request` | -32603 | JSON-RPC error with `str(e)`, which can be empty |

The empty-message case is real. After two 30 s read timeouts, httpx re-raises a `ReadTimeout` whose text is empty, because anyio raises a bare `TimeoutError` and httpcore and httpx carry its empty string through. The client then gets -32603 with message "" (ledger: mcp-protocol/P8). Review sessions' `prep_search` calls came back as exactly "Error:" with nothing after it, or as "Connection closed" or "Request timed out". The audit log holds 16 failed context-mode `prep_search` calls in the review window, 15 `ReadTimeout` and one `ReadError`, after 35 to 91 s; ten took 60 to 81 s, which fits this path, and six do not and were not traced ([11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md), "Errors and timeouts"). Nobody checked which call produced the bare "Error:" or how the client displays a JSON-RPC error (Q39); why the searches are slow at all is Q119. server.py:77-81 also define a dead second table of codes (`DAEMON_UNAVAILABLE` -32000, `INDEX_NOT_READY` -32001, `BUILD_IN_PROGRESS` -32002, `PROJECT_NOT_FOUND` -32003, `PROJECT_SELECTION_AMBIGUOUS` -32004) that disagrees with errors.py.

The recovery texts are specific and say what to do next (PROJECT_NOT_SERVED at server.py:770-777, AMBIGUOUS at 950-964), but they travel as `isError` content. Claude Code 0.2.9 discarded that content and reported only a generic error (cli.mjs:186330-186333), and OCC's client ignores `isError` today (client.mjs:179-181). Current Claude Code passes it on: Claude receives the text of an `isError: true` result as the tool's error message, and error text over about 11,000 chars keeps only its first and last 5,000 (`mcp.md`, "MCP output limits and warnings"; Q1). The docs do not say how a JSON-RPC `error` response, the path of the last three rows of the table, reaches the model.

### 1.4 Weaknesses

The first 24 rows are the MCP reader's findings in its own order. The last six were raised by verifiers or carried by SUMMARY and belong to this surface.

| Weakness | Severity | Maps to |
|---|---|---|
| Pinned to protocol 2024-11-05 with no negotiation | high; ledger low | L1; 5.6.29 |
| Daemon-hosted sessions cannot detect the workspace | high; ledger medium | M2, #7, 5.1a |
| Structured results thrown away; SARIF never reaches the client | high; not re-verified | not in SUMMARY as a defect; 5.6.30 |
| stdio is serial and dies on bad input | high; ledger medium | M4, M5, #10, 5.1i |
| `resources/read` bypasses the Serve-over-MCP gate | high; ledger medium | M3, #10 |
| Advertised capabilities are not honoured | medium; ledger low | L2, L3; 5.6.29 |
| Annotations and instructions misstate side effects | medium; ledger medium | M6, #8 |
| Writes can be duplicated by the stale-connection retry | medium; ledger low | L7 |
| Inconsistent error model | medium; ledger low | L4-L6; 5.1h |
| Two prompts have an invalid shape | medium; ledger medium | M8, #11, 5.1g |
| No final cap on response size | medium; ledger low | L24 (SUMMARY section 10, proposed); section 3, 5.1f |
| Extra daemon round-trips on every call | medium; not re-verified | not in SUMMARY |
| Immune-system alerts never fire | medium; not re-verified | not in SUMMARY as a defect; section 6; 5.6.32 |
| Atlas signal and `resources/updated` check the wrong directory | medium; ledger low | L23 (SUMMARY section 10, proposed) |
| Legacy SSE only, with weak session hygiene | medium; Origin part ledger low | 5.1d; L8 |
| Blocking I/O on the event loop | medium; not re-verified | not in SUMMARY |
| Direct mode drift | medium; not re-verified | not in SUMMARY |
| Client detection by substring misses the dominant client | low; ledger medium | M1, #6 |
| Dead code and a parameter that does nothing | low; ledger low | L14; section 6 |
| Schemas do not match dispatch | low; ledger low | L11-L13 |
| Resource listing shape | low; not re-verified | not in SUMMARY |
| Unencoded query strings and URI parsing gaps | low; not re-verified | not in SUMMARY |
| Generated Claude Code config targets a file Claude Code does not read | low; ledger high | H2, #5 |
| `serverInfo` name and version inconsistent | low; not re-verified | not in SUMMARY; 5.6.29 |
| `prep_concepts` approve, archive and answer never succeed | ledger medium | M7, #11 |
| Main search path drops the data fence and sanitizer | ledger low (mcp-output) and medium (daemon-security) | M25 |
| No index-freshness signal in tool responses | ledger low | M23, #14 |
| Front-matter duplication and the tip-footer race | ledger low | L9, L10 |
| Citations carry no line range | ledger low | L15; 5.1f |
| The MCP endpoints share the daemon's missing Host check | ledger critical | C3, #3 |

#### Pinned to protocol 2024-11-05 with no negotiation

Severity high in the reader's rating, low in the ledger's (mcp-protocol/P5). Maps to L1 and opportunity 5.6.29.

`handle_initialize` returns the constant `MCP_PROTOCOL_VERSION` without reading the client's `protocolVersion` and without storing its `capabilities` (server.py:3433-3452). The header comment above the constant says the code follows spec 2025-11-25 (server.py:63), which is wrong. Because no negotiated version and no client capabilities exist on the session, nothing introduced after 2024-11-05 can be switched on safely: a top-level tool `title`, `structuredContent` with `outputSchema`, `resource_link`, elicitation, Streamable HTTP, and `completions` as an advertised capability. The same gap means the server cannot tell whether a client declared `roots` or `elicitation`, which opportunities 5.1a and 5.1b need. Claude Code connects and calls tools today, so the pin degrades the server rather than breaking it. How a client that asked for a newer version reacts to the older answer was not tested. Evidence: server.py:63, 66, 3442-3443; mcp_direct.py:30; tests/test_mcp_server.py:96-115.

#### Daemon-hosted sessions cannot detect the workspace

Severity high in the reader's rating, medium in the ledger's (mcp-protocol/P7, which calls it a degraded feature because the error tells the agent how to recover). Maps to M2, fix-first #7, opportunity 5.1a.

The mechanism is in 1.3: no roots, cwd disabled on purpose, global env vars, and a single-project shortcut that counts switched-off projects. On top of that, a relative `working_dir` resolves against the daemon's cwd (ledger: mcp-protocol/new-2), the pointer lookup never walks up to an ancestor directory (project_registry.py:506), and four of the six project-scoped tools do not accept `working_dir` at all. For a Claude Code user on the Desktop Code tab with two or more registered projects, any call without `project_id` or an absolute `working_dir` fails first. The agent then has to call `prep_projects` or parse the error and retry, which costs a round trip and can pick the wrong project. Claude Code answers `roots/list` with its launch directory and `--add-dir` directories and sends `notifications/roots/list_changed` when they change (ledger: client-contract/A12), so asking would resolve compliant clients directly. On the Desktop path the Code-tab identity declares `roots` in every `initialize` that mcp-remote forwards and sends `notifications/roots/list_changed` through the bridge, which SourcePrep ignores; by reading, the bridge passes server requests on to the host, and one `roots/list` round trip from the daemon is the remaining test (Q24). Evidence: server.py:3396-3427, 5005-5015, 842, 852, 875-878, 938-942, 834-840; mcp_sse.py:68-80; project_registry.py:506; mcp_tools.py:62-69, 165; tests/test_mcp_server.py:836-847.

#### Structured results thrown away; SARIF never reaches the client

Severity high in the reader's rating; not re-verified as a separate claim. Not in SUMMARY as a defect; 09 carries it as opportunity 5.6.30. SUMMARY section 3 records that Claude Code's handling of `structuredContent`, `outputSchema` and `resource_link` is undocumented (ledger: client-contract/A13) and advises keeping text results complete.

When a handler sets `_to_markdown`, `handle_tools_call` pops it, sends only that text, and drops the rest of the result dict (server.py:4970-4982). Three things are lost. `prep_audit`'s description promises "SARIF-in/SARIF-out enrichment" (mcp_tools.py:255-261, 300-304); `tool_audit_enrich` builds the enriched SARIF into `result["sarif"]` (server.py:2909-2914, 3023-3028), and the client receives only a markdown summary. `scope_warning` is copied into the dict when the daemon falls back from an unknown scope (server.py:1104-1107) and is never rendered, so an agent that passes a bad scope silently gets answers from the whole repository. Intent metadata (`_intent` at 4703-4708, `r4_meta` at 4533-4534) is used only for telemetry. For Claude Code users the practical damage is the silent scope fallback and a tool description that promises an output the tool never returns.

#### stdio is serial and dies on bad input

Severity high in the reader's rating, medium in the ledger's (mcp-protocol/P1 and P2). Maps to M4 and M5, fix-first #10 (the crash), opportunity 5.1i (concurrency).

`run_stdio` awaits each `handle_request` before reading the next line (transport.py:82-109). Parallel tool calls queue up, a `ping` or `notifications/cancelled` cannot be read while a call runs, and a 30 s audit poll blocks the whole session. The in-flight coalescing in `tool_context` (server.py:1241-1310) cannot help over stdio. The crash path is separate. The `JSONDecodeError` branch imports `PARSE_ERROR` from `.errors` (transport.py:95), but errors.py does not define it; it lives at server.py:70. The resulting `ImportError` reaches the outer `except Exception` (transport.py:113-115), the loop exits, and `finally` closes the server, so the stdio process ends (mcp_server.py:75-84). A JSON array, or any non-object JSON value, raises `AttributeError` at server.py:5007, before the `try` at 5017, and takes the same exit. On the daemon SSE path the same `AttributeError` is only logged inside `process()` (mcp_sse.py:170-176): the session survives but the request is never answered. Well-behaved clients do not send malformed lines or batches, and 2024-11-05 has no batching, so this takes a buggy or hostile client; when it happens, every tool disappears until the client restarts the server. The bug dates from commit 901ba225e5 (2026-03-10). The SSE and standalone HTTP paths do run calls concurrently (mcp_sse.py:178, transport.py:244), but no transport supports cancellation.

#### `resources/read` bypasses the Serve-over-MCP gate

Severity high in the reader's rating, medium in the ledger's (mcp-protocol/P3, completeness/N1). Maps to M3, fix-first #10.

`handle_resources_read` resolves the project with `_resolve_project_id(override=<id from the URI>)` inside `try/except Exception`, and on any exception carries on with the URI's id (server.py:3584-3588). `ProjectNotServedError` is a `DaemonError` and so an `Exception` (errors.py:54), so the gate's refusal is swallowed. The resource generators then call daemon GET endpoints directly with no gate (server.py:3596-3632, 3640-3672), and the daemon does not re-check, because Serve over MCP is "exposure only" (project_helpers.py:262-268). The ids needed to build a URI are easy to get: `prep_projects` lists switched-off projects with their ids and paths (server.py:1205-1239), and so does the AMBIGUOUS error. Any session can therefore read the atlas, structure, modules, concepts, audit, health, focus and collaboration data of a project the user chose not to serve, through `prep://<id>/atlas` with an @-mention or Claude Code's ReadMcpResource tool. `resources/list` and `resources/templates/list` use the same fallback pattern (3483-3486, 3548-3551), though there a failed resolution produces `prep://default/...`, which then fails to read. This is a local exposure-policy bypass, not a network exposure.

#### Advertised capabilities are not honoured

Severity medium in the reader's rating, low in the ledger's (mcp-protocol/P5). Maps to L2 and L3, and opportunity 5.6.29.

`initialize` declares `listChanged: true` for tools, resources and prompts (server.py:3444-3448), and no `*/list_changed` notification exists anywhere in `src/prep`. It declares `subscribe: false`, has no `resources/subscribe` handler, and still pushes `notifications/resources/updated` from `notify_resource_changed` (407-424) whenever the atlas signal moves. It serves `completion/complete` without advertising `completions`, and returns `{"value": f}` objects where the spec requires an array of strings (4294, 4307, 4322). File-path completion also always returns nothing, because it reads a `files` key that `GET /projects/{id}/files` never returns (server.py:4290-4291; api/routers/projects/files.py:300); SUMMARY section 4.4 lists this under L3 (Q106). Claude Code honours `list_changed` for tools, prompts and resources in interactive sessions (ledger: client-contract/A17), so the promise is one a real client would act on if SourcePrep ever needed it, for example when served projects or `PREP_DEV_MODE` change the tool set.

#### Annotations and instructions misstate side effects

Severity medium (ledger: mcp-output/O3). Maps to M6, fix-first #8.

Six separate inaccuracies (ledger: mcp-output/O3):

1. `prep_audit` is readOnly, idempotent and openWorld true (mcp_tools.py:310), but `action="antibodies"` auto-seeds and saves antibodies when the store is empty (server.py:2763-2778), the undeclared `antibody_id` and `status` arguments call `ab_store.update_status` (2741-2761), and `action="verify"` POSTs `/projects/{id}/audit`, which starts an audit run, then polls for up to 30 s (3135-3147).
2. Every tool's project resolution can `POST /projects` to auto-register a project (642-690, called at 880-890). This happens only when a root, `working_dir` or cwd holds a `.sourceprep/` directory with no `project.json` pointer and the project is not registered, so it is a narrow edge case.
3. `prep` is not idempotent: each call drains the process-global `alert_queue` (1611-1627), which every SSE session in the daemon shares.
4. `openWorldHint` is true on every tool except `prep_projects`, although all of them only call the loopback daemon.
5. `prep_observe` and `prep_concepts` are readOnly false (mcp_tools.py:383, 498), while the instructions (server.py:240, 247) and the rules generator (rules_generator.py:718, 888) say every tool is read-only and safe to auto-approve. `prep_concepts action="archive"` is not marked destructive.
6. The hidden `prep_build` alias starts a build through `POST /projects/{id}/build` (server.py:1014-1034, 4942-4946) and, being unlisted, carries no annotations. Claude Code calls only listed tools, so it cannot reach this alias.

The effect in Claude Code is concrete. Claude Code runs `readOnlyHint` tools in parallel with other read-only calls (ledger: client-contract/A10), and the generated rules text tells users to allow `mcp__prep` wholesale, which also auto-approves the tools that write, `prep_audit` included. The mcp-output verifier also noted that read-only, idempotent calls are retried once on a dropped connection, so `prep_audit action=verify` could start a duplicate audit run (ledger: mcp-output/O3); the client-contract verifier did not find that rule in the pages it read (A10). The rule is documented. `mcp.md`, in its section "Mark tools that are safe to call twice", says Claude Code can repeat a call that was pending when a connection closed, once, on a new connection, for a tool whose `tools/list` annotations set `idempotentHint` or `readOnlyHint` to true, and only for HTTP servers and claude.ai connectors; a call it does not repeat can fail with "connection closed before the tool call was answered" (Q3). Today the retry does not reach SourcePrep: the CLI connects through the stdio wrapper, and mcp-remote is a stdio server to the Desktop host. It will apply once SourcePrep serves Streamable HTTP (5.1d), and then a dropped connection during `action=verify` could start a second audit run. SourcePrep's own retry of a POST after a `ReadTimeout` is a second path to the same duplicate today (L7, below). M6's rule stands either way: never mark a writing tool read-only or idempotent.

#### Writes can be duplicated by the stale-connection retry

Severity medium in the reader's rating, low in the ledger's (mcp-protocol/P6). Maps to L7.

`_is_stale_connection_error` (server.py:470-483) returns true for every `httpx.TransportError` except `ConnectError`: `ReadTimeout`, `WriteTimeout`, `PoolTimeout`, `ReadError` and `RemoteProtocolError`. The docstring names `ReadTimeout` explicitly. `_request_with_retry` (485-531) retries once on that condition for every method, POST and PATCH included. After a `ReadTimeout` on a POST the daemon may already have committed the write, so the retry can duplicate an observation save (2032), a concept save (2289), a concept question answer (2217), an audit trigger (2466, 3137) or a project auto-registration (673). A slow read such as `/context` also takes 60 s to fail, because the retry repeats the full 30 s wait. The mechanism exists for a good reason: after a daemon restart, the pooled connection is dead and one retry recovers (CLAUDE.md, "Daemon Keep-Alive").

#### Inconsistent error model

Severity medium in the reader's rating, low in the ledger's (mcp-protocol/P8, mcp-protocol/new-4). Maps to L4, L5 and L6, and opportunity 5.1h.

The mapping table in 1.3 shows the problems. Recoverable routing conditions travel as `isError` text, which some clients discard. Raw httpx errors after the single retry and unexpected exceptions become JSON-RPC -32603, sometimes with an empty message. The rate-limit error's reversed arguments put a string in `code`. Two code tables conflict (server.py:77-81 against errors.py:24-62). `MethodNotFoundError` messages are prefixed twice. The rate-limit check also runs before the `try` in `handle_tools_call` (server.py:4447), so rate-limited calls leave no telemetry row. Evidence: server.py:4341-4344, 4447, 4984-4989, 5039, 5047-5058; errors.py:8, 14-16.

#### Two prompts have an invalid shape

Severity medium (ledger: mcp-output/O7). Maps to M8, fix-first #11, opportunity 5.1g.

`prep-onboard` and `prep-health` return `messages[0].content` as a list: one text block and two embedded `resource` blocks (`prep://<pid>/atlas` and `/modules`, or `/audit` and `/health`) whose `text` is the empty string (server.py:4060, 4078, 4086 and 4230, 4247, 4255). If resolution fails the id becomes `default`. The MCP TypeScript SDK (1.32.1) defines `PromptMessage.content` as a single content block and validates `getPrompt` replies against `GetPromptResultSchema`, so a TypeScript-SDK client such as Claude Code would reject both prompts (read from the SDK source; not run against the client). The real Claude Code 0.2.9 bundle already read `content` as a single object and handled only text and image (cli.mjs:186381-186395). A lenient client would still receive empty attachments under prompt text that says the atlas is attached. Claude Code exposes MCP prompts as `/mcp__prep__<name>` slash commands and splits arguments on spaces, so the multi-word `change` argument of `prep-plan` and `query` of `prep-investigate` are probably cut to their first word. The other seven prompts use a single content object.

#### No final cap on response size

Severity medium in the reader's rating, low in the ledger's (mcp-output/O1). SUMMARY section 3 ("Large results") and opportunity 5.1f carry the fix, a final cap of about 48,000 chars; 08 proposes the defect as L24, which SUMMARY section 10 lists as proposed.

`prep` appends role atlas, architecture, concepts, L2, archeology L0 and alerts after the daemon has already filled its `max_chars` budget (server.py:1474-1629), and `prep_search` adds concept hints, coverage and confidence lines and archeology claims (1136-1198, 4710-4736). No handler-level truncation runs on the final text, and nothing tells the client that a section was cut except per-section markers from `_truncate_section` (1633-1641). The MCP-side concept hint repeats the daemon's own `[active concepts]` block. The numbers in 1.3 show that real output stays far below Claude Code's 50,000-char save-to-file threshold, which is why the ledger rates this low; the cap is a guard, not a fix for an observed failure. The LOD compression path is used only for DISCOVER (server.py:4679) or the undeclared `compression` argument, and output can exceed the requested `max_chars` by several KB.

#### Extra daemon round-trips on every call

Severity medium; not re-verified. Not in SUMMARY.

Each tool call resolves the project (one `GET /projects`) and then runs `_require_served`, another `GET /projects/{id}` (server.py:749). A call made without `project_id` resolves again just to build the header (4954-4960) and then calls `_get_project_name` (692-708), one more GET. `resources/list` and `resources/templates/list` resolve too. Under the daemon every one of these is a loopback HTTP call into the same process, so the cost is latency plus load on the daemon's event loop.

#### Immune-system alerts never fire

Severity medium; not re-verified as a separate claim (ledger: mcp-output/O3 confirms the drain is shared). Not in SUMMARY as a defect; SUMMARY section 6 lists the `alert_queue` producer among features that are tested but never wired in, and 09 carries the fix as opportunity 5.6.32.

`prep` drains `alert_queue` into a "## Recent Warnings" section (server.py:1611-1627), and CLAUDE.md tells agents that `prep()` surfaces immune-system alerts. The only producer is `immune_watcher.evaluate_changes` (immune_watcher.py:27, push at :87), and nothing outside tests calls it, so the section never appears. Two design problems would remain if it were wired. In stdio mode the queue lives in the MCP process, not the daemon that would produce the alerts. Under the daemon, the queue is process-global, so the first session to call `prep` takes every session's alerts. `reset_session` (alert_queue.py:60), meant to reset the per-session dedupe set, has no callers.

#### Atlas signal and `resources/updated` check the wrong directory

Severity medium in the reader's rating, low in the ledger's (mcp-protocol/new-3). 08 proposes it as L23, which SUMMARY section 10 lists as proposed.

`_get_project_path_sync` returns `initialize_roots[0]` or `Path.cwd()` whatever `project_id` it is given, and ignores `use_process_cwd` (server.py:319-332). `_check_atlas_signal` (334-389) uses it to find `.sourceprep/atlas_updated.signal`. Under the daemon it therefore looks in the daemon's launch directory. In stdio mode with an explicit `project_id` it looks in the client's cwd, which may be a different project. Standalone-mode index directories, where post_flight.py:43 actually writes the signal, are never checked (server.py:355-361 look only under `<project>/.sourceprep/` or the path itself). The notification can be missed or sent for the wrong project. It does not reach the model in any case: Claude Code does not surface `resources/updated` to Claude (ledger: completeness/N12).

#### Legacy SSE only, with weak session hygiene

Severity medium in the reader's rating; the Origin details are low in the ledger's (mcp-protocol/P4). Maps to opportunity 5.1d and L8. The missing Host check belongs to C3 and is listed separately below.

The daemon serves the 2024-11-05 HTTP+SSE transport only: no single `/mcp` endpoint, no `Mcp-Session-Id`, no event ids or `Last-Event-ID` resumption (mcp_sse.py:94-179). Sessions are unbounded. The task created for each POST is not referenced afterwards, so it can in principle be garbage-collected, and responses for closed sessions are queued where nobody reads them. Origin is checked only on GET; `POST /mcp/message` has no check. The standalone transport's `TrustedOriginMiddleware` accepts any origin that starts with `http://localhost` or `http://127.0.0.1` (transport.py:136), so `http://localhost.evil.com` passes; it also ignores `use_process_cwd`, and its docstring calls the transport "Streamable HTTP" (transport.py:1-2). The ledger rates the Origin gaps low because the standalone transport is opt-in, sends no CORS headers, and a POST needs a session id that only the GET stream reveals. Claude Code treats SSE as deprecated and tries HTTP first (ledger: client-contract/A16), so a CLI user cannot add SourcePrep with `claude mcp add --transport http` against the daemon; the documented route is stdio or the mcp-remote bridge.

#### Blocking I/O on the event loop

Severity medium; not re-verified. Not in SUMMARY.

Every `prep` call reads and parses the archeology blueprints JSONL and `trace_manifest.json` synchronously (server.py:1599-1609, archeology_lod.py:57-85), and the L2 observation and concept SQLite queries are synchronous (server.py:1643-1696). The handlers are `async`, but this I/O runs on the event loop. Under the daemon that loop also serves the loopback HTTP calls the MCP handlers themselves make, so a slow disk read stalls both. It cannot deadlock by waiting on the same loop, because those calls go through `httpx.AsyncClient` (server.py:390-396) and yield it (Q38); the stall remains, and was not measured.

#### Direct mode drift

Severity medium; not re-verified. Not in SUMMARY.

Direct mode lists the full seven-tool `TOOLS` (mcp_direct.py:415-416) but dispatches only `prep`, `prep_search`, `prep_concepts` (get and save) and `prep_projects`, plus the legacy names `prep_status`, `prep_build` and `hi_prep` (418-506). `prep_impact`, `prep_audit` and `prep_observe` return "Unknown tool". It sends no instructions, resources or prompts, returns raw JSON with no project header (495-498), and reports `serverInfo` `prep-direct` 0.1.0. CLAUDE.md's description is half stale: no-argument `prep` now routes to `tool_hi` (433-441) and works. An agent configured for direct mode, as this repo's own `.cursor/mcp.json` is, sees three tools that always fail.

#### Client detection by substring misses the dominant client

Severity low in the reader's rating, medium in the ledger's (client-contract/new-1, mcp-output/new-2). Maps to M1, fix-first #6.

Budgets, tier and instructions all come from a substring test on `clientInfo.name` (server.py:181-191, 232-237). The reader's concern was false positives: `open-claude-code`, `claude-ai` or any wrapper containing "claude" gets the 50K tier and the compact instructions, and nothing distinguishes Opus from Sonnet. The verifiers found a larger false negative. The Desktop Code tab, which made 685 of 1,026 named tool calls, identifies as `local-agent-mode-prep (via mcp-remote X)`, matches nothing, and gets 24,000 chars (36,000 on the first call), tier 2 hub and LOD parameters, and is sent the verbose instructions. That the name is the Code tab is corroborated by the review's own Code-tab calls, which are audited under it (03 CC-61, CC-63). The review's Code-tab sessions nonetheless displayed the compact text, and which connection supplied it is open (Q25 in [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md)). The client version is stored and unused, and the audit row does not record it (server.py:4408), so versions for historical audited calls cannot be recovered from the audit or the daemon logs. For stdio sessions that run this repo's wrapper, the proxy's own DEBUG log (`.sourceprep/logs/mcp-stdio.log` plus three rotations, written through `prep-mcp-wrapper.sh --log-file`) does keep them: `claude-code` 2.1.221 to 2.1.325, `rmcp` 3.0.0 to 3.2.0, and `codex-mcp-client` 0.150.0-alpha.8 ([03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md) CC-62).

#### Dead code and a parameter that does nothing

Severity low (ledger: mcp-output/new-4). Maps to L14 (`synthesize`); SUMMARY section 6 names `tool_status` and `tool_hi` in server mode.

Never dispatched in server mode: `tool_audit` (server.py:2449-2552, the only consumer of `synthesize`), `tool_status` (970), `tool_trace_coverage` (1863), `tool_hi` (3377-3384; `hi_prep` is aliased to `prep`, mcp_tools.py:568), `_project_has_rules_file` (257), `_extract_atlas_hash` (310) and `_resource_files` (3762). `prep_audit` still advertises `synthesize` for LLM reports (mcp_tools.py:272-276), and when a report is missing, `tool_audit_report` tells agents to run `prep_audit action='scan' synthesize=true` (server.py:3214), which cannot produce one. The `auto_detect` attribute (118) is never read. `tool_status` and `tool_hi` compute `stale` and `built_at`, which is why freshness data exists but never reaches a tool response (ledger: indexing/new-2).

#### Schemas do not match dispatch

Severity low (ledger: mcp-output/O6). Maps to L11, L12 and L13.

`prep_impact` declares `required: []` (mcp_tools.py:224) while its description says it needs `file_path` or `symbol` and dispatch raises `InvalidParamsError` without one (server.py:4747-4748); there is no `anyOf`. `prep_audit`'s action enum (mcp_tools.py:252) lacks `roadmap`, which dispatch handles (server.py:4862-4866) with an undeclared `tier`. Other undeclared arguments read by dispatch: `antibody_id` and `status` on `prep_audit` (4869-4873); `limit`, `trace_expand` and `compression` on `prep_search` (4568, 4692-4693); `node_id`, `edge_kinds` and `max_nodes` on `prep_impact` (4752-4759); `created_by` on `prep_observe` (4903). An agent that reads the schema cannot discover these, and one that guesses `prep_impact` with no arguments gets an error the schema did not predict.

#### Resource listing shape

Severity low; not re-verified. Not in SUMMARY.

The collaboration resources `prep://{pid}/memory/{role}` and `agents/{role}/findings` are URI templates but are listed as concrete resources (collaboration_handlers.py:18-53) instead of under `resources/templates/list`. A failed resolution in `resources/list` produces `prep://default/...` URIs (server.py:3483-3486). Resource text is cut without a marker (3754).

#### Unencoded query strings and URI parsing gaps

Severity low; not re-verified. Not in SUMMARY.

The observation query, `file_path` and `as_of` are joined into the query string without encoding (server.py:2081-2091), as is the atlas `role` (1483). A query containing `&` or `#` would be cut or misparsed by the daemon. `_uri_to_path` (3459-3469) strips the `file://` prefix but does no percent-decoding, so a root URI with an encoded space would not match a project path, and it does not handle Windows drive URIs.

#### Generated Claude Code config targets a file Claude Code does not read

Severity low in the MCP reader's rating, high in the ledger's (distribution/D1). Maps to H2, fix-first #5. Covered in 2.4, where the distribution reader found it too.

#### `serverInfo` name and version inconsistent

Severity low; not re-verified. Not in SUMMARY; opportunity 5.6.29 reads the version from package metadata and adds a `title`.

Server mode reports `prep` 2.0.0, direct mode `prep-direct` 0.1.0, and the package is 0.1.0 (server.py:3449-3452, mcp_direct.py:409-412, pyproject.toml:7). Neither sends a `title`. A user or a support log cannot tell from `serverInfo` which build answered.

#### `prep_concepts` approve, archive and answer never succeed

Severity medium (ledger: mcp-output/new-1). Maps to M7, fix-first #11.

The schema advertises `action` values `approve`, `archive` and `answer` (mcp_tools.py:406) with `concept_id`, `question_id` and `answer` (475-493). `tool_concepts` requires those arguments (server.py:2211-2216, 2232-2236, 2249-2253), but the dispatch branch never forwards them (4919-4933). Every approve or archive call fails with "'concept_id' is required", and every answer call with "Both 'question_id' and 'answer' are required". An agent following the tool description cannot complete the concept review workflow over MCP.

#### Main search path drops the data fence and sanitizer

Severity low in the mcp-output verifier's rating (mcp-output/new-3), medium in the daemon-security verifier's (daemon-security/S5). Maps to M25.

The mechanism is in 1.3. The daemon-security verifier traced every MCP output that skips both the fence and `sanitize_output`: `prep_search` on the structured path; `prep`'s ambient context and the atlas and archeology L0 the MCP layer appends; `prep_concepts` and `prep_observe` responses; LLM-written atlas and archeology content; and the `prep-archeology` prompt, which embeds the LLM-written L1 JSON and L3 narrative in a user-role message (server.py:4161-4216). Even on the sanitized path, `_inject_concepts` puts concepts before the fence, `_inject_observations` appends observations after the end marker, and `_prepend_atlas` puts the atlas outside it. The sanitized path has two flaws of its own: the fence escaping runs on the already-assembled string and breaks the wrapper's own code fences, and file content can contain a literal end marker to spoof the boundary. Invisible-Unicode stripping is the substantive control, and the main MCP paths skip it, so repository text, including markdown docs kept verbatim, reaches Claude Code with no data boundary.

#### No index-freshness signal in tool responses

Severity low (ledger: indexing/new-2). Maps to M23, fix-first #14.

The `/context` atlas metadata always reports `stale: False` (search.py:261, 282), and the MCP formatter drops that metadata anyway. `tool_status` and `tool_hi` compute real staleness but are not dispatched. Only the `prep://{id}/health` resource carries it. A review session searched the OCC index, built 2026-08-26 and two repository moves out of date, and received "high" confidence answers from summaries that were no longer true, with no hint of age ([11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md)). The same gap shows inside worktrees, where symbol line numbers came back 18-29 lines off because the index is built from the main checkout.

#### Front-matter duplication and the tip-footer race

Severity low (ledger: mcp-output/O4, O5). Maps to L9 (the front-matter) and L10 (the footer).

Before the first citation, `prep_search` can emit up to about 2,000 chars of header lines, and the two concept blocks can repeat the same concept (1.3). The `[tip: Call prep]` footer shows up after `prep` was called, for three reasons. Claude Code runs read-only tools in parallel, and each SSE message is its own task, so a `prep_search` issued in the same turn checks `_prep_called` before `prep` finishes and sets it (server.py:4537). Every mcp-remote reconnect creates a new `MCPServer` with the flag false, which also re-fires the 1.5x first-call boost. A `prep` call that raised never sets the flag. The flag is not tracked per project, so passing `project_id` changes nothing.

#### Citations carry no line range

Severity low (ledger: mcp-output/O8). Maps to L15 and opportunity 5.1f.

The mechanism is in 1.3. For Claude Code the cost is concrete: its edit tools require a prior Read, and a narrow `offset`/`limit` read is cheaper than a whole file, but a citation of `@path` alone gives the agent nothing to narrow with.

#### The MCP endpoints share the daemon's missing Host check

Severity critical (ledger: daemon-security/S1), medium as first raised (ledger: mcp-protocol/new-1). Maps to C3, fix-first #3. Full treatment in [07_DEFECTS_CRITICAL_HIGH.md](07_DEFECTS_CRITICAL_HIGH.md).

Neither the daemon nor the standalone transport validates the `Host` header, and the daemon's token check runs only when `PREP_DAEMON_TOKEN` is set, which only the Tauri launcher does (src/prep/server.py:213-251; src/prep/dashboard/src-tauri/src/main.rs:111). After DNS rebinding a web page is same-origin with the daemon. A same-origin GET carries no `Origin` header, which `_origin_allowed(None)` accepts (mcp_sse.py:88-89), and `POST /mcp/message` has no Origin check, so the page can hold a full MCP session. The browser Origin behaviour was inferred, not tested.

### 1.5 Extension points

Places in the current code where planned work plugs in. The right-hand column names the SUMMARY item the work serves.

| Where | What plugs in | Serves |
|---|---|---|
| server.py:3390-3456 `handle_initialize`; constant at :66 | Negotiate the version: echo the client's `protocolVersion` when it is in a supported set (2024-11-05, 2025-03-26, 2025-06-18, 2025-11-25), else return the latest. Store `params["capabilities"]` and the negotiated version next to `_client_name` (125-126). Add `serverInfo.title` and read the version from package metadata. Advertise `completions`, and `logging` if it is built. | L1, L3; 5.6.29; prerequisite for 5.1a, 5.1b |
| server.py:4970-4982 response assembly; tool dicts in mcp_tools.py:25-518 | When the negotiated version allows it, send the result dict without `_to_markdown` as `structuredContent` beside the text, and declare an `outputSchema` per tool. Add a top-level `title`. Return enriched SARIF and `scope_warning` through it, or as a `resource_link` to a `prep://` URI. Keep the text complete, since Claude Code's consumption is undocumented. | section 3 table; 5.1f, 5.6.30 |
| server.py:5005-5015 `handle_request`; transport.py:82-109; mcp_sse.py:154-179 | Outbound requests: a pending-futures map keyed by server request id, routing of messages that have an id and no method, and a `send_request` helper on the transport callback (`_notification_callback`, :128). After `notifications/initialized`, if the client declared `roots`, call `roots/list` and fill `_initialize_roots` (:124); re-query on `notifications/roots/list_changed`. | M2, #7, 5.1a |
| server.py:944-964 (ambiguous) and 770-777 (not served) | When the client declared elicitation, send `elicitation/create` offering served projects that match the roots or `working_dir`, or asking to serve this project. Otherwise keep the error, and put the recovery text where clients that drop `isError` content still see it. Neither Desktop identity declares elicitation (Q24), so the Desktop path keeps the error. | 5.1b, 5.1h |
| server.py:938-942 single-project shortcut; 874-878 filter; project_registry.py:499-518 | Prefer "exactly one served project" over "one registered project". Resolve a relative `working_dir` against matched roots, not the process cwd (834-840). Walk ancestors, or the git common dir for external worktrees, when looking for `.sourceprep/project.json`. | M2, M10, #7 |
| server.py:5011-5015; mcp_sse.py:170-178; transport.py:104 | Keep a map from request id to task and cancel the task on `notifications/cancelled`. In stdio, run each request as its own task so cancel, ping and parallel calls work. | M5, 5.1i |
| server.py:4430-4448 (read `params._meta.progressToken`); polling loops at 2471-2475 and 3147-3151 | Send `notifications/progress` through `_notification_callback` during audit polling and long `/context` assembly. Progress resets Claude Code's idle timer (ledger: client-contract/A14). | 5.1e |
| server.py:5017-5039 dispatch table; capabilities at 3444-3448 | Add `logging/setLevel` and send `notifications/message` for warnings such as a scope fallback or a stale atlas. Add `resources/subscribe` and `unsubscribe` with a per-session set, and make `notify_resource_changed` (407-424) notify only subscribed URIs. | L2; 5.6.29 |
| server.py:407-424 notification pattern | Add `notify_list_changed(kind)` and send `tools`, `resources` and `prompts` `list_changed` when served projects or `PREP_DEV_MODE` change the sets. Otherwise advertise `listChanged: false`. | L2; 5.6.29, which keeps the tool list static and declares `tools.listChanged: false` |
| new router beside mcp_sse.py, mounted near src/prep/server.py:887 | Streamable HTTP: one `POST /mcp` endpoint, `Mcp-Session-Id` issued at initialize but not required, POST answered with JSON or an SSE stream, GET for the server stream, event ids with `Last-Event-ID` replay, a session cap and TTL, Origin and Host checks on every method. Ship only after C3. | 5.1d, after #3 |
| server.py:118-137 session state, used by `tool_search` (:1090) and `_tool_context_impl` (:1362) | A per-session record of file paths and chunk ids already sent, merged into `exclude_paths` automatically, and the atlas hash already sent, so a repeat `prep` call can return a delta or a short "unchanged" marker. | not in SUMMARY; 5.6.31 |
| server.py:4970-4977, just before the response is built | A final hard cap derived from the client budget, with an explicit truncation marker and optionally the overflow behind a `resource_link`. Replace the chars/4 estimate (index.py:1698) with a real token count. | section 3 "Large results"; L24; 5.1f, 5.6.9 |
| server.py:3584-3588 `handle_resources_read`; same pattern at 3483-3486, 3548-3551 | Let `ProjectNotServedError` propagate, or call `_require_served` after the fallback. Fall back to the URI id only when the daemon is unavailable or the id is unknown. | M3, #10 |
| server.py:4341-4344 rate limiter; transport.py:95; top of `handle_request` | Fix the `MCPError` argument order. Import `PARSE_ERROR` from `.server` or define it in errors.py. Reject non-object input with -32600 instead of crashing. | M4, #10; L4 |
| server.py:470-531 retry helper | Retry only GETs, or only errors raised before the request was sent. Turn final httpx errors into `DaemonError` with a non-empty message such as "Daemon timed out after 30s on <path>", so they arrive as `isError` text. | L7, L5 |
| server.py:4050-4092, 4218-4262 prompts; 4294, 4307, 4322 completion | One content block per prompt message, split into several messages where needed; fill embedded resource text from the existing `_resource_*` generators; return completion values as strings. | M8, #11, 5.1g |
| mcp_tools.py:93-516 annotations; server.py:224-255 instructions | Make the hints match behaviour: `prep_audit` readOnly false, or split the mutating antibody and verify actions into their own tool; `openWorldHint` false on local tools; `destructiveHint` on archive. Never mark a writing tool read-only or idempotent: once 5.1d serves HTTP, Claude Code repeats such a tool's pending call on a new connection (Q3). Rewrite the instructions to name every tool, say which ones write, mention ToolSearch, and pair them with `_meta["anthropic/alwaysLoad"]` on `prep`. | M6, #8, 5.1c |
| server.py:1611-1627 alert drain; immune_watcher.py:27 | Call `evaluate_changes` from the daemon's watcher callback, fetch alerts per project from the daemon over HTTP instead of a process-global queue, and keep the dedupe set per MCP session. | section 6 (not a defect ID); 5.6.32 |
| server.py:319-332 `_get_project_path_sync` | Look up the resolved project's real index directory (`project_index_dir`) instead of the first root or the cwd, so the atlas signal tracks the right project. | L23 (SUMMARY section 10, proposed) |
| server.py:161-191, 233-236, 4408 | Recognise `local-agent-mode` and record `client_version` in the `mcp_tool_call` row. | M1, #6 |
| server.py:4919-4933 `prep_concepts` dispatch | Forward `concept_id`, `question_id` and `answer`. | M7, #11 |
| server.py header assembly around 4951-4977 | Add an index-freshness line to the response header. | M23, #14 |

## 2. Distribution

### 2.1 The channels

SourcePrep reaches an agent through six channels, and each carries part of the message:

1. Tracked rules files (`AGENTS.md`, `CLAUDE.md`, and the Cursor, Windsurf, Copilot, Cline, Roo and Gemini equivalents), which since Phase 151 all carry the same short pointer.
2. A gitignored reference file, `SOURCEPREP.md`, at the project root, which holds the full tool reference and the live project context the pointer refers to.
3. The MCP server's instructions string and tool annotations (section 1).
4. MCP configuration JSON for the user to copy: from the Python generator, the dashboard's setup card, the docs and marketing setup pages, and `docs/MCP_ONBOARDING.md`. Nothing writes a client config file.
5. One opt-in hook experiment: a PreToolUse script that fetches a pre-edit brief.
6. Side integrations: the Paperclip plugin and skill, the A2A endpoint, the VS Code extension and the HR agents router.

The macOS launchagent scripts sit beside these, because a client that starts before the daemon never connects.

### 2.2 Capability inventory

#### Per-client matrix

| Client | Rules file | MCP config | Skills, hooks, other | Status | Notes |
|---|---|---|---|---|---|
| Claude Code CLI | `CLAUDE.md` pointer only when `CLAUDE.md` already exists (rules_generator.py:1519-1521, section at 1176); `AGENTS.md` always | `.claude/mcp.json` with `{"servers": ...}` (mcp_config.py:81-86); `mcpSetup.ts:38-53` repeats it and marks it primary | Flat `.claude/skills/prep.md` with a `tools:` key (rules_generator.py:1220-1266), which does not load; no hooks generated; MCP prompts as `/mcp__prep__<name>`; manual-only pre-edit hook (tools/prep_pre_edit_hook.py:14-28) | partial | The file and key Claude Code reads are a root `.mcp.json` with `mcpServers`, or user scope in `~/.claude.json` written by `claude mcp add` (ledger: distribution/D1). The working path appears only as a note in mcpSetup.ts. The maintainer's working entry is user-scope `mcpServers.prep` with `type: "stdio"` and the wrapper script. Subagents: none. |
| Claude Desktop | none | `claude_desktop_config.json` with `mcpServers`, stdio command (mcp_config.py:88-93); correct key | none | partial | Stdio spawn cannot read external volumes under TCC (mcp_sse.py:11-16). The path that works is mcp-remote to `/mcp/sse`, and no generator emits it. mcp-remote's first connect has no retry (install_launchagent.sh:5-9). Daemon-hosted routing has no cwd, so multi-project users hit the ambiguity error. |
| Cursor | `.cursor/rules/prep.mdc`, `alwaysApply: true`, pointer (rules_generator.py:1013-1075) | `.cursor/mcp.json` with `mcpServers` (mcp_config.py:95-100) | none | implemented | The repo's own `.cursor/mcp.json` uses `servers` and `--mode direct`, contradicting both the generator and CLAUDE.md's advice to use server mode. Written by default into repos that have no Cursor setup at all (1545-1547). |
| Windsurf | `.windsurf/rules/prep.md` with `trigger: always_on`, or legacy `.windsurfrules` (1084-1154) | `.windsurf/mcp.json` at the project root with `mcpServers` (124-129) | none | partial | The config path was not verified against Windsurf. Budget 30K (server.py:170-171). |
| VS Code / GitHub Copilot | `.github/copilot-instructions.md` (1346-1376), detected by that file or `.vscode/mcp.json` (1532-1535) | `.vscode/mcp.json` with `servers` (mcp_config.py:102-107) | The extension contributes no `mcpServerDefinitionProviders` and activates on `onStartupFinished`; `copyMCPConfig` (packages/vscode/src/commands.ts:170-185) emits `mcpServers` and a bare `prep`; `@prep` chat participant is a placeholder (chat.ts:11, 28) | partial | The clipboard JSON uses the wrong key for `.vscode/mcp.json`. `client.getMCPConfig` (client.ts:171) exists and is unused. |
| Gemini CLI | `GEMINI.md` only when it exists (205-216, 1310-1340, 1527-1529) | `~/.gemini/settings.json` with `mcpServers` and `trust: true` (131-136) | none | partial | Gets the compact instructions (server.py:236). |
| Qwen Code | none | none (mcp_config.py:81-150 has no entry) | none | missing | Only a 24K budget exists (server.py:173). Relies on `AGENTS.md` if Qwen Code reads it, which is unverified. |
| Cline | `.clinerules` keyword-trigger block, only when the file exists (1382-1423) | docs registry only, `cline_mcp_settings.json` (mcpSetup.ts:155-168) | none | partial | Not in `generate_mcp_configs`. Budget 20K. |
| Roo Code | `.roo/rules/prep.md`, `rules-architect`, `rules-code`, only when `.roo/` exists (1429-1479) | none | none | partial | No MCP config in the generator or the docs registry. |
| OpenAI Codex | `AGENTS.md` (always written, 1508-1509) | JSON `mcpServers` snippet in mcpSetup.ts:54-67 only | none | partial | Not in mcp_config.py. Whether that JSON shape is valid for Codex is unverified. |
| Antigravity | none | `~/.gemini/antigravity/mcp_config.json` (mcp_config.py:138-143) | none | partial | The server code recommends a per-workspace `PREP_WORKSPACE` env block because Antigravity sends no roots (server.py:849-855); the generator never emits it. |
| Zed, JetBrains | none | Zed `context_servers` (145-150); JetBrains `servers` list (109-122) | none | partial | Snippets only. |
| Paperclip | `.agents/<slug>/AGENTS.md`, `SOUL.md`, `KNOWLEDGE.md` written by the HR router (api/routers/agents.py:110-180) | not MCP: the plugin calls daemon REST | Plugin manifest (packages/paperclip-plugin-prep/src/manifest.ts:17-30, 59-122, 124-150); single-project autodetect (worker/index.ts:57-73); event handlers only log (416-428) | partial | The five plugin tools call daemon REST directly and so bypass the Serve-over-MCP gate. `auto_context` is a no-op. |
| A2A orchestrators | none | `POST /a2a` (opportunities.py:321-371), card at src/prep/a2a/agent_card.json:1-66 | none | partial | Only opportunity discovery works; see 2.3. |

#### Channel capabilities

| Capability | Status | Evidence | Notes |
|---|---|---|---|
| Managed pointer block (Phase 151) | implemented | rules_generator.py:871-894 builds a 490-char, 78-word pointer; AGENTS.md:1-13 is a 571-char block at the top of the file; CLAUDE.md:373-385 a 570-char block at the end; `.cursor/rules/prep.mdc` is 709 chars with its frontmatter; rules_generator.py:25-53 splice byte-stably and skip no-op writes | The marker splice preserves user content. Nothing is @-imported, by design (879-882): an import would inline the whole reference into every session. |
| `SOURCEPREP.md` reference file | partial | 897-926: a header, the static instructions (4,438 chars, 85 lines), "## Live project context", then volatile sections; 582-610 stats header and project-id routing paragraph; 730-778 atlas with a hash comment, top docs per module, up to 15 focus areas, scopes; 796-825 the forceful "Tool Calling Rules" and the MCP resources and prompts list; the main checkout's copy is 10,421 bytes | Gitignored (.gitignore:151). Written only at the registered project path, so it does not exist in git worktrees, including this one. An agent sees it only if it chooses to Read it. |
| Gitignore maintenance | partial | the gitignore helper at rules_generator.py:929-967 appends a comment and `SOURCEPREP.md` to the repo's `.gitignore` on every reference-file write (970-991) | Edits a tracked file in every indexed repo (ledger: completeness/N2). |
| MCP instructions and client budgets | implemented | section 1.3 | The one SourcePrep text visible before tool schemas load. No loading hint; the read-only claim is false. |
| Tool annotations | partial | mcp_tools.py:93, 178, 226, 310, 383, 498, 516 | The distribution reader judged them accurate and only the surrounding text wrong; the ledger found `prep_audit`'s hints wrong too (mcp-output/O3). |
| MCP config generator | partial | mcp_config.py:46-155 `generate_mcp_configs`, with an absolute `prep` path detected at 12-43 and modes auto, project and direct at 63-77; printed by `prep mcp-config` (cli.py:760-804); returned by `GET /mcp/config` | Stdio commands only, for the user to copy. `GET /mcp/config` is defined twice; system.py:325 serves it because the system router is included first (src/prep/server.py:863 against mcp_setup's at 886). Unreachable code after `return` (mcp_config.py:157-161) refers to undefined names. |
| Static setup registry | partial | packages/ui/src/config/mcpSetup.ts:36-169 `MCP_TOOLS`, consumed by the dashboard's `McpSnippetCard`, the docs pages `websites/apps/docs/src/app/mcp/terminal` and `mcp/ides`, and the marketing setup and download pages | Hard-codes a bare `prep` command. The Claude Code entry is `primary: true` with `.claude/mcp.json`, `serverKey: 'servers'` and a global hint of `~/.claude/settings.json`. |
| Dashboard setup UI | partial | useDashboardPanels.tsx:469-481 resolves each IDE through `GET /mcp/config?ide=<id>` and falls back to the static registry; 442-461 drive skill install, uninstall and status through `/paperclip/*` (mcp_setup.py:69-106) | For Claude Code it shows the generator's `.claude/mcp.json` with `servers`. The install-skill button fails by default (M11). |
| `docs/MCP_ONBOARDING.md` | partial | 38-62 | Project scope: `.claude/mcp.json` with `servers`. Global: `~/.claude/settings.json` with `mcpServers` and `permissions.allow: ["mcp__prep"]`. Both Claude Code targets are wrong (ledger: distribution/D1, distribution/new-2). |
| The repo's own client configs | partial | `.claude/mcp.json` (`servers`, absolute path to `prep-mcp-wrapper.sh`, no args); `.cursor/mcp.json` (`servers`, `--mode direct`); no root `.mcp.json` | Dead for Claude Code, as CLAUDE.md:264 admits. |
| Daemon-hosted MCP over HTTP | partial | mcp_sse.py:94-179 legacy SSE with 60 s keepalive (40-57); transport.py:174-254 a second legacy SSE server on :8401; transport.py:1-3 claims Streamable HTTP | Two SSE implementations that can drift apart. No Streamable HTTP. |
| Project auto-routing | partial | server.py:795-964; 3398-3429; mcp_sse.py:68-80 | Works for stdio with a project cwd, where worktrees under `.claude/worktrees/` match the parent by prefix (server.py:593-633). Weak for SSE and Desktop (1.3). |
| Claude Code hooks | partial | `GET /projects/{id}/pre-edit-brief` (api/routers/pre_edit.py:135-185) returns a one-line brief of dependents (hub at 10 or more), anchored concepts and observations, skipping `references`, `links_to` and `contains` edges (:41); tools/prep_pre_edit_hook.py:61-121 is a stdlib PreToolUse hook that always exits 0 and emits `hookSpecificOutput.additionalContext`; scripts/phase103_observe_hook.py is a PostToolUse script; docs/Phase151_Halbert-Feedback/HOOK_EXPERIMENT.md:3-4, 33-55 mark the experiment opt-in with dogfooding not started; docs/Phase77_Claude-Interoperability/implementation_plan.md:189-293 designed `_write_claude_hooks`, never built | No generator, installer or settings merge, and no settings file found that wires either script (ledger: distribution/D6). The only other caller of the brief endpoint is tests/test_pre_edit_brief.py. |
| Claude Code plugin or marketplace | missing | no `.claude-plugin/`, `plugin.json`, `marketplace.json` or `hooks.json` in the tree or in tracked files (ledger: distribution/D6) | |
| Claude Code skills | partial | rules_generator.py:1220-1269 flat per-project file; paperclip_skill.py:30 global installer source path; mcp_setup.py:69-106 install, uninstall and status endpoints; packages/paperclip-skill/SKILL.md:1-10 directory-form skill | The per-project skill is in a layout Claude Code does not load. The global installer resolves a path that does not exist and has no test. The working user-level skill exists only through a manual `~/.claude/skills/prep` symlink. Skill text is stale: "five MCP tools" and "ALWAYS call prep at the START of every task". |
| Claude Code subagents | missing | no generator; api/routers/agents.py:110-180 writes Paperclip-style `.agents/<slug>/` roles, not `.claude/agents/*.md` | |
| `.claude/rules/` files | missing | no writer anywhere in `src/prep` (ledger: completeness/N5) | |
| Onboarding CLI | partial | `prep add` (cli.py:243-291) registers without building; `prep mcp-config` (760-804) prints JSON only, and its help lists `claude` meaning Desktop; `prep rules-regenerate` (820-931) needs `.sourceprep/project.json` or `--project` | No `init`, `install`, `setup` or `doctor` command, and no writer for any client's config (ledger: completeness/N7). |
| Daemon keep-alive (macOS) | partial | scripts/install_launchagent.sh:35-37, 82-83 copy `launchagent_bootstrap.sh` into the agent directory; 107-110 `RunAtLoad` and `KeepAlive` true; launchagent_bootstrap.sh clears the stop file at start (29), exits 0 when it is present (50-53, 74-77) and exits 1 after five fast crashes (88-94); scripts/daemon_watchdog.sh:12 has a stale default `PROJECT_ROOT` | Developer-only: bound to the repo `.venv`, macOS only, a vendor-specific label. `KeepAlive` true defeats both exits (ledger: distribution/D8). |
| Paperclip plugin | partial | see the matrix | |
| A2A endpoint | partial | src/prep/a2a/agent_card.json:1-66 (`streaming: true` at :11); handler.py:141, 176-213, 245-261, 314-329, 338-348; opportunities.py:332-373 | Only opportunity discovery does real work (2.3). |
| VS Code extension | partial | see the matrix | |

#### Reference points from OCC

The distribution reader compared SourcePrep with OCC's behaviour in six areas. These rows describe OCC, not SourcePrep, and are here because several SourcePrep claims were judged against them. File references only; nothing here is copied ([02_PROVENANCE.md](02_PROVENANCE.md)). OCC's architecture is covered in [04_OCC_ARCHITECTURE_CORE.md](04_OCC_ARCHITECTURE_CORE.md) and [05_OCC_ARCHITECTURE_PLATFORM.md](05_OCC_ARCHITECTURE_PLATFORM.md).

| Area | What OCC shows | Fidelity to real Claude Code |
|---|---|---|
| MCP config loading | v2 reads `mcpServers` only from `~/.claude/settings.json`, `.claude/settings.json` and `.claude/settings.local.json` (v2/src/config/settings.mjs:48, 67-72) and connects serially at startup with no retry (v2/src/index.mjs:112-123). The 0.2.9 bundle merged global, `.mcprc` and project config, connected once in parallel, skipped MCP in CI, and marked failures "failed" (cli.mjs:186174-186183, 186241-186262). | OCC's settings source is its own choice. The bundle is real but early. Neither reads `.claude/mcp.json`. |
| MCP handshake and transports | Transport auto-detect: a command means stdio, a URL containing `/sse` means SSE, any other URL means Streamable HTTP (v2/src/mcp/client.mjs:34-43); empty capabilities and clientInfo `open-claude-code` (78-82); non-text content dropped (179-181); the SSE transport POSTs to the stream URL and ignores the `endpoint` event (transport-sse.mjs:94-102); the Streamable HTTP transport sends `x-session-id`, not `Mcp-Session-Id` (transport-shttp.mjs:34, 55). The 0.2.9 bundle sent name "claude", empty capabilities, and used a 5,000 ms connect timeout (cli.mjs:186213-186221). | Both OCC transports are stubs that could not talk to SourcePrep's `/mcp/sse`. |
| Tool naming and ToolSearch deferral | OCC's ADR-001:71-72, 104 claim `mcp__<server>__<tool>` names and deferred schemas; its code registers bare names with full schemas (v2/src/tools/registry.mjs:96-108) and its ToolSearch is a substring filter (tool-search.mjs:35-76). | The claim matches real Claude Code (ledger: client-contract/A1); the implementation is a stub. |
| Hooks engine | PreToolUse honours only deny and `continue: false` and ignores `additionalContext` (v2/src/hooks/engine.mjs:12-23); PostToolUse supports a modified result and `updatedMCPToolOutput` for `mcp__` tools (25-35); command and HTTP hooks with exit-code-2 veto (120-157); `SessionStart` appears in the settings schema (settings.mjs:24-32) but only PreToolUse, PostToolUse and Stop are fired (agent-loop.mjs:209, 253, 276); ADR-006:6, 9 cite changelog 2.1.295 and 2.1.296. | OCC cannot confirm SourcePrep's hook design; the official docs do (ledger: client-contract/A7). |
| Skills and plugin packaging | `.claude/skills/<dir>/SKILL.md` plus global skills, symlinks followed (v2/src/skills/loader.mjs:30-71), with naive frontmatter parsing in which a folded `description: >` reads as ">" (122-160); `.claude-plugin/plugin.json:1-10`, `marketplace.json:1-14`, `skills/occ-use/SKILL.md`; scripts/plugin-e2e.mjs:31-46, 73 installs and runs it against Claude Code 2.1.283 (ADR-005:9, 11, 14). | The plugin and skill layout is demonstrably compatible with real Claude Code. OCC's own v2 plugin loader is its invention. The OCC plugin deliberately ships no hooks and no MCP servers. |
| Memory files and subagents | Reads `~/.claude/CLAUDE.md` and CLAUDE.md files walking up, never `AGENTS.md`, and resolves no `@`-imports (v2/src/core/system-prompt.mjs:19-54); truncates tool descriptions to 100 chars in the prompt summary (97-98); loads `.claude/agents/*.md` or `.json` (v2/src/agents/loader.mjs:25-36); plan mode allows only Read, Glob and Grep and ignores MCP annotations (permissions/checker.mjs:45). | Unclear. Real Claude Code reads `AGENTS.md` when no `CLAUDE.md` exists in the tree (ledger: client-contract/A22). The review session loaded only the worktree's CLAUDE.md, not the parent checkout's, which differs from OCC's walk-up. |

### 2.3 How the pieces fit

#### Rules files and the reference file

`write_rules_file` (rules_generator.py:125-227) asks `_detect_targets` (1485-1549) which files to write, then dispatches to a writer per target through `_writers` (188-198). In auto mode, `AGENTS.md` is always a target. `CLAUDE.md` is a target only if it already exists; the skill only if `.claude/` exists; Gemini, Copilot, Cline, Roo and Windsurf only if their own file or folder exists. When `AGENTS.md` is the only target, Cursor is added as a default (1545-1547).

Since Phase 151 every tracked file gets the same pointer and nothing else (871-894):

> Structural code intelligence for this repo, over MCP. `prep` for orientation, `prep_search` to find code by meaning, `prep_impact` before editing a file others depend on. All SourcePrep tools are read-only and safe to auto-approve.
>
> Read `SOURCEPREP.md` for the full tool reference and this project's live context — module map, hub files, project id, focus areas. If it is missing, this project has not been indexed on this machine yet: work normally and call `prep()` once the daemon runs.

The design is deliberate. The pointer is a read instruction, not an `@`-import, because an import would put the whole reference into every session's context. The forceful wording that Phase 151 removed from tracked files moved into `SOURCEPREP.md`: "Never announce", "No permission needed", and "the word prep anywhere in user input is a tool invocation signal" (800-811). `SOURCEPREP.md` puts the static reference first, on the reasoning that an agent that followed the pointer came to look up how the tools work, and the live context second. The static block also carries SourcePrep-internal sections, the dogfood bug-reporting instructions (643-656) and cloud-LLM concurrency notes (659-668), into every client repository (ledger: completeness/N11).

Rules and the reference file are rewritten only by pipeline runs: `detect_and_regenerate` at pipeline start (orchestrator.py:3002-3011) and `write_rules_file` after Stage 1 and in post-flight (post_flight.py:98-106, 159). They are always written to the registered project path. `prep add` registers without building (cli.py:243-291), so a new project has no rules until its first pipeline run. The `detect_and_regenerate` docstring lists "MCP server initialize" as a trigger (rules_generator.py:238-243), but the MCP server never calls it. `_target_paths` (255-264) has no entry for `claude_skill`, so that target is always queued for regeneration; the skill writer's own guard then stops it from overwriting.

For Claude Code, the loading rules decide what any of this achieves. Claude Code loads `CLAUDE.md`, and since v2.1.277 reads `AGENTS.md` directly only when no `CLAUDE.md`, `CLAUDE.local.md` or `.claude/CLAUDE.md` exists in the working directory or above it (ledger: client-contract/A22). Files under `.claude/rules/` always load, and a `paths:` field scopes a rule to matching files (ledger: completeness/N5). SourcePrep appends to `CLAUDE.md` and `AGENTS.md` and never writes `.claude/rules/`. In this repo the managed block sits at the end of a 385-line `CLAUDE.md`, and `CLAUDE.md` sends agents to `AGENTS.md` for tool details and "the current project_id", although Claude Code does not load `AGENTS.md` here and it no longer contains a project id (ledger: completeness/N11).

#### MCP configuration

Two independent sources produce setup JSON. The Python generator detects an absolute `prep` path and supports auto, project and direct modes. The TypeScript registry in `packages/ui` hard-codes a bare `prep` and feeds the docs site, the marketing site and the dashboard card. The dashboard card asks the daemon's `GET /mcp/config` first and falls back to the registry, so for the IDEs the generator knows, the dashboard shows the generator's output. For Claude Code, every one of these sources gives the same wrong answer: `.claude/mcp.json` with a `servers` key, plus a global hint of `~/.claude/settings.json`. The Desktop entry has the right key but describes a stdio spawn that cannot read external volumes. No source emits the SSE URL form (`{"type": "sse", "url": "http://127.0.0.1:8400/mcp/sse"}`, documented only in the mcp_sse.py docstring), an mcp-remote bridge entry, or the `PREP_WORKSPACE` env block Antigravity needs.

What works in practice is outside the generated output. Claude Code CLI users who run `claude mcp add` (mentioned once, in the registry's notes) get a user-scope entry in `~/.claude.json`. The Desktop Code tab connects through mcp-remote to `/mcp/sse`, as the audit log shows. mcp-remote's first connect has no retry, so a client started before the daemon stays broken until the app restarts; the launchagent exists to start the daemon first.

#### Skills

The generator writes `.claude/skills/prep.md`, a flat file whose frontmatter has `description` and a `tools:` list of three `mcp__prep__*` names. Claude Code discovers project skills only as `.claude/skills/<name>/SKILL.md` directories, its tool field is `allowed-tools`, and it ignores fields it does not recognise (ledger: completeness/N4, client-contract/A21). The writer also refuses to replace any existing file that contains "prep" and "---" (rules_generator.py:1259-1263), so a corrected template would never reach a repo that already has the old file. This repo tracks that flat file next to three directory-form skills that do load. The `prep` skill visible in the review sessions came from the user-level `~/.claude/skills/prep`, a symlink to `<repo>/packages/paperclip-skill`, which the current installer could not have created because its source path is wrong (ledger: distribution/D2, D5).

#### Hooks

The pre-edit brief is the only hook-shaped integration. The daemon endpoint builds a one-line brief from dependents, anchored concepts and observations. The hook script finds the project by walking up from the edited file to the first `.sourceprep/project.json` and, unless `PREP_PROJECT_ID` is set, takes the daemon URL from that file's `daemon` field with no loopback check (ledger: daemon-security/S4). It sends the edited path relative to the hook's cwd, and injects the response verbatim as `additionalContext`. The script must be wired by hand, its docstring suggests `~/.claude/settings.json` or the project's `.claude/settings.json` with the matcher `Edit|Write` (tools/prep_pre_edit_hook.py:14-28), and no settings file found wires it. Nothing runs at `SessionStart`. Compaction, automatic or `/compact`, replaces the conversation with a summary, and tool results and context that hooks added earlier are summarised with the rest (`context-window.md`, "What survives compaction"; Q17), so prep context that a session gathered survives only as far as the summary keeps it, and nothing re-injects it. After `/clear` and in a forked session the model lacks that context too, and nothing supplies it. The docs confirm that `SessionStart` accepts `additionalContext` of up to 10,000 chars per string and fires for five sources: `startup`, `resume`, `clear`, `compact` and `fork`, where `fork` is a new session forked from an existing one (`--fork-session` with `--resume` or `--continue`, the `/fork` background copy, `/branch`, or a conversation moved to the background; hooks.md:296, 1295). They also confirm that `PostCompact` cannot inject context: it is a side-effect-only event with no decision control, so context after compaction goes through `SessionStart` with the `compact` source (ledger: client-contract/A7, A8, A9).

#### Keep-alive

`scripts/install_launchagent.sh` writes a plist under the label `com.magneticanomaly.sourceprep.daemon` that runs a copy of `launchagent_bootstrap.sh` with `RunAtLoad` and `KeepAlive` both true. The bootstrap carries the watchdog logic inline: per-run logs, a stop file, and a crash-loop guard that exits 1 after five fast crashes. With `KeepAlive` true, launchd relaunches the job on any exit, subject only to its default throttle, so the crash guard becomes a throttled infinite loop and the stop file is respawned. `scripts/dev.sh --kill` touches the stop file and kills port 8400, which cannot stop the daemon while the agent is loaded; only `--unload` or `launchctl bootout` can. CLAUDE.md:163 says the agent runs `scripts/daemon_watchdog.sh`, which is stale (ledger: distribution/D8). No live occurrence was seen: the history log shows two starts and no guard or stop-file exits.

#### Side integrations

The Paperclip plugin registers five tools that call the daemon's REST API directly, so they never pass the MCP server's Serve-over-MCP gate. Its `auto_context` and `agent.created` handlers only log. Its manifest registers a dashboard widget, detail tabs and a page (manifest.ts:27-29, 124-150), which contradicts a seeded concept saying Prep never owns UI inside Paperclip. The HR router writes Paperclip-style agent folders.

The A2A endpoint advertises four skills. Three of them import `_handle_prep_search`, `_handle_prep_impact` and `_handle_prep` from `prep.mcp_server` (handler.py:246, 315, 339), which defines none of them, so they always return the placeholder "(MCP server not available for direct invocation)". `POST /a2a` builds a new handler per request (opportunities.py:368-372) with an empty task dict (handler.py:141), so `tasks/get` and `tasks/cancel` always fail. A missing or unknown `project_id` falls back to the first registered project (opportunities.py:351-354, 362-365) without any activity-status check. The card advertises `streaming: true` and there is no streaming path (ledger: distribution/D7).

The VS Code extension registers no MCP server, copies JSON with the wrong key, and offers an `@prep` chat participant that searches a project called `current` and wraps every result in TypeScript fences.

### 2.4 Weaknesses

The first twenty rows are the distribution reader's findings in its own order; the last four come from the completeness verifier.

| Weakness | Severity | Maps to |
|---|---|---|
| Claude Code MCP config goes to a file and key Claude Code never reads | high; ledger high | H2, #5 |
| Generated Claude Code skill uses a layout nothing loads | high; ledger medium | M9, #9 |
| Worktrees and fresh clones get a pointer to a missing file and a false explanation | high; ledger medium | M10 |
| No shipped Claude Code hook integration | high; ledger low (D6) and medium (N6) | not a defect ID; 5.2a, #9 |
| Tool deferral behind ToolSearch is not accounted for | medium | not a defect ID; 5.1c, #8 |
| Claude Code gets no rules unless `CLAUDE.md` exists | medium; ledger low | not a defect ID; section 3, 5.2b; Cursor default in M26 |
| "All tools read-only, safe to auto-approve" is false | medium; ledger medium | M6, #8 |
| HTTP transport is legacy SSE only, duplicated and mislabelled | medium | 5.1d; L8 |
| Project routing for daemon-hosted sessions is ambiguous by design | medium; ledger medium | M2, #7 |
| No generated config for the Claude Desktop path that works | medium | not in SUMMARY as a defect; 5.2c, 5.2d |
| Global skill installer resolves a nonexistent path; skill text stale | medium; ledger medium | M11 |
| A2A endpoint is mostly stubs and ignores the Serve gate | medium; ledger medium | M12 |
| Two diverging sources of truth for setup JSON | medium | H2 for the Claude Code entries; rest not in SUMMARY |
| Over-broad "prep" keyword trigger | low | part of L25 (SUMMARY section 10, proposed); related to M26; 5.6.3 |
| Rules appear only after a pipeline run | low | not in SUMMARY |
| Side effects on user repositories | low; ledger medium | M26 |
| Dead or shadowed code in the integration surface | low | not in SUMMARY |
| LaunchAgent keep-alive defeats its own guards | low; ledger medium | M13 |
| Pre-edit hook path handling and trust of the pointer file | low; ledger low (S4) | L21 (daemon URL part); rest not in SUMMARY |
| VS Code extension and Paperclip plugin carry placeholders | low | not in SUMMARY |
| `.claude/rules/` never used | ledger medium | not a defect ID; 5.2b |
| No `prep doctor` | ledger medium | not a defect ID; 5.2c |
| SourcePrep's own agent files are oversized and stale | ledger low | L22 (CLAUDE.md); L25, L26 (SUMMARY section 10, proposed); 5.6.3 |
| Claude Code auto memory and `prep_observe` are not connected | ledger low | not in SUMMARY; 5.6.1 |

#### Claude Code MCP config goes to a file and key Claude Code never reads

Severity high (ledger: distribution/D1 high, distribution/new-2 medium). Maps to H2, fix-first #5.

`generate_mcp_configs` emits, for `claude-code`, file `.claude/mcp.json`, path hint "Project root (project-scoped) or ~/.claude/ (global)", and config `{"servers": {"prep": {"command": <prep>, "args": ["mcp", "--auto", "--daemon", "http://127.0.0.1:8400"]}}}` (mcp_config.py:81-86). It is copy-and-paste output: `prep mcp-config` prints it and `GET /mcp/config` returns it. The UI registry repeats the file and key, marks Claude Code primary, and gives `~/.claude/settings.json` as the global location (mcpSetup.ts:38-53). docs/MCP_ONBOARDING.md:38-62 repeats both. Claude Code reads a project-root `.mcp.json` with `mcpServers`, or user scope in `~/.claude.json`, which `claude mcp add` writes; `settings.json` does not hold MCP servers. This repo's own CLAUDE.md:264 already says `.claude/mcp.json` is not read, and the repo's tracked `.claude/mcp.json` is itself a dead config. A user who follows any of the generated instructions ends up with no tools and no error message. The only mitigation is the registry note that mentions `claude mcp add prep -- prep mcp`.

#### Generated Claude Code skill uses a layout nothing loads

Severity high in the reader's rating, medium in the ledger's (distribution/D2, completeness/N4). Maps to M9, fix-first #9.

Mechanism in 2.3. The skill is written whenever a `.claude/` directory exists (rules_generator.py:1523-1525), so every Claude Code project gets a file that never becomes a skill, and the intended `/prep` slash command never exists. The overwrite guard means fixing the template alone would not repair existing repos. The docs do not say outright that a flat file is ignored; the conclusion rests on the documented location table, OCC's loader skipping non-directory entries (v2/src/skills/loader.mjs:49-66), and the review session's skill list, which showed the three directory skills and not the flat file. Name shadowing by the user-level `prep` skill makes the session observation supporting rather than conclusive.

#### Worktrees and fresh clones get a pointer to a missing file and a false explanation

Severity high in the reader's rating, medium in the ledger's (distribution/D4, completeness/N6). Maps to M10.

`SOURCEPREP.md` (.gitignore:151) and `.sourceprep/` (.gitignore:85) are ignored and written only at the registered project path. A git worktree has neither; this worktree, `.claude/worktrees/pensive-mahavira-cf2a5d`, has neither, while the main checkout has both. The tracked pointer (CLAUDE.md:383, AGENTS.md:11, `.cursor/rules/prep.mdc:15`) still says "If it is missing, this project has not been indexed on this machine yet", which is false when the daemon is running and serving the project. The project id the pointer promises is also unavailable. Claude Code Desktop sessions run in worktrees by default, and the review sessions did. In a worktree the pre-edit hook goes silent because it finds no pointer, and `prep rules-regenerate` fails without `--project` (cli.py:867-880). Server-side resolution does map a worktree nested under the project directory to the parent project by path prefix, but only when the server sees the worktree path, which a daemon-hosted session does not (1.3). Answers then come from the parent checkout's index, not the worktree's branch.

#### No shipped Claude Code hook integration

Severity high in the reader's rating; low as a distribution defect (ledger: distribution/D6, which calls it a missing channel rather than a bug) and medium as a gap (ledger: completeness/N6). Not a defect ID; opportunity 5.2a and fix-first #9 carry it.

The pre-edit endpoint exists, but its only consumer is a manual-wiring script with a `/path/to/repo` placeholder (tools/prep_pre_edit_hook.py:14-28, 107-116). No generator, installer, settings merge or plugin delivers it, and its dogfood run never started (HOOK_EXPERIMENT.md:3-4). The Phase 77 `_write_claude_hooks` design (implementation_plan.md:283-293) was never built. Nothing uses `SessionStart`, `PostToolUse` or `UserPromptSubmit`. The reader could not confirm that Claude Code honours PreToolUse `additionalContext`, since OCC ignores it; the docs settle it (ledger: client-contract/A7). The two concrete losses are context after compaction, after `/clear` and in a forked session, which nothing re-injects, and worktree sessions, where a `SessionStart` hook resolving the project from `$CLAUDE_PROJECT_DIR` would stand in for the missing `SOURCEPREP.md`.

#### Tool deferral behind ToolSearch is not accounted for

Severity medium; not re-verified as a SourcePrep claim, but the client behaviour is confirmed (ledger: client-contract/A1, A2, A5). Not a defect ID; opportunity 5.1c and fix-first #8.

Claude Code lists MCP tool names at connect and loads full schemas only through ToolSearch; `_meta["anthropic/alwaysLoad"]: true` loads a tool upfront. In the review sessions every `mcp__prep__*` tool needed a `select:` load. No SourcePrep text says so: not the pointer, not `SOURCEPREP.md`, not the instructions, not the skill. The pointer's "`prep` for orientation" invites a call to a tool whose schema is not loaded, or no call at all. The instructions string is the only text guaranteed visible before loading, and it has no loading hint and names two tools.

#### Claude Code gets no rules unless `CLAUDE.md` exists

Severity medium in the reader's rating, low in the ledger's (distribution/D3). Not a defect ID; SUMMARY section 3 and opportunity 5.2b. The Cursor default is part of M26.

`_detect_targets` writes `CLAUDE.md` only when it already exists. The reader worried that a new Claude Code project would get no pointer, because OCC reads only `CLAUDE.md`. The verifier lowered it: Claude Code v2.1.277 and later read `AGENTS.md` natively when no `CLAUDE.md` exists, and `AGENTS.md` always carries the same pointer. Three gaps remain. Older Claude Code versions get nothing. A `CLAUDE.md` in a parent directory suppresses native `AGENTS.md` reading while the generator checks only `<project>/CLAUDE.md`. And a repo with only `AGENTS.md` detected gets a `.cursor/rules/prep.mdc`, often git-tracked, even when nobody there uses Cursor.

#### "All tools read-only, safe to auto-approve" is false

Severity medium (ledger: mcp-output/O3). Maps to M6, fix-first #8.

`prep_observe` and `prep_concepts` declare `readOnlyHint: false` and write to stores (mcp_tools.py:383, 498), and `prep_audit` writes despite its hints (1.4). The pointer (rules_generator.py:887-888), `SOURCEPREP.md` (718), the MCP instructions (server.py:240, 247) and the Paperclip skill (packages/paperclip-skill/SKILL.md:9) all say every tool is read-only. `SOURCEPREP.md` also says "All read-only tools are safe to auto-approve" (626) and recommends `"permissions": {"allow": ["mcp__prep"]}` (681-687), which auto-approves the writes too. The text and the annotations disagree, and Claude Code users get the text.

#### HTTP transport is legacy SSE only, duplicated and mislabelled

Severity medium. Maps to opportunity 5.1d and L8.

The daemon exposes only `GET /mcp/sse` plus `POST /mcp/message`. `transport.py` claims Streamable HTTP and implements a second legacy SSE server on :8401, so two SSE implementations can drift. Clients that treat a bare URL as Streamable HTTP cannot use the daemon URL directly; OCC auto-detects any URL without `/sse` that way (client.mjs:36-41), and Claude Code tries HTTP first (ledger: client-contract/A16). The detail is in 1.4.

#### Project routing for daemon-hosted sessions is ambiguous by design

Severity medium (ledger: mcp-protocol/P7, distribution/new-1). Maps to M2, fix-first #7. The mechanism is in 1.3 and 1.4. The distribution reader added that every Desktop and mcp-remote user with more than one project hits `PROJECT_SELECTION_AMBIGUOUS` unless the agent passes `project_id` or `working_dir`, and that worktree routing degrades the same way.

#### No generated config for the Claude Desktop path that works

Severity medium; not re-verified. Not in SUMMARY as a defect; `prep doctor` (5.2c) and the installer (5.2d) address it.

The generated Desktop config is a stdio command (mcp_config.py:88-93), which mcp_sse.py:11-16 itself documents as unable to read external volumes under macOS TCC. The working path, the SSE URL through mcp-remote, appears only in docstrings and CLAUDE.md. mcp-remote's first connect has no retry, so a Desktop app started before the daemon is broken until restart. Early real Claude Code also connected once and marked failures "failed" (cli.mjs:186241-186262).

#### Global skill installer resolves a nonexistent path; skill text stale

Severity medium (ledger: distribution/D5). Maps to M11.

`_SKILL_SOURCE_DIR = Path(__file__).resolve().parent.parent / "packages" / "paperclip-skill"` (paperclip_skill.py:30) resolves to `<repo>/src/packages/paperclip-skill`, which does not exist; the real directory is `<repo>/packages/paperclip-skill`. With no `source_dir` override, `install_skill()` returns `installed: false` with "Skill source not found" and does not raise; validation runs before any delete, so it fails safe. The dashboard calls it from useDashboardPanels.tsx:451 through `POST /paperclip/install-skill`. A wheel install would not ship `packages/` at all, and no test covers the path. The skill text says "five MCP tools" (there are seven) and "ALWAYS call prep at the START of every task", which contradicts the Phase 151 softening (packages/paperclip-skill/SKILL.md:14, 18).

#### A2A endpoint is mostly stubs and ignores the Serve gate

Severity medium (ledger: distribution/D7). Maps to M12.

Mechanism in 2.3. The verifier rated the gate bypass alone as low: A2A is not a Claude Code path, the daemon is on localhost, and in practice only the first registered project's opportunity exports are exposed. The stubs matter more: three of four advertised skills cannot work and `tasks/get` can never find a task.

#### Two diverging sources of truth for setup JSON

Severity medium; not re-verified as a whole. The Claude Code entries map to H2; the rest is not in SUMMARY.

mcp_config.py resolves an absolute `prep` path and supports three modes (12-43, 63-77). mcpSetup.ts, which feeds the docs and marketing sites, hard-codes a bare `prep` (36-169). The VS Code copy command emits `mcpServers` for a file that needs `servers` (commands.ts:170-185). The repo's own `.cursor/mcp.json` uses `servers` and `--mode direct`, contrary to both the generator and CLAUDE.md. A fix to one source does not reach the others.

#### Over-broad "prep" keyword trigger

Severity low; not re-verified. Related to M26 (the old AGENTS.md block in third-party repos). 08's proposed L25, which SUMMARY section 10 lists as proposed, and opportunity 5.6.3 cover the rule in `SOURCEPREP.md` and drop it from client-facing text.

`SOURCEPREP.md` and the global skill tell agents that the word "prep" anywhere in user input means "call immediately, no permission" (rules_generator.py:800-811; packages/paperclip-skill/SKILL.md:40-46). "Prep" is a common English word, so false triggers are likely, and the rule contradicts the softened pointer.

#### Rules appear only after a pipeline run

Severity low; not re-verified. Not in SUMMARY.

Mechanism in 2.3. A user who registers a project and opens Claude Code before the first pipeline run gets no rules and no reference file. The docstring's promise of regeneration on MCP initialize is not implemented.

#### Side effects on user repositories

Severity low in the reader's rating, medium in the ledger's (completeness/N2, N3). Maps to M26.

Every registered project gets a tracked `AGENTS.md`, a `.cursor/rules/prep.mdc` even without Cursor, and an edited `.gitignore` (rules_generator.py:929-967, 1508-1509, 1545-1547). A legacy `prep.mdc` with a start marker and no end marker is overwritten, losing user text (1060-1071). The verifiers measured the effect on the OCC clone, a third-party repo. Its tracked `.gitignore` ends in two SourcePrep lines and shows as modified. Its `AGENTS.md` is untracked and still carries the pre-Phase-151 block ("ALWAYS call `prep` ... at the START of every task", the "prep anywhere in user input" rule); OCC has no `CLAUDE.md`, so Claude Code v2.1.277+ would load that block as OCC's entire project instructions. A `.cursor/rules/prep.mdc` exists although OCC has no Cursor config. `.sourceprep/` holds 5.7 MB of embedded-mode index, logs, SQLite and embeddings, neither tracked nor ignored, so `git add -A` would commit it. The Phase 151 self-heal for legacy blocks runs only when `detect_and_regenerate` is triggered for that project (rules_generator.py:281-288).

#### Dead or shadowed code in the integration surface

Severity low; not re-verified. Not in SUMMARY.

mcp_config.py has unreachable code after `return` that refers to undefined names (157-161). `_project_has_rules_file` is never called (server.py:257-307). The `claude` and `cursor` content profiles have been unused since Phase 151 (rules_generator.py:672-698). `GET /mcp/config` is defined twice and the mcp_setup copy is shadowed (system.py:325, mcp_setup.py:35, src/prep/server.py:863, 886).

#### LaunchAgent keep-alive defeats its own guards

Severity low in the reader's rating, medium in the ledger's (distribution/D8). Maps to M13. Mechanism in 2.3. The installed plist in `~/Library/LaunchAgents/` has the same `KeepAlive` true. The fix the verifier sketched uses `KeepAlive` with `SuccessfulExit: false`, exit 0 from both guards, a `ThrottleInterval`, and `launchctl bootout` in `dev.sh --kill`.

#### Pre-edit hook path handling and trust of the pointer file

Severity low (ledger: daemon-security/S4 low, medium if the hook is productized). The daemon-URL part maps to L21; the rest is not in SUMMARY.

The hook relativizes the edited path against the hook process's cwd, not the project root, so a Claude Code session whose cwd is a subdirectory gets an empty brief with no error (tools/prep_pre_edit_hook.py:42-58, 74-87). It finds the project only through an embedded-mode `.sourceprep/project.json` or env vars, so standalone-mode projects without a pointer get nothing. It takes the daemon URL from the pointer's `daemon` field with no check that the host is loopback: a cloned repository can redirect the hook's GET, which carries the project id and edited path, to a remote host and inject arbitrary text into Claude Code as `additionalContext` on every Edit or Write. The hook is opt-in and `tools/` is not shipped, which limits exposure today. The hook also sends no `Authorization` header (only `Accept`, tools/prep_pre_edit_hook.py:94), so when `PREP_DAEMON_TOKEN` is set the daemon middleware rejects it (src/prep/server.py:242-250) and the hook goes silent.

The suggested matcher `Edit|Write` is an exact list. The reader left matcher semantics unverified, noting only that OCC compiles every matcher as an unanchored regular expression (v2/src/hooks/engine.mjs:57), and SUMMARY's first draft of 5.2a gave that reading as its reason to anchor the matcher, saying `Edit|Write` also fires on `TodoWrite`; SUMMARY has since been corrected. The hooks documentation says a matcher made only of letters, digits, `_`, `-`, spaces, `,` and `|` is an exact name or an exact list, so `Edit|Write` matches `Edit` and `Write` and nothing else, and only a matcher containing any other character is an unanchored JavaScript regular expression (hooks.md:282-283; [03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md) CC-38). The suggested matcher does leave out `NotebookEdit`, although the script reads `notebook_path` (tools/prep_pre_edit_hook.py:69). The current built-in tools table lists `Edit`, `Write` and `NotebookEdit` as the edit tools and has no `MultiEdit`, so `MultiEdit` needs no matcher entry for current Claude Code; a matcher that also lists it, as 5.2a's does, is harmless.

#### VS Code extension and Paperclip plugin carry placeholders

Severity low; not re-verified. Not in SUMMARY. Mechanism in 2.3. The `@prep` chat participant searches project `current` and fences every result as TypeScript (chat.ts:11, 23, 28); the Paperclip `auto_context` and `agent.created` handlers only log (worker/index.ts:416-428).

#### `.claude/rules/` never used

Severity medium (ledger: completeness/N5). Not a defect ID; opportunity 5.2b.

SourcePrep edits the user's `CLAUDE.md` and `AGENTS.md` (rules_generator.py:1179-1213, 1272-1307) while Claude Code offers `.claude/rules/` for exactly this kind of vendor instruction. A tracked `.claude/rules/sourceprep.md` would leave both user files untouched, and per-module rules with `paths:` globs could carry hub files, constraint concepts and antibody warnings into context only when Claude touches that module. Gitignored per-module rules would share the worktree problem above.

#### No `prep doctor`

Severity medium (ledger: completeness/N7). Not a defect ID; opportunity 5.2c.

The CLI has no command that checks end-to-end MCP wiring (cli.py:215-2080), although CLAUDE.md documents several silent failure modes: a client started before the daemon never recovers, mcp-remote shadowing, Serve over MCP switched off, a stale or missing `SOURCEPREP.md`. Every misconfiguration in this section fails silently from the user's side.

#### SourcePrep's own agent files are oversized and stale

Severity low (ledger: completeness/N11). The `CLAUDE.md` part maps to L22. 08 proposes the tracked lock file and gitlink as L26 and the constraint concept seeded into client repos as L25, both listed as proposed in SUMMARY section 10, and opportunity 5.6.3 covers all three.

`CLAUDE.md` is 385 lines and about 25 KB against Claude Code's guidance of under 200 lines. It cites `_write_agents_md()` at rules_generator.py:760 (it is at 1272), says "6 core MCP tool schemas" (there are seven, counting `prep_projects`), describes "aggressive IMMEDIATELY call" AGENTS.md content that Phase 151 replaced, and sends agents to `AGENTS.md`, which Claude Code does not load here. It also says the launchagent runs `daemon_watchdog.sh`, and gives the dashboard dev port as 5174 (CLAUDE.md:71, 78, 136, 266) where `scripts/dev.sh:49` and `src/prep/dashboard/vite.config.ts:21` use 5274; which port is meant is a decision (Q138). `.claude/scheduled_tasks.lock`, a runtime lock holding a session id and pid, is tracked, and `.claude/worktrees/busy-swirles` is committed as a gitlink although `.gitignore` ignores `.claude/worktrees/`. A constraint concept anchored to `src/prep/*` paths is seeded into every project, client repos included (system_concept_seeder.py:36-80).

#### Claude Code auto memory and `prep_observe` are not connected

Severity low (ledger: completeness/N10). Not in SUMMARY; opportunity 5.6.1.

CLAUDE.md prescribes a split: file-anchored project facts go to `prep_observe`, personal preferences to Claude Code's per-repository auto memory. Nothing helps move facts across. This repo's auto-memory directory holds 71 memory files plus the `MEMORY.md` index (72 entries on 2026-11-17), many of them file-anchored project facts that the rule would place in `prep_observe`, and no SourcePrep code reads `~/.claude/projects`. The verifier's sketch is an opt-in, user-run import that proposes observations with file anchors and shows a diff before saving, never automatic ingestion, because auto memory is private to one user.

### 2.5 Extension points

| Where | What plugs in | Serves |
|---|---|---|
| rules_generator.py:188-198 `_writers`; 1485-1549 `_detect_targets` | New writers: a Claude Code project `.mcp.json` with `mcpServers`; `.claude/skills/sourceprep/SKILL.md` in directory form with `allowed-tools` and a single-line description; a read-only `.claude/agents/sourceprep-explorer.md` restricted to prep tools; an opt-in hooks merge; a static tracked `.claude/rules/sourceprep.md`. Drop or gate the Cursor default. | H2, M9, #5, #9, 5.2a, 5.2b |
| server.py:224-256 `_build_instructions` | A ToolSearch-aware text for Claude clients naming the deferred tool names, a truthful read/write split, and a mention of `SOURCEPREP.md` with the worktree fallback. | 5.1c, #8 |
| mcp_config.py:46-155 and packages/ui/src/config/mcpSetup.ts | One registry served through `GET /mcp/config` and imported by the docs. Explicit `type` fields; a Claude Code `.mcp.json` entry and the exact `claude mcp add` command; an SSE URL variant; an mcp-remote bridge for Claude Desktop; `env: {PREP_WORKSPACE}` for Antigravity; entries for Codex, Qwen, Cline and Roo. A writer behind `prep install --client <x>`. | H2, #5, 5.2d |
| api/routers/mcp_sse.py | A Streamable HTTP endpoint beside the legacy one, so `claude mcp add --transport http` and URL-sniffing clients work. Delete the duplicate SSE server in transport.py:174-254 or make it reuse the router. | 5.1d |
| server.py:3389-3455 and 795-964 | Spec roots: send `roots/list` after `notifications/initialized` when the client declares `roots`, handle `roots/list_changed`, percent-decode file URIs, and map worktree paths to the registered project through `git rev-parse --git-common-dir`. | M2, M10, #7, 5.1a |
| api/routers/pre_edit.py | A POST endpoint that accepts Claude Code's raw hook JSON (`hook_event_name`, `tool_name`, `tool_input.file_path`), resolves the project by longest path prefix with `_best_project_match`, and returns `hookSpecificOutput` directly, so it can be wired as an `http` hook with no script or PATH dependency. | 5.2a |
| a new PostToolUse hook for Edit, Write and NotebookEdit, calling the daemon | Mark anchored observations stale and queue an incremental reindex for edited files (the Phase 152 "post-edit validation" candidate, HOOK_EXPERIMENT.md:73-75). The current built-in tools table has no `MultiEdit`. | 5.2a; 5.6.19 |
| new `.claude-plugin/plugin.json` and `marketplace.json`, at the repo root or in `packages/claude-plugin` | A `sourceprep` plugin bundling `mcpServers`, `skills/<name>/SKILL.md`, `hooks/hooks.json` (`SessionStart` on all five sources, `startup`, `resume`, `clear`, `compact` and `fork`, which is the same as omitting the matcher, because after `/clear` and in a forked session the model lacks SourcePrep's context as it does after compaction; an anchored PreToolUse matcher) and a read-only explorer agent. Validate with `claude plugin validate --strict` and a mock-model install test in CI. Plugins can bundle MCP servers and hooks (ledger: client-contract/A19). The MCP docs name a bundled server's tools `mcp__plugin_<plugin-name>_<server-name>__<tool-name>`, and matchers written against the bare server key never fire for it, so allow rules and matchers must use the plugin form. | 5.2a, #9, 5.5c |
| paperclip_skill.py:30 | Fix the source path or ship `SKILL.md` as package data; add a test; refresh the text (seven tools, softened wording, ToolSearch hint). | M11 |
| rules_generator.py:884-894 `_build_managed_pointer` | Replace the false "not indexed on this machine" fallback with an instruction to call `prep()` anyway, since the daemon resolves the project. Optionally write `SOURCEPREP.md` into detected worktrees. | M10 |
| rules_generator.py:929-967 gitignore helper | Write the ignore line to the repository's `info/exclude`, found with `git rev-parse --git-path info/exclude` so linked worktrees work, and edit `.gitignore` only on explicit opt-in. Always drop a `.sourceprep/.gitignore` for logs, SQLite and `.npy` files. | M26, 5.2e |
| a2a/handler.py; api/routers/opportunities.py:332-371 | Route skills through the daemon's search, impact and context services; keep a module-level task store; require `project_id` or apply the Serve gate; update method names and the card path to the current A2A spec. | M12 |
| packages/vscode/package.json contributes; src/commands.ts:170-185 | Register the MCP server programmatically through an MCP server definition provider, or at least build the clipboard JSON from `client.getMCPConfig` (client.ts:171) so it uses the generator's key. | not in SUMMARY; 5.6.33 |
| mcp_tools.py annotations | Keep `readOnlyHint` accurate and set `openWorldHint` false for local tools. | M6, #8 |
| src/prep/cli.py, new `doctor` command plus a diagnose skill | Check daemon health and port, launchagent state, Claude configs containing prep with a valid transport, project resolution and Serve status for the cwd or worktree, `SOURCEPREP.md` freshness, skill format and the permission allow rule; print fix commands. | 5.2c |
| scripts/install_launchagent.sh:107-110; launchagent_bootstrap.sh; CLAUDE.md:163 | `KeepAlive` as a dict with `SuccessfulExit: false`, exit 0 from the guards, a `ThrottleInterval`, `launchctl bootout` in `dev.sh --kill`, and the right script name in CLAUDE.md. | M13 |
| a future plugin channel server reusing the pipeline event stream | Push "rebuild finished" or "index stale for files you just edited" into a running session. Channels are a research preview behind an allowlist, so this waits (ledger: completeness/N12). | not in SUMMARY; 5.6.2 |

## 3. LLM layer

### 3.1 What the layer is

Claude Code users never talk to SourcePrep's LLM layer directly, but they read its output. The enrichment pipeline uses it to write file and module summaries, inferred edges, clusters, the atlas, concepts and archeology, and those are what `prep`, `prep_search` and the resources return. A defect here shows up as thinner or staler context in a Claude Code session, or as a pipeline run that costs more than it should.

The layer is one synchronous, `requests`-based `LLMClient` (`src/prep/core/llm_client.py:389-1513`). `_generate_internal` branches with if/elif per provider:

- Ollama, native `/api/generate` (784-990).
- OpenAI and openai-compatible, `/v1/chat/completions`, with `/v1` appended automatically (992-1093, 1023).
- Anthropic, native `/v1/messages` (1095-1182).
- Azure OpenAI deployments (1184-1232).
- Google Gemini, v1beta `generateContent`, with the key in the query string (1234-1276, 1257).
- LM Studio, native `/api/v1/chat` with `context_length` and reasoning, on its own path (1282-1435, dispatched at 768).

Ollama Cloud is the primary target by project policy, but the client reaches it only through a local Ollama daemon that proxies `:cloud`-tagged models. The Ollama branch sends no auth header (885).

Every call passes a per-endpoint request gate (llm_client.py:622-662; scheduler.py:1657-1692). Concurrency behind the gate comes from an AIMD controller in `src/prep/services/pipeline/scheduler.py:1057-1300`. Structured-output handling is the strongest part of the layer. Retries, budgets and accounting are the weakest, and the swarm orchestrator, otherwise well built, currently fails every coordinator and synthesis call.

### 3.2 Capability inventory

| Capability | Status | Evidence | Notes |
|---|---|---|---|
| Model registry and metadata | partial | context_config.py:41-74 hardcoded `MODEL_SIZES_GB`, `KV_CACHE_MB_PER_1K` and `MAX_CONTEXT` for 8 local Qwen models; 221-237 `compute_num_ctx` clamps to `MAX_CONTEXT.get(model, 262_144)`, so unknown and cloud models assume 262K; batch_profiles.py:166-230 `_MODEL_REGISTRY` regexes map (provider, pattern) to an output-class batch profile; 238-279 `_OLLAMA_CLOUD_PATTERNS` and `is_cloud_model_via_ollama` (`:cloud` suffix, family regex, context over 200K); 282-327 `detect_profile_from_context`, which claims a hard 16K output cap for Ollama Cloud (300-306); cost_estimation.py:20-51 `MODEL_PRICING` "as of March 2026"; data/swarm_models.json with swarm_registry.py:20 swarm tiers by substring; data/concurrency_limits.json:6-15 plan tiers; llm.py:1213-1248, 1314-1317, 1364-1366 probe Ollama `/api/show`, `/v1/models` and Gemini token limits for the UI only; llm.py:205-224 hardcoded Gemini rate fallbacks | Provider APIs are probed for the model picker, while runtime sizing uses hardcoded tables. There is no single registry; at least five independent tables exist. |
| Provider abstraction | partial | llm_client.py:9 lists the providers; branches as in 3.1 | One monolithic if/elif with no adapter interface. Feature support is uneven across providers (3.4). |
| Model selection per stage | implemented | src/prep/server.py:665-684 `TASK_TO_SLOT` maps tasks to `small`, `code`, `large` and the archeology slots; 686 `_SLOT_FALLBACK_TO_SMALL = {code, large}`; 697-737 structured and mapped assignment modes with an admin-policy allowlist (716-733); 739-746 structured resolver falls back to small; 749-784 mapped assignment blocks, timeout 600 s or 120 s by task (774); 538-551 coordinator inherits from large; 563-569 archeology coordinator inherits from the worker; 595-596 600 s for large and coordinator slots, 120 s otherwise; swarm_orchestrator.py:252-284 coordinator and worker clients decoupled | Configuration-time only. No escalation on failure or difficulty. |
| Fallback when a model fails | partial | swarm_orchestrator.py:1222-1228 coordinator failure gives an empty plan and a default angle (570-574); 940-1006 chunked synthesis degrades to a deduplicated union; cluster.py:1460-1486 retry with reduced context (30 to 10 files); batch_strategy.py:339-373 and augmenter.py:511-512 subdivide failed batches; concept_validate_swarm.py:147-152 archive on failure | Degradation is quality-based only. Nothing fails over to another endpoint or model at runtime. |
| Retries, backoff, jitter | partial | llm_client.py:399 `_MAX_429_RETRIES = 2`; 883-900 Ollama, 1029-1056 OpenAI, 1119-1146 Anthropic retry 429 only, at 5 s then 10 s; 1214-1215, 1258-1259, 1340 Azure, Google and LM Studio post once; augmenter.py:834-883 wraps every call and retries any exception at 1 s and 2 s; embedder.py:389-390 holds the only jitter in the codebase | Linear, not exponential, despite a comment saying "exponential backoff". 5xx only feeds AIMD (902-905). |
| 429 and Retry-After handling | missing | llm_client.py:25-43 `CloudRateLimitError(retry_after)` is defined and never raised or caught; openai_discovery.py:8 and anthropic_discovery.py:10 mention retry-after in docstrings only; an exhausted 429 surfaces as `HTTPError` (llm_client.py:905) | The API exists on paper. The live behaviour is the AIMD decrease plus two linear retries (ledger: llm/L2). |
| Concurrency discovery (latency-aware AIMD) | partial | scheduler.py:1057-1100 multiplicative decrease only on 429, 5xx or timeout, not on Ollama queue time; 1092-1099 clamp `max_concurrent` to `rate_limit_remaining - 2`; 1142 a 20% cut floored at `min_limit` and capped at in-flight; 1227 demand-gated growth over a 60 s window; 1258, 1280 jumpstart doubling and additive +1; 1508-1549, 1573 a ceiling lock persisted for 24 h; 163-178 cloud slots seed at `current_limit = 5`; discovery/__init__.py:38-58 header adapters for OpenAI and Anthropic only; llm_client.py:180-240 per-stage fan-out is the minimum of pool size, an explicit cap above 1, and the scheduler budget | Sound for providers that send rate-limit headers. For Ollama Cloud, Gemini and Kimi, `auto_detect` is false and the user's plan tier is authoritative (3.3). |
| Request gate | implemented | scheduler.py:1657-1692 a Condition-based in-flight gate; llm_client.py:622-662 every `generate()` takes a token, resolving the node by `endpoint_id` first (527-605); 386, 639-652 the gate gives up after 120 s and proceeds uncapped; thread_pool.py:67-90 LLM pool of 32 by default, `PREP_LLM_POOL_SIZE` in [1, 64] | Concurrency only; no requests-per-minute or tokens-per-minute pacing. |
| Timeouts | implemented | llm_client.py:407 default 60 s, connect 30 s (885, 1340); src/prep/server.py:596, 774 600 s or 120 s by slot or task; swarm_orchestrator.py:233-250 coordinator 120 s, synthesis 180 s, worker stall 180 s, wall 1,800 s; 176-208 `compute_swarm_wall_budget` = n x average / concurrency x 1.5, clamped; group_reasoning.py:599-616 cloud and local overrides; concept_generate_swarm.py:105-106 per-worker 240 s (unused) and total 1,500 s; model_readiness.py:86-87 3 s metadata and 180 s preload | Timeouts cover whole non-streamed responses. Threads cannot be killed, so a timed-out call keeps running. |
| Streaming | missing | llm_client.py:819 `"stream": False`; 885 `requests` with `stream=False`; 1322, 1340 LM Studio the same; 66-72 `OutputMonitor`'s docstring claims streaming integration; 916-932 it runs over the buffered `resp.text` | The F-59 cloud-proxy workaround disabled streaming. The output guard cannot abort generation. |
| Structured output and repair | partial | llm_client.py:828-832 Ollama `format` json or schema; 998-1012 OpenAI `json_schema` strict only with a schema, while `json_mode` alone sends nothing; 1095-1106 Anthropic ignores `json_mode` and schema; 1243-1247 Gemini `responseMimeType`/`responseSchema`; 243-259 think-tag stripping, unclosed tags included; 296-379 a six-step JSON salvage parser; 262-293 truncated-JSON repair; batch_strategy.py:47-136 a five-strategy batch parser; llm_client.py:156-177 tolerant confidence parsing; 970-976 merge of Ollama's `thinking` field | Salvage parsing is solid. Requesting structured output is uneven, and a parse failure never triggers a re-ask. |
| Token counting | partial | `len(prompt) // 4` at about 15 sites, e.g. augmenter.py:847, cluster.py:1435, inferred_edges.py:347, group_reasoning.py:494, atlas/generator.py:249; llm_client.py:934-943 Ollama `eval_count`/`prompt_eval_count`; 1081-1085, 1170-1174, 1265-1269, 1393-1398 provider-reported usage; archeology/estimator.py:5, 18 a calibrated chars-per-token for archeology only | Real counts feed telemetry; chars/4 drives sizing. No tokenizer. |
| Context-window overflow handling | partial | context_config.py:221-237 `num_ctx` = prompt + `num_predict` + 512, clamped; 319-357 VRAM-driven scale-back; 240-267 atlas module cap; swarm_orchestrator.py:838-844, 849-1006 synthesis chunked by worker count (over 200) with a meta-synthesis; cluster.py:1460-1486 reduced-context retry; swarm_orchestrator.py:417-425 coordinator and synthesis send no `num_predict` or `num_ctx` (default 2,048 at llm_client.py:611) | Chunking counts workers, not prompt size. No compaction. |
| Prompt caching | missing | no `cache_control` anywhere in `src/prep`; llm_client.py:1105-1106 sends the Anthropic system prompt as a plain string; concept_generate_swarm.py:244-248 rebuilds the shared grounding text per worker, an ideal cacheable prefix; model_readiness.py:166-224 only Ollama `keep_alive` residency | (ledger: llm/L6) |
| Cost and token accounting | partial | token_telemetry.py:206-269 SQLite `token_usage`, recorded only inside `set_telemetry_context`; 26-30, 102-122 a module-global `_fallback_ctx`; cost_estimation.py:112-160 cost with an assumed `input_ratio = 0.8`, whose only caller is budget_enforcement.py:142; swarm_orchestrator.py:101, 1376 `worker_tokens` never incremented; api/routers/pipeline.py:2090-2105 a budget usage endpoint that always reports 0 | Tokens are recorded. Dollars are never computed on a live path. |
| Budget enforcement | partial | pipeline_budget.py:61-79 `check_allowed` returns true when no window state exists; 81-97 `record_usage` has no caller; orchestrator.py:3398-3399 and post_flight.py:279-283 consult `check_allowed`; pipeline_budget.py:142-145 read `max_minutes_per_run` as the window length; budget_enforcement.py:62-175 `check_budget` has no callers; audit_log.py:351-368 aggregate `llm_api_call` events nobody writes; swarm_orchestrator.py:176-208, 709-736 wall-time budgets | Wall-time budgets are real. Token and money budgets are inert (ledger: llm/L5, llm/new-2). |
| Cancellation | partial | swarm_orchestrator.py:666-684, 693-706, 766-791 lazy dispatch with a cancel token and `cancel_futures`; 434-441 close the zombie HTTP session on a coordinator or synthesis timeout; 1289-1326 `HoldPausedError` gives a paused result and `PipelinePausedError` is re-raised; llm_client.py:607-662 `generate()` takes no cancel token | Cancellation happens between dispatches; calls already in flight drain. |
| Telemetry | implemented | token_telemetry.py:298-340 active-request tracking with `swarm_role` and `model_slot`; llm_client.py:751-766 audit `llm_call`; swarm_orchestrator.py:1182-1194, 1364-1384 a per-swarm JSONL event log; scheduler.py:155-159 an AIMD history ring buffer; concept_generate_swarm.py:343-366 pipeline telemetry events; swarm_orchestrator.py:1389-1413 probe for `record_swarm_metrics`, which does not exist | Solid with gaps: no per-call attempt count, time to first token, request id, stop reason or cached-token split. |
| Model readiness and lifecycle (local) | implemented | model_readiness.py:227-352 Ollama status, preload and poll, skipping `:cloud` (289-294); 482-630 LM Studio load, unload and ready checks; model_awareness.py:155-246 an acquire state machine; 349-394 a single-local-model eviction heuristic; llm_client.py:1474-1513 unload through `keep_alive: 0` | Solid for local providers. The Anthropic readiness probe is broken (3.4). |
| Locality gate | implemented | model_locality.py:70-89 local means a local provider, no `:cloud` tag, and a loopback host; 132-185 preflight slot scan; llm_client.py:697-702 per-call gate; archeology/build.py:158 is the only production setter of `require_local_models`, while the pipeline uses the preflight (orchestrator.py:1270-1291) | Fails closed. |
| Input and output safety | implemented | llm_client.py:704-714 `sanitize_llm_input` strips invisible Unicode and normalises homoglyphs; 716-748 DLP redaction from `admin_policy` patterns, empty by default; 984-989 `validate_llm_output` | Best effort. |
| Settings precedence and env vars | partial | src/prep/server.py:520-600 `ui_config.llm_config` saved endpoints (url, provider, api_key) and slots; 641-662 advanced defaults, with legacy plan-tier keys stripped; llm_client.py:218-238 `pipeline_config.llm_concurrency_*` honoured only above 1; thread_pool.py:67-90 `PREP_LLM_POOL_SIZE`; swarm_orchestrator.py:313-330 `PREP_SYNTHESIS_CHUNK_MAX_WORKERS` and `_DISABLE`; scheduler.py:1538-1542 `concurrency_lock_ttl_s`; cli.py:1444-1451 the headless CLI reads `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` and `GOOGLE_API_KEY`; team_config.py:308 `admin_policy.model.require_local_models` | Settings are spread across four stores. Daemon API keys are plaintext in `ui_config` (ledger: daemon-security/S3). |

### 3.3 How the pieces fit

#### One call, start to finish

1. A pipeline stage names a task, and `TASK_TO_SLOT` maps it to a slot. If the `code` or `large` slot is not configured, the structured resolver falls back to `small`. The slot decides the endpoint, the model and the timeout.
2. `generate()` resolves the scheduler node for the endpoint, preferring an exact `endpoint_id` match, and waits up to 120 s for a gate token. If none frees, it logs a warning and proceeds without one.
3. `_generate_internal` runs the locality gate first, so a blocked cloud call never reaches the wire. It then sanitizes the prompt, applies DLP redaction if an admin policy configures patterns, and writes an `llm_call` audit event holding `num_predict` and `prompt_chars` but no token count.
4. The provider branch sends the request. Every Ollama call, cloud models included, forces `top_k` 20, `top_p` 0.95 and a repeat penalty of 1.15 over 256 tokens (806-813). On Ollama, OpenAI and Anthropic a 429 is retried twice, at 5 s and 10 s, while the gate token is still held. Each 429, 5xx or timeout feeds the AIMD controller through `_record_throughput`.
5. The response is buffered in full. Think tags are stripped, `OutputMonitor` scans the finished text, `validate_llm_output` checks it, and token usage goes to the telemetry store.
6. Callers parse JSON through the salvage chain and, for batches, the five-strategy batch parser. A parse failure degrades the result; it never triggers a re-ask.

#### How concurrency is set

The AIMD controller cuts a slot's limit by 20% on a 429, 5xx or timeout, never below `min_limit` and never above the number in flight. It grows by doubling during jumpstart and then by +1, but only when there is demand in the last 60 s. A persisted ceiling lock stops it from re-probing a known limit for 24 h. For OpenAI and Anthropic, rate-limit headers act as saturation hints, and `x-ratelimit-remaining-requests` clamps `max_concurrent` to `remaining - 2`.

For Ollama Cloud, Gemini and Kimi, `data/concurrency_limits.json` sets `auto_detect: false`. The reason recorded in the file is that Ollama Cloud silently queues requests beyond the plan's concurrency and sends neither a 429 nor rate-limit headers (ollama/ollama#15663), so there is nothing to discover from. For those providers the user's plan tier from a dropdown (Free 1, Pro 3, Max 10 for Ollama Cloud) is authoritative: the scheduler returns the tier as the effective limit, snaps to it on reconfigure, seeds at it, discards persisted ceilings, and skips the multiplicative decrease (scheduler.py:233-237, 410-431, 448-457, 1114-1122; ledger: llm/L8). Swarms are disabled at a capacity of 3 or less (scheduler.py:79-81), so a Pro-tier user never gets swarm parallelism.

#### Swarms

`SwarmOrchestrator` runs a coordinator call that plans angles, dispatches workers lazily so it can cancel them, and then runs a synthesis call that merges worker output. Above `PREP_SYNTHESIS_CHUNK_MAX_WORKERS` workers (200) the synthesis prompt is split into chunks with a meta-synthesis over them, the Phase 136 fix for synthesis prompts over 1.5M chars. Wall-time budgets, stall detection and zombie-session cleanup are well built. Four production callers use it: concept seeding, group reasoning, clustering and the atlas (concept_seeder.py:790, group_reasoning.py:602, cluster.py:1608, atlas/generator.py:1159).

Commit `8d67ff94` (2026-11-15) added a soft-hold check inside the wrapper that every coordinator and synthesis call goes through, calling `hold_paused_for_llm` and `raise_hold_paused_for_llm` without importing them. Since then each of those calls raises `NameError` in its worker thread, which the generic handler logs at WARNING and turns into `(None, 0)`. Workers are unaffected; coordinators fall back to a generic angle and synthesis to the raw worker union (ledger: llm/L1). This is C1.

The concept Generate and Validate swarms are separate runners with their own `ThreadPoolExecutor` and timeout handling, described in 3.4.

#### Budgets and accounting

The chain that should enforce token and money budgets is broken at every link. `LLMClient` records token usage into the telemetry store (llm_client.py:465-474), which is a different class from `BudgetThrottle`. `BudgetThrottle.record_usage` has no caller, so `check_allowed`, consulted before auto-chaining and deepening retriggers, always returns true. `check_budget`, the enterprise monthly cap, has no caller, and the aggregate it reads counts `llm_api_call` events, while `LLMClient` writes `llm_call` events without tokens; the only writer of `llm_api_call`, `audit_log.record_token_usage`, has no callers either. Every consumer of that aggregate, including security_health.py:501 and cost estimation, reports 0. Only wall-time budgets work.

### 3.4 Weaknesses

The first 21 rows are the LLM reader's findings in its own order; the last two come from the verifiers.

| Weakness | Severity | Maps to |
|---|---|---|
| Swarm coordinator and synthesis calls always fail with `NameError` | high; ledger critical | C1, #1 |
| Token budget throttle never accumulates usage | high; ledger medium | M17 |
| Enterprise token and cost caps are dead code reading data nobody writes | high; ledger medium | M17 |
| Retry-After ignored; linear 429 retries without jitter; `CloudRateLimitError` never raised | high; ledger medium | M14, #12, 5.3.1 |
| Swarm coordinator and synthesis calls send no `num_predict` or `num_ctx` | high; ledger medium | M16, 5.3.7 |
| Ollama Cloud concurrency is a user-picked plan tier | medium; ledger low | L19 (record as a concept); 5.6.34 |
| AIMD feedback is broadcast to every same-prefix slot and dropped under lock contention | medium | not in SUMMARY; 5.6.34 |
| A per-minute "remaining" header ratchets `max_concurrent` down | medium | not in SUMMARY |
| Token attribution uses one process-global fallback context | medium | not in SUMMARY |
| No streaming; `OutputMonitor` runs after the fact | medium | not in SUMMARY; 5.6.35 |
| Provider feature asymmetry | medium | partly L16 (prompt caching), C3 (Gemini key in URL) and M27 (the key in log lines; SUMMARY section 10, proposed); rest not in SUMMARY |
| Concept Generate and Validate swarms: broken timeouts, fixed pool, transport failures archived as REJECT | medium; ledger medium | M18; L18 (pool of 5); 5.3.2 |
| Anthropic readiness check and model listing use the wrong auth header | medium; ledger medium | M15, #12 |
| Ollama Cloud direct API with a key is unsupported | medium | not in SUMMARY |
| `model_awareness` does blocking network loads while holding its lock | medium | not in SUMMARY |
| Cloud and local classification disagree across modules | low | not in SUMMARY; 5.3.6 (locality per model) |
| Hardcoded, stale model metadata and pricing | low; ledger low | L17 (dotted ids); 5.3.6 model registry |
| Request gate fails open after 120 s; zombie workers keep slots | low | not in SUMMARY |
| Stacked retries that do not classify errors | low | not in SUMMARY; 5.3.2 typed failures |
| Swarm worker token accounting is always zero | low | not in SUMMARY |
| Global Ollama sampling options and plaintext secrets | low; plaintext part ledger medium | C3 (plaintext keys); rest not in SUMMARY |
| No prompt caching for Anthropic | ledger low | L16; 5.3.4 |
| The C1 regression shipped with tests that would have caught it | ledger medium | C1, 5.5a |

#### Swarm coordinator and synthesis calls always fail with `NameError`

Severity high in the reader's rating, critical in the ledger's (llm/L1). Maps to C1, fix-first #1.

`swarm_orchestrator.py:27` imports only `HoldAwareMixin` and `HoldPausedError` from `prep.services.pipeline.holds`. The bare calls to `hold_paused_for_llm` and `raise_hold_paused_for_llm` at lines 407-408, inside `_generate_and_capture`, therefore raise `NameError` on every call; the functions exist at holds.py:159 and :96, and an AST check found no other binding, nested import or star import in the module. The `NameError` is not a `HoldPausedError`, so the `except` at 443-451 logs "[Swarm/%s] LLM call raised" at WARNING with a traceback and returns `(None, 0)`. The ledger corrected two details of the reader's claim: the failure is logged, not silent, and fan-out workers are unaffected, because the only callers of `_llm_call_with_timeout` are `_coordinate` (478) and `_synthesize_single` (1095), which chunked synthesis also uses. `execute()` calls `_coordinate` unconditionally, so this is the normal path for all four production swarm users. Workers get the generic "standard architectural analysis" angle, synthesis returns the raw worker union, cross-group synthesis and generated questions are lost, and the hold check the commit was meant to add never runs. History: `b6b6ef1cc` removed the function-local imports when it folded the wrappers into `HoldAwareMixin`, and `8d67ff94` added the bare calls without restoring an import. For a Claude Code user the effect is weaker concepts and atlas content behind `prep`. Daemon logs since the commit show no swarm runs, so the evidence is static only.

#### Token budget throttle never accumulates usage

Severity high in the reader's rating, medium in the ledger's (llm/L5). Maps to M17.

`BudgetThrottle.check_allowed` gates auto-chaining and deepening retriggers (orchestrator.py:3398-3399, post_flight.py:279-283). `record_usage` has no caller in `src/prep`; the only `record_usage` call, llm_client.py:471, goes to the telemetry store. With no window state, `check_allowed` always returns true (pipeline_budget.py:61-79) and `get_usage` always reports 0. The user-facing `pipeline_config.budgets` setting does nothing, and `max_minutes_per_run` is misread as the sliding-window length (142-145). A user who sets a budget expecting it to cap spend gets no cap.

#### Enterprise token and cost caps are dead code reading data nobody writes

Severity high in the reader's rating, medium in the ledger's (llm/L5, llm/new-2). Maps to M17.

`check_budget` (budget_enforcement.py:62-175) has no callers. Even if it ran, `audit_log.get_token_usage` aggregates `event_type = "llm_api_call"` with a top-level `tokens` field (audit_log.py:351-368), while `LLMClient` records `llm_call` before the request, with no tokens and with its fields nested under `metadata` (llm_client.py:751-766). Renaming the event type alone would not fix it. The EA-H5 limits and the USD cap can never fire. The cost path also assumes an 80/20 input/output split (cost_estimation.py:112-128) although real splits are available.

#### Retry-After ignored; linear 429 retries without jitter; `CloudRateLimitError` never raised

Severity high in the reader's rating, medium in the ledger's (llm/L2). Maps to M14, fix-first #12, and the retry helper in 5.3.1.

The Ollama, OpenAI and Anthropic branches retry a 429 twice after `5 * (attempt + 1)` seconds (llm_client.py:883-900, 1029-1056, 1119-1146). No branch reads `Retry-After`, and with no jitter, N swarm workers that hit a limit together retry together. The sleeps happen while the request-gate token is held, so a throttled call also blocks a concurrency slot. A 5xx only feeds AIMD and raises; timeouts re-raise at once. Azure, Google and LM Studio post once with no retry and send no throughput feedback. `CloudRateLimitError`, whose docstring says the orchestrator catches it, is never raised or caught, and the discovery adapters' docstrings claim retry-after support they do not implement (openai_discovery.py:8, 51-56). Transient provider trouble therefore turns into failed items, archived concepts (see the Validate swarm below) or degraded summaries.

#### Swarm coordinator and synthesis calls send no `num_predict` or `num_ctx`

Severity high in the reader's rating, medium in the ledger's (llm/L4). Maps to M16 and 5.3.7; chunking by prompt size is 5.6.9.

`_llm_call_with_timeout` submits `generate(prompt, system, json_mode=True, temperature, think=False)` (swarm_orchestrator.py:415-422), so `generate()` uses its defaults, `num_predict = 2048` and no `num_ctx` (llm_client.py:607-618). On Ollama, the effective `num_predict` is exactly 2,048 and the server's default context applies, so a long local prompt is truncated. Anthropic gets `max_tokens = 2048`. Coordinator and synthesis output (deduplicate all worker concepts, produce 3-5 global concepts and 5-8 questions across up to 200 workers per chunk) is capped at about 2,048 tokens; the truncated-JSON repair only partly helps. Chunking triggers on worker count, not prompt size (838-844), although CLAUDE.md documents synthesis prompts over 1.5M chars. The docstring at 366-372 acknowledges the 2,048 budget. C1 masks this today, because every such call already fails.

#### Ollama Cloud concurrency is a user-picked plan tier

Severity medium in the reader's rating, low in the ledger's (llm/L8). Maps to L19, which says to record it as a concept rather than fix it; 5.6.34's latency adapter would change the decision and waits on it.

The reader read this as a violation of the project rule that cloud concurrency is discovered, never hardcoded. The verifier found it deliberate and documented (Phase A 8, Phase 136 Part 14): the tier is user-picked from a data file, not a code constant, and Ollama Cloud gives no signal to discover from. It is still in tension with the guidance that plan tiers are illustrative only. Two side effects matter: swarms are disabled at capacity 3 or below, so the Pro tier never swarms, and the tier numbers appear in design comments (llm_client.py:395-398).

#### AIMD feedback is broadcast to every same-prefix slot and dropped under lock contention

Severity medium; not re-verified. Not in SUMMARY; opportunity 5.6.34 routes the signals.

`LLMClient` gates on its own `endpoint_id` node (llm_client.py:556-562), but `record_throughput_for_provider` applies each signal to every slot whose id starts with `cloud:` or `local:` (scheduler.py:1029-1046). A 429 from an OpenRouter endpoint therefore backs off the Ollama Cloud and Anthropic slots too. The lock is taken non-blocking, a fix for the F-74 deadlock with dashboard polling, and the method returns when the lock is busy, so 429 and timeout signals are lost exactly when the dashboard is being watched.

#### A per-minute "remaining" header ratchets `max_concurrent` down

Severity medium; not re-verified. Not in SUMMARY.

`x-ratelimit-remaining-requests` is a per-minute budget, but the scheduler treats it as a concurrency ceiling and lowers `max_concurrent` to `remaining - 2` with no restore path except `configure_node` (scheduler.py:1092-1099). A burst late in a rate-limit window can pin an OpenAI or Anthropic slot at 1 for the rest of the daemon's life. The OpenAI adapter takes the optimistic maximum remaining ratio and the Anthropic adapter the worst, the minimum (openai_discovery.py:76-79, anthropic_discovery.py:83-85).

#### Token attribution uses one process-global fallback context

Severity medium; not re-verified. Not in SUMMARY.

Worker threads, which do not inherit context variables under Python 3.11's `ThreadPoolExecutor`, read the module-global `_fallback_ctx` (token_telemetry.py:26-30, 102-122). Concurrent projects overwrite it, and when one finishes it sets the global to `None`, so the other project's worker tokens are dropped or charged to the wrong project (236-242). `get_batch_concurrency` uses the same fallback to pick the calling project for fair-share (batch_profiles.py:357-367), so concurrency can be allocated to the wrong project too.

#### No streaming; `OutputMonitor` runs after the fact

Severity medium; not re-verified. Not in SUMMARY; opportunity 5.6.35.

All providers use `stream=False`, a workaround for the F-59 cloud-proxy hang. `OutputMonitor`, documented as streaming-integrated (llm_client.py:66-72), scans the fully buffered body (916-932), so it cannot stop a repetition loop, save tokens or bound wall time. Timeouts cover the whole response, which is why the large slot needs 600 s.

#### Provider feature asymmetry

Severity medium; not re-verified as a whole. Partly L16 (no Anthropic prompt caching), partly C3 (the Gemini key in a URL) and partly 08's proposed M27 (the key reaching log lines), which SUMMARY section 10 lists as proposed; the rest is not in SUMMARY.

The same `generate()` contract gives different guarantees per provider. OpenAI never sends `max_tokens`, so `num_predict` is ignored, and `json_mode` without a schema sends no `response_format` (llm_client.py:998-1012). Anthropic ignores `json_mode` and schemas and sends `system` as a string (1095-1106). LM Studio ignores `json_mode` (1318-1324). Azure and Google have no 429 loop and no throughput feedback (1214-1216). The Gemini key goes in the URL query (1256-1258), and `raise_for_status` messages include the full URL, so a Gemini error writes the key into any log line that formats the exception (ledger: daemon-security/S3).

#### Concept Generate and Validate swarms: broken timeouts, fixed pool, transport failures archived as REJECT

Severity medium (ledger: llm/L9, llm/L8). Maps to M18 and L18 (pool of 5); the pool redesign is in 5.3.2.

Both runners iterate `as_completed(..., timeout=total_timeout_s)` inside `with ThreadPoolExecutor(...)` (concept_generate_swarm.py:270, concept_validate_swarm.py:131). On timeout a `TimeoutError` escapes the loop and the `with` exit calls `shutdown(wait=True)`, so the timeout neither bounds wall time, since the exit waits for every worker, nor keeps results: all finished Generate candidates and Validate verdicts are discarded, because Validate saves only after the loop. The stage-level handler logs this as non-fatal (workers/__init__.py:1808-1819). `per_worker_timeout_s` is passed and unused (`noqa: ARG001` at concept_generate_swarm.py:378 and concept_validate_swarm.py:208). In Validate, any worker exception, an `HTTPError` after the two 429 retries, a network error, a timeout, or a parse failure, sets the verdict to `None`, which maps to REJECT with status `archived`, and the result is saved (147-152). A transient provider fault therefore archives concepts as hallucinations, and they stop appearing in `prep_concepts` results. Validate's pool is fixed at `DEFAULT_MAX_PARALLEL_WORKERS = 5` (:46) and the only caller does not override it, so a Max-tier user (10) still validates five at a time. The Generate docstring claims it reuses the scheduler budget, but its pool size is `len(scopes)` (concept_generate_swarm.py:15-19).

#### Anthropic readiness check and model listing use the wrong auth header

Severity medium (ledger: llm/L3, llm/new-1). Maps to M15, fix-first #12.

For Anthropic, `model_readiness.get_model_status` sends `Authorization: Bearer` to `{url}/v1/models` with no `x-api-key` or `anthropic-version` (model_readiness.py:657-666), gets a 401, and reports "Cannot reach anthropic endpoint". `/api/llm/proxy/models` (llm.py:1296-1304) and the `/api/llm/proxy/test` else-branch (1552-1561) send Bearer too, and both skip the `/v1` auto-append for Anthropic, so with the UI's suggested base URL `https://api.anthropic.com` they request `/models`, the wrong path. A user who works around that by entering `.../v1` breaks `generate`, which builds `{url}/v1/messages`. `/api/llm/proxy/test-model` has no Anthropic branch and returns `success: false` with an empty message. The correct headers are already used in `llm_client.generate` (1108-1113), `is_available` (1453-1458) and endpoint_probe.py:177-178. The setup flow for an Anthropic key is broken from end to end, even though generation itself would work.

#### Ollama Cloud direct API with a key is unsupported

Severity medium; not re-verified. Not in SUMMARY.

The Ollama branch posts with no `Authorization` header (llm_client.py:816-836, 885), so Ollama Cloud works only through a locally signed-in Ollama daemon proxying `:cloud` models. A headless or CI daemon cannot target ollama.com with an API key, although Ollama Cloud is the primary LLM target.

#### `model_awareness` does blocking network loads while holding its lock

Severity medium; not re-verified. Not in SUMMARY.

`release()` calls `_try_restore_evicted()` inside `with self._lock` (model_awareness.py:260-299), and that method runs the model-ready load, with up to 120 s of network I/O (541-603), despite a comment at 572 saying the restore happens outside the lock. Every `acquire()` and `status()` call stalls meanwhile.

#### Cloud and local classification disagree across modules

Severity low; not re-verified. Not in SUMMARY; the model registry in 5.3.6 records locality once per model.

At least five classifiers exist: `llm_client._CLOUD_PROVIDERS` (46-61), `model_awareness.CLOUD_PROVIDERS`, which adds openai-compatible (:24), `scheduler.CLOUD_PROVIDERS`, which adds azure-openai (:92), the batch_profiles regex families (233-279), and `team_config._LOCAL_PROVIDERS`. `_is_cloud_endpoint` misses openai-compatible and Azure, so OpenRouter or Azure swarms get local timeouts and wall budgets (group_reasoning.py:586-616). `model_awareness` treats Ollama `:cloud` models as manageable local models, so its make-room eviction step can evict a real local model; its `:cloud` branch at 471-478 is dead.

#### Hardcoded, stale model metadata and pricing

Severity low (ledger: llm/L7). Maps to L17 (dotted ids) and the single model registry in 5.3.6.

Sizing knows eight Qwen models and gives every other model, cloud ones included, 262K context and 20 GB (context_config.py:41-74, 236, 278). A VRAM-detection subprocess runs on every `compute_optimal_settings` call that is not handed a VRAM figure (80-120, 301-302). Pricing ids such as `claude-4.6-sonnet` do not match the Anthropic id format the repo itself uses (cost_estimation.py:35-37, 58-79). The batch_profiles regexes write `\\.` inside raw strings (168-176), which matches a literal backslash followed by any character, not a dot. The ledger narrowed the reader's claim: on openai-compatible endpoints, dotted ids such as `anthropic/claude-opus-4.5`, `anthropic/claude-sonnet-4.6` and `claude-opus-4.5` fall through to the catch-all rule and become COMPACT instead of LARGE, while native hyphenated Anthropic ids classify correctly and `claude-3.5-sonnet` still lands on STANDARD. The effect is smaller batches than the model could take, not a failure.

#### Request gate fails open after 120 s; zombie workers keep slots

Severity low; not re-verified. Not in SUMMARY.

When no slot frees within 120 s, `generate()` proceeds without a token (llm_client.py:386, 636-652). Combined with 429 sleeps held inside the gate, and wall-cap or stall aborts that cancel futures but leave threads running (`pool.shutdown(wait=False)`, swarm_orchestrator.py:711-736, 792-793), effective concurrency can exceed the configured cap, which is the condition the gate exists to prevent.

#### Stacked retries that do not classify errors

Severity low; not re-verified. Not in SUMMARY; the typed failures in 5.3.2 address it.

The augmenter retries any exception twice, 400, 401 and parse errors included, on top of the client's own 429 retries, for up to nine HTTP attempts per item (augmenter.py:834-883). Batch errors are classified by substring matching on `str(e)` (488-512).

#### Swarm worker token accounting is always zero

Severity low; not re-verified. Not in SUMMARY.

`SwarmStats.worker_tokens` is emitted and never incremented (swarm_orchestrator.py:101, 1376), because `worker_fn` returns only text (group_reasoning.py:893). `record_swarm_metrics` is probed through `getattr` and does not exist (1389-1413).

#### Global Ollama sampling options and plaintext secrets

Severity low in the reader's rating; the plaintext part is medium in the ledger's (daemon-security/S3, daemon-security/new-2). The plaintext keys belong to C3; the sampling options are not in SUMMARY.

Every Ollama call, cloud models included, forces `top_k` 20, `top_p` 0.95 and `repeat_penalty` 1.15 over 256 tokens (llm_client.py:806-813); a repeat penalty may distort JSON output. API keys are read from `ui_config` (src/prep/server.py:598-600) and stored in plaintext twice, in `ui_config.json` and in the settings SQLite database, both mode 0644 in a 0755 directory on the review machine, with no keychain use found. `GET /global/config` and `GET /settings` return them, which is part of why C3 is critical.

#### No prompt caching for Anthropic

Severity low (ledger: llm/L6). Maps to L16 and 5.3.4.

There is no `cache_control` anywhere in `src/prep`, and the Anthropic payload sends `system` as a plain string and a single user message (llm_client.py:1095-1106). The concept Generate swarm rebuilds the same grounding text for every worker (concept_generate_swarm.py:244-248), which is the prefix caching would pay for. This costs money and latency for Anthropic BYOK users; it is not a correctness bug, and Ollama Cloud is the primary target.

#### The C1 regression shipped with tests that would have caught it

Severity medium (ledger: llm/new-3). Maps to C1 and the static gate in 5.5a.

Commit `8d67ff94` reports 239 hold and pause tests and 183 orchestrator-area tests run. Yet `tests/test_swarm_orchestrator.py` `test_coordinator_produces_plan` (:75), `test_synthesis_produces_cross_group_insights` (:218) and `test_full_swarm_happy_path` (:272) go through the real `_llm_call_with_timeout` with a mocked LLM, and no conftest injects the names, so they must fail at this commit. The verifiers did not run them, under their read-only rules. Neither ruff `F821` nor mypy, both of which flag undefined names, gates commits.

### 3.5 Extension points

OCC files appear below only as design references. None of the OCC pieces named is wired into OCC's own request path, and nothing from OCC's `v2/src` may be copied: its entry point declares a decompilation basis that covers the whole package (`v2/src/index.mjs:6`), the `optimize/` router and store included, so any piece SourcePrep adopts is reimplemented from a description only ([02_PROVENANCE.md](02_PROVENANCE.md)).

| Where | What plugs in | Serves |
|---|---|---|
| swarm_orchestrator.py:24-28 | Import `hold_paused_for_llm` and `raise_hold_paused_for_llm` from `prep.services.pipeline.holds`, or call through `self`, and add a test that does not mock the seam. | C1, #1 |
| llm_client.py:883-900, 1029-1056, 1119-1146; `CloudRateLimitError` at 25-43 | One retry helper for every branch: retry 408, 409, 429, 5xx and connection errors; honour `Retry-After` in seconds or HTTP-date; exponential backoff with full jitter; release the gate token while sleeping; raise `CloudRateLimitError` with `retry_after` when exhausted and have the orchestrator catch it; return typed failures instead of `(None, 0)`. OCC's `v2/src/core/rate-limiter.mjs:29-70` shows the logic but has no importer in OCC's source. | M14, #12, 5.3.1; typed failures 5.3.2 |
| swarm_orchestrator.py:349-425 `_llm_call_with_timeout` | Accept and pass `num_predict` and `num_ctx`, sized through `context_config.compute_optimal_settings`, and chunk synthesis by an estimated prompt-token budget instead of worker count. | M16, 5.3.7; chunking 5.6.9 |
| llm_client.py:1095-1106; concept_generate_swarm.py:244-248 | Prompt caching: send the Anthropic `system` as blocks with `cache_control` on the shared grounding prefix, and order every swarm prompt as stable prefix then per-worker suffix, which also helps Ollama's KV reuse. OCC's `toCacheBlocks` and cache stats are unwired stubs. | L16; 5.3.4 |
| llm_client.py:460-479 `_record_telemetry` | One accounting sink: also call `pipeline_budget.budget.record_usage` and write an `llm_api_call` audit event with top-level tokens, provider, model and stage, so `BudgetThrottle` and `check_budget` go live; use the real prompt and completion split for cost. Or delete the dead modules and the UI that claims enforcement. | M17, 5.3.3 |
| services/pipeline/discovery/__init__.py:38-41 | More adapters: openai-compatible hosts (`x-ratelimit-*`), Gemini (reactive 429 plus Retry-After), and a latency adapter for Ollama Cloud from `total_duration` minus eval time, which llm_client.py:950-956 already computes. | L19 (tier authority stays a product decision); 5.6.34 |
| scheduler.py:983-1046 | Route AIMD signals to the node `LLMClient` resolved by `endpoint_id`, and queue signals rather than drop them when the lock is busy. | not in SUMMARY; 5.6.34 |
| context_config.py:66-74, 221-237; api/routers/llm.py:1213-1248, 1314-1317, 1364-1366 | A persisted model-metadata registry fed by the provider probes the UI already makes, used by `compute_num_ctx` and batch-profile selection instead of hardcoded tables. | 5.3.6 |
| llm_client.py:607-618 `generate` signature | A cancel token or deadline, and `stream=True` for local providers so `OutputMonitor` can abort live; keep the buffered path for `:cloud` proxies (F-59). | not in SUMMARY; 5.6.35 |
| src/prep/server.py:665-747 `TASK_TO_SLOT`, `_resolve_structured_task` | Escalate at runtime on verified failures only (a JSON parse failure, a validation rejection, a `length` stop): small to large, or local to cloud where policy allows. OCC's cost cascade (v2/src/optimize/router.mjs:115-190, cascade.mjs:64-100) is OCC's own opt-in invention, judges success by "the call did not throw", and wires `decide()` but not `escalate()`; SUMMARY section 6 lists it as a pattern to avoid. | section 6 (escalate on verified failures only); 5.6.12 |
| augmenter.py:847, cluster.py:1435, inferred_edges.py:347, group_reasoning.py:494, atlas/generator.py:249 | One prompt-token estimator calibrated per model from observed `prompt_eval_count` per char, generalising `archeology/estimator.py`. OCC offers nothing better: its context manager is also chars/4. | not in SUMMARY; 5.6.9 |
| concept_generate_swarm.py:261; concept_validate_swarm.py:118-151; workers/__init__.py:1784 | Manage the pool by hand: `wait(..., timeout)`, keep done futures, cancel pending ones, `shutdown(wait=False, cancel_futures=True)`; enforce per-worker timeouts; treat transport errors as "unvalidated" and keep those concepts in triage; size the Validate pool from the scheduler's effective limit. | M18, L18; 5.3.2 |
| model_readiness.py:657-666; api/routers/llm.py:1296-1304, 1552-1561, test-model | An Anthropic branch at all four sites with `x-api-key`, `anthropic-version: 2023-06-01` and `/v1` normalisation, through one header builder shared with `llm_client` and endpoint_probe. | M15, #12 |

## 4. Questions the baseline left open

The three readers recorded 31 open questions. Verification answered several; [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md) tracks the ones that remain across the whole review, and each row names the entry in 12 that now holds the question. In the table, A- and B-numbers refer to the client-contract cluster of the ledger (for example A12 is ledger: client-contract/A12); the A-claims were checked against the official Claude Code documentation, the B-claims against SourcePrep's audit database.

| Question | Where it stands |
|---|---|
| What `clientInfo.name` does current Claude Code send? | Answered from the audit log: the CLI sends `claude-code`, the Desktop Code tab `local-agent-mode-prep (via mcp-remote X)`, and a second Desktop identity `claude-ai (via mcp-remote 0.16.6)`, which comes through the same Desktop `prep` entry and is not a claude.ai web connector (ledger: client-contract/B1-B3; 03 CC-61, CC-63; Q97). The docs do not state it (A18). The Code-tab identification is corroborated by the review's own tool calls, which are audited under `local-agent-mode-prep`. That name is sent the verbose text, so the compact instructions seen in the Code-tab review sessions came from another connection; which one is still open (Q25). |
| Does current Claude Code declare `roots` and answer `roots/list`? | It answers `roots/list` in every session type with the launch directory plus every directory granted through `--add-dir`, `/add-dir` or `additionalDirectories`, and sends `notifications/roots/list_changed` when that set changes (ledger: client-contract/A12; Q77). The docs page does not name the `roots` capability, so what the client declares in `initialize` is not stated there; on the Desktop path the Code-tab identity declares `capabilities.roots` (03 CC-10). Whether mcp-remote relays server-to-client requests on the Desktop path is partly answered (Q24). |
| Does current Claude Code show `isError` content to the model? | Answered (Q1): Claude receives the text of an `isError: true` result as the tool's error message, keeping only the first and last 5,000 chars of text over about 11,000 (`mcp.md`, "MCP output limits and warnings"). The 0.2.9 bundle dropped it. How a JSON-RPC `error` response reaches the model is not documented. |
| What output cap and per-call timeout does Claude Code apply? | Answered (Q78, Q79): text results over 50,000 chars from a tool with no declared limit go to a file whatever their token count, and `_meta["anthropic/maxResultSizeChars"]` raises a tool's threshold up to a hard ceiling of 500,000 chars (A3, A4); `MAX_MCP_OUTPUT_TOKENS` sets a default maximum of 25,000 tokens, and the transcript viewer warns above a fixed 10,000 tokens; idle timeouts are 300 s for HTTP and SSE and 1,800 s for stdio, reset by progress, with calls moving to the background after 120 s (A14, A15). |
| What is the MCP connect timeout, and can a cold Python start exceed it? | Partly answered (Q8): the startup timeout `MCP_TIMEOUT` defaults to 30,000 ms and MCP startup does not block the session. Only a server-level `alwaysLoad: true` in the user's config holds startup, capped at the 5 s connect timeout; the per-tool `_meta` key does not. A first HTTP or SSE connect is retried up to 3 times on transient errors (A16); a stdio first connect is not retried. A cold-start measurement of `prep mcp` from an external volume was not made. |
| Is there a per-server opt-out of ToolSearch deferral? | Yes, `_meta["anthropic/alwaysLoad"]` per tool, overridable by the user's server config (A2; Q81). |
| Does Claude Code honour `SessionStart` and PreToolUse `additionalContext`? | Yes for both, nested in `hookSpecificOutput`, capped at 10,000 chars per string; `PostCompact` cannot inject (A7, A8, A9; Q86, Q87). At launch `SessionStart` runs only `command` and `mcp_tool` handlers, and skips the `mcp_tool` ones (Q139). |
| Can a plugin bundle MCP servers and hooks? | Yes (A19; Q91). The plugin tool-name form is documented on the MCP page as `mcp__plugin_<plugin-name>_<server-name>__<tool-name>`, with characters outside `A-Z`, `a-z`, `0-9`, `_` and `-` replaced by `_`; hook matchers written against the bare server key never fire for a plugin-bundled server. The ledger's check of other pages did not find it (A20; Q9). |
| Does Claude Code read `AGENTS.md` natively? | Yes, from v2.1.277, only when no `CLAUDE.md` exists in the tree (A22; Q85). |
| Project-scope MCP file and key; skill frontmatter key? | `.mcp.json` with `mcpServers`, or `~/.claude.json` through `claude mcp add` (distribution/D1; Q84); skills are `<name>/SKILL.md` with `allowed-tools` (completeness/N4; client-contract/A21; Q92). |
| Does Claude Code use `readOnlyHint` for plan mode or permissions? | The docs give it no effect on prompts or plan mode (A10), and a harness check is still open (Q2). They give it two other effects. A `readOnlyHint` tool runs in parallel with other read-only calls (A10; Q80). And a call to a `readOnlyHint` or `idempotentHint` tool that was pending when a connection closed can be repeated once, on a new connection, for HTTP servers and claude.ai connectors only (`mcp.md`, "Mark tools that are safe to call twice"; Q3), which does not reach today's stdio wrapper or the mcp-remote Desktop path and will reach SourcePrep once 5.1d serves Streamable HTTP. Separately, the page describes one retry of a tool call that gets a 401 or 403 when a `headersHelper` is configured. |
| Does Claude Code surface MCP prompts as slash commands? | Yes, as `/mcp__prep__<name>`, with arguments split on spaces (SUMMARY section 3; Q94). How it handles prompt arguments, completions and malformed prompt results is open (Q114). |
| Why does the `[tip: Call prep]` footer keep firing? | Answered: parallel calls, reconnects and failed `prep` calls (ledger: mcp-output/O5; Q105). |
| Why did a `prep_search` return "Error:" with an empty body? | Partly answered (Q39). Sixteen context-mode `prep_search` calls failed in the review window, after 35 to 91 s; ten took 60 to 81 s, which fits the empty-message -32603 after two 30 s read timeouts (ledger: mcp-protocol/P8), and six do not and were not traced. Which call produced the bare "Error:" was not established, and the link to the client display was not checked. Why the searches are slow is Q119. |
| Why do ToolSearch-loaded schemas show `number` where `mcp_tools.py` says `integer`? | Partly answered. The code declares `integer` (ledger: mcp-output/O6). A different daemon build is ruled out: the daemon runs the main checkout, whose `mcp_tools.py` (last changed `6c070c68`, 2026-09-15) declares `integer` at :50, :125 and :130, and no version since the package rename declared `number` ([03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md) CC-19). The loaded schemas also carry a draft-07 `$schema`, list properties alphabetically and drop empty `required` arrays (`prep` declares `"required": []` at mcp_tools.py:91), so a converter between the daemon and the model re-serialises them; whether it is mcp-remote, the host or the client is open (Q40). |
| How do clients react to a 2024-11-05 answer when they asked for a newer version? | Partly answered (Q7). Both Desktop identities request `2025-11-25` and keep working after SourcePrep answers `2024-11-05`; the CLI's request and the effect of echoing the client's version are open. |
| Under the daemon, can the loopback handlers stall or deadlock while an MCP handler does synchronous I/O? | Partly answered (Q38). The MCP server's loopback calls go through `httpx.AsyncClient` (server.py:390-396), so they cannot deadlock by waiting on the same loop. A stall can still come from synchronous work on the loop, such as the reads in 1.4 ("Blocking I/O on the event loop"), or from heavy synchronous work in an async daemon endpoint; neither was measured. |
| Does `GET /projects/{id}/files` return `{"files": [str]}` as completion expects? | No (Q106). It returns `{"path": ..., "tree": [...]}` (api/routers/projects/files.py:300), so file-path completion always returns nothing; SUMMARY section 4.4 lists this under L3. |
| Do the swarm tests fail at this commit? | They must, by reading (ledger: llm/L1, llm/new-3); not run under the read-only rules. The fix commit `c3f74e66`, on local `main` and not on `origin/main` or this branch, reports nine swarm tests failing before it (Q29). |
| Are saved API keys encrypted anywhere? | No: plaintext in `ui_config.json` and the settings database, both 0644 (ledger: daemon-security/S3, daemon-security/new-2; Q104). |
| Does Ollama Cloud return 429 or Retry-After, and honour `num_ctx` and `num_predict` for `:cloud` models? Is its 16K output cap real? | Open (Q43, Q44). concurrency_limits.json says it silently queues; llm_client.py:395-398 comments assume a 429 on a full queue. |
| Does any production path configure a cloud slot with `max_concurrent = 0`, the "Auto" sentinel, given `configure_node` clamps to at least 1 (scheduler.py:378)? | Open (Q41). |
| Is reading `_provider_supports_auto_detect` under the scheduler lock on every backoff a measurable contention source? | Parked (Q42). The premise was wrong: the calls at scheduler.py:387, 410, 449, 479 and 537 all sit inside `configure_node` under its lock (377), so they run on reconfiguration, not on every backoff. Whether the lock is held at the throughput and ceiling call sites (1166, 1390, 1523) was not traced, and no profile exists. |
| Does real Claude Code use 80% auto-compaction, micro-compaction and ephemeral `cache_control` on the static system prefix, as OCC's ADR-001:129-132 and ADR-002:58-60 assert? | Partly answered (Q17). The docs describe compaction as summarisation: automatic compaction works like `/compact`, replacing the conversation with a structured summary in which old tool results, MCP results included, are summarised with the rest, at a threshold that depends on the model and can be set with `/autocompact` (`context-window.md`). They describe no cutting of results to their first characters, which is what OCC's micro-compaction does. The 80% figure, the per-model thresholds and caching of the system prefix were not checked; the OCC claims are parked as Q47. How OCC's own code compacts and caches is in [04_OCC_ARCHITECTURE_CORE.md](04_OCC_ARCHITECTURE_CORE.md). |
| Do the A2A and Paperclip REST paths need the Serve-over-MCP gate? | Open; a product decision, not a code question (Q70). |
| What config formats do Codex, Windsurf and Qwen Code use? | Open (Q46). |
