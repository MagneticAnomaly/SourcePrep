"""The dashboard's Vite dev server must not widen access to the daemon.

Phase 154, C3 (07_DEFECTS_CRITICAL_HIGH.md, "A related exposure in the
developer setup") and WP1 task 1.4 (10_IMPLEMENTATION_PLAN.md).

The dev server proxies the daemon's API with ``changeOrigin``, which rewrites
``Host`` to ``127.0.0.1:8400``, so the daemon's Host check cannot tell a
proxied request from a local one. Two things must hold for the proxy not to
reopen what the daemon closes:

* it listens on loopback only, so other machines cannot reach it;
* it sends no CORS headers, so a page on another origin cannot read proxied
  daemon responses (saved API keys from ``/global/config`` among them). The
  daemon's Origin guard still stops proxied writes, because the proxy
  forwards the page's Origin, but it checks only writes.

The behavioural tests start the real Vite with the dashboard's real config
file, with every proxy target pointed at a stub upstream so no request
reaches a daemon. They need Node and the workspace's ``node_modules`` and
skip without them; the static checks always run.
"""
from __future__ import annotations

import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[1]
DASHBOARD = REPO / "src" / "prep" / "dashboard"
VITE_CONFIG = DASHBOARD / "vite.config.ts"
SECRET = "sk-fake-not-a-real-key"
FOREIGN_ORIGINS = ("https://evil.example", "http://localhost:3000", "http://127.0.0.1:6123")

# Loads the dashboard's vite.config.ts with Vite's own loader, so the config
# is evaluated exactly as `npm run dev` evaluates it. In "serve" mode it then
# starts the dev server with every proxy pointed at the test's upstream.
_PROBE = r"""
import { pathToFileURL } from 'node:url'

const [viteEntry, configFile, root, mode, upstream, port, cacheDir] = process.argv.slice(2)
const vite = await import(pathToFileURL(viteEntry).href)
const loaded = await vite.loadConfigFromFile(
  { command: 'serve', mode: 'development' }, configFile, root, 'silent')
const config = loaded.config
const server = config.server ?? {}
const summary = {
  host: server.host ?? null,
  cors: server.cors ?? null,
  proxyPrefixes: Object.keys(server.proxy ?? {}),
}
if (mode === 'config') {
  console.log(JSON.stringify(summary))
  process.exit(0)
}

const proxy = {}
for (const [prefix, entry] of Object.entries(server.proxy ?? {})) {
  proxy[prefix] = typeof entry === 'string' ? upstream : { ...entry, target: upstream }
}
const dev = await vite.createServer({
  ...config,
  configFile: false,
  root,
  cacheDir,
  logLevel: 'silent',
  clearScreen: false,
  optimizeDeps: { ...(config.optimizeDeps ?? {}), noDiscovery: true, include: [] },
  server: { ...server, proxy, port: Number(port), strictPort: true, open: false },
})
await dev.listen()
const address = dev.httpServer.address()
console.log(JSON.stringify({ ...summary, address: address.address, port: address.port }))
process.stdin.on('end', async () => { await dev.close(); process.exit(0) })
process.stdin.resume()
"""


# ── Static checks: the launch paths ─────────────────────────────


def _passes_host_flag(command: str) -> bool:
    return re.search(r"(^|\s)--host(\s|=|$)", command) is not None


@pytest.mark.xfail(
    strict=True,
    reason=(
        ".claude/launch.json passes --host to the dashboard dev server. The file "
        "was left out of the Phase 154 merge because the main checkout holds an "
        "uncommitted rewrite of it (which keeps --host on dashboard-uat). Drop "
        "--host there, then remove this marker."
    ),
)
def test_launch_json_keeps_the_dev_server_on_loopback() -> None:
    """A bare ``--host`` on the CLI overrides vite.config.ts and binds every
    interface (the Browser pane's ``preview_start`` path). Every configuration
    that starts the dashboard dev server is checked, whatever its name."""
    config = json.loads((REPO / ".claude" / "launch.json").read_text())
    commands = [
        " ".join([c["runtimeExecutable"], *c.get("runtimeArgs", [])])
        for c in config["configurations"]
        if "runtimeExecutable" in c
    ]
    dashboard_commands = [
        cmd for cmd in commands if "src/prep/dashboard" in cmd and "npm run dev" in cmd
    ]
    assert dashboard_commands, "launch.json no longer starts the dashboard dev server"
    for command in dashboard_commands:
        assert not _passes_host_flag(command), command


