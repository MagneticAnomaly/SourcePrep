"""The daemon exits when it is asked to stop, whoever is still connected.

uvicorn answers Ctrl-C and SIGTERM by closing the port and then waiting for
every open connection to finish, with no limit unless it is given one. The
dashboard's ``/events`` stream never finishes by itself, so a daemon with a
dashboard tab open used to close its port and stay alive until the tab went
away.

Two things end that wait (``prep.api.shutdown``):

- ``/events`` and an MCP client's ``/mcp/sse`` see the stop request and end,
  so stopping with a dashboard or an agent attached is immediate and quiet.
- Anything still open after the grace period is cancelled by uvicorn.

``prep mcp --transport http`` is a second server that carries an MCP stream,
on its own port. It stops the same way.
"""

from __future__ import annotations

import asyncio
import functools
import os
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Awaitable, Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from starlette.requests import Request

import prep
import prep.api.routers.mcp_sse as mcp_sse
import prep.api.shutdown as shutdown
import prep.server as server

GRACE_ENV = "PREP_SHUTDOWN_GRACE_SEC"


# ── the grace period ────────────────────────────────────────────


def test_grace_defaults_to_five_seconds(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(GRACE_ENV, raising=False)
    assert shutdown.shutdown_grace_seconds() == 5


def test_grace_follows_the_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(GRACE_ENV, "12")
    assert shutdown.shutdown_grace_seconds() == 12


def test_zero_grace_means_no_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(GRACE_ENV, "0")
    assert shutdown.shutdown_grace_seconds() == 0


def test_negative_grace_is_no_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(GRACE_ENV, "-3")
    assert shutdown.shutdown_grace_seconds() == 0


@pytest.mark.parametrize("raw", ["soon", "", "1.5"])
def test_unreadable_grace_falls_back_to_the_default(
    raw: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(GRACE_ENV, raw)
    assert shutdown.shutdown_grace_seconds() == 5


# ── streams can tell that the daemon is stopping ────────────────


def test_an_app_with_no_recorded_server_is_not_stopping() -> None:
    """Under a TestClient, or behind the reloader, nobody records a server."""
    assert shutdown.daemon_stopping(FastAPI()) is False


def test_an_app_is_stopping_once_its_server_is_told_to_exit() -> None:
    app = FastAPI()
    app.state.uvicorn_server = SimpleNamespace(should_exit=False)
    assert shutdown.daemon_stopping(app) is False

    app.state.uvicorn_server.should_exit = True
    assert shutdown.daemon_stopping(app) is True


async def test_events_stream_ends_once_the_daemon_is_stopping() -> None:
    from prep.api.routers.system import events_endpoint

    app = FastAPI()
    app.state.uvicorn_server = SimpleNamespace(should_exit=False)
    response = await events_endpoint(SimpleNamespace(app=app))  # type: ignore[arg-type]
    chunks = response.body_iterator
    assert await asyncio.wait_for(anext(chunks), timeout=2) == ": connected\n\n"

    app.state.uvicorn_server.should_exit = True

    rest = asyncio.ensure_future(_collect(chunks))
    try:
        assert await _ended(rest, within=2), "still open 2s after the stop request"
        assert rest.result() == []
    finally:
        await _abandon(rest)


async def _collect(chunks: Any) -> list[Any]:
    return [chunk async for chunk in chunks]


async def _ended(rest: asyncio.Future[list[Any]], *, within: float) -> bool:
    """Whether the stream being collected ends within that many seconds.

    asyncio.wait, not wait_for: these streams swallow a cancellation and end
    normally, so a wait_for timeout would look like the stream ending.
    """
    done, _pending = await asyncio.wait({rest}, timeout=within)
    return bool(done)


async def _abandon(rest: asyncio.Future[list[Any]]) -> None:
    rest.cancel()
    await asyncio.gather(rest, return_exceptions=True)


# ── an MCP client's stream ends on the stop request too ─────────
#
# Two servers carry one: the daemon at /mcp/sse and `prep mcp --transport
# http` at /sse. Each test here runs against both.


class _SessionServer:
    """Stands in for the MCPServer behind one MCP session. A request stays
    unanswered until ``answer`` is set."""

    def __init__(self, *, fails: bool = False) -> None:
        self.answer = asyncio.Event()
        self.fails = fails
        self.closed = False
        self._notification_callback: Any = None

    async def handle_request(self, body: dict[str, Any]) -> dict[str, Any]:
        await self.answer.wait()
        if self.fails:
            raise RuntimeError("the tool call failed")
        return {"jsonrpc": "2.0", "id": body["id"], "result": {}}

    async def close(self) -> None:
        self.closed = True


def _mcp_request(app: FastAPI, *, body: bytes = b"") -> Request:
    """What an MCP client sends: no Origin header, the daemon's own Host."""

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": body, "more_body": False}

    scope = {
        "type": "http",
        "method": "POST" if body else "GET",
        "scheme": "http",
        "path": "/mcp/message" if body else "/mcp/sse",
        "query_string": b"",
        "headers": [(b"host", b"127.0.0.1:8400")],
        "server": ("127.0.0.1", 8400),
        "app": app,
    }
    return Request(scope, receive)


# An open MCP stream on a running server: the app, the stream's remaining
# chunks, and a call that sends the session one client request.
_Send = Callable[[bytes], Awaitable[Any]]
_OpenStream = tuple[FastAPI, Any, _Send]


async def _after_endpoint_event(response: Any, message_route: str) -> tuple[Any, str]:
    """The stream's remaining chunks and the session id from its first event."""
    chunks = response.body_iterator
    endpoint = await asyncio.wait_for(anext(chunks), timeout=2)
    assert endpoint.startswith(f"event: endpoint\ndata: {message_route}?sessionId=")
    return chunks, endpoint.strip().rpartition("sessionId=")[2]


async def _open_daemon_stream(
    monkeypatch: pytest.MonkeyPatch, session_server: _SessionServer
) -> _OpenStream:
    monkeypatch.setattr(mcp_sse, "_new_session_server", lambda: session_server)
    app = FastAPI()
    app.state.uvicorn_server = SimpleNamespace(should_exit=False)
    chunks, session_id = await _after_endpoint_event(
        await mcp_sse.mcp_sse(_mcp_request(app)), "/mcp/message"
    )

    async def send(body: bytes) -> Any:
        return await mcp_sse.mcp_message(_mcp_request(app, body=body), sessionId=session_id)

    return app, chunks, send


async def _open_standalone_stream(
    monkeypatch: pytest.MonkeyPatch, session_server: _SessionServer
) -> _OpenStream:
    import prep.mcp.server as mcp_server
    from prep.mcp.transport import build_http_app

    # build_http_app looks MCPServer up when it builds the app.
    monkeypatch.setattr(mcp_server, "MCPServer", lambda **_k: session_server)
    app = build_http_app(daemon_url="http://127.0.0.1:1", project_id=None, auto_detect=True)
    app.state.uvicorn_server = SimpleNamespace(should_exit=False)
    endpoints = {route.path: route.endpoint for route in app.routes}  # type: ignore[attr-defined]
    chunks, session_id = await _after_endpoint_event(
        await endpoints["/sse"](_mcp_request(app)), "/message"
    )

    async def send(body: bytes) -> Any:
        return await endpoints["/message"](_mcp_request(app, body=body), sessionId=session_id)

    return app, chunks, send


@pytest.fixture(params=[_open_daemon_stream, _open_standalone_stream], ids=["daemon", "standalone"])
def open_stream(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> Callable[[_SessionServer], Awaitable[_OpenStream]]:
    """Opens an MCP stream on one of the two servers that carry one."""
    return functools.partial(request.param, monkeypatch)


async def test_mcp_stream_ends_once_its_server_is_stopping(
    open_stream: Callable[[_SessionServer], Awaitable[_OpenStream]],
) -> None:
    session_server = _SessionServer()
    app, chunks, _send = await open_stream(session_server)

    app.state.uvicorn_server.should_exit = True

    rest = asyncio.ensure_future(_collect(chunks))
    try:
        assert await _ended(rest, within=2), "still open 2s after the stop request"
        assert rest.result() == []
        assert session_server.closed
    finally:
        await _abandon(rest)


async def test_mcp_stream_answers_a_request_in_flight_before_it_ends(
    open_stream: Callable[[_SessionServer], Awaitable[_OpenStream]],
) -> None:
    """uvicorn finishes a request it has already accepted before it exits, so
    the answer exists either way. Ending the stream first would throw it away."""
    session_server = _SessionServer()
    app, chunks, send = await open_stream(session_server)
    accepted = await send(b'{"jsonrpc": "2.0", "id": 7, "method": "tools/call"}')
    assert accepted.status_code == 202

    app.state.uvicorn_server.should_exit = True

    rest = asyncio.ensure_future(_collect(chunks))
    try:
        assert not await _ended(rest, within=0.6), "ended with a request unanswered"

        session_server.answer.set()

        assert await _ended(rest, within=2), "still open 2s after the last answer"
        assert rest.result() == [
            'event: message\ndata: {"jsonrpc": "2.0", "id": 7, "result": {}}\n\n'
        ]
    finally:
        await _abandon(rest)


async def test_mcp_stream_ends_when_the_request_in_flight_fails(
    open_stream: Callable[[_SessionServer], Awaitable[_OpenStream]],
) -> None:
    """A request that raises has no answer to wait for."""
    session_server = _SessionServer(fails=True)
    app, chunks, send = await open_stream(session_server)
    await send(b'{"jsonrpc": "2.0", "id": 7, "method": "tools/call"}')

    app.state.uvicorn_server.should_exit = True
    session_server.answer.set()

    rest = asyncio.ensure_future(_collect(chunks))
    try:
        assert await _ended(rest, within=2), "still open 2s after the request failed"
        assert rest.result() == []
    finally:
        await _abandon(rest)


# ── run_daemon: uvicorn with a bounded stop and a recorded server ──


def _fake_uvicorn_server(
    monkeypatch: pytest.MonkeyPatch,
    *,
    started: bool = True,
    raises: type[BaseException] | None = None,
) -> list[Any]:
    """Swap uvicorn.Server for one that returns at once. uvicorn.Config stays
    real, so an option uvicorn does not know is still refused."""
    import uvicorn

    made: list[Any] = []

    class FakeServer:
        def __init__(self, config: Any) -> None:
            self.config = config
            self.started = started
            self.should_exit = False
            made.append(self)

        def run(self) -> None:
            if raises is not None:
                raise raises()

        async def serve(self) -> None:
            self.run()

    monkeypatch.setattr(uvicorn, "Server", FakeServer)
    return made


def test_run_daemon_bounds_the_shutdown_wait(monkeypatch: pytest.MonkeyPatch) -> None:
    made = _fake_uvicorn_server(monkeypatch)
    monkeypatch.setenv(GRACE_ENV, "7")

    shutdown.run_daemon(FastAPI(), host="127.0.0.1", port=18999)

    config = made[0].config
    assert (config.host, config.port) == ("127.0.0.1", 18999)
    assert config.timeout_graceful_shutdown == 7


def test_run_daemon_records_its_server_on_the_app(monkeypatch: pytest.MonkeyPatch) -> None:
    made = _fake_uvicorn_server(monkeypatch)
    app = FastAPI()

    shutdown.run_daemon(app, host="127.0.0.1", port=18999)

    assert app.state.uvicorn_server is made[0]


def test_run_daemon_treats_ctrl_c_as_a_clean_exit(monkeypatch: pytest.MonkeyPatch) -> None:
    """uvicorn re-raises Ctrl-C once it has shut down; uvicorn.run swallows it."""
    _fake_uvicorn_server(monkeypatch, raises=KeyboardInterrupt)

    shutdown.run_daemon(FastAPI(), host="127.0.0.1", port=18999)


def test_run_daemon_exits_3_when_the_app_fails_to_start(monkeypatch: pytest.MonkeyPatch) -> None:
    """The exit code uvicorn.run gives a failed startup."""
    _fake_uvicorn_server(monkeypatch, started=False)

    with pytest.raises(SystemExit) as stopped:
        shutdown.run_daemon(FastAPI(), host="127.0.0.1", port=18999)

    assert stopped.value.code == 3


async def test_standalone_mcp_server_bounds_the_shutdown_wait(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """run_http serves ``prep mcp --transport http``."""
    from prep.mcp.transport import run_http

    made = _fake_uvicorn_server(monkeypatch)
    monkeypatch.setenv(GRACE_ENV, "7")

    await run_http(
        daemon_url="http://127.0.0.1:1",
        project_id=None,
        auto_detect=True,
        host="127.0.0.1",
        port=18999,
    )

    config = made[0].config
    assert (config.host, config.port) == ("127.0.0.1", 18999)
    assert config.timeout_graceful_shutdown == 7


# ── every way of starting the daemon goes through it ────────────


@pytest.fixture
def daemon_runs(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Each run_daemon call. Nothing binds a port or touches a data
    directory: configure and mount_dashboard are stubbed."""
    runs: list[dict[str, Any]] = []
    monkeypatch.setattr(shutdown, "run_daemon", lambda app, **k: runs.append({"app": app, **k}))
    monkeypatch.setattr(server, "configure", lambda *_a, **_k: None)
    monkeypatch.setattr(server, "mount_dashboard", lambda *_a, **_k: None)
    return runs


def test_prep_serve_runs_the_daemon(
    daemon_runs: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    from typer.testing import CliRunner

    import prep.cli as cli

    monkeypatch.setattr(cli, "_engine_installed", lambda: True)

    res = CliRunner().invoke(cli.app, ["serve", "--port", "18999"])

    assert res.exit_code == 0, res.output
    assert daemon_runs == [{"app": server.app, "host": "127.0.0.1", "port": 18999}]


def test_prep_serve_reload_bounds_the_shutdown_wait(
    daemon_runs: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The reloader runs the app in a child process from an import string, so
    it keeps uvicorn.run. Its streams cannot see the stop; the grace period
    still ends the wait."""
    import uvicorn
    from typer.testing import CliRunner

    import prep.cli as cli

    reloads: list[tuple[tuple[Any, ...], dict[str, Any]]] = []
    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: reloads.append((a, k)))
    monkeypatch.setattr(cli, "_engine_installed", lambda: True)
    monkeypatch.setenv(GRACE_ENV, "7")

    res = CliRunner().invoke(cli.app, ["serve", "--reload", "--port", "18999"])

    assert res.exit_code == 0, res.output
    assert daemon_runs == []
    (args, kwargs) = reloads[0]
    assert args == ("prep.server:app",)
    assert kwargs == {
        "host": "127.0.0.1",
        "port": 18999,
        "reload": True,
        "timeout_graceful_shutdown": 7,
    }


def test_python_m_prep_server_runs_the_daemon(
    daemon_runs: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The sidecar build's entry point (scripts/build_sidecar.sh)."""
    monkeypatch.setattr(sys, "argv", ["prep.server", "--port", "18999"])

    server.main()

    assert daemon_runs == [{"app": server.app, "host": "127.0.0.1", "port": 18999}]


# ── real servers, real connections, real signals ────────────────

posix_only = pytest.mark.skipif(sys.platform == "win32", reason="POSIX stop signals")

STARTS_WITHIN = 90.0

# A running server: its process, its port and its log.
_Server = AbstractContextManager[tuple[subprocess.Popen[bytes], int, Path]]


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _tail(log: Path, lines: int = 25) -> str:
    return "\n".join(log.read_text(errors="replace").splitlines()[-lines:])


@contextmanager
def _prep_server(
    tmp_path: Path, *command: str, grace: int, is_up: Callable[[str], bool]
) -> Iterator[tuple[subprocess.Popen[bytes], int, Path]]:
    """``prep <command> --port <a free port>`` as shipped, with an empty data
    directory. Yields once ``is_up`` says the server at that address answers."""
    port = _free_port()
    log = tmp_path / "server.log"
    src = str(Path(prep.__file__).resolve().parents[1])
    env = {
        **os.environ,
        "PREP_DATA_DIR": str(tmp_path / "data"),
        "PYTHONPATH": os.pathsep.join(filter(None, [src, os.environ.get("PYTHONPATH")])),
        GRACE_ENV: str(grace),
    }
    with log.open("wb") as out:
        proc = subprocess.Popen(
            [sys.executable, "-m", "prep.cli", *command, "--port", str(port)],
            cwd=tmp_path,
            env=env,
            stdout=out,
            stderr=subprocess.STDOUT,
        )
    name = f"prep {command[0]}"
    try:
        deadline = time.monotonic() + STARTS_WITHIN
        while True:
            if proc.poll() is not None:
                pytest.fail(f"{name} exited at startup ({proc.returncode})\n{_tail(log)}")
            try:
                if is_up(f"http://127.0.0.1:{port}"):
                    break
            except httpx.HTTPError:
                pass
            if time.monotonic() > deadline:
                pytest.fail(f"{name} not up after {STARTS_WITHIN:.0f}s\n{_tail(log)}")
            time.sleep(0.2)
        yield proc, port, log
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=30)


def _daemon(tmp_path: Path, *, grace: int) -> _Server:
    """``prep serve``, up once /health answers."""
    pytest.importorskip("prep_engine")  # prep serve refuses to start without it
    return _prep_server(
        tmp_path,
        "serve",
        grace=grace,
        is_up=lambda url: httpx.get(f"{url}/health", timeout=2.0).status_code == 200,
    )


def _standalone_mcp_server(tmp_path: Path, *, grace: int) -> _Server:
    """``prep mcp --transport http``, up once it refuses an unknown session.
    No daemon runs behind it: a client can hold a stream open without one."""
    return _prep_server(
        tmp_path,
        "mcp",
        "--transport",
        "http",
        "--daemon",
        "http://127.0.0.1:1",
        grace=grace,
        is_up=lambda url: (
            httpx.post(f"{url}/message?sessionId=none", json={}, timeout=2.0).status_code == 404
        ),
    )


def _expect_exit(proc: subprocess.Popen[bytes], *, within: float, log: Path, after: str) -> None:
    try:
        proc.wait(timeout=within)
    except subprocess.TimeoutExpired:
        pytest.fail(f"still running {within:.0f}s after {after}\n{_tail(log)}")


def _shutdown_output(log: Path) -> str:
    """What the daemon printed from the moment it was told to stop."""
    return log.read_text(errors="replace").partition("Shutting down")[2]


both_stop_signals = pytest.mark.parametrize(
    "stop_signal", [signal.SIGINT, signal.SIGTERM], ids=["ctrl-c", "sigterm"]
)


def _stop_holding(server: _Server, path: str, first_line: str, stop_signal: signal.Signals) -> Path:
    """Stop a server while a client holds the stream at ``path`` open, and
    give back the server's log.

    The server's grace period has to be far longer than the time allowed
    here. It then exits in time only if the stream ends itself.
    """
    with server as (proc, port, log):
        with httpx.Client(timeout=httpx.Timeout(10.0, read=None)) as client:
            with client.stream("GET", f"http://127.0.0.1:{port}{path}") as stream:
                # Keep the iterator: httpx closes the connection as soon as an
                # abandoned one is collected, and the stream must stay open.
                lines = stream.iter_lines()
                assert next(lines) == first_line

                proc.send_signal(stop_signal)
                _expect_exit(proc, within=10, log=log, after=f"{stop_signal.name} with {path} open")
    return log


def _daemon_stops_at_once_holding(
    path: str, first_line: str, stop_signal: signal.Signals, tmp_path: Path
) -> None:
    log = _stop_holding(_daemon(tmp_path, grace=120), path, first_line, stop_signal)

    printed = _shutdown_output(log)
    assert "Application shutdown complete" in printed
    assert "timeout graceful shutdown exceeded" not in printed
    assert "Traceback" not in printed


@posix_only
@both_stop_signals
def test_daemon_stops_at_once_with_a_dashboard_tab_open(
    stop_signal: signal.Signals, tmp_path: Path
) -> None:
    _daemon_stops_at_once_holding("/events", ": connected", stop_signal, tmp_path)


@posix_only
@both_stop_signals
def test_daemon_stops_at_once_with_an_mcp_client_attached(
    stop_signal: signal.Signals, tmp_path: Path
) -> None:
    _daemon_stops_at_once_holding("/mcp/sse", "event: endpoint", stop_signal, tmp_path)


@posix_only
@both_stop_signals
def test_standalone_mcp_server_stops_at_once_with_a_client_attached(
    stop_signal: signal.Signals, tmp_path: Path
) -> None:
    log = _stop_holding(
        _standalone_mcp_server(tmp_path, grace=120), "/sse", "event: endpoint", stop_signal
    )

    printed = log.read_text(errors="replace")
    assert "timeout graceful shutdown exceeded" not in printed
    assert "Traceback" not in printed


@posix_only
def test_daemon_stops_after_the_grace_period_when_a_client_never_finishes(
    tmp_path: Path,
) -> None:
    """A client sends half a request and goes quiet. Nothing in the app can
    end that request, so only the grace period does."""
    with _daemon(tmp_path, grace=1) as (proc, port, log):
        with socket.create_connection(("127.0.0.1", port), timeout=10) as sock:
            sock.sendall(
                b"POST /folders/list HTTP/1.1\r\n"
                b"Host: 127.0.0.1:%d\r\n"
                b"Content-Type: application/json\r\n"
                b"Content-Length: 64\r\n"
                b"\r\n"
                b"{" % port
            )
            time.sleep(1.0)  # the daemon is now waiting for the rest of the body

            proc.send_signal(signal.SIGTERM)
            _expect_exit(proc, within=15, log=log, after="SIGTERM with a request half sent")

    assert "timeout graceful shutdown exceeded" in _shutdown_output(log)
