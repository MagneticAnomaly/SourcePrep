# HANDOFF: Claude Desktop can't start prep's MCP server — the bridge lives on a TCC-gated volume

**Date:** 2026-09-05
**From:** Claude Code debugging session (Eric's Mac Studio)
**To:** SourcePrep/CoDRAG
**Status:** root cause proven by controlled experiment; fix is a packaging change, not a
permissions change. One unrelated real bug found in `src/prep/mcp/transport.py`.

---

## 1. Symptom

Claude Desktop shows `prep` as **Failed — Server disconnected**. Claude Code connects to
the same server with no problem, on the same machine, as the same user, at the same moment.

The desktop app's own log makes it look like an MCP protocol failure. It is not. The
process never gets far enough to speak MCP:

```
Fatal Python error: init_import_site: Failed to import the site module
  File "<frozen site>", line 527, in venv
PermissionError: [Errno 1] Operation not permitted:
  '/Volumes/4TB-BAD/HumanAI/CoDRAG/.venv/pyvenv.cfg'
```

Python dies during interpreter startup, ~60 ms in, before any prep code runs. The stdio
pipe closes and the app reports "Server disconnected."

Note `Errno 1` (EPERM), not `Errno 13` (EACCES). `pyvenv.cfg` is `-rw-r--r--` and owned by
the user. Unix permissions are not involved. The kernel is explicit:

```
kernel (Sandbox) System Policy: Python(37692) deny(1)
  file-read-data /Volumes/4TB-BAD/HumanAI/CoDRAG/.venv/pyvenv.cfg
```

---

## 2. Root cause

Claude Desktop spawns every MCP server through a helper that **disclaims macOS TCC
responsibility**:

```
37781  37398  /Applications/Claude.app/Contents/Helpers/disclaimer --pgroup -- <command>
```

`disclaimer` calls `responsibility_spawnattrs_setdisclaim()`. That severs the child from
the parent app's responsibility chain, so the child becomes responsible for *itself*.
`tccd` then evaluates the request not as Claude, but as the interpreter:

```
identifier=python3-555549448a04ff511aec3e6a8abb0e89a037f721
binary_path=/opt/homebrew/Cellar/python@3.11/3.11.15/.../bin/python3.11
```

There is no `responsible=` field. Homebrew's ad-hoc-signed Python holds no TCC grants, so
reading anything on an external volume is denied.

### Controlled experiment

Same file, same user, same second. One variable — the disclaim attribute:

| Command | Result |
| :--- | :--- |
| `/bin/cat .venv/pyvenv.cfg` | **ALLOWED** |
| `disclaimer --pgroup -- /bin/cat .venv/pyvenv.cfg` | **DENIED** |
| `disclaimer --pgroup -- /usr/local/bin/prep mcp` | reproduces the production crash exactly |

### Why the permissions checkbox cannot fix this

Granting Claude.app **Removable Volumes** (or Full Disk Access) has no effect, and this was
confirmed empirically — the grant was already enabled, was toggled off and on, and the app
was restarted (pid 37398, 15:05:36); the denial recurred at 15:07:52. The grant is attached
to `com.anthropic.claudefordesktop`, an identity that is **never consulted** for a
disclaimed child.

### Why Claude Code is unaffected

Its children are attributed to `com.anthropic.claude-code` — its own signed bundle at
`~/Library/Application Support/Claude/claude-code/<version>/claude.app` — which does hold
the grant. Different identity, different answer.

### Why the blender MCP server works in the same app

`uvx` lives at `~/miniconda3/bin/uvx` on the internal disk. It never touches a gated path.

---

## 3. The sandbox boundary, measured

What a disclaimed child can and cannot do. This is the design envelope prep must live in:

| Access | Result |
| :--- | :--- |
| Loopback `127.0.0.1` | **allowed** |
| Public internet | **allowed** (verified, HTTP 200) |
| LAN / private-range IPs (10/8, 172.16/12, 192.168/16) | **blocked** — `EHOSTUNREACH` |
| External-volume filesystem | **blocked** — `deny(1) file-read-data` |
| Internal disk (`~`) | **allowed** |

**TCC gates the filesystem, not loopback networking.** This is the fact the fix rests on. A
disclaimed `curl` successfully retrieved CoDRAG project metadata *through* the daemon on
`127.0.0.1:8400` while being denied a direct `ls` of that same directory.

The LAN row matters for deployment: the daemon must bind loopback. Binding a LAN address
would fail for a different reason (NECP policy) with the same class of cause.

---

## 4. What is actually wrong in prep

**The architecture is correct.** `prep mcp --mode server` is already a thin stdio proxy in
front of a long-running daemon — exactly the pattern every comparable project uses (§5).
The defect is *where the bridge is installed*.

The bridge cannot survive long enough to proxy anything, because four things it needs are
on the gated volume:

| # | Dependency | Path |
| :--- | :--- | :--- |
| 1 | Launcher symlink | `/usr/local/bin/prep` → `.venv/bin/prep` |
| 2 | Interpreter (shebang) | `#!/Volumes/4TB-BAD/HumanAI/CoDRAG/.venv/bin/python3` |
| 3 | Package source | `/Volumes/4TB-BAD/HumanAI/CoDRAG/src/prep` |
| 4 | Log file | `prep-mcp-wrapper.sh` writes `.sourceprep/logs/` — also unwritable |

A fifth, latent: `src/prep/mcp/server.py:371` and `:757` call `Path.cwd().resolve()` for
`--auto` project detection. If the host's cwd is on a gated volume that resolve will fail.
Pinned mode (`--project <id>`) avoids it.

### Secondary finding: the bridge is not separable from the engine

`pyproject.toml` makes prep a single distribution carrying `onnxruntime`, `numpy`,
`tokenizers`, `watchdog`, `aiosqlite`. So installing "just the bridge" somewhere safe today
means installing a few hundred MB of ML runtime that the proxy never calls. **This is the
real packaging bug** — the thin client is not shipped as a thin client.

---

## 5. Prior art — how comparable projects solve this

The stdio-only constraint is universal; Claude Desktop launches MCP servers as child
processes over stdio, so anything daemon-backed needs a bridge. Everyone converges on the
same shape, and — importantly — **nobody installs the bridge inside the project it serves**:

| Project | Bridge | Installed at | Daemon transport |
| :--- | :--- | :--- | :--- |
| Netdata | `nd-mcp` | `/usr/sbin/nd-mcp` | WebSocket → `:19999` |
| Docker MCP Gateway | `mcp-gateway` | container / CLI plugin | `/var/run/docker.sock` |
| mcp-proxy | generic | `uv tool install` | SSE / Streamable HTTP |
| mcp-remote, mcp-bridge | generic | `npx` / node | HTTP + OAuth |

**The design rule:** a bridge must have zero dependencies on anything the host sandbox can
gate — not its path, its interpreter, its package, or its log file. prep currently violates
that on all four counts.

Relevant upstream issues (all the same disclaim root cause, different surfaces):

- `anthropics/claude-code#55169` — disclaimed MCP children can't reach LAN. **Closed as
  not planned.** Design around this; it is not going to be fixed upstream.
- `anthropics/claude-code#63032` — Claude.app's Info.plist lacks TCC usage strings, so
  EventKit-based MCP servers are silently denied.
- `anthropics/claude-code#53703`, `#50735` — TCC grants tied to versioned binary paths.

One correction for the record: #55169 states that public internet is also blocked for
disclaimed children. That is **wrong** — it was tested here and returns HTTP 200. Only
private-range IPs are gated.

---

## 6. What needs to be fixed

### 6a. Ship the MCP bridge as a standalone, dependency-light package — PRIMARY

Split the stdio↔daemon proxy out of the main distribution: a `prep-bridge` package, or a
`prep[bridge]` extra whose dependency closure is roughly `httpx` + `typer` and nothing
else. It must be installable via `uv tool install` / `pipx` onto the internal disk,
independent of where any project lives.

This is the `nd-mcp` model. It makes prep robust on every sandboxed host, not just this
one, and it is the only fix that survives the user moving a project to any external volume.

While doing this, remove the gated-path assumptions:

- Default the MCP log to `~/.sourceprep/logs/`, never a project-relative path.
- Prefer `--project <id>` over cwd auto-detect when the cwd is unreadable; auto-detect
  should degrade gracefully rather than raise.

### 6b. Fix the HTTP transport import guard — REAL BUG, INDEPENDENT OF THE ABOVE

`src/prep/mcp/transport.py:14-22`:

```python
try:
    from fastapi import FastAPI, Request, Response
    from fastapi.responses import StreamingResponse
    from fastapi.middleware.base import BaseHTTPMiddleware   # <-- removed in FastAPI 0.135
    import uvicorn
except ImportError:
    FastAPI = None
    uvicorn = None
```

`fastapi.middleware.base` no longer exists (installed: FastAPI 0.135.1; that package now
ships only `asyncexitstack`, `cors`, `gzip`, `httpsredirect`, `trustedhost`, `wsgi`). The
broad `except ImportError` catches the missing shim and nulls out **FastAPI and uvicorn
together**, so `prep mcp --transport http` reports:

```
ERROR: FastAPI/Uvicorn not installed. Cannot run HTTP transport.
```

...while both are in fact installed and importable. Confirmed at runtime:
`transport.FastAPI is None`.

**Fix:** import from `starlette.middleware.base` (starlette 0.52.1 is present and provides
it). Consider narrowing the `except` so one missing symbol can't silently disable the whole
transport — this failure mode cost real debugging time by reporting a false cause.

This matters beyond tidiness: a working HTTP transport enables the `mcp-remote` route as a
second, generic integration path.

### 6c. Workaround available today — no code change

For anyone blocked right now:

1. Install prep into a venv under `~` (internal disk).
2. Point Claude Desktop at that binary, in server mode, pinned:
   `--mode server --project f1636374-abc6-410d-99ee-822120379e79`
3. Drop `--log-file`, or point it under `~`.

The daemon on `127.0.0.1:8400` keeps doing all volume I/O; the bridge only speaks loopback.
Heavyweight because of §4, but it works, and it validates the target architecture.

---

## 7. Ruled out — do not re-litigate

| Proposed fix | Why it fails |
| :--- | :--- |
| Grant Claude.app Removable Volumes / Full Disk Access | The grant is on an identity that is never consulted for a disclaimed child. Tested: already enabled, re-toggled, app restarted — denial recurred. |
| Move only the prep binary to the internal disk, keep engine mode | Verified: `disclaimer -- ls /Volumes/4TB-BAD/Halbert` is DENIED. prep would start and then be unable to read any project. Only works in **server** mode, where the daemon does the I/O. |
| Grant Full Disk Access to the Homebrew Python binary | It is the identity actually checked, so it would work — but it hands FDA to every Python script on the machine, and the identifier is a cdhash, so any `brew upgrade python@3.11` silently breaks it again. Rejected. |
| Wait for an upstream fix to `disclaimer` | #55169 closed as not planned. |

---

## 8. Reproduction

```bash
# Fails (reproduces production):
/Applications/Claude.app/Contents/Helpers/disclaimer --pgroup -- /usr/local/bin/prep mcp

# Succeeds (same command, no disclaim):
/usr/local/bin/prep mcp

# Watch the kernel deny it in real time:
log stream --predicate 'senderImagePath CONTAINS "Sandbox"' | grep 4TB-BAD
```

---

## 9. RESOLVED — 2026-09-06, branch `fix/mcp-bridge-sandbox`

Two commits. §6a as written above turned out to be **wrong about the cause**,
and the correction is worth recording.

### The §4 "bridge is not separable from the engine" claim was misdiagnosed

`pyproject.toml` does carry the heavy stack, but that is not what forced it into
the bridge. Measured import graph of `src/prep/mcp/`:

| Measure | Value |
| :--- | :--- |
| Module-level third-party deps | **`httpx` only** |
| Module-level `prep` imports | 6 (5 intra-package, 1 × `prep.mcp_tools`) |
| Function-local `prep` imports | 39 (lazy — never fire on the server-mode path) |

`prep.mcp.transport` and `prep.mcp.server` both import cleanly with
`onnxruntime`, `numpy`, `tokenizers`, `watchdog` and `aiosqlite` blocked. The
bridge was **already thin**.

The actual blocker was one line: `cli.py` imported `prep.mcp_direct` at command
scope, before dispatching on `--mode`. `mcp_direct` imports `prep.core`, which
pulls the whole engine. Server mode paid for direct mode's dependencies at
startup. No packaging split was needed — the import moved into the
`mode == "direct"` branch.

**So §6a's "ship a separate `prep-bridge` distribution" is not required.** A
`--no-deps` install plus `httpx`/`requests`/`rich`/`typer` is 59 MB and fully
functional. A dedicated extra would still be worth having for users, but it is
now an ergonomics question, not a blocker.

### Commits

| Commit | Change |
| :--- | :--- |
| `f9c0c21a` | §6b — import `BaseHTTPMiddleware` from `starlette.middleware.base`. HTTP transport now binds and serves an MCP SSE handshake at `/sse`. |
| `6aefd85c` | Defer the `prep.mcp_direct` import into the direct-mode branch. |

Both test-driven; 3 new tests in `tests/test_mcp_transport_http_guard.py` and
`tests/test_mcp_cli_server_mode_thin.py`. MCP suite 127 → 130 passing, same 6
pre-existing failures (`proj_test` registry lookups, unrelated).

### Deployment on this machine

Thin bridge at `~/.local/share/sourceprep-bridge/venv` (internal disk, 59 MB).
`claude_desktop_config.json` now points at it with `mcp --mode server`; the
previous config is backed up alongside it.

Verified by running the exact configured command under the disclaimer helper —
`initialize` + `tools/list` returning all six tools.

### One caveat left

The bridge is a proxy, so **the daemon on `127.0.0.1:8400` must be running** or
prep is unavailable in Claude Desktop. Previously the failure was loud and
constant; now it is conditional on daemon uptime. If that proves annoying, a
launchd user agent for `prep serve` is the follow-up.

### Still true from §4

`server.py:1545` reads `observation_store` / `concept_store` from local disk
even in server mode. For an embedded-mode project on a gated volume the bridge
cannot read `.sourceprep/`. It is wrapped in `try/except` returning `""`, so it
degrades silently rather than failing — the L2 "Working Area Context" block is
simply absent. Routing that through the daemon remains open work.