def test_dev_sh_keeps_the_dev_server_on_loopback() -> None:
    lines = [
        line
        for line in (REPO / "scripts" / "dev.sh").read_text().splitlines()
        if "src/prep/dashboard" in line and "npm run dev" in line
    ]
    assert lines, "dev.sh no longer starts the dashboard dev server"
    for line in lines:
        assert not _passes_host_flag(line), line


def test_vite_config_turns_cors_off() -> None:
    """Removing ``cors`` is not enough: Vite's default admits every localhost
    port. The behavioural test below checks the effect; this one keeps the
    setting covered where Node is not installed."""
    text = VITE_CONFIG.read_text()
    assert re.search(r"^\s*cors:\s*false\s*,?\s*$", text, re.MULTILINE), "server.cors must be false"


# ── Behavioural checks: the real Vite with the real config ──────


def _vite_entry() -> Path | None:
    for parent in (DASHBOARD, *DASHBOARD.parents):
        entry = parent / "node_modules" / "vite" / "dist" / "node" / "index.js"
        if entry.is_file():
            return entry
    return None


@pytest.fixture(scope="module")
def vite_probe(tmp_path_factory: pytest.TempPathFactory) -> tuple[str, Path, Path]:
    node = shutil.which("node")
    entry = _vite_entry()
    if node is None or entry is None:
        pytest.skip("needs Node and the npm workspace's node_modules (npm install)")
    probe = tmp_path_factory.mktemp("vite-probe") / "probe.mjs"
    probe.write_text(_PROBE)
    return node, entry, probe


def _probe_env(**overrides: str | None) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k != "PREP_DASHBOARD_HOST"}
    for key, value in overrides.items():
        if value is not None:
            env[key] = value
    return env


