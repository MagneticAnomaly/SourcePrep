# Open questions

Phase 154 · reference · 2026-11-17 · [index](README.md)

This is the register of questions the Phase 154 review raised and could not settle, followed by the questions it did settle along the way so that nobody asks them again. It merges the open questions from every first-wave research agent, the verifiers' `unverifiable` and `partially` verdicts, the caveats in their notes, and [SUMMARY.md](SUMMARY.md) section 9. Duplicates are folded into one entry; where several agents asked the same thing, the entry carries all of their evidence.

Conventions. Defect IDs C1-C3, H1-H2 and M1-M26, fix-first items #1-#15 and opportunity sections 5.1a-i, 5.2a-e and 5.5a-e are the ones in SUMMARY.md. [08_DEFECTS_MEDIUM_LOW.md](08_DEFECTS_MEDIUM_LOW.md) numbers SUMMARY section 4.4's Low list L1-L22, in SUMMARY's order, and proposes M27 and L23-L26, which SUMMARY section 10 lists as proposed. [09_OPPORTUNITIES.md](09_OPPORTUNITIES.md) numbers SUMMARY's 5.3 and 5.4 lists 5.3.1-5.3.7 and 5.4.1-5.4.6 and adds 5.6.1-5.6.36. Task ids such as 0.12 or 4E.4 are [10_IMPLEMENTATION_PLAN.md](10_IMPLEMENTATION_PLAN.md)'s, and CC-N are the client facts in [03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md). "ledger: cluster/id" points at an entry in [13_VERIFICATION_LEDGER.md](13_VERIFICATION_LEDGER.md). "Docs fact sheet item N" is the first-wave docs reader's fact sheet (run `wf_7be955cc-248`), which this doc set does not reproduce, and "unverified item N" is the gap that sheet recorded against item N; 03's fact-sheet table maps each item to its CC entries. Where a first-wave claim and a ledger verdict disagree, the ledger wins. Both docs readers worked through a summarising fetch: where a page was longer than the fetch window (the hooks reference beyond 200,000 characters, the channels reference) its later sections were not read, and the changelog copy carried no release dates. That is why several client questions below were left open. When this register was checked, the Claude Code pages it relies on (`mcp`, `hooks`, `permissions`, `skills`, `settings`, `memory`, `context-window`, `worktrees`, `tools-reference` and `env-vars`, all under code.claude.com/docs/en/) were fetched again as raw Markdown on 2026-11-17 and searched in full; entries that rely on that read say "raw docs" and name the page and section. Line numbers refer to commit `24e7bac9`; the source tree at this document's HEAD is byte-identical to it. A few facts were checked while this document was written; those say "checked while writing" and cite the file and line read. Facts checked later, when this register was checked against the other documents, say "checked while checking".

Each open question gives, in order: the question; why it matters, naming the plan item it blocks or the design choice it changes; what is known so far; how to answer it; and its status.

| Status | Meaning |
|---|---|
| open | Unanswered, and something in the plan depends on the answer. |
| partly answered | The evidence points one way, but a named gap remains. |
| parked | Nothing in the plan depends on it today. Answer it only if that changes. |
| decision needed | Not a fact to look up. Someone has to choose. |
| answered | Settled while this register was checked, from a source read then. The entry keeps its number and place so that links to it stay valid. |

Most "how to answer" steps use the real-client harness from #15 and 5.5c: a pinned `claude --print` with an isolated home directory, pointed at a local mock of the Anthropic Messages API, recording every JSON-RPC frame it exchanges with an MCP server. Q19 asks whether that harness can be built as planned, so it is the first question to settle.

## Index of open questions

| ID | Question | Blocks or changes | Status |
|---|---|---|---|
| Q1 | Does Claude Code show `isError` content text to the model? | 5.1h, L4-L6 | answered |
| Q2 | Do annotations change permission prompts or plan mode? | #8, M6, 5.2d | open |
| Q3 | Are read-only or idempotent calls retried once after a dropped connection? | #8, M6 | answered |
| Q4 | Does Claude Code consume `structuredContent`, `outputSchema`, `resource_link`? | 5.1f, M8 | open |
| Q5 | Does Claude Code send `progressToken` and `notifications/cancelled`? | 5.1e, 5.1i, M5 | open |
| Q6 | How does Claude Code's Streamable HTTP client behave, and when does SSE go away? | 5.1d | open |
| Q7 | Which protocol version does Claude Code request, and what happens on a downgrade? | L1, 5.6.29, 5.1b, 5.1d | partly answered |
| Q8 | Startup timeout, stdio first-connect retry, and cold start of `prep mcp` | #8, 5.2a | partly answered |
| Q9 | Are plugin MCP tools named `mcp__plugin_<plugin>_<server>__<tool>`? | #9, 5.2a, 5.2d | answered |
| Q10 | How can SourcePrep pre-grant permission for its read tools? | #9, 5.2a, 5.2d | partly answered |
| Q11 | `mcp_tool` hook input syntax, PostToolUse payload, `updatedInput` on MCP calls | 5.2a | partly answered |
| Q12 | Are hooks from several settings layers and plugins merged? | 5.2a | answered |
| Q13 | Is the flat `.claude/skills/prep.md` really ignored? | #9, M9 | partly answered |
| Q14 | How does ToolSearch rank deferred tools? | 5.1c | open |
| Q15 | Where do server instructions sit in the model prompt? | 5.1c, #8 | open |
| Q16 | Does any MCP client tell the server which model is reading? | #6, M1 | open |
| Q17 | How does Claude Code compact, and what survives of tool results? | 5.1f, 5.2a | partly answered |
| Q18 | Are nested `CLAUDE.md` files inlined, loaded on demand, or listed? | 5.2b | answered |
| Q19 | Can a pinned `claude --print` drive an MCP server hermetically? | #15, 5.5c, 5.2a CI | open |
| Q20-Q23 | Low-value client details (log and persisted-output locations, sampling, channels, elicitation hooks) | 5.2c (Q20 only) | parked |
| Q24 | Does mcp-remote relay server-to-client requests and capabilities? | #7, 5.1a, 5.1b | partly answered |
| Q25 | Which surface sends `local-agent-mode-prep`, and why did review sessions get the compact instructions? | #6, M1, 5.1c | partly answered |
| Q26 | Does the Desktop path honour `_meta` keys? | #8, 5.1c | open |
| Q27 | Can a workspace hint reach the daemon through mcp-remote? | 5.1a, M2 | parked |
| Q28 | Can Claude Desktop reach the daemon without mcp-remote? | 5.1d, 5.2a | open |
| Q29 | Do the swarm tests fail at HEAD? | #1, C1 | partly answered |
| Q30 | Are both observed empty indexes instances of C2? | #2, C2 | partly answered |
| Q31 | Which glob configuration does each pipeline stage read? | #13, M19, M22, M24 | open |
| Q32 | Which producer leaked nested dot-path file nodes? | M22 | open |
| Q33 | Are `engine/` Rust sources indexed for SourcePrep itself? | 5.4.1 | answered |
| Q34 | Do explicit `.mjs` specifiers resolve once `.mjs` has a language? | #13, M19 | open |
| Q35 | What does the plain TypeScript grammar cost on `.tsx`? | L20 | partly answered |
| Q36 | Did the November OCC pipeline runs index the current tree? | #14, M23 | parked |
| Q37 | Does a DNS-rebound GET to `/mcp/sse` carry an `Origin` header? | #3, C3 | open |
| Q38 | Can MCP request handling stall the daemon's event loop? | 5.1e, M5 | partly answered |
| Q39 | What produced the empty `Error:` result in the review session? | L5, 5.1h | partly answered |
| Q40 | Why do ToolSearch-loaded schemas show `number` for `integer` fields? | 5.5b | partly answered |
| Q41 | Is the scheduler's `max_concurrent=0` "Auto" path reachable? | 5.3, M14 | open |
| Q42 | Is the scheduler lock a contention source? | 5.3 | parked |
| Q43 | Does Ollama Cloud return 429, `Retry-After`, or in-band errors? | #12, M14, 5.3.1, 5.6.16 | open |
| Q44 | Does Ollama Cloud honour `num_predict`/`num_ctx`, and is the 16K cap real? | M16 | open |
| Q45 | What are Anthropic's prompt-caching minimums, TTLs and prices today? | 5.3.4, L16 | open |
| Q46 | What do Cursor, Codex, Windsurf and Qwen Code send and read? | #5, #6 | open |
| Q47 | Which OCC behaviours mirror current Claude Code? | none (§7) | parked |
| Q48 | Would the Messages API reject the message states OCC can produce? | §6 lesson | parked |
| Q49-Q53 | OCC curiosities (router, precedence, seatbelt, release assets, ruOS) | none | parked |
| Q54-Q64 | Archive-era (0.2.9) behaviour questions | none | parked |
| Q65 | Must every adopted behaviour trace to a public source? | §2 policy, all OCC-inspired items | decision needed |
| Q66 | What is OCC's own legal standing? | §2 policy | parked |
| Q67 | Should the public-mirror gate deny Anthropic markers? | §2 guardrail | decision needed |
| Q68 | Which checks gate a commit to main, and why did C1 get through? | #1, 5.5a | decision needed |
| Q69 | Are the `release.yml` problems known, and where are they fixed? | 5.5e | decision needed |
| Q70 | Does the A2A or Paperclip REST path need the Serve gate? | M12 | decision needed |
| Q71 | What makes a repo "external"? | 5.2e, M26 | decision needed |
| Q72 | Split `prep_audit`, or only re-annotate it? | #8, M6 | decision needed |
| Q73 | `alwaysLoad` on `prep` only, or on `prep_search` too? | #8, 5.1c | decision needed |
| Q74 | Keep the `/api/llm/proxy/*` endpoints? | #3, C3 | decision needed |
| Q75 | Wire budget accounting, or delete the budget UI? | M17, 5.3.3 | decision needed |
| Q76 | Where do the harness and the compatibility watch run, and what do they pin? | #15, 5.5c, 5.5d | decision needed |
| Q114 | How does Claude Code handle MCP prompt arguments, completions and malformed prompt results? | 5.1g, M8, L3 | open |
| Q115 | Does the idle timer pause during an elicitation dialog, and which enum form renders? | 5.1b, task 8.4 | open |
| Q116 | Which `CLAUDE.md` files load in a worktree nested under the main checkout? | 5.6.7, 5.2c, L22 | partly answered |
| Q117 | Daemon token on the mcp-remote path: a header, or token-exempt MCP routes? | #3, C3 (task 1.11) | decision needed |
| Q118 | Why does an older daemon outlive a restart, and which bridges still use it? | live validation of C1, C3 and every MCP fix | open |
| Q119 | Why are SourcePrep's context-mode searches so slow? | dogfood, 5.1e, L5 | open |
| Q120 | Does the knowledge-index supplement survive LOD compression? | none | parked |
| Q121 | Why does a `prep_observe` save return 11,175 characters? | none | partly answered |
| Q122-Q124 | Small untested checks (Vite on the LAN, the deployed docs page, mirror-gate status) | none (related: 1.4, H2, 7E) | parked |
| Q125 | Does the DCO sign-off rule apply to workshop commits, and is the DCO text verbatim? | §2 policy, git policy | decision needed |
| Q126 | Purge OCC's cloud-model summaries of zone (a) files; has the archeology run happened? | §2 policy | decision needed |
| Q127 | Which public source specifies `x-should-retry` and `retry-after-ms`? | #12, M14, 5.3.1 (task 6.2) | partly answered |
| Q128 | What does deleting the last named scope mean? | #2, C2 (task 0.12) | decision needed |
| Q129 | Start-up rebuild of C2 victims, or a dashboard banner? | #2, C2 (task 0.13) | decision needed |
| Q130 | Was SourcePrep's own two-file scope set on purpose? | dogfood, WP0 rollout | decision needed |
| Q131 | Add a root `.mcp.json` to this repository? | #5, H2 (task 4A.4) | decision needed |
| Q132 | Does M27 stay a separate ID, or fold into C3? | #3, C3, M27 | decision needed |
| Q133 | Is direct mode supported for Claude Code? | WP3 risks | decision needed |
| Q134 | Where does the Claude Code plugin live? | #9, 5.2a (task 4E.4) | decision needed |
| Q135 | What happens to stored concurrency values of 1? | 5.6.14 (task 6.13) | decision needed |
| Q136 | Should a read tool auto-register a project? | #8, M6 (task 3F.6) | decision needed |
| Q137 | Should SourcePrep's dogfood and concurrency text reach client repositories? | L25, L19 (task 4C.6) | decision needed |
| Q138 | Which port does the dashboard dev server use? | L8, L22, task 1.3 | decision needed |

Questions Q77-Q113 were answered during the review, and Q139 while this register was checked; they are listed in the last section. Q1, Q3, Q9, Q12, Q18 and Q33 were also answered while checking and keep their places above. Q114-Q138 were added while checking, from open decisions and questions in 02-11 that the first draft did not index; they sit in the topic sections below, after the entries those sections already held.

## Claude Code client behaviour

These are about the real Claude Code client, the thing every SourcePrep MCP decision depends on. The official docs answer much of the contract (see the answered section), but they are silent on several behaviours that change how SourcePrep should shape errors, annotations and transports. Several entries here were settled by the raw docs read while this register was checked; they keep their place and say so.

### Q1. Does Claude Code show `isError` content text to the model?

When a `tools/call` result carries `isError: true`, does current Claude Code pass the content text to the model as the tool result, or replace it with a generic failure message?

Why it matters: SourcePrep puts its recovery instructions in error text. `PROJECT_SELECTION_AMBIGUOUS` lists the candidate project ids and tells the agent to retry with `project_id`; `PROJECT_NOT_SERVED` tells the agent to ask the user to turn on Serve over MCP. If the text is dropped, the agent sees an opaque failure and usually falls back to grep. The answer decides the shape of 5.1h: SUMMARY already proposes returning recoverable routing conditions as `isError: false` guidance text, and a negative answer here would make that mandatory rather than defensive. It also affects how much the Low errors items, L5 (empty messages) and L6 (double-prefixed `MethodNotFound`), matter to users.

Known so far: Claude Code 0.2.9, in the decompiled archive, discarded the content of an error result and surfaced a generic message (`archive/open_claude_code/cli.mjs` around 186330-186333). OCC's client ignores the `isError` flag entirely (`v2/src/mcp/client.mjs:179-181`; ledger: occ-portability/X12). The docs pages read in the review did not describe `isError` handling. Checked while checking, raw docs (`mcp.md`, "MCP output limits and warnings"): when a tool returns a result marked `isError: true`, Claude receives the result's text as the tool's error message, and error text longer than about 11,000 characters keeps only its first 5,000 and last 5,000 characters with a marker between them. The section sits late in a 157 KB page, past where a summarising fetch stops. The page says nothing about how a JSON-RPC `error` response is shown, which is the path behind the empty `Error:` the review session saw (Q39).

How to answer: nothing more is needed for `isError` results. To learn how a JSON-RPC `error` response reaches the model, have a stub server in the harness return one with a marker string and look for the marker in the next `/v1/messages` request.

Status: answered for `isError` results: the text reaches the model. 5.1h still applies, because a recoverable routing condition reads better as guidance than as a failure, and error text should stay under about 10,000 characters so its middle is not cut.

### Q2. Do tool annotations change permission prompts or plan mode?

Does current Claude Code use `readOnlyHint` to skip the permission prompt, or to allow a tool in plan mode? Does it use `destructiveHint`, `openWorldHint` or `title` for anything?

Why it matters: #8 corrects SourcePrep's annotations (M6). `prep_audit` is marked `readOnlyHint` and `idempotentHint` but writes: it seeds and updates antibodies and starts audit runs. `openWorldHint` is true on tools that only call the loopback daemon. If `readOnlyHint` auto-approves or unlocks plan mode, flipping `prep_audit` to `readOnlyHint: false` adds a prompt users have never seen, which makes splitting it into a read tool and a write tool (Q72) more attractive. The answer also decides whether the 5.2d installer must write an allow rule, and whether the current "safe to auto-approve" wording in the instructions is describing client behaviour or only intent.

Known so far: the docs document `readOnlyHint` only as permission to run the call in parallel with other read-only calls (ledger: client-contract/A10). `_meta["anthropic/requiresUserInteraction"]: true` forces a prompt on every call (ledger: client-contract/A11). `destructiveHint`, `openWorldHint` and `title` are not described in the pages read (docs fact sheet item 7), and the permissions page does not say that `readOnlyHint` auto-approves (item 19). Checked while checking, raw docs: none of `permissions.md`, `mcp.md` or `hooks.md` mentions `destructiveHint` or `openWorldHint`, and `readOnlyHint` appears only in `mcp.md`, for parallel calls and the reconnect retry (Q3). OCC ignores annotations and blocks every MCP tool in plan mode (`v2/src/permissions/checker.mjs:45`); 0.2.9 predates annotations and prompted for every MCP tool.

How to answer: read the permissions and plan-mode pages in full, not through a summarising fetch. In the harness, expose two stub tools that differ only in `readOnlyHint`, call each in default mode and in plan mode, and record whether a permission request occurs (in `--print`, use `--permission-prompt-tool` to observe the request).

Status: open. The plan does not rely on auto-approval: 5.2d proposes an explicit allow rule.

### Q3. Are read-only or idempotent calls retried once after a dropped connection?

If the connection closes while a call to a `readOnlyHint` or `idempotentHint` tool is pending, does Claude Code repeat the call once on a new connection, and on which transports?

Why it matters: this is the practical risk behind M6. `prep_audit action=verify` is marked idempotent, so a reconnect could start a duplicate audit run (ledger: mcp-output/O3, verifier notes). Daemon restarts break connections routinely (CLAUDE.md, "Daemon Keep-Alive"). Combined with SourcePrep's own retry of POSTs after a `ReadTimeout` (L7; ledger: mcp-protocol/P6), a wrong `idempotentHint` on a writing tool can duplicate writes from both ends.

Known so far: the first docs reader recorded this behaviour from the MCP page, limited to HTTP servers and claude.ai connectors (docs fact sheet item 2). The verifier could not find it in the pages it read (ledger: client-contract/A10), and neither could the consolidation docs check behind the first draft of 03's CC-20, which called it unverified. Checked while checking, raw docs: `mcp.md` has a section "Mark tools that are safe to call twice". It says Claude Code can repeat a call that was pending when a connection closed, once and on a new connection, to an HTTP server or a claude.ai connector, for a tool whose `tools/list` entry sets `idempotentHint` or `readOnlyHint` to `true`; a call it does not repeat can fail with "connection closed before the tool call was answered". The same section says a `readOnlyHint` tool's calls also run in parallel with other read-only calls (Q80). The section sits near the end of a 157 KB page, which explains why the summarising fetches missed it. Because mcp-remote presents itself to the host as a stdio server, the rule applies to SourcePrep only once it serves Streamable HTTP directly (5.1d), not to the CLI's stdio wrapper or today's mcp-remote Desktop path.

How to answer: nothing more is needed from the docs. The harness can still confirm it with a stub HTTP server that drops the connection mid-call, counting how many times the call arrives.

Status: answered (raw docs). The retry is documented; the first round's "not documented" reading (the first draft of 03's CC-20, and 13's errata row for mcp-output/O3 as first written) was wrong, and this answer replaces it. It does not reach SourcePrep today and will once 5.1d serves Streamable HTTP. For #8 (M6) the rule stands: never mark a writing tool idempotent or read-only.

### Q4. Does Claude Code consume `structuredContent`, `outputSchema` or `resource_link`?

Does current Claude Code pass `structuredContent` to the model, validate results against `outputSchema`, or follow `resource_link` content blocks in tool results?

Why it matters: 5.1f reshapes SourcePrep's output for how agents read it, and structured citations would be one option. The ledger's fix sketch for M8 offers `resource_link` blocks as an alternative to the empty embedded resources in `prep-onboard` and `prep-health` (ledger: mcp-output/O7). If none of these reach the model, they are invisible extras.

