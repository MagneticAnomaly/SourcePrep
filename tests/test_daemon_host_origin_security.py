"""Host and Origin checks on the daemon and the standalone MCP transport.

Phase 154, C3 layers 1 and 2 (07_DEFECTS_CRITICAL_HIGH.md) and L8
(08_DEFECTS_MEDIUM_LOW.md).

Binding to 127.0.0.1 keeps other machines out, not the user's browser. A
DNS-rebound page on ``attacker.example:8400`` is same-origin with the daemon
and reads every response; the only trace is its ``Host`` header. A page on
any other origin can still send body-less POSTs without a preflight; the
browser marks those with an ``Origin`` header.

Every test here goes through the real FastAPI app with ``TestClient`` and no
middleware replaced, so the Host and Origin layers run exactly as they do in
``prep serve``.
"""
from __future__ import annotations

import plistlib
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import prep.server as server
import prep.services.project_helpers as ph
from prep.core.project_registry import ProjectRegistry

DAEMON = "http://127.0.0.1:8400"
EVIL = "https://evil.example"
REBUILD = "/projects/does-not-exist/pipeline/rebuild"


@pytest.fixture()
def daemon(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """The real daemon app, addressed the way local clients address it.

    The registry is empty, so a write that gets past the Host and Origin
    layers ends at the handler's PROJECT_NOT_FOUND and starts nothing.
    """
    reg = ProjectRegistry(db_path=tmp_path / "registry.db")
    monkeypatch.setattr(server, "_registry", reg)
    monkeypatch.setattr(ph, "_registry", reg)
    # The suite allows Host "testserver" for the TestClients that send it;
    # these tests check the shipped defaults, so they drop that allowance.
    monkeypatch.delenv("PREP_ALLOWED_HOSTS", raising=False)
    monkeypatch.delenv("PREP_DEV_ORIGINS", raising=False)
    return TestClient(server.app, base_url=DAEMON)


def _error_code(res: Any) -> str | None:
    try:
        body = res.json()
    except ValueError:
        return None
    if not isinstance(body, dict):
        return None
    error = body.get("error") or {}
    return error.get("code") if isinstance(error, dict) else None


def _reached_handler(res: Any) -> bool:
    """True when the request got past the Host and Origin layers."""
    return res.status_code == 404 and _error_code(res) == "PROJECT_NOT_FOUND"


# ── Layer 1: the Host allowlist ─────────────────────────────────


def test_host_parser_cases() -> None:
    from prep.api.security import LOOPBACK_HOSTS, host_is_allowed

    good_hosts = ("127.0.0.1:8400", "localhost", "[::1]:8400", "127.0.0.1", "LOCALHOST:8400", "[::1]")
    for good in good_hosts:
        assert host_is_allowed(good, LOOPBACK_HOSTS), good

    for bad in (
        "localhost.",
        "localhost.:8400",
        "127.0.0.1.nip.io",
        "localhost.evil.com",
        "attacker.example:8400",
        "",
        "localhost:",
        "localhost:http",
        "localhost:99999",
        "::1",
        "[::1",
        "[localhost]:8400",
        "local host",
        "127.0.0.1:8400:1",
    ):
        assert not host_is_allowed(bad, LOOPBACK_HOSTS), bad

    assert not host_is_allowed(None, LOOPBACK_HOSTS)


def test_foreign_host_is_rejected(daemon: TestClient) -> None:
    refused = daemon.get("/health", headers={"Host": "attacker.example:8400"})
    assert refused.status_code == 403
    assert "PREP_ALLOWED_HOSTS" in refused.text

    for host in ("localhost:8400", "127.0.0.1:8400", "[::1]:8400"):
        res = daemon.get("/health", headers={"Host": host})
        assert res.status_code == 200, host


def test_foreign_host_cannot_read_config(daemon: TestClient) -> None:
    """The rebinding payoff in 07's reproduction: GET /global/config."""
    res = daemon.get("/global/config", headers={"Host": "rebind.attacker.example:8400"})
    assert res.status_code == 403
    assert "llm_config" not in res.text


def test_testserver_host_is_refused_without_the_suite_allowance(daemon: TestClient) -> None:
    res = daemon.get("/health", headers={"Host": "testserver"})
    assert res.status_code == 403


def test_allowed_hosts_env_extends_the_loopback_set(
    daemon: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PREP_ALLOWED_HOSTS", " Build-Box.lan , ,[fd00::5]")
    assert daemon.get("/health", headers={"Host": "build-box.lan:8400"}).status_code == 200
    assert daemon.get("/health", headers={"Host": "[fd00::5]:8400"}).status_code == 200
    assert daemon.get("/health", headers={"Host": "localhost:8400"}).status_code == 200
    assert daemon.get("/health", headers={"Host": "other.lan:8400"}).status_code == 403


async def test_websocket_handshake_with_foreign_host_is_refused() -> None:
    """The daemon has no websocket route today; the middleware still covers the scope."""
    from starlette.applications import Starlette
    from starlette.middleware import Middleware
    from starlette.routing import WebSocketRoute
    from starlette.websockets import WebSocket, WebSocketDisconnect

    from prep.api.security import LoopbackHostMiddleware

    async def echo(ws: WebSocket) -> None:
        await ws.accept()
        await ws.send_text("hello")
        await ws.close()

    app = Starlette(
        routes=[WebSocketRoute("/ws", echo)],
        middleware=[Middleware(LoopbackHostMiddleware)],
    )
    client = TestClient(app, base_url=DAEMON)

    with pytest.raises(WebSocketDisconnect) as refused:
        with client.websocket_connect("/ws", headers={"Host": "attacker.example:8400"}):
            pass
    assert refused.value.code == 1008

    with client.websocket_connect("/ws", headers={"Host": "127.0.0.1:8400"}) as ws:
        assert ws.receive_text() == "hello"


async def test_websocket_handshake_with_foreign_origin_is_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A WebSocket handshake is not CORS-gated, and from a cross-site page it
    carries an allowed Host, so only its Origin tells the page apart. The
    guard checks it whatever ``methods`` says, so a WebSocket route added
    later is not open to cross-site WebSocket hijacking."""
    from starlette.applications import Starlette
    from starlette.middleware import Middleware
    from starlette.routing import WebSocketRoute
    from starlette.websockets import WebSocket, WebSocketDisconnect

    from prep.api.security import OriginGuardMiddleware

    monkeypatch.delenv("PREP_DEV_ORIGINS", raising=False)
    monkeypatch.delenv("PREP_ALLOWED_HOSTS", raising=False)

    async def echo(ws: WebSocket) -> None:
        await ws.accept()
        await ws.send_text("hello")
        await ws.close()

    # The daemon's configuration: HTTP writes only.
    app = Starlette(
        routes=[WebSocketRoute("/ws", echo)],
        middleware=[Middleware(OriginGuardMiddleware)],
    )
    client = TestClient(app, base_url=DAEMON)
    # websocket_connect sends Host "testserver" whatever base_url says.
    host = {"Host": "127.0.0.1:8400"}

    for origin in (EVIL, "null", "http://localhost:3000", "http://localhost.evil.com"):
        with pytest.raises(WebSocketDisconnect) as refused:
            with client.websocket_connect("/ws", headers={**host, "Origin": origin}):
                pass
        assert refused.value.code == 1008, origin

    # Native clients send no Origin; a same-origin page sends the daemon's.
    for extra in ({}, {"Origin": DAEMON}):
        with client.websocket_connect("/ws", headers={**host, **extra}) as ws:
            assert ws.receive_text() == "hello"


async def test_lifespan_passes_through_the_host_middleware() -> None:
    from prep.api.security import LoopbackHostMiddleware

    seen: list[str] = []

    async def inner(scope: dict, receive: Any, send: Any) -> None:
        seen.append(scope["type"])

    async def receive() -> dict:
        return {"type": "lifespan.startup"}

    async def send(message: dict) -> None:
        return None

    await LoopbackHostMiddleware(inner)({"type": "lifespan"}, receive, send)
    assert seen == ["lifespan"]


# ── Layer 2: the Origin guard and CORS ──────────────────────────


def test_cross_site_write_is_rejected(daemon: TestClient) -> None:
    refused = daemon.post(REBUILD, headers={"Origin": EVIL})
    assert refused.status_code == 403
    assert _error_code(refused) == "ORIGIN_NOT_ALLOWED"

    for method in ("put", "patch", "delete"):
        res = daemon.request(method.upper(), "/projects/does-not-exist", headers={"Origin": EVIL})
        assert res.status_code == 403, method
        assert _error_code(res) == "ORIGIN_NOT_ALLOWED", method

    # Non-browser clients send no Origin; they must reach the handler.
    assert _reached_handler(daemon.post(REBUILD))


def test_other_localhost_port_cannot_write(daemon: TestClient) -> None:
    res = daemon.post(REBUILD, headers={"Origin": "http://localhost:3000"})
    assert res.status_code == 403


def test_null_origin_is_rejected_for_writes(daemon: TestClient) -> None:
    res = daemon.post(REBUILD, headers={"Origin": "null"})
    assert res.status_code == 403
    assert _error_code(res) == "ORIGIN_NOT_ALLOWED"


def test_same_origin_write_is_allowed(daemon: TestClient) -> None:
    """The built dashboard under /ui is same-origin with the daemon."""
    assert _reached_handler(daemon.post(REBUILD, headers={"Origin": DAEMON}))
    assert _reached_handler(
        daemon.post(
            REBUILD,
            headers={"Origin": "http://localhost:8400", "Host": "localhost:8400"},
        )
    )
    # Same name, other port: a page on localhost:3000 is not the daemon.
    assert daemon.post(
        REBUILD, headers={"Origin": "http://localhost:3000", "Host": "localhost:8400"}
    ).status_code == 403


def test_tauri_origins_may_write(daemon: TestClient) -> None:
    for origin in ("tauri://localhost", "https://tauri.localhost"):
        assert _reached_handler(daemon.post(REBUILD, headers={"Origin": origin})), origin


def test_http_tauri_localhost_is_not_an_app_origin(daemon: TestClient) -> None:
    """The desktop app is Tauri v1 without dangerousUseHttpScheme, so its
    Windows webview is https://tauri.localhost. Browsers and the OS resolve
    *.localhost to loopback, so http://tauri.localhost is whatever local web
    server listens on port 80: another localhost page, not the app."""
    origin = "http://tauri.localhost"
    res = daemon.post(REBUILD, headers={"Origin": origin})
    assert res.status_code == 403
    assert _error_code(res) == "ORIGIN_NOT_ALLOWED"

    read = daemon.get("/global/config", headers={"Origin": origin})
    assert "access-control-allow-origin" not in read.headers


def test_dev_origin_from_env_is_allowed(
    daemon: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Vite dev server proxies with Host rewritten and the page's Origin kept."""
    dev = "http://localhost:5274"
    assert daemon.post(REBUILD, headers={"Origin": dev}).status_code == 403

    monkeypatch.setenv("PREP_DEV_ORIGINS", f"{dev}, http://127.0.0.1:5274/ ,null")
    assert _reached_handler(daemon.post(REBUILD, headers={"Origin": dev}))
    assert _reached_handler(daemon.post(REBUILD, headers={"Origin": "http://127.0.0.1:5274"}))
    # Listing "null" never admits the opaque origin.
    assert daemon.post(REBUILD, headers={"Origin": "null"}).status_code == 403

    # The dev dashboard also calls the daemon directly (App.tsx /events and
    # SidebarPipelineQueue), so the listed origin needs CORS read access.
    preflight = daemon.options(
        REBUILD,
        headers={
            "Origin": dev,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("access-control-allow-origin") == dev


def test_other_localhost_port_gets_no_cors_read_access(daemon: TestClient) -> None:
    res = daemon.get("/health", headers={"Origin": "http://localhost:3000"})
    assert res.status_code == 200
    assert "access-control-allow-origin" not in res.headers

    preflight = daemon.options(
        "/global/config",
        headers={"Origin": "http://127.0.0.1:6123", "Access-Control-Request-Method": "PUT"},
    )
    assert "access-control-allow-origin" not in preflight.headers


def test_tauri_origin_keeps_cors_read_access(daemon: TestClient) -> None:
    res = daemon.get("/health", headers={"Origin": "tauri://localhost"})
    assert res.headers.get("access-control-allow-origin") == "tauri://localhost"


def test_origin_policy_unit_cases(monkeypatch: pytest.MonkeyPatch) -> None:
    from prep.api.security import origin_allowed

    monkeypatch.delenv("PREP_DEV_ORIGINS", raising=False)
    monkeypatch.delenv("PREP_ALLOWED_HOSTS", raising=False)
    def allowed(origin: str | None) -> bool:
        return origin_allowed(origin, scheme="http", host="127.0.0.1:8400")

    assert allowed(None)
    assert allowed("http://127.0.0.1:8400")
    assert allowed("HTTP://127.0.0.1:8400")
    assert allowed("tauri://localhost")
    assert not allowed("null")
    assert not allowed("")
    assert not allowed("http://127.0.0.1:8400/")
    assert not allowed("https://127.0.0.1:8400")
    assert not allowed("http://localhost.evil.com")
    assert not allowed("http://127.0.0.1.evil.tld")
    # Same-origin only counts for a loopback Host, whatever order the
    # middlewares run in.
    assert not origin_allowed(
        "http://attacker.example:8400", scheme="http", host="attacker.example:8400"
    )
    assert not origin_allowed("http://127.0.0.1:8400", scheme="http", host=None)


# ── MCP routes on the daemon ────────────────────────────────────


@pytest.fixture()
def no_sse_session(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail fast instead of streaming forever if an Origin check lets a GET through."""
    from prep.api.routers import mcp_sse

    def _must_not_open(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("the Origin check let an SSE session open")

    monkeypatch.setattr(mcp_sse, "_new_session_server", _must_not_open)


def test_mcp_message_requires_allowed_origin(daemon: TestClient) -> None:
    res = daemon.post("/mcp/message?sessionId=nope", headers={"Origin": EVIL}, json={})
    assert res.status_code == 403
    # No Origin: mcp-remote and other native clients reach the route.
    res = daemon.post("/mcp/message?sessionId=nope", json={})
    assert res.status_code == 404
    assert "Session not found" in res.text


def test_mcp_message_route_checks_origin_on_its_own(monkeypatch: pytest.MonkeyPatch) -> None:
    """The route refuses a foreign Origin even when mounted without the daemon's guard."""
    from prep.api.routers import mcp_sse

    monkeypatch.delenv("PREP_DEV_ORIGINS", raising=False)
    bare = FastAPI()
    bare.include_router(mcp_sse.router)
    client = TestClient(bare, base_url=DAEMON)

    for origin in (EVIL, "null", "http://localhost:3000", "http://localhost.evil.com"):
        res = client.post("/mcp/message?sessionId=nope", headers={"Origin": origin}, json={})
        assert res.status_code == 403, origin
    assert client.post("/mcp/message?sessionId=nope", json={}).status_code == 404


def test_mcp_sse_rejects_other_localhost_ports(daemon: TestClient, no_sse_session: None) -> None:
    for origin in ("http://localhost:3000", "http://127.0.0.1:5999", "http://[::1]:8401", "null"):
        res = daemon.get("/mcp/sse", headers={"Origin": origin})
        assert res.status_code == 403, origin


def test_lookalike_localhost_origin_is_refused_on_daemon_mcp_routes(
    daemon: TestClient, no_sse_session: None
) -> None:
    lookalike = "http://localhost.evil.com"
    assert daemon.get("/mcp/sse", headers={"Origin": lookalike}).status_code == 403
    res = daemon.post("/mcp/message?sessionId=nope", headers={"Origin": lookalike}, json={})
    assert res.status_code == 403


# ── The standalone MCP HTTP transport (prep mcp --transport http) ──


@pytest.fixture()
def transport(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    import prep.mcp.server as mcp_server
    from prep.mcp.transport import build_http_app

    def _must_not_open(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("the Origin check let an SSE session open")

    # build_http_app imports MCPServer when it builds the app; a request that
    # gets past the checks fails here instead of streaming forever.
    monkeypatch.setattr(mcp_server, "MCPServer", _must_not_open)
    monkeypatch.delenv("PREP_ALLOWED_HOSTS", raising=False)
    monkeypatch.delenv("PREP_DEV_ORIGINS", raising=False)
    app = build_http_app(daemon_url=DAEMON, project_id=None, auto_detect=True)
    return TestClient(app, base_url="http://127.0.0.1:8401")


def test_lookalike_localhost_origin_is_refused_on_standalone_transport(
    transport: TestClient,
) -> None:
    for origin in ("http://localhost.evil.com", "http://127.0.0.1.evil.tld", "null", EVIL):
        assert transport.get("/sse", headers={"Origin": origin}).status_code == 403, origin
        res = transport.post("/message?sessionId=nope", headers={"Origin": origin}, json={})
        assert res.status_code == 403, origin

    # Native clients send no Origin and reach the route.
    assert transport.post("/message?sessionId=nope", json={}).status_code == 404
    # The transport's own origin is same-origin.
    res = transport.post(
        "/message?sessionId=nope", headers={"Origin": "http://127.0.0.1:8401"}, json={}
    )
    assert res.status_code == 404


def test_standalone_transport_accepts_listed_dev_origin(
    transport: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PREP_DEV_ORIGINS", "http://localhost:5274")
    res = transport.post(
        "/message?sessionId=nope", headers={"Origin": "http://localhost:5274"}, json={}
    )
    assert res.status_code == 404


def test_standalone_transport_rejects_foreign_host(transport: TestClient) -> None:
    res = transport.post(
        "/message?sessionId=nope", headers={"Host": "attacker.example:8401"}, json={}
    )
    assert res.status_code == 403
    res = transport.post("/message?sessionId=nope", headers={"Host": "localhost:8401"}, json={})
    assert res.status_code == 404


# ── Non-loopback binds ──────────────────────────────────────────


def test_bind_host_warning_names_the_allowlist(monkeypatch: pytest.MonkeyPatch) -> None:
    """A client that connects through the bind address sends it as Host, so a
    non-loopback bind without PREP_ALLOWED_HOSTS refuses its own clients (the
    VS Code extension uses one setting for both)."""
    from prep.api.security import bind_host_warning

    monkeypatch.delenv("PREP_ALLOWED_HOSTS", raising=False)
    for host in ("127.0.0.1", "localhost", "LOCALHOST", "::1", "[::1]"):
        assert bind_host_warning(host) is None, host

    for host in ("0.0.0.0", "192.168.1.5", "::", "build-box.lan"):
        message = bind_host_warning(host)
        assert message is not None, host
        assert "PREP_ALLOWED_HOSTS" in message, host
        assert host in message, host

    monkeypatch.setenv("PREP_ALLOWED_HOSTS", "192.168.1.5,build-box.lan")
    assert bind_host_warning("192.168.1.5") is None
    assert bind_host_warning("build-box.lan") is None
    assert bind_host_warning("0.0.0.0") is not None


def test_prep_serve_warns_on_a_non_loopback_bind(monkeypatch: pytest.MonkeyPatch) -> None:
    """``prep serve --host`` prints the warning before the server starts.

    run_daemon, configure and mount_dashboard are stubbed so nothing binds a
    port or touches a data directory; the CLI and the security module run
    as shipped.
    """
    from typer.testing import CliRunner

    import prep.api.shutdown as shutdown
    import prep.cli as cli

    runs: list[dict[str, Any]] = []
    monkeypatch.setattr(shutdown, "run_daemon", lambda *_a, **k: runs.append(k))
    monkeypatch.setattr(server, "configure", lambda *_a, **_k: None)
    monkeypatch.setattr(server, "mount_dashboard", lambda *_a, **_k: None)
    monkeypatch.delenv("PREP_ALLOWED_HOSTS", raising=False)
    runner = CliRunner()

    res = runner.invoke(cli.app, ["serve", "--host", "0.0.0.0", "--port", "18999"])
    assert res.exit_code == 0, res.output
    assert "PREP_ALLOWED_HOSTS" in res.output
    assert runs[-1]["host"] == "0.0.0.0"

    res = runner.invoke(cli.app, ["serve", "--port", "18999"])
    assert res.exit_code == 0, res.output
    assert "PREP_ALLOWED_HOSTS" not in res.output
    assert runs[-1]["host"] == "127.0.0.1"


# ── Dev origins in the daemon's supervisors ─────────────────────

REPO = Path(__file__).resolve().parents[1]
INSTALL_LAUNCHAGENT = REPO / "scripts" / "install_launchagent.sh"
DEV_ORIGINS_HELPER = REPO / "scripts" / "dev_origins.sh"
DASHBOARD_DEV_ORIGINS = ("http://127.0.0.1:5274", "http://localhost:5274")


def _launchagent_plist(tmp_path: Path, extra_env: dict[str, str] | None = None) -> dict:
    """Render the launchagent plist without installing it.

    A stub launchctl on PATH records any call, so a regression that made the
    print action install the agent fails here instead of touching launchd.
    """
    stub_bin = tmp_path / "bin"
    stub_bin.mkdir()
    called = tmp_path / "launchctl-called"
    launchctl = stub_bin / "launchctl"
    launchctl.write_text(f"#!/bin/sh\ntouch '{called}'\nexit 99\n")
    launchctl.chmod(0o755)
    home = tmp_path / "home"
    home.mkdir()
    env = {"PATH": f"{stub_bin}:/usr/bin:/bin", "HOME": str(home), **(extra_env or {})}

    res = subprocess.run(
        ["bash", str(INSTALL_LAUNCHAGENT), "--print-plist"],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert not called.exists(), "printing the plist must not call launchctl"
    assert not any(home.iterdir()), "printing the plist must not write under HOME"
    assert res.returncode == 0, res.stderr
    plist: dict = plistlib.loads(res.stdout.encode())
    return plist


def test_launchagent_plist_lists_the_dashboard_dev_origins(tmp_path: Path) -> None:
    """The launchagent's daemon is the one the dashboard dev server proxies to
    when it runs on its own (the uat-orchestrator and playwright-smoke
    workflows), so it needs the dev origins as much as dev.sh's daemon does."""
    env_vars = _launchagent_plist(tmp_path)["EnvironmentVariables"]
    origins = env_vars["PREP_DEV_ORIGINS"].split(",")
    for origin in DASHBOARD_DEV_ORIGINS:
        assert origin in origins, origin
    # The other keys the bootstrap needs are unchanged.
    for key in ("PREP_PROJECT_ROOT", "PREP_DAEMON_PORT", "PREP_PYTHON_BIN", "PREP_AGENT_LOG_DIR"):
        assert env_vars.get(key), key


def test_launchagent_and_dev_sh_allow_the_same_dev_origins(tmp_path: Path) -> None:
    """Both supervisors take the list from one helper, so whichever of them
    owns :8400, the same pages work."""
    plist_origins = _launchagent_plist(tmp_path)["EnvironmentVariables"]["PREP_DEV_ORIGINS"]
    helper = subprocess.run(
        ["bash", "-c", 'source "$1" && prep_dev_origins', "_", str(DEV_ORIGINS_HELPER)],
        env={"PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert helper.returncode == 0, helper.stderr
    assert helper.stdout.strip() == plist_origins

    dev_sh = (REPO / "scripts" / "dev.sh").read_text()
    assert "dev_origins.sh" in dev_sh
    assert "prep_dev_origins" in dev_sh


def test_launchagent_plist_keeps_an_existing_dev_origins_value(tmp_path: Path) -> None:
    env_vars = _launchagent_plist(
        tmp_path, {"PREP_DEV_ORIGINS": "http://localhost:9999"}
    )["EnvironmentVariables"]
    origins = env_vars["PREP_DEV_ORIGINS"].split(",")
    assert origins[0] == "http://localhost:9999"
    for origin in DASHBOARD_DEV_ORIGINS:
        assert origin in origins, origin


def test_launchagent_daemon_serves_the_dashboard_dev_server(
    daemon: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """End to end: the plist's environment admits the dev server's proxied
    writes and gives its direct calls CORS read access on the real app."""
    dev = "http://127.0.0.1:5274"
    assert daemon.post(REBUILD, headers={"Origin": dev}).status_code == 403

    env_vars = _launchagent_plist(tmp_path)["EnvironmentVariables"]
    monkeypatch.setenv("PREP_DEV_ORIGINS", env_vars["PREP_DEV_ORIGINS"])
    for origin in DASHBOARD_DEV_ORIGINS:
        assert _reached_handler(daemon.post(REBUILD, headers={"Origin": origin})), origin
        read = daemon.get("/health", headers={"Origin": origin})
        assert read.headers.get("access-control-allow-origin") == origin, origin