def _load_config(vite_probe: tuple[str, Path, Path], env: dict[str, str]) -> dict[str, Any]:
    node, entry, probe = vite_probe
    res = subprocess.run(
        [node, str(probe), str(entry), str(VITE_CONFIG), str(DASHBOARD), "config"],
        env=env,
        cwd=DASHBOARD,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert res.returncode == 0, res.stderr
    summary: dict[str, Any] = json.loads(res.stdout.strip().splitlines()[-1])
    return summary


def test_dev_server_binds_loopback_by_default(vite_probe: tuple[str, Path, Path]) -> None:
    assert _load_config(vite_probe, _probe_env())["host"] == "127.0.0.1"


def test_empty_dashboard_host_still_binds_loopback(vite_probe: tuple[str, Path, Path]) -> None:
    """An empty value (``export PREP_DASHBOARD_HOST=`` to clear it) would make
    Vite listen on every interface."""
    summary = _load_config(vite_probe, _probe_env(PREP_DASHBOARD_HOST=""))
    assert summary["host"] == "127.0.0.1"


def test_dashboard_host_opts_in_to_a_wider_bind(vite_probe: tuple[str, Path, Path]) -> None:
    summary = _load_config(vite_probe, _probe_env(PREP_DASHBOARD_HOST="0.0.0.0"))
    assert summary["host"] == "0.0.0.0"


class _Upstream(BaseHTTPRequestHandler):
    """Stands in for the daemon: answers with a body holding a fake key."""

    def do_GET(self) -> None:  # noqa: N802 - http.server's naming
        body = json.dumps({"llm_config": {"saved_endpoints": [{"api_key": SECRET}]}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:  # noqa: N802 - http.server's naming
        body = json.dumps({"success": True, "data": {"path": "/work", "entries": []}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:  # noqa: N802 - http.server's naming
        self.send_response(204)
        self.end_headers()

    def log_message(self, *_args: Any) -> None:
        return None


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port: int = sock.getsockname()[1]
        return port


@pytest.fixture()
def dev_server(
    vite_probe: tuple[str, Path, Path], tmp_path: Path
) -> Iterator[dict[str, Any]]:
    upstream = ThreadingHTTPServer(("127.0.0.1", 0), _Upstream)
    threading.Thread(target=upstream.serve_forever, daemon=True).start()
    node, entry, probe = vite_probe
    proc = subprocess.Popen(
        [
            node,
            str(probe),
            str(entry),
            str(VITE_CONFIG),
            str(DASHBOARD),
            "serve",
            f"http://127.0.0.1:{upstream.server_address[1]}",
            str(_free_port()),
            str(tmp_path / "vite-cache"),
        ],
        env=_probe_env(),
        cwd=DASHBOARD,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert proc.stdout is not None
        line = proc.stdout.readline()
        if not line:
            stderr = proc.stderr.read() if proc.stderr else ""
            pytest.fail(f"Vite did not start: {stderr}")
        yield json.loads(line)
    finally:
        if proc.stdin:
            proc.stdin.close()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        upstream.shutdown()
        upstream.server_close()


def _request(
    port: int, method: str, path: str, headers: dict[str, str]
) -> tuple[int, dict[str, str], str]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request(method, path, headers=headers)
        res = conn.getresponse()
        body = res.read().decode(errors="replace")
        return res.status, {k.lower(): v for k, v in res.getheaders()}, body
    finally:
        conn.close()


def test_dev_server_listens_on_loopback_only(dev_server: dict[str, Any]) -> None:
    assert dev_server["address"] == "127.0.0.1"


def test_other_origins_cannot_read_proxied_daemon_responses(
    dev_server: dict[str, Any],
) -> None:
    port = dev_server["port"]
    # The proxy works: without an Origin the daemon's body comes back.
    status, _headers, body = _request(port, "GET", "/global/config", {})
    assert status == 200
    assert SECRET in body

    for origin in FOREIGN_ORIGINS:
        _status, headers, _body = _request(port, "GET", "/global/config", {"Origin": origin})
        assert "access-control-allow-origin" not in headers, origin

        _status, headers, _body = _request(
            port,
            "OPTIONS",
            "/global/config",
            {"Origin": origin, "Access-Control-Request-Method": "PUT"},
        )
        assert "access-control-allow-origin" not in headers, origin


# FastAPI/protocol routes that the dashboard UI never calls through Vite.
_NON_DASHBOARD_PREFIXES = frozenset(
    # /favicon.ico: the dev server serves the dashboard's own public/favicon.ico.
    {"/.well-known", "/a2a", "/docs", "/favicon.ico", "/openapi.json", "/redoc", "/ui"}
)


def test_dev_server_proxies_every_daemon_api_prefix(vite_probe: tuple[str, Path, Path]) -> None:
    """Every daemon API router prefix must be in Vite's dev proxy; otherwise the
    dev server answers API calls (such as POST /folders/list) with an empty 404
    and PrepApiClient reports 'Invalid JSON response from SourcePrep daemon'."""
    import prep.server as server

    from tests.route_paths import app_route_paths

    daemon_prefixes = {
        "/" + path.lstrip("/").split("/")[0]
        for path in app_route_paths(server.app)
        if path != "/"
    } - _NON_DASHBOARD_PREFIXES

    proxied = set(_load_config(vite_probe, _probe_env())["proxyPrefixes"])
    missing = sorted(daemon_prefixes - proxied)
    assert not missing, f"Daemon API prefixes missing from vite.config.ts proxy: {missing}"


def test_dev_server_proxies_folder_browser_listing(dev_server: dict[str, Any]) -> None:
    status, headers, body = _request(
        dev_server["port"],
        "POST",
        "/folders/list",
        {"Content-Type": "application/json"},
    )
    assert status == 200
    assert "application/json" in headers.get("content-type", "")
    assert json.loads(body)["success"] is True