Known so far: no official page read documents any of the three (ledger: client-contract/A13). The documented schema handling covers input schemas only: a tool whose input schema the API rejects is dropped from the request, names over 128 characters are left out, and 2.1.326 fixed root-level `anyOf`/`oneOf` arguments (docs fact sheet item 13). Resource subscriptions and `resource_link` in tool results are also undocumented (item 8). SourcePrep returns text only.

How to answer: in the harness, return a result whose text content and `structuredContent` carry different markers, and see which reaches `/v1/messages`. Do the same for a `resource_link` block.

Status: open. SUMMARY section 3 already decides to keep text results complete and treat structured data as extra.

### Q5. Does Claude Code send `progressToken` and `notifications/cancelled`?

Does current Claude Code put `_meta.progressToken` on `tools/call` requests, so that a server may send `notifications/progress`? Does it send `notifications/cancelled` when the user presses Esc, or when its idle timeout aborts a call?

Why it matters: 5.1e plans progress notifications on long calls (cold index loads, audit runs). The MCP spec only allows progress against a token the client supplied, so without a token 5.1e cannot work and an internal deadline is the only defence. 5.1i and M5 plan cancellation handling, which pays off only if the client sends `cancelled`. The idle windows are 300 s for network transports and 1,800 s for stdio, and calls move to the background after 120 s (ledger: client-contract/A15).

Known so far: progress notifications reset the idle timer (ledger: client-contract/A14), which implies Claude Code issues progress tokens, but no page read says so. Nothing read describes cancellation. The 2.1.326 changelog makes Esc close the wait during a reconnect, which is a different case. OCC ignores every server-to-client notification (ledger: occ-portability/X12), so it is no evidence.

How to answer: in the harness, log `params._meta` on every `tools/call`. For cancellation, run an interactive session against a stub stdio server that logs every frame, press Esc during a slow call, and look for `notifications/cancelled`.

Status: open.

### Q6. How does Claude Code's Streamable HTTP client behave, and when does SSE go away?

For a server added with `--transport http`: does Claude Code require, echo and recover an `Mcp-Session-Id` (for example after the daemon restarts and forgets it); does it open the optional GET stream for server-to-client messages; does it resume with `Last-Event-ID`? Separately, is there a removal date for the deprecated SSE transport?

Why it matters: 5.1d adds `POST /mcp` to the daemon. SUMMARY proposes accepting requests with or without `Mcp-Session-Id`; whether that is enough depends on what the client does after a restart. Server-to-client requests over HTTP (`roots/list` for 5.1a, `elicitation/create` for 5.1b) need either the GET stream or SSE-in-POST responses. A removal date for SSE would set the deadline for 5.1d, because SourcePrep serves only legacy SSE today.

Known so far: SSE is deprecated in favour of HTTP; Claude Code tries HTTP first and falls back to SSE (2.1.265+); a dropped HTTP or SSE server is retried five times with exponential backoff from 1 s; the first HTTP or SSE connect is retried three times on transient errors (ledger: client-contract/A16). No removal date was found (docs fact sheet, unverified list). OCC's HTTP client uses a non-spec `x-session-id` header, so it says nothing about the real client.

How to answer: point a pinned `claude` at a minimal Streamable HTTP stub that logs methods and headers; restart the stub mid-session and watch the recovery. Read the transport section of the MCP spec for what servers must support. Track SSE removal through the compatibility watch (5.5d).

Status: open. 5.1d already waits on #3, so there is time to answer this first.

### Q7. Which protocol version does Claude Code request, and what happens on a downgrade?

Which `protocolVersion` does current Claude Code send in `initialize`, and what does it do when SourcePrep answers `2024-11-05` whatever it asked for?

Why it matters: L1 and 5.6.29 propose echoing the client's version. The negotiated version decides which features are legal: Streamable HTTP (5.1d) and elicitation (5.1b) come from spec revisions later than `2024-11-05`, and the `instructions` field SourcePrep relies on is not part of `2024-11-05` either (ledger: mcp-protocol/P5). Version choice also has a known trap: a channel server that negotiates revision `2026-07-28` is not registered (ledger: completeness/N12). If a client honours the downgrade strictly, it might stop offering elicitation to SourcePrep.

Known so far: SourcePrep always returns `2024-11-05` (`server.py:66`, used at `3442-3443`) and never reads the client's version (ledger: mcp-protocol/P5). Sessions work today, so the clients in the audit log accept the downgrade, and Claude Code shows the instructions anyway. OCC hard-codes `2024-11-05` (ledger: occ-portability/X12). Checked while checking: every one of the 41 `initialize` messages in the Desktop app's current log for its `prep` entry (`~/Library/Logs/Claude/mcp-server-prep.log`, from 2026-11-09) requests `2025-11-25`, for both Desktop identities (Q25), and tool calls follow each handshake, so the Desktop surfaces accept SourcePrep's `2024-11-05` answer. The log does not print the server's reply; mcp-remote applies the negotiated version from it (`applyNegotiatedProtocolVersion`, in the proxy chunk cited in Q24). Raw docs (`mcp.md`, "MCP client runtimes"): Claude Code connects through a v1 runtime on MCP TypeScript SDK 1.x or a v2 runtime on SDK 2.0, which adds protocol revision 2026-07-28; it picks one per launch, and v2 is the default from 2.1.232 in sessions that fetch feature flags. The page does not say which revision the CLI requests from a server that answers `2024-11-05`, and the CLI's `initialize` is not logged anywhere SourcePrep keeps.

How to answer: capture the CLI's `initialize` in the harness (`protocolVersion` and `capabilities`), on both runtimes. Then answer with the echoed version and check that roots, elicitation and instructions still work.

Status: partly answered. The Desktop surfaces request `2025-11-25` and accept the downgrade; the CLI's request and the effect of echoing are still open.

### Q8. What are the startup limits, and can a cold `prep mcp` start exceed them?

What is current Claude Code's default MCP startup (connect) timeout? Is a stdio server whose first connect fails really never retried? Does `alwaysLoad` make session startup wait for the server? Can a cold start of `prep mcp` from the external volume exceed the limit?

Why it matters: #8 sets `_meta["anthropic/alwaysLoad"]` on the `prep` tool. The docs say a server-level `alwaysLoad: true` in the user's server config makes startup wait for that server's tools, capped at the 5-second connect timeout (ledger: client-contract/A2); the per-tool `_meta` key does not make startup wait (see below). So if a cold Python start is slow, the tool SourcePrep most wants loaded is not in the first prompt. The stdio first-connect rule matters for the plugin's stdio wrapper (5.2a) until 5.1d exists, and for the CLAUDE.md note that a client started before the daemon does not recover.

Known so far: `CLAUDE_CODE_MCP_STARTUP_WAIT_MS` sets the first-turn wait for non-interactive sessions (item 23). Claude Code 0.2.9 used 5,000 ms. Checked while checking, raw docs:
- `MCP_TIMEOUT` is the server startup timeout, default 30,000 ms (`env-vars.md`). MCP startup is non-blocking by default: servers connect in the background and their tools arrive as each finishes (`MCP_CONNECTION_NONBLOCKING`, same page).
- A per-tool `_meta["anthropic/alwaysLoad"]: true` loads that tool upfront, and the page says outright that startup does not wait for the server because of it. Only the server-level `alwaysLoad: true` in the user's configuration makes startup wait, capped at what the page calls "the standard 5-second connect timeout" (`mcp.md`, "Mark a tool to load upfront or stay deferred" and "Exempt a server from deferral").
- If a request needs tools from a server that is still connecting, Claude waits for it inside the `ToolSearch` call when tool search is on, or through the `WaitForMcpServers` tool when it is off. After a resume, a call to a server on its first attempt is held for up to 10 seconds (`mcp.md`, "Tools from a server that is still connecting").
- A stdio server's first connection is not retried. In an interactive session the server is marked failed until the user picks Reconnect in `/mcp`; a `claude -p` run continues without its tools. HTTP and SSE first connections are retried up to three times on transient errors (`mcp.md`, "Failed first connections" and "Stdio servers that exit or fail to start").

So a slow cold start delays SourcePrep's tools rather than losing them, unless `prep mcp` fails its first connection outright. The cold start time of `prep mcp` has not been measured.

How to answer: time `prep mcp` from launch to its `initialize` response with a cold file cache on the external volume, over several runs.

Status: partly answered. The client rules are documented; only the cold-start measurement remains.

### Q9. Are plugin MCP tools named `mcp__plugin_<plugin>_<server>__<tool>`?

When an MCP server is defined inside a Claude Code plugin, what name does the model see for its tools?

Why it matters: the plugin in #9 and 5.2a bundles SourcePrep's server. Its tool names appear in permission allow rules (5.2d), in hook matchers (the anchored `PreToolUse` matcher and any `mcp_tool` hook), in the skill's `allowed-tools`, in the server instructions (5.1c), and in CLAUDE.md text that names `mcp__prep__*`. A user who has both the plugin and a manual `claude mcp add prep` would see two copies of each tool under different names.

Known so far: the first docs reader found the `mcp__plugin_<plugin>_<server>__<tool>` form on the hooks and permissions pages (docs fact sheet items 15 and 19) and recommended documenting it. The verifier did not find it in the plugins reference and did not fetch the plugin components page (ledger: client-contract/A20, unverifiable). Checked while checking, raw docs: the MCP page gives the full form `mcp__plugin_<plugin-name>_<server-name>__<tool-name>`, with any character outside `A-Za-z0-9_-` replaced by `_` (`mcp.md`, "Plugin-provided MCP servers"); the permissions page writes a plugin server's rule as `mcp__plugin_my-plugin_database-tools__*` (`permissions.md`); and the hooks page says a matcher written against the bare server key never fires for a plugin-bundled server, so all of its tools are matched with `mcp__plugin_<plugin>_<server>__.*` (`hooks.md`, "Match MCP tools"). The `mcp_tool` hook handler still addresses plugin servers as `plugin:<plugin>:<server>` in its `server` field (ledger: client-contract/A6), a different syntax from the tool name. A user with both the plugin and a manual `claude mcp add prep` sees two copies of each tool under different names.

How to answer: nothing more is needed from the docs. The harness can confirm the names from the `tools` array of the request sent to the mock API.

Status: answered (raw docs). 4E.1 can fix the plugin's matchers and allow rules on this form; whether a skill's `allowed-tools` takes `mcp__` names is Q10.

### Q10. How can SourcePrep pre-grant permission for its read tools?

Can a plugin pre-grant permission for its own MCP tools? Does a skill's `allowed-tools` accept `mcp__` names, and does it pre-approve them while the skill runs? If neither, which settings file should `prep install claude-code` (5.2d) write an allow rule into, and how do the settings layers combine?

Why it matters: without a pre-grant, every SourcePrep call prompts until the user approves it, and the instructions currently promise "safe to auto-approve". 5.2a ships a skill with `allowed-tools` listing the read tools; 5.2d adds an allow rule with the user's consent. Which mechanism works decides where the read/write split from #8 has to be expressed.

Known so far: permission rules for MCP tools take the forms `mcp__<server>`, `mcp__<server>__*` and `mcp__<server>__<tool>`; allow-rule globs are accepted only after the literal server prefix, and bare `mcp__*` allow rules are skipped; project `.mcp.json` servers need a one-time approval (docs fact sheet item 19). The plugin manifest fields recorded do not include permissions (item 16). Plugin subagents ignore `mcpServers`, `hooks` and `permissionMode` (item 18). Whether `allowed-tools` accepts `mcp__` syntax is not stated in the text read (unverified item 17). Checked while checking, raw docs:
- A skill's `allowed-tools` pre-approves the listed tools only for the turn that invokes the skill; the grant clears with the user's next message, and session-wide pre-approval needs allow rules in permission settings (`skills.md`, "Pre-approve tools for a skill"). The page's examples are Bash rules only, so whether `mcp__` names work there is still not stated.
- Settings precedence, highest first, is managed, command line, project local, shared project, user, but `permissions.allow` lists merge across scopes rather than override (`settings.md`, "Settings precedence" and "Lists merge instead of overriding").
- `permissions.allow` rules in a project's `.claude/settings.json` apply only after the user accepts the workspace trust dialog; `claude -p` and the SDK ignore them in an untrusted folder with a warning. The trust rule covers the project's settings file, not user settings (`permissions.md`, "What runs before you trust a folder").

So `allowed-tools` alone cannot pre-grant for a session, and 5.2d's allow rule in user settings is the session-wide route.

How to answer: read the plugins reference for a plugin-level permission field. In the harness, install the plugin, invoke the skill, and check whether calls to `mcp__` tools listed in `allowed-tools` prompt within that turn.

Status: partly answered. Whether a plugin can pre-grant and whether `allowed-tools` accepts `mcp__` names are still open.

### Q11. What can an `mcp_tool` hook see of the triggering tool call?

What is the exact substitution syntax for an `mcp_tool` hook's `input`, and can it reference the triggering call's arguments (for example `${tool_input.file_path}`)? Does the `PostToolUse` payload include `tool_input`? Does `PreToolUse` `updatedInput` apply to MCP tool calls?

Why it matters: 5.2a wants a `PreToolUse` hook on edits that asks SourcePrep for the pre-edit brief of the file being edited, either as an `http` hook to the daemon or as an `mcp_tool` hook calling `prep_impact`. The ledger's N6 sketch uses a `PostToolUse` `mcp_tool` hook with `${tool_input.file_path}`. If substitution cannot reach the edited path, only the `http` or `command` variants work.

Known so far: `mcp_tool` hooks take `server`, `tool` and an optional `input` that supports `${path}` substitution; text output is treated like command stdout, and `isError: true` gives a non-blocking error (ledger: client-contract/A6). The exact substitution syntax and whether `updatedInput` applies to MCP calls are not in the text read (docs fact sheet, unverified item 15); the hooks reference was longer than the summarising fetch's 200,000-character window. OCC passes only the result to `PostToolUse` (`v2/src/hooks/engine.mjs:28`), which says nothing about upstream.

Checked while checking, raw docs (`hooks.md`): an `mcp_tool` hook's `input` string values take `${path}` substitution from the hook's JSON input, with `"${tool_input.file_path}"` as the page's own example ("MCP tool hook fields"). `PostToolUse` input carries `tool_input` and `tool_response`, plus an `mcp_server` object (name and source) for MCP tools (Q139). The page still does not say whether `updatedInput` applies to MCP tool calls.

How to answer: in the harness, return `updatedInput` from a `PreToolUse` hook on an MCP tool and check what the stub server receives.

Status: partly answered. The `http` hook variant in 5.2a avoids the remaining dependency.

### Q12. Are hooks from several settings layers and plugins merged?

When one event has hooks in user settings, project settings, local settings, managed settings and a plugin's `hooks/hooks.json`, do all of them run, or does one layer replace another?

Why it matters: users who followed the opt-in instructions in `tools/prep_pre_edit_hook.py` have a `PreToolUse` hook in `~/.claude/settings.json` or in the project's `.claude/settings.json` (the script's docstring offers both, lines 14-15). If the plugin (5.2a) adds its own and both run, every edit gets two briefs and twice the latency; the plugin then needs to detect and retire the manual hook. That manual hook also takes its daemon URL from the repository (L21; ledger: daemon-security/S4), so retiring it is worth doing anyway.

Known so far: the docs list the hook config locations (docs fact sheet item 15). Checked while checking, raw docs (`hooks.md`): hook entries merge across settings levels rather than replacing each other, and an enabled plugin's hooks merge with the user and project hooks. All matching hooks for an event run in parallel. The same handler defined in more than one settings file runs once, but a plugin's or skill's copy of it stays separate. So a user with the manual pre-edit hook in settings and the plugin's `PreToolUse` hook gets two briefs per edit, and the plugin rollout must retire the manual hook (10, rollout row 11). OCC's `deepMerge` replaces arrays (`v2/src/config/settings.mjs:93-103`), which is OCC's behaviour, not evidence about upstream.

How to answer: nothing more is needed. The harness can confirm it by putting a marker-writing hook in two layers and in a plugin and counting the markers.

Status: answered (raw docs).

### Q13. Is the flat `.claude/skills/prep.md` really ignored?

Does Claude Code ignore a skill written as a flat `.claude/skills/prep.md` with a `tools:` field?

Why it matters: M9 and #9 move the generated skill to `.claude/skills/prep/SKILL.md` with `allowed-tools`. If the flat file is ignored, no project ever got value from it, and the migration should delete the legacy file, which the generator currently refuses to overwrite. A smaller residual: the skill listing truncates `description` plus `when_to_use` at 1,536 characters (docs fact sheet items 5 and 17), but the share of context all skill descriptions may use was not stated.

Known so far: the docs list only the directory form for project, personal and plugin skills (ledger: client-contract/A21); `allowed-tools` is the tool field, and unrecognised fields are ignored silently (docs fact sheet item 17). The review session loaded the three directory-form project skills and not the flat file. Its `prep` skill came from the user-level `~/.claude/skills/prep` symlink to `packages/paperclip-skill/SKILL.md`, so name shadowing makes this supporting evidence rather than proof (ledger: distribution/D2, completeness/N4). The older `.claude/commands/*.md` format still works, but the flat file sits under `skills/`, not `commands/`.

How to answer: in the harness, with no user-level `prep` skill, place only the flat file and check the skill listing in the system prompt sent to the mock API.

Status: partly answered. #9 does not wait on it.

### Q14. How does ToolSearch rank deferred tools?

What does ToolSearch match a query against (name, description prefix, keywords, embeddings), how does it rank results, and does the server's instructions text take part?

Why it matters: 5.1c rewrites the instructions and tool descriptions with trigger words first. Knowing the ranking would let SourcePrep test whether an agent's natural queries ("who imports X", "blast radius") find `prep_impact` ahead of built-in tools.

Known so far: tool search matches the query against tool names and descriptions, reading only within the length limits (4,096 characters for instructions and upfront tools, 16,384 for deferred tools, and matching only within the shorter limit; ledger: client-contract/A5). The live ToolSearch tool's own description, observed in the review session and again while writing this document, offers `select:` and keyword forms, and `+term` to require a term in the name; that is observed behaviour, not documentation. 2.1.326 fixed tool search sometimes loading another server's tool when asked for an exact name. OCC's substring filter (`v2/src/tools/tool-search.mjs:35-76`) does not mirror any of this.

How to answer: in the harness, register stub tools with controlled descriptions, script ToolSearch queries from the mock model, and read which tools come back in the next request.

Status: open, low priority. 5.1c's guidance holds whatever the ranking.

### Q15. Where do server instructions sit in the model prompt?

Where does Claude Code place an MCP server's `instructions` in the request it sends to the model, and is that text inside the cached prefix?

Why it matters: SUMMARY section 3 says to keep the instructions and tool text byte-stable across sessions because they sit in the cached prefix. That is an inference. If the instructions are inside the cached system prefix, any per-session variation (for example putting index freshness or the resolved project into the instructions) would break caching for the whole prefix, and #8 should keep them static. The 5.1c rewrite also uses one variant for every Claude client, which helps either way.

Known so far: only tool names and server instructions load at session start, and the instructions appear in the system context when a server supplies them (docs fact sheet item 6). Exact placement is not documented in the pages read.

How to answer: in the harness, inspect the `system` blocks and their `cache_control` breakpoints in the first `/v1/messages` request.

Status: open.

### Q16. Does any MCP client tell the server which model is reading?

Does Claude Code, or any MCP client, tell a server which model will consume its results?

Why it matters: `_CLIENT_BUDGETS` sizes output by client name (`server.py:161-191`) as a proxy for context window, and its comment notes that Claude Code serves both 1M-token and 200K-token models (`server.py:164-167`). M1 and #6 fix the name matching; a model identity would let SourcePrep size per model and stop depending on names at all.

Known so far: `initialize` carries `clientInfo` name and version only (ledger: client-contract/B1-B3). Sampling support is not documented (docs fact sheet item 12). Nothing observed carries a model id.

How to answer: in the harness, record every client frame, including `_meta` on `tools/call`, and check the current MCP spec for any model hint.

Status: open. The plan does not depend on it: 5.1c uses one instruction variant for every Claude client.

### Q17. How does Claude Code compact, and what survives of tool results?

