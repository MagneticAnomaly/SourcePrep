# OCC platform layers

Phase 154 · explanation · 2026-11-17 · [index](README.md)

This is the second half of the open-claude-code (OCC) architecture map. [04_OCC_ARCHITECTURE_CORE.md](04_OCC_ARCHITECTURE_CORE.md) covers the agent loop, context management, models and OCC's MCP client. This document covers the layers around that core, in three parts:

1. Extensibility and security: hooks, settings, permissions, path and SSRF checks, plugins, skills, agents and the subagent policy, web fetch.
2. What the decompiled Claude Code 0.2.9 bundle in OCC's `archive/` shows about how the real client behaved in early 2025.
3. OCC's release engineering: build, test harnesses, registry install, publish verification, receipts and the upstream release watcher, plus the problems found in SourcePrep's own release workflow.

Each mechanism is described the same way: how it works, its fidelity to real Claude Code, its quality, and what SourcePrep should take from it. Fidelity is one of three labels from the first-wave readers. "Mirrors upstream" means there is evidence it matches real Claude Code (a changelog-sourced test, a run against the real CLI, or the decompiled bundle itself). "OCC invention" means OCC designed it. "Unclear" means nothing in the repo settles it. One mechanism, hook matchers, is labelled "diverges from upstream", because the documented client contradicts a first-wave "mirrors upstream". Quality is "solid", "partial" or "stub". Where a wave-2 verifier corrected a first-wave claim, the corrected claim is used and the ledger entry is cited, for example "ledger: occ-portability/X10". Where a statement about current Claude Code comes from the first-wave docs fact sheet and was not re-checked in wave 2, it is labelled as such; [03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md) holds the full contract.

OCC paths are relative to the OCC checkout at commit `af6386b`; SourcePrep paths are relative to this repository at `24e7bac9`. Nothing here is pasted from OCC's `v2/src` or `archive/`. The bundle's behaviour is described in our own words, and identifiers and line numbers are given so a reader can check. [02_PROVENANCE.md](02_PROVENANCE.md) explains why.

Each part ends with every SourcePrep opportunity its first-wave reader proposed, with the reader's estimated value and caveats, numbered locally (`ext-`, `arc-`, `rel-`; the numbers mean nothing outside this document). Each is mapped to a canonical ID from [SUMMARY.md](SUMMARY.md): "SUMMARY 5.2a" means opportunity 5.2a, which [09_OPPORTUNITIES.md](09_OPPORTUNITIES.md) expands under the same ID, and "fix-first #9" means row 9 of SUMMARY's fix-first table. Opportunities marked "not in SUMMARY" are candidates the synthesis did not carry forward; where 09 gives one of them a 5.6 ID, the entry names it. Defect IDs (C, H, M) are the ones in SUMMARY and are expanded in [07_DEFECTS_CRITICAL_HIGH.md](07_DEFECTS_CRITICAL_HIGH.md) and [08_DEFECTS_MEDIUM_LOW.md](08_DEFECTS_MEDIUM_LOW.md).

## Part 1: extensibility and security

OCC's extensibility layer comes down to four things that work: a hook engine for three events with careful tests, a skills loader, a strict subagent capability policy, and a native Claude Code plugin that the real Claude Code CLI has validated. Most of the rest is unwired or a stub. The security checks (shell denylist, sensitive-path list, SSRF check) all have bypasses that the readers and verifiers reproduced by running the logic in node or Python.

### Hooks

#### Which events actually fire

`HookEngine` (`v2/src/hooks/engine.mjs:12-49`) exposes `runPreToolUse`, `runPostToolUse`, `runStop` and `runNotification`. The agent loop calls only the first three. PreToolUse runs before the permission check (`v2/src/core/agent-loop.mjs:207-220`), PostToolUse after the tool executes (`agent-loop.mjs:251-254`), and Stop when the model ends a turn without tool calls (`agent-loop.mjs:274-286`). Nothing calls `runNotification`.

The settings schema (`v2/src/config/settings.mjs:24-32`) and ADR-001 (`docs/adr/ADR-001-v2-architecture.md:110-117`) list seven events: PreToolUse, PostToolUse, PreToolUseFailure, PostToolUseFailure, Notification, Stop and SessionStart. Four of them never fire; SessionStart is only an empty key. UserPromptSubmit, SubagentStop, PreCompact and SessionEnd do not appear anywhere in `v2/src`. The archived bundle is Claude Code 0.2.9 (`archive/open_claude_code/package.json:3`), which predates hooks entirely, so OCC has no catalogue evidence from either side.

Fidelity: unclear. Quality: partial.

The real client is far wider. The docs fact sheet lists 33 lifecycle events, including SessionStart, Setup, UserPromptSubmit, PreToolUse, PermissionRequest, PostToolUse, PostToolUseFailure, PostToolBatch, SubagentStart, SubagentStop, InstructionsLoaded, CwdChanged, FileChanged, WorktreeCreate, PreCompact, PostCompact, Elicitation and SessionEnd. Wave 2's client-contract check confirmed that the named events exist but did not verify the count (ledger: client-contract/A23); the completeness verifier's reading of the hooks reference also recorded 33 events (ledger: completeness/N6).

Lesson for SourcePrep: OCC cannot serve as a test client for the hooks SourcePrep most needs, SessionStart and UserPromptSubmit. Their contract has to come from Anthropic's hooks reference, which wave 2 did check: `additionalContext` is accepted on SessionStart and ten other events but not on PreCompact or PostCompact (ledger: client-contract/A7, client-contract/A9), and each string is capped at 10,000 characters (ledger: client-contract/A8). See ext-6.

#### Input and output contract

The payload a hook receives is OCC's internal context plus snake_case aliases: `event`, `toolName`, `input`, `result`, `hook_event_name`, `tool_name`, `tool_input` and `tool_response`. There is no `session_id`, `cwd`, `transcript_path` or `permission_mode`. PostToolUse passes only `result` (`engine.mjs:28`), so `tool_input` is undefined there. Every command hook, typed or legacy, receives the JSON on stdin and also gets the environment variables `HOOK_EVENT`, `HOOK_TOOL` and `HOOK_INPUT` (`engine.mjs:137-140`).

Output is parsed by `_parseOutput` (`engine.mjs:75-96`), which is strict:

- Empty stdout is a no-op.
- Plain text that is not JSON is treated as informational and allowed, except from http hooks, and except text that starts with `{` or `[`, which must parse or the hook fails.
- `continue` and `preventStop` must be booleans.
- `decision` must be one of allow, deny, block or approve.
- `hookSpecificOutput` must be an object, and its `permissionDecision` one of allow, deny or ask.

Anything else throws, and the throw then goes through the failure policy described in the next section.

A PreToolUse hook blocks the tool on `continue: false`, `decision` deny or block, or `permissionDecision: "deny"` (`engine.mjs:16-19`). The message shown is taken from `stopReason`, then `message`, then `reason`, then `permissionDecisionReason`. "allow", "approve" and "ask" are all just "not deny": none of them skips OCC's permission checker, which always runs afterwards (`agent-loop.mjs:222-233`).

For PostToolUse, `modifiedResult` (an OCC invention) replaces any tool's result. `hookSpecificOutput.updatedMCPToolOutput` replaces the result only when the tool name starts with `mcp__` (`engine.mjs:31-32`). OCC registers MCP tools under their raw server-side names with no prefix (`v2/src/tools/registry.mjs:96-108`), so this branch never fires for a live MCP tool. A decision returned from PostToolUse is ignored, which means `onFailure: "block"` has no effect on that event.

For Stop, `preventStop` or `decision: "block"` makes the loop continue with a fixed nudge message; the hook's reason is not passed to the model. The loop is bounded by `MAX_TOOL_RECURSION_DEPTH` of 50 (`agent-loop.mjs:11`).

`additionalContext`, `updatedInput`, `suppressOutput` and `systemMessage` are not implemented; they do not appear anywhere in `v2/src`.

Fidelity: mirrors upstream for the parts it implements. ADR-006 (`docs/adr/ADR-006-upstream-behavioral-contracts.md:6-9`) names the public changelog entries 2.1.295 and 2.1.296 as the source, and `scripts/test/upstream-hooks.test.mjs:28-45` and `:56-62` pin the behaviour. Quality: partial, because the most useful output fields are missing.

The real client accepts more than OCC does. Per the first-wave fact sheet, PreToolUse `permissionDecision` takes allow, deny, ask or defer, with deny taking precedence over defer, ask and allow, and `updatedInput` replaces the whole input object before permission rules are evaluated. OCC's validator rejects `defer`, so a hook written for the real client that returns it would throw in OCC and fall through to fail-open. That is an inference from the two sources, not something either tested.

Lesson for SourcePrep: `tools/prep_pre_edit_hook.py` already uses the documented contract, `hookSpecificOutput.additionalContext` (`tools/prep_pre_edit_hook.py:105-112`). OCC ignores that field completely, so OCC cannot be used to test this hook; only the real client can (ext-3, ext-7).

#### Exit codes and failure policy

Exit status 2 always vetoes: deny for tool events, block for Stop. This holds even when the hook sets `onFailure: "continue"`. Any other error leads to deny only when the hook sets `onFailure: "block"` or `failOpen: false`; otherwise the result is null, which is fail-open (`engine.mjs:148-157`). Errors that count include a non-zero exit, a timeout, a missing binary, invalid JSON, a non-2xx HTTP status, an HTTP response over 1 MiB, an invalid matcher, and an unsupported hook type when `onFailure` is block. A command that prints "allow" and then exits 3 still counts as a failure, so its stdout is discarded. Stop-hook failures never block, which avoids an endless retry loop; only exit 2 or an explicit block stops a Stop.

The verifier added three defects (ledger: occ-portability/X8). On exit 2, stderr is thrown away in favour of a fixed message (`engine.mjs:152`), so the hook cannot tell the model why it vetoed. Command hooks run through `execSync` or `execFileSync`, which block Node's event loop for up to the hook timeout (`engine.mjs:141-142`). And `permissionDecision` allow and ask are accepted but have no effect.

Fidelity: mirrors upstream (`scripts/test/upstream-hooks.test.mjs:10-21`, `:63-70`; ADR-006:9). Quality: solid. Per the fact sheet, the real client also treats exit 2 as a block even when the hook's JSON says allow.

Lesson for SourcePrep: SourcePrep hooks must stay fail-open. The pre-edit hook already exits 0 on every path (`tools/prep_pre_edit_hook.py:121`) and is silent on any failure. A SourcePrep hook should never set `onFailure: "block"`, so that a daemon that is down never blocks an edit.

#### Handler types

OCC supports three hook types:

- `command`: a string runs through the shell with `execSync`; an `args` array runs with `execFileSync` and no shell.
- `http`: a POST with JSON body `{payload}`, `redirect: "error"` and `AbortSignal.timeout` (`engine.mjs:125-135`). A non-2xx response is a failure. The body is read through a streaming reader with a 1 MiB cap that cancels the stream when exceeded (`engine.mjs:98-118`). Header values interpolate `$VAR` or `${VAR}` only for names listed in the hook's `allowedEnvVars`; any other name becomes an empty string (`engine.mjs:126-132`).
- `handler`: an in-process JavaScript function, kept for legacy use and tests.

`type: "prompt"` and `type: "agent"` throw an unsupported-definition error (`engine.mjs:148`, ADR-006:21), which blocks only if the hook is fail-closed. No hook type calls an MCP tool. Timeouts default to 10,000 ms. A typed hook (one with `type`) gives its timeout in seconds and a legacy flat hook in milliseconds; non-positive or NaN values throw. Tests: `scripts/test/upstream-hooks.test.mjs:72-105`, `:127-137`.

Fidelity: mirrors upstream for command and http. Quality: solid.

The real client has five handler types: `command`, `http`, `mcp_tool`, `prompt` and `agent`. Wave 2 confirmed `mcp_tool`, which calls a configured MCP tool with fields `server`, `tool` and `input`, with `${path}` substitution in `input` (ledger: client-contract/A6). The fact sheet gives default timeouts of 600 s for command, http and mcp_tool, 30 s for prompt and 60 s for agent, far longer than OCC's 10 s.

Lesson for SourcePrep: the http hook pattern lets the daemon answer hooks directly, with no Python process per edit (ext-4). The real client's `mcp_tool` type lets a hook call `prep_impact` itself, which is the basis of the PreToolUse design in SUMMARY 5.2a.

#### Matchers and the settings merge

`settings.hooks[Event]` is an array of entries or a single entry, in one of two shapes: Claude-style `{matcher: <regex string>, hooks: [...]}`, or legacy flat `{toolName: <exact name>, command | handler ...}`. The matcher is compiled with `new RegExp(matcher)` and tested unanchored (`engine.mjs:57`), so `Edit|Write` also matches TodoWrite, MultiEdit and NotebookEdit; the reader checked this in node. Matchers are ignored for events without a tool name, such as Stop. An invalid regex runs none of its child hooks. Instead it produces a stub that throws and keeps each child's `onFailure` and `failOpen`, so it blocks only when that child is fail-closed (`scripts/test/upstream-hooks.test.mjs:39-45`, `:107-126`).

Settings are merged user, then project, then local, through `deepMerge` (`v2/src/config/settings.mjs:67-87`). Arrays are replaced rather than concatenated (`settings.mjs:93-103`), so a project's PreToolUse array silently discards the user's PreToolUse hooks. There is no managed-settings layer, although the README claims one (`README.md:303-307`).

Fidelity: diverges from upstream for matcher syntax. OCC compiles every matcher as an unanchored regex (`engine.mjs:57`), while the real client does that only for a matcher with characters outside its exact-name set, described in the next paragraph ([03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md) CC-38). Quality: partial.

The first-wave fact sheet summarised the real client's matchers as unanchored JavaScript regex. The hooks reference, re-read for [03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md) CC-38 and again for the cross-check of these documents, says otherwise: a matcher of only letters, digits, `_`, `-`, spaces, `,` and `|` is an exact name or a list of names separated by `|` or `,`, so `Edit|Write` matches exactly Edit and Write. Only a matcher with any other character is an unanchored regex, so `Edit.*` also matches NotebookEdit and `^Edit$` is the whole-name form. That the `,` separator needs v2.1.191 comes from the first-wave docs reader only. The fact sheet also says hooks are configured in `~/.claude/settings.json`, `.claude/settings.json`, `.claude/settings.local.json`, managed settings, a plugin's `hooks/hooks.json`, and skill and subagent frontmatter. The hooks reference also settles how layers combine, the opposite of OCC: hook entries merge across settings levels rather than replacing each other, an enabled plugin's hooks merge with the user and project hooks, all matching hooks run in parallel, and a handler defined identically in more than one settings file runs once while a plugin's or skill's copy stays separate ([12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md) Q12).

Lesson for SourcePrep: the pre-edit hook's docstring suggests the matcher `Edit|Write` for `~/.claude/settings.json` or a project's `.claude/settings.json` (`tools/prep_pre_edit_hook.py:14-28`, `:20`). In real Claude Code that matcher is a list of exact names (CC-38), so it fires on Edit and Write only, not on TodoWrite. Its gap is the reverse: it misses NotebookEdit, although the script already reads `notebook_path` (`:69`). Only under OCC's engine, which tests every matcher as an unanchored regex, would `Edit|Write` also fire on TodoWrite, where Python would start, find no path and exit (`:69-71`). SourcePrep's docs and any generated hook config should name every edit tool. The anchored regex `^(Edit|MultiEdit|Write|NotebookEdit)$` is correct as a regex and behaves the same in OCC; the plain list `Edit|MultiEdit|Write|NotebookEdit` matches the same tools in the real client but would still fire on TodoWrite in OCC (ext-3, SUMMARY 5.2a). MultiEdit is an OCC tool; the current Claude Code tools reference lists no MultiEdit (its file-editing tools are Edit, Write and NotebookEdit), and `permissions.md` calls it "legacy `MultiEdit`", so the name covers older Claude Code builds as well as OCC and is harmless in a current client.

### Settings and environment variables

OCC's settings schema declares `permissions.allowRules`, `denyRules`, `allowedTools` and `deniedTools` (`v2/src/config/settings.mjs:15-23`), and none of them is ever read. The permission section below covers what is enforced instead.

`v2/src/config/env.mjs` is a typed registry of environment variables named after Claude Code's, some apparently invented (`CLAUDE_CODE_SENTRY_DSN`, for example). The verifier counted 104 keys, 71 of which are never referenced anywhere in `v2/src` outside `env.mjs`, including `MAX_RETRIES`, `HOOK_TIMEOUT`, `COMPACT_THRESHOLD` and `MCP_TIMEOUT` (ledger: occ-portability/X15). Parsing is inconsistent: `readEnv` accepts "1", "true" and "yes" as true (`env.mjs:213`) while `getEnv` accepts only "1" and "true" (`env.mjs:238`). Numbers go through `parseInt`, so "1e3" becomes 1 (`env.mjs:216`, `:240`). On NaN, `getEnv` returns the caller's default rather than the schema default (`env.mjs:241`). `listEnvVars` returns raw secret values (`env.mjs:256`), and `/config` hides only names containing KEY or TOKEN (`v2/src/ui/commands.mjs:259`), so proxy URLs with embedded credentials, the Sentry DSN and webhook URLs are printed in full.

Fidelity: unclear. Quality: partial.

Lesson for SourcePrep: the verifier's verdict was "reimplement from description; a typed registry is a good idea for PREP_* variables". SourcePrep documents its variables in CLAUDE.md tables (the embedder, synthesis and keep-alive sections) rather than in one registry. If SourcePrep builds one, it should parse booleans and numbers one way, fall back to the schema default, and redact by declared secrecy rather than by name substring.

### Skills

#### Discovery, frontmatter and precedence

`load(cwd)` searches `~/.claude/skills` first and then `<cwd>/.claude/skills` (`v2/src/skills/loader.mjs:30-47`). The global directory is searched only when `cwd === process.cwd()`, which keeps tests hermetic. A later `Map.set` wins, so a project skill overrides a user skill of the same name. Only directories or symlinks that contain `SKILL.md` are loaded; flat `*.md` files are skipped and broken symlinks ignored (`loader.mjs:49-71`). The map key is the frontmatter `name`, or the directory name when there is none.

The frontmatter parser splits each line at its first colon and recognises only `name`, `description`, `trigger` and `aliases` (as `[a, b]`) (`loader.mjs:122-161`). Multi-line YAML such as `description: >` yields the literal string ">". Without a description, the first non-heading body line is used, cut to 100 characters.

`get()` tries an exact match and then a prefix match or alias (`loader.mjs:78-87`). That is ambiguous: `/d` resolves to whichever skill was inserted first. `run()` replaces only the first `$ARGUMENTS`, because it uses a plain string replace, and also appends "Arguments: ..." (`loader.mjs:103-116`). `SkillRunner` (`v2/src/skills/runner.mjs:24-42`) uses a global replace but is never used. There is no handling of `allowed-tools`, `model` or supporting files. Tests: `scripts/test/skills-install.test.mjs:7-28`; ADR-005:11.

Fidelity: mirrors upstream for the directory layout. Quality: partial.

The real client's layout matches: `.claude/skills/<name>/SKILL.md` for a project, `~/.claude/skills/<name>/SKILL.md` for a user, and `<plugin>/skills/<name>/SKILL.md` for a plugin, invoked as `/plugin-name:skill-name` (ledger: client-contract/A21). Per the first-wave fact sheet, its frontmatter includes `when_to_use`, `allowed-tools`, `disallowed-tools`, `model`, `paths` and a dozen more fields; unrecognised fields are silently ignored; and `description` plus `when_to_use` are cut at 1,536 characters in the skill listing.

Lesson for SourcePrep: this is defect M9. `_write_claude_skill` writes a flat `.claude/skills/prep.md` (`src/prep/core/rules_generator.py:1235-1237`) whose frontmatter uses `tools:` (`:1242`), and its overwrite guard (`:1259-1263`) refuses to replace any existing file that contains "prep" and "---", so a corrected template would never land (ledger: completeness/N4). The function's docstring says the file is written only if `.claude/` already exists. That matches auto mode, where the target is added only when `.claude/` exists (`rules_generator.py:1523-1525`), but the writer itself calls `mkdir(parents=True)` (`:1236`), so `--ide all` or an explicit `claude_skill` target creates the directory. OCC adds one more reason to use a single-line `description:`: naive parsers like OCC's turn a folded scalar into ">". See ext-2.

#### How skills reach the model

OCC never lists skills in the system prompt. `buildSystemPrompt` concatenates CLAUDE.md files and a 100-character summary per tool (`v2/src/core/system-prompt.mjs:65-107`), and the Skill tool's description is static (`v2/src/tools/skill.mjs:8-51`). The model learns skill names only from the "unknown skill" error, which lists the available ones. Invocation works two ways. The Skill tool returns `[Skill: name]` followed by the body as a tool result. Or the user types `/name args`: the UI checks built-in commands first, then the skills loader, and injects the skill header, the prompt and "Arguments: args" as a user message (`v2/src/ui/app.mjs:69-80`, `v2/src/ui/repl.mjs:42-58`). `/skills` lists `/name: description` (`v2/src/ui/commands.mjs:380-387`).

Fidelity: OCC invention for the surfacing; the plugin end-to-end test confirmed that real Claude Code 2.1.283 invokes plugin skills as `/<plugin>:<skill>`, for example `/occ:occ-use` (`scripts/plugin-e2e.mjs:69-76`). Quality: partial.

Lesson for SourcePrep: a SourcePrep skill shipped in a plugin is invoked as `/prep:prep`, not `/prep`, so the docs that mention `/prep` would need updating (ext-1).

### Plugins

#### The native plugin and marketplace manifests

OCC ships a real Claude Code plugin. `.claude-plugin/marketplace.json` names the marketplace `ruvnet-occ`, gives an owner, and lists one plugin, `occ`, with source `./` (`.claude-plugin/marketplace.json:1-14`). `.claude-plugin/plugin.json` holds name, version (2.1.3), description, author, license and repository (`.claude-plugin/plugin.json:1-10`). There is no `skills` field; the real client picks skills up from `<plugin root>/skills/<name>/SKILL.md` (`skills/occ-use/SKILL.md:1-4`).

