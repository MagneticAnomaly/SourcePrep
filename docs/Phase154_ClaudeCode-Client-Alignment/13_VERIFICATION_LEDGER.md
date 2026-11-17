# Verification ledger

Reference record of every claim the second research wave tried to refute, with the verifier's verdict, the corrected statement, and the evidence it read. Generated from the raw output of workflow run `wf_382effa5-567` (nine refute-by-default verifiers, run against commit `24e7bac9`). The text under "What is true" is the verifier's corrected claim, lightly normalised; nothing was rewritten by hand. Line numbers refer to `24e7bac9` and may drift.

Verdict meanings: `confirmed` means the claim held as stated; `partially` means the core held but a detail (line, count, mechanism or scope) was wrong, and the corrected claim is the one to use; `refuted` means the claim was false; `unverifiable` means the verifier could not find primary evidence either way. The client-contract cluster's A-claims were checked against official Claude Code documentation; its B-claims against SourcePrep's own audit database, read-only.

## Totals

| Cluster | Confirmed | Partially | Refuted | Unverifiable | New findings |
|---|---|---|---|---|---|
| [mcp-protocol](#cluster-mcp-protocol) | 7 | 1 | 0 | 0 | 4 |
| [mcp-output](#cluster-mcp-output) | 4 | 4 | 0 | 0 | 4 |
| [distribution](#cluster-distribution) | 7 | 1 | 0 | 0 | 2 |
| [llm](#cluster-llm) | 8 | 1 | 0 | 0 | 3 |
| [indexing](#cluster-indexing) | 7 | 1 | 0 | 0 | 2 |
| [daemon-security](#cluster-daemon-security) | 2 | 3 | 0 | 0 | 3 |
| [client-contract](#cluster-client-contract) | 17 | 6 | 1 | 5 | 4 |
| [occ-portability](#cluster-occ-portability) | 11 | 8 | 0 | 0 | 6 |
| [completeness](#cluster-completeness) | 12 | 0 | 0 | 0 | 0 |
| **All** | **75** | **25** | **1** | **5** | **28** |

## Errata

The entries after this section are the verifiers' output as generated, and they are not edited. Documents written later in this phase re-read the code, the OCC checkout, the local logs and databases, and the Claude Code docs, and found the errors listed below; two rows also complete or replace a fix sketch (daemon-security/S3, completeness/N6). Each row was checked again while this section was compiled, against the source at `24e7bac9` (its `src/` and `engine/` trees are identical to `fb00de1f`), the OCC checkout, the local logs and databases, the `mcp-remote` build in the npx cache, or the docs. Candidates that did not hold up were left out. Where an entry and this table disagree, use the table, and cite the entry together with its row here. The Source column names the document that found the error; "This section" marks errors found while compiling it. Line numbers in SourcePrep files are as of `24e7bac9`; OCC line numbers refer to the local checkout.

| Entry | Ledger says | Correct | Source |
|---|---|---|---|
| Header (line 3); indexing, daemon-security and completeness dogfood notes; llm/L5; indexing/I1; indexing/I2 | The verifiers ran against `24e7bac9`, and `5864bc6e` is "the same commit as pensive-mahavira". L5 puts the budget gate at `orchestrator.py:3399` (evidence `3398-3399`), I1 puts `_CODE_GLOBS` at `orchestrator.py:4229-4233`, and I2 puts the CodeIndex trigger at `orchestrator.py:3308-3309` (evidence `3302-3309`). | The three dogfood notes say their verifiers read `5864bc6e`, and L5's line matches that commit too. `5864bc6e` is two commits before `24e7bac9`, the commit the header names and the parent of this branch's review commit `fb00de1f`. The two differ in four source files (`api/routers/pipeline.py`, `services/pipeline/orchestrator.py`, `recovery.py`, `state_machine.py`), two tests and three docs (`git diff --stat 5864bc6e 24e7bac9`). A hunk near `orchestrator.py:2970` removes one line, so each cited `orchestrator.py` line moves up by one: at `24e7bac9` the `check_allowed` gate is at 3398, `_CODE_GLOBS` at 4228-4232 and the trigger at 3307-3308 (block 3301-3308). The ledger's one citation into `api/routers/pipeline.py` (720-721) sits before that file's changes, and it cites no line in `recovery.py`, `state_machine.py` or the two tests. | This section |
| mcp-protocol/new-2 | Pointer step at `server.py:853-861`. | `server.py:856-864`, from `for pp in pointer_paths:` to `return pid`. Lines 852-854 add `PREP_WORKSPACE` to the pointer paths. | 08_DEFECTS_MEDIUM_LOW.md (M2) |
| mcp-output/O3 (verifier notes); client-contract/A10 | O3: "readOnly/idempotent calls are retried once on a dropped HTTP connection, so action='verify' can start a duplicate audit run." A10: "The retry-once-on-closed-connection behaviour was not found in the pages read", and its notes call the retry claim unverifiable. | Documented, though it does not reach SourcePrep's current transports. The section "Mark tools that are safe to call twice" in mcp.md says Claude Code can repeat a call that was pending when a connection closed, once and on a new connection, for a tool whose `tools/list` annotations set `idempotentHint` or `readOnlyHint` to `true`, and only to an HTTP server or a claude.ai connector. A call it does not repeat can fail with "connection closed before the tool call was answered". The same section says `readOnlyHint` tools also run in parallel with other read-only calls, the half of the rule A10 did find. The section sits near the end of a 157 KB page, and the summarising fetches missed it; this row first called the retry unverified for that reason. SourcePrep is outside that scope today: the CLI runs the stdio wrapper, and the Desktop path goes through `mcp-remote`, which the client runs as a stdio server. It will apply once SourcePrep serves Streamable HTTP (SUMMARY 5.1d). `prep_audit` is annotated `readOnlyHint` and `idempotentHint` true and its `action='verify'` starts an audit run, so M6's rule stands: never mark a writing tool read-only or idempotent. A second duplicate path exists today, on SourcePrep's side: `_api_post` goes through `_request_with_retry`, which retries a POST once after a `ReadTimeout` (mcp-protocol/P6), and `action='verify'` POSTs `/projects/{id}/audit` (`server.py:3137-3138`). | 12_OPEN_QUESTIONS.md (Q3); 08_DEFECTS_MEDIUM_LOW.md (M6); this section (code.claude.com/docs/en/mcp.md, raw text fetched 2026-11-17) |
| mcp-output/new-2; mcp-output/O2; mcp-output dogfood notes | new-2: "Since 2026-09-21, every recorded tool call has come from clientInfo.name 'local-agent-mode-prep (via mcp-remote X)'." O2 calls these sessions the ones "which make all recent tool calls". O2 also says "This session received the compact variant", and the dogfood notes take that to show "the current client name matched 'claude'". | Overstated. After `claude-code`'s last call (2026-09-21 03:16:33), the audit log holds 661 `local-agent-mode-prep` calls, 78 `antigravity-client` calls (the last on 2026-11-01) and 22 `rmcp` calls (the last on 2026-11-09), which agrees with client-contract/B4. `local-agent-mode-prep` is the only Claude-family name with calls since that date. Recounted from `audit_log.db` read with `immutable=1`; the data ends at 2026-11-17 10:13 local (15:13 UTC). The compact variant goes only to a client name containing `claude` or `gemini` (`server.py:234-236`), and `local-agent-mode-prep` is sent the verbose one. Yet the review's own tool calls were not made under a matching name: all 42 calls the same read holds from the review window (15:02:07 to 15:13:43 UTC on 2026-11-17) are under `local-agent-mode-prep (via mcp-remote 0.16.6)`, and 11 finds all 145 in the window under it when the write-ahead log is read too. So the instructions the model saw came from a different connection from the one its calls used, and the dogfood note's "current client name" is that other connection's. Which connection it is stays open; 03's CC-63 names the paired `claude-ai (via mcp-remote 0.16.6)` connection and the user-scope stdio `prep` entry as the candidates (12_OPEN_QUESTIONS.md, Q25). | 08_DEFECTS_MEDIUM_LOW.md (M1); 03_CLIENT_CONTRACT.md (CC-61, CC-63); 11_DOGFOOD_FINDINGS.md (Telemetry for the review window); 12_OPEN_QUESTIONS.md (Q25) |
| distribution/D4 | `_best_project_match` prefix scoring at `server.py:615-616`. | `server.py:625-626` (`elif check.startswith(p_path + "/"):` and `score = 1000 + len(p_path)`). Lines 615-616 skip entries that have no id or path. | 03_CLIENT_CONTRACT.md (CC-10); 06_SOURCEPREP_BASELINE.md; 09_OPPORTUNITIES.md (5.1a) |
| indexing/I3 | First-importer resolution at `prep-graph/src/lib.rs:529`. | `lib.rs:533`, where `ext_importers.get(ext_id)` takes the first importer and hands it to `try_resolve_import` (call at 531). Line 529 closes the `rewrites.contains_key` skip. The claim as checked had the right line (~533). | 08_DEFECTS_MEDIUM_LOW.md (M20) |
| indexing/I6 | The `prep` handler `tool_context` at `server.py:1342-1560`. | `tool_context` is a coalescing wrapper at `server.py:1241-1310`, and its body, `_tool_context_impl`, runs from 1312 to 1630. Lines 1342-1560 are the part the verifier read. The finding holds. | 08_DEFECTS_MEDIUM_LOW.md (M23) |
| daemon-security/S3 | Fix location: the Gemini key at `llm_client.py:1255-1256`. The evidence cites `1234-1256` for `params={'key':...}` and `raise_for_status`. | The URL is at `llm_client.py:1256`, `params = {"key": self.api_key}` at 1257, the POST at 1258 and `resp.raise_for_status()` at 1259. Line 1255 is blank. The health-check key at 1460 is cited correctly. | 07_DEFECTS_CRITICAL_HIGH.md (C3); 08_DEFECTS_MEDIUM_LOW.md (M27) |
| daemon-security/S3 (evidence) | The redirect and error-message behaviour was read from `requests 2.32.3`. | The main checkout's `.venv` has `requests` 2.33.1. Its `rebuild_auth` still deletes only `Authorization` (`sessions.py:283-301`), and `raise_for_status` still puts the URL in the message (`models.py:1019`, `1024`), so the conclusion holds. | 07_DEFECTS_CRITICAL_HIGH.md (C3) |
| daemon-security/S3 (fix sketch) | "Install a logging.Filter that scrubs key=..., sk-..., AIza... and similar patterns", with no placement given. | Placement decides whether the filter works. Python consults a logger's own filters only for records logged through that logger, not for records that propagate up from child loggers such as `prep.core.llm_client`, so a filter on the root or the `prep` logger misses them. Put the filter on every handler that receives `prep.*` records: the root stream handler from `logging.basicConfig` (`src/prep/server.py:38`), the `BroadcastLogHandler` that broadcasts log records over SSE (`src/prep/server.py:54-64`), and the per-run DEBUG `FileHandler` that `PipelineFileLogger.start_run` attaches to the `prep` logger (`src/prep/services/pipeline_logger.py:83-94`). Or install the scrub once through `logging.setLogRecordFactory`, which also covers handlers added later. | 07_DEFECTS_CRITICAL_HIGH.md (C3, layer 5); 08_DEFECTS_MEDIUM_LOW.md (M27) |
| daemon-security/new-3 | `/proxy/models`, `/proxy/test` and `/proxy/test-model` "make the daemon fetch a caller-supplied URL". | There are four proxy routes, counting `/proxy/cloud-models` (`llm.py:1440`), and each calls the guard `is_safe_url` (`llm.py:162-198`, called at 1254, 1455, 1517 and 1612). The guard does not stop the attack. `provider` comes from the caller, and `LLMProxyRequest` defaults it to `"ollama"` (`llm.py:237`). For `ollama` and `lm-studio` the guard accepts any http or https URL except the literal hosts `169.254.169.254` and `metadata.google.internal` (177-182). `requests` follows redirects by default, and the redirect target is not checked again. `/api/llm/model-status` (1576) takes a caller URL and calls no guard; `/llm/test` (1170) calls none either, but it fetches only the configured `ollama_url`. The finding stands. | 07_DEFECTS_CRITICAL_HIGH.md (C3, the LLM proxy section); 05_OCC_ARCHITECTURE_PLATFORM.md (the SSRF check section) |
| client-contract/A12 (verifier notes) | "Verified from a fetched summary, not raw text." | The mcp.md text, as checked for this section, says Claude Code answers `roots/list` with the session's launch directory plus every directory granted through `--add-dir`, `/add-dir` or `additionalDirectories`, and sends `notifications/roots/list_changed` when that set changes. The page does not name a "roots capability". The elicitation half of the entry was not checked again. | This section (code.claude.com/docs/en/mcp.md) |
| client-contract/A20 | `unverifiable`: the form `mcp__plugin_<plugin>_<server>__<tool>` "was not found in the pages read". | Documented. mcp.md gives the full form as `mcp__plugin_<plugin-name>_<server-name>__<tool-name>`, with characters outside A-Z, a-z, 0-9, `_` and `-` replaced by `_`. The same page says hook matchers written against the bare server key, such as `mcp__database-tools__.*`, never fire for a plugin-bundled server. | This section (code.claude.com/docs/en/mcp.md) |
| client-contract/B1; client-contract/new-3 | The `claude-code` version "is not recorded anywhere retained"; versions for historical calls "cannot be recovered". | True only of the audit database and the daemon logs. The stdio proxy's log in the main checkout (`.sourceprep/logs/mcp-stdio.log` and its rotations `.1` to `.3`, 2026-08-20 to 2026-11-17) records a version at each connection: 668 connections, 611 of them `claude-code` (2.1.221 to 2.1.325), 24 `rmcp` (3.0.0 to 3.2.0) and 33 `codex-mcp-client` (0.150.0-alpha.8). The `claude-code` connections between the first and last audited `claude-code` calls (2026-09-06 02:29 to 2026-09-21 03:16) show 2.1.259 to 2.1.278. The log records connections, not calls, and every repo whose MCP config runs this checkout's `prep-mcp-wrapper.sh` writes to it, so it cannot tie a version to a given audit row. | 03_CLIENT_CONTRACT.md (CC-62) |
| client-contract/B2 (evidence) | "53 log lines across launchagent logs" name `local-agent-mode-prep`. | Not reproducible. The launchagent directory holds 28 "MCP client detected" lines with that name, 27 in the per-run `daemon_*.log` files and one copy in `history.log`, all with mcp-remote 0.16.6; the name appears on no other line. Recounted on 2026-11-17 while compiling this section; the files start on 2026-11-14. mcp-output/O2 and new-2 counted 26 such lines and 11 `claude-ai` lines in `daemon_2026111*.log` alone. The same files now give 27 and 11, because the current run log is still being written. client-contract/B3's count of 12 `claude-ai` lines across all the logs stands. | 03_CLIENT_CONTRACT.md (CC-61); 08_DEFECTS_MEDIUM_LOW.md (M1) |
| client-contract/B5 | The roots DEBUG log line is at `server.py:3398-3405`. | Lines 3398-3410 are the block that reads `params["roots"]`. The `logger.debug("Workspace roots from client: ...")` call is at 3429-3430, after the `rootUri` and `workspaceFolders` blocks. The stdio proxy's log, which does keep `prep.mcp.server` DEBUG lines, has no "Workspace roots from client" line in its 668 connections, so no stdio connection logged any roots either. | 12_OPEN_QUESTIONS.md (Q98); 03_CLIENT_CONTRACT.md (CC-10) |
| client-contract/new-1; client-contract/B2 (fix location) | new-1: `_build_instructions` "checks only 'claude'/'gemini' (server.py:33-37)". B2's fix location lists `server.py:161-191, 33-37`. | `server.py:33-37` is the end of the import block and the `logger` line (35). The check is inside `_build_instructions` (224-255): line 232 lower-cases the client name and lines 234-236 test it for `claude` or `gemini`. | 03_CLIENT_CONTRACT.md (CC-09); 08_DEFECTS_MEDIUM_LOW.md (M1); 12_OPEN_QUESTIONS.md |
| client-contract/new-1 | "the tier (server.py:181-184) follow[s] the base value". | Lines 181-184 open `_base_budget_for_client` (181-191). The tier sent to the daemon comes from `_get_context_tier` (214-222), which passes the base budget to `tier_from_budget`. | This section; 08_DEFECTS_MEDIUM_LOW.md (M1) cites 214-222 |
| client-contract/B2; client-contract/new-1 | B2: the "(via mcp-remote X)" suffix is part of the logged name, and "which component appends it is not established". new-1: "Per the project memory note, these bridge sessions are the Desktop Code tab". | `mcp-remote` appends the suffix. Its proxy rewrites `clientInfo.name` in the `initialize` it forwards to the daemon, adding ` (via mcp-remote <version>)`. The npx cache holds the line twice: `dist/chunk-UZ6Y4QJH.js:32463`, which the installed 0.15.2 `proxy.js` imports, and `dist/chunk-MKB2ICYW.js:38525` in the same directory, a chunk left from a 0.16.6 build (`version2 = "0.16.6"` at 37512), the version the current detection lines name. The name is the Desktop Code tab's, and that no longer rests only on the memory note: this review ran in Code-tab sessions, and its own tool calls are audited under `local-agent-mode-prep (via mcp-remote 0.16.6)` (see the mcp-output/new-2 row). What stays open is which connection supplied the compact instructions those sessions received (Q25). | 03_CLIENT_CONTRACT.md (CC-61, CC-63); 12_OPEN_QUESTIONS.md (Q25); this section |
| occ-portability/X2 | "only HOME is isolated" in `scripts/package-e2e.mjs`. | Line 18 builds the child environment from scratch: it carries over only `PATH` from the parent, points both `HOME` and `USERPROFILE` at the temporary home, and (18-20) points `npm_config_userconfig` at an empty npmrc. The script still sets no `CLAUDE_CONFIG_DIR` and has no `count_tokens` endpoint. | 02_PROVENANCE.md (release and test tooling) |
| occ-portability/X13 | "The header says 'recent 3 turns', but the default is 5 (line 14)." | No mismatch. Header line 6 gives five turns for micro-compaction, which matches `STALE_TOOL_RESULT_TURNS = 5` (14). Line 7's "recent 3 turns" describes full compaction, whose `keepRecent` default of six messages the `compact()` docstring equates with about three turns (121, 124). The entry's point about units stands: a turn is counted per user-role message, and tool results arrive as user-role messages (`agent-loop.mjs:267`), so with tool calls in play six kept messages can hold fewer than three of the user's own prompts. | 02_PROVENANCE.md (v2/src modules); 04_OCC_ARCHITECTURE_CORE.md (Micro-compaction) |
| occ-portability/X14 | The router and store are "OCC-original (DRACO/metaharness) ... and it is MIT. Porting with an MIT notice is legally low-risk but not worth it." | Reimplement from description only. The two files carry no marker of their own, and their headers describe OCC's own self-optimisation layer, but `v2/src/index.mjs:6` ("Based on ruDevolution decompilation of Claude Code v2.1.91") is the package entry point and puts all of `v2/src` under the decompilation umbrella (occ-portability/PROV); `index.mjs` itself loads the layer (`:49`, `:134-136`). A DCO sign-off therefore cannot cover a port, whatever the headers say about where the layer came from. The entry's other conclusion stands: the code is not worth porting in any case. | 02_PROVENANCE.md (Where first-wave notes are superseded); this section |
| occ-portability/TESTS | 617 assertion call sites "across 60 section() blocks". | There are 59 `section()` calls. The 60th match of `section(` is the helper's own definition at `v2/test/test.mjs:65`. | 02_PROVENANCE.md (the "1,008 unit tests" section) |
| completeness/N6 | "Prep context in the conversation is lost at compaction"; "SessionStart supports the 'compact' and 'resume' sources"; fix sketch: SessionStart matcher `startup\|resume\|compact`. | SessionStart's matcher takes five documented sources, `startup`, `resume`, `clear`, `compact` and `fork` (`hooks.md:296`). `fork` fires for a new session forked from an existing one: `--fork-session` with `--resume` or `--continue`, the `/fork` background copy, `/branch`, or a conversation moved to the background (`hooks.md:1295`). The standing decision is to match all five, `startup\|resume\|clear\|compact\|fork` (omitting the matcher is equivalent), because after `/clear` and in a forked session the model lacks SourcePrep's context just as it does after compaction. Compaction, automatic or `/compact`, replaces the conversation with a structured summary: context that hooks added earlier and old tool results are summarised with the rest of the conversation, so prep context survives only as far as the summary keeps it, and SessionStart hooks that match `compact` run and add their output to the compacted context (`context-window.md`, "What survives compaction"). PostCompact still cannot add context (client-contract/A9). | README.md (standing decision 4); 12_OPEN_QUESTIONS.md (Q17); this section (code.claude.com/docs/en/hooks.md, context-window.md) |

## Cluster: mcp-protocol

MCP protocol conformance of the SourcePrep server: stdio loop, roots, transports, retries, errors.

### mcp-protocol/P1: confirmed

Severity: medium. Fix effort: S.

Claim as checked:

> src/prep/mcp/transport.py stdio loop: the JSON parse-error branch imports PARSE_ERROR from .errors (prep/mcp/errors.py), which does not define it, so one malformed JSON line raises ImportError and ends the stdio loop (server dies). Separately, MCPServer.handle_request calls request.get(...) before its try block, so a JSON-RPC batch (a list) raises AttributeError and also exits the loop. Check whether any outer handler catches and continues.

What is true:

transport.py:95 does `from .errors import PARSE_ERROR` inside the JSONDecodeError handler. errors.py (lines 1-62) defines no PARSE_ERROR; it exists only at server.py:70 and mcp_direct.py:34. So one malformed stdin line raises ImportError. The outer `except Exception` (transport.py:113-115) catches it, logs 'Error in stdio loop' and leaves the while loop, and the finally block (116-118) closes the server. No handler catches it and keeps reading, so the stdio server process exits (mcp_server.py:75-84). Separately, MCPServer.handle_request calls request.get(...) at server.py:5007-5009, before its try at 5017. A JSON array (batch) or any non-object JSON value raises AttributeError at transport.py:104 and hits the same exit path. On the daemon /mcp/sse path the same AttributeError is only logged inside process() (mcp_sse.py:170-176), so the server survives but never answers. The bug dates from commit 901ba225e5 (2026-03-10).

Evidence read:

- `src/prep/mcp/transport.py:91-102`
- `src/prep/mcp/transport.py:104`
- `src/prep/mcp/transport.py:111-118`
- `src/prep/mcp/errors.py:1-62`
- `src/prep/mcp/server.py:70`
- `src/prep/mcp/server.py:5005-5017`
- `src/prep/mcp_server.py:68-84`
- `src/prep/api/routers/mcp_sse.py:170-176`

Fix location: src/prep/mcp/transport.py:95; src/prep/mcp/server.py:5005-5009

Fix sketch: Import PARSE_ERROR from .server, or move it into errors.py. At the top of handle_request, return an INVALID_REQUEST (-32600) error when the request is not a dict, or wrap the stdio dispatch in a per-message try/except that writes an error and keeps reading.

Verifier notes: Well-behaved clients such as Claude Code do not send malformed lines or batches, and the negotiated version 2024-11-05 has no batching. So the crash needs a buggy or hostile client, but when it happens it kills the whole stdio server.

### mcp-protocol/P2: confirmed

Severity: medium. Fix effort: M.

Claim as checked:

> run_stdio awaits each handle_request before reading the next line, so requests are fully serial (no parallel calls; a ping or notifications/cancelled cannot be read during a call); handle_request ignores every notification except notifications/initialized.

What is true:

run_stdio awaits server.handle_request(request) (transport.py:104) before it reads the next stdin line (transport.py:82). On the stdio transport, requests run one at a time: parallel tools/call requests queue up, and a ping or notifications/cancelled is not read until the current call finishes. handle_request returns None for every message without an id (server.py:5011-5015); even notifications/initialized is just `pass`. No code anywhere handles notifications/cancelled. This is stdio only: the daemon-hosted SSE path (mcp_sse.py:178) and the standalone HTTP path (transport.py:244) start each message as its own asyncio task and do run calls concurrently, though they also ignore cancellation.

Evidence read:

- `src/prep/mcp/transport.py:80-109`
- `src/prep/mcp/server.py:5011-5015`
- `src/prep/mcp/server.py:5036-5037`
- `src/prep/api/routers/mcp_sse.py:170-179`
- `src/prep/mcp/transport.py:236-245`

Fix location: src/prep/mcp/transport.py:run_stdio; src/prep/mcp/server.py:handle_request

Fix sketch: In run_stdio, start each request as a task (writes to stdout are already line-atomic through _safe_write_stdout, or guard them with a lock). Keep a map from request id to task, and cancel the task when notifications/cancelled arrives.

### mcp-protocol/P3: confirmed

Severity: medium. Fix effort: S.

Claim as checked:

> handle_resources_read (server.py ~3570-3600) resolves the project inside a broad try/except and falls back to the project id from the URI, so ProjectNotServedError is swallowed and the content of a project whose "Serve over MCP" is off is returned anyway. Check whether any later step (daemon endpoint) re-enforces the gate.

What is true:

handle_resources_read (server.py:3564) calls `await self._resolve_project_id(override=project_id_from_uri)` inside `try/except Exception: project_id = project_id_from_uri` (server.py:3585-3588). ProjectNotServedError is an MCPError and therefore an Exception subclass (errors.py:54), so it is swallowed and the resource is read with the id from the URI anyway. The resource generators (_resource_structure/atlas/modules/audit/concepts/focus/health and _read_collaboration_resource) call daemon GET endpoints directly with no gate. The daemon does not re-enforce Serve-over-MCP: the comment at project_helpers.py:262-268 says the toggle is 'exposure only', and no API router checks for 'inactive'. Only require_project_writable blocks, and only for 'locked'. In practice the leak needs a URI with the real id: resources/list for a project that is not served falls back to prep://default/... (server.py:3483-3486), and reading 'default' fails. But prep_projects lists the ids of projects that are turned off, so an agent can build the URI.

Evidence read:

- `src/prep/mcp/server.py:3584-3588`
- `src/prep/mcp/server.py:3596-3632`
- `src/prep/mcp/server.py:3640-3672`
- `src/prep/mcp/server.py:735-777`
- `src/prep/mcp/server.py:779-793`
- `src/prep/mcp/server.py:3483-3486`
- `src/prep/mcp/errors.py:54-62`
- `src/prep/services/project_helpers.py:262-282`
- `src/prep/api/routers/projects/crud.py:45-60`

Fix location: src/prep/mcp/server.py:3585-3588 (also 3483-3486, 3548-3551)

Fix sketch: Catch only ProjectNotFoundError/ProjectSelectionAmbiguousError in the fallback and let ProjectNotServedError propagate as a JSON-RPC error. Alternatively, call _require_served(project_id) after the fallback.

### mcp-protocol/P4: confirmed

Severity: low. Fix effort: S.

Claim as checked:

> The standalone HTTP transport's TrustedOriginMiddleware (transport.py ~121-140) accepts any Origin that startswith 'http://localhost' or 'http://127.0.0.1', so 'http://localhost.evil.com' passes. The daemon-hosted /mcp/sse (src/prep/api/routers/mcp_sse.py) checks Origin only on GET, not on POST /mcp/message.

What is true:

Both facts hold. TrustedOriginMiddleware (transport.py:121-140) allows any Origin that is in the exact list or that matches `startswith('http://localhost')` / `startswith('http://127.0.0.1')` (line 136), so 'http://localhost.evil.com' and 'http://127.0.0.1.evil.tld' pass. The daemon's mcp_sse.py checks Origin only on GET /mcp/sse (lines 94-98, hostname whitelist through urlparse, which is correct); POST /mcp/message (154-179) has no Origin check. The incremental impact is small. (a) The standalone HTTP transport is opt-in (`prep mcp --transport http`, cli.py:710). (b) The standalone app has no CORS headers, so a cross-origin page cannot read the SSE stream to learn the sessionId. (c) POST /mcp/message needs a uuid4 sessionId that is exposed only on the GET stream. The real weakness sits elsewhere (see new findings): neither app validates the Host header, which is the actual DNS-rebinding defense.

Evidence read:

- `src/prep/mcp/transport.py:121-140`
- `src/prep/mcp/transport.py:160-168`
- `src/prep/api/routers/mcp_sse.py:83-98`
- `src/prep/api/routers/mcp_sse.py:154-179`
- `src/prep/cli.py:703-718`

Fix location: src/prep/mcp/transport.py:136; src/prep/api/routers/mcp_sse.py:154

Fix sketch: Reuse mcp_sse._origin_allowed (urlparse hostname in {localhost,127.0.0.1,::1}) in TrustedOriginMiddleware, apply the same check on POST /mcp/message, and add Host-header validation to both.

### mcp-protocol/P5: confirmed

Severity: low. Fix effort: S.

Claim as checked:

> initialize always returns protocolVersion "2024-11-05" whatever the client requests (constant ~server.py:66, used ~3443) although a comment cites spec 2025-11-25; capabilities advertise tools/resources/prompts listChanged:true but no */list_changed notification is ever sent; notifications/resources/updated is sent although resources.subscribe is false; completion/complete is handled but the completions capability is not advertised, and completion values are dicts not strings.

What is true:

MCP_PROTOCOL_VERSION = '2024-11-05' (server.py:66) sits under a header comment that says 'spec 2025-11-25' (server.py:64). handle_initialize returns that constant without reading params['protocolVersion'] (server.py:3442-3443), and no code anywhere reads the client's protocolVersion. Capabilities advertise tools/resources/prompts listChanged:true and resources subscribe:false (3444-3448). No */list_changed notification is sent anywhere in src/prep. notifications/resources/updated is emitted by notify_resource_changed (server.py:407-424), which _check_atlas_signal calls (server.py:383) from tool_context (server.py:1346), even though subscribe is false and there is no resources/subscribe handler. completion/complete is routed (server.py:5034-5035), but no 'completions' capability is advertised. Completion values are dicts like {'value': f} (server.py:4294, 4307, 4322) where the spec requires string[]. The result also includes the 'instructions' field, which is not part of 2024-11-05.

Evidence read:

- `src/prep/mcp/server.py:64-66`
- `src/prep/mcp/server.py:3442-3448`
- `src/prep/mcp/server.py:383`
- `src/prep/mcp/server.py:407-424`
- `src/prep/mcp/server.py:1346`
- `src/prep/mcp/server.py:4268-4327`
- `src/prep/mcp/server.py:5034-5035`

Fix location: src/prep/mcp/server.py:3442-3448, 4280-4327

Fix sketch: Echo the client's protocolVersion when it is supported, otherwise return the latest supported version. Set listChanged:false unless the server emits list_changed notifications. Stop sending resources/updated, or advertise subscribe and implement resources/subscribe. Advertise completions:{} and return plain strings in values.

### mcp-protocol/P6: confirmed

Severity: low. Fix effort: S.

Claim as checked:

> _is_stale_connection_error (server.py ~470-483) treats ReadTimeout as a stale pool and the request helper retries once (~485-531) for every HTTP method, including non-idempotent POSTs such as observation save, concept save and audit triggers, which can duplicate writes.

What is true:

_is_stale_connection_error (server.py:470-483) returns True for any httpx.TransportError except ConnectError. That covers ReadTimeout, WriteTimeout, PoolTimeout, ReadError and RemoteProtocolError, and the docstring names ReadTimeout explicitly. _request_with_retry (server.py:485-531) retries once on that condition for every method: GET, POST and PATCH. The client timeout is 30s (server.py:395). After a ReadTimeout on a POST the daemon may already have committed the write, so the retry can duplicate it. Affected POSTs: /observations save (server.py:2032), /concepts save (server.py:2289), concept question answer (2217), /audit triggers (2466, 3137) and /projects auto-register (673). A slow read path such as /context also takes 60s before it fails.

Evidence read:

- `src/prep/mcp/server.py:395`
- `src/prep/mcp/server.py:470-483`
- `src/prep/mcp/server.py:485-531`
- `src/prep/mcp/server.py:565-571`
- `src/prep/mcp/server.py:2032`
- `src/prep/mcp/server.py:2217-2220`
- `src/prep/mcp/server.py:2289-2291`
- `src/prep/mcp/server.py:2466`
- `src/prep/mcp/server.py:3137-3142`
- `src/prep/mcp/server.py:673-680`

Fix location: src/prep/mcp/server.py:470-531

Fix sketch: Retry only GET, or only errors raised before the request was sent (RemoteProtocolError/ReadError on a reused connection). Exclude httpx.TimeoutException for POST and PATCH, or send an idempotency key that the daemon dedupes.

### mcp-protocol/P7: partially

Severity: medium. Fix effort: M.

Claim as checked:

> Roots: handle_initialize reads roots only from non-spec initialize params (params.roots / rootUri / rootPath / workspaceFolders, ~3396-3427); the server never sends a roots/list request and handle_request has no path for responses to server-initiated requests (a message with id and no method -> MethodNotFound). The daemon-hosted SSE path constructs MCPServer with use_process_cwd=False (mcp_sse.py ~68-80). Project resolution (~795-964) therefore ends in PROJECT_SELECTION_AMBIGUOUS for daemon-hosted sessions whenever more than one project is registered, and the "single registered project" shortcut counts projects that are not served.

What is true:

Mostly true, with caveats. handle_initialize reads roots only from params.roots, rootUri/rootPath and workspaceFolders (server.py:3396-3427). Its comment says 'MCP spec: roots array in params', which is wrong: the spec has the server send a roots/list request. The string roots/list does not appear anywhere in src/prep, and handle_request treats a message with an id and no method as method '' and raises MethodNotFoundError (server.py:5007, 5039). The daemon SSE path builds MCPServer with use_process_cwd=False and project_id=None (mcp_sse.py:68-80), so cwd becomes '/' (server.py:842). For a daemon-hosted session the pointer step, auto-register, the initialize-roots step and the cwd steps then all come up empty. Resolution ends in PROJECT_SELECTION_AMBIGUOUS (server.py:950-967) when more than one project is active or inactive, BUT only if none of these hold: the tool call passes project_id; the call passes working_dir (accepted only by prep and prep_search, mcp_tools.py:62, 165; prep_impact, prep_audit, prep_observe and prep_concepts lack it); the client sends the non-spec roots; or the daemon's own PREP_WORKSPACE/PREP_PROJECT env is set (server.py:848-851, 927-936). The single-project shortcut (server.py:938-942) counts `projects`, which is filtered to activity_status in ('active','inactive') (server.py:874-878). 'inactive' means Serve over MCP is off, so a project that is turned off defeats the shortcut: one served project plus one off project gives AMBIGUOUS, not the served one. Locked projects are excluded from the count.

Evidence read:

- `src/prep/mcp/server.py:3396-3427`
- `src/prep/mcp/server.py:5005-5039`
- `src/prep/api/routers/mcp_sse.py:68-80`
- `src/prep/mcp/server.py:832-851`
- `src/prep/mcp/server.py:869-878`
- `src/prep/mcp/server.py:910-942`
- `src/prep/mcp/server.py:944-967`
- `src/prep/mcp_tools.py:62`
- `src/prep/mcp_tools.py:165`

Fix location: src/prep/mcp/server.py:handle_initialize/handle_request/_resolve_project_id_unchecked

Fix sketch: If clientCapabilities.roots is present, send roots/list after notifications/initialized (and on notifications/roots/list_changed). Route responses (id and no method) to a pending-request map. Count only served ('active') projects in the single-project shortcut. Add working_dir to all core tools.

Verifier notes: The error is actionable (it lists ids and tells the agent to retry with project_id), so this degrades the feature rather than blocking it. I did not verify whether Claude Code declares the roots capability.

### mcp-protocol/P8: confirmed

Severity: low. Fix effort: S.

Claim as checked:

> Error model: the rate-limit error (~server.py:4342-4345) passes constructor args in the wrong order so the wire error code is a string; unexpected exceptions whose str() is empty become JSON-RPC -32603 with an empty message (~5053-5058), which would explain a client seeing just "Error:".

What is true:

_check_rate_limit raises MCPError(-32000, 'Rate limit exceeded: ...') (server.py:4341-4344), but the signature is MCPError(message, code) (errors.py:8). The result is code='Rate limit exceeded: 120 calls per 60s' (a string) and message='-32000'. It runs before handle_tools_call's try (server.py:4447) and is not a DaemonError/InvalidParamsError, so handle_request serializes {'code': <str>, 'message': '-32000'} (server.py:5047-5052). Exceptions outside (DaemonUnavailableError, DaemonError, InvalidParamsError) escape handle_tools_call (server.py:4980-4985), and handle_request maps them to INTERNAL_ERROR with message str(e) (server.py:5053-5058). An empty message really happens: an httpx.ReadTimeout on the retried attempt is not wrapped by _api_* (server.py:553-578). It comes from anyio's bare `raise TimeoutError` (.venv anyio/_core/_tasks.py:127), which httpcore maps to ReadTimeout(exc) (httpcore/_exceptions.py:8-15) and httpx re-raises as mapped_exc(str(exc)) == ''. So after two 30s timeouts the client gets -32603 with an empty message. The link to a client showing just 'Error:' is plausible but was not checked against the client.

Evidence read:

- `src/prep/mcp/errors.py:6-11`
- `src/prep/mcp/server.py:4333-4345`
- `src/prep/mcp/server.py:4447`
- `src/prep/mcp/server.py:4980-4985`
- `src/prep/mcp/server.py:5047-5058`
- `src/prep/mcp/server.py:553-578`
- `/Volumes/4TB-BAD/HumanAI/CoDRAG/.venv/lib/python3.11/site-packages/anyio/_core/_tasks.py:127`
- `/Volumes/4TB-BAD/HumanAI/CoDRAG/.venv/lib/python3.11/site-packages/httpcore/_exceptions.py:8-15`
- `/Volumes/4TB-BAD/HumanAI/CoDRAG/.venv/lib/python3.11/site-packages/httpcore/_backends/anyio.py:27-33`

Fix location: src/prep/mcp/server.py:4341-4344, 5053-5058, 485-531

Fix sketch: Use MCPError(msg, code=-32000) and have the client see the rate limit as an isError tool result. In handle_request fall back to f'{type(e).__name__}: {e}' or repr(e) when str(e) is empty. Wrap httpx.TimeoutException in _request_with_retry as DaemonError('Daemon timed out after 30s on <path>') so it becomes an isError tool result.

### mcp-protocol: new findings raised by the verifier

#### mcp-protocol/new-1: Daemon and both MCP HTTP transports do not validate the Host header, so DNS rebinding is possible when PREP_DAEMON_TOKEN is unset

Severity: medium. Fix effort: S.

The daemon adds only CORSMiddleware and an IPC-token check that is a no-op when PREP_DAEMON_TOKEN is unset (server.py:217-251). Only the Tauri wrapper sets the token (dashboard/src-tauri/src/main.rs:111); `prep serve` and the launchagent watchdog (scripts/daemon_watchdog.sh:80) do not, and security_health.py:262-265 rates this only 'warn'. CORS does not reject simple or same-origin requests. After DNS rebinding the attacker page is same-origin, so its REST calls are processed and readable. Per the Fetch spec a same-origin GET carries no Origin header, so _origin_allowed(None) returns True (mcp_sse.py:88-89), and the GET-only Origin check on /mcp/sse probably does not stop rebinding either. I inferred the browser Origin behavior and did not test it. A Host allowlist (TrustedHostMiddleware with 127.0.0.1/localhost/[::1]) is the missing control.

- `src/prep/server.py:213-251`
- `src/prep/dashboard/src-tauri/src/main.rs:111`
- `scripts/daemon_watchdog.sh:80`
- `src/prep/core/security_health.py:250-266`
- `src/prep/api/routers/mcp_sse.py:83-98`

#### mcp-protocol/new-2: A relative working_dir is resolved against the daemon's cwd in daemon-hosted sessions and can route to the wrong project

Severity: low. Fix effort: S.

_resolve_project_id_unchecked resolves working_dir with Path(...).expanduser().resolve() (server.py:836), and resolve() joins a relative path onto the process cwd. The tool schema suggests a relative example ('src/prep/services', mcp_tools.py:62-69). In daemon-hosted SSE sessions use_process_cwd=False was set precisely so the daemon's cwd is not used (mcp_sse.py:71-75), but a relative working_dir puts it back: if that directory exists under the daemon's cwd, the call routes to the project the daemon was launched in (pointer step server.py:853-861, or best-match step 917-923).

- `src/prep/mcp/server.py:834-840`
- `src/prep/mcp/server.py:853-861`
- `src/prep/mcp/server.py:917-923`
- `src/prep/mcp_tools.py:62-69`
- `src/prep/api/routers/mcp_sse.py:68-80`

#### mcp-protocol/new-3: _get_project_path_sync ignores project_id and use_process_cwd, so atlas-signal checks and resources/updated target the wrong path

Severity: low. Fix effort: S.

_get_project_path_sync returns initialize_roots[0] or Path.cwd() whatever project_id it is given and whatever use_process_cwd is set to (server.py:319-332). _check_atlas_signal (server.py:334-389) uses it to find .sourceprep/atlas_updated.signal and then emits resources/updated for prep://{project_id}/... In daemon-hosted sessions it therefore checks the daemon's cwd. With an explicit project_id override in stdio mode it checks the client's cwd. Either way it can miss real atlas updates or send notifications for the wrong project.

- `src/prep/mcp/server.py:319-332`
- `src/prep/mcp/server.py:334-389`
- `src/prep/mcp/server.py:1346`

#### mcp-protocol/new-4: MethodNotFoundError message is double-prefixed

Severity: low. Fix effort: S.

handle_request raises MethodNotFoundError(f'Unknown method: {method}') (server.py:5039), and the constructor prefixes 'Method not found: ' again (errors.py:15-16). The wire message reads 'Method not found: Unknown method: x'. The same applies to unknown tools (server.py:4945).

- `src/prep/mcp/server.py:5039`
- `src/prep/mcp/server.py:4945`
- `src/prep/mcp/errors.py:14-16`

### mcp-protocol: dogfood notes from the verifier

- Did not call SourcePrep MCP tools in this verification. The read-only verifier constraints and primary-source reading were enough, and prep_observe save would be a write.

## Cluster: mcp-output

What SourcePrep returns to agents: budgets, instructions, annotations, front-matter, schemas, prompts, citations.

### mcp-output/O1: partially

Severity: low. Fix effort: S.

Claim as checked:

> Output size vs Claude Code: _CLIENT_BUDGETS (src/prep/mcp/server.py ~139-222) gives any clientInfo.name containing "claude" a 50,000-char budget and the first call a 1.5x boost (capped by MAX_CONTEXT_CHARS 80,000), so the first prep call for Claude Code can target ~75,000 chars. Handler-level additions after the daemon's budget (role atlas, architecture, concepts, L2 observations, archeology L0, alerts, ~1474-1629; prep_search concept hints / coverage / confidence lines ~1134-1198) can push the final text beyond max_chars, and there is no final handler-level cap. Given the docs fact that results over 50,000 chars are persisted to a file, compute the realistic maximum final text for the first prep call and for prep_search at default max_chars, and say whether Claude Code would file-persist it. Also check whether any tool sets _meta["anthropic/maxResultSizeChars"].

What is true:

The budget mechanics are as claimed: a clientInfo.name containing 'claude' gets 50,000, and while _prep_called is False the budget is int(50,000*1.5)=75,000 (capped at MAX_CONTEXT_CHARS 80,000). That 75,000 is sent to the daemon as max_chars. After the daemon returns, the prep handler appends more sections and never re-caps the final text (server.py:4971-4980). Those sections are: role atlas up to max(4000, budget/10)=5,000 when a role is passed or inferred from task; architecture up to 1,500; a ~150-350 char concepts line; the L2 section when working_dir is set (up to 5 untruncated observations plus 5 concepts at 120 chars); archeology L0 up to 3,000; and up to 3 alerts. The theoretical ceiling for the first prep call is about 85K without working_dir and about 95K with it, which would be file-persisted under the 50K rule. The realistic size is much smaller, because the daemon's ambient assembly never fills its budget: tier 1 allows only hub_count=10 single-chunk hubs, hubs use at most 55% and neighbours at most 25% of the remaining budget, and only the top-5 hubs' neighbours are included. Audit-log telemetry from 459 prep calls shows a maximum of 12,654 chars (claude-named clients: 37 calls, p50 3,690), with 0 calls over 40K, so Claude Code would not file-persist in practice. prep_search's default max_chars is a fixed 12,000 that ignores the client budget (15,000 for the DISCOVER intent). The daemon's LOD context stays within max_chars, plus [active concepts] (≤~1,230) and [session-memory] (≤~525). The MCP layer then adds [Related concepts:] (≤~600), subsystem, query-terms and confidence lines (~250 together), a ~110-char tip and the label. That gives about 14.7K at most, about 26K with the working_dir L2 section, and about 17.7K for DISCOVER, all below 50K and never persisted. Crossing 50K needs an explicit max_chars of roughly 47K or more (allowed up to 80,000). Telemetry max for prep_search is 7,522. No tool sets _meta['anthropic/maxResultSizeChars']: the core TOOLS carry no _meta at all, and no 'anthropic/' key exists anywhere in src/prep. One caveat: Claude Desktop's tool-calling bridge identifies as 'local-agent-mode-prep (via mcp-remote 0.16.6)', which does not match 'claude', so it gets 24,000 (36,000 on the first call).

Evidence read:

- `src/prep/mcp/server.py:85 MAX_CONTEXT_CHARS = 80_000`
- `src/prep/mcp/server.py:160-212 _CLIENT_BUDGETS / _get_context_budget 1.5x boost`
- `src/prep/mcp/server.py:1333-1336,1362-1366 adaptive max_chars sent to daemon`
- `src/prep/mcp/server.py:1479-1629 role atlas/architecture/concepts/L2/archeology/alerts appended, joined at 1629`
- `src/prep/mcp/server.py:4971-4980 final text, no cap`
- `src/prep/mcp/archeology_lod.py:28 L0_MAX_CHARS = 3_000`
- `src/prep/core/alert_queue.py:27-55 max_per_drain=3`
- `src/prep/api/routers/projects/search.py:798-806 atlas reserve + hub/neighbor pct budgets; 812-857 hub loop`
- `src/prep/core/context_tier.py:44-57 tier1 hub_count=10, hub_budget_pct=0.55, neighbor_budget_pct=0.25`
- `src/prep/mcp/server.py:1110-1198 prep_search front additions`
- `src/prep/api/routers/projects/search.py:92-148 concepts cap 1200, obs cap 500; 428-441 LOD max_chars`
- `src/prep/mcp_tools.py:25-517 (no _meta on core tools)`
- `~/.local/share/sourceprep/audit_log.db mcp_tool_call result_chars (read with immutable=1): prep max 12,654; prep_search max 7,522; 0 >40K`

Fix location: src/prep/mcp/server.py handle_tools_call (around 4971)

Fix sketch: Apply a final hard cap: truncate the final text to the max_chars actually requested plus a fixed allowance for the added sections (or to 48K for clients matching 'claude'), and/or set _meta['anthropic/maxResultSizeChars'] on prep and prep_search. Make prep_search's default max_chars follow _base_budget_for_client.

Verifier notes: The 75K target is real but only a request budget. The ceiling is theoretical, and telemetry shows actual output is roughly 6x below the 50K persist threshold.

### mcp-output/O2: confirmed

Severity: low. Fix effort: S.

Claim as checked:

> Instructions: the compact variant (for client names containing "claude" or "gemini", ~224-255) is about 269 chars, names only prep and prep_projects, and says "All tools are read-only and safe to auto-approve". No tool sets _meta["anthropic/alwaysLoad"]. Quote the exact compact and verbose strings and their lengths.

What is true:

The compact string, used when clientInfo.name contains 'claude' or 'gemini', is exactly 269 chars: "Prep provides structural codebase intelligence. All tools are read-only and safe to auto-approve. Call `prep` at the start of every task for orientation. Every response starts with `[project: name]`; if that is not your repo, call `prep_projects` and pass `project_id`." It names only prep and prep_projects. The verbose string is 568 chars: "Prep maps how your codebase is connected -- modules, dependencies, hub files, and architectural patterns. All tools are read-only. Call `prep` at the start of every task for structural overview. Use `prep_search` for code queries with dependency expansion. Use `prep_impact` before changes to see what breaks. Use `prep_audit` for codebase health findings. Every response starts with `[project: name]`; if that is not your repo, call `prep_projects` to list registered projects and pass `project_id`. Categories: code structure, architecture, dependencies, navigation." Both are far under the 4,096-char cut. No tool sets _meta['anthropic/alwaysLoad'], so in Claude Code every prep tool is deferred. Claude Desktop's 'local-agent-mode-prep (via mcp-remote)' sessions, which make all recent tool calls, get the verbose variant. This session received the compact variant.

Evidence read:

- `src/prep/mcp/server.py:224-255 _build_instructions`
- `src/prep/mcp/server.py:3453-3455 instructions in initialize result`
- `python3 len() of both literals: 269 / 568`
- `src/prep/mcp_tools.py:25-545 core tools have no _meta key`
- `~/.local/share/sourceprep/launchagent/daemon_2026111*.log: 26x 'local-agent-mode-prep (via mcp-remote 0.16.6)', 11x 'claude-ai (via mcp-remote 0.16.6)'`

Fix location: src/prep/mcp/server.py:233-236; src/prep/mcp_tools.py prep entry

Fix sketch: Add 'local-agent-mode' to the rules-file/budget patterns, or key the variant off a protocol capability. Consider _meta {'anthropic/alwaysLoad': true} on `prep` only, and drop 'safe to auto-approve' (see O3).

### mcp-output/O3: confirmed

Severity: medium. Fix effort: S.

Claim as checked:

> Annotation accuracy (src/prep/mcp_tools.py): prep_audit is annotated readOnlyHint true / idempotentHint true but its handlers write (antibody status updates, auto-seeding the antibody store, triggering audit runs; look around server.py ~2742-2778 and ~3137-3142); prep/prep_search project resolution can auto-register projects (a write); openWorldHint is true on tools that only touch the local index; prep_observe and prep_concepts are readOnlyHint false, contradicting "all tools are read-only" in the instructions and rules text; the hidden prep_build alias starts builds and has no annotations.

What is true:

1. prep_audit is annotated readOnlyHint, idempotentHint and openWorldHint all True, but it can write. action='antibodies' auto-seeds and persists antibodies when the store is empty (ab_store.save). With the undeclared antibody_id and status arguments it calls ab_store.update_status. action='verify' POSTs /projects/{id}/audit, which starts an audit run, and then polls for up to 30 s.
2. Every tool's project resolution can POST /projects to auto-register a project. This only happens when an initialize root, working_dir or cwd holds a .sourceprep/ directory with no project.json pointer and the project is not yet registered, so it is a narrow edge case.
3. prep is not idempotent either: each call drains the daemon-global alert_queue, which is shared by every SSE session.
4. openWorldHint is True on prep, prep_search, prep_impact, prep_audit, prep_observe, prep_concepts and the dev alias, yet these only call the loopback daemon; only prep_projects is False. The legacy LLM 'synthesize' path is no longer reachable from dispatch.
5. prep_observe and prep_concepts are readOnlyHint False, which contradicts 'All tools are read-only and safe to auto-approve' in the instructions and in rules_generator.
6. The hidden prep_build alias starts a build through POST /projects/{id}/build. It is not in tools/list, so no annotations reach clients, and Claude Code cannot call it because it only calls listed tools.

Evidence read:

- `src/prep/mcp_tools.py:93,178,226,310,383,498,516,545 annotations`
- `src/prep/mcp/server.py:2741-2761 antibody status update; 2763-2778 auto-seed ab_store.save`
- `src/prep/mcp/server.py:3135-3147 tool_audit_check POST /audit + poll`
- `src/prep/mcp/server.py:642-690 _auto_register_prep_folders POST /projects; 880-890 call site`
- `src/prep/mcp/server.py:1611-1627 alert_queue.drain(); src/prep/core/alert_queue.py:42-55`
- `src/prep/mcp/server.py:240,247; src/prep/core/rules_generator.py:718,888 read-only claims`
- `src/prep/mcp_tools.py:579 prep_build alias; src/prep/mcp/server.py:1014-1034,4942-4946`

Fix location: src/prep/mcp_tools.py annotations; src/prep/mcp/server.py:240,247; src/prep/core/rules_generator.py:718,888

Fix sketch: Set prep_audit readOnlyHint=false and idempotentHint=false, or move verify and antibody mutation into a separate tool. Set openWorldHint=false on all local tools. Reword the instructions and rules text to 'read tools are safe to auto-approve; prep_observe/prep_concepts save actions write local notes'. Make auto-register opt-in or log it as a side effect.

Verifier notes: Practical risk in Claude Code: readOnly/idempotent calls are retried once on a dropped HTTP connection, so action='verify' can start a duplicate audit run.

### mcp-output/O4: partially

Severity: low. Fix effort: S.

Claim as checked:

> Result front-matter: before the first file citation, prep_search output contains the [project: X] header, a "[Related concepts:]" block added by the MCP layer AND a separate "[active concepts]" block from the daemon (src/prep/core/index.py), plus subsystem focus / retrieval confidence / query terms lines. Establish the actual emitted order and approximate char count before the first citation.

What is true:

The emitted order in prep_search text, for the EXPLAIN/EXAMPLE/COMPARE path with a trace index, is:
1. '[project: <name>]'
2. MCP '[Related concepts:]' plus at most 2 bullets, each 4 + title + category + ≤150 chars. These come from /concepts/search, which returns any non-archived status, so seeds and triage items are included.
3. '[Subsystem focus: <top-level dir>/ -- n/m results in this area]', emitted only when ≥60% of hits and ≥2 share the first path segment, which in this repo is usually just 'src/'.
4. '[query terms: t✓ … | t✗ …]'
5. '[retrieval confidence: high|medium|low | top score: X | N chunks]'
6. The daemon's '[active concepts]' block: at most 5 active concepts with ≤200 chars of content each, ≤1,200 chars of lines in total, followed by '\n\n---\n\n'.
7. The first citation, '[<section> | @<path> | lod=N]'.
The '[active concepts]' block is added by the daemon's search router (_inject_concepts in src/prep/api/routers/projects/search.py), not by src/prep/core/index.py. The two concept blocks can repeat the same concept. Chars before the first citation run from about 150-250 when no concepts match up to about 2,000 at worst (label ~25 + related ~550 + subsystem ~55 + terms ~100 + confidence ~65 + active ~1,230). A '[session-memory]' block (≤~525) is appended at the end, not the front.

Evidence read:

- `src/prep/mcp/server.py:1118-1190 (confidence prepended 1148-1149, then coverage 1151-1165 prepended before it; concept_hint+subsystem prefix 1167-1189)`
- `src/prep/mcp/server.py:4971-4973 project label prepended`
- `src/prep/api/routers/projects/search.py:97-148 _inject_concepts '[active concepts]'; 152-190 '[session-memory]' appended`
- `src/prep/api/routers/projects/search.py:1513-1521 inject order in trace path`
- `src/prep/api/routers/projects/search.py:419-432 citation header`
- `src/prep/api/routers/concepts.py:198-212 concept search (no status filter)`

Fix location: src/prep/mcp/server.py:1167-1189

Fix sketch: Drop the MCP-side [Related concepts:] block, or dedupe it against data['concepts'], and filter it to active concepts. Collapse the subsystem, terms and confidence lines into one line, or move them after the citations.

### mcp-output/O5: partially

Severity: low. Fix effort: S.

Claim as checked:

> The "[tip: Call `prep` (no args)...]" footer on prep_search/prep_impact/prep_audit is gated on a per-MCPServer _prep_called flag (~127, ~4537, ~4737-4744). Explain from code why it appears even after prep was called in the same session and when project_id is passed (one MCPServer per SSE session? flag reset? set only on a specific path?).

What is true:

The flag lives on each MCPServer instance (server.py:127). It is set True in exactly one place: the prep/prep_context/prep_ branch, after tool_context returns successfully (4537). The legacy aliases hi_prep, prep_status and prep_trace_coverage reach that branch too. Nothing resets the flag. project_id has no effect: the flag is set whether or not project_id is passed, and is not tracked per project. The footer still appears after prep was called for three reasons:
(a) Concurrency. Each SSE message is handled in its own asyncio task (mcp_sse.py:170-178), and Claude Code runs readOnlyHint tools in parallel. If prep and prep_search, prep_impact or prep_audit are issued in the same turn, the other tool reaches its check (4738/4810/4883) before prep's slower tool_context finishes and sets the flag.
(b) Reconnects. The daemon creates a new MCPServer for every GET /mcp/sse (mcp_sse.py:68-80,103), and transport.py:179 does the same. Any mcp-remote reconnect (daemon restart, stream drop, body timeout) re-initializes with _prep_called=False, so the tip returns and the 1.5x boost fires again.
(c) A prep call that raised (not served, ambiguous project, max_chars over 80K, or a daemon error) never sets the flag.
The tip is appended only when the result has a non-empty _to_markdown.

Evidence read:

- `src/prep/mcp/server.py:127 init; 4537 only setter`
- `src/prep/mcp/server.py:4738-4744, 4810-4816, 4883-4889 tip checks`
- `src/prep/api/routers/mcp_sse.py:68-80,103,170-178 one MCPServer per SSE session; per-message create_task`
- `src/prep/mcp/transport.py:175-186 same pattern`
- `src/prep/mcp/server.py:4430-4445 alias handling`

Fix location: src/prep/mcp/server.py:4508-4537

Fix sketch: Set _prep_called=True when the prep call starts, not when it ends, or skip the tip while a prep call is in flight. Optionally keep the flag in a daemon-side map keyed by client name + roots so it survives reconnects, or remove the tip.

### mcp-output/O6: confirmed

Severity: low. Fix effort: S.

Claim as checked:

> Schema vs dispatch drift: prep_impact declares required [] but the handler rejects calls with neither file_path nor symbol; prep_audit's action enum lacks "roadmap" though dispatch handles it; parameters used by handlers but not declared (antibody_id/status/tier on prep_audit; limit/trace_expand/compression on prep_search; node_id/edge_kinds/max_nodes on prep_impact). Also check: mcp_tools.py declares integer types for max_chars/k/max_hops - confirm.

What is true:

The declared schema and the dispatch code disagree in several places. All of the following are confirmed:
- prep_impact declares required [] but its description says 'Requires file_path or symbol', and dispatch raises InvalidParamsError when file_path, symbol and node_id are all absent.
- prep_audit's action enum is [scan, antibodies, refactor, verify, report, advise], but dispatch also handles 'roadmap'.
- Handlers read undeclared arguments: tier (roadmap), antibody_id and status (antibodies) on prep_audit; limit (LOCATE), trace_expand and compression on prep_search; node_id, edge_kinds and max_nodes on prep_impact; created_by on prep_observe.
- The reverse also happens: prep_concepts declares concept_id, question_id and answer, but dispatch never forwards them (see the new finding).
- prep_audit declares 'synthesize', but scan dispatch ignores it (tool_audit, which used it, is never called).
- Integer types are confirmed: max_chars on prep and prep_search, k, max_hops, limit (prep_observe) and max_findings are all 'type':'integer'.

Evidence read:

- `src/prep/mcp_tools.py:184-227 prep_impact required [] (204 integer max_hops)`
- `src/prep/mcp_tools.py:240-246 prep_audit action enum`
- `src/prep/mcp_tools.py:50-53,125-134 integer max_chars/k; 293-296 max_findings; 346-350 limit`
- `src/prep/mcp/server.py:4747-4748 prep_impact rejection`
- `src/prep/mcp/server.py:4862-4873 roadmap/tier, antibody_id/status`
- `src/prep/mcp/server.py:4568 limit; 4692-4693 trace_expand/compression; 4747,4758-4759,4783-4784 node_id/edge_kinds/max_nodes; 4903 created_by`
- `src/prep/mcp/server.py:2449-2463 tool_audit (synthesize) unreferenced by dispatch`

Fix location: src/prep/mcp_tools.py

Fix sketch: Add the dispatched arguments to the schemas, including 'roadmap' in the enum and tier/antibody_id/status. Express the prep_impact requirement as anyOf: required file_path OR symbol. Remove the dead 'synthesize' parameter. Add a unit test that diffs args.get keys per dispatch branch against the inputSchema properties.

### mcp-output/O7: confirmed

Severity: medium. Fix effort: S.

Claim as checked:

> prompts/get for prep-onboard and prep-health return message "content" as an ARRAY containing embedded resource blocks whose text is "" (server.py ~4058-4090, ~4228-4259), while MCP PromptMessage.content is a single content block; other prompts use a single object.

What is true:

prep-onboard and prep-health return messages[0].content as a list holding one text block and two embedded 'resource' blocks with text '' (prep://<pid>/atlas, /modules, /audit, /health). If project resolution fails, pid becomes 'default'. The other four built-in prompts and the collaboration prompts return a single content object. The MCP TS SDK (1.32.1) defines PromptMessage.content as one ContentBlock union, and Client.getPrompt validates the reply against GetPromptResultSchema. A TS-SDK client such as Claude Code would therefore reject these two prompts. Even a lenient client would receive empty 'attached' resources, even though the prompt text says 'I've attached the codebase atlas…'.

Evidence read:

- `src/prep/mcp/server.py:4050-4092 prep-onboard content list (4060), empty text (4078, 4086)`
- `src/prep/mcp/server.py:4218-4262 prep-health content list (4230), empty text (4247, 4255)`
- `src/prep/mcp/server.py:4094-4116 prep-review single object`
- `src/prep/mcp/collaboration_handlers.py:322,355,379 single object`
- ~/.npm/_npx/4b4c857f6efdfb61/node_modules/@modelcontextprotocol/sdk/dist/esm/types.js:1131-1154 ContentBlockSchema union, PromptMessageSchema content: ContentBlockSchema, GetPromptResultSchema
- `…/sdk/dist/esm/client/index.js:453-455 getPrompt validates with GetPromptResultSchema`

Fix location: src/prep/mcp/server.py:4050-4092, 4218-4262

Fix sketch: Emit one PromptMessage per block (a text message plus separate messages with resource blocks), and fill resource.text by calling the existing _resource_* readers, or use resource_link blocks. Add a schema-validation test against the MCP spec.

### mcp-output/O8: partially

Severity: low. Fix effort: M.

Claim as checked:

> Search-result citations carry a path but no line range (src/prep/core/index.py ~1652-1658 "[section | @source_path]" and ~1978 trace-expanded). Check whether chunk metadata has start/end lines that could be emitted.

What is true:

Citations carry a path but no line range. The location given in the claim is wrong for the MCP path, though. prep_search always sends structured=true, and both structured branches in the daemon (with and without a trace index) rebuild the context in _apply_lod_compression with the header '[<section> | @<path> | lod=N]'. That discards the index.py '[section | @source_path]' (1656) and '[trace-expanded | @path]' (1978) headers, along with index.py's prompt-injection boundary comments. Chunk docs do store span {start_line, end_line} (index.py:656, from chunking.py:240/343/372); META_SYNOPSIS and FILE_SUMMARY have span None. The span is dropped twice: in get_context_structured's chunks_meta (index.py:1666-1685) and in search.py's raw_chunks (1544-1551). It could be emitted, with one caveat. For code files, LOD replaces the chunk with a file-level extraction (search.py:409-412), so the chunk span would not describe the emitted text. Exact ranges are available only for doc-role chunks kept verbatim (404-407), and trace-node line numbers would be needed for LOD skeletons.

Evidence read:

- `src/prep/api/routers/projects/search.py:419-432 LOD header; 1492-1493 and 1556-1559 both structured branches use LOD`
- `src/prep/core/index.py:1652-1658, 1978 headers (overwritten on MCP path)`
- `src/prep/core/index.py:574,624 span None; 656 span from chunk metadata`
- `src/prep/core/chunking.py:234-241,343,372 span start_line/end_line`
- `src/prep/core/index.py:1666-1685 chunks_meta without span; src/prep/api/routers/projects/search.py:1544-1551 raw_chunks without span`
- `src/prep/api/routers/projects/search.py:403-412 doc verbatim vs code LOD extraction`

Fix location: src/prep/core/index.py:1626-1685; src/prep/api/routers/projects/search.py:391-450,1544-1551

Fix sketch: Pass span through chunks_meta and raw_chunks. In _apply_lod_compression, emit '@path:L{start}-{end}' for doc-role verbatim chunks, and for LOD≥1 code emit per-symbol line numbers from trace_nodes.

### mcp-output: new findings raised by the verifier

#### mcp-output/new-1: prep_concepts approve/archive/answer can never succeed via MCP

Severity: medium. Fix effort: S.

The tool schema advertises action approve/archive/answer with concept_id, question_id and answer. tool_concepts requires those arguments, but the prep_concepts dispatch branch never passes them. Every approve or archive call raises "'concept_id' is required" and every answer call raises "Both 'question_id' and 'answer' are required".

- `src/prep/mcp_tools.py:418-424 action enum, 480-497 concept_id/question_id/answer declared`
- `src/prep/mcp/server.py:2168-2170 tool_concepts params; 2211-2216, 2232-2236, 2249-2253 required checks`
- `src/prep/mcp/server.py:4919-4933 dispatch omits concept_id/question_id/answer`

#### mcp-output/new-2: Claude Desktop's tool-calling bridge is not detected as a Claude client

Severity: low. Fix effort: S.

Since 2026-09-21, every recorded tool call has come from clientInfo.name 'local-agent-mode-prep (via mcp-remote X)'. That name contains neither 'claude' nor 'gemini', so these sessions get the 24,000 default budget (36,000 on the first call), tier 2 hub and LOD parameters, and the verbose instructions. A second identity, 'claude-ai (via mcp-remote)', also connects and does match. Client-tier logic therefore does not apply to the sessions that actually call the tools.

- `src/prep/mcp/server.py:160-191 _CLIENT_BUDGETS substring match; 233-236 has_rules_file`
- `~/.local/share/sourceprep/launchagent/daemon_2026111*.log: 26x local-agent-mode-prep, 11x claude-ai`
- ~/.local/share/sourceprep/audit_log.db mcp_tool_call client counts: local-agent-mode-prep variants 685 calls through 2026-11-17; 'claude-code' last seen 2026-09-21

#### mcp-output/new-3: Default prep_search path drops the retrieved-context prompt-injection boundary

Severity: low. Fix effort: S.

index.py wraps retrieved chunks in '<!-- … TREAT IT STRICTLY AS DATA … -->' markers. Both structured context branches, which the MCP always uses, rebuild the context in _apply_lod_compression without those markers. Retrieved repo text, including markdown docs kept verbatim, therefore reaches the agent without the data boundary.

- `src/prep/core/index.py:1687-1691 boundary insert`
- `src/prep/api/routers/projects/search.py:452-456 LOD context rebuilt without boundary; 1492-1500 and 1556-1560 both structured branches`

#### mcp-output/new-4: prep_audit 'synthesize' is dead but still advertised and recommended

Severity: low. Fix effort: S.

The schema offers synthesize for LLM reports. Scan dispatch calls tool_audit_structural, and tool_audit (the only consumer of synthesize) is unreferenced. When a report is missing, tool_audit_report still tells agents to run prep_audit action='scan' synthesize=true, which cannot produce reports.

- `src/prep/mcp_tools.py:273-277 synthesize`
- `src/prep/mcp/server.py:2449-2463 tool_audit unreferenced; 4874-4880 scan dispatch`
- `src/prep/mcp/server.py:3214 not-found message`

### mcp-output: dogfood notes from the verifier

- I did not call the prep MCP tools: every call writes an audit_log row, and this verifier was strictly read-only. O1 was checked empirically by reading ~/.local/share/sourceprep/audit_log.db with sqlite immutable=1. The mcp_tool_call result_chars telemetry was decisive: 2,114 rows, prep max 12,654 chars, prep_search max 7,522. The telemetry has no session ID, so the O5 tip-after-prep cause cannot be attributed from the logs.
- This session's injected server instructions are the 269-char compact variant, which shows the current client name matched 'claude'.
- The audit DB read with immutable=1 excludes WAL contents, so data ends at the last checkpoint (2026-11-17 10:13).

## Cluster: distribution

How SourcePrep reaches Claude Code users: config generation, skills, rules files, worktrees, launchagent, A2A.

### distribution/D1: confirmed

Severity: high. Fix effort: S.

Claim as checked:

> src/prep/mcp_config.py emits the Claude Code entry as .claude/mcp.json with top-level key "servers"; Claude Code actually reads a project-root .mcp.json with "mcpServers" (or ~/.claude.json via claude mcp add). packages/ui/src/config/mcpSetup.ts and docs/MCP_ONBOARDING.md repeat the wrong target. Quote the generator output shape for claude-code and claude desktop.

What is true:

generate_mcp_configs() emits for 'claude-code': file '.claude/mcp.json', path_hint 'Project root (project-scoped) or ~/.claude/ (global)', config {"servers": {"prep": {"command": <prep>, "args": ["mcp","--auto","--daemon","http://127.0.0.1:8400"]}}}. For 'claude' (Desktop): file 'claude_desktop_config.json', config {"mcpServers": {"prep": <same>}} (correct). This is copy-paste output only (CLI `prep mcp-config` prints it; GET /mcp/config returns it); nothing writes it to disk. packages/ui mcpSetup.ts (Claude Code is marked primary:true) repeats file '.claude/mcp.json' + serverKey 'servers' and a global hint of '~/.claude/settings.json'; docs/MCP_ONBOARDING.md:40-50 says to add `.claude/mcp.json` with "servers", and its 'Global' section says ~/.claude/settings.json with mcpServers. Claude Code's real targets are project-root .mcp.json with mcpServers, or user scope in ~/.claude.json via `claude mcp add`. The repo's own CLAUDE.md:264 already says .claude/mcp.json is NOT read, and the repo's tracked .claude/mcp.json ("servers", no args) is itself a dead config. Mitigation: the UI note does mention `claude mcp add prep -- prep mcp`.

Evidence read:

- `src/prep/mcp_config.py:81-86 (claude-code: .claude/mcp.json, {"servers": ...})`
- `src/prep/mcp_config.py:88-93 (claude desktop: mcpServers)`
- `src/prep/mcp_config.py:65-77 (args/base_config)`
- `src/prep/cli.py:777-803 (prints only)`
- `src/prep/api/routers/mcp_setup.py:33-60 (returns only)`
- `packages/ui/src/config/mcpSetup.ts:38-53 (file .claude/mcp.json, fileHint ~/.claude/settings.json, serverKey servers)`
- `docs/MCP_ONBOARDING.md:38-62`
- `CLAUDE.md:264 (repo admits .claude/mcp.json is not read)`
- `.claude/mcp.json (tracked, {"servers":{"prep":{...}}})`
- `no .mcp.json at repo root (ls)`

Fix location: src/prep/mcp_config.py:81-86; packages/ui/src/config/mcpSetup.ts:38-53; docs/MCP_ONBOARDING.md:38-62; repo .claude/mcp.json

Fix sketch: Emit file '.mcp.json' (project root) with {"mcpServers": {...}}; global hint = `claude mcp add --scope user prep -- prep mcp --auto --daemon <url>` (~/.claude.json), not ~/.claude/settings.json; mirror in UI config + onboarding doc; replace tracked .claude/mcp.json with .mcp.json; add a test pinning the key/file.

Verifier notes: Docs fact about .mcp.json/mcpServers taken from the prompt; OCC v2 only shows a settings.mcpServers reader (v2/src/index.mjs:112) and does not settle the project-file name, but the repo's own CLAUDE.md:264 corroborates.

### distribution/D2: confirmed

Severity: medium. Fix effort: S.

Claim as checked:

> src/prep/core/rules_generator.py _write_claude_skill writes a flat .claude/skills/prep.md (frontmatter "tools:"), but Claude Code only discovers .claude/skills/<name>/SKILL.md directories. Check the generator and this repo's .claude/skills directory listing.

What is true:

_write_claude_skill writes a flat file .claude/skills/prep.md with frontmatter keys description + 'tools:' (not name/allowed-tools). It is targeted in auto mode whenever a .claude/ directory exists. Claude Code discovers skills only as .claude/skills/<name>/SKILL.md directories. The OCC loader also skips non-directory entries. In this repo, .claude/skills/prep.md is tracked next to three directory-form skills (pipeline-testing, playwright-smoke, uat-orchestrator) that do load. This session's skill list shows a 'prep' skill whose description matches the user-level ~/.claude/skills/prep -> packages/paperclip-skill/SKILL.md. It does not match the flat prep.md ('Get structural codebase context from SourcePrep'). Name shadowing by the user-scope skill makes that observation supporting rather than conclusive.

Evidence read:

- `src/prep/core/rules_generator.py:1220-1266 (_write_claude_skill writes skills_dir/'prep.md', frontmatter 'tools:')`
- `src/prep/core/rules_generator.py:1523-1525 (claude_skill target when .claude/ exists)`
- `src/prep/core/rules_generator.py:193`
- `git ls-files .claude -> .claude/skills/prep.md (flat) + */SKILL.md dirs`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/skills/loader.mjs:49-66 (skips non-dirs, reads <dir>/SKILL.md)`
- `~/.claude/skills/prep -> /Volumes/4TB-BAD/HumanAI/CoDRAG/packages/paperclip-skill`
- `packages/paperclip-skill/SKILL.md:1-5 (name: prep, description 'Structural codebase intelligence...')`

Fix location: src/prep/core/rules_generator.py:1217-1266; src/prep/cli.py _RULES_TARGET_PATHS 'claude_skill'

Fix sketch: Write .claude/skills/prep/SKILL.md with name/description/allowed-tools frontmatter; migrate and delete the legacy flat prep.md when it carries the generated content; update CLI target path map and tests.

### distribution/D3: confirmed

Severity: low. Fix effort: S.

Claim as checked:

> rules_generator writes CLAUDE.md content only if CLAUDE.md already exists, always writes AGENTS.md, and adds Cursor rules when only AGENTS.md is detected. Assess the real impact given the docs fact that Claude Code reads AGENTS.md natively when no CLAUDE.md exists.

What is true:

The mechanics are as claimed. In auto mode, _detect_targets always includes agents_md. It adds 'claude' (CLAUDE.md) only if CLAUDE.md already exists, and adds 'claude_skill' if a .claude/ directory exists. It appends 'cursor' only when agents_md is the sole target, so a repo with a .claude/ dir gets no cursor default. Impact for Claude Code is low. Without a CLAUDE.md, the always-written AGENTS.md carries the same managed pointer, and per the docs fact Claude Code v2.1.277+ reads AGENTS.md natively. Once a CLAUDE.md exists, the CLAUDE.md section is written on the next regeneration. Residual gaps: (a) older Claude Code versions get nothing; (b) a CLAUDE.md in a parent directory of the cwd chain suppresses native AGENTS.md reading while the generator only checks project_path/CLAUDE.md; (c) a spurious, often git-tracked .cursor/rules/prep.mdc lands in repos that never use Cursor.

Evidence read:

- `src/prep/core/rules_generator.py:1485-1549 (_detect_targets)`
- `src/prep/core/rules_generator.py:1508-1509 (AGENTS.md always)`
- `src/prep/core/rules_generator.py:1519-1521 (CLAUDE.md only if exists)`
- `src/prep/core/rules_generator.py:1523-1525 (claude_skill if .claude/)`
- `src/prep/core/rules_generator.py:1545-1547 (cursor default)`
- `src/prep/core/rules_generator.py:1269-1300 (_write_agents_md uses _build_managed_pointer, same as CLAUDE.md writer at 1174)`

Fix location: src/prep/core/rules_generator.py:_detect_targets

Fix sketch: Drop the Cursor-by-default fallback, or gate it on actual Cursor detection. Optionally treat a .claude/ dir as a Claude Code signal and append '@AGENTS.md' (short pointer) to an existing CLAUDE.md rather than duplicating.

Verifier notes: The AGENTS.md native-read behavior comes from the prompt's docs facts. It was not independently verified.

### distribution/D4: partially

Severity: medium. Fix effort: M.

Claim as checked:

> Git worktrees: SOURCEPREP.md and .sourceprep/project.json are gitignored and written only at the registered project path, so a worktree has neither, while the tracked pointer text says "If it is missing, this project has not been indexed on this machine yet". Check ${SP} (a real worktree) for SOURCEPREP.md and .sourceprep/, quote the pointer text, and check whether server-side project resolution maps a worktree path under <project>/.claude/worktrees/ to the parent project (server.py ~593-633).

What is true:

File-side claims are true. SOURCEPREP.md (.gitignore:151) and .sourceprep/ (.gitignore:85) are ignored. Both are written only at the registered project_path (_write_reference_file; pointer via ensure_prep_pointer). Neither exists in /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/pensive-mahavira-cf2a5d or in this wf_382effa5-567-3 worktree, while the main checkout has SOURCEPREP.md and .sourceprep/. The tracked pointer (CLAUDE.md:383, AGENTS.md:11, .cursor/rules/prep.mdc:15, from rules_generator.py:890-893) says: "If it is missing, this project has not been indexed on this machine yet: work normally and call `prep()` once the daemon runs." In a worktree that is misleading, and the project id is unavailable. Server-side resolution DOES map a nested worktree to the parent: _best_project_match scores check.startswith(p_path + '/') at 1000+len (server.py:615-616). read_project_pointer does not walk up (project_registry.py:506), so the pointer step misses and the prefix match catches it. This only works when the server sees the worktree path: process cwd in stdio mode, the agent-supplied working_dir, or initialize roots. In daemon-hosted SSE mode (mcp-remote), use_process_cwd=False makes cwd '/', and roots are read only from non-standard initialize params['roots'] (no roots/list request exists), so routing falls to working_dir, PREP_PROJECT, the single-project shortcut, or an ambiguity error. Worktrees outside <project>/ (git worktree add ../x) never map. Even when mapped, results reflect the parent checkout's index, not the worktree's branch.

Evidence read:

- `.gitignore:85 (.sourceprep/), .gitignore:151 (SOURCEPREP.md); git check-ignore -v confirms`
- `ls: pensive-mahavira-cf2a5d/SOURCEPREP.md and /.sourceprep -> No such file; /Volumes/4TB-BAD/HumanAI/CoDRAG/SOURCEPREP.md exists`
- `src/prep/core/rules_generator.py:871-894 (_build_managed_pointer text)`
- `src/prep/core/rules_generator.py:970-991 (_write_reference_file writes project_path/SOURCEPREP.md)`
- `CLAUDE.md:383, AGENTS.md:11, .cursor/rules/prep.mdc:15`
- `src/prep/mcp/server.py:593-633 (_best_project_match prefix scoring at 615-616)`
- `src/prep/mcp/server.py:842-866 (cwd '/' when not use_process_cwd; pointer lookup per path)`
- `src/prep/mcp/server.py:910-923 (roots then working_dir/cwd prefix match)`
- `src/prep/core/project_registry.py:499-518 (no walk-up)`
- `src/prep/api/routers/mcp_sse.py:79 (use_process_cwd=False)`
- `src/prep/mcp/server.py:3398-3410 (roots from initialize params); grep 'roots/list' in src/prep -> none`

Fix location: src/prep/core/rules_generator.py:_build_managed_pointer; src/prep/core/project_registry.py:read_project_pointer; src/prep/mcp/server.py roots handling

Fix sketch: Reword the pointer so it does not assert 'not indexed', for example: 'missing in a git worktree or fresh clone: call prep() anyway; the daemon resolves the project'. Make read_project_pointer walk up to the git common-dir / main worktree (git rev-parse --git-common-dir) for external worktrees. Issue a spec roots/list request after initialize when the client advertises roots. Optionally have prep() surface branch/worktree drift from the indexed checkout.

### distribution/D5: confirmed

Severity: medium. Fix effort: S.

Claim as checked:

> src/prep/paperclip_skill.py _SKILL_SOURCE_DIR resolves to a nonexistent path (src/packages/paperclip-skill) so the global skill install endpoint fails by default.

What is true:

_SKILL_SOURCE_DIR = Path(__file__).resolve().parent.parent / 'packages' / 'paperclip-skill'. For src/prep/paperclip_skill.py that resolves to <repo>/src/packages/paperclip-skill, which does not exist (the real dir is <repo>/packages/paperclip-skill). install_skill() with no source_dir returns installed:false with 'Skill source not found: .../src/packages/paperclip-skill/SKILL.md' and does not raise; validation precedes any rmtree, so it is fail-safe. The dashboard calls it from useDashboardPanels.tsx:451 via POST /paperclip/install-skill. A pip/wheel install would not ship packages/ at all. The user's existing ~/.claude/skills/prep symlink points at the correct /Volumes/4TB-BAD/HumanAI/CoDRAG/packages/paperclip-skill, so it was not created by this code path in its current form.

Evidence read:

- `src/prep/paperclip_skill.py:30`
- `src/prep/paperclip_skill.py:61-72 (source validation returns installed False)`
- `ls src/packages -> No such file; ls packages/paperclip-skill -> SKILL.md, references`
- `src/prep/api/routers/mcp_setup.py:69-84`
- `src/prep/dashboard/src/hooks/useDashboardPanels.tsx:442-461`

Fix location: src/prep/paperclip_skill.py:30

Fix sketch: Use parents[2] (repo root), or better ship the skill as package data (importlib.resources) so wheel installs work; add a test asserting (_SKILL_SOURCE_DIR / 'SKILL.md').is_file().

### distribution/D6: confirmed

Severity: low. Fix effort: M.

Claim as checked:

> There is no .claude-plugin/plugin.json or marketplace.json anywhere; no generator writes Claude Code hooks into settings; tools/prep_pre_edit_hook.py is manual-only; no .claude/agents/*.md subagent is generated. Grep the repo (excluding node_modules/.git/dist) to confirm.

What is true:

No .claude-plugin/, plugin.json or marketplace.json exists in the tree or among tracked files. No Python generator writes Claude Code hooks into settings.json: the only settings.json mentions in src/prep are instructional text (rules_generator.py:683, 727) and the Gemini/Zed config file names in mcp_config.py. tools/prep_pre_edit_hook.py (PreToolUse) and scripts/phase103_observe_hook.py (PostToolUse) are opt-in scripts documented with manual settings.json snippets. They are referenced only from docs, handoffs and the public-mirror builder. No .claude/agents/*.md subagent is generated or tracked; src/prep/agents/ holds internal daemon agents, not Claude Code subagents.

Evidence read:

- `find . -name plugin.json|marketplace.json|.claude-plugin -> none`
- `git ls-files | grep -E '\.claude-plugin|marketplace\.json|plugin\.json|\.claude/agents/|hooks\.json' -> none`
- `tools/prep_pre_edit_hook.py:1-25 ('Wiring (opt-in, in ~/.claude/settings.json ...)')`
- `scripts/phase103_observe_hook.py:3-35`
- `src/prep/core/rules_generator.py:681-687 (auto-approve text only)`
- `git grep -l prep_pre_edit_hook|phase103_observe_hook -> docs/, .handoff/, tools/build_public_mirror.py only`

Fix location: new: .claude-plugin/plugin.json (+ marketplace.json), hooks/hooks.json, skills/prep/SKILL.md

Fix sketch: Ship a Claude Code plugin bundling the mcpServers entry, the prep skill, and optional SessionStart/PreToolUse hooks (pre-edit brief via an http or mcp_tool handler), installable via `/plugin marketplace add`.

Verifier notes: This is a missing distribution channel, not a defect in shipped code.

### distribution/D7: confirmed

Severity: medium. Fix effort: S.

Claim as checked:

> src/prep/a2a/handler.py imports _handle_prep_search / _handle_prep_impact / _handle_prep from prep.mcp_server, which does not export them, so three of four A2A skills always return a placeholder; a handler is built per request so tasks/get cannot find earlier tasks; with no project_id it falls back to the first registered project, bypassing the Serve-over-MCP gate.

What is true:

a2a/handler.py imports _handle_prep_search (line 246), _handle_prep_impact (315) and _handle_prep (339) from prep.mcp_server. No function named _handle_prep* is defined anywhere in src/prep. prep.mcp_server only re-exports MCPServer, errors, constants and TOOLS. Each import raises ImportError, which is caught, so codebase-context, impact-analysis and structural-overview always return the placeholder '(MCP server not available for direct invocation)'. Only opportunity-discovery (OpportunityManager) does real work. POST /a2a constructs a new A2AHandler per request (opportunities.py:368-372) with a fresh self._tasks dict, so tasks/get and tasks/cancel always raise 'Task not found'. With no project_id, and also with an unknown project_id, _get_index_dir/_get_project_root fall back to reg.list_projects()[0]. Nothing checks activity_status, so the Serve-over-MCP gate (_require_served, which exists only in the MCP server) is not applied. In practice only opportunity exports of the first registered project are exposed, on a localhost daemon whose HTTP API is ungated anyway.

Evidence read:

- `src/prep/a2a/handler.py:238-261, 307-329, 331-350 (imports + ImportError placeholders)`
- `grep -rn 'def _handle_prep' src/prep -> none`
- `src/prep/mcp_server.py:1-37 (exports)`
- `src/prep/a2a/handler.py:128-141 (self._tasks per instance), 198-213`
- `src/prep/api/routers/opportunities.py:332-373 (handler per request; projects[0] fallback at 351-354, 362-365)`
- `src/prep/mcp/server.py:735-777 (_require_served only in MCP path)`

Fix location: src/prep/a2a/handler.py; src/prep/api/routers/opportunities.py:332-373

Fix sketch: Route the three skills through the daemon's search/impact/context services (or MCPServer tool_* methods). Keep a module-level A2AHandler or task store. Require project_id (or resolve it explicitly), and refuse inactive/locked projects as the MCP gate does.

Verifier notes: The gate-bypass part alone is low severity: A2A is not a Claude Code path, and the daemon is localhost.

### distribution/D8: confirmed

Severity: medium. Fix effort: S.

Claim as checked:

> scripts/install_launchagent.sh sets KeepAlive true, so launchd respawns after scripts/launchagent_bootstrap.sh exits from its crash-loop guard or stop file, defeating them; CLAUDE.md says the agent runs scripts/daemon_watchdog.sh but it actually runs launchagent_bootstrap.sh.

What is true:

The plist written by install_launchagent.sh sets <key>KeepAlive</key><true/> unconditionally; the installed ~/Library/LaunchAgents/com.magneticanomaly.sourceprep.daemon.plist has the same. ProgramArguments runs the copied launchagent_bootstrap.sh, not daemon_watchdog.sh. With KeepAlive=true, launchd relaunches the job on any exit (subject to its default throttle). So the bootstrap's crash-loop guard ('exit 1' after 5 fast crashes) becomes a throttled infinite loop that resets fast_crashes on each relaunch. The stop-file path (exit 0 after rm -f STOP_FILE, lines 50-53 and 74-77; plus rm -f at startup, line 29) is also respawned. Concretely, scripts/dev.sh cleanup (touch /tmp/prep_daemon_stop + kill_port 8400) cannot stop the daemon while the agent is loaded; only --unload/bootout does. CLAUDE.md:163 says the agent runs scripts/daemon_watchdog.sh, which is stale: the installer header (lines 11-16) says the bootstrap carries the watchdog logic inline. No live occurrence was observed: history.log shows 2 starts and no stop-file or crash-guard exits.

Evidence read:

- `scripts/install_launchagent.sh:92-95 (ProgramArguments = BOOTSTRAP_DST)`
- `scripts/install_launchagent.sh:107-110 (RunAtLoad true, KeepAlive true)`
- `~/Library/LaunchAgents/com.magneticanomaly.sourceprep.daemon.plist (KeepAlive <true/>)`
- `scripts/launchagent_bootstrap.sh:29, 49-54, 74-78, 88-94`
- `scripts/dev.sh:27-33 (touch stop file, pkill daemon_watchdog.sh, kill_port)`
- `CLAUDE.md:163`

Fix location: scripts/install_launchagent.sh:107-110; scripts/launchagent_bootstrap.sh; CLAUDE.md:163

Fix sketch: Use KeepAlive <dict><key>SuccessfulExit</key><false/></dict>, make the stop-file path exit 0 and the crash-guard exit 0 after logging, or have dev.sh --kill call `launchctl bootout`. Add ThrottleInterval. Fix the CLAUDE.md wording to name launchagent_bootstrap.sh.

Verifier notes: launchd KeepAlive=true semantics come from standard launchd.plist(5) behavior, not from a repo file.

### distribution: new findings raised by the verifier

#### distribution/new-1: MCP server never requests roots/list; reads non-standard initialize params['roots']

Severity: medium. Fix effort: S.

handle_initialize pulls workspace roots from params['roots'], rootUri/rootPath and workspaceFolders (LSP-style). The MCP spec has the server send a roots/list request after the client advertises capabilities.roots. No roots/list call exists in src/prep. In daemon-hosted SSE mode (use_process_cwd=False), project auto-routing for Claude Code therefore relies only on an agent-supplied working_dir, PREP_PROJECT, or the single-project shortcut. That degrades multi-project and worktree routing for mcp-remote clients.

- `src/prep/mcp/server.py:3390-3420`
- `grep -rn 'roots/list' src/prep -> no matches`
- `src/prep/api/routers/mcp_sse.py:71-79 (use_process_cwd=False)`
- `src/prep/mcp/server.py:842 (cwd '/' when not use_process_cwd)`

#### distribution/new-2: Onboarding/UI 'global' target for Claude Code is ~/.claude/settings.json, which does not hold MCP servers

Severity: medium. Fix effort: S.

docs/MCP_ONBOARDING.md's Global section and the mcpSetup.ts fileHint direct users to put mcpServers in ~/.claude/settings.json. Per the repo's own CLAUDE.md:264, user-scope servers live in ~/.claude.json (written by `claude mcp add`). Both documented Claude Code paths, project and global, are therefore wrong.

- `docs/MCP_ONBOARDING.md:52-62`
- `packages/ui/src/config/mcpSetup.ts:44`
- `src/prep/mcp_config.py:84 (path_hint '~/.claude/ (global)')`
- `CLAUDE.md:264`

### distribution: dogfood notes from the verifier

- No SourcePrep MCP tools were called. The verifier was read-only, and all evidence came from direct file reads.
- This session's skill listing loaded project directory skills (pipeline-testing, playwright-smoke, uat-orchestrator). It did not load the flat .claude/skills/prep.md. The 'prep' skill shown is the user-level packages/paperclip-skill/SKILL.md symlink.

## Cluster: llm

SourcePrep's LLM client and swarm layer: retries, rate limits, budgets, provider auth, prompt-injection fencing.

### llm/L1: confirmed

Severity: critical. Fix effort: S.

Claim as checked:

> (most important). src/prep/core/swarm_orchestrator.py (~407-408) calls hold_paused_for_llm and raise_hold_paused_for_llm without importing or defining them (imports ~24-28), so a NameError is raised inside the worker thread, swallowed by a generic except (~443-449) and returned as (None, 0): every coordinator and synthesis LLM call fails silently. Verify rigorously: grep the whole module for those names (definitions, imports, star-imports, class attributes, self. prefix); check whether they are module-level functions elsewhere (grep src/prep) and how other modules import them; check whether the call site is on the normal path; git log -S'hold_paused_for_llm' --oneline -- src/prep/core/swarm_orchestrator.py and git show the introducing commit's diff for this file; is there a test covering _generate_and_capture / coordinator calls that would catch it?

What is true:

Confirmed, with two corrections. swarm_orchestrator.py imports only HoldAwareMixin and HoldPausedError from holds (line 27). The module has no module-level binding, no nested import and no star import of hold_paused_for_llm or raise_hold_paused_for_llm (AST check). The bare calls at lines 407-408, inside _generate_and_capture, therefore raise NameError in the swarm-<phase> worker thread on every call. The NameError is not a HoldPausedError, so the except at lines 443-451 catches it and returns (None, 0). Correction 1: the failure is logged at WARNING with a traceback ('[Swarm/%s] LLM call raised'), so it is not silent. Correction 2: it is the coordinator and synthesis calls that fail (the only two callers of _llm_call_with_timeout are _coordinate at line 478 and _synthesize_single at line 1095, which chunked synthesis also uses at ~913/~985); fan-out workers are unaffected. execute() calls _coordinate unconditionally, so this is the normal path for all four production swarm users (concept_seeder, group_reasoning, cluster, atlas). Effect: the coordinator plan is always None, so workers get the generic 'standard architectural analysis' angle. Synthesis is always None, so callers get the raw-worker fallback and lose cross-group synthesis and questions. The hold check this code was meant to add also never runs. History: b6b6ef1cc removed the function-local holds imports when it collapsed the wrappers into HoldAwareMixin. 8d67ff94 (2026-11-15) then added the bare calls without restoring an import. 8d67ff94 is in HEAD 5864bc6e, which equals origin/main. Existing tests would catch this but were evidently not run: tests/test_swarm_orchestrator.py test_coordinator_produces_plan (:75), test_synthesis_produces_cross_group_insights (:218) and test_full_swarm_happy_path (:272) all go through the real _llm_call_with_timeout with a MagicMock llm, and no conftest injects the names. The daemon logs since the commit show no swarm runs, so there is no live evidence either way.

Evidence read:

- `src/prep/core/swarm_orchestrator.py:24-28`
- `src/prep/core/swarm_orchestrator.py:405-414`
- `src/prep/core/swarm_orchestrator.py:443-451`
- `src/prep/core/swarm_orchestrator.py:478-485`
- `src/prep/core/swarm_orchestrator.py:1095-1102`
- `src/prep/services/pipeline/holds.py:96`
- `src/prep/services/pipeline/holds.py:159`
- `src/prep/core/concept_seeder.py:41-45 (correct import pattern)`
- `src/prep/core/concept_seeder.py:790, group_reasoning.py:602, cluster.py:1608, atlas/generator.py:1159 (production callers)`
- `git show 8d67ff94 -- src/prep/core/swarm_orchestrator.py (+hold_paused_for_llm calls, no import)`
- `git show b6b6ef1cc -- src/prep/core/swarm_orchestrator.py (removed local imports)`
- `tests/test_swarm_orchestrator.py:75-88,218-238,272-306`

Fix location: src/prep/core/swarm_orchestrator.py:27

Fix sketch: Change line 27 to `from prep.services.pipeline.holds import HoldAwareMixin, HoldPausedError, hold_paused_for_llm, raise_hold_paused_for_llm`, then run tests/test_swarm_orchestrator.py and tests/test_soft_hold_primitive.py. Consider a ruff F821 gate in CI.

### llm/L2: confirmed

Severity: medium. Fix effort: M.

Claim as checked:

> src/prep/core/llm_client.py: 429 handling is two fixed retries (5 s then 10 s, _MAX_429_RETRIES = 2) with no jitter and no Retry-After parsing; CloudRateLimitError is defined but never raised or caught anywhere in src/prep; 5xx is not retried; Azure, Google and LM Studio branches have no retry.

What is true:

Confirmed. _MAX_429_RETRIES = 2. The ollama, openai and anthropic branches retry a 429 after a linear wait of 5*(attempt+1) seconds (5 s, then 10 s), with no jitter. The code comment calls this 'exponential backoff', which it is not. The retry delay never reads Retry-After. On openai and anthropic the 429 headers go only to _record_throughput for the scheduler, and the discovery modules mention retry-after only in their docstrings. CloudRateLimitError is defined at llm_client.py:25, and its docstring claims 'the pipeline orchestrator catches this', but nothing in src/prep or tests raises or catches it. A 5xx only calls _record_throughput and then raise_for_status, with no retry. Timeouts are re-raised immediately. The azure-openai (1214-1215), google (1258-1259) and lm-studio (1340) branches make a single post with no retry.

Evidence read:

- `src/prep/core/llm_client.py:25-42`
- `src/prep/core/llm_client.py:399`
- `src/prep/core/llm_client.py:868`
- `src/prep/core/llm_client.py:883-905`
- `src/prep/core/llm_client.py:1029-1062`
- `src/prep/core/llm_client.py:1119-1152`
- `src/prep/core/llm_client.py:1214-1215`
- `src/prep/core/llm_client.py:1258-1259`
- `src/prep/core/llm_client.py:1340`
- `src/prep/services/pipeline/discovery/anthropic_discovery.py:10 (docstring only)`
- `src/prep/services/pipeline/discovery/openai_discovery.py:8 (docstring only)`

Fix location: src/prep/core/llm_client.py (shared _post_with_retry helper used by all provider branches)

Fix sketch: Write one retry helper for 429/5xx/connection errors: exponential backoff with full jitter that honors Retry-After (seconds or HTTP-date) up to a cap. After retries run out, raise CloudRateLimitError carrying retry_after, and have the orchestrator catch it. Use the helper in the azure, google and lm-studio branches too.

### llm/L3: confirmed

Severity: medium. Fix effort: S.

Claim as checked:

> Anthropic readiness check and model listing send "Authorization: Bearer" instead of x-api-key + anthropic-version (src/prep/core/model_readiness.py ~650-680; src/prep/api/routers/llm.py ~1290-1302), while llm_client.py's generate path sends the correct headers.

What is true:

Confirmed, and it is broader than claimed. For Anthropic, model_readiness.get_model_status sends 'Authorization: Bearer' to {url}/v1/models with no x-api-key or anthropic-version, so it gets a 401 and reports ERROR 'Cannot reach anthropic endpoint'. It is reached through /api/llm/model-status. /api/llm/proxy/models (llm.py:1296-1304) and the /api/llm/proxy/test else-branch (llm.py:1552-1561) also send Bearer. Both also skip the /v1 auto-append for anthropic, so with the UI-hinted URL https://api.anthropic.com they request /models, the wrong path. /api/llm/proxy/test-model has no anthropic branch, so Anthropic returns success=False with an empty message. Correct headers are used in llm_client.generate (1108-1113), llm_client.is_available (1453-1458) and endpoint_probe (177-178).

Evidence read:

- `src/prep/core/model_readiness.py:657-666`
- `src/prep/api/routers/llm.py:1296-1304`
- `src/prep/api/routers/llm.py:1552-1561`
- `src/prep/api/routers/llm.py:1576-1599`
- `src/prep/api/routers/llm.py:1615-1617,1620,1716,1738 (test-model branches; none for anthropic)`
- `src/prep/core/llm_client.py:1108-1113`
- `src/prep/core/llm_client.py:1453-1458`
- `src/prep/services/pipeline/endpoint_probe.py:177-178`
- `packages/ui/src/components/llm/EndpointManager.tsx:28`

Fix location: src/prep/core/model_readiness.py:657-666; src/prep/api/routers/llm.py:1296-1304,1552-1561, test-model

Fix sketch: Add an anthropic branch to all four sites that sends x-api-key and anthropic-version: 2023-06-01 and normalizes the base URL to include /v1. Reuse one shared header builder with llm_client and endpoint_probe.

### llm/L4: confirmed

Severity: medium. Fix effort: S.

Claim as checked:

> The swarm's _llm_call_with_timeout passes no num_predict / num_ctx / max tokens, so generate() uses its default (num_predict 2048?) for coordinator and synthesis calls, capping synthesis output while merging up to 200 worker results.

What is true:

Confirmed. _llm_call_with_timeout submits generate(prompt, system, json_mode=True, temperature, think=False) with no num_predict and no num_ctx. generate() defaults are num_predict=2048 and num_ctx=None. With think=False the Ollama effective_num_predict is exactly 2048 and num_ctx is omitted, which means the server default applies. Anthropic gets max_tokens=2048. The coordinator and synthesis output (dedupe all worker concepts, 3-5 global concepts, 5-8 questions, over up to 200 workers per chunk) is therefore capped at about 2048 tokens. _parse_json_response's truncated-JSON repair only partly mitigates this. The docstring at 368-372 acknowledges a ≤2048 budget. The problem is currently masked by L1, because every such call already fails.

Evidence read:

- `src/prep/core/swarm_orchestrator.py:415-422`
- `src/prep/core/swarm_orchestrator.py:366-372`
- `src/prep/core/llm_client.py:607-618`
- `src/prep/core/llm_client.py:784-815`
- `src/prep/core/llm_client.py:1099-1104`
- `src/prep/core/llm_client.py:296-315`
- `src/prep/core/concept_seeder.py:841-862`

Fix location: src/prep/core/swarm_orchestrator.py _llm_call_with_timeout + constructor

Fix sketch: Add coordinator_num_predict and synthesis_num_predict (e.g. 8192-16384, clamped by the batch profile output class) and optional num_ctx to the SwarmOrchestrator config, and pass them through pool.submit.

### llm/L5: confirmed

Severity: medium. Fix effort: S.

Claim as checked:

> src/prep/services/pipeline_budget.py BudgetThrottle.record_usage has no callers, so check_allowed always returns True; src/prep/core/budget_enforcement.py check_budget has no callers and reads audit events of type "llm_api_call" which nothing writes (llm_client writes "llm_call").

What is true:

Confirmed. BudgetThrottle.record_usage has no callers in src/prep. The only record_usage call, llm_client.py:471, goes to the token_telemetry store, which is a different class. check_allowed returns True whenever no window state exists, so the gates at orchestrator.py:3399 and post_flight.py:281 never trip, and get_usage always reports 0. budget_enforcement.check_budget has no callers (only its own docstring mentions it). It reads audit_log.get_token_usage, which queries event_type 'llm_api_call'. The only writer of that type is audit_log.record_token_usage, which itself has no callers. llm_client writes 'llm_call' before dispatch, with num_predict and prompt_chars but no token count, so renaming the event type alone would not fix this. security_health.py:501 and cost_estimation consume the same always-zero aggregate.

Evidence read:

- `src/prep/services/pipeline_budget.py:61-97`
- `src/prep/services/pipeline_budget.py:310`
- `src/prep/services/pipeline/orchestrator.py:3398-3399`
- `src/prep/services/pipeline/post_flight.py:279-283`
- `src/prep/core/llm_client.py:465-474`
- `src/prep/core/budget_enforcement.py:62-130`
- `src/prep/core/audit_log.py:302-325`
- `src/prep/core/audit_log.py:351-365`
- `src/prep/core/llm_client.py:751-765`
- `src/prep/core/security_health.py:501`

Fix location: src/prep/core/llm_client.py (post-response hook near _record token telemetry ~465)

Fix sketch: After each successful generate, call budget.record_usage(project_id, total_tokens) and audit_log.record_token_usage(provider, model, tokens, project_id=...), and call check_budget in the pipeline preflight. Alternatively, delete the dead modules and the UI that claims budgets are enforced.

### llm/L6: confirmed

Severity: low. Fix effort: S.

Claim as checked:

> No prompt caching: zero occurrences of cache_control in src/prep; Anthropic system prompt sent as a plain string.

What is true:

Confirmed. grep finds 0 occurrences of cache_control in src/prep and no Anthropic SDK import. The Anthropic payload sets 'system' to a plain string and sends a single user message, so no prompt-caching breakpoints are ever set. This is a cost and latency optimization gap, not a correctness bug, and Ollama Cloud is the primary target.

Evidence read:

- `src/prep/core/llm_client.py:1095-1106`
- `grep -rn cache_control src/prep -> 0`

Fix location: src/prep/core/llm_client.py:1099-1106

Fix sketch: When provider is anthropic and the system prompt is at least ~1024 tokens, send system as [{type:'text', text: system, cache_control:{type:'ephemeral'}}]. Optionally split the stable prefix of swarm worker prompts into a cached block.

### llm/L7: confirmed

Severity: low. Fix effort: S.

Claim as checked:

> src/prep/core/batch_profiles.py _MODEL_REGISTRY regexes use "\\\\." inside raw strings, so dotted model ids such as "anthropic/claude-opus-4.5" are misclassified. Copy the exact pattern text and test it with python3 -I re.

What is true:

Confirmed, but the scope is narrower than implied. In the raw-string patterns (e.g. r"claude.*(?:-|\\.|/)4(?:-|\\.|/)5"), the `\\.` alternative matches a literal backslash followed by any character, not a dot. Tested with python3 -I re.search on the lowercased id. On openai-compatible, 'anthropic/claude-opus-4.5', 'anthropic/claude-sonnet-4.6', 'anthropic/claude-opus-4.1' and 'claude-opus-4.5' fall through to the '.*' rule and become COMPACT instead of LARGE. Native Anthropic ids use hyphens ('claude-opus-4-5-20251101', 'claude-sonnet-4-6') and classify correctly as LARGE. 'claude-3.5-sonnet' still lands on STANDARD through the '-3' match. The impact is a conservative batch profile (smaller batches), not a failure.

Evidence read:

- `src/prep/core/batch_profiles.py:168-176`
- `src/prep/core/batch_profiles.py:204-208`
- `src/prep/core/batch_profiles.py:439-441`
- `python3 -I re test: openai-compatible anthropic/claude-opus-4.5 -> COMPACT via '.*'`

Fix location: src/prep/core/batch_profiles.py:168-208

Fix sketch: Replace `(?:-|\\.|/)` with `[-./]` in every claude pattern and add parametrized tests for dotted and hyphenated ids.

### llm/L8: partially

Severity: low. Fix effort: S.

Claim as checked:

> src/prep/data/concurrency_limits.json sets auto_detect false for ollama_cloud, making the user's plan tier authoritative in services/pipeline/scheduler.py (~230-235, ~1114-1131) instead of discovered concurrency (project policy: cloud concurrency is never hardcoded, it is discovered). concept_validate_swarm hardcodes a pool of 5.

What is true:

The facts are accurate, but the framing is not. concurrency_limits.json sets ollama_cloud auto_detect=false, citing ollama/ollama#15663 (Ollama Cloud silently queues and returns no 429 or ratelimit headers). For cloud slots without auto-detect, the scheduler returns the user's max_concurrent as the effective limit (233-237), snaps current_limit to the user's tier on reconfigure (410-431), seeds at the tier (448-457), discards persisted ceilings, and skips multiplicative decrease on 429/5xx/timeout (1114-1122). This is a deliberate, documented design (Phase A 8, Phase 136 Part 14): the tier is user-picked from a data-file dropdown, not a hardcoded code constant, and there is no signal to discover from. It is in tension with the memory guidance that plan tiers are illustrative only, but it is not an accidental bug. Separately, concept_validate_swarm defaults DEFAULT_MAX_PARALLEL_WORKERS = 5 and the only caller does not override it, so Validate is capped at 5 parallel calls even on a Max (10) plan. Each call still also passes the scheduler gate.

Evidence read:

- `src/prep/data/concurrency_limits.json:6-14`
- `src/prep/services/pipeline/scheduler.py:220-237`
- `src/prep/services/pipeline/scheduler.py:400-431`
- `src/prep/services/pipeline/scheduler.py:442-457`
- `src/prep/services/pipeline/scheduler.py:1100-1122`
- `src/prep/services/pipeline/scheduler.py:1420-1499`
- `src/prep/core/concept_validate_swarm.py:44-46,118-119`
- `src/prep/services/pipeline/workers/__init__.py:1784-1791`

Fix location: src/prep/core/concept_validate_swarm.py:118; caller workers/__init__.py:1784

Fix sketch: Size the Validate pool from the scheduler's effective_limit for the llm slot (or leave it unbounded and let the gate throttle). The ollama_cloud tier authority is a product decision; record it as a concept instead of 'fixing' it.

### llm/L9: confirmed

Severity: medium. Fix effort: S.

Claim as checked:

> concept_generate_swarm.py / concept_validate_swarm.py call as_completed(timeout=...) inside "with ThreadPoolExecutor"; on timeout the TimeoutError escapes, discarding finished results; per_worker_timeout_s is unused; any failure including 429/network maps to REJECT and the concept is archived.

What is true:

Confirmed. Both swarms iterate as_completed(..., timeout=total_timeout_s) inside `with ThreadPoolExecutor(...)`. On timeout, TimeoutError escapes the for-loop, and the with-exit then calls shutdown(wait=True). So total_timeout_s neither bounds wall time (the exit waits for every in-flight worker) nor preserves results. All completed Generate candidates and Validate verdicts are discarded, since Validate saves only after the loop. The stage-level except at workers/__init__.py:1808-1819 logs this as non-fatal. per_worker_timeout_s is passed as timeout_s but unused (noqa ARG001) in both _run_one_worker and _validate_one. In Validate, any worker exception (an HTTPError after two 429 retries, a network error, a timeout) or a parse failure sets the verdict to None, which maps to REJECT with status 'archived', and the result is persisted through concept_store.save_many.

Evidence read:

- `src/prep/core/concept_generate_swarm.py:105-106`
- `src/prep/core/concept_generate_swarm.py:261-281`
- `src/prep/core/concept_generate_swarm.py:372-390`
- `src/prep/core/concept_validate_swarm.py:44-46`
- `src/prep/core/concept_validate_swarm.py:118-140`
- `src/prep/core/concept_validate_swarm.py:142-165`
- `src/prep/core/concept_validate_swarm.py:168-174`
- `src/prep/core/concept_validate_swarm.py:201-225`
- `src/prep/services/pipeline/workers/__init__.py:1808-1819`

Fix location: src/prep/core/concept_generate_swarm.py:261; src/prep/core/concept_validate_swarm.py:118-151

Fix sketch: Use a manually managed pool: wait(..., timeout), then collect done futures, cancel pending ones and call shutdown(wait=False, cancel_futures=True). Enforce per-worker timeouts. Treat transport errors (HTTPError 429/5xx, ConnectionError, Timeout) as 'unvalidated' and keep those concepts in triage_pending or retry later, rather than archiving them as REJECT.

### llm: new findings raised by the verifier

#### llm/new-1: Anthropic endpoint setup UX broken beyond headers: wrong URL path and no test-model branch

Severity: medium. Fix effort: S.

/api/llm/proxy/models and /api/llm/proxy/test deliberately skip the /v1 auto-append for anthropic. With the UI-hinted base URL https://api.anthropic.com they request https://api.anthropic.com/models, which is the wrong path, on top of the wrong Bearer auth. llm_client builds {url}/v1/messages, so a user who works around this by entering .../v1 then breaks generate (/v1/v1/messages). /api/llm/proxy/test-model has no anthropic branch and returns success=False with an empty message.

- `src/prep/api/routers/llm.py:1302`
- `src/prep/api/routers/llm.py:1558`
- `src/prep/api/routers/llm.py:1615-1617,1738`
- `src/prep/core/llm_client.py:1115`
- `packages/ui/src/components/llm/EndpointManager.tsx:28`

#### llm/new-2: Token-usage aggregation is always zero (audit 'llm_call' events carry no tokens)

Severity: medium. Fix effort: S.

llm_client records its audit event before dispatch with only num_predict and prompt_chars, under the type 'llm_call'. AuditLog.get_token_usage aggregates only 'llm_api_call', whose writer record_token_usage has no callers. Every consumer therefore reports 0 tokens: budget_enforcement, security_health and cost_estimation.

- `src/prep/core/llm_client.py:751-765`
- `src/prep/core/audit_log.py:302-325`
- `src/prep/core/audit_log.py:351-365`
- `src/prep/core/security_health.py:501`
- `src/prep/core/cost_estimation.py:163-165`

#### llm/new-3: Swarm soft-hold regression shipped with tests that would have caught it

Severity: medium. Fix effort: S.

Commit 8d67ff94 reports '239 hold/pause tests; 183 M3a/P1/orchestrator tests' run. Yet tests/test_swarm_orchestrator.py coordinator, synthesis and happy-path tests exercise the real _llm_call_with_timeout and must fail on the NameError. This points to a gap in which suites were run before the commit landed on main. Neither ruff F821 nor mypy, both of which would flag undefined names, appears to gate commits.

- `git show 8d67ff94 (commit message)`
- `tests/test_swarm_orchestrator.py:75-88`
- `src/prep/core/swarm_orchestrator.py:407-408`

### llm: dogfood notes from the verifier

- I did not use the SourcePrep MCP tools. These checks needed exact grep, git history and AST evidence, and the verifier rules are read-only, so I did not call prep_observe(save) to record dogfood observations.
- The daemon logs since 8d67ff94 (launchagent/daemon_20261115_223638.log, daemon_20261117_133329.log) contain no [Swarm lines, so the L1 NameError has no live occurrence yet. The evidence is static only.

## Cluster: indexing

Rust and Python indexing: language detection, import parsing, edge resolution, default excludes, freshness.

### indexing/I1: confirmed

Severity: medium. Fix effort: S.

Claim as checked:

> engine/crates/prep-walker/src/lib.rs (~349) maps only "js"|"jsx" to javascript and "ts"|"tsx" to typescript, so .mjs/.cjs/.mts/.cts files get language None and are never parsed into symbols or import edges. The same gap exists in roughly 15 other extension tables in Python and Rust; list every table you find (file:line) and whether each covers mjs/cjs/mts/cts.

What is true:

The Rust detect_language at engine/crates/prep-walker/src/lib.rs:344-370 maps only ts|tsx to typescript (:348) and js|jsx to javascript (:349). It has no arm for mjs, cjs, mts or cts, so those files get language None. prep-graph lib.rs:1021-1038 then adds only a file node and skips parse_file. The Python fallback has the same gap: trace/utils.py:39-40 with TYPESCRIPT_EXTENSIONS={.ts,.tsx,.js,.jsx} at trace/models.py:16. The default include globs also leave these extensions out (walker default lib.rs:58-88; repo_profile.py:474-481; trace builder fallback builder.py:113-133), so by default the files are usually not walked at all. I counted 24 extension tables. Only 2 cover any of the four extensions, and both cover just mjs and cjs: config_manager.py:66-67 (UI default include_globs) and atlas/markdown_links.py:56 (regex). No table covers mts or cts. The 22 tables with none of the four: Rust: prep-walker lib.rs:344-370 (detect_language) and lib.rs:58-88 (default include); prep-parser typescript.rs:28 (grammar pick by .ts/.tsx suffix); prep-graph lib.rs:340-341 (alias resolution extensions and index files), lib.rs:515-521 (TG-1 resolution extensions and index files), lod.rs:163, role_projection.rs:250-267. Python: trace/models.py:16; trace/utils.py:40; trace/analyzers/js_analyzer.py:149 and :231-232; trace/builder.py:115; trace/coverage.py:70; repo_profile.py:228, :250, :298-320 (CODE_EXTS), :413-416 (language detection), :479-481; index.py:1359; todo_scanner.py:58-61 and :170; augmenter.py:782-787; content_class.py:41-43; atlas/role_projection.py:54, :82, :84; mcp/tool_hi.py:134-136; api/routers/architecture.py:191-194; query_analyzer.py:10; services/pipeline/orchestrator.py:4229-4233.

Evidence read:

- `engine/crates/prep-walker/src/lib.rs:344-370`
- `engine/crates/prep-walker/src/lib.rs:58-88`
- `engine/crates/prep-graph/src/lib.rs:1021-1038`
- `engine/crates/prep-parser/src/typescript.rs:28`
- `engine/crates/prep-graph/src/lib.rs:340-341`
- `engine/crates/prep-graph/src/lib.rs:515-521`
- `engine/crates/prep-graph/src/lod.rs:163`
- `engine/crates/prep-graph/src/role_projection.rs:250-267`
- `src/prep/core/trace/models.py:16`
- `src/prep/core/trace/utils.py:39-40`
- `src/prep/core/trace/analyzers/js_analyzer.py:149,231-232`
- `src/prep/core/trace/builder.py:113-133`
- `src/prep/core/trace/coverage.py:70`
- `src/prep/core/repo_profile.py:228,250,298-320,413-416,479-481`
- `src/prep/services/config_manager.py:62-67`
- `src/prep/core/atlas/markdown_links.py:56`
- `src/prep/core/index.py:1359`
- `src/prep/core/todo_scanner.py:58-61,170`
- `src/prep/core/content_class.py:41-43`
- `src/prep/core/augmenter.py:782-787`
- `src/prep/core/atlas/role_projection.py:54,82,84`
- `src/prep/mcp/tool_hi.py:134-136`
- `src/prep/api/routers/architecture.py:191-194`
- `src/prep/core/query_analyzer.py:10`
- `src/prep/services/pipeline/orchestrator.py:4229-4233`

Fix location: engine/crates/prep-walker/src/lib.rs detect_language; src/prep/core/trace/models.py TYPESCRIPT_EXTENSIONS + utils.py; repo_profile include-glob recommendation; prep-graph resolver extension lists

Fix sketch: Map mjs/cjs to javascript and mts/cts to typescript in both detect_language implementations. Add the four extensions to the include-glob recommendation and to the resolver extension and index-file lists. Make the typescript.rs grammar choice cover .mts and .cts. Ideally derive every table from one shared constant per language.

Verifier notes: The 'roughly 15 other tables' estimate holds: I found 22 besides the walker. Severity is medium because the gap only bites ESM/CJS-heavy repos, and by default those files are excluded at the glob stage anyway.

### indexing/I2: confirmed

Severity: critical. Fix effort: S.

Claim as checked:

> src/prep/services/pipeline/post_flight.py (~200-215) builds the CodeIndex with an empty path list when the project never set a scope ("empty_scope" -> embed nothing), while src/prep/api/routers/projects/build.py (~40-58) already has tri-state handling (None = all). Confirm both and whether a shared helper exists.

What is true:

post_flight.trigger_code_index_build (post_flight.py:185-226) sets included_paths = sorted(compute_index_membership(project_id)) at :208. compute_index_membership (project_helpers.py:692-708) returns set(cfg.get('included_paths') or []) plus named-scope paths, so a project that never set a scope gets []. index.py:412-433 treats [] as 'embed nothing', and index.py:716-760 then writes an empty index (mode='empty_scope') with a fresh empty FTS. That replaces any earlier full CodeIndex. The build runs after every deep_enrichment group (orchestrator.py:3308-3309). No project-creation path writes included_paths (grep found no writer outside the scope endpoints), so freshly imported projects are exposed. projects/build.py:34-58 does have tri-state handling: if neither the 'included_paths' key nor any named scope exists, it passes None, which means the full repo. There is no shared helper; tri-state is decided three different ways: build.py:50-58 (checks key presence plus named scopes), watch.py:112 (raw cfg.get, which ignores named scopes), and post_flight.py:208 / scope.py:48-50 (compute_index_membership, which collapses None to []).

Evidence read:

- `src/prep/services/pipeline/post_flight.py:185-226`
- `src/prep/services/project_helpers.py:692-708`
- `src/prep/core/index.py:405-433`
- `src/prep/core/index.py:705-760`
- `src/prep/services/pipeline/orchestrator.py:3302-3309`
- `src/prep/api/routers/projects/build.py:34-58`
- `src/prep/api/routers/projects/watch.py:112`
- `src/prep/api/routers/scope.py:39-50`

Fix location: src/prep/services/project_helpers.py (new resolve_included_paths helper); post_flight.py:208; watch.py:112; build.py:48-58

Fix sketch: Move build.py's key-presence plus named-scope tri-state logic into one helper, resolve_included_paths(project_id) -> Optional[list], that returns None when the scope was never touched. Call it from post_flight, build.py and the watcher. Add a regression test: deep enrichment on an unscoped project must not produce mode=empty_scope.

Verifier notes: The effect is a silent wipe of the semantic index after deep enrichment on any never-scoped project, not just an empty first build. The comment at build.py:40-46 documents the same failure class having been fixed once already on the manual-build path only.

### indexing/I3: confirmed

Severity: medium. Fix effort: S.

Claim as checked:

> engine/crates/prep-graph/src/lib.rs (~533) keys relative import specifiers globally by their raw string and resolves each from the first importer only (with prep-parser/src/typescript.rs ~726), so './utils' imported from two directories mis-wires edges.

What is true:

For every import specifier, prep-parser typescript.rs:726 (extract_import) and :234 (extract_export_from) emit the global node id stable_external_module_id(module) = 'ext:'+raw string (prep-parser lib.rs:163-165). In prep-graph resolve_imports, ext_importers collects every importer (lib.rs:497-511) but resolves from the first one only (lib.rs:529 ext_importers.get(ext_id).and_then(|v| v.first())). It then rewrites every edge targeting that ext id to the single resolved file (lib.rs:558-579). So './utils' imported from two directories wires both edges to the first importer's sibling. If the first importer's resolution fails, every importer stays unresolved. This affects only the default Rust engine; the Python fallback JSAnalyzer resolves relative specifiers per file (js_analyzer.py:63-79). The on-disk dogfood graph (.sourceprep/trace_edges.jsonl, built 2026-11-01) has 39 mis-wired relative JS/TS edges against 1527 correct ones. Examples: './types' x11; packages/ui/src/components/dashboard/index.ts './IndexStats' wired to docs/Phase13_Storybook/theme-examples/tremor-preview/src/components/IndexStats.tsx.

Evidence read:

- `engine/crates/prep-parser/src/typescript.rs:708-761`
- `engine/crates/prep-parser/src/typescript.rs:218-268`
- `engine/crates/prep-parser/src/lib.rs:163-165`
- `engine/crates/prep-graph/src/lib.rs:497-547`
- `engine/crates/prep-graph/src/lib.rs:558-589`
- `engine/crates/prep-graph/src/lib.rs:598-628`
- `src/prep/core/trace/analyzers/js_analyzer.py:63-79`
- `/Volumes/4TB-BAD/HumanAI/CoDRAG/.sourceprep/trace_edges.jsonl (empirical scan)`

Fix location: engine/crates/prep-graph/src/lib.rs resolve_imports

Fix sketch: For specifiers starting with ./ or ../, resolve per edge using that edge's own source file, rewriting each edge individually rather than keying rewrites by ext_id. Alternatively, resolve relative specifiers at parse time (typescript.rs has file_path) and emit file: targets directly, as the Python analyzer does.

Verifier notes: Collisions concentrate on common basenames (types, utils, index, client), and those are exactly the files that matter most for impact analysis.

### indexing/I4: confirmed

Severity: medium. Fix effort: S.

Claim as checked:

> engine/crates/prep-parser/src/markdown.rs (~357) resolves './sub/x.md' links against the repo root rather than the linking file's directory, a unit test (~592) locks that in, and reference/link edges are emitted even when the target does not exist (~175-215, ~417-447).

What is true:

extract_md_links calls normalize_path (markdown.rs:449-456), which strips a leading './'. './sub/x.md' therefore becomes 'sub/x.md', and resolve_path (:462-478) passes any slash-containing path that does not start with ./ or ../ through unchanged as repo-root-relative. A link to './sub/x.md' from docs/a/README.md resolves to 'sub/x.md', and so does 'sub/x.md'. Only bare filenames and explicit ../ links resolve against the linking file's directory. Tests lock in the parts rather than the combined case: test_extract_md_links (:584-598) asserts './docs/API.md' normalizes to 'docs/API.md' (:592), and test_path_resolution (:749-766) asserts 'src/main.py' passes through (:755). No test covers './sub/x.md' from a subdirectory. The edge loops (:175-219) emit references and links_to edges for every match whatever the target, and looks_like_file_path (:413-445) accepts any token with a short alphanumeric extension. prep-graph does not prune dangling edges (add_edge lib.rs:277-288; write_jsonl lib.rs:778-804), unlike the Python builder's sanitizer (builder.py:332-334). On disk: 14,839 of 20,065 references edges and 154 of 934 links_to edges have no target node. 59 of the dangling links_to would resolve if joined to the linking file's directory, e.g. docs/MCP_ONBOARDING.md -> Phase50_MCP-interfacing/MCP_CONFIGS.md.

Evidence read:

- `engine/crates/prep-parser/src/markdown.rs:20-22`
- `engine/crates/prep-parser/src/markdown.rs:175-219`
- `engine/crates/prep-parser/src/markdown.rs:340-365`
- `engine/crates/prep-parser/src/markdown.rs:413-445`
- `engine/crates/prep-parser/src/markdown.rs:449-478`
- `engine/crates/prep-parser/src/markdown.rs:584-598`
- `engine/crates/prep-parser/src/markdown.rs:749-766`
- `engine/crates/prep-graph/src/lib.rs:277-288`
- `engine/crates/prep-graph/src/lib.rs:778-804`
- `src/prep/core/trace/builder.py:325-336`
- `/Volumes/4TB-BAD/HumanAI/CoDRAG/.sourceprep/trace_edges.jsonl (empirical scan)`

Fix location: engine/crates/prep-parser/src/markdown.rs normalize_path/resolve_path; prep-graph build_trace before write_jsonl

Fix sketch: Resolve markdown link paths relative to the linking file unless they start with '/', and stop stripping './'. Keep the repo-root interpretation only for backtick references. After resolve_imports, drop or demote references and links_to edges whose target is not a file node. Update tests :592 and :755.

Verifier notes: Dangling edges inflate edge counts and feed I7's impact noise. Mis-resolved links lose real doc-to-doc edges.

### indexing/I5: confirmed

Severity: medium. Fix effort: S.

Claim as checked:

> The default exclude globs include '**/.*', which drops .github/ workflows from the index. Find the current default include/exclude lists (Rust walker defaults and Python config/repo_profile) and say exactly what dot-directories are excluded.

What is true:

'**/.*' is a default exclude in every Python path. It is added in effective_excludes (repo_policy.py:177), re-added on every policy load by auto-migration (repo_policy.py:205-213, so deleting it from repo_policy.json does not stick), and also appears in repo_profile.py:535, the index.py:279 fallback, config_manager.py:158 and audit/context.py:141. The Python matcher _is_relevant (trace/utils.py:80-105) also tries the pattern with '**/' stripped, so '.*' matches every path that starts with a dot, and '**/.*' matches any path containing '/.'. The Rust WalkConfig::default exclude list (prep-walker lib.rs:89-178) does NOT contain '**/.*'; it names specific dot-dirs. That default is only a safety net, though: the Python-resolved list is passed into each walk (trace/builder.py:97-105, 458-464). Net effect: every dot-file and dot-dir at any depth is excluded, including .github, .gitlab, .circleci, .azure, .devcontainer, .cargo, .mvn, .storybook, .eslintrc*, .prettierrc*. This contradicts repo_profile.py:114-131, which says those dirs 'fall through the walker by design'. The explicitly named dot-dirs are in DEFAULT_EXCLUDE_DIR_NAMES (repo_profile.py:41-111) plus .sourceprep (repo_profile.py:11-14). There is a second, independent gate for .github: the recommended include globs (repo_profile.py:463-524) never add *.yml or *.yaml, and all 12 tracked .github files are .yml, so workflows would be dropped even without '**/.*'. On disk: no .github nodes exist. Oddly, 10 nested dot-path file nodes did leak in (e.g. packages/ui/.storybook/main.ts, packages/*/.eslintrc.json), so enforcement is not uniform; I could not identify which producer added them.

Evidence read:

- `src/prep/core/repo_policy.py:145-185`
- `src/prep/core/repo_policy.py:188-219`
- `src/prep/core/repo_profile.py:41-131`
- `src/prep/core/repo_profile.py:463-541`
- `src/prep/core/index.py:266-284`
- `src/prep/services/config_manager.py:157-178`
- `src/prep/core/audit/context.py:141`
- `src/prep/core/trace/utils.py:80-105`
- `src/prep/core/trace/builder.py:95-150,458-464`
- `engine/crates/prep-walker/src/lib.rs:89-178`
- `engine/crates/prep-walker/src/lib.rs:226-232`
- `/Volumes/4TB-BAD/HumanAI/CoDRAG/.sourceprep/repo_policy.json`
- `/Volumes/4TB-BAD/HumanAI/CoDRAG/.sourceprep/trace_nodes.jsonl (empirical scan)`

Fix location: src/prep/core/repo_policy.py:177,209; repo_profile.py:535 and include-glob recommendation

Fix sketch: Replace the blanket '**/.*' with the explicit dot-dir catalog already in DEFAULT_EXCLUDE_DIR_NAMES, plus a dotfile-only glob that skips directories. Add a KEPT_DOT_DIRS allowlist (.github, .gitlab, .circleci, .devcontainer, ...) that the matcher honors. Add **/*.yml and **/*.yaml under those dirs to the recommended includes. Stop auto-migration from re-adding a glob the user removed.

Verifier notes: Claude Code can still read these files directly, so this is a context gap, not breakage.

### indexing/I6: partially

Severity: medium. Fix effort: S.

Claim as checked:

> No freshness signal: MCP responses (prep, prep_search) carry no index age / HEAD-moved / files-changed indicator; atlas staleness (src/prep/core/atlas/generator.py ~1720-1760) considers source churn but not a generator/parser version, and trace_manifest prep_version is a constant. Grep server.py and index.py for any staleness/freshness/indexed_at field reaching the client.

What is true:

Correct for the tool responses. In server mode, prep (tool_context, server.py:1342-1560) and prep_search carry no index age, files-changed count or HEAD indicator, and the common header (server.py:4951-4977) adds only [project: name]. The daemon does compute freshness: /projects/{id}/status returns stale, stale_since and stale_count from watcher and mtime checks (watch.py:25-63) plus index last_build_at. Clients can reach that only through the MCP resource prep://{id}/health (server.py:3532-3537, 3781-3824), which Claude Code does not read ambiently. tool_status (server.py:970-993) and tool_hi (server.py:3377-3384, tool_hi.py) contain freshness logic but nothing dispatches them in server mode; only mcp_direct.py calls its own versions. /context returns payload['atlas'] with generated_at and a hard-coded 'stale': False (search.py:256-263, 277-284, 1010-1011), and the MCP side's _format_context_response (server.py:1699-1715) drops that field anyway. Atlas is_stale (generator.py:1728-1752) checks only file existence, changeset added/modified/deleted, and the consumed run_id. It has no generator, prompt or parser version. trace_manifest has no prep_version field; its 'version' is the constant '1.0' (trace/models.py:13 used at builder.py:697; Rust prep-graph lib.rs:1091). Stage manifests carry prep_version = prep.__version__, which is hard-coded '0.1.0' (src/prep/__init__.py:7; provenance.py:22-28), so it never changes either. There is no HEAD-moved signal anywhere.

Evidence read:

- `src/prep/mcp/server.py:1342-1560`
- `src/prep/mcp/server.py:1699-1715`
- `src/prep/mcp/server.py:4951-4977`
- `src/prep/mcp/server.py:970-993`
- `src/prep/mcp/server.py:3377-3384`
- `src/prep/mcp/server.py:3532-3537`
- `src/prep/mcp/server.py:3781-3824`
- `src/prep/api/routers/projects/watch.py:25-63`
- `src/prep/api/routers/projects/search.py:256-284,1010-1011`
- `src/prep/core/atlas/generator.py:1728-1752`
- `src/prep/core/trace/models.py:13`
- `src/prep/core/trace/builder.py:686-716`
- `engine/crates/prep-graph/src/lib.rs:1089-1107`
- `src/prep/__init__.py:7`
- `src/prep/core/provenance.py:22-28`
- `src/prep/core/index.py:204`

Fix location: src/prep/mcp/server.py handle_tools_call header (≈4961-4977) and tool_context markdown; atlas/generator.py is_stale

Fix sketch: Fetch /status (cached a few seconds) in handle_tools_call and append one line to the header, e.g. 'index built <age> ago; N files changed since', plus HEAD-moved if git HEAD differs from the build-time HEAD (record the SHA in trace_manifest). Add an ATLAS_GENERATOR_VERSION and a parser/engine version to the manifests and have is_stale compare them. Remove the hard-coded stale:False.

Verifier notes: The data exists daemon-side; the gap is only in how it reaches the client.

### indexing/I7: confirmed

Severity: high. Fix effort: S.

Claim as checked:

> prep_impact counts markdown 'references'/'links_to' edges as dependents while src/prep/api/routers/pre_edit.py (~41) excludes them; and prep_impact on src/prep/core/llm_client.py reportedly missed ~11 of 21 code importers. Find how Python imports are turned into edges (Rust python analyzer and/or Python trace builder) and identify which import forms are missed (relative "from .x import", "from prep.core import llm_client", imports inside functions, "import prep.core.llm_client as x"). Spot-check 3 of: swarm_orchestrator.py, group_reasoning.py, concept_seeder.py, atlas/generator.py, audit/synthesizer.py, deepening.py, batch_strategy.py by reading their import lines.

What is true:

Markdown edges: get_impact_graph (trace/index.py:566-644) walks every in-edge with no edge-kind filter, and tool_impact (server.py:1886-1930) removes only external_module dependents. Markdown references and links_to edges therefore count as dependents, while pre_edit.py:40 excludes {'references','links_to','contains'}. The MCP call caps dependents at 30 (server.py:1912), and get_neighbors caps in-edges at 50 (index.py:399-449), so docs can crowd out code. On disk, 16 of the 26 in-edges to src/prep/core/llm_client.py are markdown references. Missed importers: the root cause is the default Rust Python analyzer, specifically extract_import_from (engine/crates/prep-parser/src/python.rs:421-461). (a) Its child loop (:436-445) assigns module_name for every dotted_name or relative_import child without checking the field, so for 'from M import a, b' the module name ends up as the LAST imported name ('b'). (b) dot_count counts '.' tokens among direct children (:439), but in tree-sitter-python 0.23.6 the dots sit inside relative_import>import_prefix (grammar.js:144-149, 161-166). dot_count is always 0, so add_relative_import_edge never runs and relative imports go down the absolute path. The resulting ext:<name> node is resolved in prep-graph only through the stem table or a lowercase public-symbol table (lib.rs:476-488, 690-720). Imports whose last name is private (_x) or a module constant (constants are not symbol nodes) stay unresolved. Missed forms: 'from .x import y' (relative level ignored) and 'from pkg.mod import a, B' when the last name is not a uniquely named public function or class. NOT missed: imports inside functions (captured since Phase 136 by the recursive walk at python.rs:62-99, tests :756-813); 'import prep.core.llm_client as x' (aliased_import name field at :404-413, then graph Strategy 2 adds the src/ prefix, lib.rs:647-670). 'from prep.core import llm_client' resolves only through the unique-stem fallback, which works for llm_client but is fragile. Spot checks against on-disk edges: swarm_orchestrator.py:24, group_reasoning.py:122/502/587/942, deepening.py:31, batch_strategy.py:60, audit/synthesizer.py:15, atlas/generator.py:20 and concept_seeder.py:641 all became ext:_parse_json_response, ext:TASK_MAX_CHARS, ext:_is_cloud_endpoint, ext:_get_llm_concurrency and similar. All 10 resolved code edges to llm_client.py came through the symbol table (import_str 'LLMClient' or 'batched_max_chars'). By grep, 11 importers have no edge: core/__init__, atlas/generator, audit/synthesizer, batch_strategy, concept_seeder, deep_analysis, deepening, goalposts_planner, group_reasoning, sprint_intelligence, swarm_orchestrator. That matches '~11 of 21'. The Python fallback analyzer (python_analyzer.py:144-150, ast.ImportFrom module plus level) is correct but is not the default engine.

Evidence read:

- `engine/crates/prep-parser/src/python.rs:421-461`
- `engine/crates/prep-parser/src/python.rs:391-419`
- `engine/crates/prep-parser/src/python.rs:62-99`
- `engine/crates/prep-parser/src/python.rs:708-731`
- `/Users/ericbintner/.cargo/registry/src/index.crates.io-6f17d22bba15001f/tree-sitter-python-0.23.6/grammar.js:144-173`
- `engine/crates/prep-graph/src/lib.rs:476-488`
- `engine/crates/prep-graph/src/lib.rs:640-720`
- `src/prep/core/trace/index.py:399-449`
- `src/prep/core/trace/index.py:566-644`
- `src/prep/mcp/server.py:1886-1930`
- `src/prep/api/routers/pre_edit.py:37-40`
- `src/prep/core/trace/analyzers/python_analyzer.py:144-150`
- `src/prep/core/swarm_orchestrator.py:24`
- `src/prep/core/group_reasoning.py:122,502,587,942`
- `src/prep/core/deepening.py:31`
- `src/prep/core/batch_strategy.py:60`
- `src/prep/core/audit/synthesizer.py:15`
- `src/prep/core/atlas/generator.py:20`
- `src/prep/core/concept_seeder.py:641`
- `/Volumes/4TB-BAD/HumanAI/CoDRAG/.sourceprep/trace_edges.jsonl (empirical scan)`

Fix location: engine/crates/prep-parser/src/python.rs extract_import_from; src/prep/core/trace/index.py get_impact_graph (or server.py tool_impact)

Fix sketch: Read node.child_by_field_name('module_name'). If it is a relative_import, count the dots in its import_prefix child and pass its dotted_name to add_relative_import_edge; otherwise use the dotted_name. Resolve with a src-layout-aware candidate list (also try src/, as graph Strategy 2 does). Add Rust tests that assert import_str and target for 'from a.b import c, D' and 'from .x import y'. Have get_impact_graph take edge_kinds and default to excluding references, links_to and contains, as pre_edit does.

Verifier notes: The I7 symptom has two causes, one parser-side and one in impact traversal. Fixing only the markdown filter would not recover the 11 missing importers.

### indexing/I8: confirmed

Severity: low. Fix effort: S.

Claim as checked:

> .tsx is parsed with the plain TypeScript grammar instead of the TSX grammar (prep-parser typescript.rs ~28).

What is true:

typescript.rs only has get_ts_language() = tree_sitter_typescript::LANGUAGE_TYPESCRIPT (:13-15) and the JavaScript grammar (:17-19). analyze() picks LANGUAGE_TYPESCRIPT for language=='typescript' or a .ts/.tsx suffix (:28-32), so .tsx files are parsed with the non-JSX TypeScript grammar. LANGUAGE_TSX is referenced nowhere in engine/. Any JSX makes tree-sitter produce ERROR nodes, and parse errors are silent because analyze still returns Ok. The measured damage is limited, though: in the on-disk graph, 83 of 478 .tsx files have zero symbols versus 64 of 175 .ts files, so .tsx symbol yield is not visibly worse.

Evidence read:

- `engine/crates/prep-parser/src/typescript.rs:13-19`
- `engine/crates/prep-parser/src/typescript.rs:28-32`
- `engine/crates/prep-parser/Cargo.toml:17`
- `/Volumes/4TB-BAD/HumanAI/CoDRAG/.sourceprep/trace_nodes.jsonl (empirical scan)`

Fix location: engine/crates/prep-parser/src/typescript.rs:28

Fix sketch: Select tree_sitter_typescript::LANGUAGE_TSX when the path ends with .tsx (and LANGUAGE_TYPESCRIPT for .ts/.mts/.cts). Add a test that a .tsx component with JSX yields its function symbol and call edges.

Verifier notes: Likely costs call edges inside JSX more than top-level symbols or imports.

### indexing: new findings raised by the verifier

#### indexing/new-1: Rust Python analyzer wires 'from X import name' imports to unrelated files with a same-named public symbol

Severity: high. Fix effort: S.

Because extract_import_from keys the edge on the last imported name, stdlib or third-party imports become ext:<Name> nodes. prep-graph Strategy 3 then matches them case-insensitively against a global public-symbol table (lib.rs:476-488, 693-697). That table is built from HashMap iteration with or_insert_with, so which file wins on a name collision can change between builds. On disk, 184 'from pathlib import Path' edges point at src/prep/core/swarm_event_logger.py (method `path` at :71), and 24 typing 'List' edges point at src/prep/services/role_overrides_store.py (method `list` at :109). prep_impact on those files reports fake dependents, and hub and coupling metrics are inflated.

- `engine/crates/prep-parser/src/python.rs:436-446`
- `engine/crates/prep-graph/src/lib.rs:104-109`
- `engine/crates/prep-graph/src/lib.rs:476-488`
- `engine/crates/prep-graph/src/lib.rs:690-697`
- `src/prep/core/swarm_event_logger.py:71`
- `src/prep/services/role_overrides_store.py:109`
- `/Volumes/4TB-BAD/HumanAI/CoDRAG/.sourceprep/trace_edges.jsonl (184 Path->swarm_event_logger.py, 24 List->role_overrides_store.py)`

#### indexing/new-2: Freshness fields that exist are dead or hard-coded

Severity: low. Fix effort: S.

The /context atlas metadata always reports 'stale': False (search.py:261, 282) whatever the atlas state, and the MCP formatter drops that metadata anyway. In server mode, tool_status and tool_hi both compute stale and built_at, but no MCP tool name dispatches either one. Only the prep://{id}/health resource carries real staleness.

- `src/prep/api/routers/projects/search.py:256-284`
- `src/prep/mcp/server.py:970-993`
- `src/prep/mcp/server.py:3377-3384`
- `src/prep/mcp/server.py:1699-1715`

### indexing: dogfood notes from the verifier

- The on-disk dogfood CodeIndex (/Volumes/4TB-BAD/HumanAI/CoDRAG/.sourceprep/manifest.json, built 2026-11-01) covers only 2 files and 80 chunks (files_total=2, chunks_code=0). prep_search's semantic layer for this repo is therefore close to empty. The cause may be a user scope selection; I did not verify it.
- The empirical checks above read the main checkout's .sourceprep/*.jsonl, built 2026-11-01. Source line numbers come from worktree commit 5864bc6e, which is the same commit as pensive-mahavira.
- I did not call prep MCP tools in this read-only verification pass, so there is no tool-quality feedback from this run.

## Cluster: daemon-security

The daemon's HTTP surface: host validation, tokens, key storage, SSRF proxy, secret scanning.

### daemon-security/S1: confirmed

Severity: critical. Fix effort: M.

Claim as checked:

> The daemon REST API (FastAPI app in src/prep/server.py on 127.0.0.1:8400) has no Host-header validation / TrustedHostMiddleware, so it is exposed to DNS rebinding from a browser page; CORS does not stop simple cross-site requests from executing; the bearer token is optional and off by default. Identify the middleware stack, the default token state, and 3-5 concrete endpoints that would matter under rebinding (reads of repo file content, settings with API keys, state-changing build/delete).

What is true:

The FastAPI app has two middlewares and nothing that checks the Host header. The first is CORSMiddleware. Its allow_origin_regex accepts http(s)://localhost or 127.0.0.1 on any port, plus the tauri origins, with allow_credentials=True; PREP_CORS_ALLOW_ALL switches it to '*'. The second is an IPC-token middleware that only runs when the PREP_DAEMON_TOKEN env var is set, and it always exempts /health and /events. The only code that sets the token is the Tauri sidecar launcher. `prep serve` (cli.py), uvicorn and the documented launchagent/watchdog scripts never set it, so the token is off by default and security_health only warns. There is no TrustedHostMiddleware or Host allowlist anywhere in src/prep, so a DNS-rebound page acting as same-origin can call any endpoint. Without rebinding, CORS still lets simple requests execute: body-less POSTs such as /projects/{id}/pipeline/rebuild and /projects/{id}/build run cross-site. Pydantic-body endpoints need application/json, which forces a preflight. Endpoints that matter under rebinding: (1) GET /global/config returns the raw ui_config, including llm_config.saved_endpoints[].api_key; GET /settings does the same. (2) GET /projects/{id}/file returns the content of any file allowed by the project globs, with no .gitignore check. Combined with POST /projects, which accepts any existing directory such as ~/.ssh, and PUT /projects/{id} setting config.include_globs, this reads arbitrary files. (3) PUT /global/config can repoint a saved endpoint URL; a following body-less POST /projects/{id}/pipeline/rebuild then sends source code and the bearer key to the attacker. (4) DELETE /projects/{id}/index/destroy and DELETE /projects/{id}?purge=true destroy data. (5) /mcp/sse allows a request with no Origin header, which is what a same-origin rebound GET sends, and /mcp/message has no origin check, so a rebound page gets a full MCP session. The /api/llm/proxy/* endpoints fetch any URL the caller supplies and echo r.text, which makes them an SSRF primitive.

Evidence read:

- `src/prep/server.py:213-232 (CORSMiddleware, origin regex, allow_credentials=True)`
- `src/prep/server.py:235-251 (token middleware gated on os.environ PREP_DAEMON_TOKEN; /health,/events exempt)`
- `src/prep/dashboard/src-tauri/src/main.rs:110-112 (only place token is set)`
- `src/prep/cli.py:223-240 (serve: host 127.0.0.1, no token)`
- `src/prep/core/security_health.py:258-266 (no-token only 'warn')`
- `grep TrustedHost/add_middleware: only server.py:218,226,236 and mcp/transport.py:160`
- `src/prep/api/routers/system.py:361-364 (GET /global/config returns _load_ui_config raw)`
- `src/prep/api/routers/settings.py:68-72 (GET /settings get_all)`
- `src/prep/api/routers/projects/files.py:27-145 (file content endpoint, glob-gated only)`
- `src/prep/api/routers/projects/crud.py:52-76 (POST /projects any existing dir), 295-297, 639-660 (DELETE purge)`
- `src/prep/api/routers/pipeline.py:720-721 (rebuild, no body)`
- `src/prep/api/routers/trace_routes/enrichment.py:1376 (index/destroy)`
- `src/prep/api/routers/mcp_sse.py:83-97 (absent Origin allowed), 154-180 (/mcp/message no origin check)`
- `src/prep/api/routers/llm.py:1336-1344,1535-1538 (proxy fetch of caller URL)`
- `.venv fastapi/routing.py:415-417 (JSON body requires application/json)`

Fix location: src/prep/server.py:213-251; src/prep/cli.py serve; scripts/install_launchagent.sh

Fix sketch: Add TrustedHostMiddleware(allowed_hosts=['127.0.0.1','localhost','[::1]','tauri.localhost']), or reject any Host header not in that set. Generate a per-install token in data_dir with mode 0600 and require it by default, letting the MCP server and dashboard read it. Reject state-changing requests whose Origin is not on the allowlist. Redact api_key from GET /global/config and /settings.

Verifier notes: Preconditions: the user visits an attacker page while a daemon without a token runs (the CLI and launchagent default), and rebinding to 127.0.0.1 succeeds. Chrome's local-network-access prompts reduce this in Chrome; Safari and Firefox are still exposed. Rated critical under the rubric because it is a real exposure: key theft, arbitrary file read, and source exfiltration through a repointed endpoint. Downgrade to high if the synthesis treats rebinding as needing too much attacker effort. POST /projects is limited by the projects_max tier.

### daemon-security/S2: partially

Severity: medium. Fix effort: S.

Claim as checked:

> Secret-bearing files: walker excludes cover the .env/ directory but not .env files, *.pem, *.key, id_rsa, credentials.json, kubeconfig, service-account JSON (engine/crates/prep-walker/src/lib.rs ~60-110; src/prep/core/repo_profile.py ~40-150). With DEFAULT include globs, which secret-bearing file types can actually be indexed and served through MCP? Is there any serve-time secret redaction (grep content_sanitizer, dlp, redact)?

What is true:

The Rust walker defaults do exclude only the .env/ directory and nothing secret-specific. Python DEFAULT_EXCLUDE_DIR_NAMES also lists 'env' and '.env' as directories only. That does not decide what is indexed. The effective default exclude_globs for every new project include '**/.*', which drops all dotfiles and dot-directories: .env, .env.local, .npmrc, .netrc, .aws/, .ssh/, .kube/. CodeIndex also has its own fallback that adds '**/.*'. Default include globs form a whitelist, so *.pem, *.key, id_rsa and an extensionless kubeconfig are NOT indexed by default. Secret-bearing types that ARE indexed with default globs: credentials.json and service-account JSON (**/*.json), k8s Secret manifests, kubeconfig.yaml and docker-compose files (*.yaml/*.yml), non-dot env files such as prod.env or app.env.local (**/*.env, **/*.env.*), *.tfvars, *.properties, *.ini/*.cfg/*.conf, Maven settings.xml (*.xml) and *.sql dumps. The CodeIndex build honours only the ROOT .gitignore (use_gitignore defaults to True, pathspec on repo_root/.gitignore), so files that are committed or ignored only by a nested .gitignore are embedded. Matching chunks are served verbatim through MCP prep_search, and the LOD path re-reads the file from disk. There is no serve-time redaction. An index-time scan (secret_scan.apply_secret_policy) exists but defaults to 'off' (team_config index_secret_scan='off'). redact_secrets_in_content runs only on LLM prompts, and only with admin-configured redact_patterns, which are empty by default. GET /projects/{id}/file applies globs but no gitignore check.

Evidence read:

- `engine/crates/prep-walker/src/lib.rs:57-182 (default include list has no json/yaml/env; exclude has only **/.env/** at 107)`
- `src/prep/core/repo_profile.py:41-51 (.env as dir name), 531-541 (recommended excludes add **/.*)`
- `src/prep/services/config_manager.py:41-156 (default includes: 45 *.json, 142-144 *.properties/*.env/*.env.*, 153 *.tfvars), 158 ('**/.*' exclude)`
- `src/prep/api/routers/projects/crud.py:106-108 (new projects copy default globs)`
- src/prep/core/index.py:268-286 (fallback excludes incl. **/.*), 336-349 (root .gitignore only), 376-394 (glob + exclude + gitignore filter), 445-449 (secret scan resolved per build)
- `src/prep/core/secret_scan.py:13-22,48 (default 'off')`
- `src/prep/core/team_config.py:209,319 (index_secret_scan='off')`
- `src/prep/core/llm_client.py:743-744 (redact only on LLM prompt)`
- `src/prep/core/content_sanitizer.py:414-441 (redact_secrets_in_content needs admin patterns)`

Fix location: src/prep/services/config_manager.py:41-178; src/prep/core/team_config.py:209

Fix sketch: Default index_secret_scan to 'redact'. Add secret-name excludes to the defaults: **/*credentials*.json, **/*service-account*.json, **/*.tfvars, **/*.env, **/*.env.*, **/*secret*.y*ml, **/*.pem, **/*.key, **/id_rsa*. Apply detect_secrets redaction in the /context and /file response paths as a backstop.

Verifier notes: The claim was wrong that .env files are not excluded: dot-prefixed .env files are excluded by '**/.*'. It was also wrong that *.pem/*.key/id_rsa/kubeconfig are indexable: they are not under the default include whitelist. The real exposure is committed non-dot config files that hold secrets.

### daemon-security/S3: partially

Severity: medium. Fix effort: S.

Claim as checked:

> LLM API keys are stored in plaintext in ui_config (src/prep/server.py ~520-600); the Gemini branch puts the key in the URL query string (src/prep/core/llm_client.py ~1234-1276); requests calls carrying keys do not set allow_redirects=False; check whether URLs or exceptions containing keys are logged.

What is true:

API keys are stored in plaintext in llm_config.saved_endpoints[].api_key. config_manager.save_ui_config writes the key twice: to the SQLite settings store via settings_store.import_from_dict, and as plain JSON in <data_dir>/ui_config.json. Neither copy is encrypted, kept in a keychain or chmod-ed. server.py:600 only reads the key; it does not store it. On this machine ui_config.json and prep_settings.db are 0644 inside a 0755 directory, and ui_config holds a live api_key for an openai-compatible endpoint (only presence was checked, not the value). The Gemini branch passes the key as a query parameter: llm_client generate, the health check, and the three llm.py proxy endpoints. requests' raise_for_status message contains the full URL ('... for url: <url>?key=AIza...'). A Gemini error therefore puts the key into log lines that format the exception: augmenter.py:927/1124/1208/1300/1372/2293, cluster.py:1322 and atlas/generator.py:268. ConnectionError text includes the URL too, and the proxy endpoints echo str(e) back in API responses. No log-redaction filter exists. No requests call in src/prep sets allow_redirects=False. requests 2.32 strips only the 'Authorization' header on a redirect to another host, so the custom x-api-key (Anthropic) and api-key (Azure) headers would follow such a redirect. The Google query key is not re-sent, because the redirect goes to the Location URL.

Evidence read:

- `src/prep/services/config_manager.py:476-499 (dual plaintext write), 388-419 (load)`
- `src/prep/services/settings_store.py:136,180,262,313 (json.dumps, no encryption; grep keyring/encrypt empty)`
- `src/prep/server.py:576-600 (reads endpoint api_key)`
- `ls -la ~/.local/share/sourceprep: ui_config.json and prep_settings.db -rw-r--r--, dir drwxr-xr-x`
- `src/prep/core/llm_client.py:1234-1256 (Gemini params={'key':...} + raise_for_status), 1459-1461 (health check), 1113 (x-api-key), 1208 (api-key)`
- `src/prep/api/routers/llm.py:1339-1341,1397 (str(e) echoed), 1536-1538,1571, 1717-1722,1775`
- `src/prep/core/augmenter.py:927,1124,2293 (logger formats exception)`
- `requests 2.32.3 Response.raise_for_status ('for url: {self.url}'); SessionRedirectMixin.rebuild_auth strips only Authorization`
- `grep allow_redirects src/prep: no matches; grep logging.Filter: none`

Fix location: src/prep/core/llm_client.py:1255-1256,1460; src/prep/api/routers/llm.py:1339,1536,1717; src/prep/services/config_manager.py:476-499

Fix sketch: Send the Gemini key in the x-goog-api-key header instead of ?key=. Install a logging.Filter that scrubs key=..., sk-..., AIza... and similar patterns, and scrub str(e) before returning it. Write ui_config.json and the DB with mode 0600 (os.open with 0o600), or move keys to the OS keychain. Set allow_redirects=False on calls that carry keys.

Verifier notes: Plaintext storage, the 0644 file mode and exposure through GET /global/config (see S1) combine into the worst practical path. The redirect leak is low-likelihood because it requires the configured provider itself to redirect.

### daemon-security/S4: confirmed

Severity: low. Fix effort: S.

Claim as checked:

> tools/prep_pre_edit_hook.py reads the daemon URL from the repository's .sourceprep/project.json, so a malicious repo could point hook traffic (edited file paths) at a remote host.

What is true:

tools/prep_pre_edit_hook.py walks up from the edited file to the first .sourceprep/project.json and takes data['daemon'] as the daemon base URL, with no check for loopback or scheme. This happens only when PREP_PROJECT_ID is unset. The hook then sends a GET with the project id and the edited file's path. The path is relative to the CWD, or absolute when the file is outside the CWD. The response's data.brief is injected verbatim into Claude Code as hookSpecificOutput.additionalContext. A malicious cloned repo can therefore both exfiltrate edit paths to a remote host and inject arbitrary context into the agent on every Edit or Write. Mitigating factors: the hook is opt-in, the tools/ directory is not part of the shipped package, and the MCP server's pointer resolution uses only the 'id' field, never 'daemon'. The docstring suggests wiring the hook globally in ~/.claude/settings.json, which makes every repo a potential source.

Evidence read:

- `tools/prep_pre_edit_hook.py:42-58 (returns data.get('daemon')), 74-79, 81-95 (urlopen to that URL with path), 100-112 (brief -> additionalContext)`
- `tools/prep_pre_edit_hook.py:14-28 (opt-in, global settings suggested)`
- `src/prep/core/project_registry.py:499-518 (pointer exposes daemon field)`
- `src/prep/mcp/server.py:828-865 (MCP uses pointer id only)`

Fix location: tools/prep_pre_edit_hook.py:54

Fix sketch: Ignore the pointer's 'daemon' field, or accept it only when urlparse(...).hostname is in {127.0.0.1, localhost, ::1} and the scheme is http. Default to PREP_DAEMON_URL or 127.0.0.1:8400.

Verifier notes: Becomes medium if the hook is productized or installed by default; the additionalContext injection channel is the more serious half.

### daemon-security/S5: partially

Severity: medium. Fix effort: M.

Claim as checked:

> Prompt-injection handling at serve time: src/prep/core/index.py wraps retrieved context in a "TREAT IT STRICTLY AS DATA" comment; src/prep/core/content_sanitizer.py escapes fences, strips invisible Unicode. Determine which MCP outputs bypass both (observations, concepts, LLM-written summaries, atlas, archeology, prompts/get).

What is true:

The 'TREAT IT STRICTLY AS DATA' fence and sanitize_output (fence escaping plus invisible-Unicode stripping) run only in CodeIndex.get_context and LayeredIndex.get_context. Those are reached only when /projects/{id}/context is called with structured=False, which is the ContextRequest default. The main MCP prep_search path sends structured=True. Both structured branches end in _apply_lod_compression, which rebuilds the context string from chunks with no data fence and no sanitize_output. LODExtractor re-reads raw file content from disk, and augmented LLM summaries and knowledge-fallback chunks are mixed in. get_context_structured itself never calls sanitize_output, and its primer blocks are not even fenced. MCP outputs that bypass both protections: prep_search (EXPLAIN/structured); prep() ambient context through _assemble_ambient_context, plus the atlas and archeology L0 appended in the MCP layer; prep_concepts and prep_observe responses (no sanitize in their routers, stores or src/prep/mcp); atlas and archeology content, which is LLM-written; and prompts/get 'prep-archeology', which embeds the LLM-written L1 JSON and L3 narrative inside a USER-role message. Even on the sanitized path, _inject_concepts prepends concepts before the fence header, _inject_observations appends observations after the END marker, and _prepend_atlas places the atlas outside the fence. The only MCP caller of structured=False with a query is the audit fix-plan. Two flaws in the sanitized path itself: the fence escape runs on the already-assembled string, so it also breaks the wrapper's own ``` fences; and file content can contain a literal '<!-- END OF RETRIEVED CONTEXT -->' to spoof the boundary.

Evidence read:

- src/prep/core/index.py:1494-1537 (fence + sanitize_output in get_context), 1515 then 1533 (escape mangles wrapper fences; regex test: '```' -> '``'')
- `src/prep/core/index.py:1539-1718 (get_context_structured: no sanitize; primer unfenced at 1622)`
- `src/prep/core/layered_index.py:217,250-256`
- src/prep/mcp/server.py:1078-1100 (prep_search payload structured=True), 3096-3102 (only structured=False with query), 1362-1378 (ambient query ''), 1597-1607 (archeology L0 appended)
- `src/prep/api/routers/projects/models.py ContextRequest structured=False default`
- src/prep/api/routers/projects/search.py:310-465 (_apply_lod_compression rebuilds context, no fence/sanitize), 1183-1189 (ambient), 1456-1530 and 1532-1600 (structured branches), 104-146 (_inject_concepts prepends), 152-191 (_inject_observations appends after END marker), 197-238 (_prepend_atlas)
- `grep sanitize in src/prep/mcp/*, api/routers/{observations,concepts,archeology}.py, projects/*.py, concept_store/observation_store: no matches`
- `src/prep/mcp/server.py:4161-4216 (prep-archeology prompt embeds L1/L3 in user-role message)`

Fix location: src/prep/api/routers/projects/search.py:_apply_lod_compression + _assemble_ambient_context + /context return; src/prep/mcp/server.py tool result formatting

Fix sketch: Apply sanitize_output once, at the /context response boundary (and in MCP _format_context_response and the concept/observation/atlas/archeology formatters), after all injections. Escape content before wrapping it, not after. Neutralize the boundary-marker strings inside content. Present the archeology dossier as a resource or under an assistant/data framing rather than as user-role text.

Verifier notes: The claim's description of index.py and content_sanitizer is accurate, but those protections cover only a path that the main MCP search does not use. The fence is advisory in any case; invisible-Unicode stripping is the substantive control, and the main MCP paths skip it.

### daemon-security: new findings raised by the verifier

#### daemon-security/new-1: Rust walker include-glob overrides beat .gitignore, so gitignored secret files are walked

Severity: medium. Fix effort: S.

prep-walker builds include globs as ignore::overrides whitelist entries. In ignore 0.4.23, a matching override returns before .gitignore is consulted, so any gitignored FILE that matches an include glob is returned even with respect_gitignore=true. Examples: credentials.json, *.tfvars, prod.env in a directory that is not ignored. A gitignored directory is still pruned. walk_for_source and the Rust trace build (build_trace receives the project include globs) are affected. The Python CodeIndex embedding build is not, because it applies the root .gitignore separately. The result is that gitignored config and secret files can enter the trace graph and the config-augmentation LLM path (augmenter 'config' calls).

- `~/.cargo/registry/src/index.crates.io-6f17d22bba15001f/ignore-0.4.23/src/dir.rs:376-389 (overrides highest precedence)`
- `ignore-0.4.23/src/overrides.rs:96-108`
- `engine/Cargo.lock:214-216 (ignore 0.4.23)`
- `engine/crates/prep-walker/src/lib.rs:205-233 (include globs as overrides; git_ignore set separately)`
- `src/prep/core/trace/builder.py:458-464 (Rust build_trace with project include/exclude globs)`
- `src/prep/core/augmenter.py:1372 (config-file LLM augmentation)`

#### daemon-security/new-2: API-key config files are world-readable (0644) in a 0755 data dir

Severity: medium. Fix effort: S.

save_ui_config uses Path.write_text with the default umask and the settings DB is created the same way. On this machine both files hold plaintext LLM keys and any local user can read them. data_dir() mkdirs with default permissions.

- `src/prep/services/config_manager.py:497-499`
- `src/prep/core/paths.py data_dir mkdir (no mode)`
- `ls -la ~/.local/share/sourceprep/{ui_config.json,prep_settings.db}: -rw-r--r--; dir drwxr-xr-x`

#### daemon-security/new-3: LLM proxy endpoints are an unauthenticated SSRF primitive

Severity: low. Fix effort: S.

/api/llm/proxy/models, /proxy/test and /proxy/test-model make the daemon fetch a caller-supplied URL and return the status plus r.text[:100-200] or str(e). With the default no-token daemon and the DNS-rebinding exposure from S1, this lets a web page probe and read internal-network HTTP services through the daemon.

- `src/prep/api/routers/llm.py:1336-1344, 1514-1571, 1602-1775`

### daemon-security: dogfood notes from the verifier

- SourcePrep MCP tools were not used in this verification pass; all evidence came from direct file reads and grep in the isolated worktree at commit 5864bc6e.

## Cluster: client-contract

Claude Code's documented MCP client behaviour (Part A, official docs) and observed client identities (Part B, audit log).

### client-contract/A1: confirmed

Severity: none. Fix effort: n/a.

What is true:

Tool search is on by default: MCP tools are deferred and discovered on demand. Tool names are listed to Claude when a server connects, and full schemas load through ToolSearch. Tools marked alwaysLoad load upfront.

Evidence read:

- `https://code.claude.com/docs/en/mcp.md (Scale with MCP tool search; saved fetch toolu_01Qc4fiZL6VoqwWdf9vMoxmH.txt ~L578-595)`

Fix location: n/a

Verifier notes: The exact sentence 'only tool names and server instructions load at session start' was not quoted verbatim; the tool-name listing is supported by the 'lists the server's tool names' wording.

### client-contract/A2: confirmed

Severity: none. Fix effort: n/a.

What is true:

_meta["anthropic/alwaysLoad"]: true in a tools/list entry loads that tool upfront. The server's configuring user can override it: alwaysLoad false in the server config keeps all its tools deferred (requires v2.1.287). A server-level alwaysLoad: true config field exists for all server types, and startup waits up to the 5 s connect timeout for those tools.

Evidence read:

- https://code.claude.com/docs/en/mcp.md 'Mark a tool to load upfront or stay deferred' and 'Exempt a server from deferral' (saved toolu_01Qc4fiZL6VoqwWdf9vMoxmH.txt ~L555-571, ~L640-662)

Fix location: n/a

Verifier notes: The claim omitted the user-side override, which the docs state explicitly.

### client-contract/A3: confirmed

Severity: none. Fix effort: n/a.

What is true:

_meta["anthropic/maxResultSizeChars"] in the tools/list entry raises the 50,000-char save-to-file threshold for that tool's text results, up to a 500,000-char ceiling. Image-returning tools stay subject to MAX_MCP_OUTPUT_TOKENS.

Evidence read:

- `https://code.claude.com/docs/en/mcp.md (saved toolu_01Qc4fiZL6VoqwWdf9vMoxmH.txt L304, L323, L332)`

Fix location: n/a

Verifier notes: Third-party only (not official): claudeissues 78478 reports Claude Desktop's code agent drops this _meta key while the CLI honors it. Relevant if SourcePrep relies on it for Desktop Code-tab sessions.

### client-contract/A4: confirmed

Severity: none. Fix effort: n/a.

What is true:

A successful text result with no image content, longer than 50,000 characters, is saved to a file for tools without the override, whatever its token count. MAX_MCP_OUTPUT_TOKENS (default 25,000) does not change this threshold. The 10,000-token warning is fixed.

Evidence read:

- `https://code.claude.com/docs/en/mcp.md (saved toolu_01Qc4fiZL6VoqwWdf9vMoxmH.txt L304, L311; first-half fetch summary)`

Fix location: n/a

Verifier notes: The docs say the result is 'saved to a file'. The phrase 'replaced in context with a file reference' is not quoted verbatim, though it is implied.

### client-contract/A5: confirmed

Severity: none. Fix effort: n/a.

What is true:

Server instructions and the description of a tool that loads upfront are capped at 4,096 chars. A deferred tool description (loaded through tool search) is capped at 16,384. CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH overrides both to one value. Tool search matches only the part within the shorter limit.

Evidence read:

- `https://code.claude.com/docs/en/mcp.md (saved toolu_01Qc4fiZL6VoqwWdf9vMoxmH.txt L542-551)`

Fix location: n/a

Verifier notes: Not checked: whether SourcePrep's server instructions (server.py _build_instructions) fit under 4,096 chars.

### client-contract/A6: confirmed

Severity: none. Fix effort: n/a.

What is true:

Hook handler types include mcp_tool, which calls a configured MCP tool. Its fields are server (required, or plugin:<plugin>:<server> for plugin servers), tool (required), and input (optional, supports ${path} substitution). Text output is treated like command-hook stdout. isError true gives a non-blocking error.

Evidence read:

- `https://code.claude.com/docs/en/hooks.md (MCP tool hook fields; fetched 2026-11-17)`
- `https://code.claude.com/docs/en/hooks-guide.md (five handler types)`

Fix location: n/a

Verifier notes: The full five-type list was not quoted in one place; mcp_tool itself is confirmed.

### client-contract/A7: confirmed

Severity: none. Fix effort: n/a.

What is true:

hookSpecificOutput.additionalContext is supported for SessionStart, SubagentStart, UserPromptSubmit, UserPromptExpansion, PreToolUse, PostToolUse, PostToolUseFailure, PostToolBatch, Stop, SubagentStop, and PostModelSwitch. It must be nested inside hookSpecificOutput; a top-level field is silently ignored. PreCompact and PostCompact are not in this list.

Evidence read:

- `https://code.claude.com/docs/en/hooks.md ('Add context for Claude' section)`
- `https://code.claude.com/docs/en/hooks-guide.md (UserPromptSubmit nesting rule; saved toolu_01CogWfhwhPoxaWZeYs1Z6U2.txt L636)`

Fix location: n/a

Verifier notes: The claim's four events are all correct. The list above is wider than the claim.

### client-contract/A8: partially

Severity: low. Fix effort: n/a.

What is true:

Hook output strings (additionalContext, systemMessage, initialUserMessage, and plain stdout) are each capped at 10,000 characters, measured per string even when several hooks run for one event. Longer output is saved to a file in the session directory and replaced by the path plus a 2,000-char preview. No setting raises this cap. Claude is not asked to read the file, so critical content must fit in the cap.

Evidence read:

- `https://code.claude.com/docs/en/hooks.md (limits section, fetched summary)`

Fix location: n/a

Verifier notes: The claim gave no numeric limit for hook context; this is the documented one. The 10,000-char rule is from a fetched summary, not raw text. The separate Bash output ceiling mentioned in the docs was not checked.

### client-contract/A9: refuted

Severity: low. Fix effort: n/a.

What is true:

PostCompact is a real event (lifecycle table: 'After context compaction completes'). Its decision control is 'None' (side effects such as logging or cleanup), and its exit code 2 shows stderr to the user only. No additionalContext or JSON output is documented for PostCompact, so the claim that it takes additionalContext is unsupported.

Evidence read:

- `https://code.claude.com/docs/en/hooks.md (lifecycle table; decision-control table row: 'Setup, Notification, SessionEnd, PostCompact, ... | None')`
- `https://code.claude.com/docs/en/hooks.md (exit-code table, PostCompact row)`

Fix location: n/a

Verifier notes: Verified from fetched summaries of the hooks reference. The PostCompact input schema was not read.

### client-contract/A10: partially

Severity: none. Fix effort: n/a.

What is true:

readOnlyHint marks a tool as changing nothing, and Claude Code runs its calls in parallel with other read-only calls. The docs give no effect on permission prompts or plan mode. idempotentHint means safe to repeat. The retry-once-on-closed-connection behaviour was not found in the pages read.

Evidence read:

- `https://code.claude.com/docs/en/mcp.md (annotations section; saved toolu_01Qc4fiZL6VoqwWdf9vMoxmH.txt L428-439)`

Fix location: n/a

Verifier notes: Parallelism is confirmed. The permission/plan-mode effect is unverified (not documented). The retry claim is unverifiable from what I read.

### client-contract/A11: confirmed

Severity: none. Fix effort: n/a.

What is true:

_meta["anthropic/requiresUserInteraction"] set to JSON true in a tools/list entry forces an approval prompt on every call. Non-boolean values are ignored. Hooks cannot approve such tools in plan mode.

Evidence read:

- `https://code.claude.com/docs/en/mcp.md (saved toolu_01Qc4fiZL6VoqwWdf9vMoxmH.txt L400-415)`
- `https://code.claude.com/docs/en/hooks.md (plan-mode exceptions, ~L624 and ~L958)`

Fix location: n/a

### client-contract/A12: confirmed

Severity: none. Fix effort: n/a.

What is true:

Claude Code answers roots/list with the session's launch directory plus each additional working directory (--add-dir, /add-dir, additionalDirectories). It sends notifications/roots/list_changed when that set changes. elicitation/create is served only in interactive terminal sessions; roots/list is served everywhere.

Evidence read:

- `https://code.claude.com/docs/en/mcp.md (roots and elicitation sections; first-half fetch summary)`

Fix location: n/a

Verifier notes: Verified from a fetched summary, not raw text. This is the spec's behaviour, but SourcePrep's server does not use it (see finding F2).

### client-contract/A13: unverifiable

Severity: none. Fix effort: n/a.

What is true:

No official page read documents Claude Code's handling of structuredContent, outputSchema, or resource_link in tool results.

Evidence read:

- `https://code.claude.com/docs/en/mcp.md (both halves read; the second half is raw text in saved toolu_01Qc4fiZL6VoqwWdf9vMoxmH.txt, and grep found no match)`

Fix location: n/a

Verifier notes: The first half was only available as a summary.

### client-contract/A14: confirmed

Severity: none. Fix effort: n/a.

What is true:

A tool call that sends neither a response nor a progress notification within the idle window is aborted. Progress notifications therefore reset the idle timer.

Evidence read:

- `https://code.claude.com/docs/en/mcp.md (CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT section, fetched summary)`

Fix location: n/a

### client-contract/A15: confirmed

Severity: none. Fix effort: n/a.

What is true:

Idle windows are 5 min (300 s) for HTTP, SSE, WebSocket, and claude.ai connector servers, and 30 min (1800 s) for stdio. CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT is in ms, and 0 disables it. A call still running after 2 min moves to the background.

Evidence read:

- `https://code.claude.com/docs/en/mcp.md (idle window and auto-background sections, fetched summary)`

Fix location: n/a

Verifier notes: The exact env var name for the 2-minute auto-background threshold was given in the summary as CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS; I did not confirm it in raw text.

### client-contract/A16: confirmed

Severity: none. Fix effort: n/a.

What is true:

SSE is deprecated in favour of HTTP. Claude Code tries HTTP first and falls back to SSE (requires v2.1.265+). A dropped HTTP/SSE server is retried up to 5 times with exponential backoff, starting at 1 s and doubling. The first HTTP/SSE connect is retried up to 3 times on transient errors.

Evidence read:

- `https://code.claude.com/docs/en/mcp.md (transport and reconnection sections, fetched summary)`

Fix location: n/a

Verifier notes: The stdio first-connect no-retry behaviour was not verified in what I read.

### client-contract/A17: partially

Severity: low. Fix effort: n/a.

What is true:

list_changed is honoured for tools, prompts, and resources in interactive terminal sessions, which refetch the full set without reconnecting. In -p mode and the Agent SDK, only the tool list is refreshed. If a refresh fails, the previously discovered set is kept.

Evidence read:

- `https://code.claude.com/docs/en/mcp.md (list_changed section, fetched summary)`

Fix location: n/a

Verifier notes: The claim is true only for interactive sessions.

### client-contract/A18: unverifiable

Severity: none. Fix effort: n/a.

What is true:

The official docs do not state the clientInfo.name or version Claude Code sends in initialize. Empirical strings are in B1-B4.

Evidence read:

- `https://code.claude.com/docs/en/mcp.md (both halves read; no clientInfo mention)`

Fix location: n/a

### client-contract/A19: confirmed

Severity: none. Fix effort: n/a.

What is true:

plugin.json name is the only required key. Plugins can bundle mcpServers, skills/, agents/, hooks/hooks.json, and commands. ${CLAUDE_PLUGIN_ROOT} is supported. userConfig values are referenced as ${user_config.KEY} only in MCP server config, LSP config, exec-form hook args, and skill/agent content (non-sensitive only). They are NOT substituted in shell-form hook commands, monitor commands, or headersHelper.

Evidence read:

- `https://code.claude.com/docs/en/plugins-reference.md (Fields table; Environment variables; User configuration; Fields that run through a shell)`

Fix location: n/a

Verifier notes: The claim omitted the shell-form exclusion, which the docs state explicitly.

### client-contract/A20: unverifiable

Severity: none. Fix effort: n/a.

What is true:

The naming pattern mcp__plugin_<plugin>_<server>__<tool> was not found in the pages read.

Evidence read:

- `https://code.claude.com/docs/en/plugins-reference.md (read; no tool-naming text)`

Fix location: n/a

Verifier notes: The plugin components page was not fetched.

### client-contract/A21: confirmed

Severity: none. Fix effort: n/a.

What is true:

Skill directories are .claude/skills/<name>/SKILL.md (project), ~/.claude/skills/<name>/SKILL.md (personal), and <plugin>/skills/<skill-name>/SKILL.md (plugin, invoked as /plugin-name:skill-name).

Evidence read:

- `https://code.claude.com/docs/en/skills.md (Choose where skills load table)`
- `https://code.claude.com/docs/en/plugins-reference.md (Standard layout)`

Fix location: n/a

### client-contract/A22: confirmed

Severity: none. Fix effort: n/a.

What is true:

Claude Code reads AGENTS.md directly (v2.1.277+) only when there is no CLAUDE.md, CLAUDE.local.md, or .claude/CLAUDE.md in the working directory or any directory above it. ~/.claude/CLAUDE.md and rules do not count. A CLAUDE.md that imports @AGENTS.md includes it.

Evidence read:

- `https://code.claude.com/docs/en/memory.md (AGENTS.md section, ~L353-380 of saved toolu_01JT3MsrdczRttvJiy9L4avr.txt)`

Fix location: n/a

Verifier notes: Relevant to SourcePrep: a repo with a CLAUDE.md gets none of the generated AGENTS.md unless it is imported.

### client-contract/A23: partially

Severity: none. Fix effort: n/a.

What is true:

The hook events named (SessionStart, UserPromptSubmit, PreCompact, PostCompact, CwdChanged, FileChanged) are all in the docs. The count '30+ events' was not verified.

Evidence read:

- `https://code.claude.com/docs/en/hooks.md (lifecycle and decision-control tables)`

Fix location: n/a

### client-contract/A24: confirmed

Severity: none. Fix effort: n/a.

What is true:

Elicitation is supported. Claude Code declares elicitation {form:{}, url:{}} on current connections (bare {} on older claude.ai connectors). It is shown as a dialog only in interactive sessions.

Evidence read:

- `https://code.claude.com/docs/en/mcp.md (Respond to MCP elicitation requests; saved toolu_01Qc4fiZL6VoqwWdf9vMoxmH.txt L444-479)`

Fix location: n/a

### client-contract/B1: partially

Severity: low. Fix effort: S.

What is true:

Claude Code CLI sends clientInfo.name exactly 'claude-code'. 125 audit_log mcp_tool_call rows carry it, first 2026-09-06 02:29:35 and last 2026-09-21 03:16:33 local. Its version is not recorded anywhere retained, and no daemon log line for it survives (launchagent logs start 2026-11-14). The docs and the server's version handling are not evidence for which Claude Code build sent it.

Evidence read:

- `/Users/ericbintner/.local/share/sourceprep/audit_log.db table audit_log (SELECT on event_type='mcp_tool_call', client='claude-code')`
- `/Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/pensive-mahavira-cf2a5d/src/prep/mcp/server.py:164-167 (comment), 3433-3439 (clientInfo read and log)`

Fix location: src/prep/mcp/server.py:4408 (audit details)

Fix sketch: Store client_version in the mcp_tool_call details so future versions are recoverable.

Verifier notes: The name is confirmed; the version is not. The 'claude-code' string covers the CLI, but the audit cannot separate other harnesses that use the same name.

### client-contract/B2: partially

Severity: medium. Fix effort: S.

What is true:

The Desktop / Code-tab path (via mcp-remote) does NOT send 'claude-code'. It sends clientInfo.name 'local-agent-mode-prep (via mcp-remote <ver>)' with version '1.0.0' (logged). Bridge versions seen in audit rows: 0.8.6, 0.13.5, 0.14.0, 0.14.2, 0.14.3, 0.15.1, 0.15.2, 0.16.6. This name accounts for 685 of the 1,026 mcp_tool_call rows that carry a client name. The '(via mcp-remote X)' suffix is part of the name string as logged; which component appends it is not established.

Evidence read:

- `audit_log.db table audit_log (GROUP BY client, mcp_tool_call)`
- launchagent/daemon_20261117_133329.log ('MCP client detected: name=local-agent-mode-prep (via mcp-remote 0.16.6) version=1.0.0', 53 log lines across launchagent logs)
- `server.py:3433-3439`

Fix location: src/prep/mcp/server.py:161-191, 33-37

Fix sketch: Add a pattern for 'local-agent-mode' (or the mcp-remote bridge), or classify by a Claude Desktop marker, with a unit test using the observed strings.

Verifier notes: The server's budget logic misclassifies this client, see finding F1.

### client-contract/B3: confirmed

Severity: none. Fix effort: n/a.

What is true:

The claude.ai connector sends 'claude-ai (via mcp-remote 0.16.6)' with version '0.1.0'. These appear in 12 'MCP client detected' log lines and have no mcp_tool_call audit rows.

Evidence read:

- `launchagent/*.log 'MCP client detected: name=claude-ai (via mcp-remote 0.16.6) version=0.1.0' (12 lines)`

Fix location: n/a

### client-contract/B4: unverifiable

Severity: none. Fix effort: n/a.

What is true:

Other observed clientInfo.name values: antigravity-client (107 calls, last 2026-11-01), rmcp (66, last 2026-11-09), Windsurf (6, last 2026-09-07), repro-sse-client (17, test harness), unknown (20, 2026-09-06). Cursor was not observed in any local data, and no versions are recorded for any of these.

Evidence read:

- `audit_log.db table audit_log (GROUP BY client)`

Fix location: n/a

Verifier notes: Cursor's string is unverifiable locally. The 1,088 rows with a null client predate the client field.

### client-contract/B5: unverifiable

Severity: none. Fix effort: n/a.

What is true:

No local evidence shows that any client sent roots in initialize params. The audit does not store initialize params, and the roots log line is at DEBUG (server.py:3398-3405), so it is absent from the retained INFO logs.

Evidence read:

- `server.py:3392-3426 (reads params.roots, rootUri, workspaceFolders from initialize)`
- `grep for roots/list, list_changed, notifications/roots under src/prep/mcp/ returned no matches`

Fix location: n/a

Verifier notes: The server reads roots from initialize params and never requests them via roots/list. See finding F2.

### client-contract: new findings raised by the verifier

#### client-contract/new-1: Desktop / Code-tab client gets the default (non-Claude) context budget and verbose instructions

Severity: medium. Fix effort: S.

The dominant named client, 'local-agent-mode-prep (via mcp-remote X)', contains none of the _CLIENT_BUDGETS substrings (gemini, claude, cursor, windsurf, cascade, copilot, qwen, cline, roo, continue). It therefore falls to _DEFAULT_BUDGET = 24,000 (server.py:179, 187-191), while 'claude-*' clients get 50,000 (server.py:167). The first-call boost (x1.5, server.py:208-210) and the tier (server.py:181-184) follow the base value. _build_instructions also checks only 'claude'/'gemini' (server.py:33-37), so this client gets the verbose unknown-client instructions. Per the project memory note, these bridge sessions are the Desktop Code tab, which is Claude Code. Observed: 685 of the 1,026 named mcp_tool_call rows.

- `server.py:161-191, 33-37, 208-210`
- `audit_log.db table audit_log (client counts)`
- `launchagent/daemon_20261117_133329.log (name line)`

#### client-contract/new-2: Workspace roots are read from initialize params, not via roots/list

Severity: medium. Fix effort: M.

server.py:3392-3426 reads params.roots (labelled 'MCP spec') plus rootUri and workspaceFolders from the initialize request. In the MCP spec the client advertises a roots capability and the server calls roots/list; Claude Code answers roots/list with the launch directory and --add-dir dirs, and sends roots/list_changed on change (mcp.md). A grep of src/prep/mcp/ finds no roots/list request and no list_changed handler. So for a compliant client the roots-based automatic project routing described in the function docstring receives nothing, and the failure is silent. I did not read the routing consumer, so the impact is inferred.

- `server.py:3392-3426`
- `https://code.claude.com/docs/en/mcp.md (roots section)`
- `grep -rn 'roots/list|list_changed|notifications/roots' src/prep/mcp/ -> no matches`

#### client-contract/new-3: Audit mcp_tool_call rows do not record client version

Severity: low. Fix effort: S.

details keys are tool, client, query, intent, result_chars, empty, error, elapsed_ms, args_keys. The version is only in an INFO log line (server.py:3437-3439), and the retained daemon logs start 2026-11-14. Versions for historical calls, including the Claude Code CLI 'claude-code' rows last seen 2026-09-21, cannot be recovered.

- `audit_log.db table audit_log (sample details JSON)`
- `server.py:3433-3439, 4408`

#### client-contract/new-4: Third-party report: Desktop code agent drops _meta maxResultSizeChars

Severity: low. Fix effort: n/a.

A third-party issue (claudeissues 78478) reports that Claude Desktop's code agent ignores the per-tool _meta[anthropic/maxResultSizeChars] key while the CLI honours it. It is not in official docs. Relevant only if SourcePrep sets this key for Desktop sessions; I did not check whether it does.

- `https://claudeissues.com/issue/78478-bug-claude-desktop-code-agent-drops-mcp-per-tool-meta-anthropic-maxresultsizecha`

### client-contract: dogfood notes from the verifier

- dogfood: prep_impact-style observations were not saved because this verifier is read-only. The parent could save F1 and F2 with prep_observe(category=bug) as dogfood: observations.
- dogfood: the audit_log table is named audit_log, not events as the brief said. Event rows are keyed by event_type, and client is a JSON key inside details.

## Cluster: occ-portability

What may be taken from open-claude-code under a DCO sign-off, and how good each candidate is.

### occ-portability/PROV: partially

Severity: high. Fix effort: n/a.

What is true:

Both licenses are plain MIT ('Copyright (c) 2025 rUv'), identical at the root and in v2. Provenance markers turned up by the grep: v2/src/index.mjs:6 says 'Based on ruDevolution decompilation of Claude Code v2.1.91.' and line 8 says 'Architecture mirrors the actual Claude Code internals'. That is the package entry point, so it covers all of v2/src. Individual files with their own markers are v2/src/config/settings.mjs:2 ('from decompiled source'), v2/src/permissions/checker.mjs:2 ('6 modes from decompiled Claude Code'), v2/src/tools/{read,write,edit,bash,grep,glob}.mjs:2 ('matches Claude Code's exact behavior'), v2/src/tools/registry.mjs:3 ('Mirrors Claude Code's tool dispatch') and v2/src/ui/commands.mjs:2 ('all 39 commands from Claude Code'). Scripts that exist to fetch, extract or decompile Anthropic's npm package: scripts/decompile-and-diff.mjs, validate-decompile-diff.mjs, upstream-source.mjs (extracts the embedded JS from the Bun ELF), check-claude-release.sh, ai-discovery.mjs, auto-update-capabilities.mjs, validate-source.mjs:1 ('Parse recovered source only') and format-diff-summary.py. Nothing matched in skills/ or .claude-plugin/. README.md:2 and :8 say 'Reverse Engineered' and 'built from decompiled source intelligence', while README:120 and :417 say 'clean-room implementation'. These statements contradict each other. None of the 17 candidate files has its own decompilation header, but every v2/src candidate falls under the index.mjs umbrella. Under DCO (b) a contributor cannot certify in good faith that this code is covered by an appropriate license, so v2/src gets reimplement-from-description at most, and checker/settings/tools/registry/commands get do-not-touch.

Evidence read:

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/LICENSE:1-3`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/LICENSE:1-3`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/index.mjs:6-8`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/config/settings.mjs:2`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/permissions/checker.mjs:2`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/tools/registry.mjs:3`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/ui/commands.mjs:2`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/scripts/validate-source.mjs:1`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/scripts/upstream-source.mjs:1-5`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/README.md:2,8,120,417`

Verifier notes: rudevolution/ is an empty directory in this checkout (it is probably a submodule) and has no LICENSE file.

### occ-portability/X1: partially

Severity: none. Fix effort: S.

Claim as checked:

> scripts/plugin-e2e.mjs: does it run the real pinned 'claude' CLI against a local mock /v1/messages (JSON + SSE) and count_tokens, with isolated HOME / CLAUDE_CONFIG_DIR, and assert injected text reached the model request?

What is true:

Provenance: header 'Real installers and Claude CLI; model transport is a deterministic local fixture.' (line 2). License MIT. No decompilation marker. The script runs whatever `claude` binary is on PATH (lines 43-80). It is pinned only in CI: verify.yml:26 and nightly.yml:79 install @anthropic-ai/claude-code@2.1.283 with --ignore-scripts. The local mock serves /messages/count_tokens as JSON {input_tokens:100} (line 54) and /messages as JSON or SSE depending on data.stream (lines 55-66), with a full message_start through message_stop event sequence. HOME, USERPROFILE, CLAUDE_CONFIG_DIR, npm prefix and npmrc are all isolated under a mkdtemp directory (lines 13-17). The injection check sets observed=true when JSON.stringify(data.messages) contains the skill's H1 title (line 57), and it is asserted for each of 3 skills (line 74). Quality: the harness is good. Weak points: the URL match is a loose includes('/messages'); any other endpoint gets a silent '{}' (line 67) instead of a failure; text injected into `system` instead of messages would not be detected; and `npx --yes skills@1.7.2` hits the network, so the run is not hermetic. Verdict: port-with-MIT-notice is legally possible, but SourcePrep would rewrite it in Python anyway, so reimplement-from-description is the practical route.

Evidence read:

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/scripts/plugin-e2e.mjs:2`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/scripts/plugin-e2e.mjs:13-17`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/scripts/plugin-e2e.mjs:52-76`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/.github/workflows/verify.yml:26-28`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/.github/workflows/nightly.yml:79-81`

Fix location: SourcePrep tests/e2e (new)

Fix sketch: Pytest fixture: start an aiohttp/http.server mock for /v1/messages (JSON + SSE) and /v1/messages/count_tokens. Run a pinned `claude --print` with tmp HOME and CLAUDE_CONFIG_DIR plus ANTHROPIC_BASE_URL. Fail on unknown paths. Assert that the prep MCP tool output or skill text appears in the captured request body.

### occ-portability/X2: confirmed

Severity: none. Fix effort: S.

Claim as checked:

> scripts/package-e2e.mjs mock provider.

What is true:

Provenance: header 'Test the actual distributable in an isolated installation, without real credentials.' (line 2). License MIT. No decompilation marker. The script tests OCC's own CLI, not the real claude CLI. The mock asserts the exact path (/v1/messages, or /chat/completions in OpenAI mode), the method and the auth header (lines 103-106). It asserts a streaming tool_use/tool_result round-trip carrying a random UUID marker (lines 143-165), an OpenAI non-stream tool-call round-trip (lines 116-141), a 401 producing a nonzero exit (lines 183-187), and a missing key producing a nonzero exit (lines 188-190). Assertion errors raised inside the server are captured into serverError and rethrown (lines 166-170, 177). Quality: strict and well built. There is no count_tokens endpoint and no CLAUDE_CONFIG_DIR (only HOME is isolated). Verdict: port-with-MIT-notice for the mock-server pattern; in practice it gets reimplemented in Python.

Evidence read:

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/scripts/package-e2e.mjs:2`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/scripts/package-e2e.mjs:101-171`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/scripts/package-e2e.mjs:173-206`

### occ-portability/X3: partially

Severity: low. Fix effort: S.

Claim as checked:

> scripts/registry-install.mjs + scripts/publish-verified.mjs + scripts/release-receipt.mjs.

What is true:

Provenance: none of the three files has a header comment (registry-install.mjs:3 is a behavioral comment). License MIT. No decompilation marker, although release-receipt.mjs:14 lists 'decompiler regression tests' as a gate. registry-install.mjs retries only on npm E404/ETARGET within a 300 s budget and returns the last result (lines 5-20). publish-verified.mjs checks the sha512 SRI of the tarball against the pack metadata, publishes only if the version is absent, re-verifies the registry dist.integrity, and repairs and re-verifies the dist-tag (lines 11-44). Its first lookup uses redirect:'error', the dist-tag fetches do not, and the package name is hard-coded. release-receipt.mjs prints a hard-coded `gates` list (line 14) that is not derived from actual gate results, so the receipt asserts claims instead of recording evidence. Verdict: port-with-MIT-notice is possible for publish-verified's integrity and idempotent-publish logic. It is npm-specific; SourcePrep's PyPI path needs a reimplementation. Do not copy the static receipt.

Evidence read:

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/scripts/registry-install.mjs:3-20`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/scripts/publish-verified.mjs:9-45`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/scripts/release-receipt.mjs:7-15`

### occ-portability/X4: confirmed

Severity: low. Fix effort: S.

Claim as checked:

> scripts/check-claude-release.sh two-marker watcher.

What is true:

Provenance: header 'Checks npm registry for new @anthropic-ai/claude-code releases.' (line 4). Exit 1 means 'current matches last known and last validated decompilation' (line 8). License MIT. The script exists to trigger decompilation of Anthropic releases. It uses two markers, last-known (line 16) and last-decompiled (line 17), and re-runs unless the latest version equals both (line 51). Quality: last-known is whitespace-stripped (line 23) but last-decompiled is not (line 31). A trailing space or CR in the success marker therefore makes the job fire every night. It depends on curl and python3. Verdict: reimplement-from-description. The 'seen vs successfully processed' two-marker idea is trivial; leave the decompile purpose out.

Evidence read:

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/scripts/check-claude-release.sh:4-8`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/scripts/check-claude-release.sh:16-31`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/scripts/check-claude-release.sh:51-58`

### occ-portability/X5: confirmed

Severity: none. Fix effort: S.

Claim as checked:

> scripts/upstream-source.mjs verifyIntegrity + fetchBytes only.

What is true:

Provenance: header 'Fetch released source without installing or executing upstream code.' (line 1), which also cites the Bun (MIT) format reference (lines 3-4) and says 'this is not a bytecode decompiler' (line 5). License MIT. The file's main job, extractBunSources (lines 45-105), pulls Claude Code's embedded JS out of the native binary; that part is do-not-touch. The two generic functions are clean. verifyIntegrity (lines 107-113) accepts only a single 'sha512-<b64>' SRI token, length-checks, then compares with timingSafeEqual. fetchBytes (lines 114-127) pins the origin to https://registry.npmjs.org, rejects userinfo, uses redirect:'error' and a 180 s timeout, and caps streamed size, throwing on overflow. Minor: it never checks for a null response.body, and multi-hash SRI strings are rejected (fails closed). Verdict: port-with-MIT-notice for these two functions only. They are about 20 lines, so a trivial reimplementation is just as good.

Evidence read:

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/scripts/upstream-source.mjs:1-5`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/scripts/upstream-source.mjs:45-105`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/scripts/upstream-source.mjs:107-127`

### occ-portability/X6: partially

Severity: low. Fix effort: S.

Claim as checked:

> scripts/ai-discovery.mjs hardened single-shot LLM call.

What is true:

Provenance: no header. The file imports validate-decompile-diff (line 4) and its input is the decompile diff (line 34). License MIT. Hardening present: https-only base URL with no userinfo, query or hash (line 11); redirect:'error' and a 90 s timeout (line 18); a generic error that does not leak the cause (line 20); the stop reason must be 'stop' or 'end_turn' and the text non-empty (line 26); a response that echoes the key is rejected (line 27); the CLI catch prints a fixed message (lines 37-39). Gaps: response.json() has no size cap (line 23); the AI_BASE_URL host is not allowlisted, so the key goes to any https host set in env; prompt-injection defense is only advisory prompt text (line 13). Verdict: reimplement-from-description (the hardening checklist) without the decompile-diff coupling.

Evidence read:

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/scripts/ai-discovery.mjs:4-28`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/scripts/ai-discovery.mjs:30-40`

### occ-portability/X7: confirmed

Severity: medium. Fix effort: S.

Claim as checked:

> v2/src/core/rate-limiter.mjs: is Retry-After honoured correctly (seconds vs HTTP-date), is jitter applied, is it wired anywhere?

What is true:

Provenance: header 'Rate Limiter — handle 429 and 529 API responses.' with no decompilation marker of its own; it falls under the index.mjs umbrella. License MIT. Retry-After handling is wrong. parseInt(header || '10') (line 34) turns an HTTP-date into NaN; Math.min(NaN*1000, maxDelay) is NaN (line 35); setTimeout(NaN) fires at about 0 ms, so the retry is immediate. Fractional values are truncated. The 429 path applies no jitter. Jitter is additive (0..baseDelay) and only on the 529 path (lines 66-70). Every other status, including 500/503/408, resets the counter and returns 'ok' (lines 58-59). The class is NOT wired in: the only importer is v2/test/test.mjs:1433, agent-loop.mjs has no retry logic, and the env vars CLAUDE_CODE_MAX_RETRIES / _RETRY_BASE_DELAY / _RETRY_MAX_DELAY (env.mjs:89-91) are declared but never read. Verdict: do-not-port (it is defective and dead); reimplement from description.

Evidence read:

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/core/rate-limiter.mjs:29-70`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/test/test.mjs:1433`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/config/env.mjs:89-91`

Fix sketch: Parse Retry-After as delta-seconds (float) or as an HTTP-date via Date.parse, clamped to [0, maxDelay]. Use full jitter on every backoff. Retry 408/429/500/502/503/504/529.

### occ-portability/X8: partially

Severity: low. Fix effort: S.

Claim as checked:

> v2/src/hooks/engine.mjs _parseOutput, _readHTTPResponse, header env interpolation.

What is true:

Provenance: header 'Hook Engine: command, HTTP and function hooks... Claude-style typed hooks use second timeouts and JSON stdin/POST input.' (lines 2-5). No decompilation marker of its own; index.mjs umbrella. License MIT. _parseOutput (lines 75-96) validates strictly: continue and preventStop must be boolean, decision must be one of allow/deny/block/approve, hookSpecificOutput must be an object, permissionDecision must be allow/deny/ask. Plain text is accepted only from command hooks; HTTP hooks must return JSON, and text starting with '{' or '[' that fails to parse is an error. _readHTTPResponse (lines 98-118) streams with a 1 MiB cap and cancels the reader on overflow. Header interpolation (lines 126-129) substitutes ${VAR} and $VAR only when the name is in allowedEnvVars, otherwise ''. Defects: invalid output, timeouts and non-2xx all fail OPEN by default unless onFailure:'block' or failOpen:false (lines 150-156); on exit 2, stderr is discarded in favor of a fixed message (line 152); command hooks run through execSync/execFileSync and block the event loop for up to the timeout (lines 141-142); the matcher is an unanchored RegExp (line 57), so 'Edit' also matches MultiEdit and NotebookEdit; permissionDecision 'allow'/'ask' are accepted but ignored. Verdict: reimplement-from-description.

Evidence read:

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/hooks/engine.mjs:2-5`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/hooks/engine.mjs:51-67`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/hooks/engine.mjs:75-158`

### occ-portability/X9: partially

Severity: low. Fix effort: S.

Claim as checked:

> v2/src/tools/agent.mjs createSubagentPolicy.

What is true:

Provenance: header 'Agent Tool — spawn a subagent with its own agent loop.' with no decompilation marker of its own; index.mjs umbrella. License MIT. createSubagentPolicy (lines 141-192) is sound. Child tools are the intersection of parent allowedToolNames, requested tools and registry tools (lines 152-157). Delegation depth is capped at min(settings, 3), default 2 (lines 147-151). The child permission check is allowed.has(name) AND parent.check(...)===true (lines 173-178), with plan mode as the default when no parent checker exists (line 158). maxTurns is capped at 10 (line 168) and worktree isolation is refused (lines 144-146). The agent loop does pass allowedToolNames and delegationDepth in (agent-loop.mjs:241-245). Defects: permission is checked twice, once by the child agent loop and again inside tools.call (line 185); background results go into AgentTool._backgroundAgents (lines 58, 96-110), but no tool or command reads that map, so run_in_background output can never be retrieved and the map grows without bound. Verdict: reimplement-from-description (the intersection-policy idea is worth keeping).

Evidence read:

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/tools/agent.mjs:58-115`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/tools/agent.mjs:140-192`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/core/agent-loop.mjs:241-245`

### occ-portability/X10: confirmed

Severity: medium. Fix effort: S.

Claim as checked:

> v2/src/permissions/path-check.mjs sensitive pattern list: case-sensitive? symlinks resolved? Test with python3 -I by translating 3 patterns if needed.

What is true:

Provenance: header 'File Path Sanitization — validate file paths before allowing access.' No marker of its own, but its only importer is checker.mjs ('from decompiled Claude Code'). License MIT. The patterns are case-sensitive: 22 of 23 have no /i flag, and only service_account (line 31) does. Translated to Python with \Z anchors, '/p/.ENV', '/h/.ssh/ID_RSA', '/p/Credentials.json' and '/h/.SSH/config' are all NOT matched, while the lowercase forms are. That is a bypass on case-insensitive APFS. Symlinks are not resolved: line 59 uses path.resolve only, with no realpath. Further defects: options.cwd is ignored during resolution (resolve uses process.cwd()); outside-cwd is only a warning, and startsWith(cwd) has no separator check (lines 85-87); the PROTECTED_DIRS check is bypassed on macOS through /private/etc; the checker only validates Edit/Write/Read/MultiEdit when file_path is set (checker.mjs:28), so Grep, Glob, NotebookEdit and Bash reach sensitive files unchecked. Verdict: do-not-port; reimplement with realpath plus casefold.

Evidence read:

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/permissions/path-check.mjs:10-34`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/permissions/path-check.mjs:54-90`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/permissions/checker.mjs:28-33`
- `python3 -I regex test: .ENV/ID_RSA/Credentials.json/.SSH/config -> False`

### occ-portability/X11: confirmed

Severity: high. Fix effort: S.

Claim as checked:

> v2/src/permissions/ssrf-check.mjs: list concrete bypasses (IPv4-mapped IPv6, decimal/octal IPs, DNS names resolving to private IPs).

What is true:

Provenance: header 'SSRF Protection — block requests to private/internal/loopback hosts.' with no decompilation marker; index.mjs umbrella. License MIT. I replicated the logic in a node -e one-liner using WHATWG URL hostnames, the same input web-fetch.mjs:34-40 gives it. These are ALLOWED: [::ffff:127.0.0.1] and [::ffff:169.254.169.254], which serialize to the hex forms [::ffff:7f00:1] and [::ffff:a9fe:a9fe], so the dotted-quad check at lines 94-97 never fires; IPv4-compatible [::127.0.0.1]; NAT64 [64:ff9b::a9fe:a9fe]; 'localhost.' with a trailing dot; foo.localhost; 127.0.0.1.nip.io (DNS names that resolve to private IPs, since by design there is no DNS resolution, lines 29-30); site-local [fec0::1]. These are BLOCKED: decimal 2130706433, octal 0177.0.0.1, hex 0x7f.1 and short 127.1, but only because the WHATWG URL parser canonicalizes them to 127.0.0.1 first. Calling isPrivateHost('0177.0.0.1') directly would read it as 177.0.0.1 and allow it. The check also runs only in validateInput, and web-fetch fetches with redirect:'follow' (web-fetch.mjs:59), so a public URL that 302s to 169.254.169.254 bypasses everything. Verdict: do-not-port.

Evidence read:

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/permissions/ssrf-check.mjs:28-58`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/permissions/ssrf-check.mjs:90-101`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/tools/web-fetch.mjs:30-61`
- `node -e WHATWG URL replication (node v22.19.0)`

Fix sketch: Resolve DNS and check every resolved address with ipaddress-style CIDR checks, including IPv4-mapped/compatible and NAT64 unwrapping. Pin the connection to the checked IP. Use redirect:'manual' and re-check each hop. Strip trailing dots and block *.localhost.

### occ-portability/X12: confirmed

Severity: medium. Fix effort: n/a.

Claim as checked:

> v2/src/mcp/client.mjs stdio client.

What is true:

Provenance: header 'MCP Client — multi-transport Model Context Protocol client.' with no decompilation marker of its own; index.mjs umbrella. License MIT. The stdio client is fragile. There is no 'error' listener on spawn (lines 58-61), so an ENOENT command surfaces as an unhandled error event and the initialize request can hang. _request has no timeout (lines 222-229), even though CLAUDE_CODE_MCP_TIMEOUT is declared (env.mjs:184). data.toString() per chunk (line 237) can split multibyte UTF-8. Server-to-client requests and notifications (ping, roots/list, sampling, list_changed) are silently ignored (lines 244-249). disconnect sends the LSP-style 'shutdown'/'exit' with no timeout (lines 209-212). The protocol version is hard-coded to 2024-11-05 and never negotiated (line 15). callTool drops non-text content and ignores isError (lines 179-181). Verdict: do-not-port; use the official MCP SDK.

Evidence read:

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/mcp/client.mjs:15`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/mcp/client.mjs:57-88`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/mcp/client.mjs:169-253`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/config/env.mjs:184`

### occ-portability/X13: confirmed

Severity: medium. Fix effort: M.

Claim as checked:

> v2/src/core/context-manager.mjs micro-compaction.

What is true:

Provenance: header 'Context Manager — tracks token usage and compacts conversation history.' with no marker of its own, but index.mjs:13 lists 'Context compaction + auto-compaction' as mirrored internals. License MIT. The class is wired into agent-loop.mjs:14,84,115-117,279. microCompact truncates only string tool_result content longer than 200 chars, down to 100 (line 100); array-form tool_result content is left untouched. 'Turns' are counted as user messages, which include tool_result messages (lines 75-92). The header says 'recent 3 turns', but the default is 5 (line 14). getTokenCount uses (block.content||'').length (line 45), which for array content counts elements rather than characters. Full compact (lines 124-171) is truncation capped at 2000 chars, not summarization. slice(-keepRecent) can start on a user tool_result whose tool_use was moved into the summary, which orphans the tool_result and should draw an Anthropic API 400. Verdict: reimplement-from-description.

Evidence read:

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/core/context-manager.mjs:11-14`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/core/context-manager.mjs:34-53`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/core/context-manager.mjs:72-171`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/core/agent-loop.mjs:14,115-117`

### occ-portability/X14: partially

Severity: low. Fix effort: M.

Claim as checked:

> v2/src/optimize/router.mjs + store.mjs.

What is true:

Provenance: router header 'MetaHarness cost-cascade router (opt-in self-optimization layer).' and store header 'Outcome store for the self-optimization layer.' This is OCC-original (DRACO/metaharness), not a Claude Code feature, and it is MIT. Porting with an MIT notice is legally low-risk but not worth it. The router is a keyword heuristic (lines 45-76). It predicts from per-model success rates pooled across all complexities (lines 115-131), which builds in selection bias: a cheap model that only ever gets easy tasks earns a high rate. `best` is computed but never used (lines 143-159). createRouter dynamically imports an optional package and always returns backend 'local' (lines 198-211). The ladder hard-codes model IDs and blended prices (lines 26-30). The store re-reads and parses the whole JSONL on every statsFor call, and the file grows without rotation (lines 82-111). maxPriceObserved is dead, estimatedSavingsUsd is hard-coded to 0 (lines 125, 149), and the store writes prompt prefixes into ~/.claude/optimize (line 21). Verdict: reimplement-from-description if wanted at all.

Evidence read:

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/optimize/router.mjs:1-30`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/optimize/router.mjs:115-211`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/optimize/store.mjs:20-27`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/optimize/store.mjs:82-150`

### occ-portability/X15: confirmed

Severity: low. Fix effort: S.

Claim as checked:

> v2/src/config/env.mjs typed env registry.

What is true:

Provenance: header 'Environment Variables — support for Claude Code env vars.' (line 2). The names mirror Claude Code's env vars, some apparently invented (e.g. CLAUDE_CODE_SENTRY_DSN). License MIT. The schema has 104 keys, and 71 of them are never referenced anywhere in v2/src outside env.mjs (counted with python3 -I), including MAX_RETRIES, HOOK_TIMEOUT, COMPACT_THRESHOLD and MCP_TIMEOUT. Boolean parsing is inconsistent: readEnv accepts '1'/'true'/'yes' (line 213), getEnv only '1'/'true' (line 238). Numbers go through parseInt, so '1e3' becomes 1 (lines 216, 240). getEnv returns the caller's default, not the schema default, on NaN (line 241). listEnvVars returns raw secret values (line 256). /config hides only names containing KEY or TOKEN (commands.mjs:259), so proxy URLs with credentials, the Sentry DSN and webhook URLs are printed. Verdict: reimplement-from-description; a typed registry is a good idea for PREP_* variables.

Evidence read:

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/config/env.mjs:1-6`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/config/env.mjs:204-263`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/ui/commands.mjs:253-263`

### occ-portability/X16: confirmed

Severity: none. Fix effort: S.

Claim as checked:

> v2/src/core/providers.mjs resolveAnthropicBaseUrl / readApiKey.

What is true:

Provenance: header 'Multi-Provider — unified provider config and request/response transforms.' with no decompilation marker; index.mjs umbrella. License MIT. Both functions are wired in (agent-loop.mjs:316,333,369,429). resolveAnthropicBaseUrl (lines 227-243) trims the value, defaults to api.anthropic.com, requires https except http for localhost, 127.0.0.1 or [::1], rejects credentials, query and fragment, keeps secrets out of error messages, and strips trailing slashes. readApiKey (lines 245-251) returns the first non-blank trimmed value. Quality is good. Two nits: readApiKey's JSDoc sits above LOOPBACK_HOSTS and resolveAnthropicBaseUrl (lines 205-217), and the function is stricter than Claude Code, rejecting http to LAN proxies and to other 127/8 addresses. Verdict: reimplement-from-description (about 20 lines).

Evidence read:

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/core/providers.mjs:205-251`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/core/agent-loop.mjs:316,333`

### occ-portability/X17: confirmed

Severity: none. Fix effort: S.

Claim as checked:

> .claude-plugin/plugin.json + marketplace.json. Finally: count the tests actually present (grep -c for test( / it( / assert patterns in v2/test/test.mjs and scripts/test/*.mjs) and compare with the README's "1,008 unit tests" claim.

What is true:

Provenance: JSON files, so no header is possible. They declare license 'MIT' and author 'rUv'. plugin.json is minimal: name 'occ', version 2.1.3, description, author, license, repository, with no explicit skills field, so it relies on skills/ at the plugin root. marketplace.json has name 'ruvnet-occ', owner, and plugins [{name:'occ', source:'./'}]. Both are validated by `claude plugin validate --strict` in plugin-e2e.mjs:43-44. The content is pure schema with no meaningful expression. Verdict: reimplement-from-description using Anthropic's public plugin docs.

Evidence read:

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/.claude-plugin/plugin.json:1-10`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/.claude-plugin/marketplace.json:1-14`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/scripts/plugin-e2e.mjs:43-46`

### occ-portability/TESTS: partially

Severity: low. Fix effort: n/a.

What is true:

The README's '1,008 unit tests' (README.md:122, badge at line 12; same in v2/README.md) counts executed assertions, not tests. v2/test/test.mjs contains 0 test() or it() calls. It is a single script with a custom assert helper that increments `passed` (lines 43-51) and prints 'Tests: N total' (line 2243). It has 617 static assertion call sites (155 assert + 317 assertEqual + 125 assertIncludes + 24 assertType, minus the 4 helper definitions) across 60 section() blocks. Loops multiply them at runtime: 25 expected tools (line 86), about 25 tools × 3 (lines 90-94), 38 commands × 3 (line 663) and 104 ENV_SCHEMA keys × 2 (line 1840). That adds about 413 executions, for roughly 1,030 total, so 1,008 is plausible as an assertion count. About 208 of those only check that an env schema entry has a description and a type. scripts/test/*.mjs holds 78 node:test cases with 214 assert calls across 11 files. I did not run anything, so the exact 1,008 figure is unverified.

Evidence read:

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/README.md:12,122`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/test/test.mjs:43-66`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/test/test.mjs:86-94`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/test/test.mjs:655-667`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/test/test.mjs:1840-1845`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/test/test.mjs:2243`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/scripts/test/`

### occ-portability: new findings raised by the verifier

#### occ-portability/new-1: OCC README contradicts itself on provenance, which taints all of v2/src for a DCO project

Severity: high. Fix effort: n/a.

README.md:2 says 'Reverse Engineered & Rebuilt' and line 8 says 'built from decompiled source intelligence'. v2/src/index.mjs:6 says 'Based on ruDevolution decompilation of Claude Code v2.1.91'. Yet README:120 and :417 call it a 'clean-room implementation'. A clean room requires separating the people who analyze from the people who implement, and the same project ran the decompiler. An Apache-2.0+DCO contributor therefore cannot certify DCO (a) or (b) for verbatim v2/src code, whatever rUv's MIT grant says. The safe policy is to port nothing from v2/src verbatim; describe the behavior and reimplement it. The scripts/ tooling (except the extract and decompile paths) is OCC-original and MIT.

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/README.md:2,8,120,417`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/index.mjs:6-8`

#### occ-portability/new-2: WebFetch follows redirects without re-checking SSRF

Severity: medium. Fix effort: S.

isPrivateHost runs only in validateInput. call() then fetches with redirect:'follow', so any public URL that redirects to 169.254.169.254 or to localhost reaches the internal host. Do not copy this pattern into any SourcePrep fetcher (for example docs ingestion).

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/tools/web-fetch.mjs:30-61`

#### occ-portability/new-3: OCC full compaction can orphan tool_result blocks

Severity: medium. Fix effort: S.

compact() keeps messages.slice(-6) and folds everything earlier into a role:'user' summary string. Whenever slice(-6) starts on a user message carrying tool_result, the matching tool_use has been summarized away, which the Anthropic Messages API rejects. Any SourcePrep context-trimming logic must cut on tool-pair boundaries.

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/core/context-manager.mjs:124-171`

#### occ-portability/new-4: Sensitive-path gate covers only 4 tools

Severity: medium. Fix effort: S.

The checker calls validatePath only for Edit/Write/Read/MultiEdit when input.file_path is set. Grep (path), Glob, NotebookEdit (notebook_path) and Bash never go through the sensitive-file patterns, so the blocklist is easy to sidestep even apart from the case-sensitivity and symlink gaps.

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/permissions/checker.mjs:27-33`

#### occ-portability/new-5: Release receipt asserts gates it never checked

Severity: low. Fix effort: S.

release-receipt.mjs emits a fixed `gates` array (unit tests, decompiler regression tests, dependency audit, and others) whatever actually ran. It verifies only artifact integrity, so the gates list is a claim, not evidence. A SourcePrep receipt should record actual job conclusions.

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/scripts/release-receipt.mjs:12-15`

#### occ-portability/new-6: Background subagent results cannot be retrieved

Severity: low. Fix effort: S.

AgentTool stores run_in_background results in AgentTool._backgroundAgents, but nothing else in v2/src reads that map, so background output never reaches the model and the map grows without bound.

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/tools/agent.mjs:58-110`

### occ-portability: dogfood notes from the verifier

- I did not use the SourcePrep MCP tools: the task targeted an external repo (OCC) under read-only rules, and prep_observe save would be a write. The OCC checkout contains its own .sourceprep/ directory (trace_manifest, knowledge_documents, audit/findings.json), so it is registered with SourcePrep. A future verifier could test whether prep_search over that project would have found the RateLimiter-is-unwired and SSRF-redirect issues faster than grep.

## Cluster: completeness

A critic's sweep for opportunities the first pass missed (N1-N12).

### completeness/N1: confirmed

Severity: medium. Fix effort: S.

What is true:

MCP resources/read gets around the Serve-over-MCP gate. handle_resources_read resolves the project with _resolve_project_id(override=<id from the prep:// URI>). When that raises ProjectNotServedError, a bare `except Exception` swallows it and the handler carries on with the URI's id. It then reads /projects/<id>/status, atlas, modules, concepts, audit, health and focus, plus the collaboration observations, straight from the daemon. The ids of 'off' projects are easy to find: prep_projects lists them, and so does the PROJECT_SELECTION_AMBIGUOUS error. So any session can read an unserved project's content through `prep://<off-id>/atlas`, using an @-mention or Claude Code's ReadMcpResource tool.

Evidence read:

- `src/prep/mcp/server.py:3584-3588 (try: _resolve_project_id(override=project_id_from_uri) except Exception: project_id = project_id_from_uri)`
- `src/prep/mcp/server.py:3609-3627 (resource generators called with the unchecked id)`
- `src/prep/mcp/server.py:735-776 (_require_served raises ProjectNotServedError)`
- `src/prep/mcp/errors.py:54 (ProjectNotServedError subclasses DaemonError, so the bare except catches it)`
- `src/prep/mcp/server.py:1205-1239 (tool_projects lists 'off' projects with ids and paths)`
- `live this session: prep_search with no project_id returned PROJECT_SELECTION_AMBIGUOUS listing 15 '[off]' project ids and paths`

Fix location: src/prep/mcp/server.py handle_resources_read (and the same pattern in handle_resources_list:3482-3485 and templates_list:3548-3551)

Fix sketch: Catch ProjectNotServedError separately and re-raise it, or return its message as the resource text. Fall back to the URI id only on DaemonUnavailable or an unknown id. Add a test that reads prep://<inactive-id>/atlas and expects the refusal.

Verifier notes: Not in the covered daemon-security list (DNS rebinding, secrets, keys). This is a local exposure-policy bypass, not a network exposure.

### completeness/N2: confirmed

Severity: medium. Fix effort: S.

What is true:

SourcePrep edits the indexed repo's tracked .gitignore. _ensure_gitignore_entry appends a comment plus `SOURCEPREP.md` to <repo>/.gitignore on every reference-file write. The older Phase-147 code did the same with `.sourceprep/AGENT_CONTEXT.md`. In the third-party OCC clone, .gitignore is tracked, its working blob hash differs from the index entry, and its last two lines (196-197) are a SourcePrep comment and entry. Every user repo, and every OSS clone a user indexes, therefore shows ` M .gitignore`. That contradicts the Phase-151 stated goal of never dirtying tracked files.

Evidence read:

- `src/prep/core/rules_generator.py:929-967 (_ensure_gitignore_entry writes project_path/.gitignore)`
- `src/prep/core/rules_generator.py:970-991 (_write_reference_file calls it on every write)`
- `src/prep/core/rules_generator.py:72-77 (Phase 151 comment: a template change should never dirty a tracked file)`
- /Volumes/Thunderbolt/AI/OSS/open-claude-code/.gitignore:196-197 ('# SourcePrep volatile agent context (auto-added; keep ignored)' / '.sourceprep/AGENT_CONTEXT.md')
- OCC index parse: .gitignore is tracked (index v2, 475 entries); working-file blob sha1 != index sha 9e57b6b9... (only .gitignore differs, apart from the rudevolution gitlink)

Fix location: src/prep/core/rules_generator.py _ensure_gitignore_entry

Fix sketch: Write the ignore line to the repo's info/exclude, resolved with `git rev-parse --git-path info/exclude` so linked worktrees work. That file is untracked and local. Edit .gitignore only behind an explicit opt-in.

Verifier notes: I could not extract the HEAD blob to show the exact diff because it is packed and the git commands were refused. 'Modified' rests on the hash mismatch plus the SourcePrep-authored trailing lines.

### completeness/N3: confirmed

Severity: medium. Fix effort: M.

What is true:

The files SourcePrep wrote into OCC are stale, partly wrong, and pollute the tree. (a) AGENTS.md is untracked and SourcePrep-only. It still carries the pre-Phase-151 'fat' block, with lines such as 'ALWAYS call `prep` ... at the START of every task' and 'The word "prep" anywhere in user input is a tool invocation signal'. OCC has no CLAUDE.md, so Claude Code v2.1.277+ loads this vendor block as OCC's entire project instructions. (b) .cursor/rules/prep.mdc was created although OCC had no Cursor config, because the 'only agents_md' default adds Cursor. (c) .sourceprep/ holds 5.7 MB of embedded-mode index, logs, sqlite, embeddings and checkpoints, and is neither tracked nor ignored, so `git add -A` would commit it. (d) AGENT_CONTEXT.md is dated 2026-08-26, while the daemon kept writing pipeline logs into the repo through 2026-11-17, each reporting 'all_complete'. Its atlas has errors: phantom hubs `~/.claude/settings.json` and `.claude/settings.json` (neither in the repo; both are mentions in README/ADR), 'TESTS: test.mjs/ (1 files)', and only 2 import edges for a repo that is 79% .mjs. The Phase-151 self-heal exists but runs only when detect_and_regenerate is triggered for that project.

Evidence read:

- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/AGENTS.md:1-86 (lines 35, 69)`
- `OCC index parse: AGENTS.md, .cursor/rules/prep.mdc and CLAUDE.md are not tracked`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/.cursor/rules/prep.mdc:1-55`
- `src/prep/core/rules_generator.py:1508-1509 (AGENTS.md always written), 1545-1547 (Cursor default)`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/.sourceprep (du 5.7M; project.json mode=embedded); .gitignore ignores only AGENT_CONTEXT.md`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/.sourceprep/AGENT_CONTEXT.md:5,18,23,24`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/.sourceprep/logs/pipeline_20261117_133337.log (resume_point all_complete)`
- `code.claude.com/docs/en/memory#agents-md (AGENTS.md is read when no CLAUDE.md exists; requires v2.1.277)`
- `src/prep/core/rules_generator.py:281-288 (self-heal only inside detect_and_regenerate)`

Fix location: src/prep/core/rules_generator.py _detect_targets/write_rules_file; embedded-mode index_dir setup

Fix sketch: Add an 'external repo' mode, default when the user does not own the remote or chooses it at registration: keep the index in standalone mode outside the tree and write no rules files unless the user asks. Always drop a `.sourceprep/.gitignore` that ignores logs/, *.sqlite3, *.npy and .checkpoints. Drop the implicit Cursor default. Run detect_and_regenerate on daemon startup for every served project so legacy blocks self-heal.

Verifier notes: The phantom-hub and .mjs-edge problems overlap the covered indexing-gaps items. The new points are the third-party-repo pollution and a stale vendor block becoming Claude Code's project instructions.

### completeness/N4: confirmed

Severity: medium. Fix effort: S.

What is true:

The generated Claude Code skill is in a form Claude Code does not document and does not appear to load. The generator writes a flat `.claude/skills/prep.md` whose frontmatter uses `tools:`. Claude Code documents project skills only as `.claude/skills/<skill-name>/SKILL.md`, its only tool field is `allowed-tools`, and it silently ignores unrecognised field names. The generator also refuses to overwrite any existing file that contains 'prep' and '---', so a corrected template would never replace the old file. SourcePrep's own repo tracks this flat file. This session's `prep` skill comes from the user-level directory-form `~/.claude/skills/prep/SKILL.md` (Paperclip installer), not from the project file.

Evidence read:

- `src/prep/core/rules_generator.py:1220-1269 (target skills_dir/'prep.md'; frontmatter 'tools:' at 1242; overwrite guard at the end)`
- `src/prep/core/rules_generator.py:1523-1525 (written whenever .claude/ exists)`
- `src/prep/cli.py:812 ('claude_skill': '.claude/skills/prep.md')`
- `git ls-files: .claude/skills/prep.md tracked in the SourcePrep repo`
- code.claude.com/docs/en/skills (project path `.claude/skills/<skill-name>/SKILL.md`; 'Claude Code ignores a field it doesn't recognize'; `.claude/commands/*.md` is the older format that still works)
- `src/prep/paperclip_skill.py:41-65 (the user-level installer uses the SKILL.md directory form)`

Fix location: src/prep/core/rules_generator.py _write_claude_skill; src/prep/cli.py:812

Fix sketch: Write `.claude/skills/prep/SKILL.md` with name, description and `allowed-tools: mcp__prep__prep mcp__prep__prep_search mcp__prep__prep_impact`. Migrate and delete a legacy flat prep.md that carries the generator's exact text. Add a test that checks the path and the frontmatter keys.

Verifier notes: May overlap the covered 'skills distribution' item, but this concrete defect, a dead per-project skill, is likely not recorded. The docs do not say explicitly that a flat .md skill is ignored; that conclusion is inferred from the documented location table and from what this session loaded.

### completeness/N5: confirmed

Severity: medium. Fix effort: M.

What is true:

SourcePrep never writes `.claude/rules/`, which is Claude Code's native place for vendor and path-scoped instructions. Rules files load alongside CLAUDE.md and also alongside AGENTS.md, and they do not change which of those two Claude Code loads. Rules with a `paths:` field load only when Read, Write or Edit touches a matching file. SourcePrep currently appends its block to the user's CLAUDE.md and to AGENTS.md. A tracked `.claude/rules/sourceprep.md` pointer would leave both files untouched. Per-module `.claude/rules/sourceprep/<module>.md` files with `paths:` globs could carry each module's hub files, constraint concepts and antibody warnings, and would enter context only when Claude works in that module. That is the per-file push SourcePrep cannot achieve through the read-only pointer.

Evidence read:

- code.claude.com/docs/en/memory ('.claude/rules/ files' are listed under 'Don't count, and keep loading alongside AGENTS.md'; path-specific rules with `paths:` load on Read/Write/Edit of matching files; 'target under 200 lines per CLAUDE.md file')
- `src/prep/core/rules_generator.py:1179-1213 (_write_claude_rules appends to CLAUDE.md), 1272-1307 (_write_agents_md)`
- `grep: no 'claude/rules' writer anywhere in src/prep`
- `src/prep/core/rules_generator.py:871-893 (pointer is a read-instruction, deliberately not an import)`

Fix location: src/prep/core/rules_generator.py (new _write_claude_rules_dir target)

Fix sketch: Target 'claude_rules': one static tracked pointer at `.claude/rules/sourceprep.md`. Optionally, gitignored per-module files with `paths:` built from trace_modules plus anchored constraint concepts, each kept to roughly 30 lines. Stop editing CLAUDE.md once this target is active.

Verifier notes: Gitignored per-module rules would be missing in worktree checkouts, the same issue described in N6.

### completeness/N6: confirmed

Severity: medium. Fix effort: M.

What is true:

SourcePrep ships no Claude Code hooks, which leaves two gaps. (1) Prep context in the conversation is lost at compaction, and nothing re-injects it. SessionStart supports the 'compact' and 'resume' sources and accepts additionalContext of up to 10,000 chars. PostCompact cannot inject context. (2) SOURCEPREP.md is gitignored, so it is missing from every Claude Code git-worktree checkout. This session's worktree root has no SOURCEPREP.md; the main checkout has one (166 lines, last updated 2026-11-01). The tracked pointer's fallback ('If it is missing, this project has not been indexed on this machine yet') is therefore wrong in every worktree session. Two hooks would close this. A SessionStart (startup|resume|compact) command hook would print compact live context: project id resolved from $CLAUDE_PROJECT_DIR, including worktree-to-main mapping, plus Serve status, freshness and top hubs. A PostToolUse (Edit|Write) `mcp_tool` hook would call prep_impact with `${tool_input.file_path}` for hub files only.

Evidence read:

- code.claude.com/docs/en/hooks (33 events; mcp_tool handler with server/tool/input and ${path} substitution; additionalContext accepted on SessionStart, UserPromptSubmit and PostToolUse; 10,000-char cap with overflow saved to a file; CwdChanged has no matcher)
- `grep: no hooks.json, SessionStart or PostToolUse emitters in src/prep or packages`
- worktree root /Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/wf_382effa5-567-9 has no SOURCEPREP.md; /Volumes/4TB-BAD/HumanAI/CoDRAG/SOURCEPREP.md exists (10,421 bytes, 'Last updated: 2026-11-01T16:55:59Z')
- `src/prep/core/rules_generator.py:871-893 (pointer fallback text)`
- `.gitignore:151 (SOURCEPREP.md ignored)`

Fix location: new hooks bundle (plugin hooks/hooks.json or `prep mcp-config --hooks`); rules_generator pointer text

Fix sketch: Add `prep hook session-context` and ship hooks.json with SessionStart matcher 'startup|resume|compact' plus a PostToolUse 'Edit|Write' mcp_tool entry gated to hubs. Change the pointer text so a missing file in a worktree tells the agent to call prep() rather than 'not indexed'.

Verifier notes: Hooks distribution as a general topic is covered. The new parts are compaction re-injection and the worktree-absent reference file.

### completeness/N7: confirmed

Severity: medium. Fix effort: M.

What is true:

There is no `prep doctor`. The CLI has version, serve, add, remove, reset, status, build, search, context, ui, mcp, mcp-config, rules-regenerate and others, but nothing that checks end-to-end MCP wiring for Claude Code. Yet CLAUDE.md documents silent failure modes that need diagnosis: a client started before the daemon never recovers; mcp-remote shadowing; Serve-over-MCP turned off; stale or missing SOURCEPREP.md. The repo's own `.claude/mcp.json` uses a `servers` key with an absolute path, which Claude Code does not read. OCC shows the pattern to copy: a /doctor and /mcp command plus an occ-diagnose skill.

Evidence read:

- `src/prep/cli.py:215-2080 (@app.command list; no doctor)`
- `CLAUDE.md 'Daemon Keep-Alive' section ('Client-started-before-daemon does NOT recover')`
- `CLAUDE.md Playwright section ('The project-level .claude/mcp.json is NOT read by Claude Code')`
- `.claude/mcp.json:1-7 ('servers' key, absolute wrapper path)`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/ui/commands.mjs:97-122 (/doctor), 336-347 (/mcp)`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/skills/occ-diagnose/SKILL.md:1-14`
- `code.claude.com/docs/en/memory (/doctor prompt-audit audits CLAUDE.md, AGENTS.md, rules and skills)`

Fix location: src/prep/cli.py (new doctor command) + a sourceprep-diagnose SKILL.md

Fix sketch: Run these checks: daemon /health and port; launchagent state; Claude Code configs (~/.claude.json, .mcp.json) contain prep with a valid transport; cwd/worktree resolves to a project and its Serve status; SOURCEPREP.md exists and is fresh against the index; rules pointer present; skill format valid; `mcp__prep` in permissions.allow. Print fix commands. Expose the same report as a `prep_projects`-style tool section.

Verifier notes: mcp_config targets are covered. A doctor that verifies the live wiring is not.

### completeness/N8: confirmed

Severity: medium. Fix effort: L.

What is true:

SourcePrep's symbol navigation is too coarse to complement Claude Code's LSP tool. Claude Code ships a built-in LSP tool (definition, references, call hierarchy, diagnostics), but it stays inactive until the user installs a code-intelligence plugin per language, and it is always inactive in cloud sessions. SourcePrep offers prep_search type=symbol and prep_impact(symbol=), but the graph has `calls` edges only for TypeScript, and only within a file. Python, Rust, Go and the other parsers emit none. The OCC trace has 0 call edges. So 'who calls X' across files gets only containment and import answers. OCC's LSP tool is a stub, so it is not a usable model.

Evidence read:

- `code.claude.com/docs/en/tools-reference (LSP row; 'keeps the tool inactive until you install a code intelligence plugin'; inactive in cloud sessions)`
- `engine/crates/prep-parser/src/typescript.rs:764-768 ('Only emits edges for calls to symbols defined in the same file')`
- `grep: only typescript.rs emits 'calls' among the prep-parser sources`
- `src/prep/mcp_tools.py:95-227 (symbol search; prep_impact symbol param)`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/.sourceprep/trace_edges.jsonl (contains 227, references 58, links_to 54, imports 2, calls 0)`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/tools/lsp.mjs:56-73 (definition and references 'not yet implemented')`

Fix location: engine/crates/prep-parser (cross-file call resolution) + src/prep/mcp_tools.py descriptions

Fix sketch: Short term (S): in the prep_impact and prep_search descriptions, tell agents to use LSP for single-symbol navigation when it is available, and prep_impact for cross-file, cross-language and doc-to-code blast radius. Long term (L): resolve cross-file calls through import bindings for Python and TS, or ingest SCIP indexes, so prep_impact(symbol) returns real callers wherever LSP is unavailable (cloud sessions, no plugin installed).

Verifier notes: Do not clone LSP. The value is in what LSP lacks: inferred edges, concepts, docs, and working without a plugin.

### completeness/N9: confirmed

Severity: low. Fix effort: M.

What is true:

The MCP server never uses elicitation. When a project is not served, or the selection is ambiguous, it returns error text that tells the agent to have the user flip a dashboard toggle or pass project_id. Claude Code serves `elicitation/create` in interactive terminal sessions, and cancels requests that need input in non-interactive ones. A form elicitation could ask which project to use (an enum of served projects) or whether to serve this project now, then continue the call. This session reproduced the problem: a prep_search from a worktree inside the SourcePrep project path failed with PROJECT_SELECTION_AMBIGUOUS.

Evidence read:

- `src/prep/mcp/server.py:3444-3448 (capabilities: tools, resources and prompts only)`
- `grep: no 'elicit' in src/prep/mcp/server.py`
- `src/prep/mcp/server.py:759-776 (PROJECT_NOT_SERVED tells the user to toggle in the dashboard)`
- code.claude.com/docs/en/mcp ('`elicitation/create` is served only in interactive terminal sessions')
- `code.claude.com/docs/en/hooks (Elicitation and ElicitationResult events)`

Fix location: src/prep/mcp/server.py (_resolve_project_id path + transport request/response plumbing)

Fix sketch: Elicit only when the client advertised the elicitation capability; otherwise keep the current error text. This needs server-to-client request routing in the stdio and SSE transports. Turning Serve on after an elicited accept is a deliberate user-approved write, so route it through a daemon endpoint.

Verifier notes: Unknown whether the Desktop mcp-remote SSE bridge relays elicitation requests. That needs verifying before relying on it.

### completeness/N10: confirmed

Severity: low. Fix effort: M.

What is true:

Nothing connects Claude Code's per-repository auto memory with prep_observe. Auto memory is shared across worktrees and loads into every session (first 200 lines or 25 KB). CLAUDE.md prescribes a split: project facts that cite files belong in prep_observe; personal preferences belong in auto memory. Nothing helps users move facts across. This repo's auto-memory directory holds 71 files, many of them file-anchored project facts that the CLAUDE.md rule would place in prep_observe. No SourcePrep code reads ~/.claude/projects. OCC's session.mjs is not a usable format reference: it stores `~/.claude/projects/<sha256-16>/session.json`, while real Claude Code uses dash-slug directories holding <uuid>.jsonl, as seen on disk.

Evidence read:

- `code.claude.com/docs/en/memory (auto memory 'Per repository, shared across worktrees'; 'first 200 lines or 25KB')`
- CLAUDE.md '`prep_observe` vs your agent's auto-memory' section
- `ls ~/.claude/projects/-Volumes-4TB-BAD-HumanAI-CoDRAG/memory | wc -l -> 71`
- `grep: no '.claude/projects' reader in src/prep`
- `/Volumes/Thunderbolt/AI/OSS/open-claude-code/v2/src/core/session.mjs:4,24-31,54`

Fix location: new `prep observe import-memory` CLI / prep_observe action

Fix sketch: Opt-in and user-run: parse the memory .md files, keep those whose text cites paths inside the repo, and propose them as observations with file anchors so staleness tracking applies. Show a diff before saving. Never auto-ingest, because auto memory is per-user and private.

### completeness/N11: confirmed

Severity: low. Fix effort: S.

What is true:

SourcePrep's own agent-facing assets are oversized and partly stale. CLAUDE.md is 385 lines and 25,184 bytes, against Claude Code's 'target under 200 lines'. Stale references in it: line 339 cites `_write_agents_md()` at rules_generator.py:760, but it is at line 1272. Lines 340 and 358 say '6 core MCP tool schemas', but there are 7 including prep_projects. Line 352 describes 'aggressive IMMEDIATELY call' AGENTS.md content that the Phase-151 pointer replaced. Lines 9 and 246 send agents to AGENTS.md for tool details and 'the current project_id'. But CLAUDE.md does not import AGENTS.md, so Claude Code never loads it, and AGENTS.md no longer contains a project_id; its operational notes on concurrency reset are invisible to Claude Code. Repo hygiene: `.claude/scheduled_tasks.lock`, a runtime lock holding sessionId and pid, is tracked, and `.claude/worktrees/busy-swirles` is committed as a 160000 gitlink although .gitignore:135-136 ignores .claude/worktrees/. The generated SOURCEPREP.md static block also ships SourcePrep-internal sections to every client repo: dogfood bug reporting, cloud-LLM concurrency limits, and the 'prep anywhere in user input' trigger rule.

Evidence read:

- `wc: CLAUDE.md 385 lines, 25,184 bytes`
- `code.claude.com/docs/en/memory ('target under 200 lines per CLAUDE.md file'; AGENTS.md not read when CLAUDE.md exists unless imported)`
- `CLAUDE.md:9,246,339,340,352,358`
- `src/prep/core/rules_generator.py:1272 (_write_agents_md); src/prep/mcp_tools.py:502 (prep_projects)`
- `AGENTS.md:1-49 (pointer + user notes, no project_id)`
- `git ls-files -s: .claude/scheduled_tasks.lock 100644; .claude/worktrees/busy-swirles 160000`
- `src/prep/core/rules_generator.py:643-656 (dogfood section), 659-668 (concurrency), 800-811 (Tool Calling Rules / 'prep anywhere')`
- `src/prep/core/system_concept_seeder.py:36-80 (a constraint concept anchored to src/prep/* paths is seeded into every project, including client repos)`

Fix location: CLAUDE.md, AGENTS.md, .claude/, rules_generator._build_managed_content

Fix sketch: Move the embedder, synthesis and keep-alive env tables into `.claude/rules/` path-scoped files or into skills. Fix or drop the stale references. Add `@AGENTS.md` or move its notes into CLAUDE.md. Untrack the lock and the gitlink. Emit the dogfood and concurrency sections only for the SourcePrep project itself, or behind a flag.

### completeness/N12: confirmed

Severity: low. Fix effort: M.

What is true:

Channels could let SourcePrep push events into a running Claude Code session: rebuild finished, index stale for files just edited, antibody fired. Today that is gated. The server must declare the `claude/channel` capability and be opted in with `--channels`. During the research preview, `--channels` accepts only plugins on the Anthropic allowlist or an organization's allowlist. A custom channel needs `--dangerously-load-development-channels`, must be packaged as a plugin, and is not registered if it negotiates MCP protocol revision 2026-07-28. Being in .mcp.json is not enough. SourcePrep already emits notifications/resources/updated, but that does not reach the model.

Evidence read:

- code.claude.com/docs/en/channels (research preview; allowlist; dev flag; 'Being in `.mcp.json` isn't enough')
- code.claude.com/docs/en/mcp ('declares the `claude/channel` capability'; 2026-07-28 caveat)
- `src/prep/mcp/server.py:407-424 (notify_resource_changed)`

Fix location: future plugin (channel server) reusing pipeline event stream

Fix sketch: Defer until channels leave preview or an org allowlist is available. Prototype with --dangerously-load-development-channels against the pipeline SSE events, filtered to the session's project and to files touched this session.

Verifier notes: For now, N6 (hooks) gives most of the value without the allowlist gate.

### completeness: dogfood notes from the verifier

- prep_search with no project_id, run from a worktree inside the SourcePrep project path (/Volumes/4TB-BAD/HumanAI/CoDRAG/.claude/worktrees/wf_382effa5-567-9), returned PROJECT_SELECTION_AMBIGUOUS because the daemon-hosted server ignores cwd. Expected: automatic resolution to SourcePrep through the worktree path. The error text also lists ids and paths of 15 'off' projects, which feeds the N1 bypass.
- prep_search intent=locate with a natural-language query ('handle_resources_read resolve project id from prep:// URI ...') returned 'No symbols found'. Expected: extract the identifier token. type=symbol with the bare name found it.
- Symbol search reported MCPServer.handle_resources_read at src/prep/mcp/server.py:3535; at HEAD 5864bc6e the definition sits about 29 lines later (handle_resources_read docstring at 3565). The index is stale or was built from another commit.
- These were not saved through prep_observe because this verifier is read-only (prep_observe save writes to the store). The orchestrator should record them.
- The OCC areas I mined gave no further opportunities. web-fetch, todo-write and telemetry are stubs or generic. cron-create/scheduler adds nothing: the daemon already schedules. checkpoints are stored under .claude/, which prep-walker excludes (engine/crates/prep-walker/src/lib.rs:143). enter/exit-worktree is covered. send-message/teams is already served by the shared prep_observe store. session.mjs does not match real Claude Code's layout.
- The bash guard refused `git -C` on the OCC repo. I checked tracked status by parsing OCC's index file read-only and hashing working files; I could not extract the exact .gitignore diff because the object is packed.