How does current Claude Code compact a long session: with a model-written summary or mechanically, at what threshold, and what happens to old MCP tool results (cleared, cut to their first characters, summarised)? Does a `SessionStart` hook with source `compact` fire after automatic compaction as well as after `/compact`?

Why it matters: 5.1f asks for a one-line digest in the first ~150 characters of every result, on the grounds that compaction-like trimming keeps only the head of a result. That rationale comes from OCC's micro-compaction, which cuts string tool results longer than 200 characters down to 100 (ledger: occ-portability/X13), not from documented Claude Code behaviour. 5.2a re-injects prep context through `SessionStart` on all five documented sources, matcher `startup|resume|clear|compact|fork` (Q87); that covers automatic compaction only if the hook fires for it.

Known so far: `SessionStart` supports the `startup`, `resume`, `clear`, `compact` and `fork` sources and accepts `additionalContext` (ledger: client-contract/A7, completeness/N6; `hooks.md` matcher table). `PreCompact` and `PostCompact` exist, and `PostCompact` cannot inject context: it has no decision control and is not among the events whose `additionalContext` reaches Claude (ledger: client-contract/A9). OCC's ADR-001:129-133 claims summarisation, API token counting and `clear_tool_uses_20250919`, but OCC implements none of them; its compactor is a chars/4 estimate plus truncation. Claude Code 0.2.9 compacted only on request. Checked while checking, raw docs (`context-window.md`, "What survives compaction" and "When your context fills up"):
- Compaction replaces the conversation with a structured summary. Automatic compaction works the same way as `/compact`, at a threshold that depends on the model (given on the model-config page, which was not read).
- Afterwards the project-root `CLAUDE.md`, unscoped rules, auto memory and skill descriptions are re-injected from disk; up to five recently read or edited files are re-read, a file over 5,000 tokens coming back as a path reference; invoked skill bodies return capped at 5,000 tokens each and 25,000 in all.
- Context that hooks added earlier is summarised with the rest of the conversation, and `SessionStart` hooks that match `compact` run and add their output to the compacted context.
- Old tool results, MCP results included, are summarised with the conversation. The page describes no cutting of results to their first characters.

How to answer: read the model-config page for the thresholds. In the harness, script a long session in which the mock reports large `usage` numbers so automatic compaction triggers, and check whether any tool results are cleared before the summary.

Status: partly answered. 5.2a's `SessionStart` re-injection covers automatic compaction. Keep 5.1f's digest-first rule as guidance, but its trimming rationale is gone; the per-model thresholds and any clearing of tool results before compaction are still open.

### Q18. Are nested `CLAUDE.md` files inlined, loaded on demand, or listed?

Does current Claude Code inline subdirectory `CLAUDE.md` files at session start, load them when Claude reads files in that directory, or only list their paths?

Why it matters: per-module guidance could live in nested `CLAUDE.md` files or in `.claude/rules/*.md` files with `paths:` frontmatter. 5.2b chooses rules, which load when Read, Write or Edit touches a matching file (ledger: completeness/N5). Nested files matter only if rules prove insufficient.

Known so far: rules with `paths:` load on matching file access (ledger: completeness/N5); `@path` imports work up to four hops (docs fact sheet item 20); `AGENTS.md` handling is answered (Q85). Claude Code 0.2.9 listed nested `CLAUDE.md` paths without inlining them (archive `cli.mjs` around 182786-182791). Checked while checking, raw docs: current Claude Code loads `CLAUDE.md` and `CLAUDE.local.md` files in subdirectories of the working directory on demand, once Claude reads, writes or edits a file in that subdirectory, not at launch (`memory.md`, "How CLAUDE.md files load"). After compaction they reload on demand, and their earlier text is summarised with the conversation (`context-window.md`). Path-scoped rules load the same way, so 5.2b's choice of `.claude/rules/` loses nothing against nested files and adds glob scoping. Files in directories above the working directory are a different case (Q116).

How to answer: nothing more is needed.

Status: answered (raw docs).

### Q19. Can a pinned `claude --print` drive an MCP server hermetically?

Can a pinned Claude Code CLI, run as `claude --print` with an isolated `HOME` and `CLAUDE_CONFIG_DIR` and `ANTHROPIC_BASE_URL` pointed at a local mock, be given an MCP server and permission to call its tools without any interactive step or network access?

Why it matters: #15 and 5.5c depend on it, and so does every "how to answer" step in this document that says "in the harness". The plugin CI step in 5.2a (validate, install, list, uninstall) and fixture re-recording in 5.5d use the same harness.

Known so far: OCC's `scripts/plugin-e2e.mjs` shows that the real CLI runs against a mock `/v1/messages` (JSON and SSE) and `/v1/messages/count_tokens` with `HOME`, `USERPROFILE` and `CLAUDE_CONFIG_DIR` isolated, pinned to `@anthropic-ai/claude-code@2.1.283` with `--ignore-scripts` in CI. It never exercises MCP, though: it covers `claude plugin ...` and `claude --print --model --max-turns` only. Its weak points are worth avoiding: a loose `/messages` URL match, a silent `{}` for unknown endpoints, no detection of text injected into `system`, and an `npx --yes skills@1.7.2` step that needs the network (ledger: occ-portability/X1). The docs give the needed parts: `--mcp-config` with `-p` (unverified item 2), `CLAUDE_CODE_MCP_STARTUP_WAIT_MS` (item 23), an `mcp__prep__*` allow rule (item 19). The fact sheet records that project `.mcp.json` servers need a one-time approval, and suggests `--mcp-config` or a user-scope entry inside the isolated config directory (item 19). Checked while checking, raw docs (`permissions.md`, "What runs before you trust a folder"): that approval is asked for in interactive sessions only; under `claude -p` and the SDK a repository's `.mcp.json` servers connect without asking, while `permissions.allow` rules in an untrusted `.claude/settings.json` are ignored with a warning. So the harness grants tools with `--allowedTools` or an allow rule in the isolated user settings, and `--mcp-config` keeps the server definition independent of the working directory. Tool deferral only happens for models that support it, so the harness must name such a model or set `ENABLE_TOOL_SEARCH=false` for tests that skip ToolSearch, and `CLAUDE_CODE_DISABLE_EXPERIMENTAL_BETAS` strips deferral (items 3 and 23).

How to answer: build one test first. The mock scripts a ToolSearch call (or the test sets `alwaysLoad`) and then one `tool_use` for `mcp__prep__prep` against a stub server; the test records every frame and asserts on `initialize`, `tools/list` and the tool result in the next request. Installing the pinned package needs the network once, at setup.

Status: open. It is the first task of #15.

### Q20-Q23. Low-value client details

| ID | Question | Why it is parked | How to answer |
|---|---|---|---|
| Q20 | Where does Claude Code write a server's stderr or a per-server log, and where does it save a result that crossed the 50,000-character threshold? The debug log is `~/.claude/debug/<session-id>.txt` when debug mode is on (docs fact sheet item 22); a per-server log path and the persisted-output location are not stated (unverified item 4). Checked while checking: an over-limit result is saved in the session's `tool-results` directory under `~/.claude/projects/` (raw `mcp.md`, "MCP output limits and warnings"). | Only `prep doctor` and the diagnose skill (5.2c) would point users at these, the debug log already works, and SourcePrep's results stay far below the threshold (Q78). | Debug-config docs page; `claude --debug='mcp,startup'` with a stub that writes to stderr and returns one oversized result. |
| Q21 | Does Claude Code support MCP sampling (`sampling/createMessage`)? Not documented in the pages read (item 12). | No plan item uses it. It would let SourcePrep borrow the user's session for small model tasks instead of BYOK, which is a new product idea, not a fix. | MCP docs page; harness capture of the `initialize` capabilities. |
| Q22 | What is the exact channel protocol (the `claude/channel` notification shape and capability declaration)? `channels-reference.md` was not fetched (unverified item 14). | Channels are a research preview behind an allowlist; ledger: completeness/N12 defers them, and hooks (5.2a) give most of the value. | Fetch the channels reference when channels leave preview. |
| Q23 | What are the input and output schemas of the `Elicitation` and `ElicitationResult` hooks? Not in the text read (unverified item 15). | 5.1b needs the elicitation request and response, not the hooks around it. | Read the rest of the hooks reference. |

### Q114. How does Claude Code handle MCP prompt arguments, completions and malformed prompt results?

When a user runs `/mcp__prep__<prompt>` with more words than the prompt declares arguments, are the extra words dropped, joined into the last argument, or rejected? Does Claude Code call `completion/complete` for prompt arguments? Does it reject a `prompts/get` result whose message `content` is an array, or pass it on?

Why it matters: 5.1g and fix-first #11 make prompts user entry points. M8 fixes `prep-onboard` and `prep-health`, whose message content is an array; what users see today (a schema error, or two empty attachments) depends on the third part. L3 fixes completions, which pays off only if the client calls the method. `prep-plan` and `prep-investigate` take free text, which loses words if surplus tokens are dropped.

Known so far: arguments are split on whitespace into single tokens (Q94). Whether the last argument takes the rest of the line is not documented (03, CC-30); checked while checking, the raw `mcp.md` section "Execute MCP prompts" says only that arguments are parsed against the prompt's defined parameters, and the page does not mention completions. Positional matching is known only from 0.2.9 (03, CC-30). The M8 rejection is inferred from the MCP TypeScript SDK 1.32.1 schema, not observed in Claude Code (ledger: mcp-output/O7; 08, M8). Whether Claude Code uses completions was not checked (08, L3). 09's 5.1g first recorded the surplus-token question.

How to answer: in the harness, invoke a two-argument stub prompt with four words and record the `prompts/get` params; return a result with array content and look for an error or for what reaches the mock API; advertise `completions` and type a partial argument in an interactive session.

Status: open.

### Q115. Does the idle timer pause during an elicitation dialog, and which enum form renders?

While Claude Code shows a server's elicitation dialog, does the tool-call idle timer (300 s for network transports, 1,800 s for stdio) keep running? Which titled-enum schema form does it render as a picker?

Why it matters: 5.1b and task 8.4 elicit a project choice instead of failing with `PROJECT_SELECTION_AMBIGUOUS`. If the timer runs while the user reads the dialog, a slow answer aborts the call. The choice maps project names to ids, so it needs a titled enum.

Known so far: elicitation is supported in interactive sessions (Q96), and progress resets the idle timer (Q79). Checked while checking, raw docs: a call waiting on an open elicitation dialog is not moved to the background while the dialog is open (`mcp.md`, "Automatic backgrounding of long tool calls"); the page says nothing about the idle timer during the dialog or about enum forms. 09's 5.1b first recorded both questions. No `initialize` from the Desktop app's `prep` entry declares `elicitation` (Q24), so on the Desktop path 5.1b falls back to error text whatever the answer.

How to answer: in an interactive session against a stub HTTP server, send an elicitation in each titled-enum form and answer after 300 s.

Status: open. Needed before 8.4.

### Q116. Which `CLAUDE.md` files load in a worktree nested under the main checkout?

When a session starts in a worktree under `.claude/worktrees/<name>/`, does Claude Code also load the main checkout's `CLAUDE.md` from the directory above?

Why it matters: 5.6.7 keeps the pointer stanza byte-stable so that two loaded copies cannot contradict each other, and check 10 of the 5.2c doctor reports duplicate SourcePrep stanzas; both were written without knowing whether the parent copy loads. It also decides whether L22's stale main-checkout `CLAUDE.md` reaches every worktree session.

Known so far (raw docs, checked while checking): the memory page says Claude Code loads `CLAUDE.md` and `CLAUDE.local.md` from the working directory and every directory above it (`memory.md`, "How CLAUDE.md files load"). The worktrees page says a worktree session started from the desktop app reads settings, hooks, skills, agents, commands and `.mcp.json` from the main checkout's root, but `CLAUDE.md` and `.claude/rules/` from the worktree (`worktrees.md`, "What worktrees share with the main checkout"). Observed while checking: the session that checked this register runs in this worktree, and its loaded project instructions came only from the worktree's `CLAUDE.md`, although the main checkout's file differs (`cmp` reports a first difference at line 190). That session is a workflow subagent, and the worktrees page says a subagent takes its instruction files from the main conversation ("Isolate subagents with worktrees"), so it is one observation, not a rule.

How to answer: put a marker line in the main checkout's `CLAUDE.md`, start a CLI session in a worktree under `.claude/worktrees/` and run `/memory` or `/context`; repeat from the desktop app.

Status: partly answered.

## mcp-remote and the Desktop path

The Desktop path carries most of SourcePrep's recorded traffic: 685 of the 1,026 named tool calls in the audit log come from `local-agent-mode-prep (via mcp-remote …)` (ledger: client-contract/B2). It reaches the daemon through mcp-remote, a stdio-to-SSE bridge, and the daemon's `/mcp/sse` endpoint. Every unknown about that bridge is an unknown about most of the traffic recorded on this machine. The audit log covers one developer's usage, not SourcePrep's user base ([01_METHOD.md](01_METHOD.md), "Limits of this review").

### Q24. Does mcp-remote relay server-to-client requests and capabilities?

Does mcp-remote forward the host's `initialize` capabilities (`roots`, `elicitation`) to the daemon? Does it relay server-to-client requests (`roots/list`, `elicitation/create`, `ping`) from the daemon's SSE stream to the host, and carry the host's responses back through `POST /mcp/message`? Does the Desktop host itself answer `roots/list`?

Why it matters: #7 and 5.1a resolve the project from the client's roots, and 5.1b elicits a project choice instead of failing. On the Desktop path both work only if mcp-remote relays the requests and responses. If it does not, Desktop sessions keep ending in `PROJECT_SELECTION_AMBIGUOUS` (M2) and need the workspace-hint fallback in Q27. SourcePrep's own SSE handler must also start routing responses (an `id` with no `method`) to a pending-request map; today it treats them as an unknown method (ledger: mcp-protocol/P7).

Known so far: SUMMARY section 9 and section 5.1a flag this, and the ledger notes it as unknown (ledger: completeness/N9, verifier notes). The bridge versions seen in the audit log are 0.8.6, 0.13.5, 0.14.0, 0.14.2, 0.14.3, 0.15.1, 0.15.2 and 0.16.6 (ledger: client-contract/B2). CLAUDE.md records that mcp-remote 0.16.6 retries the SSE stream every 3 s and re-runs `initialize`. The Claude Code docs say Claude Code answers `roots/list` (ledger: client-contract/A12), but the Desktop host is a different client and the docs do not cover it. SourcePrep has never sent `roots/list`, and the audit does not store `initialize` params, so the audit holds no evidence (ledger: client-contract/B5).

Checked while checking: the Desktop app logs what mcp-remote forwards for its `prep` entry (`~/Library/Logs/Claude/mcp-server-prep.log` and four rotated files). All 27 `local-agent-mode-prep` `initialize` messages in the current file declare `roots: {listChanged: true}`; none of the 41 declares `elicitation`; the 14 `claude-ai` messages declare neither. The host also sends `notifications/roots/list_changed` through the bridge, every one logged Local→Remote (107 in the current file, 852 across the five). SourcePrep ignores every notification without reading it (`server.py:5011-5015`). The bridge versions in this log are 0.16.5 and 0.16.6. In the npx cache the running bridges start from, the proxy's message loop (`node_modules/mcp-remote/dist/chunk-UZ6Y4QJH.js:32430-32555`, the chunk `dist/proxy.js` imports) rewrites the client name in `initialize` (Q25), sends every server message, requests included, on to the host, and sends every host message, responses included, to the server. Two steps on that path were not traced: a message transformer, empty unless configured, and a protocol-era negotiation in `auto` mode. The cache is not internally consistent: its `package.json` and that chunk say 0.15.2, a second chunk written on 2026-11-17 (`chunk-MKB2ICYW.js`) says 0.16.6 and carries the same loop, and the Desktop log names 0.16.5 and 0.16.6, so the code read may not be the exact build running.

How to answer: on a daemon branch, log the full `initialize` params received on `/mcp/sse`; after `notifications/initialized`, send `roots/list` and log the response or the timeout.

Status: partly answered. The Code-tab host offers roots and reports changes, and the bridge passes messages both ways; the remaining test for #7 is one `roots/list` round trip from the daemon. The Desktop path does not offer elicitation, so 5.1b's dialog cannot appear there.

### Q25. Which surface sends `local-agent-mode-prep`, and why did review sessions get the compact instructions?

Which product surface sends `clientInfo.name` `local-agent-mode-prep (via mcp-remote X)` with version `1.0.0`? Which component appends the `(via mcp-remote X)` suffix? And why did the review's own sessions receive the compact instructions, which require a client name containing `claude` or `gemini`?

Why it matters: #6 and M1 give this client the Claude budget and the compact instructions because it is Claude Code running in the Desktop Code tab, and the match must not depend on a suffix format that another component controls. The budget follows the name on the calls. Which connection supplies the instructions the model reads is a separate matter, and it decides what #6's matching change does to the text Code-tab sessions see. 5.1c's single instruction variant for every Claude client reduces, but does not remove, the dependency.

Known so far: the name accounts for 685 of 1,026 named calls through 2026-11-17, and its suffix is part of the logged name (ledger: client-contract/B2). Checked while checking: mcp-remote appends the suffix. Its proxy rewrites `clientInfo.name` in the `initialize` it forwards to add ` (via mcp-remote <version>)` (`chunk-UZ6Y4QJH.js:32463`, and `chunk-MKB2ICYW.js:38525` in the 0.16.6 chunk, in the npx cache of Q24). A second identity, `claude-ai (via mcp-remote 0.16.6)` with version `0.1.0`, appears in 12 "MCP client detected" log lines and has no tool-call rows (ledger: client-contract/B3). The Desktop app's log for its `prep` entry shows both identities, `local-agent-mode-prep` with version `1.0.0` (27 handshakes, bridge 0.16.5 or 0.16.6) and `claude-ai` with version `0.1.0` (14), so both are surfaces of the Desktop app behind its one configured `prep` entry, and `claude-ai` is not a claude.ai web connector; which Desktop surface `claude-ai` is was not established (03, CC-63). The ledger's identification of `local-agent-mode` with the Desktop Code tab started from a project memory note (ledger: client-contract/new-1). It no longer rests on that note alone: the review ran in Code-tab sessions, and its own tool calls are audited under this name (next paragraph; 03, CC-61 and CC-63).

Yet the verifier sessions received the 269-character compact instructions (ledger: mcp-output/O2 and its dogfood notes), and so did the sessions that wrote and checked this document. `_build_instructions` returns the compact text only when the lower-cased name contains `claude` or `gemini` (`server.py:234-236`), which `local-agent-mode-prep (via mcp-remote …)` does not. Checked while checking: read with its write-ahead log, the audit database records all 145 tool calls in the review window (15:02:07 to 16:03:34 UTC, 10:02 to 11:03 local), and all 179 calls on 2026-11-17 up to 14:10 local, under `local-agent-mode-prep (via mcp-remote 0.16.6)` ([11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md), "Telemetry for the review window"). The immutable read used earlier, which leaves out the write-ahead log, ends at 15:13:43 UTC and holds the first 42 of those calls. So the review's tool calls used `local-agent-mode-prep`, and the compact instructions came from another connection. The stdio proxy's log (`.sourceprep/logs/mcp-stdio.log` in the main checkout) records 15 `claude-code` 2.1.325 connections that day, one at 10:01:39 local, 28 s before the review's first call, which resolved to the main checkout's project pointer; yet `claude-code` has no audited tool call since 2026-09-21 (03, CC-62). A project memory note from 2026-09-15 records that the Desktop config's mcp-remote `prep` entry is bridged into Code-tab sessions next to the user-scope stdio `prep`, and that the stdio server never receives the calls. One explanation fits all of this: two `prep` servers in each Code-tab session, the stdio one connecting as `claude-code` and supplying the compact instructions, the bridged one receiving every call. The stdio log is shared with sessions in other repositories, so the timing does not prove it. The other candidate 03 names is the paired `claude-ai (via mcp-remote 0.16.6)` connection, whose name also contains `claude` (03, CC-63).