`scripts/plugin-e2e.mjs` exercises the full lifecycle against the real CLI: `claude plugin validate <path> --strict` on both manifests, `claude plugin marketplace add`, `claude plugin install occ@ruvnet-occ`, `claude plugin list --json`, `claude plugin details occ@ruvnet-occ` (which lists the skills), then update, uninstall and `marketplace remove` (`scripts/plugin-e2e.mjs:30-50`, `:77-80`). Inside a session the equivalents are `/plugin marketplace add ruvnet/open-claude-code` and `/plugin install occ@ruvnet-occ`; a restart may be needed before new skills load (`README.md:62-81`). The e2e also covers a second channel, `npx skills@1.7.2 add <src> --agent claude-code --skill ...`, which writes `.claude/skills/<name>/SKILL.md` as symlinks.

ADR-005 says the plugin deliberately installs instructions only: no hooks, no MCP servers, no background processes and no secrets (`docs/adr/ADR-005-shared-skills-and-native-plugin.md:6-11`). That implies a plugin can carry hooks and MCP servers, but OCC shows no file layout for them.

Fidelity: mirrors upstream, proven against real Claude Code 2.1.283. Quality: solid. The verifier judged both manifests to be pure schema with no meaningful expression, so they should be reimplemented from Anthropic's public plugin docs rather than copied (ledger: occ-portability/X17).

The plugin layout OCC leaves out is in the docs. Wave 2 confirmed that `name` is the only required key in `plugin.json`, that a plugin can bundle `mcpServers`, `skills/`, `agents/`, `hooks/hooks.json` and commands, that `${CLAUDE_PLUGIN_ROOT}` is supported, and that `userConfig` values are substituted as `${user_config.KEY}` only in MCP server config, LSP config, exec-form hook arguments and skill or agent content, never in shell-form hook commands (ledger: client-contract/A19). The tool-name form for a plugin's MCP server, `mcp__plugin_<plugin>_<server>__<tool>`, appears in the first-wave fact sheet and was not found in the pages wave 2 read (ledger: client-contract/A20). The cross-check of these documents re-read the MCP reference (`mcp.md`) and found the form stated there, with characters outside letters, digits, `_` and `-` replaced by `_`, and a note that hook matchers written against the bare server key never fire for a plugin-bundled server. So if a plugin bundles the `prep` server, its tools are not named `mcp__prep__*`, and allow rules, hook matchers and agent tool lists written in that form will not match them.