How to answer: run `/mcp` in a Desktop Code-tab session and see whether two `prep` servers are connected. Compare the Desktop app's timestamped `mcp-server-prep.log` with the stdio log at the start of a known session; the daemon's "MCP client detected" lines carry no timestamp, so the launchagent logs give order, not time. Record `client_version` in audit rows (part of #6).

Status: partly answered. The name is the Desktop Code tab's, corroborated by the review's own Code-tab calls being audited under it (03, CC-61 and CC-63), and the suffix is mcp-remote's. What stays open is which connection supplies the compact instructions. The `/mcp` check settles that, and it should be made before #6's matching rule is fixed. Q131 depends on it.

### Q26. Does the Desktop path honour `_meta` keys?

Does the Desktop path (host plus mcp-remote) pass the `_meta` of `tools/list` entries through, and does it honour `anthropic/alwaysLoad` and `anthropic/maxResultSizeChars`?

Why it matters: #8 sets `alwaysLoad` on `prep` so that the orientation call never needs a ToolSearch step. For the dominant client that only helps if the key survives the bridge. The output cap choice in SUMMARY section 3 (a hard cap of about 48K versus `maxResultSizeChars`; ledger: mcp-output/O1 fix sketch) also depends on it.

Known so far: a third-party issue (claudeissues 78478) reports that Claude Desktop's code agent ignores `maxResultSizeChars` while the CLI honours it; it is not official (ledger: client-contract/new-4, client-contract/A3 notes). SourcePrep sets no `_meta` on any tool today (ledger: mcp-output/O1, O2). Tool schemas reach the model re-serialised on this path (Q40), so tool definitions pass through a converter somewhere between the daemon and the model; whether `_meta` survives it is unknown.

How to answer: on a branch, add `_meta: {"anthropic/alwaysLoad": true}` to `prep` and check in a Desktop Code-tab session that `prep` is callable without a ToolSearch step (for example, `/context` lists it as loaded). For the size key, return a test result over 50,000 characters with and without the key.

Status: open. The hard cap does not depend on it.

### Q27. Can a workspace hint reach the daemon through mcp-remote?

Can the generated Desktop config pass a workspace hint to the daemon through mcp-remote, as a URL query (`/mcp/sse?workspace=…`) or a custom header, and does mcp-remote keep it across reconnects?

Why it matters: 5.1a proposes this as the fallback for daemon-hosted sessions if Q24 shows that roots are not relayed. It would reduce M2's `PROJECT_SELECTION_AMBIGUOUS` errors on the Desktop path.

Known so far: no test was made. The daemon builds a fresh `MCPServer` for each `GET /mcp/sse` with `project_id=None` and `use_process_cwd=False` (`api/routers/mcp_sse.py:68-80`), so it reads nothing from the request today. A hint baked into one config entry is static: it pins that entry to one project and cannot follow the directory a session was opened in, so it helps users with one main project and not users who switch. Checked while checking: the mcp-remote README in the local npx cache documents `--header` for custom headers on every request and `--header-file` to keep a value out of the process list ("Custom Headers"), so a header hint can be passed, the same mechanism Q117 weighs for the daemon token. A query string on the SSE URL was not checked.

How to answer: on a daemon branch, log the query string and headers of `GET /mcp/sse`, and check that a header survives an mcp-remote reconnect.

Status: parked. The Desktop host declares roots (Q24), so a hint is needed only if the `roots/list` round trip fails.

### Q28. Can Claude Desktop reach the daemon without mcp-remote?

Once 5.1d adds Streamable HTTP, can Claude Desktop connect to `http://127.0.0.1:8400/mcp` directly? Would a desktop extension bundle (`.mcpb`) be a better install route than a hand-edited config?

Why it matters: a direct connection would remove the bridge and with it Q24, Q25 (suffix), Q26 and Q27. Claude Code plugins accept `.mcpb` and `.dxt` bundles through `mcpServers` (docs fact sheet items 16 and 21), so a bundle could serve both the plugin (5.2a) and Desktop.

Known so far: the Claude Code docs do not cover Claude Desktop's connection behaviour to a local HTTP server, or `.mcpb` install behaviour (docs fact sheet, unverified item 21).

How to answer: Claude Desktop's own documentation; a manual test against an HTTP stub once 5.1d exists.

Status: open. It does not block anything before 5.1d.

### Q117. Does the daemon token reach the daemon through mcp-remote, or do the MCP routes stay token-exempt?

Once C3's per-install token is on by default (tasks 1.10 and 1.12), should generated Desktop configs pass it to mcp-remote as an `Authorization` header, or should `GET /mcp/sse` and `POST /mcp/message` stay token-exempt behind the Host and Origin checks?

Why it matters: task 1.11 and 07's compatibility table. The Desktop path carries most recorded tool calls (Q97). A header must be written into the Desktop app's config, where it shows in the process list unless a header file is used, and it must work with every bridge version users run. Token-exempt MCP routes keep the config simple but leave the MCP surface behind the Host and Origin checks alone.

Known so far: 07 records the choice as open (C3, "Compatibility impact"). Checked while checking: the mcp-remote README in the local npx cache documents `--header` and `--header-file` ("Custom Headers"; the cached `package.json` says 0.15.2). Bridge versions seen on this machine run from 0.8.6 to 0.16.6 (Q24); whether the oldest accept `--header` was not checked. `/health` and `/events` are already token-exempt (`src/prep/server.py:239`), which Q132 concerns.

How to answer: decide. If the header route is chosen, test `--header-file` with the pinned bridge against a daemon in `enforce` mode across a daemon restart, and have `prep doctor` flag Desktop entries without it.

Status: decision needed.

### Q118. Why does an older daemon outlive the restart, and which bridges still use it?

A `prep.cli serve --port 8400` process started 2026-11-15 17:36 is still alive although a newer one, started 2026-11-17 08:33, holds the listening socket. What keeps it alive, and do Desktop sessions attached to it keep getting the old code?

Why it matters: CLAUDE.md ("Daemon Keep-Alive") says a mid-session daemon restart self-heals because mcp-remote reconnects. If an old process keeps serving streams that were already attached, a restart does not deliver a fix to running Desktop sessions, live validation of C1, C3 or any MCP change can run against stale code, and two processes may write the same SQLite stores. 07's checker noticed the process and left it out of 07.

Known so far (checked while checking, with `ps` and `lsof`): PID 75680 started 2026-11-15 17:36:38, has parent PID 1, no longer listens on 8400, and holds four established server-side connections on `127.0.0.1:8400`. Their peers are four `mcp-remote http://127.0.0.1:8400/mcp/sse` processes started 2026-11-14 15:52, 2026-11-15 15:42 and 2026-11-16 09:39 (two), launched by three other copies of the Desktop app installed on this machine. PID 85211, started 2026-11-17 08:33:29, is the listener, and the bridges started after it are attached to it. The start times match the launchagent run logs `daemon_20261115_223638.log` and `daemon_20261117_133329.log` (named in UTC). A project memory note records that a restart needed SIGKILL because open SSE streams hang uvicorn's graceful shutdown, which fits a process that closed its listener and kept its streams.

How to answer: read the launchagent and watchdog logs around 2026-11-17 13:33 UTC for the stop sequence; check whether PID 75680 still writes audit rows; reproduce with one attached mcp-remote and a watchdog restart, and see whether the stream moves to the new process.

Status: open.

## SourcePrep internals

These can all be answered from SourcePrep's own code, data or a short experiment. Most were left open only because the research ran under read-only rules that forbade executing SourcePrep code.

### Q29. Do the swarm tests fail at HEAD?

Do `tests/test_swarm_orchestrator.py` (`test_coordinator_produces_plan` at :75, `test_synthesis_produces_cross_group_insights` at :218, `test_full_swarm_happy_path` at :272), `tests/test_swarm_orchestrator_timeout.py` and `tests/test_swarm_stress.py` fail at HEAD because of the C1 `NameError`?

Why it matters: #1 is a one-line import, and the fix should land with a test that fails before it and passes after it. The answer also feeds Q68: if these suites fail, something let a red suite reach main.

Known so far: the three tests drive the real `_llm_call_with_timeout` with a `MagicMock` model client, and no `conftest` injects the missing names, so by reading they must fail (ledger: llm/L1). The commit that introduced the bug, `8d67ff94`, says 239 hold/pause tests and 183 orchestrator tests were run (ledger: llm/new-3). The daemon logs since that commit contain no swarm runs, so there is no live occurrence either. Checked while checking: the fix commit `c3f74e66` (2026-11-17, on local `main`, not on `origin/main` `5864bc6e` or this branch) says 9 swarm tests failed before it, naming coordinator plan, synthesis insights, the full run, coordinator routing, `think=False`, timeout fallback and zombie cleanup ([07_DEFECTS_CRITICAL_HIGH.md](07_DEFECTS_CRITICAL_HIGH.md), C1). The last four match tests in `test_swarm_orchestrator_timeout.py` (for example `test_coordinator_passes_think_false` at :209) and `test_swarm_stress.py` (`TestZombieSessionCleanup` at :271). `test_synthesis_chunked.py` patches `_llm_call_with_timeout` (from :141) and `test_synthesis_chunked_integration.py` replaces `SwarmOrchestrator` with a stub (:240-242), so neither can fail on C1. Nobody in this review ran the tests.

How to answer: `.venv/bin/pytest tests/test_swarm_orchestrator.py tests/test_swarm_orchestrator_timeout.py tests/test_swarm_stress.py tests/test_soft_hold_primitive.py -v`, once at `24e7bac9` and once on `main`, to record #1's before and after.

Status: partly answered by the fix commit's own report; the review has not run the tests.

### Q30. Are both observed empty indexes instances of C2?

Were the two near-empty semantic indexes seen during the review both produced by C2? One is OCC's: `.sourceprep/manifest.json` shows `build.mode: "empty_scope"`, `files_total: 0`, `roots: []` and an empty `documents.json`, from pipeline run `run-208c07c06141`. The other is SourcePrep's own main-checkout CodeIndex, built 2026-11-01, which covers 2 files and 80 chunks with `chunks_code: 0`.

Why it matters: C2 and #2 are rated critical on mechanism. Two live instances would confirm the blast radius. SourcePrep's own CodeIndex holds 80 chunks from two planning READMEs, so its dogfood searches ran against those chunks, plus at most three knowledge-index chunks from the supplement (Q120), not mostly against LLM-written summaries. That is what explains the section 8 "docs over code" results ([11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md), "SourcePrep code searches returned the same two planning docs").

Known so far: the mechanism is confirmed: `post_flight.py:208` turns a never-set scope into `[]`, which `index.py:412-433` treats as "embed nothing", and the post-flight build runs after every deep-enrichment group (ledger: indexing/I2). The OCC attribution is an inference from timing (the manifest timestamp falls right after the knowledge stage), `roots: []`, and a config with no `included_paths` key; the pipeline logs that would name the CodeIndex trigger were not read, and another caller passing `[]` would look the same. For SourcePrep's own index, the verifier noted that a user scope selection may be the cause and did not check (ledger: indexing, dogfood notes). Checked while writing: the main checkout's `.sourceprep/manifest.json` records `build.mode: "incremental"`, not `"empty_scope"`, with `files_total: 2`, `chunks_total: 80`, `built_at` 2026-11-01T16:58:37Z, and the 6-glob dashboard default (`md`, `py`, `ts`, `tsx`, `js`, `json`) as its include list. So the recorded build is not the C2 empty-scope write; a scoped incremental build fits the numbers better. Both manifests carry `roots: []`, so that field does not point to C2 by itself. Checked while checking (`registry.db` opened read-only): the SourcePrep half is settled. Its registry config holds an explicit `included_paths` of `docs/Phase136_Dogfood-fixes/README.md` and `docs/Phase145_Pipeline-UI-Reliability/README.md` (row updated 2026-10-19T04:48:29Z), the same two files the CodeIndex manifest lists. The key is present, so this index is an explicit scope, not C2; whether it was set on purpose is Q130 ([11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md); 07, C2 live evidence). OCC's registry config has no `included_paths` key, and its manifest still reads `empty_scope`, 0 files, built 2026-08-26. 07 counts 11 of 17 embedded-mode manifests on this machine at `empty_scope`, 6 of them with no key.

How to answer: read the pipeline log of `run-208c07c06141` for the CodeIndex build trigger, and check OCC's named scopes. After #2, re-run deep enrichment on an unscoped project and assert that the manifest mode is not `empty_scope` (the regression test #2 already calls for).

Status: partly answered. The SourcePrep half is answered (explicit scope, not C2); the OCC attribution to post-flight still rests on timing. The fix does not wait on it; the record and Q129's recovery scope do.

### Q31. Which glob configuration does each pipeline stage read?

In the OCC run, the structural (trace) stage used the large `config_manager.py` default, which includes `.mjs`, while the registry's project config held the 6-glob dashboard default and `repo_policy.json` held a third set. Which configuration does each stage actually read, and in what order of precedence?

Why it matters: #13 derives every extension table from one registry, and M19, M22 and M24 all turn on what is walked and embedded. A single registry does not help if stages keep reading different glob sets.

Known so far: the ledger counts 24 extension tables, of which only `config_manager.py:66-67` and `atlas/markdown_links.py:56` cover `.mjs`/`.cjs` (ledger: indexing/I1). The Python-resolved exclude list is passed into each Rust walk (`trace/builder.py:97-105, 458-464`), and `**/.*` is re-added on every policy load (ledger: indexing/I5). The default include list is what decides which secret-bearing files are indexed (ledger: daemon-security/S2). Checked while writing, in OCC's `.sourceprep/`: `trace_manifest.json` (built 2026-08-26) and the CodeIndex `manifest.json` both record 106 include globs, which are the 105 entries of today's `_DEFAULT_UI_CONFIG["include_globs"]` in `config_manager.py` plus `**/*.markdown`; `repo_policy.json` holds six different globs (`bash`, `markdown`, `md`, `py`, `sh`, `zsh`), none of them JavaScript. SourcePrep's own main checkout disagrees with itself too: its `repo_policy.json` lists 11 globs including `**/*.rs`, while its CodeIndex manifest records the 6-glob dashboard default (Q33). Checked while checking: the manifests show the structural stage used different sources on the two projects. OCC's `trace_manifest.json` (run `run-8757876bee6c`, 2026-08-26) records the 106-glob default, while SourcePrep's (run `run-880fe0df4341`, 2026-11-01) records exactly the 6-glob list its registry row holds. Both registry rows now hold that 6-glob list, but OCC's was last updated 2026-09-16, after its build, so whether it held `include_globs` in August is unknown. Nobody has traced in code which stage reads which source.

How to answer: a code read from the orchestrator into the trace builder, the CodeIndex build (`index.py`) and `repo_profile.py`, producing a table of stage against config source and precedence.

Status: open. Do it before #13.

### Q32. Which producer leaked nested dot-path file nodes?

Ten nested dot-path file nodes, such as `packages/ui/.storybook/main.ts` and `packages/*/.eslintrc.json`, are in SourcePrep's own graph despite the blanket `**/.*` exclude. Which code path added them?

Why it matters: M22's fix replaces the blanket exclude with an explicit dot-directory catalogue and a kept-directory allowlist (`.github` and similar). If some producer ignores the exclude list, the allowlist will be applied unevenly. It is the same class of problem as the walker's include overrides beating `.gitignore` (ledger: daemon-security/new-1).

Known so far: enforcement is not uniform and the producer was not identified (ledger: indexing/I5).

How to answer: read the provenance fields of those nodes in `trace_nodes.jsonl`, and list every builder that writes file nodes (the Rust graph, the Python builder, and any path that turns references into nodes).

Status: open.

### Q33. Are `engine/` Rust sources indexed for SourcePrep itself?

Symbol search on SourcePrep's own project did not return `prep_walker::detect_language`. Are the Rust sources under `engine/` indexed at all?

Why it matters: 5.4.1 proposes deriving the canonical extension registry from the Rust `detect_language`, and impact analysis across the Rust/Python boundary needs those files in the graph. It is also a dogfood question about SourcePrep's own defaults.

Known so far: the index-dogfood reader's symbol search failed. Checked while writing, in the main checkout's `.sourceprep/`: `trace_nodes.jsonl` (built 2026-11-01, 33,631 nodes) has no node under `engine/` and no `.rs` file at all; 25,633 of its nodes are under `docs/`. Yet `repo_policy.json` lists `**/*.rs` among its 11 include globs, and its 77 exclude globs name no `engine/` path (only `**/target/**` touches Rust output). The CodeIndex manifest's include list is the 6-glob dashboard default, which has no `*.rs`. So the Rust sources are not in SourcePrep's own graph. Checked while checking: the structural stage did not use `repo_policy.json`'s list. The main checkout's `.sourceprep/trace_manifest.json` (run `run-880fe0df4341`, 2026-11-01 15:31 UTC) records `config.include_globs` as the registry's 6-glob list (`md`, `py`, `ts`, `tsx`, `js`, `json`), which has no `*.rs`; none of its 2,343 file hashes is under `engine/` or ends in `.rs`. The registry's `trace.ignore_patterns` names no `engine/` path.

How to answer: after the include-glob fix (Q31, #13), rebuild the trace for SourcePrep and check for `engine/` nodes; repeat `prep_search` with `type=symbol` for `detect_language`.

Status: answered. No, and the cause is the include list the structural stage used; indexing Rust needs the fix from Q31 and #13.

### Q34. Do explicit `.mjs` specifiers resolve once `.mjs` has a language?

Once `.mjs` files get a language (#13, M19), do explicit-extension specifiers such as `./tools/registry.mjs` resolve to file nodes?

Why it matters: the OCC dogfood run found no dependents for `registry.mjs`, which has three importers. #13 should fix that, but only if resolution works after the language mapping lands.

Known so far: a relative specifier resolves through an exact match against `path_set` first (`engine/crates/prep-graph/src/lib.rs:609-618`), so it should resolve if `.mjs` file nodes are in `path_set`. The resolver's extension and index-file lists (`lib.rs:340-341, 515-521`) lack all four ESM/CJS extensions (ledger: indexing/I1), so bare specifiers without an extension would still fail. M20 adds a second hazard: relative specifiers are keyed globally and resolved from the first importer only (ledger: indexing/I3). No build was run.

How to answer: a Rust unit test in `prep-graph` with `.mjs` files importing each other by explicit extension and by bare specifier from two directories.

Status: open; it belongs in #13's tests.

### Q35. What does the plain TypeScript grammar cost on `.tsx`?

How many symbols, imports and call edges does SourcePrep lose by parsing `.tsx` with the plain TypeScript grammar?

Why it matters: L20. If the loss is small, the fix stays low priority.

Known so far: `typescript.rs:28-32` picks `LANGUAGE_TYPESCRIPT` for `.tsx`, and `LANGUAGE_TSX` is referenced nowhere; parse errors are silent. In the on-disk graph, 83 of 478 `.tsx` files have no symbols against 64 of 175 `.ts` files, so symbol yield is not visibly worse. The verifier expects the cost to fall on call edges inside JSX more than on top-level symbols (ledger: indexing/I8).

How to answer: parse a sample of `.tsx` files with both grammars in a Rust test and compare symbols, imports, calls and `ERROR` node counts.

Status: partly answered.

### Q36. Did the November OCC pipeline runs index the current tree?

Did the November runs on OCC, each reporting `all_complete`, index the tree as it stands?

Why it matters: it is the root of the section 8 finding "stale index, confident answers", which M23 and #14 address with a freshness line in every response.

Known so far: OCC's files on disk have mtime 2026-11-17 09:58 local, later than the last pipeline run (13:33 UTC, 08:33 local), and `v2/src/tools/text-encoding.mjs` is missing from the index. `auto_rebuild.enabled` is false for OCC, which may explain it. `AGENT_CONTEXT.md` is dated 2026-08-26 while pipeline logs kept reporting `all_complete` through 2026-11-17 (ledger: completeness/N3). Checked while writing: the 2026-11-17 log (`pipeline_20261117_133337.log`) holds only self-heal scans that find every stage already complete and two `resume_point` decisions with `choice: "all_complete"` and `skip_mtime_cascade: true`; 30 of the 58 pipeline logs in OCC's `.sourceprep/logs/` have the same 2,875-byte size. That points to resume no-ops rather than rebuilds, and the trace and CodeIndex manifests are both dated 2026-08-26.

How to answer: compare the trace manifest's file list with `git ls-files` at the run time, and read the resume logic to confirm that `skip_mtime_cascade` skips the changed files.

Status: parked. #14 addresses the user-visible symptom whatever the answer.

### Q37. Does a DNS-rebound GET to `/mcp/sse` carry an `Origin` header?

When a page that has rebound a hostname to 127.0.0.1 opens `/mcp/sse`, does the browser send an `Origin` header?

Why it matters: C3 and #3. `/mcp/sse` checks `Origin` on GET but lets a request with no `Origin`, or with `Origin: null`, through (`api/routers/mcp_sse.py:88-89`). If a rebound same-origin GET carries no `Origin`, today's check gives no protection against rebinding. Once #3 adds Host-header validation the question is moot, so it only matters for judging today's exposure.

Known so far: by the Fetch spec, a same-origin GET generally carries no `Origin`; the verifier inferred this and did not test it (ledger: mcp-protocol/new-1). Chrome's local-network-access prompts reduce rebinding in Chrome; Safari and Firefox remain exposed (ledger: daemon-security/S1, verifier notes).

How to answer: a local rebinding test (a test hostname mapped to 127.0.0.1 in `/etc/hosts`, served from a page on that hostname) with the daemon logging request headers, in each browser.

Status: open, and moot once #3 lands.

### Q38. Can MCP request handling stall the daemon's event loop?

In daemon-hosted sessions, the MCP server runs inside the daemon and calls the daemon's own REST API over loopback. Can that deadlock, or can synchronous work in the MCP handlers stall the event loop the REST API also runs on?

Why it matters: 5.1e proposes an internal deadline of about 45 s per handler; M5 deals with cancellation. A stalled loop delays every concurrent session and can turn into the timeouts behind Q39.

Known so far (checked while writing): the MCP server uses `httpx.AsyncClient` (`server.py:390-396`), so a loopback call yields the loop instead of blocking it, and a deadlock by waiting on the same loop is not possible on that path. FastAPI runs plain `def` endpoints in its thread pool. The MCP layer's own synchronous filesystem work inside async code is small: `_check_atlas_signal` (`server.py:334-389`) calls `_get_project_path_sync` and stats a signal file on each `prep` call, which its docstring puts at about 0.1 ms. The rules-file reads in `_project_has_rules_file` (`server.py:257`, reads at 291 and 298) have no production caller; only tests patch the method. Whether any async daemon endpoint does heavy synchronous work, such as a cold index load, was not checked, and that is where a stall would come from. Daemon calls time out after 30 s and are retried once, so a slow read fails after about 60 s (ledger: mcp-protocol/P6).

How to answer: run the daemon with asyncio debug mode and a low slow-callback threshold under concurrent `prep` and `prep_search` load, and take a stack dump during a slow call.

Status: partly answered.

### Q39. What produced the empty `Error:` results in the review session?

`prep_search` calls in the review session came back as `Error:` with nothing after it, and others as "Connection closed" or "Request timed out". What produced them?

Why it matters: L5 and 5.1h. If the cause is the empty-message path below, the fix is in SourcePrep and Q1 is not involved.

Known so far: SUMMARY recorded one such call; [11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md) ("Errors and timeouts") found that this understates it. Checked while checking, in the audit database read with its write-ahead log: 16 SourcePrep context-mode `prep_search` calls failed in the review window, 15 with `ReadTimeout` and 1 with `ReadError`, after 35 to 91 s (median 67 s). A probe 11 issued at about 17:36 UTC, with no other call in flight, also ended in `ReadTimeout` after 65 s. The leading explanation for the empty text is mechanical. An `httpx.ReadTimeout` on the retried attempt is not wrapped by the `_api_*` helpers; anyio raises a bare `TimeoutError`, which httpx re-raises with an empty string, and `handle_request` turns it into JSON-RPC `-32603` with `str(e)` as the message, which is empty (`server.py:485-531, 553-578, 5053-5058`). That happens after two 30 s timeouts. Ten of the 16 failures took 60 to 81 s, which fits that path; six (35 to 51 s, and 91 s) do not and were not traced. Which row produced the bare `Error:` cannot be attributed, because audit rows carry no session id (ledger: mcp-output, dogfood notes), and the link to the specific client display was not checked (ledger: mcp-protocol/P8). Why those searches are slow at all is Q119.

How to answer: reproduce one timeout against the daemon with the MCP server's debug logging on, and record the JSON-RPC error the client receives; trace one of the six off-pattern failures in the daemon log.

Status: partly answered.

### Q40. Why do ToolSearch-loaded schemas show `number` for `integer` fields?

The tool schemas Claude sees after loading SourcePrep's tools through ToolSearch declare `max_chars` and `k` as `number`, while `mcp_tools.py` declares `integer`. Why?

Why it matters: the 5.5b contract suite validates input schemas. If the client sees a transformed schema, the tests must check the shape on the wire and the shape the model receives as well as the source. A `number` type also lets a model pass `1.5` for `k`, so the handlers should validate or coerce.

Known so far (checked while writing): the schemas loaded in the session that wrote this document show `max_chars` and `k` as `number` and carry a `"$schema": "http://json-schema.org/draft-07/schema#"` key. `mcp_tools.py` declares both as `integer` (`mcp_tools.py:50`, `125-134`) and no `$schema` key appears anywhere in `mcp_tools.py` or `mcp/server.py`. The descriptions match the current source text exactly, which argues against a different daemon build. The loaded schema also lists its properties in alphabetical order, while `mcp_tools.py` puts `query` first. 11 adds that the loaded `prep_impact` and `prep` schemas carry no `required` key, where `mcp_tools.py` declares `"required": []` (`:224`, `:91`), while `prep_search` keeps `"required": ["query"]`, so the converter also drops empty `required` arrays ([11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md), "Client behaviour observed during the review"). The added `$schema` key, the dropped empty arrays and the reordering show the schema was re-serialised by some converter between the daemon and the model: mcp-remote, the host, or the client's own schema handling.

How to answer: capture `tools/list` at three points: what the daemon sends, what mcp-remote writes to its stdio side, and the `tools` array the client sends to the mock API in the harness.

Status: partly answered. Where the conversion happens is still open.

### Q41. Is the scheduler's `max_concurrent=0` "Auto" path reachable?

The scheduler documents `max_concurrent == 0` as the "Auto" sentinel for unbounded, header-driven discovery (`services/pipeline/scheduler.py:195-198`). Does any production path configure a cloud slot with 0?

Why it matters: 5.3.1's retry helper and the AIMD concurrency logic interact. Project policy is that cloud concurrency is discovered, not hard-coded (the tension the ledger notes in llm/L8). If the Auto path is unreachable, discovery never runs for header-rich providers.

Known so far (checked while writing): `configure_node` clamps `new_max = max(1, max_concurrent)` at `scheduler.py:378`, so a slot configured through it can never hold 0, and a grep finds no literal `max_concurrent=0` in `src/prep`. Other slot-creation paths (construction, persisted state, the settings UI's "Auto" value) were not traced.

How to answer: trace every slot-creation path, then add a test that configures Auto and asserts the slot's effective ceiling.

Status: open.

### Q42. Is the scheduler lock a contention source?

`_provider_supports_auto_detect` reads the settings store and is called while the scheduler holds its lock (`scheduler.py:387, 410, 449, 479`). Is that measurable contention under load?

Why it matters: only as a performance note for 5.3.

Known so far (checked while writing): those four calls, and a fifth at `scheduler.py:537`, all sit inside `configure_node` under its `with self._lock:` at line 377, so they run on reconfiguration, not on every backoff as the first-wave note said. Further calls sit on the throughput and ceiling paths (`_record_throughput_for_slot` at 1166, `_persist_cloud_ceiling` at 1390, `_record_ceiling_edge` at 1523); whether the lock is held there was not traced. No profile exists.

How to answer: profile a cloud-heavy rebuild with many concurrent slots.

Status: parked.

### Q43. Does Ollama Cloud return 429, `Retry-After`, or in-band errors?

When a request exceeds the plan's concurrency, does Ollama Cloud queue it silently, return 429, send `Retry-After`, or put an error object inside the NDJSON stream?

Why it matters: #12, M14 and 5.3.1 build one retry helper that honours `Retry-After` and retries 429 and 5xx. Ollama Cloud is SourcePrep's primary LLM target, so the answer decides how much of that work helps the main path, and whether stream parsing needs to look for in-band errors (5.6.16, task 6.15).

Known so far: `src/prep/data/concurrency_limits.json:6-9` says Ollama Cloud silently queues beyond plan concurrency and sends no 429 or `x-ratelimit-*` headers, citing ollama/ollama#15663. The comment above `_MAX_429_RETRIES` in `llm_client.py:395-399` assumes a 429 means the queue is full. The retry code never reads `Retry-After` (ledger: llm/L2). In-band errors were not checked.

How to answer: a controlled overload test on a free-tier key (concurrency 1): send N parallel requests, and log status codes, headers and the streamed body; also send an over-long prompt to see what an in-band error looks like.

Status: open.

### Q44. Does Ollama Cloud honour `num_predict` and `num_ctx`, and is the 16K output cap real?

For `:cloud` models, does Ollama Cloud honour `options.num_predict` and `options.num_ctx`? Is output capped at 16K tokens regardless?

Why it matters: M16's fix passes an explicit `num_predict` (the ledger suggests 8,192-16,384) for the swarm coordinator and synthesis calls, which today default to 2,048 (ledger: llm/L4). If Ollama Cloud ignores the option, the fix changes nothing on the primary provider.

Known so far: `batch_profiles.py:46` and `:123-128` describe a hard 16K output limit for Ollama Cloud with no `max_tokens` knob. `generate()` defaults to `num_predict` 2,048 and omits `num_ctx`, so the server default applies (ledger: llm/L4). Not tested.

How to answer: request long output with `num_predict` 4,096 and again with 20,000, and compare `eval_count` and `done_reason`.

Status: open.

### Q45. What are Anthropic's prompt-caching minimums, TTLs and prices today?

What is the minimum cacheable prompt length per Claude model, which TTLs are available, and what are the cache-write and cache-read price multipliers?

Why it matters: 5.3.4 marks the Anthropic system block as `ephemeral` and caches the stable prefix of swarm worker prompts, whose grounding text is rebuilt per worker today (`concept_generate_swarm.py:244-248`). L16, and the cost accounting in 5.3.3, need the real numbers.

Known so far: SourcePrep sets no `cache_control` anywhere; the ledger's sketch assumes a threshold of about 1,024 tokens, which is unverified (ledger: llm/L6).

How to answer: Anthropic's prompt-caching documentation.

Status: open. The docs answer it in minutes.

### Q46. What do Cursor, Codex, Windsurf and Qwen Code send and read?

What `clientInfo.name` does Cursor send? What MCP config file, format and key do Codex, Windsurf and Qwen Code read?

Why it matters: #5 fixes the Claude Code config target, but the same generator (`mcp_config.py`) and UI (`packages/ui/src/config/mcpSetup.ts`) emit configs for other clients, with the same risk H2 found. `_CLIENT_BUDGETS` has a `cursor` key for a name never observed, and #6 extends the same table.

Known so far: Cursor's name was never observed locally. Codex was: checked while checking, the stdio proxy's log (`.sourceprep/logs/mcp-stdio.log*` in the main checkout) records `codex-mcp-client` version `0.150.0-alpha.8` on 33 connections from 2026-08-26 to 2026-09-06, before the audit had a client field, and `rmcp` connections there carry versions 3.0.0, 3.1.0 and 3.2.0 ([03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md), CC-62). Observed names in the audit besides the Claude ones are `antigravity-client` (107 calls, last 2026-11-01), `rmcp` (66, last 2026-11-09), `Windsurf` (6, last 2026-09-07), `repro-sse-client` (17, a test harness) and `unknown` (20, 2026-09-06); the audit records no versions (ledger: client-contract/B4). `rmcp` is the name of the official Rust MCP SDK, so that string probably identifies a library default rather than a product. The UI lists Codex with file "MCP config or AGENTS.md" and key `mcpServers` (`mcpSetup.ts:55-60`) and Windsurf with `.windsurf/mcp.json` (`mcpSetup.ts:100-105`, `mcp_config.py:124-126`). Neither file has a Qwen Code target, though CLAUDE.md lists Qwen Code as supported. None of these paths was checked against vendor documentation.

How to answer: each vendor's MCP documentation; record names from live sessions once #6 stores client versions.

Status: open, low priority.

### Q119. Why are SourcePrep's context-mode searches so slow?

SourcePrep context-mode `prep_search` calls took a median of 18.1 s when they completed and failed after 35 to 91 s when they did not, against a CodeIndex of 80 chunks. Why?

Why it matters: these timeouts, not one empty `Error:`, were the review's main dogfood failure (Q39), and they push agents back to grep. 5.1e's internal deadline and #14's freshness line do not make search faster. The cause may be shared with Q38.

Known so far: in the review window 16 SourcePrep context searches failed (15 `ReadTimeout`, 1 `ReadError`, median 67 s); completed ones took a median of 18.1 s and up to 62.9 s, against 4.0 s and 28.4 s on OCC, while `prep_impact` stayed near 54 ms ([11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md), "Errors and timeouts"). A probe with no other call in flight still timed out after 65 s. Ten failures fit two 30 s read timeouts and one retry (`server.py:395`, `470-531`); six (35 to 51 s, and 91 s) do not. 11 names knowledge routing over the 6.9 MB `knowledge_documents.json` and trace expansion over the 21.8 MB `trace_edges.jsonl` as plausible costs; no profile was taken. The daemon log has no per-line timestamps, so background pipeline load cannot be ruled out. The failures are saved as dogfood observation `2601997d7f5e` (2026-11-17, SourcePrep project).

How to answer: time `/context` for the SourcePrep project directly, with and without trace expansion and the knowledge supplement; run the daemon with asyncio debug mode (Q38); log per-stage timings in the search route.

Status: open.

### Q120. Does the knowledge-index supplement survive LOD compression?

`src/prep/api/routers/projects/search.py:1431-1459` adds up to three knowledge chunks when the CodeIndex has fewer than 100 chunks. Do they survive the level-of-detail compression that `max_chars` applies afterwards?

Why it matters: it decides whether a near-empty CodeIndex (a C2 victim, or a narrow scope like Q130's) still answers from the knowledge index. Nothing in the plan depends on it.

Known so far: in the trace-expansion path the supplement is appended after the CodeIndex chunks and before compression (`search.py:1484-1494`). No agent reported a `knowledge-enriched` chunk, and the one off-scope chunk seen could have come from trace expansion instead ([11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md), "SourcePrep code searches returned the same two planning docs").

How to answer: a `/context` call on a project with fewer than 100 chunks and a small `max_chars`, recording which chunk sources survive.

Status: parked.

### Q121. Why does a `prep_observe` save return 11,175 characters?

Why it matters: a save confirmation needs a few hundred characters, and 11 KB per save costs context on every dogfood observation, which CLAUDE.md asks agents to make often. Nothing in the plan depends on it.

Known so far (checked while checking, audit database read with its write-ahead log): on 2026-11-17 every successful save on the SourcePrep project, ten of them including the review's five at 16:03 UTC, returned exactly 11,175 characters, whatever the content, and one save on another project returned 5,679. The two 3,171-character rows that day were `ProjectSelectionAmbiguousError` results, not saves. The size comes from a write-through refresh: `tool_save_observation` appends the result of `POST /projects/{id}/context` with an empty query, `max_chars: 4000` and `include_atlas: True` to the confirmation (`server.py:2036-2047`). The save branch passes no `limit` (`server.py:4893-4905`), so the extra list arguments the client sent are not the cause. Why the refresh returns about 11,000 characters against a 4,000-character budget, presumably the atlas, was not traced.

How to answer: call the context route with those arguments and see which section exceeds `max_chars`; then decide whether a save should return the refresh at all.

Status: partly answered.

### Q122-Q124. Small untested checks

| ID | Question | Why it is parked | How to answer |
|---|---|---|---|
| Q122 | While `dev.sh` runs, can another machine on the LAN read the daemon API through Vite? `dev.sh:158` passes `--host`, `vite.config.ts:19` sets `host: '0.0.0.0'` and `:21` port 5274, and the proxy rewrites `Host` to `127.0.0.1:8400` (07, C3, marked not tested). | Task 1.4 binds Vite to loopback, which makes it moot; it affects developers only. | From a second machine, request a proxied route such as `/projects` through `http://<lan-ip>:5274` while `dev.sh` runs. |
| Q123 | Does the deployed docs site still show the wrong Claude Code config? `websites/apps/docs/src/app/mcp/terminal/page.tsx` renders the `MCP_TOOLS` entries that H2 corrects (07, H2). | The H2 fix reaches users at the next docs deploy whatever the answer. | Load the live page and compare it with the H2 fix. |
| Q124 | Does `public-mirror-gate.yml` pass today? Its header comment (lines 6-10) still says the job is expected to fail until the dead-codename scrub lands. | Q67's markers can be added either way; it decides whether a marker failure would be noticed. | `gh run list --workflow public-mirror-gate.yml --branch main`. |

## OCC

OCC was a map, not a source of truth (SUMMARY section 7). These questions matter only if SourcePrep ever cites OCC as evidence of upstream behaviour, which the plan avoids by using the docs and the real-client harness instead.

### Q47. Which OCC behaviours mirror current Claude Code?

Do OCC's claims about upstream hold: 80% auto-compaction, micro-compaction and an ephemeral `cache_control` on the static system prefix (ADR-001:129-132, ADR-002:58-60); and the hook and tool fields OCC attributes to the 2.1.295 and 2.1.296 changelog (`onFailure: "block"`, Read `allow_large`, `updatedMCPToolOutput`, and `--max-turns` counting every model request)?

Why it matters: little. SUMMARY section 7 classifies OCC features as mirroring upstream, OCC's own, or stub; any contract SourcePrep depends on comes from the docs and the harness. The compaction part that matters to SourcePrep is Q17.

Known so far: the hook contracts and plugin layout are backed by changelog-sourced tests and validated against real Claude Code 2.1.283 (SUMMARY section 7). The docs confirm that exit code 2 blocks and that `updatedMCPToolOutput` applies to MCP tools only (docs fact sheet item 15). `onFailure`, `allow_large` and the max-turns counting were not in the docs read, and the 2.1.295 and 2.1.296 changelog text is not in OCC's repo and was not fetched. OCC's compactor is truncation, and its prompt cache and rate limiter are not wired in (ledger: occ-portability/X7, X13).

How to answer: read those two changelog entries; test anything SourcePrep would rely on in the harness.

Status: parked.

### Q48. Would the Messages API reject the message states OCC can produce?

Would the Anthropic Messages API reject: consecutive user messages after OCC's error or max-turns exits (`agent-loop.mjs:161-165, 108-111`); thinking blocks replayed without signatures (`accumulateFromCollected` has no `signature_delta` handling, `agent-loop.mjs:537-542`); and a `tool_result` whose `tool_use` was compacted away (`context-manager.mjs:124-171`)?

Why it matters: only as the source of the section 6 lesson "compaction that breaks message pairing". SourcePrep's own prompt trimming must cut on tool-call and tool-result boundaries whatever the answer.

Known so far: the verifier expects the orphaned `tool_result` to draw a 400, by reading rather than by test (ledger: occ-portability/X13, occ-portability/new-3).

How to answer: the Messages API documentation, or a few crafted API calls.

Status: parked.

### Q49-Q53. OCC curiosities

All parked: no plan item depends on them.

| ID | Question | What is known | How to answer |
|---|---|---|---|
| Q49 | What does `@metaharness/router` actually do? | `router.mjs:9-13` says k-NN over embeddings; the tests expect `Router` and `resolveRouterBackend` exports (`test.mjs:1920-1921`). It is an optional dependency (`v2/package.json:46-48`), not installed, and `createRouter` always returns backend `local` (ledger: occ-portability/X14). SourcePrep will not adopt the cascade (SUMMARY section 6, weak routing signals). | Install the package in a scratch directory and read it. |
| Q50 | Why are OCC's precedence directions inconsistent, and which matches upstream? | Skills: project overrides user (`skills/loader.mjs:30-47`). Agents: user overrides project (`agents/loader.mjs:25-36`). The docs give agent priority as managed, `--agents`, `.claude/agents/`, `~/.claude/agents/`, then plugin (docs fact sheet item 18), so project wins and OCC's agent order is reversed. Skill precedence for same-name skills was not recorded. | Skills docs page. |
| Q51 | Does OCC's seatbelt rule `(subpath "/tmp")` match macOS's real `/private/tmp`? | Not tested; the sandbox module is unused. | A seatbelt profile test on macOS. |
| Q52 | What do OCC's published release assets contain (`receipt.json`, `capability-proposals.json`, `discovery-summary.md`)? | Only the code that writes them was read; the receipt's gate list is hard-coded, not derived from results (ledger: occ-portability/new-5). | Download one release's assets into an isolated directory and read them. |
| Q53 | What is "ruOS", the executor and credential binding named in ADR-004:14 and `docs/release-authorization-20261011.json:20`? | Not explained anywhere in the repo. | Ask upstream or read the ruvnet organisation's docs. |

### Q54-Q64. Archive-era behaviour questions

These came from reading the decompiled Claude Code 0.2.9 bundle (`archive/open_claude_code/cli.mjs`, about February 2025). They describe a client more than a year old and nothing in the plan depends on them; the current-behaviour questions that do matter are asked above. All are parked. Answering them would mean reading the archive further, which the provenance policy keeps to behaviour only.

| ID | Question | What is known |
|---|---|---|
| Q54 | Was `ANTHROPIC_MODEL` ignored for API calls in 0.2.9? | It is read only at `cli.mjs:161837` (default-model check) and `:172453` (welcome display); the model sent to the API came from a Statsig config. |
| Q55 | How did users populate the project-config `context` object, which is spread into system context (`cli.mjs:182850`) but is not a settable key (`:162277`)? | Possibly by hand-editing `~/.claude.json`. It could have been an injection point for tools like SourcePrep. |
| Q56 | Did the unused `mcpContextUris` key (`cli.mjs:162243`) become a "pin MCP resources into context" feature later? | Current docs describe resources only as attached on @-mention (docs fact sheet item 8). If such a feature shipped, `prep://` resources (`server.py:3485-3536`) would fit it. |
| Q57 | Did the API reject `tool_result` blocks carrying passthrough MCP fields (such as `annotations`) or `resource` blocks, which 0.2.9 forwarded unchanged (`cli.mjs:186335-186345`)? | Not verifiable from the bundle. SourcePrep returns plain text. |
| Q58 | Did unsanitised MCP tool names (`cli.mjs:186293`) with dots, spaces or more than 64 characters break whole requests then? | Today server names are normalised to `[A-Za-z0-9_-]` and tool names over 128 characters are dropped (docs fact sheet items 9 and 13). SourcePrep's names are short. |
| Q59 | Was extended thinking off in 0.2.9? Thinking keyword budgets (`cli.mjs:193246-193284`) only raise `max_tokens`; no `budget_tokens` is sent. | It may have been injected elsewhere, for example by the SDK. |
| Q60 | Was there an approval path for `.mcprc` servers, given that nothing writes `approvedMcprcServers`? | Possibly a later onboarding screen absent from this bundle. Today project servers live in `.mcp.json` with a one-time approval (Q84). |
| Q61 | Does current Claude Code retry 529 `overloaded_error`? | 0.2.9 excludes it from retry (`cli.mjs:181916`); its default model is `claude-3-7-sonnet-20250219` (`cli.mjs:161817-161820`), so the bundle is old. SourcePrep's own helper (5.3) retries 5xx, which includes 529, whatever the client does. |
| Q62 | What are the real settings precedence (managed or policy, flag settings) and env names such as `CLAUDE_CODE_SUBAGENT_MODEL`, `CLAUDE_CODE_MAX_OUTPUT_TOKENS` and `ANTHROPIC_SMALL_FAST_MODEL`? | The bundle has no occurrence of `settings.local.json`, `policySettings` or these names; OCC's three-file chain and `ENV_SCHEMA` rest on its ADRs. The part SourcePrep needs, where an allow rule goes, is Q10. |
| Q63 | How do `/effort` and thinking map to API parameters? | OCC's `/effort` and `/think` are no-ops (`ui/commands.mjs:286-303`); the bundle has no `MAX_THINKING_TOKENS`. |
| Q64 | Are OCC's OAuth endpoints (`console.anthropic.com/oauth/*`, `auth.openai.com`) and its `codex-default` client id real? | Unverified; ADR-002:91 lists OAuth as a planned gap. |

## Legal and provenance

The working policy is in SUMMARY section 2 and [02_PROVENANCE.md](02_PROVENANCE.md): never touch `archive/`, copy nothing verbatim from `v2/src`, reimplement even the clean MIT scripts. These questions are what that policy leaves for counsel or for a decision.

### Q65. Must every adopted behaviour trace to a public source?

Under SourcePrep's Apache-2.0 plus DCO policy, is it enough to reimplement, in our own words and code, a behaviour first seen in OCC's `v2/src`? Or must every adopted behaviour be traceable to a public source such as Anthropic's docs, the public changelog, the MCP spec, or one of OCC's clean MIT scripts?

Why it matters: several plan items were inspired by OCC: the `prep doctor` plus diagnose-skill pattern (5.2c), the harness shape (5.5c), the two-marker compatibility watch (5.5d), and the receipt anti-pattern behind 5.5e. The 5.3.1 retry, 5.3.4 caching and 5.3.3 accounting rules are described as coming from the real client's documented behaviour. The DCO sign-off asks each contributor to certify the right to submit; ideas drawn from a decompilation-derived codebase are the grey zone.

Known so far: `v2/src/index.mjs:6` declares a basis in "ruDevolution decompilation of Claude Code v2.1.91", and that is the package entry point, so it covers all of `v2/src`. The README calls the code both reverse-engineered and "clean-room", which contradict each other, because the same project ran the decompiler (ledger: occ-portability/PROV, occ-portability/new-1). The scripts outside the extract and decompile paths are OCC-original MIT (ledger: occ-portability/X1-X3, X5 for `verifyIntegrity` and `fetchBytes` only, X17). X4's `check-claude-release.sh` exists to trigger decompilation and is zone (c2) in [02_PROVENANCE.md](02_PROVENANCE.md), as is the rest of `upstream-source.mjs`. The 5.5b contract suite already pins each client behaviour to a docs URL or changelog version, which is a traceability record for the client contract. Counsel has not been consulted.

How to answer: counsel's opinion. Meanwhile, as a working rule, record a public source for each adopted behaviour in [10_IMPLEMENTATION_PLAN.md](10_IMPLEMENTATION_PLAN.md) or in the commit that adds it.

Status: decision needed. The SUMMARY policy applies until then.

### Q66. What is OCC's own legal standing?

Does OCC's stated legal basis hold (DMCA 1201(f), EU Software Directive Article 6, UK CDPA section 50B, `README.md:417`)? What is the provenance of `archive/open_claude_code/src/**`, the licence of `archive/open_claude_code/yoga.wasm`, and the licence and release contents of the `rudevolution` submodule?

Why it matters: only if SourcePrep ever copies from OCC beyond its clean MIT scripts, or redistributes anything from it. Under the current policy it does neither. The review did read the archive bundle to understand old client behaviour; whether even that reading needs sign-off is part of this question.

Known so far: the archive's `LICENSE.md:3` says "All rights reserved". Git attributes `archive/open_claude_code/src/**` to rUv: 27 of its files were added in `cb5440d` and one in `94c3038` (both 2025-02-24), and `890e354` only renamed `claude_code/` to `open_claude_code/` (checked while checking). Meanwhile `src/package.json` names the package `@anthropic-ai/claude-code-core` 0.2.9 with an Anthropic author ([02_PROVENANCE.md](02_PROVENANCE.md)); whether any of that source came from de-bundling the 0.2.9 code is unknown. No licence for `yoga.wasm` is evidenced. `rudevolution/` is an empty directory, an uninitialised submodule pointing at `github.com/ruvnet/rudevolution` and pinned to gitlink `53af4c0` (`.gitmodules` and `git ls-tree HEAD rudevolution`; checked while writing), so `decompileSource`, `verifyWitnessChain` and the metrics code could not be read. Its licence, what a "witness chain" contains, and whether its GitHub releases redistribute decompiled Anthropic source (as `README.md:411` implies) are unconfirmed. The legal claims were not evaluated.

How to answer: counsel, if SourcePrep ever needs more than the policy allows. Do not fetch `rudevolution` releases to find out.

Status: parked while the policy holds.

### Q67. Should the public-mirror gate deny Anthropic markers?

SUMMARY section 2 suggests adding `claude-cli-internal` and `Anthropic PBC. All rights reserved` as denylist markers in `tools/build_public_mirror.py`, so an accidental paste from the archive fails CI. [02_PROVENANCE.md](02_PROVENANCE.md) ("Proposed guardrail") widens that to four labelled markers: the Anthropic all-rights-reserved notice, `claude-cli-internal`, `tengu_` identifiers and `rudevolution` (any case). It adds gap fixes: scan the head of files over 2 MiB, and deny `claude-code-*.tgz` by path. Task 7E.1 in [10_IMPLEMENTATION_PLAN.md](10_IMPLEMENTATION_PLAN.md) reads "Decide Q67, then add the four labelled content markers". Should SourcePrep add them?

Why it matters: it is the cheap guardrail behind the provenance policy.

Known so far (checked while writing): the only tracked file containing either of SUMMARY's two strings is `docs/Phase154_ClaudeCode-Client-Alignment/SUMMARY.md`; the untracked files of this doc set that contain them are `02_PROVENANCE.md`, `05_OCC_ARCHITECTURE_PLATFORM.md`, `10_IMPLEMENTATION_PLAN.md` and this one (list rechecked while checking). All sit under `docs/Phase*`, which the mirror builder's path denylist excludes (`tools/build_public_mirror.py:155`). In `collect()`, the directory walk prunes paths that are not allowlisted (comment at line 432), and for each file the path checks (`path_allowed` at 443, `path_denied` at 445) run before `content_hits` (459). A path-excluded file is therefore never content-scanned, so the new markers would not flag this doc set. The script itself skips its own content scan, so adding the marker strings to its regex list would not make it flag itself. Checked while checking: the content scan also skips any file over `CONTENT_SCAN_MAX_BYTES`, 2 MiB (`tools/build_public_mirror.py:354-355`, `:394`), and the file is still emitted, so a wholesale copy of the 7.6 MB `cli.mjs` would ship unscanned; the comments promise a "skipped-large" log entry that no code writes (02, "Gaps the markers do not close"). Whether the gate passes today is Q124.

How to answer: this is a decision now, not a lookup: add the four markers and the size-cap fix, plus a test that a file outside `docs/Phase*` containing one of them fails the gate.

Status: decision needed.

### Q125. Does the DCO sign-off rule apply to workshop commits, and should `CONTRIBUTING.md` carry DCO 1.1 verbatim?

Why it matters: under Q65's working rule the sign-off is the certification that covers OCC-inspired work, and task 7E.3 plans a sign-off check. `CONTRIBUTING.md:42` and `:79` say every commit must carry a `Signed-off-by` trailer, and lines 80-81 say a CI check will be wired before the public mirror push, while the maintainer's standing rule limits commit messages to a subject and a body. 10's git policy follows the maintainer's rule until this is decided, and README.md lists it as not yet decided.

Known so far (checked while checking): none of the last 30 commits on this branch has a `Signed-off-by` trailer (`git log -30`). `CONTRIBUTING.md`'s copy of the certificate is not DCO 1.1 as published: clause (b) doubles "of" across lines 65-66, clause (d), the public-record clause, is missing, and lines 74-76 add a paragraph of their own, while the text it quotes forbids changes to itself (`CONTRIBUTING.md:56-57`). 02 ("What a DCO sign-off certifies") records the drift.

How to answer: the maintainer decides whether the trailer applies before the mirror goes live, and from which commit. Replace the certificate with the verbatim DCO 1.1 text either way.

Status: decision needed.

### Q126. OCC's local index holds cloud-model summaries of zone (a) files: purge it, and has the archeology run happened?

Why it matters: 02 puts `archive/` in zone (a), with no open source licence. OCC's `.sourceprep/` holds LLM summaries of 37 archive files made with `deepseek-v4-flash:cloud`, so their text has already gone to Ollama's hosted service through the ordinary pipeline. The archeology plans name OCC as their example and exclude only the bundle, the tarball, vendored binaries and source maps, which would send `archive/open_claude_code/src`, `docs`, `LICENSE.md` and `package.json` to a cloud model again.

Known so far: 02, "The local SourcePrep index of OCC" and "The archeology dogfood plan" (trace manifest: 121 files, 37 under `archive/open_claude_code/`; augment provider `ollama`, model `deepseek-v4-flash:cloud`; no `archive` exclude). 02 already rules that any rebuild of OCC first excludes `archive/**` and `assets/**`; what to do with the summaries that exist is not decided. `.handoff/PLAN-ARCHEOLOGY-IMPLEMENTATION-2026-09-08.md:250-253` recorded, when last changed on 2026-09-10, that the OCC run had not happened; nobody checked since.

How to answer: decide whether to delete OCC's augment and knowledge data and rebuild with those excludes, and whether an archeology consent record must name the excluded zones; check OCC's archeology run history.

Status: decision needed.

### Q127. Which public source specifies `x-should-retry` and `retry-after-ms`?

Why it matters: task 6.2 builds one retry helper that honours both headers (09, 5.3.1). Under Q65's working rule each adopted behaviour needs a public source, and 10's provenance table says these two need one before the helper honours them; the idea was first seen in the 0.2.9 bundle.

Known so far (checked while checking): Anthropic's Apache-2.0-licensed Python SDK reads `retry-after-ms`, `retry-after` and `x-should-retry` in its base client's retry logic, and `x-should-retry` overrides the status-code rule in either direction (`anthropics/anthropic-sdk-python`, `src/anthropic/_base_client.py` on `main`, the `_should_retry` method and the retry-after parsing above it). That covers the Anthropic branch. OpenAI, Azure, Google and Ollama were not checked; Ollama Cloud reportedly sends no rate headers at all (Q43).

How to answer: each provider's API documentation or official SDK; cite the source per header in 6.2's commit.

Status: partly answered.

## Process

These are decisions and process gaps rather than facts to look up. Each one changes how a plan item is built.

### Q68. Which checks gate a commit to main, and why did C1 get through?

Which test suites and static checks run before code reaches main, and why did the swarm suites not stop `8d67ff94`?

Why it matters: #1 and 5.5a add ruff `F821` and mypy on touched modules. Knowing why existing tests did not catch C1 decides whether those gates go in pre-commit, in CI, or both, and whether someone has to watch CI.

Known so far: neither ruff `F821` nor mypy gates commits (ledger: llm/new-3). Checked while writing: no pre-commit configuration exists at the repository root, and no workflow runs ruff or mypy. `.github/workflows/security-audit.yml` runs on pushes and pull requests to main and weekly (lines 3-10), and its test step runs `python -m pytest tests/ -v --tb=short -q -k "not test_end_to_end"` (line 96), which includes `tests/test_swarm_orchestrator.py`. `8d67ff94` is on origin/main (ledger: llm/L1). The workflow did go red, and red carried no signal. Checked for 07 and again while checking: the run for `5864bc6e` (run 43738799208, 2026-11-15) stopped in the "Python test suite" job with "Interrupted: 268 errors during collection", 266 of them `No module named 'prep_engine'` and 2 a missing `playwright`, because the job installs the Python package without building the Rust extension, so the swarm tests never ran. 07 found that the workflow's twelve most recent runs, back to 2026-09-21, were eleven failures and one cancellation ([07_DEFECTS_CRITICAL_HIGH.md](07_DEFECTS_CRITICAL_HIGH.md), C1, "Why the existing tests did not catch it"). No workflow or hook runs ruff. C1 got through because nothing that could catch it ever ran green, and nobody watched a check that was always red.

How to answer: decide where the gates live (pre-commit, CI, or both) and who watches CI; fix the workflow's Rust build first (task 0.7).

Status: decision needed. The factual half is answered; where the gates live and who watches CI is the decision for tasks 0.7 and 0.8.

### Q69. Are the `release.yml` problems known, and where are they fixed?

The provenance reader reported problems in `.github/workflows/release.yml`, and SUMMARY section 9 says they need a look. They are confirmed (Q109). Are they already known, and should they be fixed under 5.5e or as a separate change?

Why it matters: 5.5e's release gating (build once, test the installed artifact, receipts from real outcomes, verify the published digest) assumes a working release workflow underneath.

Known so far: see Q109 for the verified facts. One effect is still unverified: whether the reference to an undefined `needs.get-version` fails the run or renders an empty compare link. 05 raised one more, not confirmed by running anything: the macOS job builds with `--target aarch64-apple-darwin` (`release.yml:27-28`) while its smoke step looks for the app under `src/prep/dashboard/src-tauri/target/release/bundle/macos` (`:157`). Cargo normally puts an explicitly targeted build under `target/aarch64-apple-darwin/release/`, so that step may fail on every run (rechecked while checking).

How to answer: ask the release owner; check the last release run's log.

Status: decision needed.

### Q70. Does the A2A or Paperclip REST path need the Serve gate?

Should surfaces other than MCP, such as A2A and the Paperclip REST path, honour the Serve-over-MCP toggle?

Why it matters: M12. With no `project_id`, or an unknown one, A2A falls back to the first registered project and never checks activity status, so it bypasses the gate (ledger: distribution/D7). The toggle is documented as "exposure only" for MCP (`services/project_helpers.py:262-268`), and the daemon's HTTP API is ungated anyway until #3.

Known so far: A2A is not a Claude Code path, and the verifier rates the bypass alone as low (ledger: distribution/D7, verifier notes).

How to answer: a product decision on what "Serve" means.

Status: decision needed.

### Q71. What makes a repo "external"?

5.2e introduces an external-repo mode: index outside the tree, write no rules files unless asked, put ignore entries in `.git/info/exclude`. What triggers it by default?

Why it matters: M26. Indexing a repo today edits its tracked `.gitignore`, writes the old "ALWAYS call prep" `AGENTS.md` block and a `.cursor/rules` file into third-party clones, and leaves 5.7 MB of `.sourceprep/` that is neither tracked nor ignored (ledger: completeness/N2, N3). In OCC, which has no `CLAUDE.md`, that stale block became Claude Code's entire project instructions.

Known so far: the ledger's sketch proposes defaulting to external mode when the user does not own the remote, or asking at registration (ledger: completeness/N3).

How to answer: decide between a registration-time question, a heuristic (remote owner against the user's configured identities), or both.

Status: decision needed.

### Q72. Split `prep_audit`, or only re-annotate it?

Should `prep_audit` become a read tool plus a separate write tool (verify runs, antibody status changes), or keep one tool with `readOnlyHint: false` and `idempotentHint: false`?

Why it matters: #8 and M6. Re-annotating makes every audit call look like a write, which may add a permission prompt (Q2). Splitting adds an eighth tool that the instructions must name and that ToolSearch must find (Q14).

Known so far: the ledger offers both options (ledger: mcp-output/O3, fix sketch).

How to answer: answer Q2 first; then decide.

Status: decision needed.

### Q73. `alwaysLoad` on `prep` only, or on `prep_search` too?

Should `_meta["anthropic/alwaysLoad"]` go on `prep` alone, or on `prep_search` as well?

Why it matters: #8 and 5.1c. Upfront tools cost context on every turn, and their descriptions are cut at 4,096 characters instead of 16,384 (ledger: client-contract/A5). Users can override the server's choice either way (ledger: client-contract/A2).

Known so far: SUMMARY section 3 says `prep` "and maybe `prep_search`"; the docs-derived implications list suggests both. Whether the key survives the Desktop path is Q26; startup cost is Q8.

How to answer: measure ToolSearch round trips in the harness with one and with both tools loaded upfront, then decide.

Status: decision needed.

### Q74. Keep the `/api/llm/proxy/*` endpoints?

Should the daemon keep its LLM proxy endpoints (`/api/llm/proxy/models`, `/proxy/test`, `/proxy/test-model`), which fetch a caller-supplied URL and echo part of the response?

Why it matters: C3 and #3. They are an unauthenticated SSRF primitive today (ledger: daemon-security/new-3, S1). Their Anthropic branches are also broken (M15; ledger: llm/L3). SUMMARY section 6 says that if they stay, the host must be resolved and checked with `ipaddress` and re-checked on every redirect hop.

Known so far: the dashboard's endpoint setup uses them for model listing and connection tests. 07 adds that the routes do call a guard, `is_safe_url` (`llm.py:162-198`), but the request's `provider` defaults to `ollama`, for which the guard rejects only two metadata hostnames, so private and loopback targets pass; `/api/llm/model-status` and `/llm/test` call no guard at all and were not examined further (07, C3, "The LLM proxy as an SSRF primitive").

How to answer: decide between hardening them (Host check and token from #3, resolved-address checks, redirect re-checks) and moving the probes into the provider client with a fixed set of provider hosts.

Status: decision needed.

### Q75. Wire budget accounting, or delete the budget UI?

Should SourcePrep wire real token accounting into the budget features, or remove the UI that claims budgets are enforced?

Why it matters: M17 and 5.3.3. `BudgetThrottle.record_usage` and `check_budget` have no callers, and token aggregation is always zero because the audit `llm_call` events carry no tokens; `security_health` and cost estimation read the same zero (ledger: llm/L5, llm/new-2).

Known so far: 5.3.3 describes the wiring (price four token classes from response `usage` at the call site, wire `record_usage` and `record_token_usage`) and names deletion as the alternative.

How to answer: a product decision.

Status: decision needed.

### Q76. Where do the harness and the compatibility watch run, and what do they pin?

Where should the real-client harness (#15, 5.5c) and the compatibility watch (5.5d) run: a scheduled CI workflow or a local job? Which Claude Code version should the harness pin first, and who triages the review issue the watch opens?

Why it matters: both need network access at setup (the npm install of the pinned client; the public changelog, npm and mcp-remote release checks for the watch). SUMMARY, 09 and 10 agree on the markers: a "seen" marker advances once the review issue exists, and a separate "validated" marker only after the harness fixtures are re-recorded for that version and the issue is closed, so a failed run leaves both and retries (SUMMARY 5.5d; 09, 5.5d design steps 4 and 5; 10, 7C.1). LLM triage, if any, stays advisory.

Known so far: OCC pins `@anthropic-ai/claude-code@2.1.283` with `--ignore-scripts` in CI (ledger: occ-portability/X1). The newest changelog entry read in the review was 2.1.326. OCC's own two-marker watcher strips whitespace from one marker and not the other, so it can fire every night (ledger: occ-portability/X4); a reimplementation should normalise both. The repository has no general Python test workflow apart from the pytest step in `security-audit.yml`, and that step does not get past collection (Q68); `license-audit.yml` and `phase139-embedder-smoke.yml` each run one or two named test files.

How to answer: decide alongside Q68, once the first harness test (Q19) exists.

Status: decision needed.

### Q128. What does deleting the last named scope mean?

Why it matters: task 0.12 and C2's fix. With `resolve_included_paths` (07, C2 fix design), a user who never set a global scope, creates a named scope and later deletes it ends with no key and no named scopes, which reads as "never set" and embeds the whole repository. If it should mean "cleared", the scope endpoints must record the first named scope as a touch (`included_paths: []` or a `scope_touched` marker).

Known so far: 07, C2 fix design step 2; 07's risks note that either choice changes behaviour for users of named scopes.

How to answer: a product decision, then a test for the chosen meaning beside 07's `resolve_included_paths` tests.

Status: decision needed.

### Q129. Are existing C2 victims rebuilt at start-up, or offered a rebuild?

Why it matters: task 0.13. A one-time start-up pass rebuilds, serially for the embedder's memory ceiling (Phase 139), every project whose manifest says `empty_scope` while `resolve_included_paths` returns `None`; a dashboard banner leaves the choice and the cost to the user. 10's rollout table already assumes the pass ("known victims are rebuilt at start-up").

Known so far: 07 counted 11 of 17 embedded-mode manifests on the review machine at `empty_scope`, 6 with no `included_paths` key and 5 with an explicit empty list; named scopes were not checked for the 6 (07, C2 live evidence). OCC is one of the 6 (Q30).

How to answer: decide; if the pass is chosen, check named scopes for the 6 first.

Status: decision needed.

### Q130. Was SourcePrep's own two-file scope set on purpose?

Why it matters: SourcePrep's registry config sets `included_paths` to two planning READMEs, so its CodeIndex holds 80 chunks from those files and every context-mode code search in the review returned them ([11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md), "SourcePrep code searches returned the same two planning docs"). The C2 fix does not touch it, because the key is present. If the scope is accidental, widening it fixes SourcePrep's own dogfood searches; if it is deliberate, `prep_search` should at least say how narrow the scope is (11, DF2).

Known so far (checked while checking, `registry.db` read-only): `included_paths` is `docs/Phase136_Dogfood-fixes/README.md` and `docs/Phase145_Pipeline-UI-Reliability/README.md`; the row was last updated 2026-10-19T04:48:29Z; the CodeIndex was built 2026-11-01. Who set it and why is not recorded (07, C2 live evidence; 11). Dogfood observation `b60d07cccd90` (2026-11-17) records this scope as the cause of the docs-over-code results and corrects `5a9d139d39b8`, which was anchored to `src/prep/core/index.py` and guessed at a camelCase tokenisation miss.

How to answer: ask the maintainer; look for a scope change in the audit or dashboard history around 2026-10-19.

Status: decision needed.

### Q131. Should this repository get a root `.mcp.json`?

Why it matters: task 4A.4 and H2's fix. A tracked root `.mcp.json` reaches every worktree, and a stdio server started from a worktree routes by its working directory. It also adds a second, stdio `prep` server next to the Desktop app's daemon-hosted one, the duplication Q25 suspects is already happening.

Known so far: 07, H2 fix design step 5 and risks. Checked while checking, raw docs: a desktop-app worktree session reads `.mcp.json` from the main checkout's root (`worktrees.md`, "What worktrees share with the main checkout"); an interactive session asks before connecting a repository's `.mcp.json` servers, while `claude -p` and the SDK connect them without asking (`permissions.md`, "What runs before you trust a folder").

How to answer: settle Q25 first, then decide.

Status: decision needed.

### Q132. Does M27 stay a separate ID, or fold into C3?

Why it matters: the ID lists of 07, 08 and 10. M27, proposed in 08, covers where saved keys travel: Gemini query-string keys in exception and log text, `str(e)` in proxy error bodies, custom auth headers following cross-host redirects, and every INFO-or-higher log line broadcast on `GET /events`, which the token middleware always exempts (`src/prep/server.py:239`, checked while checking). 07's C3 covers storage, file modes and the query-string key, not these paths. 10 schedules M27 with C3 in WP1.

Known so far: 08, "Verifier findings without a SUMMARY ID"; 08's writer left the numbering open; the `/events` path was not verifier-checked.

How to answer: decide. Folding in adds the three paths and the `/events` exemption to 07's C3 and drops M27 from 08, 10 and SUMMARY section 10; keeping it makes M27 a confirmed SUMMARY ID (section 10 lists it as proposed).

Status: decision needed.

### Q133. Is direct mode supported for Claude Code?

Why it matters: `prep mcp --mode direct` (`src/prep/mcp_direct.py`) shares `TOOLS` but has drifted behind server mode and gets none of WP3's fixes (10, WP3 risks); CLAUDE.md ("MCP Server Modes") records that its no-argument `prep` call is broken. A user who picks it gets old behaviour silently.

Known so far: as above; 10 lists it among the decisions the defect records raise.

How to answer: decide between marking it unsupported for Claude Code, with a start-up warning, and porting WP3's fixes.

Status: decision needed.

### Q134. Where does the Claude Code plugin live?

Why it matters: task 4E.4 leaves the location open, a repository-root `.claude-plugin/` or `packages/claude-plugin/`. It decides the marketplace source path, whether the public mirror's allowlist changes, and whether this repository's own sessions see the plugin from the root.

Known so far: a marketplace entry can point at a relative path, `git-subdir` and other sources (03, CC-44), and the plugin needs `.claude-plugin/plugin.json` at its own root (CC-41); OCC's `.claude-plugin/*.json` files are clean MIT (Q111).

How to answer: decide with `tools/build_public_mirror.py`'s allowlist in view.

Status: decision needed.

### Q135. What happens to stored concurrency values of 1?

Why it matters: task 6.13 replaces `_get_llm_concurrency`'s guess, which ignores a stored 1 as "almost always the legacy default" (`llm_client.py:214-236`), with a tri-state resolver. Existing installs hold 1s that mix old defaults and deliberate choices, and the resolver changes what they mean.

Known so far: unset and an explicit 1 cannot be told apart today, the same family of bug as C2 (09, 5.6.14).

How to answer: decide between migrating every stored 1 to unset (one-time, logged), keeping 1 as explicit, or asking in the dashboard.

Status: decision needed.

### Q136. Should a read tool auto-register a project?

Why it matters: task 3F.6 and M6. Any tool's project resolution can `POST /projects` when a root, `working_dir` or cwd holds an unregistered `.sourceprep/` folder (`server.py:880-890`), so the instructions' "read-only" is not exact; registration also meets the Serve gate (Q70).

Known so far: 08 (M6) and 09 (5.1c) call it a narrow edge case and offer two fixes: make it opt-in, or report it in the response.

How to answer: a product decision.

Status: decision needed.

### Q137. Should SourcePrep's own dogfood and concurrency text reach client repositories?

Why it matters: L25 and task 4C.6. Every project's generated `SOURCEPREP.md` carries a section asking agents to file `dogfood:` observations, a cloud-concurrency section and a rule that the word "prep" anywhere is a call signal, and the seeded constraint concept "Cloud LLM concurrency ceiling lock" is upserted into every project with anchors that exist only in SourcePrep (08, L25). The cross-project dogfood sweep in CLAUDE.md relies on the first.

Known so far: 08 proposes a developer flag rather than removal and frames the question as who gets it by default; 08's L19 notes the seeded concept is wrong for Ollama Cloud.

How to answer: a product decision on the default, then 08's tests.

Status: decision needed.

### Q138. Which port does the dashboard dev server use?

Why it matters: task 1.3's exact Origin list takes the development origin from `PREP_DEV_ORIGINS`, and the L8 test needs a listed development origin (10, "Open questions that block tasks", schedules the choice for milestone 1). A wrong port breaks the dashboard in development, and a wrong port in CLAUDE.md sends agents and the Playwright MCP to a dead address (L22).

Known so far (checked while checking): CLAUDE.md gives 5174 in its port table (line 136) and at lines 71, 78 and 266, while `scripts/dev.sh:49` sets `DASHBOARD_PORT=5274` and `src/prep/dashboard/vite.config.ts:21` sets `port: 5274`.

How to answer: the maintainer picks one; then fix CLAUDE.md (part of L22) or `dev.sh` and `vite.config.ts`, and use the same value in the L8 test.

Status: decision needed.

## Answered during the review

Each entry gives the question, the answer, and where the evidence is. Several of these overturn first-wave claims; the ledger's version is the one given.

### Q77. Does Claude Code answer `roots/list`?

Yes. Claude Code answers `roots/list` with the session's launch directory plus each additional working directory (`--add-dir`, `/add-dir`, `additionalDirectories`), sends `notifications/roots/list_changed` when that set changes, and serves `roots/list` in every session type. The verifier read this from a fetched summary rather than raw text, and the first docs reader had not found it (docs fact sheet item 11, marked unverified); the ledger verdict stands, and the docs check behind 03 confirmed it against the page (03, CC-10). SourcePrep never asks for roots (M2). Capture the capability declaration in the harness (Q19); whether the Desktop bridge relays the request is Q24. Source: ledger: client-contract/A12; ledger: mcp-protocol/P7.

### Q78. Is there an output cap SourcePrep could hit?

A successful text result over 50,000 characters is saved to a file, whatever its token count. `MAX_MCP_OUTPUT_TOKENS` (default 25,000) does not change that threshold, and the 10,000-token warning is fixed. `_meta["anthropic/maxResultSizeChars"]` raises a tool's threshold up to 500,000 characters; image results stay under the token limit. SourcePrep's first `prep` call for `claude`-named clients targets 75,000 characters, with a theoretical final ceiling near 85K (about 95K with `working_dir`) because nothing caps the text after the handler adds sections. In practice the largest `prep` result in 459 audited calls was 12,654 characters (37 calls from Claude-named clients, median 3,690), the largest `prep_search` result 7,522, and none exceeded 40,000. Source: ledger: client-contract/A3, client-contract/A4, mcp-output/O1.

### Q79. What tool-call timeout applies today?

A call that sends neither a response nor a progress notification is aborted after 300 s on HTTP, SSE, WebSocket and claude.ai connector servers and after 1,800 s on stdio (`CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT`, in milliseconds, 0 disables it). Progress resets the timer. A call still running after 2 minutes moves to the background; the verifier's summary and the first docs reader (docs fact sheet item 23) both name the variable `CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS`, and the raw `env-vars.md` read while checking confirms it (default 120,000 ms, 0 turns automatic backgrounding off, v2.1.212 or later). The first docs reader also recorded an overall `MCP_TOOL_TIMEOUT` of about 28 hours when unset and a per-server `timeout` field in `.mcp.json` (docs fact sheet item 2). The 60 s SDK default in 0.2.9 no longer describes the client, and OCC's `CLAUDE_CODE_MCP_TIMEOUT=30000` (`v2/src/config/env.mjs:184`) is OCC's own value, never applied to its requests (ledger: occ-portability/X12). Source: ledger: client-contract/A14, client-contract/A15.

### Q80. Does Claude Code run read-only tools in parallel?

Yes. `readOnlyHint` tools run in parallel with other read-only calls. This is also one of the three reasons the `[tip: call prep]` footer races (Q105). OCC runs tool calls strictly one after another (`v2/src/core/agent-loop.mjs:198`), so it is no guide here. Source: ledger: client-contract/A10; raw `mcp.md`, "Mark tools that are safe to call twice", read while checking (Q3).

### Q81. Can a server force-load a tool, or opt out of deferral?

Yes, both ways. Tool search is on by default and defers MCP tools. `_meta["anthropic/alwaysLoad"]: true` on a `tools/list` entry loads that tool upfront. The user can set `alwaysLoad: false` in the server config to keep all of its tools deferred (2.1.287+), and a server-level `alwaysLoad: true` exists for every server type, with startup waiting up to the 5 s connect timeout for those tools. `ENABLE_TOOL_SEARCH` switches between all-deferred, threshold and off modes (docs fact sheet item 3). Neither repository had any reference to such a key before the review. Source: ledger: client-contract/A1, client-contract/A2.

### Q82. What are the text limits, and do SourcePrep's instructions fit?

Server instructions and the description of an upfront tool are cut at 4,096 characters, and a deferred tool's description at 16,384; `CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH` overrides both, and tool search matches only within the shorter limit. Before 2.1.296 the shorter limit was 2,048 (docs fact sheet item 5). SourcePrep's instructions are 269 characters (compact) and 568 (verbose), far under the limit. Source: ledger: client-contract/A5, mcp-output/O2.

### Q83. Does SourcePrep set any `anthropic/` `_meta` keys?

No. The core tools carry no `_meta`, and no `anthropic/` key exists anywhere in `src/prep`. Every SourcePrep tool is therefore deferred in Claude Code, and the third-party report about the Desktop path dropping `maxResultSizeChars` (Q26) does not affect today's behaviour. Source: ledger: mcp-output/O1, mcp-output/O2.

### Q84. Which file does Claude Code read for project-scoped servers?

A root `.mcp.json` with `mcpServers`, shared through source control. User scope and local scope both live in `~/.claude.json`, written by `claude mcp add` (`--scope user` for all projects; the default local scope for one project). Precedence is local, then project, then user, then plugin-provided, then claude.ai connectors, and entries are not merged across scopes (docs fact sheet item 1). SourcePrep's generator, UI and onboarding doc target `.claude/mcp.json` with `servers` and suggest `~/.claude/settings.json` for global use; both are wrong (H2, #5). Claude Code 0.2.9's `.mcprc` is obsolete. Source: ledger: distribution/D1, distribution/new-2.

### Q85. Does Claude Code read `AGENTS.md`, `CLAUDE.local.md` and `@` imports?

Claude Code 2.1.277+ reads `AGENTS.md` directly only when there is no `CLAUDE.md`, `CLAUDE.local.md` or `.claude/CLAUDE.md` in the working directory or any directory above it; `~/.claude/CLAUDE.md` and rules files do not count. A `CLAUDE.md` that imports `@AGENTS.md` includes it. Imports resolve relative to the importing file, up to four hops, and a "Project instructions" setting can read both files (docs fact sheet item 20). Consequences: in a repo with a `CLAUDE.md`, SourcePrep's generated `AGENTS.md` is invisible unless imported; in OCC, which has no `CLAUDE.md`, SourcePrep's stale vendor block became the whole project instructions. Source: ledger: client-contract/A22, completeness/N3.

### Q86. Which hook events accept `additionalContext`, and can `PostCompact` inject context?

`hookSpecificOutput.additionalContext` works on `SessionStart`, `SubagentStart`, `UserPromptSubmit`, `UserPromptExpansion`, `PreToolUse`, `PostToolUse`, `PostToolUseFailure`, `PostToolBatch`, `Stop`, `SubagentStop` and `PostModelSwitch`, and must be nested inside `hookSpecificOutput`; a top-level field is ignored. Each output string is capped at 10,000 characters; longer output is saved to a file and replaced by its path and a 2,000-character preview, and Claude is not asked to read the file. `PostCompact` is a real event, but its decision control is "None" and no `additionalContext` is documented for it, so the first-wave claim that it injects context was refuted. This also confirms the assertion in `docs/Phase151_Halbert-Feedback/HOOK_EXPERIMENT.md:57` about `PreToolUse`. Source: ledger: client-contract/A7, client-contract/A8, client-contract/A9.

### Q87. Does `SessionStart` fire, and is its output injected?

Yes. It fires with the sources `startup`, `resume`, `clear`, `compact` and `fork`, and both plain stdout and `additionalContext` are added to context (docs fact sheet item 15; the raw `hooks.md` matcher table lists all five). `fork` is a new session forked from an existing one: `--fork-session` with `--resume` or `--continue`, the `/fork` background copy, `/branch`, or a conversation moved to the background (raw `hooks.md`, "SessionStart"). This is the hook 5.2a uses to re-inject prep context after compaction and in worktrees. Its standing matcher covers all five sources, `startup|resume|clear|compact|fork` (`hooks.md` "Matcher patterns"; omitting the matcher is equivalent). It includes `clear` and `fork` because after `/clear` and in a forked session the model also lacks SourcePrep's context, as it does after compaction. A shorter matcher such as `startup|resume|compact` is an exact list (Q89) and would not fire after `/clear` or on a forked session. The hook does fire on automatic compaction (Q17). Only `command` and `mcp_tool` handlers run on it, and `mcp_tool` ones are skipped at launch (Q139). Source: ledger: client-contract/A7, completeness/N6; raw docs.

### Q88. Which hook handler types exist?

`command`, `http`, `mcp_tool`, `prompt` and `agent`, with default timeouts of 600 s for the first three, 30 s for `prompt` and 60 s for `agent` (docs fact sheet item 15). `mcp_tool` calls a configured MCP tool directly. So prompt-type and agent-type hooks do exist upstream, although OCC does not support them (its ADR-006:21). The events confirmed include `SessionStart`, `UserPromptSubmit`, `PreCompact`, `PostCompact`, `CwdChanged` and `FileChanged`; the first docs reader counted 33 events, a count the verifier did not check (ledger: client-contract/A23). Source: ledger: client-contract/A6, client-contract/A23.

### Q89. Are hook matchers anchored?

Only on the regular-expression path. A matcher made only of letters, digits, `_`, `-`, spaces, `,` and `|` is an exact tool name or a list of exact names separated by `|` or `,`, so `Edit|Write` matches exactly `Edit` and `Write`, not `TodoWrite`, `MultiEdit` or `NotebookEdit`. A matcher with any other character is a JavaScript regular expression tested unanchored, so `Edit.*` matches `NotebookEdit` and `^Edit$` is needed for a whole-name match. All tools of one MCP server need `mcp__<server>__.*`: the `.*` is required, because `mcp__<server>` alone is an exact name that matches no tool. A plugin's server takes the scoped prefix (Q9). `FileChanged` and `StopFailure` use a narrower exact set (letters, digits, `_` and `|`). The current tools reference lists `Edit`, `NotebookEdit` and `Write`; `MultiEdit` is absent from the current tools list, and `TodoWrite` is off by default in favour of the task tools. So `Edit|Write|NotebookEdit` covers today's edit tools, and 5.2a's `^(Edit|MultiEdit|Write|NotebookEdit)$` matches the same tools; keeping `MultiEdit` in it is harmless and only matters on an older build that still has it. SUMMARY's first draft of 5.2a gave a reason for anchoring that does not hold for Claude Code (that `Edit|Write` also fires on `TodoWrite`); SUMMARY has been corrected. The first-wave fact sheet's "unanchored regex" reading describes OCC's engine, which tests every matcher with `new RegExp(entry.matcher).test(toolName)` (`v2/src/hooks/engine.mjs:56`; ledger: occ-portability/X8), not Claude Code. The `,` separator dates from 2.1.191 per the fact sheet only. Source: raw docs, `hooks.md` "Matcher patterns" and "Match MCP tools", and `tools-reference.md`, read while checking; [03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md), CC-38.

### Q90. What do `permissionDecision` and `updatedInput` do in `PreToolUse`?

`permissionDecision` takes `allow`, `deny`, `ask` or `defer`, with precedence deny, then defer, then ask, then allow; exit code 2 blocks even when the hook returned `allow`. `updatedInput` replaces the whole input object, and permission rules are evaluated against the replacement. On `PostToolUse`, `updatedMCPToolOutput` replaces output for MCP tools only, and `updatedToolOutput`, which also covers built-in tools, is preferred. Whether `updatedInput` applies to MCP tool calls is still open (Q11). Source: docs fact sheet item 15 (first-wave reading, not re-verified in the ledger).

### Q91. Can a Claude Code plugin bundle an MCP server and hooks?

Yes. In `.claude-plugin/plugin.json` only `name` is required, and a plugin can bundle `mcpServers`, `skills/`, `agents/`, `hooks/hooks.json` and commands, using `${CLAUDE_PLUGIN_ROOT}`. `userConfig` values are referenced as `${user_config.KEY}` only in MCP server config, LSP config, exec-form hook arguments, and skill or agent content (non-sensitive values only); they are not substituted in shell-form hook commands, monitor commands or `headersHelper`. Values marked `sensitive` go to a secure store, and `userConfig` values are exported to hooks as `CLAUDE_PLUGIN_OPTION_<KEY>` environment variables (docs fact sheet item 16). `mcpServers` also accepts `.mcpb` and `.dxt` bundles. Source: ledger: client-contract/A19.

### Q92. Which skill layout and tool field does Claude Code use?

Skills load only from directories: `.claude/skills/<name>/SKILL.md` (project), `~/.claude/skills/<name>/SKILL.md` (personal) and `<plugin>/skills/<name>/SKILL.md` (plugin, invoked as `/plugin-name:skill-name`). The tool field is `allowed-tools`; unrecognised fields such as `tools:` are ignored silently (docs fact sheet item 17). Whether the flat file is ignored in practice is Q13. Source: ledger: client-contract/A21, completeness/N4.

### Q93. What does agent frontmatter look like, and do subagents get MCP tools?

Subagent frontmatter includes `name`, `description`, `tools`, `disallowedTools`, `model` (`sonnet`, `opus`, `haiku`, `fable`, a full id, or `inherit`), `permissionMode`, `maxTurns`, `skills`, `mcpServers`, `hooks`, `memory`, `background`, `effort`, `isolation`, `autoCompactWindow` and others. `tools` accepts `mcp__<server>__*`, `mcp__<server>` and `mcp__*`. Subagents inherit MCP tools from the main conversation by default. Location priority is managed, `--agents`, `.claude/agents/`, `~/.claude/agents/`, then plugin `agents/`. Plugin subagents ignore `mcpServers`, `hooks` and `permissionMode`, so the `prep-explorer` agent in 5.2a inherits the prep tools rather than defining its own server. The exact syntax of `tools` (string or list) was not recorded. Source: docs fact sheet item 18 (not re-verified in the ledger). This also settles the 0.2.9-era question of MCP tools in subagents (Q99).

### Q94. How do MCP prompts appear in Claude Code?

As `/servername:promptname (MCP)` in the slash menu, runnable as `/mcp__servername__promptname`. Arguments are space-separated single tokens. Server names are normalised (characters outside `A-Za-z0-9_-` become `_`), and a server named `anthropic-skills` has its prompts hidden. SourcePrep's generated text advertises `/mcp__prep__prep-onboard` (`rules_generator.py:691, 824`), which is one of the two prompts M8 shows the TypeScript SDK rejects. Source: docs fact sheet item 9; SUMMARY section 3.

### Q95. Does Claude Code react to `list_changed`?

Partly. In interactive terminal sessions it refetches tools, prompts and resources without reconnecting; in `-p` mode and the Agent SDK it refreshes only the tool list. A failed refresh keeps the previous set. SourcePrep advertises `listChanged: true` and never sends the notification (L2). Whether Claude Code reacts to `resources/updated` is not documented. Source: ledger: client-contract/A17.

### Q96. Does Claude Code support elicitation?

Yes. It declares `elicitation: {form: {}, url: {}}` on current connections (bare `{}` on older claude.ai connectors) and shows the request as a dialog only in interactive sessions; in non-interactive sessions requests that need input are cancelled (cancellation in `-p` fixed in 2.1.325, docs fact sheet item 12). The `Elicitation` and `ElicitationResult` hooks fire around it. Source: ledger: client-contract/A24, client-contract/A12.

### Q97. Which `clientInfo.name` values actually connect?

The Claude Code CLI sends exactly `claude-code`: 125 tool-call rows, first 2026-09-06, last 2026-09-21, with no version in the audit row. The Desktop path sends `local-agent-mode-prep (via mcp-remote <ver>)` with version `1.0.0`: 685 of 1,026 named rows through 2026-11-17, and every call in the review window (Q25). A second Desktop identity, `claude-ai (via mcp-remote 0.16.x)` with version `0.1.0`, comes through the same Desktop `prep` entry (the Desktop app's `mcp-server-prep.log` shows it beside `local-agent-mode-prep`), declares no roots and has made no tool calls; it is a Desktop surface, not a claude.ai web connector (Q25). Other names are listed in Q46. The docs do not state the name. Claude Code 0.2.9 sent `claude`, and OCC sends `open-claude-code`; a substring match on `claude` covers the CLI, the `claude-ai` identity and OCC, but not the Desktop bridge name (M1). The audit row stores no client version (`server.py:4408`) and the daemon logs start on 2026-11-14, but the stdio proxy's own log (`.sourceprep/logs/mcp-stdio.log` and its three rotated files in the main checkout) records the version at each connection: `claude-code` 2.1.221 to 2.1.325 (611 connections, 2026-08-20 to 2026-11-17), `rmcp` 3.0.0 to 3.2.0 (24) and `codex-mcp-client` 0.150.0-alpha.8 (33) ([03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md), CC-62). The Desktop identities carry the bridge version in their names. `local-agent-mode-prep` is the Desktop Code tab, corroborated by the review's own Code-tab calls (Q25; 03, CC-61); which Desktop surface `claude-ai` is was not established (03, CC-63). Source: ledger: client-contract/B1, client-contract/B2, client-contract/B3, client-contract/B4, client-contract/A18, client-contract/new-3.

### Q98. Did any client send roots in `initialize` params?

There is no evidence that any did. The audit does not store `initialize` params, and the roots log line is at DEBUG level, so it is absent from the retained INFO logs. The stdio proxy's log, which runs at DEBUG and would record it, has no roots line across 668 connections (03, CC-63). Checked while checking: the Desktop's `local-agent-mode-prep` declares `capabilities.roots` with `listChanged: true` and puts no roots in its `initialize` params (Q24), which fits the MCP roots flow, in which the server asks with `roots/list`. The ledger cites that log line at `server.py:3398-3405`; at this commit the `logger.debug` call is at `server.py:3430`, at the end of the roots block that starts at 3396. Source: ledger: client-contract/B5.

### Q99. Which 0.2.9 behaviours still describe Claude Code?

Most do not. MCP tools excluded from subagents: no, subagents inherit them (Q93). `readOnlyHint` ignored: no, it enables parallel calls (Q80). No `list_changed`: no, it is honoured (Q95). A 60 s SDK timeout: replaced by idle windows (Q79). No output cap: replaced by the 50,000-character file threshold (Q78). Manual-only compaction: automatic compaction exists (Q17). Prompts as `/mcp__server__prompt` with space-split arguments: still true (Q94). `isError` content discarded: no, the text reaches the model (Q1, raw docs). Source: ledger entries cited in each linked answer.

### Q100. Which SourcePrep tool set is served?

`TOOLS = list(_CORE_TOOLS)` (`mcp_tools.py:549`), plus a dev alias only when `PREP_DEV_MODE` is set. `_CORE_TOOLS` starts at `mcp_tools.py:25` and holds seven tools: `prep` (:27), `prep_search` (:96), `prep_impact` (:181), `prep_audit` (:229), `prep_observe` (:313), `prep_concepts` (:386) and `prep_projects` (:501), with descriptions of 320 to 553 characters. `LEGACY_TOOLS` (`mcp_tools.py:598`), which holds the longer descriptions such as the 573-character `prep` text the first-wave reader found, is referenced nowhere else in `src/prep` or `tests`. Both server modes import `TOOLS` (`mcp/server.py:88`, `mcp_direct.py:19`). Source: checked while writing.

### Q101. Are SourcePrep's rules-file writes atomic?

Yes. `rules_generator._write` (`core/rules_generator.py:25-41`) skips byte-identical content and otherwise calls `atomic_write_text`, which writes a sibling temporary file, fsyncs it and `os.replace`s it over the target (`core/atomic_io.py:21-36`). OCC's session, checkpoint and scheduler writes are plain `writeFileSync`, but that is OCC's problem. Source: checked while writing.

### Q102. Does SourcePrep's Python trace layer also drop `.mjs` and `.cjs`?

Yes. The Python fallback has the same gap as the Rust walker: `trace/utils.py:39-40` uses `TYPESCRIPT_EXTENSIONS = {.ts, .tsx, .js, .jsx}` from `trace/models.py:16`. Of 24 extension tables, two cover `.mjs`/`.cjs` and none covers `.mts`/`.cts` (M19, #13). Source: ledger: indexing/I1.

### Q103. What are the current default excludes and staleness handling?

The release-provenance reader worked from an August manifest; the verifiers read current code. `**/.*` is a default exclude in every Python path and is re-added on each policy load, so every dot-file and dot-directory is excluded, including `.github` (M22). MCP responses carry no freshness signal; only the `prep://{id}/health` resource does, the `/context` atlas metadata hard-codes `stale: False`, and atlas staleness ignores generator and parser versions (M23, #14). Source: ledger: indexing/I5, indexing/I6, indexing/new-2.

### Q104. Are saved LLM API keys encrypted anywhere?

No. They are stored in plaintext twice, in the SQLite settings store and in `ui_config.json`, both mode 0644 in a 0755 directory; a grep for keyring or encryption finds nothing (C3, #3). Source: ledger: daemon-security/S3, daemon-security/new-2.

### Q105. Why does the `[tip: call prep]` footer appear after `prep` was called?

Three reasons. The `_prep_called` flag (`server.py:127`) is set only when `prep` returns successfully (`server.py:4537`), so a `prep_search`, `prep_impact` or `prep_audit` issued in parallel in the same turn checks it before it is set. Each `GET /mcp/sse` (and each standalone HTTP connection) creates a new `MCPServer`, so every mcp-remote reconnect resets the flag and re-arms the first-call budget boost. And a `prep` call that raised never sets it. `project_id` plays no part. Source: ledger: mcp-output/O5.

### Q106. Does `GET /projects/{id}/files` return the shape `completion/complete` expects?

No. The completion handler reads `data.get("files", [])` and expects a list of strings (`server.py:4290-4294`), but the endpoint returns `{"path": …, "tree": [...]}` (`api/routers/projects/files.py:300`), and `_api_get` only unwraps the envelope (`server.py:553-563`). File-path completion for the `prep-review` prompt therefore always returns nothing. SUMMARY section 4.4 now lists it, in the completions bullet that 08 numbers L3. [08_DEFECTS_MEDIUM_LOW.md](08_DEFECTS_MEDIUM_LOW.md) records it as the third fault under L3, and 10 fixes it in task 3E.5. Whether Claude Code calls completions at all is Q114. Source: checked while writing.

### Q107. Was `CloudRateLimitError`'s raise and catch path removed on purpose?

No evidence of a deliberate removal. In the history of this branch, the only commit that changes the number of `CloudRateLimitError` occurrences under `src` or `tests` is `cf35c65e1` (2026-03-09). Its subject is a feature list, but it also adds two recovery notes: `docs/REPAIR/LOST_WORK.md:22` lists "`CloudRateLimitError` and HTTP 429 detection" among lost work, and `docs/REPAIR/COMPREHENSIVE_LOST_WORK_AND_MEMORIES.md` marks only the exception class as restored. Across all refs, `git log --all -S` also finds `117f463b3`, a twin of `cf35c65e1` with the same timestamp and patch on another branch, and `900463f28` (2026-09-14), a refactor on `feat/prep-core-extraction` that is not on main. No commit on any ref has ever contained the strings `raise CloudRateLimitError` or `except CloudRateLimitError`. The detection and the orchestrator's catch were lost before that history and never came back; the class docstring still claims the orchestrator catches it (ledger: llm/L2). M14 and 5.3 restore the path. Source: checked while writing (`git log -S`).

### Q108. How old is the archived Claude Code bundle?

The archive's `package.json` declares `@anthropic-ai/claude-code` version `0.2.9`, which matches the `VERSION` string near `cli.mjs:161889`, so that string is Claude Code's own version and not a dependency's. Its default model is `claude-3-7-sonnet-20250219` (`cli.mjs:161817-161820`), which dates it to about February 2025. OCC's `v2/src` claims a basis of 2.1.91 (`v2/src/index.mjs:6`). Source: checked while writing (`archive/open_claude_code/package.json:2-3`).

### Q109. Are the reported `release.yml` problems real?

Yes. `.github/workflows/release.yml` is 195 lines, runs on `app-v*` tags and manual dispatch (lines 3-7), and has a single job, `build-and-release` (line 19), with no `needs:`. The release notes reference `needs.get-version.outputs.previous_tag` (line 132), from a job that does not exist, and link a `CHANGELOG.md` (line 134) that is absent from the repository root. `concurrency` sets `cancel-in-progress: true` (lines 9-12), so a second run for the same tag cancels a release already in progress. The macOS smoke test fails only when the app bundle is missing; a missing sidecar prints a warning (lines 152-175). The Windows smoke test never fails: a missing installer prints a warning (lines 177-195), and its MSI path contains a doubled `target/release/release/bundle` (line 183). Whether these are known, and where to fix them, is Q69. Source: checked while writing.

### Q110. Does OCC really have 1,008 unit tests?

No. The figure counts executed assertions. `v2/test/test.mjs` contains no `test()` or `it()` calls: it is one script with 617 static assertion sites under 59 `section()` calls (the ledger's 60 also counts the helper's definition at line 65; [02_PROVENANCE.md](02_PROVENANCE.md)), and loops multiply them to roughly 1,030 executions, about 208 of which only check that an env-schema entry has a description and a type. `scripts/test/*.mjs` holds 78 `node:test` cases. Nothing was run, so the exact 1,008 is unverified. Source: ledger: occ-portability/TESTS.

### Q111. What may SourcePrep take from OCC?

Nothing verbatim from `v2/src`, whose entry point declares a decompilation basis that covers the whole package, and nothing at all from `archive/`. OCC's tooling with no Anthropic content is OCC-original MIT: `plugin-e2e.mjs`, `package-e2e.mjs`, `registry-install.mjs`, `publish-verified.mjs` and `release-receipt.mjs` (reimplement only, with gates taken from real outcomes), `verifyIntegrity` and `fetchBytes` in `upstream-source.mjs`, the `.claude-plugin/*.json` files, and the `skills/` instruction files. They are short, so SourcePrep reimplements them rather than tracking attribution. The authoritative list is zone (c1) in [02_PROVENANCE.md](02_PROVENANCE.md); the decompile-trigger scripts, such as `check-claude-release.sh`, are zone (c2). Source: ledger: occ-portability/PROV, occ-portability/new-1, occ-portability/X1-X3, occ-portability/X5, occ-portability/X17.

### Q112. Does a never-set scope really wipe the semantic index?

Yes. `post_flight.py:208` turns a scope that was never set into `[]`, `index.py:412-433` treats `[]` as "embed nothing", and `index.py:716-760` writes an empty index over the previous one, after every deep-enrichment group. No project-creation path writes `included_paths`. The manual build path already handles the case (`projects/build.py:34-58`). That is C2 and #2; whether the two observed empty indexes came from it is Q30. Source: ledger: indexing/I2.

### Q113. Is the user-picked Ollama Cloud tier a bug?

No. `concurrency_limits.json` sets `auto_detect: false` for Ollama Cloud because the service sends no rate signal to discover from (ollama/ollama#15663), so the scheduler uses the tier the user picks from a data-file list. That is a documented design choice (Phase A 8, Phase 136 Part 14), in tension with the guidance that plan tiers are illustrative, but not an accident. SUMMARY's Low list says to record it as a concept rather than "fix" it (L19). The separate hard-coded pool of 5 in `concept_validate_swarm` is a real limit (L18). Source: ledger: llm/L8.

### Q139. What can hooks do at session launch, and what do they see of a tool call?

At launch, `SessionStart` accepts only `command` and `mcp_tool` handlers, and its `mcp_tool` hooks are skipped at launch, including with `--continue` and `--resume`, because MCP servers are not yet available to hooks; they do run when `SessionStart` fires again after `/clear` or compaction. `Setup` runs only `command` hooks. On blocking events such as `PreToolUse`, an `mcp_tool` hook waits for a still-connecting server for at most `MCP_TIMEOUT`, within its own timeout. An `mcp_tool` hook's `input` strings take `${path}` substitution from the hook's JSON input, for example `${tool_input.file_path}`. `PostToolUse` input carries `tool_input` and `tool_response`, plus an `mcp_server` object for MCP tools. `http` hooks interpolate environment variables into header values, but only those listed in the hook's `allowedEnvVars`. For a plugin's MCP server, `${user_config.KEY}` goes in the server's `headers` field, not in `headersHelper`, which cannot reference it; whether `sensitive` values may be used there was not read. Consequences for 5.2a: launch-time re-injection must be a `command` hook (as 4E.4 plans), and an `http` pre-edit hook can send the daemon token from an allow-listed variable. Whether `updatedInput` applies to MCP tool calls is still Q11. These answer three questions 09's 5.2a first recorded (10, task 4E.1). Source: raw docs, `hooks.md` ("HTTP hook fields", "MCP tool hook fields", the `SessionStart`, `Setup` and `PostToolUse` sections) and `mcp.md` (`headersHelper` and plugin `user_config`), read while checking this register.