Lesson for SourcePrep: a SourcePrep plugin is the single biggest distribution step (SUMMARY 5.2a, fix-first #9). OCC proves the manifests and the skills-only layer; the hooks and MCP server layers have to be built from the docs (ext-1).

#### OCC's own plugin loader

`v2/src/plugins/loader.mjs` scans `~/.claude/plugins/<dir>/plugin.json`, with the manifest at the plugin root rather than in `.claude-plugin/`, so it is incompatible with the native layout (`loader.mjs:27-56`). Installing from git validates the URL with a regex (http(s) or `git@`, no shell metacharacters), runs `git clone --depth 1` through `execFileSync`, and runs `git pull` on reinstall (`loader.mjs:64-100`). There is no ref pinning, integrity check or signature. `removePlugin` deletes the directory recursively (`loader.mjs:124-137`). The header claims npm support, but there is no npm code (`loader.mjs:1-6`). The loader is never instantiated in `v2/src`, so plugin tools, agents, skills and hooks are never registered. OCC's own diagnose skill warns that the two plugin contracts differ (`skills/occ-diagnose/SKILL.md:13`).

Fidelity: OCC invention. Quality: stub.

Lesson for SourcePrep: none to port. It is one of OCC's "tested or written but never wired in" modules (see the anti-pattern table).

#### The plugin and skill e2e harness

`scripts/plugin-e2e.mjs` creates a disposable `HOME`, `USERPROFILE`, `CLAUDE_CONFIG_DIR`, npm prefix and npmrc under one temporary directory (`plugin-e2e.mjs:13-17`). The same environment sets `CI=true` and turns off telemetry and non-essential traffic (`:16`); that is harmless here because the harness never configures an MCP server, but see the 0.2.9 `CI` behaviour in part 2 before copying it. It installs the skills through `npx skills` and the plugin through the real `claude` CLI. It then starts a local HTTP server that answers `/messages/count_tokens` with a fixed `{input_tokens: 100}` (`:54`) and `/messages` as JSON or as an SSE stream, depending on the request's `stream` flag, with a complete `message_start` to `message_stop` event sequence (`:55-66`). The server records whether a skill's H1 title appears anywhere in the serialized request messages (`:57`). Finally it runs `claude --print --max-turns 1 /occ:<skill>` with `ANTHROPIC_BASE_URL` pointing at the fixture, and asserts the injection for each of three skills (`:74`). The CLI is whatever `claude` is on the PATH; CI pins it by installing `@anthropic-ai/claude-code@2.1.283` with `--ignore-scripts` (`.github/workflows/verify.yml:26-28`, `.github/workflows/nightly.yml:79-81`).

The result is a deterministic, zero-cost proof that skill text reached the model request, with no reverse engineering: Claude Code is used only as an installed black box through its public CLI and the public API wire format.

The verifier found four weak points (ledger: occ-portability/X1). The URL match is a loose `includes("/messages")`. Any other endpoint gets a silent `{}` instead of a failure (`:67`). Text injected into the `system` field rather than `messages` would not be detected. And `npx --yes skills@1.7.2` reaches the network, so the run is not fully hermetic.

Fidelity: OCC invention. Quality: solid.

Lesson for SourcePrep: this is the model for SourcePrep's real-client contract harness (SUMMARY 5.5c, fix-first #15). Reimplement it in Python, fail on unknown paths, check `system` as well as `messages`, and assert that `prep` tool output, skill text or SessionStart context reached the captured request (ext-7, rel-3).

### Agents and the subagent policy

#### Custom agent definitions

`AgentLoader` searches `<cwd>/.claude/agents` first and then `~/.claude/agents` (`v2/src/agents/loader.mjs:25-62`). A later `Map.set` wins, so user agents override project agents, which is the opposite of the skills precedence. It accepts `*.json` and `*.md`. The `.md` frontmatter regex requires `---` delimiters, and values parse as inline arrays `[a, b]`, booleans or integers; anything else stays a string. `tools: Read, Grep` is therefore a string, and is then normalized to an empty list (`v2/src/agents/parser.mjs:54-97`). The normalized fields are name, description, model, tools, hooks (JSON only), prompt (the body), `maxTurns` or `max_turns` (default 10) and temperature. There is no `mcpServers`, `permissionMode` or `color` field.

Definitions are only listed by `/agents` (`v2/src/ui/commands.mjs:370-377`). `AgentTool` never consults the loader; it maps `subagent_type` to five hard-coded prompts (`v2/src/tools/agent.mjs:72-86`). So frontmatter tools, model and hooks are never applied.

Fidelity: unclear. Quality: stub.

The real client's subagent frontmatter, per the first-wave fact sheet, has name, description, `tools`, `disallowedTools`, model, `permissionMode`, `maxTurns`, skills, `mcpServers`, hooks, memory, background, effort, `isolation: worktree` and more. `tools` accepts `mcp__<server>__*`, `mcp__<server>` and `mcp__*` forms, and subagents inherit MCP tools from the main conversation by default. Plugin subagents ignore `mcpServers`, hooks and `permissionMode`. Wave 2 did not re-check these.

#### Subagent delegation policy

The Agent tool takes `prompt`, `allowed_tools`, `subagent_type`, `isolation`, `run_in_background` and `model` (`v2/src/tools/agent.mjs:14-48`). `createSubagentPolicy` (`agent.mjs:136-192`) builds the child's policy:

- The child's tools are the intersection of the parent's `allowedToolNames`, the requested `allowed_tools` and the registry (`agent.mjs:152-157`). An explicit empty list grants nothing. A standalone call with no parent defaults to Read, Glob, Grep and LS.
- With no parent, a plan-mode permission checker is used (`agent.mjs:158`). Every child call must pass both the child allowlist and the parent checker (`agent.mjs:173-178`).
- Parent hooks and settings propagate into the child loop, and recursive Agent calls carry the child context forward (`agent-loop.mjs:241-245`).
- Delegation depth defaults to 2 through `settings.maxDelegationDepth`, with a hard cap of 3 (`agent.mjs:147-151`).
- Turns are capped at the smaller of the parent's `maxTurns` and 10 (`agent.mjs:168`).
- At most four background subagents run at once (`agent.mjs:69`), and worktree isolation is refused (`agent.mjs:64`, `:144-146`).
- The model comes from the input, then the context, then the `SUBAGENT_MODEL` environment variable, then `claude-sonnet-4-6` (`agent.mjs:67`). `CLAUDE_CODE_SUBAGENT_MODEL` is copied into `settings.subagentModel` (`v2/src/config/settings.mjs:107`), but nothing reads that setting.
- The parent receives the concatenated assistant text plus tool results cut to 500 characters.

MCP tools never reach a child. The Agent tool passes `createSubagentPolicy` a fresh `createToolRegistry()` (`agent.mjs:65-66`), which holds only the built-in tools (`v2/src/tools/registry.mjs:33-59`). The intersection keeps a parent tool name only if that registry has it (`agent.mjs:157`), and MCP tools exist only in the parent's registry, where `registerMcpTools` adds them (`registry.mjs:96-109`, called from `v2/src/index.mjs:118`). `createToolRegistry` also repoints the shared `ToolSearchTool._registry` at the child's registry (`registry.mjs:112`), so after the first subagent call the parent's ToolSearch searches a built-in-only registry. [04_OCC_ARCHITECTURE_CORE.md](04_OCC_ARCHITECTURE_CORE.md), Part 1, "Subagents, as the loop sees them", has the detail. Tests: `scripts/test/subagent-policy.test.mjs:22-67`, which use a fake registry of six built-in names and so never exercise an MCP tool; the limits come from OCC issue 17, not upstream (ADR-006:13).

The verifier confirmed the policy is sound and found two defects (ledger: occ-portability/X9, occ-portability/new-6). Permission is checked twice, once by the child agent loop and again inside `tools.call` (`agent.mjs:185`). And background results are stored in `AgentTool._backgroundAgents` (`agent.mjs:58`, `:96-110`), which no tool or command reads, so `run_in_background` output can never reach the model and the map grows without bound.

Fidelity: OCC invention. Quality: solid.

Lesson for SourcePrep: two separate lessons. For a SourcePrep subagent definition shipped to users, OCC is no test bed at all, because an OCC subagent can never call an MCP tool (see the policy section above). In the real client subagents inherit MCP tools by default (fact sheet, not re-checked), so the `prep` server must be configured at session level and the agent file only narrows tools (ext-15). For SourcePrep's own multi-agent pipelines, the intersection rule, the parent-authoritative checker and the fail-closed handling of a malformed policy are a compact pattern to reuse if workers ever get tools (ext-16).

#### Agent teams and SendMessage

`AgentTeams` (`v2/src/agents/teams.mjs:8-92`) is an in-process map of name to loop, role and status. `sendMessage` runs the teammate's loop to completion and collects its events, the message log keeps the first 100 characters of each message, and `broadcast` runs all teammates with `Promise.all`. The class is never imported in `v2/src`. The SendMessage tool pushes `{id, from, to, type, content}` onto a module-level queue (`v2/src/tools/send-message.mjs:10-67`); the id is a timestamp plus six random hex bytes, `from` is the `AGENT_ID` environment variable or "main", and `type` is request, response, notification or handoff. Its `receive()` helper is never called, so messages go nowhere. The `enableTeams` setting (`settings.mjs:57`, set from `CLAUDE_CODE_ENABLE_TASKS` at `:122`), `CLAUDE_CODE_TEAM_SIZE` and `CLAUDE_CODE_TEAM_BROADCAST` (`env.mjs:94-95`) are unused.

Fidelity: unclear. Quality: stub. Nothing to take; the completeness verifier noted that SourcePrep's shared `prep_observe` store already covers cross-agent notes.

#### Auxiliary agent tools

Five more tools sit around the agent layer (`v2/src/tools/`):

- TodoWrite replaces the whole in-memory list on each call, renumbers ids and adds a priority field; a comment claims this matches Claude Code (`todo-write.mjs:48-67`).
- AskUser reads from stderr through readline with a 60 s timeout when there is a TTY, and returns `default_value` or a placeholder without one (`ask-user.mjs:36-60`).
- EnterWorktree runs `git worktree add -b <branch> <tmpdir>` and then `process.chdir` for the whole process, so only one worktree can be active (`enter-worktree.mjs:34-70`). ExitWorktree changes back and, unless `cleanup` is false, runs `git worktree remove --force` and `git branch -D`, which destroys uncommitted or unmerged work (`exit-worktree.mjs:31-53`).
- CronCreate's `setInterval` only increments counters. A comment says execution happens elsewhere, but nothing runs the stored jobs: CronList, CronDelete and the `/schedule` command only list or delete them (`cron-list.mjs:5`, `cron-delete.mjs:5`, `v2/src/ui/commands.mjs:390-400`). Its `parseSchedule` turns only expressions that start with a non-digit (such as `*/5 * * * *`) into five minutes; the bare-number fallback runs `parseInt` on the whole string, so `30 2 * * 1` becomes every 30 minutes and `0 9 * * *` becomes 0, for which no timer is set (`cron-create.mjs:71`, `:90-101`). Jobs are written to `~/.claude/cron.json` and never read back (`cron-create.mjs:49-120`).
- RemoteTrigger POSTs `{task, async}` to an endpoint the model supplies, falling back to `REMOTE_AGENT_URL`, and attaches `Bearer $REMOTE_AGENT_TOKEN` (`remote-trigger.mjs:38-83`). Unlike WebFetch it has no SSRF check, so a model-chosen URL can receive the token. Its permission summary reads `input.url`, which does not exist; the parameter is `endpoint` (`v2/src/permissions/prompt.mjs:49-50`).

Fidelity: unclear. Quality: partial.

Lesson for SourcePrep: RemoteTrigger is the clearest OCC example of an anti-pattern SourcePrep has in a smaller form. The pre-edit hook sends edit paths to whatever daemon URL a repository's `.sourceprep/project.json` names (ext-11).

### Permissions and safety checks

#### Permission modes and tool lists

Before any mode logic runs, a Bash command goes through `checkInjection`, and the `file_path` of Edit, Write, Read and MultiEdit goes through `validatePath` (`v2/src/permissions/checker.mjs:12-56`). These checks apply even in `bypassPermissions`. NotebookEdit, Glob, Grep, LS and file access through Bash are not path-checked. The six modes then decide:

| Mode | Behaviour |
|---|---|
| `bypassPermissions` | Allow everything. |
| `acceptEdits` | Allow everything except Bash and Agent, unless `config.bypassBash`. MCP tools and WebFetch are allowed. |
| `auto` | Allow everything. |
| `dontAsk` | Deny everything, even Read. |
| `plan` | Allow only Read, Glob and Grep. LS is excluded, although it is in the subagent safe set. |
| `default` | Allow any tool in `SAFE_TOOLS` (Read, Glob, Grep, LS, ToolSearch, AskUser, CronList, TodoWrite); also allow when there is no readline; with readline, also allow, because `promptPermission` is never called. In effect, allow-all. |

Read-only status is decided by a fixed name list (`v2/src/permissions/prompt.mjs:62-68`). MCP annotations such as `readOnlyHint` are dropped when tools are registered (`v2/src/tools/registry.mjs:96-109`), so MCP tools are never classed as read-only and are denied in plan and dontAsk modes.

The schema's rule fields are never read. What is enforced is the top-level `settings.allowedTools` and `disallowedTools`, or `--allowedTools` and `--disallowedTools` on the command line as comma lists (`v2/src/config/cli-args.mjs:73-78`). They take exact names only, with no `Bash(prefix:*)` or `mcp__server__*` patterns. The lists filter both the tools advertised to the model and dispatch, before hooks run (`agent-loop.mjs:15-28`, `:199-206`). Deny wins, empty lists mean all tools, and malformed lists fail closed (`scripts/test/tool-policy.test.mjs:40-49`). The environment flags `CLAUDE_CODE_INJECTION_CHECK` and `CLAUDE_CODE_PATH_CHECK` are declared but never consulted (`env.mjs:84-86`).

Fidelity: unclear. Quality: partial. The list-validation logic (`agent-loop.mjs:15-28`) is clean and was listed as portable: fail closed on non-arrays or empty names, deny wins, empty allow means all, and apply the filter to both advertisement and dispatch.

The real client's rules are richer. Per the first-wave fact sheet, MCP permission rules take the forms `mcp__<server>`, `mcp__<server>__*` and `mcp__<server>__<tool>`; allow-rule globs work only after the literal `mcp__<server>__` prefix; deny and ask rules accept `mcp__*`. Wave 2 confirmed that `readOnlyHint` makes Claude Code run read-only calls in parallel, and found no documented effect on permission prompts or plan mode (ledger: client-contract/A10). The only other effect the MCP reference documents is a one-time repeat of a pending call after a dropped HTTP connection, described in part 2 ([12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md) Q3). The local, untracked `.claude/settings.local.json` in this worktree shows the real rule forms in use: `mcp__prep__prep` (`:4`), `Bash(grep:*)` (`:12`) and `WebFetch(domain:...)` (`:29`).

Lesson for SourcePrep: accurate annotations pay off in clients that use them, and a documented allow rule removes the permission prompt in clients that do not (ext-14, defect M6).

#### The shell "injection" denylist

Despite its name, `v2/src/permissions/injection-check.mjs` is not prompt-injection screening. It is 16 regexes over the raw Bash command string (`injection-check.mjs:8-25`): `; rm -rf /` (only with a leading semicolon), pipes into `sh` or `bash`, any backtick pair, any `$(`, redirects into `/etc/` or `/usr/`, `curl` or `wget` piped to a shell, `mkfs.`, `dd` to `/dev`, a fork-bomb shape, `chmod 777 /`, writes to `/dev/sd*`, `eval $` and `exec N>`. A `usesElevation` check for sudo, su and doas exists but is unused (`:59-61`).

The reader ran the patterns in node. These pass the check: `rm -rf /` (no semicolon), `rm -rf ~`, `ls && rm -rf /`, `curl x | sudo bash`, a pipe into `zsh`, a pipe into `python3`, `bash -c "rm -rf /"`, `find / -delete` and `cat ~/.ssh/id_rsa`. These benign commands are blocked: `echo $(whoami)` and a `git log` with a backtick format string. The check has high false-negative and false-positive rates at once. There is no prompt-injection screening anywhere in OCC.

Fidelity: OCC invention. Quality: partial.

Lesson for SourcePrep: nothing to port. SourcePrep's `src/prep/core/content_sanitizer.py` is already ahead: it escapes code fences (`sanitize_code_fence_content`, `:32`), strips invisible Unicode (`strip_invisible_unicode`, `:90`), applies NFKC normalization (`normalize_nfkc`, `:117`), screens LLM input (`sanitize_llm_input`, `:160`), optionally strips URLs (`sanitize_output`, `:222`) and validates LLM output (`validate_llm_output`, `:261`). The gap is not missing machinery; it is that the default `prep_search` path never calls it (defect M25, ledger: daemon-security/S5). See ext-12.

#### The sensitive-path check

`validatePath` (`v2/src/permissions/path-check.mjs:54-90`) rejects null bytes and 23 sensitive-file regexes (`path-check.mjs:10-34`), tested against the `path.resolve()`d path and its basename. The list covers `.env` and `.env.*`, `credentials.json`/`.yaml`, `secrets.json`/`.yaml`, `*.pem`, `*.key`, `id_rsa`, `id_ed25519`, `id_ecdsa`, `id_dsa`, `.ssh/config`, `.netrc`, `.pgpass`, `.aws/credentials`, `.docker/config.json`, `.npmrc`, `.pypirc`, `.claude/credentials`, `service_account*.json` and kubeconfig or `.kube/config`. Writes into `/etc`, `/usr`, `/sbin`, `/boot`, `/sys` or `/proc` are rejected. A path outside the working directory is only a warning, and `/tmp` is exempt.

The verifier confirmed every gap (ledger: occ-portability/X10):

- Matching is case-sensitive. 22 of the 23 patterns have no `/i` flag; only the service-account pattern does (`path-check.mjs:31`). Translated to Python, `/p/.ENV`, `/h/.ssh/ID_RSA`, `/p/Credentials.json` and `/h/.SSH/config` are not matched while their lowercase forms are. On a case-insensitive APFS volume, that is a bypass.
- Symlinks are not resolved. Line 59 uses `path.resolve` only, with no `realpath`, so a symlink inside the project that points at `~/.ssh/id_rsa` passes.
- `options.cwd` is ignored during resolution, which uses `process.cwd()`.
- The inside-the-project test is `startsWith(cwd)` with no separator check (`path-check.mjs:85`), so `/repo-evil` counts as inside `/repo`.
- The protected-directory check misses macOS's `/private/etc`.
- `.git/config` and `~/.config/gh/hosts.yml` are not covered.
- The checker calls `validatePath` only for Edit, Write, Read and MultiEdit, and only when `file_path` is set (`checker.mjs:27-33`). Grep's `path`, Glob, NotebookEdit's `notebook_path` and Bash reach sensitive files unchecked, so the blocklist is easy to sidestep even apart from the case and symlink gaps (ledger: occ-portability/new-4).

Fidelity: OCC invention. Quality: partial. Verdict: do not port the algorithm; port the list, matched with casefolding against the real path.

Lesson for SourcePrep: SourcePrep's equivalent risk is at index time, and wave 2 narrowed it. Dot-prefixed files such as `.env`, `.npmrc` and `.netrc` are already dropped by the `**/.*` default exclude, and `*.pem`, `*.key`, `id_rsa` and an extensionless kubeconfig are not in the default include whitelist. The real exposure is committed config without a leading dot: `credentials.json`, service-account JSON, `*.tfvars`, non-dot env files such as `prod.env`, Kubernetes Secret manifests and similar, indexed by the default `**/*.json`, `**/*.yaml`, `**/*.env` and `**/*.tfvars` globs and served verbatim, with secret scanning off by default (ledger: daemon-security/S2, defect M24). The Rust walker's include overrides also beat `.gitignore`, so gitignored files that match an include glob enter the trace graph (ledger: daemon-security/new-1). See ext-8.

#### The SSRF check and web fetch

`isPrivateHost` (`v2/src/permissions/ssrf-check.mjs:35-59`) classifies the literal hostname. By design it does no DNS lookup, and its comment cites time-of-check races as the reason (`:29-30`). It blocks the names `localhost`, `ip6-localhost`, `broadcasthost` and the GCP metadata names; `*.local`; the IPv4 ranges 0/8, 10/8, 127/8, 100.64/10, 169.254/16, 172.16/12, 192.0.0/24, 192.168/16, 198.18/15, two of the three documentation networks (198.51.100/24 and 203.0.113/24; 192.0.2/24 is missing) and everything from 224 up (`:69-88`); the IPv6 addresses `::1` and `::` and the `fe80`, `fc`/`fd` and `ff` prefixes; the `::ffff:` mapped form, but only in dotted notation (`:94-97`); and bare decimal or hex integers.

The verifier replicated the logic in node with WHATWG URL hostnames, the same input `v2/src/tools/web-fetch.mjs:34-40` passes in (ledger: occ-portability/X11). These are allowed:

- `http://[::ffff:127.0.0.1]/` and `[::ffff:169.254.169.254]` (cloud metadata). The URL parser serializes them to the hex forms `[::ffff:7f00:1]` and `[::ffff:a9fe:a9fe]`, so the dotted-quad branch never fires.
- The IPv4-compatible form `[::127.0.0.1]`.
- The NAT64 address `[64:ff9b::a9fe:a9fe]`.
- `localhost.` with a trailing dot, and `foo.localhost`.
- Any DNS name that resolves to a private address, such as `127.0.0.1.nip.io`, because no resolution happens.
- The site-local `[fec0::1]`.

Decimal `2130706433`, octal `0177.0.0.1`, hex `0x7f.1` and short `127.1` are blocked, but only because the URL parser canonicalizes them to 127.0.0.1 first. Called directly, `isPrivateHost("0177.0.0.1")` reads the octal as 177.0.0.1 and allows it.

Inside WebFetch the check runs only in `validateInput`; WebSearch applies it once to the configured `SEARXNG_URL` (`v2/src/tools/web-search.mjs:44`). WebFetch's fetch itself uses `redirect: "follow"` (`web-fetch.mjs:59`), so a public URL that answers with a redirect to 169.254.169.254 or to localhost reaches the internal host with no second check (ledger: occ-portability/new-2). RemoteTrigger and the http hooks are not checked at all; the http hooks at least refuse redirects.

Fidelity: OCC invention. Quality: partial. Verdict: do not port. The fix the verifier sketched is to resolve DNS, check every resolved address with CIDR logic that unwraps IPv4-mapped, IPv4-compatible and NAT64 forms, pin the connection to the checked address, follow redirects manually with a re-check on each hop, strip trailing dots and block `*.localhost`. The IPv4 range table at `ssrf-check.mjs:69-88` is still a useful checklist.

Lesson for SourcePrep: SourcePrep has two places where this matters. Its `/api/llm/proxy/models`, `/proxy/cloud-models`, `/proxy/test` and `/proxy/test-model` endpoints (`src/prep/api/routers/llm.py:1251`, `:1440`, `:1514`, `:1602`) fetch a caller-supplied URL and echo part of the response, which is an SSRF primitive under the daemon's DNS-rebinding exposure (defect C3, ledger: daemon-security/new-3). All four do call `is_safe_url` (`llm.py:162-198`), but for `provider` `ollama` or `lm-studio`, and `ollama` is the request model's default (`llm.py:236-240`), it admits every host except the two literal names `169.254.169.254` and `metadata.google.internal`. That is OCC's literal-hostname weakness in a stronger form: `[::ffff:169.254.169.254]` matches neither literal. For other providers it resolves DNS and rejects private, loopback, link-local and reserved answers, but it allows the URL when resolution fails and lets the HTTP client resolve the name again. [07_DEFECTS_CRITICAL_HIGH.md](07_DEFECTS_CRITICAL_HIGH.md) has the detail. And the pre-edit hook takes its daemon URL from a repository file (ledger: daemon-security/S4). The inbound mirror image of the SSRF check, a Host-header allowlist, is the core of the C3 fix (ext-9, ext-10).

#### The sandbox wrapper

`v2/src/permissions/sandbox.mjs` builds a command string. On Linux it wraps the command in `bwrap` with a read-only bind of `/`, `/dev`, `/proc`, a tmpfs `/tmp` and optional writable binds (`:26-62`). The network is not isolated (no `--unshare-net`), and the command is not wrapped in `sh -c`, so compound commands break. On macOS it runs `sandbox-exec` with a profile that denies by default but allows process exec and fork, file reads everywhere (so secrets stay readable), sysctl reads and mach lookups, allows writes to the configured paths plus `/tmp`, and allows network access only with `allowNet` (`:68-103`). Writable paths are filtered for shell metacharacters. `check()` reports the tool as available without probing for the binary (`:109-117`). Nothing uses the class: not Bash, not any tool.

Fidelity: unclear. Quality: stub. Whether the seatbelt `/tmp` rule matches macOS's real `/private/tmp` was not tested.

### MCP tools as the platform sees them

OCC registers MCP tools under their raw server-side names with no `mcp__server__` prefix, so a server tool named `Read` could collide with or shadow a built-in, and the `mcp__` gate for `updatedMCPToolOutput` never matches (`v2/src/tools/registry.mjs:96-109`). Only name, description and input schema are kept; annotations are dropped. ToolSearch's MCP tool list is overwritten by each server in turn. `callTool` returns only text blocks joined with newlines, dropping image and resource blocks, `structuredContent` and `isError` (`v2/src/mcp/client.mjs:169-183`). The system prompt lists each tool's description cut to 100 characters (`v2/src/core/system-prompt.mjs:96-100`). Fidelity: OCC invention. Quality: partial. [04_OCC_ARCHITECTURE_CORE.md](04_OCC_ARCHITECTURE_CORE.md) covers OCC's MCP client in full. For this document the point is that OCC is a working sample of a careless client, which is why ext-13 asks SourcePrep to put its key instruction in the first 100 characters of each description and to keep every result and every error complete in plain text.

### Portable pieces and port verdicts

The first-wave reader listed nine pieces as portable. The verifier then checked each candidate's provenance and quality. Everything in `v2/src` falls under `v2/src/index.mjs:6`, which says the package is based on a decompilation of Claude Code v2.1.91, so a DCO sign-off cannot honestly cover verbatim copies (ledger: occ-portability/PROV). The practical verdict for every `v2/src` item is "reimplement from description".

| Piece | Location | Verdict |
|---|---|---|
| Strict hook-output validator | `v2/src/hooks/engine.mjs:75-96` | Reimplement from description (X8). |
| Streaming HTTP reader with a 1 MiB cap and cancel | `engine.mjs:98-118` | Reimplement from description (X8). |
| Header interpolation limited to `allowedEnvVars`, with `redirect: "error"` and a timeout | `engine.mjs:126-132` | Reimplement from description (X8). |
| `createSubagentPolicy` | `v2/src/tools/agent.mjs:136-192` | Reimplement the intersection idea (X9). |
| Allow/deny tool-list validation and filtering | `v2/src/core/agent-loop.mjs:15-28` | Reimplement from description. |
| Sensitive-file list | `v2/src/permissions/path-check.mjs:10-34` | Port the list only; casefold and realpath (X10). |
| IPv4 reserved-range table | `v2/src/permissions/ssrf-check.mjs:69-88` | Checklist only; implement with Python `ipaddress` (X11). |
| Mock Anthropic API server and real-CLI harness | `scripts/plugin-e2e.mjs:51-76` | Clean MIT, no decompilation marker; reimplement in Python (X1). |
| Plugin and marketplace manifests | `.claude-plugin/*.json` | Pure schema; write from Anthropic's plugin docs (X17). |

### Opportunities from part 1

Seventeen opportunities, in the reader's order.

ext-1. Ship SourcePrep as a native Claude Code plugin. Add `.claude-plugin/marketplace.json` (marketplace `sourceprep`, one plugin `prep` with source `./`) and `.claude-plugin/plugin.json` (name `prep`, version, description, author, license `Apache-2.0`, repository), and move `packages/paperclip-skill/SKILL.md` to `skills/prep/SKILL.md` at the plugin root. Users would run `/plugin marketplace add <owner>/<repo>` and `/plugin install prep@sourceprep` and invoke `/prep:prep`. Run `claude plugin validate --strict` on both manifests in CI, plus an install, update and uninstall cycle. Add the MCP server, hooks and a codebase-explorer agent as separate layers once their in-plugin formats are confirmed, since OCC only proves skills-only plugins. The plugin would also retire the stale root `mcp-server.json`, which declares license MIT (`mcp-server.json:7`) and hard-codes `/Volumes/4TB-BAD/HumanAI/Prep/prep-mcp-wrapper.sh` (`:27`). Estimated value: high. Caveats: OCC deliberately ships instructions only (ADR-005:9); bundling hooks and an MCP server means code that runs at install time and a dependence on the daemon, which raises trust and privacy questions. The in-plugin layout for hooks, MCP servers and agents has to come from the docs, which wave 2 has since confirmed in outline (ledger: client-contract/A19). Plugin skills are namespaced, so docs that say `/prep` need updating. A marketplace source is a git repository, so a public mirror is needed, which runs into the OSS mirror gate. Maps to SUMMARY 5.2a and fix-first #9.

ext-2. Fix the generated skill layout: write `.claude/skills/prep/SKILL.md` with `name: prep` and a single-line `description:` that leads with the trigger guidance, and migrate or remove the old flat file. Estimated value: high. Caveats: OCC proves the directory layout works, not that real Claude Code ignores flat files; the docs list only the directory form and say unknown fields are ignored, so the flat file is inferred dead rather than proven (ledger: completeness/N4). OCC says nothing about the tool-restriction field; the docs name it `allowed-tools` (ledger: completeness/N4). Use a single-line description because naive parsers turn a folded scalar into ">". Maps to defect M9, SUMMARY 5.2a and fix-first #9.

ext-3. Harden the existing PreToolUse pre-edit hook. Recommend the anchored matcher `^(Edit|MultiEdit|Write|NotebookEdit)$` instead of `Edit|Write`, so the hook also covers NotebookEdit. MultiEdit is absent from the current Claude Code tools reference, which `permissions.md` calls "legacy `MultiEdit`"; it stays in the pattern for older Claude Code builds and OCC, and is harmless in a current client. Send `Authorization: Bearer $PREP_DAEMON_TOKEN` when that variable is set: today the hook sends only an Accept header (`tools/prep_pre_edit_hook.py:94`), while the daemon answers 401 to any request without a bearer token whenever `PREP_DAEMON_TOKEN` is set (`src/prep/server.py:242-246`), so with a token configured the hook is silently a no-op. And accept a daemon URL only if it is loopback (127.0.0.0/8, `::1`, `localhost`), checked with Python's `ipaddress` with the mapped-IPv6 and trailing-dot fixes, because the URL comes from the repository's `.sourceprep/project.json` (`:54`) whenever `PREP_PROJECT_ID` is unset (ledger: daemon-security/S4), and a malicious repository can point it at an external host that then receives every edited path. Estimated value: high. Caveats: OCC ignores `additionalContext` entirely (`engine.mjs:12-23`), so it cannot test this hook. Matcher semantics in OCC come from its reading of the changelog (ADR-006:9); the real client's hooks reference instead makes `Edit|Write` an exact list and treats only matchers with other characters as unanchored regex ([03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md) CC-38). The anchors are needed because the recommended pattern contains parentheses and so is a regex; in the real client the plain list of the four names matches the same tools, but in OCC it would also fire on TodoWrite. The verifier rated the URL issue low because the hook is opt-in and not shipped, rising to medium if it is productized, and judged the `additionalContext` injection channel the more serious half (ledger: daemon-security/S4). Maps to the "Pre-edit hook" item in SUMMARY 4.4 and to 5.2a.

ext-4. Replace the Python shim with an http hook straight to the daemon. Expose `POST /hooks/claude/{event}` on the loopback daemon, returning hook JSON (`additionalContext`) or an empty 200 for silence, and configure it as an http hook pointing at `http://127.0.0.1:8400/hooks/claude/pre-tool-use`, with a 2 s timeout, an `Authorization: Bearer $PREP_DAEMON_TOKEN` header and `PREP_DAEMON_TOKEN` in `allowedEnvVars`. This removes the Python start-up cost and the repository-controlled URL, and lets the daemon resolve the project from `tool_input.file_path`. Keep the default fail-open behaviour. Estimated value: medium. Caveats: in OCC a non-2xx status or a non-JSON body counts as a hook failure, so the endpoint must always return 200 with empty or valid JSON, never plain text; the "empty body is a no-op" rule is OCC's own (`engine.mjs:76-77`). Widening the daemon's HTTP surface should wait for the C3 fix. Maps to SUMMARY 5.2a (the `http` hook option).

ext-5. Drive incremental re-indexing and observation staleness from PostToolUse. After Edit, Write or NotebookEdit (MultiEdit is absent from the current tools list), a hook tells the daemon a file changed, so it can call `ObservationStore.mark_stale_batch` and queue an incremental re-index, giving near-real-time freshness without relying on the file watcher. It must be fire-and-forget fast, well under a second, and fail-open. Estimated value: medium. Caveats: OCC's PostToolUse payload has no `tool_input` (`engine.mjs:28`), so a client like OCC would never say which file changed, and the daemon must tolerate a missing path, for example by falling back to a git-status diff. PostToolUse cannot block in OCC. SourcePrep already has an opt-in script of this shape, `scripts/phase103_observe_hook.py`, which reads `tool_input.file_path` from the PostToolUse payload. The real client does send `tool_input` on PostToolUse, with file paths always absolute, alongside `tool_response` (`hooks.md`, "PostToolUse input", re-read for the cross-check of these documents; [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md) Q11), which matches the completeness verifier's sketch that substitutes `${tool_input.file_path}` in a PostToolUse hook (ledger: completeness/N6). Not in SUMMARY; [09_OPPORTUNITIES.md](09_OPPORTUNITIES.md) carries it as 5.6.19.

ext-6. Do not design SessionStart or UserPromptSubmit injection around OCC. OCC fires neither, and its archive predates hooks. Take the contract (output field, size limit, replay on resume) from Anthropic's hooks reference and prove it with the mock-transport harness by checking that the injected text appears in the captured request. Keep injected text factual and small, and point the agent at the `prep` tool rather than dumping atlas text, because injected context is replayed on resume (`docs/Phase151_Halbert-Feedback/HOOK_EXPERIMENT.md:85-86`). Estimated value: medium. Caveat: this is a negative finding, a reason to look elsewhere, not a design. Wave 2 has since supplied the contract: SessionStart accepts `additionalContext` up to 10,000 characters, and PostCompact cannot inject context (ledger: client-contract/A7, client-contract/A8, client-contract/A9, completeness/N6). SessionStart's matcher sources are `startup`, `resume`, `clear`, `compact` and `fork`, where `fork` is a new session forked from an existing one: `--fork-session` with `--resume` or `--continue`, the `/fork` background copy, `/branch`, or a conversation moved to the background (hooks reference, re-read for the cross-check of these documents). A SourcePrep re-injection hook should match all five, `startup|resume|clear|compact|fork` (omitting the matcher is equivalent), because after `/clear` and in a forked session the model lacks SourcePrep's context just as it does after compaction. Maps to SUMMARY 5.2a.

ext-7. Port the mock-transport e2e harness to test hook and skill injection. Point a real `claude --print` at a local `/v1/messages` and `/v1/messages/count_tokens` emulator through `ANTHROPIC_BASE_URL`, with a disposable `HOME` and `CLAUDE_CONFIG_DIR`, and assert that the skill body, SessionStart context or pre-edit `additionalContext` appears in the captured request. This turns hook and skill dogfooding into a zero-cost CI regression test and settles the open contract questions empirically. Estimated value: high. Caveats: CI needs the Claude Code CLI installed. The harness is MIT, which is compatible with Apache-2.0 with attribution, though a Python rewrite is the practical route (ledger: occ-portability/X1). To test PreToolUse the fixture must also script `tool_use` turns. Maps to SUMMARY 5.5c and fix-first #15.

ext-8. Add an always-on never-ingest list for secret-bearing files, built from OCC's 23 patterns with three fixes: case-insensitive matching, a realpath check so symlinks cannot bypass it, and `.git/config` added. Optionally run `detect_secrets` (`src/prep/core/content_sanitizer.py:147`) on chunks at serve time and redact with `redact_secrets_in_content` (`:414`). `sanitize_output` does not redact secrets (`src/prep/core/content_sanitizer.py:222`); redaction applies only to LLM-enrichment prompts (`src/prep/core/llm_client.py:743-744`), and only with admin-configured patterns. Estimated value: high. Caveats: the first-wave premise was partly wrong. Dot-prefixed `.env` files are already excluded by the `**/.*` default, and `*.pem`, `*.key`, `id_rsa` and kubeconfig are not in the default include whitelist. The exposure that remains is committed non-dot config (`credentials.json`, service-account JSON, `*.tfvars`, `prod.env`, Kubernetes Secret manifests) and gitignored files picked up through the Rust walker's include overrides (ledger: daemon-security/S2, daemon-security/new-1). Port the list, not OCC's algorithm, and add a Rust/Python parity test as `test_walker_parity.py` does for the walker. Maps to defect M24.

ext-9. Add a Host-header and DNS-rebinding guard for the whole daemon REST API. OCC's `isPrivateHost` is an outbound check; SourcePrep's exposure is the inbound mirror image, a browser page that rebinds its DNS to 127.0.0.1:8400. Only `/mcp/sse` checks `Origin` today (`src/prep/api/routers/mcp_sse.py:83-97`), CORS (`src/prep/server.py:226-232`) does not stop a request from executing, nothing checks Host, and the token is optional (`server.py:242-243`). Add middleware that rejects any request whose Host is not 127.0.0.1, localhost or `[::1]` on the daemon port, apply the SSE Origin rule to state-changing routes, and use Python's `ipaddress` (`is_loopback`, `ipv4_mapped`) rather than string comparison. Estimated value: high. Caveats: Tauri origins and non-browser MCP clients must keep working, and an absent Origin is allowed by design (`mcp_sse.py:86`). The same check also admits `Origin: null` (`mcp_sse.py:88`), which sandboxed iframes send, so the state-changing rule should not copy that branch. Check that mcp-remote sends `Host: 127.0.0.1:8400`. Maps to defect C3 and fix-first #3, whose fix list also adds `tauri.localhost` to the allowlist.

ext-10. If SourcePrep fetches URLs or sends webhooks, use OCC's http-hook transport hardening, not its SSRF check. For any outbound call (Teams or remote sync, Ollama Cloud, user webhooks): refuse redirects or re-validate every hop, cap the streamed response with a cancel, apply one timeout to both fetch and read, and interpolate environment variables into headers only from an explicit allowlist. Do not port `isPrivateHost`; resolve first, check every resolved address with `ipaddress` (`is_private`, `is_loopback`, `is_link_local`, `is_reserved`, `ipv4_mapped`), then connect to the pinned address. Estimated value: medium. Caveats: the bypasses were verified only against OCC's JavaScript function; the Python port depends on the HTTP client (httpx transports allow pinning the address). Maps to SUMMARY section 6 (regex denylists) and to the `/api/llm/proxy/*` part of C3.

ext-11. Never attach credentials to a URL the model or the repository chose. OCC's RemoteTrigger sends its bearer token to whatever endpoint the model passes. SourcePrep's rule should be that daemon tokens go only to loopback and that no SourcePrep MCP tool parameter ever selects a network destination. Estimated value: medium. Caveats: today the SourcePrep hook sends no token at all, so the current leak is file paths only; the risk rises once ext-3's token fix lands, unless the loopback rule lands with it. Maps to the "Pre-edit hook" item in SUMMARY 4.4.

ext-12. Do not use regex denylists for prompt-injection defence; keep SourcePrep's sanitizer and add serve-time framing. Wrap served chunks with explicit provenance (`path:line`) and a "repository content, not instructions" framing in the tool descriptions, and surface `validate_llm_output`-style pattern hits as metadata flags on served chunks instead of silent logs. Estimated value: medium. Caveats: regex flags are weak signals, so treat them as advisory metadata, never as a block. The first-wave claim that SourcePrep is "already ahead" is true of the sanitizer's machinery but not of what MCP clients receive: the default `prep_search` path (`structured=True`) rebuilds context with no data fence and no `sanitize_output`, and so do the ambient `prep` context, concepts, observations, atlas, archeology and the `prep-archeology` prompt (ledger: daemon-security/S5). Maps to defect M25.

ext-13. Front-load tool descriptions and keep results text-complete for naive clients. OCC registers raw names, drops annotations, flattens results to text and cuts descriptions to 100 characters. SourcePrep should keep its unique `prep_*` names, put the key behavioural instruction in the first 100 characters of each description, carry full information in text content rather than only in `structuredContent`, and express errors in text, because `isError` may be ignored. Estimated value: medium. Caveat: this is OCC's behaviour, not confirmed current Claude Code behaviour; its value is resilience across third-party and open clients. Maps to SUMMARY 5.1c and 5.1h.

ext-14. Make MCP annotations accurate and document permission allow rules. Set `openWorldHint` to false on `prep`, `prep_search`, `prep_impact` and `prep_audit`, which read only the local index but are marked true (`src/prep/mcp_tools.py:93`, `:178`, `:226`, `:310`). Reconcile the claim that every tool is read-only with `readOnlyHint: false` on `prep_observe` and `prep_concepts` (`mcp_tools.py:383`, `:498`); the compact server instructions still say "All tools are read-only and safe to auto-approve" (`src/prep/mcp/server.py:240`), and `tests/test_mcp_instructions.py:16-22` asserts that the compact text mentions "read-only" or "auto-approve", so that test changes with the text. Ship a suggested `permissions.allow` list of the read-only `mcp__prep__*` names in the setup and plugin docs. Estimated value: low. Caveats: whether the real client honours server-level wildcards such as `mcp__prep`, and whether a plugin can pre-grant permissions, was unconfirmed in the first wave; the fact sheet has since listed `mcp__<server>` and `mcp__<server>__*` as valid rule forms, without wave-2 re-verification. Wave 2 also found `prep_audit` marked read-only and idempotent although it writes (defect M6). The marks matter beyond accuracy: the MCP reference lets Claude Code repeat a pending call to a read-only or idempotent tool once on a new connection after the old one closes, for HTTP servers and claude.ai connectors. That does not reach today's stdio wrapper or the mcp-remote Desktop path, which the client sees as stdio servers, but it will once SourcePrep serves Streamable HTTP (SUMMARY 5.1d), so a writing tool must never carry either mark ([12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md) Q3). Maps to M6, fix-first #8 and SUMMARY 5.2d.

ext-15. Ship a codebase-explorer subagent, `.claude/agents/prep-explorer.md` or inside the plugin. Frontmatter: name, a description that says when to delegate, model, and a tool list of read-only tools plus `mcp__prep__prep`, `mcp__prep__prep_search` and `mcp__prep__prep_impact`. The body tells the agent to call `prep` first and return only source-cited findings. Use the inline list syntax `tools: [a, b]`, because OCC's parser turns a comma string into an empty list. Estimated value: medium. Caveats: OCC never applies agent files, and its subagents cannot call MCP tools at all, so it is no evidence for real Claude Code's frontmatter. The fact sheet says the real client accepts `tools` with `mcp__` forms and passes MCP tools to subagents by default, which must be confirmed with the harness. Maps to SUMMARY 5.2a (`agents/prep-explorer.md`).

ext-16. Reuse the capability-intersection delegation policy in SourcePrep's own multi-agent pipelines (SwarmOrchestrator, HR agents, the Paperclip integration) wherever workers get tool access: a child's tools are the intersection of the parent's, the requested set and the registry; the parent checker stays authoritative; caps on depth, turns and background concurrency; a malformed policy fails closed. Estimated value: low. Caveats: SourcePrep's workers mostly do text-in, text-out enrichment with no tools, so the pattern matters only where they get tools. Per project rules, concurrency caps must not become hard-coded cloud limits. Not in SUMMARY; 09 carries it as 5.6.21.

ext-17. Port the strict hook-output validator and the bounded HTTP reader as small utilities, for any SourcePrep component that consumes hook-like JSON from external processes, such as antibody or immune-system plugins or sync webhooks. Pair them with the policy "exit 2 is a veto; other failures fail open unless `onFailure: block`" and the rule that stop-type hooks never loop on failure. Estimated value: low. Caveat: useful only if SourcePrep grows an external hook or plugin surface of its own. Not in SUMMARY; 09 carries it as 5.6.22.

## Part 2: what the Claude Code 0.2.9 bundle shows

`archive/open_claude_code/cli.mjs` is a 195,367-line beautified copy of the published `@anthropic-ai/claude-code` 0.2.9 bundle, and `assets/claude-code-0.2.9.tgz` is the npm tarball of the same release. Both are Anthropic proprietary: `archive/open_claude_code/LICENSE.md:3` reserves all rights. This review read the bundle to learn how the real client behaved, and describes that behaviour here in its own words. Nothing from it is quoted or ported, and nothing may be (see [02_PROVENANCE.md](02_PROVENANCE.md)). Line numbers are given so a reader can check a statement without re-reading the whole bundle.

Everything in this part holds for early 2025 only. Later releases changed much of it, including MCP timeouts, output caps, compaction and sub-agent tool access; the table near the end of this part sets 0.2.9 against the current documented client. The archive also holds OCC's own early `src/*.mjs`, which is not evidence of anything (see "The archive's own source" below).

### Identifying the bundle

The bundle's header comment (`cli.mjs:11`), its `package.json` (`:3`) and a version constant (`cli.mjs:161889`) all say 0.2.9. Its API beta header is `claude-code-20250219` (`cli.mjs:161760`) and its default model is `claude-3-7-sonnet-20250219` (`cli.mjs:161815-161822`), which places it around the February 2025 research preview. The other semver strings in the file (0.2.12, 0.2.6, 0.2.3) belong to dependencies (pdfmake, `@types/tmp`, tmp) (`cli.mjs:124380`, `:127649`), and an embedded release-notes map mentions only 0.1.178 (`cli.mjs:167791-167793`).

Fidelity: this is upstream code. Quality of the identification: solid.

### MCP client

#### Config scopes and the `.mcprc` approval gate

0.2.9 reads MCP servers from three places. Global servers are the `mcpServers` key of `~/.claude.json`. Project servers are `projects[<cwd>].mcpServers` in the same file, so they are private to the user and never checked in. A third set comes from a `.mcprc` JSON file in the working directory. The effective set merges global, then approved `.mcprc`, then project, so project entries win (`cli.mjs:186240-186250`). `claude mcp add` writes stdio servers only, to the project scope by default or to global (`cli.mjs:186124-186147`, `:186174-186200`, `:195291-195345`). The scope validator accepts only project and global, although the help text for `mcp remove` also lists mcprc (`cli.mjs:186115-186122`). `mcp list` and `mcp get` show each server's scope, and `CLAUDE_CONFIG_DIR` moves the config directory (`cli.mjs:162185-162186`).

A `.mcprc` server is classed as approved, rejected or pending by checking per-project `approvedMcprcServers` and `rejectedMcprcServers` lists, and only approved servers connect (`cli.mjs:186234-186239`). Finding a `.mcprc` fires a telemetry event. No code path writes either list apart from the default-config initialiser (`cli.mjs:162243-162246`), so in 0.2.9 a shared `.mcprc` server stayed pending until the user hand-edited `~/.claude.json`. A separate workspace trust dialog records whether the user trusted the folder (`cli.mjs:162386-162395`, `:194595-194638`).

Fidelity: upstream. Quality: partial for the scopes, stub for the approval gate.

Lesson for SourcePrep: even in February 2025, user-scoped MCP config lived in `~/.claude.json`, and the project-shared file sat at the repository root and needed approval. Today the shared file is `.mcp.json` at the root and still needs a one-time approval, per the docs fact sheet. Claude Code has never read `.claude/mcp.json`. That is defect H2: SourcePrep's generator, setup UI and onboarding doc still point Claude Code users at `.claude/mcp.json` with a `servers` key (fix-first #5).

#### Connection lifecycle

The transport is SSE when the config says `type: "sse"`, and stdio otherwise, with the parent's environment merged into the child's. The client identifies itself with `clientInfo` name `claude`, version 0.1.0, and empty capabilities: no roots, no sampling. The connect races a hard 5,000 ms timeout (`cli.mjs:186203-186232`). A stdio server's stderr is captured into a per-working-directory JSON log named after the server, under the CLI's cache directory (`cli.mjs:161197`, `:161260-161275`). Connections are memoized once per session, never retried after a failure, and skipped entirely when the `CI` environment variable is set (`cli.mjs:186240-186264`). The welcome screen lists each server as connected or failed (`cli.mjs:172495-172505`).

Fidelity: upstream. Quality: partial.

Two lessons for SourcePrep. A server that is slow to initialise, or whose tool list depends on daemon state, is stuck with whatever the client saw first, so `initialize` should answer instantly and the tool list should never change (arc-7). And the client name has changed over time: 0.2.9 sent `claude`, today's CLI sends `claude-code` (ledger: client-contract/B1), and the Desktop Code tab sends `local-agent-mode-prep`, to which `mcp-remote` appends `(via mcp-remote X)` (ledger: client-contract/B2). That this name is the Code tab is corroborated by this review's own Code-tab calls, all audited under it ([03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md) CC-61, CC-63); what stays open is which connection supplied the compact instructions those sessions displayed ([12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md) Q25). Name matching is fragile, and the audit log keeps no client version, which is defect M1 and fix-first #6. One more point is an inference worth testing rather than a finding: if current clients still skip MCP servers when `CI` is set, a CI-hosted real-client harness (SUMMARY 5.5c) must unset it. OCC's own harnesses all set `CI=true` (`scripts/plugin-e2e.mjs:16`, `scripts/package-e2e.mjs:19`, `scripts/live-package-e2e.mjs:11`), so a port that copies their environment wholesale could end up testing a client with MCP switched off.

#### Tool naming and wrapping

The client sends `tools/list` to every connected server that advertises the tools capability and memoizes the result for the session (`cli.mjs:186267-186283`). Each tool is named `mcp__<server>__<tool>` with no sanitising or length check (`cli.mjs:186293`). The server's description goes to both the API and the UI verbatim, or as an empty string. The input schema passes straight through, and the client-side schema is a passthrough object, so input is never validated locally (`cli.mjs:186027`). The user-facing name is `server:tool (MCP)`. MCP tools are appended after every built-in tool (`cli.mjs:194573-194581`), and each tool's prompt text is sent as its description (`cli.mjs:182122-182128`). No `list_changed` handler is registered.

Fidelity: upstream. Quality: partial.

Today the client defers MCP tools behind ToolSearch, lists only tool names at connect and shows server instructions at session start, unless a tool sets `_meta["anthropic/alwaysLoad"]` (ledger: client-contract/A1, client-contract/A2). The A1 verifier found the names half stated in the docs; the instructions half rests on the review's own sessions (dogfood note 19). Instructions and upfront descriptions are cut at 4,096 characters and deferred descriptions at 16,384 (ledger: client-contract/A5). Per the fact sheet, tool names over 128 characters are left out and server names are normalised to letters, digits, `_` and `-`.

#### Results, and the dropped `isError` content

`callTool`'s result is first checked for a legacy `toolResult` field, which is stringified. Otherwise the `content` array is mapped: image blocks become Anthropic base64 image blocks, and every other block, text or resource, is forwarded unchanged with any extra fields. When `isError` is true the client does not look at the content at all. It throws an error whose message names the tool and then interpolates a field called `error` that MCP results do not have, so the model sees the tool name followed by the word "undefined", and the server's explanation is lost (`cli.mjs:186318-186346`). The thrown error becomes a `tool_result` with `is_error: true`; error text over 10,000 characters is cut to the first and last 5,000 (`cli.mjs:192996-193008`, `:193012-193026`). Successful output has no size limit at all (`cli.mjs:185041-185053`, `:185079-185082`).

Fidelity: upstream. Quality: partial.

Effect on SourcePrep: SourcePrep returns `isError: true` for every `DaemonUnavailableError`, `DaemonError` and `InvalidParamsError` (`src/prep/mcp/server.py:4984-4988`). `ProjectNotServedError` subclasses `DaemonError` (ledger: completeness/N1), so PROJECT_NOT_SERVED takes this path. Its text (`server.py:770-777`) says why no context came back, warns the agent not to substitute another project's context, says how to turn Serve on, lists the projects that are served and points to `prep_projects`. A client that behaves like 0.2.9 throws all of that away and leaves the agent with "undefined", from which it learns the tool is broken. SourcePrep already made the opposite choice for one case: the docstring at `server.py:1323-1326` records that an unbuilt index returns onboarding text with `isError: false` precisely so the agent does not learn to avoid the tool. Current Claude Code does show `isError` content: the MCP reference says Claude receives an `isError: true` result's text as the tool's error message, and error text longer than about 11,000 characters keeps only its first and last 5,000 characters (`mcp.md`, "MCP output limits and warnings"; [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md) Q1). OCC today keeps the text but ignores the flag. See arc-1 and SUMMARY 5.1h.

#### Timeout and cancellation

`callTool` is called with the result schema and no options, so the bundled SDK's default request timeout of 60,000 ms applies (`cli.mjs:185193`, `:185352-185355`, `:186326`). No abort signal is passed, so a user interrupt does not send `notifications/cancelled`. There is no `MCP_TIMEOUT`, `MCP_TOOL_TIMEOUT` or `MAX_MCP_OUTPUT` variable in this version; a grep for those names, and for `readOnlyHint`, found nothing.

Fidelity: upstream. Quality: partial.

Today, per the docs, a call is aborted only after an idle window with no response and no progress: 300 s for network transports and 1,800 s for stdio. Progress notifications reset the timer, and a call still running after two minutes moves to the background (ledger: client-contract/A14, client-contract/A15). The fact sheet adds `MCP_TIMEOUT` for start-up and `MCP_TOOL_TIMEOUT`, which defaults to about 28 hours when unset. 60 s is therefore a safe floor, not a target (arc-8, SUMMARY 5.1e).

#### Permissions, read-only status and concurrency

The base object for MCP tools hard-codes "not read-only" and "needs permission"; `readOnlyHint` is never consulted (`cli.mjs:186028-186052`). With `--dangerously-skip-permissions` everything is allowed. Otherwise the project's `allowedTools` must contain the exact tool key, which for MCP is the full prefixed name, or the user is prompted (`cli.mjs:191154-191200`, `:191203-191221`). The prompt offers a temporary or a permanent approval, and a permanent one is appended to the project's `allowedTools`. In `--print` mode there is no prompt, so a call to a non-allowlisted MCP tool simply fails with a message that permission was never granted (`cli.mjs:195207-195223`). A turn's tool calls run concurrently, up to ten, only when every call in the batch is read-only, so a batch with any MCP call in it runs serially (`cli.mjs:192803`, `:192858-192862`).

Fidelity: upstream. Quality: solid.

Today `readOnlyHint` makes read-only calls run in parallel (ledger: client-contract/A10). It, or `idempotentHint`, also lets the client repeat a call that was pending when a connection closed, once, on a new connection, but only for HTTP servers and claude.ai connectors; a call it does not repeat can fail with "connection closed before the tool call was answered" (`mcp.md`, "Mark tools that are safe to call twice"; [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md) Q3). SourcePrep's stdio wrapper and the mcp-remote Desktop path are stdio servers to the client, so the repeat reaches SourcePrep only once it serves Streamable HTTP (SUMMARY 5.1d). Separately, `_meta["anthropic/requiresUserInteraction"]` forces a prompt on every call (ledger: client-contract/A11). See arc-6.

#### Prompts as slash commands

Each server's `prompts/list` becomes a set of prompt-type slash commands named `mcp__<server>__<prompt>`. Arguments are taken from the prompt's declared argument names and filled by splitting the user's slash-command text on spaces. The messages from `prompts/get` are inserted into the conversation, as text or base64 images, and these commands are merged with the built-in ones (`cli.mjs:186348-186406`).

Fidelity: upstream. Quality: partial.

The fact sheet says this still holds: prompts appear as `/mcp__<server>__<prompt>`, arguments are space-separated single tokens, server names are normalised, and a server named `anthropic-skills` has its prompts hidden. SourcePrep serves nine prompts, two of which have an invalid message shape (defect M8). See arc-12 and SUMMARY 5.1g.

#### Protocol surface left unused

The bundled MCP SDK implements `resources/list`, `resources/read`, roots and the `list_changed` notifications, and stores the server's `initialize` instructions behind a getter (`cli.mjs:184928`, `:185427`, `:185440-185441`, `:185531-185545`). The application layer never calls the getter or the resource methods and never registers a `list_changed` handler. The default project config also has an `mcpContextUris` list that no code reads (`cli.mjs:162243`), which looks like a planned feature to pin MCP resources into context.

Fidelity: upstream. Quality: stub.

Lesson for SourcePrep: every protocol feature SourcePrep now wants to use (server instructions, roots, elicitation, `list_changed`, resources) arrived after 0.2.9. Code that depends on one should state the client version it needs, which is why each test in the proposed contract suite names the docs page or changelog version it pins (SUMMARY 5.5b).

#### Claude Code as an MCP server

`claude mcp serve` reports server info `claude/tengu` plus its version, with the tools capability only. `tools/list` returns the built-in tools with their descriptions and a JSON schema converted from the internal schema. `tools/call` validates the input, runs the tool with a fresh abort controller, and returns text content holding JSON-stringified data. Failures return `isError: true` with the error message as text content (`cli.mjs:194841-194915`, `:195281-195290`). That is the spec-correct shape, and it is not how the same release's client reads `isError`.

Fidelity: upstream. Quality: partial. The server half put its error text in `content`, which is where SourcePrep puts it too; the defect was in the reading side.

### Prompt and context

#### System prompt and prompt caching

The system prompt is an array: an identity line, the main prompt, an environment block and a repeat of the safety text (`cli.mjs:181752-181760`, `:181864-181874`). Context entries are appended after a short lead-in, each wrapped in a `<context name=...>` element (`cli.mjs:182092-182103`). The array is then split into two text blocks, the first element alone and the rest joined, and each block gets `cache_control: ephemeral` unless `DISABLE_PROMPT_CACHING` is set. The last content block of each of the last two messages is also marked for caching (`cli.mjs:182026-182053`, `:182104-182128`, `:182227-182231`). The main model runs at temperature 1 (`cli.mjs:181888`), and every tool's prompt text is sent as its description.

The main prompt (`cli.mjs:181755-181862`) covers refusing malicious code, `/help` and `/compact`, a memory section about CLAUDE.md, extreme concision (answers under four lines, single words preferred), limits on proactiveness, following the codebase's conventions, adding no comments, the steps for doing a task, never committing unless asked, and a tool-usage policy.

Fidelity: upstream. Quality: solid.

Lesson for SourcePrep: tool definitions, MCP descriptions and schemas included, travel with every request next to the cached blocks. Anything dynamic in a SourcePrep description, such as project ids, counts, timestamps or budget numbers, changes the cached prefix from one session to the next (arc-11).

#### Context injection

A memoized builder assembles the context entries (`cli.mjs:182716-182898`):

- The user's project-config `context` object.
- A directory snapshot from the LS tool run on `.`, with a 1 s abort, labelled as a snapshot that will not update. It walks up to 1,000 entries and does not honour `.gitignore`.
- Git status: the current branch, the main branch, `git status --short` capped at 200 lines with a hint to run git status through the Bash tool for more, the last five commits, and the user's own last five commits.
- Every CLAUDE.md from the working directory up to the filesystem root, outermost first, introduced as style guidelines the model must follow strictly.
- A list of nested CLAUDE.md paths found by `rg --files` with a 3 s timeout, with an instruction to read them when working in those directories.
- The full README.md, uncapped.

A project setting turns off the directory snapshot and the nested CLAUDE.md scan, and it defaults to on when the working directory is the home directory (`cli.mjs:162250-162256`). `/compact` clears these caches so the context is rebuilt. `/init` asks the model for a CLAUDE.md of about 20 lines with build, lint and test commands and style rules, folding in Cursor and Copilot rules (`cli.mjs:183747-183768`).

Fidelity: upstream. Quality: solid.

Lesson for SourcePrep: the client already gave the model a raw tree, a git summary, the README and the CLAUDE.md chain. `prep` adds a curated version of the same thing: a module map instead of a raw tree, hub files and dependents. CLAUDE.md was injected whole, with strong framing, which argues for keeping SourcePrep's managed block short and pointer-like; the current docs give a target of under 200 lines per CLAUDE.md, and SourcePrep's own is 385 (ledger: completeness/N11). README was injected verbatim, so SourcePrep should never write into it (arc-10).

#### Search guidance the model receives

0.2.9 steers the model away from shell search and towards its built-in tools and a sub-agent. The Bash prompt tells the model, emphatically, not to use `find` or `grep` and to use GrepTool, GlobTool or `dispatch_agent` instead, and not to use `cat`, `head`, `tail` or `ls` but View and LS (`cli.mjs:181422`). The Glob and Grep descriptions present them as fast on any codebase size, with results sorted by modification time, and send open-ended searches that need several rounds to the Agent tool (`cli.mjs:181195-181211`). LS's description says to prefer Glob and Grep when the directories are known (`cli.mjs:181224`). The main prompt's first task step says to use the search tools extensively, in parallel and in sequence (`cli.mjs:181823`, `:181848`), and its tool policy prefers the Agent tool for file search to save context (`cli.mjs:181855-181857`). A worked example writes tests by grepping and globbing, then reading files concurrently. The `dispatch_agent` description says to delegate a keyword search such as "config" or "logger" when a first-try match is unlikely, to use View or Glob for a known path or class name, to launch several agents concurrently, and that the agent is stateless and its output should be trusted (`cli.mjs:193650-193662`). View's error for an oversized file points to GrepTool (`cli.mjs:181150`). MCP tools are not mentioned anywhere.

Fidelity: upstream. Quality: solid.

Lesson for SourcePrep: this is the routing table SourcePrep competes with. The model is told, in first-party text, which built-in to use for which kind of search, and MCP tools get no position in it. SourcePrep's descriptions and instructions are the only place it can claim a slot (arc-2, arc-3, arc-4).

#### The `dispatch_agent` sub-agent

The tool is named `dispatch_agent`, shown to the user as Task, and called "the Agent tool" in the prompts (`cli.mjs:180658`). With permissions skipped, its tools are the built-ins plus MCP tools. Otherwise it gets only the read-only built-ins: no MCP tools, no Bash and no edits (`cli.mjs:194573-194586`). Its description lists the agent's tool names dynamically (`cli.mjs:193647-193662`). The sub-agent runs under a short system prompt (be concise, use absolute paths) (`cli.mjs:181875-181882`) and receives the same context entries. It returns only its final text, plus a progress line with its tool-use count, tokens and time (`cli.mjs:193673-193760`). It is read-only and needs no permission itself.

Fidelity: upstream. Quality: solid.

Effect on SourcePrep: in normal permission mode, 0.2.9 sent exactly the queries SourcePrep is best at, open-ended keyword and concept searches, to a sub-agent that could not call SourcePrep. The fact sheet says current subagents inherit MCP tools by default, which wave 2 did not re-check (arc-3).

#### Read-before-edit guard

Edit and the write tool refuse to modify an existing file unless the client has recorded a read of it newer than the file's modification time (`cli.mjs:190747-190757`, `:190986-190993`). The View tool records reads, and so does a background Haiku job that extracts file paths from Bash output (`cli.mjs:180726-180744`). Content returned by any other tool, MCP tools included, does not count. The Edit and Write prompts tell the model to view the file first (`cli.mjs:181102`, `:181721-181730`); the Write prompt still calls the tool by an older name, ReadFile (`cli.mjs:190855-190862`).

Fidelity: upstream. Quality: solid.

Effect on SourcePrep: any whole file SourcePrep returns is paid for twice when an edit follows, once in the `prep` result and again in the mandatory read. A `path:Lstart-end` citation lets the agent's read be narrow (arc-5, SUMMARY 5.1f).

#### Built-in tool output limits

Each built-in tool caps its output and tells the model how to narrow:

- Bash caps stdout and stderr at 30,000 characters each, keeping the first and last 15,000 with a lines-truncated marker between them (`cli.mjs:180705-180721`, `:181392-181411`). The tool's default timeout is 120,000 ms (`cli.mjs:181711`). The 600,000 ms maximum appears only in the input-schema description and the prompt (`:181601`, `:181421`); this review found no code that clamps a larger value. The prompt also says commands time out after 30 minutes, which is the persistent shell's own fallback (`:161930`), used only when no timeout is passed; the Bash tool always passes one. Banned first words include `curl`, `wget` and `nc`, and `cd` outside the original working directory is blocked (`cli.mjs:181646-181664`).
- View rejects files over 256 KB unless an offset or limit is given, and tells the model to use them or GrepTool (`cli.mjs:180974-180983`). The code reads the whole file; the 2,000-line default the prompt promises is not enforced (`cli.mjs:171781-171791`). Output uses `cat -n` style with six-wide line numbers. Images are resized to at most 2,000 by 2,000 pixels and 3.75 MB (`cli.mjs:181069-181082`).
- GlobTool returns at most 100 paths, sorted by modification time ascending, with a truncation note (`cli.mjs:186976-187010`).
- GrepTool runs `rg -li`, case-insensitive and file names only, sorts by modification time descending, reports how many files matched, and shows the first 100 with a note suggesting a more specific path or pattern (`cli.mjs:187012`, `:187066-187110`).
- ripgrep runs with a 10 s timeout and a 1 MB buffer. Any error, a timeout included, silently becomes an empty result, which the model sees as "no files found" (`cli.mjs:171707-171722`).
- LS walks breadth-first up to 1,000 entries, skips dotfiles and `__pycache__` but not gitignored directories, and adds a preamble suggesting narrower paths (`cli.mjs:181225-181230`, `:181321-181345`, `:181387-181391`).
- Tool errors are capped at 10,000 characters (`cli.mjs:193012-193026`).

Fidelity: upstream. Quality: solid.

Lesson for SourcePrep: SourcePrep's base budget for clients whose name contains `claude` is 50,000 characters (`src/prep/mcp/server.py:167`), above the largest built-in cap here, and its truncation marker names the section and the cap but not the parameter that would narrow the result (`server.py:1633-1641`). The built-in search also fails silently and returns names only, which is a concrete contrast SourcePrep can draw (arc-4, arc-15).

### Compaction

There is no auto-compaction in 0.2.9. The context window is hard-coded at 190,000 tokens. The footer warns at 60% use and turns red at 80%, showing the percentage left and suggesting `/compact` (`cli.mjs:192300-192314`). An API error saying the prompt is too long becomes a synthetic message rendered as the same hint (`cli.mjs:181884`, `:182220`). `/compact` sends the whole normalized history plus one user request to the main model, under a system prompt that casts it as a conversation summarizer, asking for a detailed but concise summary of what was done, what is in progress, which files are involved and what comes next. The conversation is then replaced by a synthetic user note plus the summary, with token usage zeroed except output, and the context and CLAUDE.md caches are cleared (`cli.mjs:182930-182977`, `:189289-189292`). `/clear` wipes everything.

Fidelity: upstream. Quality: partial.

Today compaction still summarises. Automatic compaction works the same way as `/compact`: the conversation history, including context that hooks added earlier, is replaced by a structured summary, and then the project-root CLAUDE.md, unscoped rules, auto memory and skill descriptions are re-injected from disk and up to five recently read or edited files are re-read (`context-window.md`, "What survives compaction"; [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md) Q17, partly answered, with the per-model thresholds still open). SessionStart hooks that match source `compact` run and add their output, up to 10,000 characters per string; PostCompact cannot inject anything (ledger: completeness/N6, client-contract/A7, client-contract/A8, client-contract/A9). OCC v2 auto-compacts at 80% and can orphan a `tool_result` from its `tool_use` when it trims (ledger: occ-portability/X13, occ-portability/new-3; see [04_OCC_ARCHITECTURE_CORE.md](04_OCC_ARCHITECTURE_CORE.md)).

Lesson for SourcePrep: a summary that replaces history keeps what was done and what comes next, not SourcePrep's structural map, so prep context is gone after compaction. That still holds in the current client, which summarises earlier hook context with the rest of the conversation. In 0.2.9 the only remedy was asking the agent to re-call `prep`; today a SessionStart hook that matches `compact` can re-inject it (arc-13, SUMMARY 5.2a).

### Models, retries, accounting and telemetry

#### Model selection, side jobs and core files from git churn

The main model comes from a Statsig dynamic config, `tengu-capable-model-config`, falling back to `claude-3-7-sonnet-20250219`, with Bedrock and Vertex variants selected by `CLAUDE_CODE_USE_BEDROCK` and `CLAUDE_CODE_USE_VERTEX` (`cli.mjs:161815-161838`). The small model is `claude-3-5-haiku-20241022`. There are no model aliases. `ANTHROPIC_MODEL` is read only for a default-model check and the welcome screen (`cli.mjs:161837`, `:172453`); whether it overrides the API model is unclear. `max_tokens` is 8,192 when the model id contains "3-5" or "haiku" and 20,000 otherwise, raised to the thinking budget plus one (`cli.mjs:182457-182461`). The thinking budget comes from keywords in the user's message: 4,000 tokens for a plain request to think, 10,000 for asking to think hard, and 31,999 for the strongest phrasings (`cli.mjs:193246-193284`). No thinking parameter is actually sent (a grep for `budget_tokens` found nothing), so only `max_tokens` grows. A Think scratchpad tool sits behind an environment flag and a Statsig gate (`cli.mjs:187262-187270`).

Haiku runs a set of side jobs at temperature 0 with at most 512 output tokens:

- classifying a Bash command's prefix, and whether it is an injection attempt, for the permission system (`cli.mjs:182232-182300`);
- extracting file paths from Bash output, which feeds the read-before-edit map (`cli.mjs:180726-180744`);
- describing a Bash command in five to ten words (`cli.mjs:181603-181625`);
- terminal titles for a new topic (`cli.mjs:182904-182918`) and titles for bug reports (`cli.mjs:182645-182650`);
- choosing five core example files from git history.

The core-file job (`cli.mjs:192040-192065`) counts how often each file was modified in the user's own commits among the last 1,000, using the user's configured git email and modification-only diffs, sorted by count. If that yields fewer than ten files, it adds the 20 most-modified files across all authors. Haiku is then asked to return exactly five filenames that are core application logic rather than generated files or dependencies; anything shorter than five lines is discarded and the job returns nothing.

Fidelity: upstream. Quality: solid.

Lesson for SourcePrep: the real client judged "core" by where people actually work. SourcePrep ranks hub files by graph centrality only. Blending churn in, with generated and vendored files filtered, would surface files people edit (arc-17, SUMMARY 5.4).

#### API retry and error mapping

The SDK client is created with no built-in retries, a timeout from `API_TIMEOUT_MS` (default 60,000 ms) and an `x-app: cli` header. A custom loop makes up to ten retries. The delay doubles from 500 ms up to a cap of 32,000 ms, or follows the `retry-after` header in seconds when present. It retries 408, 409, 429, 5xx and connection errors, obeys `x-should-retry`, and never retries an `overloaded_error`. Each retry prints a red status line and emits a telemetry event (`cli.mjs:181904-181950`). Final errors become synthetic assistant messages for a prompt that is too long, a credit balance that is too low, an invalid API key (with a hint to log in again), or a generic API error (`cli.mjs:181883-181887`, `:181987-182001`, `:182219-182226`).

Fidelity: upstream. Quality: solid.

Lesson for SourcePrep: this is the shape of the retry helper in SUMMARY 5.3, reimplemented from the documented behaviour: honour `retry-after` and `x-should-retry`, back off exponentially from 0.5 s to 32 s, and retry 408, 409, 429, 5xx and connection errors. SourcePrep today waits a linear 5 s and then 10 s on 429, with no jitter and no `Retry-After`, and does not retry 5xx (defect M14). OCC's own v2 `RateLimiter` is defective and unwired (ledger: occ-portability/X7), so the real client, not OCC, is the reference here.

#### Token and cost accounting

There is no local tokenizer. Context size is the input, cache-creation, cache-read and output tokens reported in the most recent assistant message's usage, ignoring synthetic messages (`cli.mjs:175885-175898`). Prices per million tokens are hard-coded: Sonnet at $3 input, $15 output, $3.75 cache write and $0.30 cache read; Haiku at $0.80, $4, $1 and $0.08 (`cli.mjs:181889-181896`). Costs accumulate per session (`cli.mjs:182197-182202`, `:182297-182302`), and a one-time dialog appears at $5 (`cli.mjs:193340`, `:172432`).

Fidelity: upstream. Quality: solid.

Lesson for SourcePrep: price input, output, cache-read and cache-write tokens separately from the response's usage at the call site (SUMMARY 5.3). SourcePrep's budget code is dead today: `BudgetThrottle.record_usage` and `check_budget` have no callers and token aggregation is always zero (defect M17).

#### Telemetry

An event function logs to Statsig and is disabled under CI (`cli.mjs:161862-161898`). Every event carries the model, session id, betas and an environment record (whether the directory is a git repository, platform, Node version, terminal, client version). The tool lifecycle is recorded through events for showing a permission request, granting it from config, granting it permanently or temporarily from the prompt, rejecting it, success, error (with the error text up to 2,000 characters and the input up to 200 or 1,000), cancellation and progress, each with the tool name, MCP names included (`cli.mjs:192640-192700`, `:192883-192998`). MCP events record connection success or failure with an empty payload, a found `.mcprc` with its server count, and the `mcp add`, `delete`, `list`, `get` and `start` commands (`cli.mjs:186254-186260`). API events record each query, success (input, output, cached and uncached tokens, time to first token, attempt number, stop reason), error and retry (`cli.mjs:182132-182197`, `:181937`), and a hash of the first system block (`cli.mjs:182108-182112`). There are also events for thinking, prompt, command and Bash input, cancellation and start-up.

Fidelity: upstream. Quality: solid.

Lesson for SourcePrep: the client could tell "never called" from "called and rejected" from "called and failed". SourcePrep's audit log sees only calls that reach it, so it should at least record outcome classes that line up with these: success, empty, error, deadline, not served (arc-14). The API success event's fields are the per-call telemetry list in SUMMARY 5.3.

### Drift inside the real client

The real client's prompts contradict its own code in at least six places. View promises a 2,000-line default and line truncation at 2,000 characters, and the code has neither (`cli.mjs:180977`, `:171781-171791`). Bash claims a 30-minute default timeout; the tool uses 120 s, and 30 minutes is only the shell layer's fallback, which the tool never reaches (`cli.mjs:181421`, `:181711`, `:161930`). Glob claims results sorted by modification time but sorts oldest first (`cli.mjs:171761`). Glob and Grep refer to "the Agent tool", which is named `dispatch_agent` (`cli.mjs:181200`, `:180658`). The Write prompt names a ReadFile tool; the tool is View (`cli.mjs:190859`). And the `mcp remove` help lists a scope the validator rejects (`cli.mjs:195309`, `:186115-186122`).

Fidelity: upstream. Quality: partial.

Lesson for SourcePrep: models act on descriptions, so a description that disagrees with its handler causes wrong calls. SourcePrep has the same kind of drift in its agent-facing text: this repository's CLAUDE.md points to `_write_agents_md` at `rules_generator.py:760` (it is at `:1272`) and speaks of six core tools where there are seven (ledger: completeness/N11). A test that checks numbers and tool names in descriptions against handler defaults would catch it (arc-16).

### The archive's own source, and how OCC v2 diverges from the bundle

The archive also holds OCC's first hand-written attempt. `archive/open_claude_code/src/api/client.mjs` returns a mock development-mode response whenever the API key does not start with `sk-` or `NODE_ENV` is development, and its streaming function is an empty placeholder (`client.mjs:21-23`, `:71-74`). `src/config/*` defines an app name of `open-claude`, a default model of `claude-3-7-sonnet-20250219` and OS-specific config directories (`constants.mjs:7-11`, `paths.mjs:12-24`). None of this matches the bundle, which uses `~/.claude.json`, the SDK with a retry loop, and streaming. Fidelity: OCC invention. Quality: stub. Its provenance is mixed: git attributes it to OCC's author (commit `890e354`, 2025-02-24), but it sits under Anthropic's `LICENSE.md` with a `package.json` naming an Anthropic package and author, so it should be treated as tainted.

OCC v2 differs from the bundle in ways that may reflect later Claude Code releases or may be OCC's own choices; nothing in the bundle settles which. v2 registers MCP tools under raw names with no permission gating, where 0.2.9 prefixes every name and gates every call (`v2/src/tools/registry.mjs:96-107` against `cli.mjs:186293`). v2 compacts when its chars/4 estimate reaches 80% of a 180,000-token default, or on `/compact`. The first step inside each compaction cuts every string tool result longer than 200 characters to its first 100, for results before the fifth-last user-role message; only if that is not enough does it fold all but the six newest messages into a 2,000-character digest (`v2/src/core/context-manager.mjs:11-14`, `:72-171`; `agent-loop.mjs:115-117`). 0.2.9 compacts only on request (`cli.mjs:192300-192302`). v2 declares `CLAUDE_CODE_MCP_TIMEOUT` of 30,000 ms (`v2/src/config/env.mjs:184`), which nothing reads (ledger: occ-portability/X12), where 0.2.9 uses the SDK's 60 s with no variable. Fidelity: unclear.

### 0.2.9 against the current client

The rows below set the bundle's behaviour against the documented current client. "Ledger" rows were verified in wave 2; "fact sheet" rows come from the first-wave docs reader and were not re-checked; a docs page named in the source column (`mcp.md`, `context-window.md`) was read raw for the cross-check of these documents. [03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md) has the details.

| Behaviour | 0.2.9 (about February 2025) | Current client | Source |
|---|---|---|---|
| MCP tool loading | Every tool sent with every request, after the built-ins | Deferred behind ToolSearch; tool names listed at connect; `alwaysLoad` forces a tool upfront | ledger: client-contract/A1, A2 |
| Server instructions | Stored by the SDK, never shown | Shown at session start, cut at 4,096 characters | fact sheet and this review's sessions; ledger: client-contract/A5 |
| Roots | Empty capabilities | Answers `roots/list` with the launch directory and added directories; sends `list_changed` | ledger: client-contract/A12 |
| Elicitation | None | Form and URL modes, interactive sessions only | ledger: client-contract/A24 |
| `list_changed` | Ignored; tool list memoized per session | Honoured in interactive sessions; only tools refresh in `-p` mode | ledger: client-contract/A17 |
| Call timeout | SDK default 60 s; no cancellation sent | Idle window of 300 s (network) or 1,800 s (stdio), reset by progress; background after 2 minutes | ledger: client-contract/A14, A15 |
| Reconnect | None; a failed server stays failed | Dropped HTTP/SSE retried up to 5 times; first HTTP/SSE connect up to 3 times; a call pending when an HTTP connection closed is repeated once on the new connection if the tool sets `readOnlyHint` or `idempotentHint` | ledger: client-contract/A16; `mcp.md` for the repeated call (Q3) |
| Large results | No cap on success | Text over 50,000 characters saved to a file unless `maxResultSizeChars` raises it (up to 500,000) | ledger: client-contract/A3, A4 |
| `readOnlyHint` | Ignored; any MCP call serializes the batch | Read-only calls run in parallel; a pending call may be repeated after a dropped HTTP connection (see Reconnect) | ledger: client-contract/A10; `mcp.md` (Q3) |
| `isError` content | Discarded; the model sees "undefined" | The text reaches the model as the error message; over about 11,000 characters, the first and last 5,000 are kept | `mcp.md` (Q1) |
| Sub-agent MCP access | Excluded unless permissions are skipped | Inherited from the main conversation by default | fact sheet |
| Compaction | Manual only; a summary replaces history | Automatic or manual; a structured summary replaces history, and CLAUDE.md, rules and recent files are reloaded; SessionStart with source `compact` can inject up to 10,000 characters; PostCompact cannot | `context-window.md` (Q17); ledger: completeness/N6, client-contract/A7-A9 |
| Project instructions | CLAUDE.md chain, README, directory snapshot, git status | CLAUDE.md and `.claude/rules/`; AGENTS.md only when no CLAUDE.md exists (2.1.277+) or when imported | ledger: client-contract/A22; fact sheet |
| MCP config | `~/.claude.json` (global and per-project), `.mcprc` with approval | `~/.claude.json` (local and user scopes), root `.mcp.json` (project scope, one-time approval) | fact sheet |
| MCP prompts | `/mcp__server__prompt`, arguments split on spaces | Same; server names normalised | fact sheet |

### Opportunities from part 2

The archive reader proposed eighteen opportunities. None involves porting code: the bundle is evidence of behaviour only.

arc-1. Never rely on `isError` content for actionable guidance; return recoverable conditions as `isError: false` text. Under 0.2.9, any SourcePrep error with a recovery hint (PROJECT_NOT_SERVED telling the agent to call `prep_projects`, a daemon that is down, an index that is building) is lost, and the agent learns the tool is broken. SourcePrep already does this for onboarding (`server.py:1323-1326`). Extend it to every recoverable condition with a first line the agent can act on, keep `isError: true` for real bugs, and add a contract test that no recoverable path sets `isError`. Estimated value: high. Caveats: current Claude Code does pass `isError` text to the model (Q1), so the case rests on older pinned clients and copycat clients that still behave like 0.2.9, and on guidance reading better than a failure; keep the flag honest enough for clients that count error rates, and keep error text under about 10,000 characters so the client does not cut its middle. Maps to SUMMARY 5.1h, which also asks every error to start with `ERROR (<code>):` and a one-line next step.

arc-2. Write tool descriptions that position `prep_search` against the client's named defaults. Copy the client's own bullet style for when to use a tool; name the built-ins SourcePrep replaces (use it instead of a grep tool or a search sub-agent when the question is how or where something works or what depends on X, because it returns ranked, line-cited snippets in one call); borrow the client's own reason, saving context; and state cheap, concrete triggers (first call of every task; before editing a file other files import). Keep each description under about 600 characters. The reader's 573 for `prep` is the never-served `LEGACY_TOOLS` description (`src/prep/mcp_tools.py:698`); the served `prep` description is 389 characters and `prep_audit` 553 ([06_SOURCEPREP_BASELINE.md](06_SOURCEPREP_BASELINE.md) section 1.2), so only `prep_audit` is near that limit. Estimated value: high. Caveat: directive wording in a third-party description competes with first-party prompt text the model is trained to follow, so measure the effect in the MCP audit telemetry rather than assuming it. Maps to SUMMARY 5.1c.

arc-3. Defeat the sub-agent blind spot: steer agents to call SourcePrep directly rather than through a search sub-agent. In normal permission mode 0.2.9's sub-agent had no MCP tools, while the client sent exactly SourcePrep's best queries to it. Say in the `prep` and `prep_search` descriptions and in the generated rules that the tools should be called directly because delegated sub-agents may not have them; keep default outputs small enough that "delegate to save context" does not apply; and count in the audit log how often `prep_search` follows a Task or Agent call in the same session, as a measure of missed opportunities. Estimated value: high. Caveat: later clients with subagent definitions may pass MCP tools to sub-agents, and the fact sheet says they do by default, so check against a current client before putting the claim in user-facing text. Maps to SUMMARY 5.1c and 5.2a (a `prep-explorer` agent that has the tools).

arc-4. Self-impose output caps in line with the client's own norms, with truncation notes that say how to narrow. 0.2.9 put no limit on MCP output while capping its own tools at 30,000 characters (Bash), 100 items (Glob and Grep), 1,000 entries (LS) and 10,000 characters (errors), and every truncation told the model what to change. Default `prep_search` and `prep` output to at most about 30,000 characters for Claude clients, make `_truncate_section` name the parameter to change (`max_chars`, `k`, `scope`, `working_dir`) rather than only the cap, and truncate lists head and tail where both ends matter. Estimated value: high. Caveats: modern clients have their own limit, the 50,000-character save-to-file threshold (ledger: client-contract/A4); a self-imposed cap below it is harmless, one above it gets cut without SourcePrep's hints. Wave 2 found the largest `prep` result in telemetry was 12,654 characters, so oversize is theoretical today (ledger: mcp-output/O1). Maps to SUMMARY 5.1f and the "large results" row of SUMMARY section 3, which proposes a final hard cap of about 48,000.

arc-5. Return pointers, not whole files: `path:start-end` citations, signatures and short snippets, plus an explicit next step naming the offset and limit for the client's read tool, so the read an edit requires anyway is narrow and cheap. Estimated value: high. Caveats: snippets still matter for explain and rationale questions where no edit follows; tune by intent, with LOCATE and IMPACT pointer-heavy and EXPLAIN carrying more text. Maps to SUMMARY 5.1f and the "Citations" item in 4.4: chunk spans exist but are dropped on the way out.

arc-6. Plan for permission prompts and keep the tool count small. In 0.2.9 every MCP tool needed permission, the allowlist key was the exact prefixed name per project, an un-allowlisted call simply failed in headless mode, and any MCP call serialized the batch. Offer an installer step, with the user's consent, that adds the read-only `prep` tools to the allow rules and document `--allowedTools` for headless use; keep the tool count small, since each new tool is another prompt; still set `readOnlyHint` so newer clients can parallelise; and show permission state in `prep_projects` or `prep` output when calls are rejected. Estimated value: high. Caveats: changing a user's permission config is a settings change that needs explicit consent, and later clients support server-level rules (not visible in 0.2.9). The reader wrote "the six core tools"; SourcePrep has seven, counting `prep_projects`. Maps to SUMMARY 5.2d.

arc-7. Make the handshake fast and the tool list static and independent of the daemon. Answer `initialize` without a daemon round-trip, always advertise the same tools, and when the daemon is down answer tool calls with guidance text instead of dropping tools. This matches CLAUDE.md's keep-alive notes on clients started before the daemon. Estimated value: high. Caveat: applies to stdio wiring; mcp-remote and SSE add their own reconnect behaviour. Maps to SUMMARY 5.5b ("`initialize` makes no daemon call").

arc-8. Answer within 60 s. Run every handler, including the first embedder load (3-6 s), cold index loads and LLM-backed paths, under an internal deadline of about 45 s; on the deadline return the best partial result with a "still warming, retry in N s" line, and log deadline hits in the audit telemetry. Estimated value: medium. Caveat: newer clients make timeouts configurable and much longer; 60 s is a safe floor, not a target. Maps to SUMMARY 5.1e.

arc-9. Emit plain text blocks only in tool results, with no annotations and no embedded resource blocks. 0.2.9 forwarded non-image blocks to the Messages API unchanged, extra fields included. SourcePrep's tool results already emit bare text (`server.py:4980`); lock that in with a test, and keep `annotations` confined to `resources/list` (`server.py:3494`). Estimated value: medium. Caveat: whether the API rejects those extra fields was not verified; this is defensive. Related to defect M8, where two prompts embed resource blocks in prompt messages.

arc-10. Position `prep` as the curated replacement for the client's raw context snapshot, and label staleness the same way the client does: a "snapshot as of <index time>; call X for fresh" line, so the model knows how much to trust it. Keep SourcePrep's managed CLAUDE.md block short and pointer-like, and never write SourcePrep content into README. Estimated value: medium. Caveat: the current client no longer injects README or a directory snapshot in the same way, which this bundle cannot show; the staleness label holds regardless. Maps to defect M23 and fix-first #14 (freshness in the response header).

arc-11. Keep tool descriptions and schemas byte-stable across sessions to protect prompt caching; put dynamic data in results, never in descriptions. Estimated value: medium. Caveat: that tools sit ahead of the system prompt in the cache prefix comes from API knowledge, not this file, which only shows tools sent alongside cached system blocks. Maps to the "text limits" row of SUMMARY section 3.

arc-12. Ship MCP prompts as user entry points such as `/mcp__prep__orient`, impact-before-edit and explain-module. A prompt's messages arrive as a user turn, which the model weighs more than a tool description, so this routes around the model's preference for built-in search. Estimated value: medium. Caveat: arguments are split on spaces, so keep them single-token or use one trailing free-text argument. Maps to SUMMARY 5.1g, after M8 is fixed.

arc-13. Re-anchor after compaction. Add "call again after compaction or a long gap" to the `prep` description, and consider a digest mode for `prep` (task-scoped, about 2,000 characters) cheap enough to re-call right after. Estimated value: medium. Caveat: later clients let a SessionStart hook with source `compact` inject context, which is the better hook point (ledger: completeness/N6). Maps to SUMMARY 5.2a.

arc-14. Mirror the client's tool-lifecycle telemetry in the MCP audit log. Record server-side outcome classes (success, empty, error, deadline, not served) so `tools/dogfood_report.py` can tell "agent never called" from "called and failed" from "called and empty", and optionally ask users to share client-side permission rejections. Estimated value: medium. Caveat: client-side events such as permission rejections are invisible to the server; only server-side analogues can be logged. Related to defect M1 and fix-first #6, which add the client version to the same rows.

arc-15. Lean on SourcePrep's concrete advantages over the built-in search, and never fail silently. In 0.2.9 the built-in grep returned file names only, case-insensitive, sorted by modification time and capped at 100; ripgrep failures and timeouts became "no files found"; Glob was capped at 100 and sorted oldest first; and the default loop was grep, then read. SourcePrep should stress line-level, relevance-ranked, cited hits in one call, and explain every empty result (no match in the indexed scope X, index age Y). Estimated value: medium. Caveat: the current client's grep supports a content mode with line numbers, so check before using any of this in marketing. Related to the empty `Error:` item in SUMMARY 4.4.

arc-16. Test that description claims match handler constants. Extract numbers and tool names from SourcePrep's MCP descriptions and generated text and check them against handler defaults (`max_chars` 12,000, `k` 5, `max_hops` 1) and the real tool list. Estimated value: medium. Caveat: pulling numbers out of prose is heuristic, so keep an allowlist of the phrases checked. Maps to SUMMARY 5.5b, which already asks that annotations match handler behaviour.

arc-17. Use git churn as a hub-ranking signal, as the client's core-file job did: blend modification counts, with generated and vendored files filtered out, into centrality. It suits `prep`'s focus areas and the role projection. Estimated value: low. Caveat: needs git history; squash-merge repositories and shallow clones give weak signals. Maps to SUMMARY 5.4.

arc-18. Keep stdio stdout pure JSON-RPC and write short, greppable start-up diagnostics (daemon URL, project resolution, version) to stderr, because clients persist each stdio server's stderr per working directory and users debug from those logs. Estimated value: low. Caveat: stdio only; SSE and mcp-remote paths log elsewhere. Related to SUMMARY 5.2c (`prep doctor`).

## Part 3: release engineering

Everything in OCC's release pipeline is OCC's own design; none of it is a Claude Code mechanism. Its purpose is to notice each new upstream Claude Code release, recover and diff the new bundle, and publish a new OCC build only after a chain of gates passes. The decompilation half is off-limits to SourcePrep. The release-gating half is some of the best-made code in the repository, and most of it is generic release engineering under OCC's MIT licence with no Anthropic content.

### The pipeline in order

`.github/workflows/nightly.yml` is one sequential GitHub Actions job on a 03:00 UTC cron plus manual dispatch (`nightly.yml:3-4`), serialized in a concurrency group with `cancel-in-progress: false` (`:19-21`). Its steps, all after the first gated on the detect step having found work:

1. Detect the upstream version and select an immutable candidate (`:35-62`).
2. Install locked dependencies with `npm ci --ignore-scripts` (`:63-66`).
3. Regression, security and syntax gates (`:67-75`): `node --test` over `scripts/test/*.test.mjs`, `npm test` in `v2`, `npm audit --audit-level=high` in `v2`, `node --check` on every `.mjs` under `v2/src`, and a smoke run of `optimize status`.
4. Verify skills and the native plugin (`:76-81`): install `@anthropic-ai/claude-code@2.1.283` with `--ignore-scripts`, run its `install.cjs`, then run `scripts/plugin-e2e.mjs`.
5. Recover and validate both upstream sources (`:82-91`): `decompile-and-diff.mjs`, then `validate-decompile-diff.mjs`, then `format-diff-summary.py`.
6. AI analysis, which must succeed: `scripts/analyze-discoveries.sh` runs `ai-discovery.mjs` against OpenRouter with `openai/gpt-4.1-mini` (`:92-103`).
7. Record capability proposals (`:104-106`).
8. Pack and exercise the installed artifact (`:107-116`): `npm pack`, `package-e2e.mjs` on the tarball, then `release-receipt.mjs`.
9. Live provider tool roundtrip on the packed artifact (`:117-123`).
10. Publish the exact tested tarball and verify registry integrity (`:124-132`).
11. Verify a fresh install from npm by re-running `package-e2e.mjs` against the published version (`:133-137`).
12. Publish a GitHub release with the evidence files (`:138-153`).
13. Advance the upstream checkpoint, only after publication (`:154-177`).

Evidence artifacts upload with `if: always()`, and a second job reports failures (`:178-199`). `git log --stat -6` on OCC's main branch shows the nightly bot committing only the two version-marker files.

### Upstream release detection

The workflow refuses to run off main, reads the latest upstream version with `npm view @anthropic-ai/claude-code version`, reads the last validated version from `scripts/last-decompiled-claude-version.txt`, checks both against a strict `x.y.z` pattern, and when they match emits `run=false` with an explicit line in the step summary, unless a manual dispatch sets the `force_release` input (`nightly.yml:6-10`, `:35-62`). The nightly version is `BASE-nightly.YYYYMMDD.RUN_NUMBER`, and the version bump is never committed: it is restored before the checkpoint commit (`:161`). Fidelity: OCC invention. Quality: solid.

An older script, `scripts/check-claude-release.sh`, holds a better rule that the workflow no longer calls. It keeps two markers, last-known (`:16`) and last-decompiled (`:17`), and reports "nothing to do" only when the registry version equals both (`:51`). A missing or lagging validated marker forces one repair run even when upstream has not moved, so an earlier false-green run heals itself. Its exit codes are 0 for a new version (which it prints), 1 for none and 2 for a fetch or parse error, and it parses the registry JSON with `python3` (`:40`). Only a regression test with a fake `curl` exercises it now (`scripts/test/decompiler.test.mjs:137-151`). The verifier found one bug: the last-known marker is whitespace-stripped (`:23`) but the last-decompiled marker is not (`:31`), so a trailing space or carriage return in the success marker would make the job fire every night (ledger: occ-portability/X4). Fidelity: OCC invention. Quality: partial.

Lesson for SourcePrep: the "seen" and "validated" markers, with the validated one written last, are the core of the compatibility watch in SUMMARY 5.5d, where the seen marker advances once the review issue exists and the validated marker only after the harness fixtures have been re-recorded for that version and the issue is closed (rel-1, rel-12). The decompile purpose is left out entirely.

### Source acquisition without install or execution

`scripts/upstream-source.mjs` fetches registry metadata for the exact version and rejects a mismatched name or version. It refuses any tarball URL that is not on `https://registry.npmjs.org` or that carries credentials, disables redirects, and streams with byte caps (256 MiB archive, 512 MiB binary, 128 MiB source) (`:13-19`, `:114-127`). It verifies npm's SHA-512 SRI value with a constant-time compare (`:107-113`), lists tar members and rejects unsafe or duplicate paths, re-checks package identity inside the tarball, and reads single members into memory with `tar -xOzf` so nothing is extracted or run (`:128-154`). It returns a provenance record with the tarball URL, integrity, tarball SHA-256, binary SHA-256 and packaging kind (`:156-179`). Tests: `scripts/test/decompiler.test.mjs:152-170`; docs: `docs/nightly-decompilation.md:9-20`.

For native packages, the same file's `extractBunSources` (`:45-105`) resolves the pinned linux-x64 optional dependency, walks the ELF section table to exactly one `.bun` section, validates the Bun trailer, byte count, 52-byte module records and entry point, and returns the embedded JavaScript modules plus an inventory of non-executable assets. Every offset is bounds-checked, and unknown layouts, bytecode-only modules and duplicate or traversal names all throw. It is Linux x64 only, cites Bun's MIT source for the format, and is tested with a synthetic ELF fixture and 15 corruption cases (`decompiler.test.mjs:17-64`).

Fidelity: OCC invention. Quality: solid.

Lesson for SourcePrep: the verifier split the file in two (ledger: occ-portability/X5). `verifyIntegrity` and `fetchBytes` are clean and generic: a single `sha512-<base64>` token, length-checked and compared in constant time, and a fetch pinned to one origin with no user info, no redirects, a 180 s timeout and a streamed size cap. Two minor gaps: no check for a null response body, and multi-hash SRI strings are rejected, which fails closed. They are about 20 lines and useful anywhere SourcePrep downloads models or binaries. `extractBunSources` exists only to pull Claude Code's embedded source out of the native binary; it is do-not-touch, and SourcePrep has no legitimate use for it.

### Parse-only validation of untrusted source

Recovered sources are piped as JSON to a child Node process that only constructs `vm.SourceTextModule` or `vm.Script` objects: it never links, imports or evaluates them (`scripts/validate-source.mjs:1-16`). The parent requires a valid result with a module count equal to the number of sources (`scripts/decompile-and-diff.mjs:57-64`). A test plants a file-writing import in the source and asserts the marker file is never created (`decompiler.test.mjs:93-99`, `:179-185`). It needs Node 24, because upstream code uses `using` declarations. Fidelity: OCC invention. Quality: solid. Nothing for SourcePrep to take; it serves the decompile path.

### The ruDevolution diff

ruDevolution is OCC's author's separate "AI-powered JavaScript decompiler", vendored as a git submodule (`.gitmodules:1-3`, pinned `53af4c0`) and called through its npm entry points (`scripts/decompile-and-diff.mjs:16-32`). The pipeline uses it only as a Node keyword classifier, with its Rust path off, that sorts source fragments into named categories and emits a SHA-256 witness chain; OCC re-verifies the witness against the input and every output hash. The diff compares per-category content hashes and lexical function and class counts between two versions, and both versions must succeed (`decompile-and-diff.mjs:44-106`). Outputs are `decompiled.json`, `manifest.json`, `witness.json` and `diff.json`. The docs disclaim identifier recovery and semantic equivalence (`docs/nightly-decompilation.md:30-42`), and the signal is weak: the recorded validation run shows 46 of 47 categories changed between adjacent releases (`:82-89`; `README.md:398-411`). The submodule is not initialised in this checkout, so its licence and witness format could not be read. Fidelity: OCC invention. Quality: partial.

Lesson for SourcePrep: a lexical diff of a minified bundle says almost nothing about behaviour. A recorded-handshake diff from the real client says much more (rel-3).

### The evidence schema gate

`validateDiff` (`scripts/validate-decompile-diff.mjs:6-25`) rejects anything that is not schema version 1, status complete, and the right package and versions, and then cross-checks internal consistency: source modules equal processed modules, witness chains equal source modules, at least three witness records per module, graph modules equal sources plus assets, source bytes match the metrics, tarball and manifest hashes are 64 hex characters, a binary hash is present for native packaging, an SRI value is present, and every list's length equals its summary counter. Every downstream consumer (the formatter, the AI step, the proposals step) calls it first (`scripts/ai-discovery.mjs:6`, `scripts/auto-update-capabilities.mjs:9`, `scripts/format-diff-summary.py:14-15`). Tests: `decompiler.test.mjs:100-112`. Fidelity: OCC invention. Quality: solid.

Lesson for SourcePrep: the pattern, a version-bound evidence document whose counts must agree with its lists, fits SourcePrep's release receipts and recorded client-handshake fixtures, reimplemented with pydantic.

### The hard-gated AI discovery step

`scripts/ai-discovery.mjs` makes a single LLM call to an OpenRouter-compatible or Anthropic endpoint (`:5-41`). It validates the evidence before any network call; requires an https base URL with no credentials, query or fragment (`:11`); uses `redirect: "error"`, a 90 s timeout (`:18`) and `max_tokens` 2,048. Its prompt tells the model the report is untrusted data, that counts cannot identify capabilities, and to keep measurements apart from hypotheses (`:13`). The diff JSON is cut at 24,000 characters, which can cut mid-JSON. It rejects a non-OK HTTP response without reading the body, malformed JSON, empty text, any stop reason other than `stop` or `end_turn` (`:26`), and any response that contains the API key (`:27`). The command-line entry prints one sanitized error and exits 3 (`:37-39`). The workflow makes success mandatory (`nightly.yml:92-103`), so a provider outage blocks the release.

The verifier added three gaps (ledger: occ-portability/X6): `response.json()` has no size cap (`:23`); the base-URL host is not allowlisted, so the key goes to any https host set in the environment; and the prompt-injection defence is advisory prompt text only. Fidelity: OCC invention. Quality: solid as a hardening checklist; the value of the call itself is low, because its input is only counts and hashes.

Lesson for SourcePrep: the response checks belong in SourcePrep's enrichment client, reimplemented without the decompile coupling (rel-11). Making an LLM step a hard gate is the wrong choice for a watcher (rel-1).

### Capability proposals, and the predecessor OCC removed

`scripts/auto-update-capabilities.mjs` maps added, removed and changed categories to proposal records and always returns `applied: false` and an empty `updates` list. When there is at least one proposal it also sets `implementationBlocked: true` with a fixed reason; with none, the status is `no_changes` (`:8-19`). The JSON is attached to the GitHub release and kept 90 days as a workflow artifact (`nightly.yml:104-106`, `:146-151`, `:178-188`). There is no automated review step, issue or pull request; the stated rule is that implementing a capability needs a concrete behavioural spec, provenance and new tests (`README.md:445`; ADR-004:16; `scripts/test/ai-update.test.mjs:10`). As a guard it is solid. As a feature-discovery mechanism it is a stub.

Before commit `0f17b78` (2026-10-11) the same script was 426 lines. It gave Claude Sonnet only upstream metric deltas plus the current v2 file (cut to 8,000 characters), asked it to add the most probable new capabilities or TODO stubs, wrote the result into `v2/src`, ran the tests, opened a pull request and requested auto-merge; AI analysis could be skipped with a `skip_ai_analysis` input (`git show 0f17b78^:scripts/auto-update-capabilities.mjs`, lines 1-25 and 233-264; `git show 0f17b78^:.github/workflows/nightly.yml`, lines 14 and 402-541). Two bot commits that touched `v2/src/core/providers.mjs` (`2c1ef6b`, `aad54a5`) remain in the object store but are not ancestors of HEAD, and no "nightly sync" markers remain in `v2/src`. ADR-004 removed all of it (`ADR-004:8`, `:16`), and a workflow test now asserts that `continue-on-error` and `skip_ai_analysis` never reappear (`decompiler.test.mjs:129-130`). Fidelity: OCC invention. Quality: stub (the removed version).

Lesson for SourcePrep: an LLM guessing implementations from structural deltas and merging them automatically was tried and withdrawn. SourcePrep outputs that change agent behaviour should stay proposals until a spec and a test exist (rel-10).

### Packed-artifact e2e against a mock provider

`scripts/package-e2e.mjs` installs the exact tarball, or a registry spec, into a temporary directory with an isolated `HOME`, an empty npmrc, `--ignore-scripts` and a fresh cache per attempt (`:14-20`, `:50-94`). It checks that the installed name and version equal the packed metadata and the `--version` output. It imports the shipped modules, not the workspace files, to exercise Read's `allow_large`, the refusal of invalid UTF-8 and hook-failure blocking. It then runs the CLI against a local HTTP server that speaks both Anthropic SSE and OpenAI chat completions (`:96-209`). The mock asserts the exact path, method and auth header (`:103-106`), an OpenAI non-streaming tool-call round trip (`:116-141`), and a streaming `tool_use`/`tool_result` round trip in which the second request must carry the real tool result with a random UUID marker (`:143-165`). A 401 and a missing key must both exit non-zero (`:183-190`). Assertion errors raised inside the mock server are captured and re-thrown (`:166-170`, `:177`).

The verifier confirmed it is strict and well built, and noted it tests OCC's own CLI, not the real `claude`, has no `count_tokens` endpoint, and isolates `HOME` but not `CLAUDE_CONFIG_DIR` (ledger: occ-portability/X2). Fidelity: OCC invention. Quality: solid.

Lesson for SourcePrep: "install the artifact you built, then test the installed copy" is the release-side counterpart of the real-client harness. For SourcePrep that means starting the bundled sidecar, sending an MCP `initialize` and making one `prep` round trip on a fixture repository (rel-4).

### Live provider roundtrip

`scripts/live-package-e2e.mjs` installs the tarball in a temporary `HOME` and runs the CLI with only the Read tool allowed, at most four turns and stream-JSON output, against a real provider through OpenRouter. It passes only if a Read result event contains a fresh random UUID fixture and the final assistant text equals it. Provider error text is never printed (`:7-28`; `nightly.yml:117-123`). Fidelity: OCC invention. Quality: solid.

### The release receipt

`scripts/release-receipt.mjs` reads the `npm pack` JSON, validates the package name, a 40-hex commit and a filename with no path, recomputes the tarball's SHA-512 and compares it with the pack metadata, then prints a receipt with schema version, source commit, package, version, filename, integrity, SHA-256, a `gates` list and capability updates (`:1-15`). The receipt is written in step 8 and attached to the GitHub release in step 12 (`nightly.yml:107-116`, `:146-151`).

The `gates` list is a hard-coded array of seven names (`release-receipt.mjs:14`): unit tests, decompiler regression tests, AI error regression tests, dependency audit, syntax, installed CLI tool roundtrip and auth failure exit. The script checks none of them; it verifies only the artifact's integrity (ledger: occ-portability/X3, occ-portability/new-5). Reading the workflow shows what that means in practice. On the nightly path, every listed gate did run before the receipt step, in the same fail-fast job (step 3 runs the tests, the audit and the syntax check; step 8 runs the package e2e just before the receipt), so on that path the list happens to be true by position. Nothing in the receipt would notice if the workflow were reordered or the script run anywhere else; it would print the same seven names. The list also omits gates that did run (the plugin e2e in step 4, the decompile validation, the AI step) and gates that run after it and before the receipt is published (the live roundtrip, registry verification and the fresh install). SUMMARY section 6 describes the receipts as listing "gates that never ran"; the accurate statement is that the gate list is a claim the receipt does not verify, true today only because of where the step sits.

Fidelity: OCC invention. Quality: partial.

Lesson for SourcePrep: a receipt is worth having, but its gate list must be built from real step outcomes (job conclusions), not a constant (rel-4, SUMMARY 5.5e).

### Publishing the exact tested artifact

`scripts/publish-verified.mjs` allows only the `latest` or `nightly` tags. It re-hashes the artifact and refuses if it differs from the pack metadata before contacting npm, checks whether the version already exists so a re-run is idempotent, and publishes the file itself with `--ignore-scripts`. It then polls the registry up to 60 times at 5 s intervals until the version is visible and its `dist.integrity` equals the tested hash, repairs and re-verifies the dist-tag, and throws an error saying the checkpoint must not advance if the version never becomes visible (`:6-45`; tests `scripts/test/publication.test.mjs:9-23`). It uses a long-lived `NPM_TOKEN` rather than trusted publishing, which ADR-004:24 acknowledges.

The verifier noted that the first registry lookup uses `redirect: "error"` but the dist-tag fetches do not, and that the package name is hard-coded (ledger: occ-portability/X3). Fidelity: OCC invention. Quality: solid.

Lesson for SourcePrep: the integrity and idempotent-publish logic ports to PyPI by comparing the SHA-256 digests in the PyPI JSON API with the built wheels (rel-5).

### Registry propagation retry

`scripts/registry-install.mjs` wraps an install attempt and retries only when installing from the registry and stderr has a line matching npm's `ETARGET` or `E404`, within a 5-minute budget at 5 s intervals with each attempt capped at 90 s (`:1-21`). Authentication, integrity and DNS errors, thrown exceptions and local tarball failures are never retried. The clock and sleep are injected, so the tests run instantly (`scripts/test/registry-install.test.mjs:9-54`). It was added after a real nightly published successfully and then failed on an immediate install (ADR-005:22; `nightly.yml:133-137`). Fidelity: OCC invention. Quality: solid. 21 lines, MIT, no Anthropic content.

### Advancing the checkpoint

The last step restores the version bump, fetches and detaches onto `origin/main`, re-reads the marker and refuses if it is neither the previous nor the new version (a concurrent advance), writes both marker files, commits them as `github-actions[bot]` and pushes to main (`nightly.yml:154-177`). Any earlier failure leaves the markers untouched, so the next run retries. The last six commits on main are exactly these two-file commits (`af6386b`, `e7e12e1`, `577f775`, `6e91c7c`, `d667291`, `83d62a3`), recording upstream 2.1.318 through 2.1.326 between 2026-11-06 and 2026-11-17. The cost is a `contents: write` token with persisted credentials pushing straight to main (`:16-18`, `:27-30`), and one commit per upstream release (`docs/nightly-decompilation.md:51-56`). Fidelity: OCC invention. Quality: solid.

### Failure reporting

A second job with `needs: release` and `if: failure()` opens a GitHub issue naming the run URL and stating that no success should be inferred from a partial run (`nightly.yml:189-199`). It always opens a new issue; the de-duplication by label that ADR-003 describes is not implemented (`ADR-003:136-141`). Fidelity: OCC invention. Quality: partial.

### Workflow-order self-test

A unit test reads `nightly.yml` as text and asserts that nine gate strings appear in strictly increasing order (decompile, validate, AI, proposals, package e2e, publish, fresh install, GitHub release, checkpoint), that `continue-on-error` and `skip_ai_analysis` are absent, that the release targets `$GITHUB_SHA`, and that the failure job exists (`scripts/test/decompiler.test.mjs:117-136`). It runs on every pull request through `verify.yml:19` and `decompiler-tests.yml:28`. Fidelity: OCC invention. Quality: solid.

Lesson for SourcePrep: a cheap guard against a later edit that silently reorders or skips a gate (rel-6).

### Release authorization records

Three JSON files dated 2026-10-11 (`docs/release-authorization-20261011.json:1-22`, `-skills.json:1-18`, `-upstream.json:1-15`) record the user's verbatim instruction, the authorized actions, constraints and exclusions, the version, and in one case the executor identity and the public changelog URL used as source evidence. Their schemas differ, and no script, workflow or test reads them, so they document consent for an agent-run release but gate nothing. The executor and credential binding they name ("ruOS", also in ADR-004:14) is not explained anywhere in the repository. Fidelity: OCC invention. Quality: stub.

### Contract tests sourced from the public changelog

ADR-006 names the public changelog entries 2.1.295 and 2.1.296 as the behavioural spec and lists the contracts, and `scripts/test/upstream-*.test.mjs` pin them on OCC's own modules (`ADR-006:6-21`; `README.md:95-113`):

- Hook exit 2 always vetoes; other failures block only with `onFailure: "block"`; typed command timeouts are in seconds; malformed decision JSON fails closed (`upstream-hooks.test.mjs:10-70`).
- `continue: false` denies the tool, but the model's turn continues with an `is_error` result.
- PostToolUse `updatedMCPToolOutput` replaces output only for `mcp__` tools (`v2/src/hooks/engine.mjs:31-32`).
- Read defaults to 2,000 lines with an `allow_large` opt-in and ceilings of 16 MiB and 100,000 lines (`upstream-read.test.mjs:15-56`).
- Edits refuse invalid UTF-8 and preserve a BOM and CRLF line endings (`upstream-encoding.test.mjs:20-73`).
- `maxTurns` bounds model requests, tool continuations included, and child agents get the parent-intersected tool set (`upstream-integration.test.mjs:11-56`).

The same behaviours are re-checked through the installed package (`scripts/package-e2e.mjs:76-94`). The weakness is traceability: no test cites a changelog entry, the changelog text is not stored in the repository (only its URL, in `docs/release-authorization-20261011-upstream.json:14`), and the subagent limits come from OCC's issue 17, not upstream. Fidelity: mirrors upstream, by assertion. Quality: partial.

Lesson for SourcePrep: this is the model for the client-contract suite in SUMMARY 5.5b, improved by making each test name the docs URL or changelog version it pins (rel-2).

### The real pinned client in CI

Covered under part 1's plugin e2e harness. CI installs `@anthropic-ai/claude-code@2.1.283` and runs its `install.cjs` (`nightly.yml:76-81`, `verify.yml:24-28`), then drives it with telemetry and non-essential traffic disabled (`scripts/plugin-e2e.mjs:16`). ADR-005:14-16 notes that the mock transport is not live inference. This path does execute upstream code in CI, unlike the decompile path, but only as ordinary product use of the published CLI. Fidelity: OCC invention. Quality: solid.

### A stale ADR left "Accepted"

ADR-003 still describes a four-phase pipeline with optional AI analysis, `grep`/`cut` JSON parsing, a 903-test threshold, a Claude Sonnet model and no npm publishing (`docs/adr/ADR-003-nightly-verified-release-pipeline.md:3`, `:21-25`, `:99-106`, `:119-126`, `:200`). The live workflow and ADR-004 contradict every one of those points (`ADR-004:12-16`, `:30`; `check-claude-release.sh:40` uses `python3`), yet ADR-003 carries no "superseded" marker; ADR-004 only says older completion labels are historical. Fidelity: OCC invention. Quality: partial.

Lesson for SourcePrep: SourcePrep served ADR-003 as the top answer about OCC's pipeline (see the dogfood notes). Detecting supersession in the docs-grounding stage and ranking superseded docs below code is rel-17.

### The release-verification skill

`skills/occ-verify-release/SKILL.md:1-14` is a seven-step evidence checklist: resolve the version and commit; compare the tarball's SHA-512 with npm and the receipt; install in isolation with scripts disabled; optionally run the live test; inspect every gate's conclusion; report gaps separately; never publish without authorization. It ships through `npx skills` and through the native plugin, whose manifests are validated with `claude plugin validate --strict` in CI (`scripts/plugin-e2e.mjs:43-44`). The plugin installs instructions only (ADR-005:8-9). Fidelity: OCC invention. Quality: solid.

Lesson for SourcePrep: a "verify SourcePrep install" and "diagnose MCP connection" skill pair in a plugin, next to a `prep doctor` command (rel-14, SUMMARY 5.2c).

### The test-count claim

OCC's README advertises 1,008 unit tests (`README.md:122`, and a "tests-1008 passing" badge at `:12`; `v2/README.md` says the same). The verifier counted what that number is (ledger: occ-portability/TESTS). `v2/test/test.mjs` is a single 2,250-line script with no `test()` or `it()` calls. A custom assert helper increments a pass counter (`test.mjs:43-51`) and the script prints a total at the end (`:2243`). There are 617 static assertion call sites (155 `assert`, 317 `assertEqual`, 125 `assertIncludes` and 24 `assertType`, minus the four helper definitions) across 60 `section()` blocks. Loops multiply them at run time: 25 expected tools (`:86`), about 25 tools times three (`:90-94`), 38 commands times three (`:663`) and the 104 environment-schema keys times two (`:1840`). That adds about 413 executions, for roughly 1,030, so 1,008 is plausible as a count of executed assertions, not of tests. About 208 of those only check that an environment-schema entry has a description and a type. Separately, `scripts/test/*.mjs` holds 78 `node:test` `test()` call sites with 214 assert calls across 11 files; one of those call sites sits in a loop over the 15 ELF corruption cases, so more cases execute than appear. ADR-004 records yet another figure, "Script regression suite: 40 passed" (`docs/adr/ADR-004-verified-npm-publication.md:28`), from an earlier state of the same directory. Nothing was run, so the exact figure is unverified. SourcePrep's own summary of OCC's README noticed that its test counts disagree (991, 903+ and 1,581 appear in different places; see the dogfood notes).

Lesson for SourcePrep: report counts with their unit. "1,008 assertions" and "78 tests" are both honest; "1,008 unit tests" is not.

### Provenance zones

The release reader also mapped what in OCC may be used. In short: `archive/open_claude_code/cli.mjs` (195,367 lines; header states it is a product under Anthropic's Commercial Terms), its `package.json` (name `@anthropic-ai/claude-code` 0.2.9, repository `anthropics/claude-cli-internal`), `LICENSE.md` and `assets/claude-code-0.2.9.tgz` (424 members) are Anthropic proprietary and must not be copied, quoted, used as fixtures or fed to code generation. CI-recovered source for newer versions lives only under `/tmp` and is never committed or uploaded (`docs/nightly-decompilation.md:58-61`). The vendored `@anthropic-ai/sdk` 0.36.3 (MIT), the ripgrep binaries (Unlicense or MIT) and `yoga.wasm` (no licence file beside it) are third-party and should come from their real upstreams. `v2/` (9,963 lines of `.mjs` under `v2/src`, 12,213 with the test script), `scripts/`, `.github/`, `docs/`, `skills/` and `.claude-plugin/` are MIT, but `v2/src/index.mjs:6` declares a decompilation basis for all of `v2/src`, and the README calls the same code both "reverse engineered" and "clean-room" (ledger: occ-portability/PROV, occ-portability/new-1). A mechanical probe found none of 1,045 long `v2/src` fragments verbatim in the 0.2.9 bundle, which is weak evidence because v2 was modelled on 2.1.91. [02_PROVENANCE.md](02_PROVENANCE.md) has the full analysis and the rules that follow from it.

### SourcePrep's own release workflows

The release reader compared OCC's pipeline with SourcePrep's and reported problems in `.github/workflows/release.yml`. SUMMARY section 5.5e marks them as not re-verified. They were checked for this document by reading the workflow at `24e7bac9`; nothing was run.

`release.yml` (195 lines) runs on `app-v*` tag pushes and manual dispatch. It has one job, `build-and-release` (`:19`), on a matrix of `macos-14` and `windows-latest`; the Linux entry is commented out (`:32-35`). The job builds the engine wheel, installs Python dependencies, builds the sidecar and installs the frontend dependencies, then runs `tauri-apps/tauri-action`, which builds, signs and creates a draft GitHub release with updater JSON (`:109-149`). Apart from a one-line import check of the engine wheel (`:77`), there is no test step before that action.

The reported issues, as found:

- `cancel-in-progress: true` (`:10-12`). Confirmed. The group key includes the ref, so two different tags do not cancel each other, but a second run for the same ref, such as a re-pushed tag or two manual dispatches from one branch, cancels the first one in the middle of signing or uploading.
- An undefined `needs.get-version` output (`:132`). Confirmed. The release body interpolates `needs.get-version.outputs.previous_tag`, but no `get-version` job exists in the file and `build-and-release` declares no `needs`, so the expression has nothing to resolve and the compare link cannot contain a real previous tag. Whether GitHub renders it empty or rejects the expression was not tested.
- A `CHANGELOG.md` link at the repository root (`:134`). Confirmed. No root `CHANGELOG.md` is tracked; the only tracked changelogs are `packages/vscode/CHANGELOG.md`, `public/sourceprep-mcp/CHANGELOG.md` and a Phase 14 template.
- Smoke checks that only warn (`:151-195`). Partly confirmed. Both smoke steps run after the draft release has been created. On macOS a missing app bundle fails the step, but a missing sidecar only prints a warning. On Windows no condition fails the step: a missing installer prints a warning and the sidecar check prints nothing when absent.

Reading the paths also raised two further points, neither run nor confirmed. The macOS build passes `--target aarch64-apple-darwin` (`:28`), and by Cargo's convention a build with an explicit target writes to `target/aarch64-apple-darwin/release/`, while the macOS smoke step looks under `src-tauri/target/release/bundle/macos/`. If Tauri follows that convention here, the smoke step would never find the bundle and would fail every macOS run after the draft release already exists. And the Windows MSI path contains `target/release/release/bundle/msi`, with "release" twice.

`engine-wheels.yml` tests each wheel by installing it and importing `prep_engine` (`:126-135`), then publishes to PyPI once the build, sdist and test jobs pass (`:139-166`). Nothing checks what landed on PyPI afterwards. The publish job already requests `id-token: write` in a `pypi` environment (`:143-147`), the setup PyPI trusted publishing uses, where OCC still publishes with a long-lived `NPM_TOKEN`. See rel-4 and rel-5.

### Portable pieces and port verdicts

The release-side utilities are OCC-authored MIT with no Anthropic content, apart from the decompile-specific code. The verifier's practical verdict for most of them was to reimplement, because they are short and SourcePrep needs Python versions anyway.

| Piece | Location | Verdict |
|---|---|---|
| Registry propagation retry with injected clock and sleep | `scripts/registry-install.mjs:1-21` (tests `registry-install.test.mjs:1-54`) | Port with MIT notice or reimplement; for PyPI, match pip's "no matching distribution" text narrowly (X3). |
| Publish the exact tested artifact, verify registry integrity | `scripts/publish-verified.mjs:6-45` | npm-specific; reimplement for PyPI by comparing SHA-256 digests (X3). |
| Release receipt | `scripts/release-receipt.mjs:1-15` | Port the shape; build gates from real outcomes, never a constant (X3, new-5). |
| `verifyIntegrity` and `fetchBytes` | `scripts/upstream-source.mjs:107-127` | Port these two only, or reimplement; never `extractBunSources` (X5). |
| Hardened single-shot LLM call | `scripts/ai-discovery.mjs:5-29` (tests `ai-update.test.mjs:11-16`) | Reimplement the checklist in SourcePrep's LLM client (X6). |
| Workflow-order test | `scripts/test/decompiler.test.mjs:117-136` | Rewrite as a pytest over SourcePrep's workflows. |
| Two-marker upstream watcher | `scripts/check-claude-release.sh:22-57` (test `decompiler.test.mjs:137-151`) | Reimplement from description, without the decompile purpose (X4). |
| Hermetic real-CLI harness | `scripts/plugin-e2e.mjs:16-26`, `:52-76` | Reimplement in Python; pin the client version (X1). |
| Installed-artifact e2e and dual-protocol mock provider | `scripts/package-e2e.mjs:14-39`, `:99-171` | Use as a pattern; the wire formats are public API shapes (X2). |
| Evidence self-consistency validator | `scripts/validate-decompile-diff.mjs:6-25` | Reimplement with pydantic for receipts and handshake fixtures. |

### Opportunities from part 3

Seventeen opportunities, in the reader's order.

rel-1. Watch the public changelogs for client changes, with no decompilation. A scheduled workflow fetches the public Claude Code `CHANGELOG.md` and the npm version, compares them with a checked-in checkpoint, extracts the new version sections, filters lines for MCP-relevant terms (MCP, tool, hook, PostToolUse, output limit, timeout, SSE, OAuth, plugin, skill, CLAUDE.md, AGENTS.md, permissions, subagent), and opens one review issue quoting the matched lines with links. Reuse OCC's seen-versus-validated markers so a failed run retries, the 0/1/2 exit protocol, a serialized concurrency group, a concurrent-advance guard, an `if: failure()` issue job, and a proposals-only output (`applied: false`). Advance the seen marker only once the review issue exists, and the validated marker only after the rel-3 fixtures have been re-recorded for that version and the issue is closed (SUMMARY 5.5d). Drop the tarball fetch, the Bun extraction and ruDevolution entirely. Run the same loop for the other inputs SourcePrep depends on: mcp-remote releases (CLAUDE.md pins behaviour to 0.16.6), the MCP spec repository, and the Cursor, Windsurf, Gemini CLI and Copilot release notes. This turns ad hoc discoveries, such as the 300 s SSE body timeout that led to the keepalive frames (`tests/test_mcp_reconnect_resilience.py:1-13`), into a routine review queue. Estimated value: high. Caveats: changelog text is untrusted input, so any LLM triage must be optional and advisory (OCC makes its AI step a hard gate, which is wrong for a watcher) and must never edit code. Changelogs omit silent behaviour changes, so pair the watch with the recorded-handshake harness. De-duplicate issues by label, which OCC's failure job does not. Maps to SUMMARY 5.5d.

rel-2. Build a Claude Code client-contract test suite with a source citation per test. Create `tests/client_contracts/` with one module per client and a small registry (id, client, version range, source URL or fixture, and the SourcePrep code that depends on it). Seed it with assumptions the server bakes in today without evidence: that Claude Code's `clientInfo.name` contains "claude" (which drives the budget tier and the compact-instructions branch, `src/prep/mcp/server.py:164-167`, `:232-236`), the pinned `protocolVersion` 2024-11-05 (`server.py:66`), the 300 s idle SSE kill that motivated keepalive frames, the 10,000-token MCP output warning noted in Phase 77 (`docs/Phase77_Claude-Interoperability/implementation_plan.md:406-408`), and the hook contract `tools/prep_pre_edit_hook.py` relies on (stdin JSON shape, nested `hookSpecificOutput.additionalContext`, exit 2 blocks, timeouts in seconds). Model it on OCC's ADR-006 and `upstream-*.test.mjs`, and improve on them by making every test name its changelog version or fixture. Estimated value: high. Caveats: OCC does not implement `additionalContext` (no hits in `v2/src` or `scripts`), so that contract must come from Anthropic's hooks docs; there is no SourcePrep test file for the pre-edit hook today. The Desktop Code tab sends `local-agent-mode-prep (via mcp-remote X)`, an identification corroborated by this review's own Code-tab calls, all audited under that name ([03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md) CC-61, CC-63). The name does not contain "claude", so its connection gets the default budget and is sent the verbose instructions (ledger: client-contract/B2, defect M1); a contract test would have caught that. Which connection supplied the compact instructions the review's sessions displayed is still open (Q25). Maps to SUMMARY 5.5b and `tests/test_mcp_instructions.py:16-22`, which already pins part of the instructions text.

rel-3. Record real Claude Code handshakes with a pinned client and a mock model. In CI, install a pinned Claude Code with an isolated `HOME` and `CLAUDE_CONFIG_DIR`, point `ANTHROPIC_BASE_URL` at a local mock that scripts one `tool_use` for `mcp__prep__prep`, and attach SourcePrep's MCP server. Log every JSON-RPC frame the client sends (the `initialize` parameters including `clientInfo` and capabilities, the `tools/list` cadence, whether the server instructions are used, how oversized results are handled) and store them as golden fixtures. When the watch in rel-1 sees a new client version, bump the pin and re-record; the fixture diff becomes the review item. That is a behavioural diff, far more useful than OCC's lexical category diff, with no reverse engineering. Estimated value: high. Caveats: OCC only proves that `claude plugin ...` and `claude --print --model --max-turns` run hermetically; whether MCP config and MCP tool permission can be supplied non-interactively was not confirmed. A mock transport is not live inference (ADR-005:16). Running the client in CI is ordinary product use but needs a pinned version and network access to npm. Maps to SUMMARY 5.5c and fix-first #15.

rel-4. Gate SourcePrep releases on the built artifact and emit a receipt. Restructure `release.yml` as OCC does: build once; run an installed-artifact e2e (start the bundled sidecar, send MCP `initialize`, make one `prep` round trip on a fixture repository); write `receipt.json` with the commit, the artifact SHA-256 and gates taken from real step outcomes; upload that exact artifact; re-download it and compare the hash; only then publish updater metadata. Set `cancel-in-progress: false` for release workflows. Estimated value: high. Caveats: Tauri signing and notarisation add steps OCC does not have. Derive the gate list from step results; OCC hard-codes it (`release-receipt.mjs:14`). The specific `release.yml` problems are listed in the section above. Maps to SUMMARY 5.5e.

rel-5. Verify the `prep-engine` wheel after publishing. Add a job after the PyPI publish that waits for the version with the propagation-retry rule, compares the PyPI file digests with the built wheels, installs `prep-engine==X` into a clean virtual environment and parses a fixture file, and fails the run if anything differs. Today `engine-wheels.yml` tests wheels by import only and publishes without checking what landed (`:99-136`, `:138-166`). Estimated value: medium. Caveat: PyPI propagation errors differ from npm's `ETARGET`/`E404`; match pip's "No matching distribution" text narrowly, as OCC anchors on npm's error line. Maps to SUMMARY 5.5e.

rel-6. Add a pytest that pins CI gate order and forbids fail-open flags. Read `release.yml`, `engine-wheels.yml` and the mirror publish scripts, and assert that required gates precede publish steps, that `continue-on-error` is absent on gate steps, and that publish jobs list every gate in `needs`. Extend it to assert that the public-mirror gate (`.github/workflows/public-mirror-gate.yml:1-34`) and the license audit (`.github/workflows/license-audit.yml:1-23`) precede any mirror push. Estimated value: medium. Caveat: string-order checks are brittle against YAML reformatting, so parse the YAML and check job and step order rather than using text offsets as OCC does. Maps to SUMMARY 5.5a and 5.5e.

rel-7. Show index freshness in every MCP response. SourcePrep's index of OCC was built on 2026-08-26 while the checkout is at 2026-11-17, and `prep_search` answered with "high" confidence from summaries that are now false. Add a header such as `[index: built 83d ago; HEAD moved; N tracked files changed, M unindexed]`, computed from the stored file hashes and git; lower the confidence label when a cited file's hash no longer matches; and make `NODE_NOT_FOUND` say "exists on disk, not in index" when that is the case. Estimated value: high. Caveats: found by dogfooding, not from OCC's design. Auto-rebuild is deliberately off for this project, which makes an explicit staleness signal more important, not less. Maps to defect M23 and fix-first #14.

rel-8. Index `.github/` despite the dot-directory exclude. The default exclude `**/.*` means `.github/workflows/*.yml` is never indexed, so for a question about how a release is gated the authoritative file was invisible and search fell back to a stale ADR. Allowlist `.github/**` (workflows, CODEOWNERS, dependabot, issue templates) ahead of the dot-directory exclude, and give workflow files a "ci" layer so pipeline queries rank them first. Estimated value: high. Caveat: the reader inspected the August structural-stage manifest; wave 2 confirmed that `**/.*` is in every Python default exclude and is re-added on each policy load (defect M22, `src/prep/core/repo_policy.py:177`, `:205-213`). Maps to M22 and SUMMARY 5.4.

rel-9. Write down the provenance rule for anything taken from OCC. Never copy, quote, index into fixtures or prompt an LLM with `archive/open_claude_code/cli.mjs` or `assets/*.tgz`. Do not copy code, tool descriptions, schemas or prompts from `v2/src`; reimplement from public docs, the public changelog and the MCP spec. Porting is acceptable only for the Anthropic-unrelated release utilities in `scripts/`, with the MIT notice kept. Add markers such as `claude-cli-internal` and `Anthropic PBC. All rights reserved` to `tools/build_public_mirror.py` so an accidental paste fails CI, and keep OCC's `.sourceprep/` index local, never shipped as a demo or test corpus. Estimated value: high. Caveats: not legal advice; OCC's statements about DMCA 1201(f), the EU Software Directive and the UK CDPA (`README.md:417`) are its own and were not evaluated. SourcePrep's local index excluded `cli.mjs` only because of the 500,000-byte file cap, and it did index 37 archive files. Maps to SUMMARY section 2 and [02_PROVENANCE.md](02_PROVENANCE.md).

rel-10. Keep AI-derived findings as proposals and never apply them automatically. OCC let an LLM write guessed implementations into source and request auto-merge, then removed it in favour of proposals only. Apply the same rule to SourcePrep outputs that can change agent behaviour (concept promotion, antibodies, generated AGENTS.md sections, any compat-watch triage): record `applied: false` with the evidence, and require a behavioural spec and a test before promotion. Estimated value: medium. Caveat: SourcePrep's current promotion logic was not read in this pass; this is a design rule to check against it. Maps to SUMMARY 5.5d (LLM triage is advisory and proposals-only).

rel-11. Treat truncated or malformed LLM responses as typed failures. Adopt the response checks from `ai-discovery.mjs` in SourcePrep's enrichment client: accept only a `stop` or `end_turn` finish reason, reject empty text, reject a response that echoes a credential, never log provider error bodies, validate the base URL (https, no embedded credentials) and disable redirects. A `finish_reason` of `length` should raise a distinct event instead of flowing into a parser that yields "parsed but empty". Estimated value: medium. Caveats: whether SourcePrep already checks finish reasons was not verified here. Local Ollama endpoints are plain http, so the https rule needs a loopback exception. Maps to SUMMARY 5.3 (typed failures including `length`).

rel-12. Separate "seen" from "validated" markers and advance only after downstream proof. Wherever SourcePrep records success (pipeline last-success, stage provenance, the proposed compat-watch checkpoint), write the validated marker last, after an independent re-read of the result, and guard against concurrent advancement. Estimated value: medium. Caveat: SourcePrep's marker code was not read in this pass; map this onto the existing stage-provenance design rather than adding a parallel mechanism. Maps to SUMMARY 5.5d.

rel-13. Make release authorization machine-checked for agent-run releases. OCC stores a JSON per release with the user's verbatim instruction, scope and exclusions, which fits SourcePrep's rule that pushes and deploys happen only on explicit request. Make it enforceable, which OCC does not: the release workflow fails unless a file for that exact version and commit exists with a fixed schema, and the receipt embeds its hash. Estimated value: low. Caveat: in OCC nothing reads these files and the three use different schemas, so copy the idea, not the format. Not in SUMMARY; 09 carries it as 5.6.27.

rel-14. Ship a verify skill and a diagnose skill through a validated Claude Code plugin: short "verify SourcePrep install" and "diagnose MCP connection" checklists as instructions-only skills, with `claude plugin validate --strict` and an install, list and uninstall cycle in CI against a pinned client. They cover the client-started-before-daemon failure and wrong-project routing with steps an agent can follow. Estimated value: medium. Caveats: OCC notes that a restart may be needed before new skills load (`README.md:74`); choose one install channel to avoid duplicate skills (`README.md:50`). Maps to SUMMARY 5.2c.

rel-15. Shape tool output for PostToolUse rewriting and the 2,000-line Read default. A PostToolUse hook may replace an MCP tool's output through `updatedMCPToolOutput`, and only for `mcp__` tools, so SourcePrep can document a hook recipe for trimming or logging its responses, and should keep the `[project: ...]` header self-contained in case the body is rewritten. Read stops at 2,000 lines unless the agent opts in, so every citation should carry a line number or range the agent can pass as offset and limit. Estimated value: medium. Caveat: sourced from OCC's reading of the changelog; the first-wave docs fact sheet confirms the `updatedMCPToolOutput` field name and adds `updatedToolOutput`, which also covers built-ins, so check the field names against the hooks docs before publishing a recipe. Maps to SUMMARY 5.1f.

rel-16. Assume per-run model-request budgets and intersected subagent tools. OCC's contracts say `--max-turns` counts every model request, tool continuations included, and that a child agent's tools are the intersection of the parent's advertised tools and the requested list. That argues for answers that resolve in one call, and for the documented parallel `prep` plus `prep_search` first turn, and for generated rules that tell users to list the `mcp__prep__*` tools in custom agent definitions and allow lists, or subagents cannot call them. Estimated value: medium. Caveats: the child limits (10 requests, depth 2, four background agents) are OCC's own choices from its issue 17, not upstream behaviour. The max-turns rule comes from the changelog per ADR-006 and was not verified here. The fact sheet says current subagents inherit MCP tools by default, which would make the allow-list advice matter only for agents that set `tools` explicitly. Maps to SUMMARY 5.2a.

rel-17. Mark superseded docs so they stop being served as current. OCC's ADR-003 is still "Accepted" while ADR-004 contradicts it, and SourcePrep surfaced ADR-003 as the top answer. Have the docs-grounding stage detect a later ADR in the same series that overrides an earlier one (same subject, later date, conflicting claims about the same files), tag the earlier one as superseded, and rank it below code and newer ADRs. Estimated value: low. Caveat: SourcePrep's summary of OCC's README already flagged its internal contradictions, so part of the detection exists; the gap is acting on it in ranking. 09 carries it as 5.6.28. As a ranking idea it sits beside Phase 136 Part 01 (file-role split for search ranking); it is not the review's docs-over-code finding, which was a scope effect on SourcePrep's own project (dogfood note 16).

## Anti-patterns, with the OCC evidence

The mechanisms above give each anti-pattern its full evidence. This index collects them, with where SourcePrep is exposed to the same mistake.

| Anti-pattern | OCC evidence | Where SourcePrep is exposed |
|---|---|---|
| A regex denylist as a security control | `injection-check.mjs:8-25`: 16 patterns; `rm -rf /`, a pipe into `zsh` or `python3`, `bash -c` and `find / -delete` pass; `echo $(whoami)` is blocked | Not by regex; but SourcePrep's real sanitizer is skipped on the default `prep_search` path (M25; ledger: daemon-security/S5) |
| A case-sensitive sensitive-path list that ignores symlinks | `path-check.mjs:10-34`: 22 of 23 patterns case-sensitive, `.ENV` and `ID_RSA` pass, no `realpath`, only four tools checked (ledger: occ-portability/X10, occ-portability/new-4) | Any never-ingest list SourcePrep adds (ext-8); committed non-dot secrets are indexed today (M24) |
| A literal-hostname SSRF check, with redirects followed | `ssrf-check.mjs:35-102`: `[::ffff:7f00:1]`, `[::ffff:a9fe:a9fe]`, `[::127.0.0.1]`, `[64:ff9b::a9fe:a9fe]`, `localhost.`, `foo.localhost`, `127.0.0.1.nip.io` and `[fec0::1]` pass; `web-fetch.mjs:59` follows redirects (ledger: occ-portability/X11, occ-portability/new-2) | `/api/llm/proxy/*` fetch caller-supplied URLs (C3; ledger: daemon-security/new-3) |
| Credentials sent to a URL the model or repository chose | `remote-trigger.mjs:38-64` sends its bearer token to a model-supplied endpoint | The pre-edit hook takes its daemon URL from the repository (ledger: daemon-security/S4) |
| A receipt that asserts gates it does not check | `release-receipt.mjs:14`: seven hard-coded gate names | No receipt yet; build one from step outcomes (rel-4) |
| A count reported without its unit | "1,008 unit tests" is about 1,030 executed assertions from 617 call sites, with no test functions (ledger: occ-portability/TESTS) | Any public test or benchmark figure |
| Written and tested, never wired in | PluginLoader, AgentLoader's definitions, AgentTeams, SendMessage, the sandbox, `promptPermission`, `RateLimiter` (ledger: occ-portability/X7), 71 of 104 env keys | SUMMARY section 6 lists SourcePrep's own: `CloudRateLimitError`, `BudgetThrottle.record_usage`, `check_budget`, the immune `alert_queue` producer |
| A superseded design doc left current | ADR-003 still "Accepted" beside ADR-004 | SourcePrep served it as the top answer (rel-17) |
| Prompt text that disagrees with the code | 0.2.9's own prompts in six places | SourcePrep's CLAUDE.md stale references (ledger: completeness/N11); arc-16 |
| An LLM step that edits code or gates a release | OCC's removed auto-implementation with auto-merge; its mandatory AI step | Concept promotion, antibodies, any compat-watch triage (rel-10) |

## Dogfood notes from these areas

All three readers used SourcePrep's MCP tools on OCC and on SourcePrep while they worked, and graded the results. [11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md) has the consolidated record and the observations saved with `prep_observe`; these are the notes from this document's areas, in full.

From the extensibility and security reader:

1. `prep_search` on OCC (project `4c7c7f1f`), "how does the hook engine decide whether a PreToolUse hook blocks a tool call": the top hit was correctly `v2/src/hooks/engine.mjs` (score 0.73), but its enrichment summary was stale and misleading. It claimed six events including PrePrompt and PostResponse, said command hooks receive context only through environment variables, and called the engine fail-open. The current file uses JSON on stdin, supports fail-closed `onFailure: "block"` and an exit-2 veto, and has no PrePrompt or PostResponse (`engine.mjs:1-6`, `:136-157`). No staleness marker was shown, and the attached related concepts (compaction, recovery state) had nothing to do with hooks.
2. `prep_impact` on OCC's `v2/src/permissions/checker.mjs`, direction dependents, returned no dependents. It is imported by `v2/src/index.mjs:27`, `v2/src/tools/agent.mjs:12` and `v2/test/test.mjs:10`. `prep_impact` on `v2/src/tools/agent.mjs`, direction all, returned one node and no edges, although the file statically imports `agent-loop.mjs` and `checker.mjs`.
3. The cause: OCC's `.sourceprep/trace_edges.jsonl` has 2 `imports` edges out of 341 (227 `contains`, 58 `references`, 54 `links_to`) for about 10,000 lines of ESM. Among the JavaScript-family extensions, `prep-walker` maps only `ts`, `tsx`, `js` and `jsx` to languages (`engine/crates/prep-walker/src/lib.rs:348-349`), and the default include globs lack `**/*.mjs` (`lib.rs:60-87`), so `.mjs`, `.cjs`, `.mts` and `.cts` get no import parsing (defect M19).
4. `prep_search` on SourcePrep (project `f1636374`) in context mode, "where does SourcePrep write Claude Code integration files such as SKILL.md, hooks, or .mcp.json", failed with "Request timed out". A retry with `k=3` and the query "pre-edit brief hook" failed with "Connection closed". Context search on SourcePrep was unusable for that session. [11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md), "Errors and timeouts", counts 16 such context-mode failures in the review window, saved as observation `2601997d7f5e`; why those searches are slow is Q119.
5. `prep_search` on SourcePrep with `type=symbol`, "pre_edit_brief", was fast and accurate: `src/prep/api/routers/pre_edit.py:136` with its docstring, matching the file. Symbol mode was reliable while context mode was failing.
6. Grep and direct reads were needed for everything decisive: the unwired modules (PluginLoader, AgentTeams, the sandbox, `promptPermission`), the raw MCP tool-name registration and the hook-contract details. SourcePrep's file summaries describe intent rather than the current function bodies, and they do not flag dead code.

From the archive reader:

7. `prep_search` on OCC, "how does the MCP client build tool names and call tools/call on external MCP servers", returned five `v2/` chunks (`read-mcp-resource.mjs`, `registry.mjs`, `mcp/client.mjs` twice, `tool-search.mjs`) at medium confidence (0.71) and nothing from `archive/open_claude_code/cli.mjs`, the real client, which looks unindexed or excluded at 7.6 MB. The expected result was either archive hits or a note that the file is outside the index. One unrelated concept about two-tier compaction surfaced for an MCP-naming query.
8. `prep_search` on OCC, "archive decompiled cli.mjs MCP tool name prefix mcp__ server tool", returned v2 `tool-search`, `registry`, `read-mcp-resource` and `scripts/decompile-and-diff.mjs` at "high" confidence (0.735), yet no chunk answered the question, because v2 has no `mcp__` prefixing (`v2/src/tools/registry.mjs:96-107`). The confidence label overstated relevance, and nothing said the named file was not indexed.
9. `prep_search` on SourcePrep about MCP result content blocks, `isError` and truncation failed first with "Error: Connection closed", then with a bare "Error:" and an empty message. An empty error message fails the agent the same way 0.2.9's "undefined" does (the empty-message path is Q39). The reader fell back to grep on `src/prep/mcp/server.py`.
10. `prep_impact` on SourcePrep's `src/prep/mcp/server.py` worked once the bridge recovered: 30 direct dependents, of which 7 are real code importers (`mcp_sse.py`, `cli.py`, `security_health.py`, `mcp/__init__.py`, `tool_hi.py`, `transport.py`, `mcp_server.py`) and 23 are markdown docs counted as references. Useful, but docs dominate the list; separating code from doc dependents would help (defect H1 covers the missing edge-kind filter).
11. The archived bundle had to be mined entirely with grep and sed. SourcePrep could help most here by indexing large generated or bundled files at least at symbol or string level, or by saying explicitly that a file is excluded. The release reader found the reason: the local index excluded `cli.mjs` under the 500,000-byte file cap.

From the release and provenance reader:

12. `prep_search` on OCC, "how does the nightly pipeline detect a new upstream Claude Code release and gate publication", returned ADR-003 twice, `last-known-claude-version.txt`, `check-claude-release.sh` and the README, at "high" confidence (top score 0.81). The neighbourhood was right but the summaries were wrong against the files on disk: they said `check-claude-release.sh` parses JSON with `grep` and `cut` (it uses `python3` at `:40`), that the version file holds 2.1.243 (it holds 2.1.326), and served a constraint concept saying AI analysis is optional (`nightly.yml:92` makes it mandatory). OCC's `.sourceprep/trace_manifest.json` shows the index was built on 2026-08-26, and the repository was pulled on 2026-10-04 and 2026-11-17. No staleness warning appeared (defect M23).
13. The authoritative file for that query, `.github/workflows/nightly.yml`, is not in the index at all: the manifest's exclude globs include `**/.*`, which drops `.github/`. Top-level indexed counts were `v2` 73, `archive` 37, `scripts` 7, `docs` 3 and README 1 (defect M22).
14. `prep_impact` on OCC's `scripts/validate-decompile-diff.mjs`, direction all, returned `NODE_NOT_FOUND` for a file that exists on disk. `prep_impact` on `scripts/decompile-and-diff.mjs` returned one node and no edges, although the current file imports `./upstream-source.mjs` (`:12`) and is imported by `scripts/test/decompiler.test.mjs:10`. Stale index again, with no hint.
15. `prep_search` on OCC, "upstream behavioral contracts derived from public changelog hook failure veto allow_large", returned `hooks/engine.mjs` with a summary calling it fail-open by default, plus off-topic permissions and optimize/cascade files, at medium confidence. It missed ADR-006 and `scripts/test/upstream-*.test.mjs`, all added after the index date.
16. `prep_search` on SourcePrep, "per-client context budgets and client detection from MCP initialize clientInfo", returned two planning docs (the Phase 145 and Phase 136 READMEs) and no code. Its term diagnostics line reported client, context, budgets, detection, initialize and clientinfo all as not found, while `_CLIENT_BUDGETS` and `clientInfo` are in `src/prep/mcp/server.py:161` and `:3433`. The reader took this for the docs bias tracked as Phase 136 Part 01, and the "clientinfo not found" line for a camelCase tokenisation miss; the cause was scope instead. SourcePrep's registry sets `included_paths` to exactly those two READMEs, `docs/Phase136_Dogfood-fixes/README.md` and `docs/Phase145_Pipeline-UI-Reliability/README.md`, so its code index holds no code, and "clientinfo" appears in neither file ([11_DOGFOOD_FINDINGS.md](11_DOGFOOD_FINDINGS.md), "SourcePrep code searches returned the same two planning docs"; observation `b60d07cccd90` corrects `5a9d139d39b8`). The product gap is that the response never says the code index covers two files (M23).
17. `prep_search` on SourcePrep, "where is handle_initialize", was excellent: LOCATE routing went to symbol search and returned `MCPServer.handle_initialize` in `src/prep/mcp/server.py`, its `DirectMCPServer` twin at `mcp_direct.py:403`, and the Phase 77 doc section that discusses it. The server hit was reported at `:3361`; at this tree the method is at `:3390`, the same index line drift recorded in SUMMARY section 8.
18. A pleasant surprise: SourcePrep's summary of OCC's README noticed on its own that the test counts disagree (991, 903+ and 1,581) and that the ADR parity claims conflict. The related-concepts block also surfaced a "clean-room" concept, directly relevant to the provenance question, though it restated OCC's claim with no caveat.
19. In the reader's subagent session the `mcp__prep__*` tools were deferred: only names were visible until a ToolSearch call loaded the schemas. The server instructions were shown up front, in the compact variant, which `_build_instructions` sends only to a client name containing `claude` or `gemini` (`src/prep/mcp/server.py:232-244`). The session that wrote this document saw the same compact text. Tool names and the instructions string therefore carry most of the discovery weight for subagents (SUMMARY 5.1c). The review's tool calls, though, are all audited under `local-agent-mode-prep`, whose connection is sent the verbose variant, so the compact text came from another connection; which one is Q25 ([03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md) CC-63).
20. SourcePrep had written `AGENTS.md`, `.cursor/` and `.sourceprep/` into the OCC checkout and appended to its tracked `.gitignore`. That is fine locally, but it means indexing modifies a third-party repository's working tree (defect M26; ledger: completeness/N2, completeness/N3).

From the occ-portability verifier:

21. The verifier did not use SourcePrep's tools, because the task was read-only and `prep_observe` save is a write. It noted that the OCC checkout has its own `.sourceprep/` directory (trace manifest, knowledge documents, `audit/findings.json`), so OCC is registered with SourcePrep, and suggested a future check of whether `prep_search` over OCC would have found the unwired RateLimiter and the SSRF redirect gap faster than grep.

## Open questions from these areas

The three readers left 31 open questions. The docs pass in wave 2, the first-wave fact sheet and the raw docs pages re-read for the cross-check of these documents have since settled several; the rest carry into [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md).

Settled or narrowed since the readers asked:

- The real hook catalogue and output contract. Settled for the parts SourcePrep needs: `additionalContext` on SessionStart, UserPromptSubmit, PreToolUse, PostToolUse and seven more events, not PreCompact or PostCompact, 10,000 characters per string (ledger: client-contract/A7, A8, A9, A23).
- Whether prompt and agent hook types exist upstream. Yes, alongside `command`, `http` and `mcp_tool` (ledger: client-contract/A6 for `mcp_tool`; the fact sheet for the full list).
- Whether real Claude Code loads flat `.claude/skills/<name>.md` files, and which field restricts tools. Only the directory form is documented, and the field is `allowed-tools`; that flat files are ignored is inferred, not stated (ledger: client-contract/A21, completeness/N4).
- The in-plugin layout for hooks, MCP servers and agents. Settled in outline (ledger: client-contract/A19). The plugin MCP tool-name form, which ledger client-contract/A20 could not find, is stated in the MCP reference as `mcp__plugin_<plugin>_<server>__<tool>` (re-read for the cross-check of these documents).
- Whether `permissionDecision` allow and ask change the prompt, whether `updatedInput` exists, whether matchers are anchored, and whether server-level permission wildcards exist. Matchers are settled: a matcher made only of letters, digits, `_`, `-`, spaces, `,` and `|` is a list of exact names, and any other matcher is an unanchored regex (re-checked against the hooks reference, [03_CLIENT_CONTRACT.md](03_CLIENT_CONTRACT.md) CC-38). The fact sheet answers the other three (allow, deny, ask and defer with a precedence order; `updatedInput` replaces the input; `mcp__<server>` and `mcp__<server>__*` are valid rule forms), but wave 2 did not re-check them.
- Whether the real client concatenates hook arrays across the user, project, local and managed settings layers; OCC replaces them. Settled from the raw hooks reference: entries merge across levels, and an enabled plugin's hooks merge with the user and project hooks (Q12).
- Whether real Claude Code includes `tool_input` in the PostToolUse payload (ext-5). It does, with absolute file paths, next to `tool_response` (raw hooks reference; Q11).
- Whether current Claude Code shows `isError` content, which 0.2.9 discarded. It does: the text reaches the model as the error message, cut to its first and last 5,000 characters past about 11,000 (raw MCP reference; Q1).
- Real agent frontmatter. The fact sheet lists the fields, including `tools` with `mcp__` forms and `mcpServers`; not re-checked in wave 2.
- The `release.yml` issues. Checked in this document; three confirmed, one partly confirmed, two more raised.
- Whether the 0.2.9 behaviours that matter to SourcePrep still hold: discarded `isError` content, MCP tools excluded from sub-agents, `readOnlyHint` ignored, no `list_changed`, a 60 s timeout with no override, no output cap, manual-only compaction. Answered (Q99): most do not. `isError` text reaches the model (Q1), sub-agents inherit MCP tools (Q93, on the fact sheet alone), `readOnlyHint` enables parallel calls (Q80), `list_changed` is honoured (Q95), idle windows replaced the fixed timeout (Q79), a 50,000-character file threshold replaced the missing cap (Q78), and compaction is automatic (Q17, threshold not read).
- Whether real Claude Code sends `clientInfo.name` "claude-code". Answered for the CLI by SourcePrep's own audit log (ledger: client-contract/B1; Q97); OCC sends `open-claude-code` (`v2/src/mcp/client.mjs:81`), so it offered no evidence.
- SourcePrep's current default exclude globs and staleness handling, which the release reader did not read. Answered (Q103): wave 2 confirmed the `**/.*` exclude (M22) and the missing freshness signal (M23).

Still open, each with its entry in [12_OPEN_QUESTIONS.md](12_OPEN_QUESTIONS.md):

- Whether a plugin can pre-grant permissions for its own MCP tools (Q10).
- Why OCC's precedence directions disagree (project skills beat user skills; user agents beat project agents), and which matches upstream (Q50).
- Whether OCC's macOS seatbelt `/tmp` rule matches `/private/tmp` (Q51). Moot while the sandbox is unused.
- Whether `ANTHROPIC_MODEL` actually overrode the API model in 0.2.9, given that it is read only at `cli.mjs:161837` and `:172453` (Q54).
- How users populated the project-config `context` object in 0.2.9, which was spread into the system context (`cli.mjs:182850`) but was not a settable key (`:162277`) (Q55). It could have been an injection point for tools like SourcePrep.
- Whether the unused `mcpContextUris` setting became a shipped "pin MCP resources into context" feature, which SourcePrep's `prep://` resources would fit (Q56).
- Whether the Messages API rejects tool-result blocks that carry extra MCP fields such as `annotations`, or MCP `resource` blocks, which 0.2.9 forwarded unchanged (Q57).
- Whether unsanitized MCP tool names (dots, spaces, more than 64 characters) broke whole API requests in that era (Q58). The current docs say names over 128 characters are left out.
- Whether extended thinking was really off in 0.2.9, given that only `max_tokens` grows and no `budget_tokens` appears (Q59).
- Whether another approval path for `.mcprc` servers existed, since no code in the bundle writes the approval list (Q60).
- Whether OCC's hook field names and semantics (`onFailure: "block"`, `allow_large`, `updatedMCPToolOutput`, max-turns counting) match the 2.1.295 and 2.1.296 changelog text, which is not stored in the repository and was not fetched (Q47).
- Whether the real `claude` CLI can be given MCP server config and MCP tool permission non-interactively for a hermetic harness (rel-3; Q19).
- OCC's legal position, and whether `v2/src` is a derivative work: a question for counsel before anything is copied (Q66).
- The provenance of `archive/open_claude_code/src/**`, the licence of `yoga.wasm`, ruDevolution's licence, the contents of a witness chain, and whether its GitHub releases redistribute decompiled Anthropic source (`README.md:411` implies so; the submodule is not initialised in the checkout) (Q66).
- The contents of OCC's published release assets (`receipt.json`, `capability-proposals.json`, `discovery-summary.md`); only the code that writes them was read (Q52).
- What "ruOS", the executor named in ADR-004:14 and the authorization records, is (Q53).
