"""The daemon's two supervisors share its port without fighting over it.

scripts/dev.sh runs scripts/daemon_watchdog.sh; the launchd agent runs
scripts/launchagent_bootstrap.sh. Each used to start a daemon whenever its
own child was gone, so with both running, the one that lost the race for
:8400 started a fresh daemon every 10-40 s. Each ran the whole FastAPI
startup and exited on "[Errno 48] address already in use"; between
2026-11-19 and 2026-11-27 that left 44,628 run logs and a 236 MB
history.log in the agent's folder.

These tests run the real scripts against a fake daemon on a free port. The
fake is started as `python -m prep.cli serve --port N`, the command line
both supervisors use, so it looks like the other supervisor's daemon.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "scripts"
BOOTSTRAP = SCRIPTS / "launchagent_bootstrap.sh"
WATCHDOG = SCRIPTS / "daemon_watchdog.sh"
LIB = SCRIPTS / "daemon_supervisor_lib.sh"
INSTALLER = SCRIPTS / "install_launchagent.sh"

# launchd starts the agent with this PATH; the tests use it for both scripts.
SYSTEM_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
HAVE_LSOF = shutil.which("lsof", path=SYSTEM_PATH) is not None

pytestmark = pytest.mark.skipif(
    sys.platform == "win32"
    or not all(shutil.which(t, path=SYSTEM_PATH) for t in ("bash", "curl", "pgrep")),
    reason="the supervisor scripts need bash, curl and pgrep",
)

FAKE_DAEMON = r"""
import http.server
import os
import sys
import time

port = int(sys.argv[sys.argv.index("--port") + 1])
with open(os.environ["FAKE_SPAWNS"], "a") as f:
    f.write(f"{os.getpid()}\n")
if os.environ.get("FAKE_ENV_DUMP"):
    with open(os.environ["FAKE_ENV_DUMP"], "w") as f:
        for key in ("TOKENIZERS_PARALLELISM", "HF_HUB_DISABLE_IMPLICIT_TOKEN"):
            f.write(f"{key}={os.environ.get(key, '')}\n")
# The real daemon runs its lifespan startup before it binds the port.
time.sleep(float(os.environ.get("FAKE_STARTUP_SEC", "0")))


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health" and os.environ.get("FAKE_HEALTH_HITS"):
            with open(os.environ["FAKE_HEALTH_HITS"], "a") as f:
                f.write("hit\n")
        body = b'{"status":"ok"}'
        self.send_response(200 if self.path == "/health" else 404)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


try:
    server = http.server.HTTPServer(("127.0.0.1", port), Handler)
except OSError as exc:
    print(f"[Errno {exc.errno}] error while attempting to bind: address already in use", flush=True)
    sys.exit(1)
server.serve_forever()
"""


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _wait_until(cond: Callable[[], bool], timeout: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if cond():
            return True
        time.sleep(0.1)
    return cond()


@contextlib.contextmanager
def _raw_listener(port: int) -> Iterator[None]:
    """Hold the port with something that is not a daemon: it accepts and
    hangs up, so GET /health gets an empty reply."""
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", port))
    srv.listen(64)
    srv.settimeout(0.2)
    stop = threading.Event()

    def serve() -> None:
        while not stop.is_set():
            try:
                conn, _ = srv.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            conn.close()

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(2)
        srv.close()


class Rig:
    """One supervisor under test, a fake daemon, and their files."""

    def __init__(self, tmp_path: Path) -> None:
        self.tmp = tmp_path
        self.port = _free_port()
        self.logs = tmp_path / "logs"
        self.stop_file = tmp_path / "stop"
        self.spawns_file = tmp_path / "spawns"
        self.env_dump = tmp_path / "daemon_env"
        self.health_hits = tmp_path / "health_hits"
        self.project = tmp_path / "project"
        venv_bin = self.project / ".venv" / "bin"
        venv_bin.mkdir(parents=True)
        (tmp_path / "home").mkdir()
        fake = tmp_path / "fake_daemon.py"
        fake.write_text(FAKE_DAEMON)
        # The watchdog runs <root>/.venv/bin/python; the agent gets it from
        # PREP_PYTHON_BIN. exec keeps the pid, so lsof and pgrep see the fake.
        self.python = venv_bin / "python"
        self.python.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{fake}" "$@"\n')
        self.python.chmod(0o755)
        self._procs: list[subprocess.Popen[bytes]] = []
        self._other: subprocess.Popen[bytes] | None = None

    def _env(self, **extra: str) -> dict[str, str]:
        env = {
            "PATH": SYSTEM_PATH,
            "HOME": str(self.tmp / "home"),
            # Never the live /tmp/prep_daemon_stop: the real supervisors read it.
            "PREP_DAEMON_STOP_FILE": str(self.stop_file),
            "PREP_SUPERVISOR_POLL_SEC": "1",
            "PREP_SUPERVISOR_HEALTH_TIMEOUT_SEC": "1",
            "FAKE_SPAWNS": str(self.spawns_file),
            "FAKE_ENV_DUMP": str(self.env_dump),
        }
        env.update(extra)
        return env

    def start(
        self, supervisor: str, script: Path | None = None, **extra: str
    ) -> subprocess.Popen[bytes]:
        if supervisor == "agent":
            cmd = ["bash", str(script or BOOTSTRAP)]
            env = self._env(
                PREP_PROJECT_ROOT=str(self.project),
                PREP_DAEMON_PORT=str(self.port),
                PREP_PYTHON_BIN=str(self.python),
                PREP_AGENT_LOG_DIR=str(self.logs),
                **extra,
            )
        else:
            cmd = ["bash", str(script or WATCHDOG)]
            env = self._env(
                PROJECT_ROOT=str(self.project),
                DAEMON_PORT=str(self.port),
                LOG_DIR=str(self.logs),
                **extra,
            )
        out = open(self.tmp / f"{supervisor}.out", "ab")  # noqa: SIM115 - closed with the process
        proc = subprocess.Popen(
            cmd, env=env, stdout=out, stderr=subprocess.STDOUT, start_new_session=True
        )
        out.close()
        self._procs.append(proc)
        return proc

    def start_other_daemon(self, startup_sec: float = 0) -> subprocess.Popen[bytes]:
        """A daemon the supervisor under test did not start, as the other
        supervisor's would be."""
        marker = self.tmp / "other_spawns"
        env = self._env(
            FAKE_SPAWNS=str(marker),
            FAKE_STARTUP_SEC=str(startup_sec),
            FAKE_HEALTH_HITS=str(self.health_hits),
        )
        del env["FAKE_ENV_DUMP"]
        proc = subprocess.Popen(
            [str(self.python), "-m", "prep.cli", "serve", "--port", str(self.port)],
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        self._procs.append(proc)
        self._other = proc
        assert _wait_until(marker.exists), "the other daemon did not start"
        if startup_sec == 0:
            assert _wait_until(self.healthy), "the other daemon did not come up"
        return proc

    def stop_other_daemon(self) -> None:
        assert self._other is not None
        self._other.terminate()
        self._other.wait(5)  # reap it, or pgrep may still list it

    def spawns(self) -> list[str]:
        return self.spawns_file.read_text().split() if self.spawns_file.exists() else []

    def history(self) -> str:
        hist = self.logs / "history.log"
        return hist.read_text() if hist.exists() else ""

    def run_logs(self) -> list[str]:
        return sorted(p.name for p in self.logs.glob("daemon_*.log"))

    def health_hit_count(self) -> int:
        return len(self.health_hits.read_text().split()) if self.health_hits.exists() else 0

    def healthy(self) -> bool:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/health", timeout=1) as r:
                return bool(r.status == 200)
        except OSError:
            return False

    def daemon_env(self) -> dict[str, str]:
        lines = self.env_dump.read_text().splitlines()
        return dict(line.split("=", 1) for line in lines)

    def close(self) -> None:
        for proc in self._procs:
            if proc.poll() is not None:
                continue
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGKILL)
                proc.wait(5)


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[Rig]:
    r = Rig(tmp_path)
    try:
        yield r
    finally:
        r.close()


SUPERVISORS = ["agent", "watchdog"]


# ── A healthy daemon already serves the port ─────────────────────


@pytest.mark.parametrize("supervisor", SUPERVISORS)
def test_supervisor_waits_while_another_daemon_serves_the_port(rig: Rig, supervisor: str) -> None:
    other = rig.start_other_daemon()
    hits_before = rig.health_hit_count()
    rig.start(supervisor)

    assert _wait_until(lambda: "served by a healthy daemon" in rig.history(), 10)
    time.sleep(3)  # three more checks
    assert rig.spawns() == [], "started a daemon onto a port another daemon serves"
    history = rig.history()
    assert history.count("served by a healthy daemon") == 1, "logs once, not once per check"
    if HAVE_LSOF:
        assert f"pid {other.pid}" in history
    # Steady-state checks are a bare TCP connect: the serving daemon gets one
    # GET /health when the supervisor starts waiting, not one per check.
    assert rig.health_hit_count() - hits_before == 1


@pytest.mark.parametrize("supervisor", SUPERVISORS)
def test_supervisor_takes_over_when_the_other_daemon_goes_away(rig: Rig, supervisor: str) -> None:
    rig.start_other_daemon()
    rig.start(supervisor)
    assert _wait_until(lambda: "served by a healthy daemon" in rig.history(), 10)

    rig.stop_other_daemon()
    assert _wait_until(lambda: len(rig.spawns()) == 1, 15), rig.history()
    assert _wait_until(rig.healthy, 10)
    assert "is free after" in rig.history()


def _live_daemons(port: int) -> list[str]:
    res = subprocess.run(
        ["pgrep", "-f", f"prep[.]cli serve --port {port}( |$)"],
        capture_output=True,
        text=True,
    )
    return res.stdout.split()


def test_both_supervisors_on_one_port_keep_exactly_one_daemon(rig: Rig) -> None:
    """The 2026-11-27 setup: dev.sh's watchdog and the agent, both loaded.
    Killing the serving daemon gets one replacement, not a respawn loop."""
    rig.start("watchdog")
    assert _wait_until(lambda: len(rig.spawns()) == 1, 10)
    assert _wait_until(rig.healthy, 10)
    rig.start("agent")
    assert _wait_until(lambda: "[agent]" in rig.history() and "served by" in rig.history(), 10)
    time.sleep(2)
    assert len(rig.spawns()) == 1

    os.kill(int(rig.spawns()[0]), signal.SIGKILL)
    assert _wait_until(lambda: len(rig.spawns()) == 2, 15), rig.history()
    assert _wait_until(rig.healthy, 10)
    # Past the watchdog's 5 s crash cooldown, so both have looked again.
    time.sleep(8)
    assert len(rig.spawns()) == 2, rig.history()
    assert len(_live_daemons(rig.port)) == 1
    assert "[Errno 48]" not in rig.history()


# ── Something holds the port but is not a healthy daemon ─────────


@pytest.mark.parametrize("supervisor", SUPERVISORS)
def test_supervisor_does_not_spawn_onto_a_port_held_by_something_else(
    rig: Rig, supervisor: str
) -> None:
    with _raw_listener(rig.port):
        proc = rig.start(supervisor)
        assert _wait_until(lambda: "does not answer /health" in rig.history(), 10)
        time.sleep(2)
        assert rig.spawns() == []
        if HAVE_LSOF:
            assert f"pid {os.getpid()}" in rig.history()

        # The stop file still works while the supervisor waits.
        rig.stop_file.touch()
        assert proc.wait(5) == 0
    assert "stop file present" in rig.history()


# ── A daemon is starting but has not bound the port yet ──────────


def test_agent_waits_for_a_daemon_that_is_still_starting(rig: Rig) -> None:
    # The real daemon binds only after its ~20 s lifespan startup; a
    # supervisor that looked only at the port would start a second one.
    rig.start_other_daemon(startup_sec=3)
    rig.start("agent")
    assert _wait_until(lambda: "is starting" in rig.history(), 10)
    assert _wait_until(rig.healthy, 10)
    # lsof, run when the state changes, takes 1-2 s on a busy Mac.
    assert _wait_until(lambda: "served by a healthy daemon" in rig.history(), 10)
    assert rig.spawns() == []


def test_agent_stops_deferring_to_a_daemon_that_never_binds(rig: Rig) -> None:
    rig.start_other_daemon(startup_sec=600)
    rig.start("agent", PREP_SUPERVISOR_STARTING_GRACE_SEC="2")
    assert _wait_until(lambda: len(rig.spawns()) == 1, 15), rig.history()
    assert _wait_until(rig.healthy, 10)
    assert "starting a daemon anyway" in rig.history()


def test_agent_exits_at_once_on_sigterm_while_waiting(rig: Rig) -> None:
    """launchd's bootout sends SIGTERM and SIGKILLs after 20 s; a supervisor
    asleep in its poll must still exit at once."""
    rig.start_other_daemon()
    proc = rig.start("agent", PREP_SUPERVISOR_POLL_SEC="60")
    assert _wait_until(lambda: "served by a healthy daemon" in rig.history(), 10)
    proc.send_signal(signal.SIGTERM)
    assert proc.wait(3) == 0


# ── The port is free ─────────────────────────────────────────────


@pytest.mark.parametrize("supervisor", SUPERVISORS)
def test_supervisor_starts_a_daemon_on_a_free_port_and_bounds_its_logs(
    rig: Rig, supervisor: str
) -> None:
    rig.logs.mkdir()
    old_logs = [f"daemon_20261120_{i:06d}.log" for i in range(30)]
    for name in old_logs:
        (rig.logs / name).write_text("old run\n")
    (rig.logs / "history.log").write_text("".join(f"old line {i:05d}\n" for i in range(20000)))

    rig.start(
        supervisor,
        PREP_SUPERVISOR_KEEP_RUN_LOGS="5",
        PREP_SUPERVISOR_HISTORY_MAX_KB="64",
    )
    assert _wait_until(lambda: len(rig.spawns()) == 1, 10), rig.history()
    assert _wait_until(rig.healthy, 10)

    # No wait on a free port, and nothing about waiting in the log.
    assert "served by" not in rig.history()
    # The daemon gets the same environment from either supervisor.
    env = rig.daemon_env()
    assert env["HF_HUB_DISABLE_IMPLICIT_TOKEN"] == "1"
    assert env["TOKENIZERS_PARALLELISM"] == "false"
    # Run logs: the four newest old ones plus this run's.
    logs = rig.run_logs()
    assert len(logs) == 5, logs
    assert logs[:4] == old_logs[-4:]
    assert logs[4] not in old_logs
    # history.log was trimmed to its newest half and keeps growing from there.
    assert (rig.logs / "history.log").stat().st_size < 64 * 1024 + 4096
    assert "old line 19999" in rig.history()
    assert "old line 00000" not in rig.history()


# ── The installed layout ─────────────────────────────────────────


def test_installed_bootstrap_finds_its_lib_on_the_internal_disk(rig: Rig) -> None:
    """launchd children cannot read scripts on /Volumes, so the installer
    copies the lib next to the bootstrap and the bootstrap sources it from
    its own directory."""
    stub_bin = rig.tmp / "bin"
    stub_bin.mkdir()
    calls = rig.tmp / "launchctl-calls"
    launchctl = stub_bin / "launchctl"
    launchctl.write_text(f'#!/bin/sh\necho "$*" >> "{calls}"\nexit 0\n')
    launchctl.chmod(0o755)
    home = rig.tmp / "home"

    # The installer waits for the port to come up; the other daemon is up.
    rig.start_other_daemon()
    res = subprocess.run(
        ["bash", str(INSTALLER)],
        env={
            "PATH": f"{stub_bin}:{SYSTEM_PATH}",
            "HOME": str(home),
            "PREP_DAEMON_PORT": str(rig.port),
            "PREP_PYTHON_BIN": str(rig.python),
        },
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert res.returncode == 0, res.stderr
    assert "bootstrap" in calls.read_text()

    agent_dir = home / ".local" / "share" / "sourceprep" / "launchagent"
    installed = agent_dir / "launchagent_bootstrap.sh"
    assert installed.read_bytes() == BOOTSTRAP.read_bytes()
    assert (agent_dir / "daemon_supervisor_lib.sh").read_bytes() == LIB.read_bytes()

    rig.start("agent", script=installed)
    assert _wait_until(lambda: "served by a healthy daemon" in rig.history(), 10), (
        rig.tmp / "agent.out"
    ).read_text()
    assert rig.spawns() == []


# ── The lib's log bounds on their own ────────────────────────────


def _run_lib(tmp_path: Path, body: str, **env: str) -> subprocess.CompletedProcess[str]:
    logs = tmp_path / "logs"
    logs.mkdir(exist_ok=True)
    return subprocess.run(
        ["bash", "-c", f'set -u\n. "{LIB}"\n{body}\n'],
        env={
            "PATH": SYSTEM_PATH,
            "SUP_TAG": "[test]",
            "LOG_DIR": str(logs),
            "HISTORY_LOG": str(logs / "history.log"),
            "DAEMON_PORT": "1",
            "STOP_FILE": str(tmp_path / "stop"),
            **env,
        },
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_run_log_pruning_handles_more_names_than_arg_max(tmp_path: Path) -> None:
    """The agent's folder held 44,628 run logs: more paths than fit on one
    command line (macOS ARG_MAX is 1 MB), so pruning must not glob them into
    ls or rm."""
    logs = tmp_path / "logs"
    logs.mkdir()
    arg_max = int(subprocess.run(["getconf", "ARG_MAX"], capture_output=True, text=True).stdout)
    path_len = len(str(logs / "daemon_20261120_000000.log")) + 1
    count = arg_max * 11 // 10 // path_len  # 10% more than fit on a command line
    names = [f"daemon_20261120_{i:06d}.log" for i in range(count)]
    for name in names:
        (logs / name).touch()
    for keep in ("history.log", "launchagent_bootstrap.sh", "daemon_supervisor_lib.sh"):
        (logs / keep).write_text("keep\n")

    res = _run_lib(tmp_path, "sup_prune_run_logs", PREP_SUPERVISOR_KEEP_RUN_LOGS="20")
    assert res.returncode == 0, res.stderr

    remaining = sorted(p.name for p in logs.glob("daemon_*.log"))
    assert remaining == names[-19:], "keeps the newest 19, leaving room for the next run's"
    for keep in ("launchagent_bootstrap.sh", "daemon_supervisor_lib.sh"):
        assert (logs / keep).read_text() == "keep\n"
    assert f"removed {count - 19} old run log(s)" in (logs / "history.log").read_text()


def test_history_log_is_trimmed_to_its_newest_half(tmp_path: Path) -> None:
    hist = tmp_path / "logs" / "history.log"
    hist.parent.mkdir()
    hist.write_text("".join(f"old line {i:05d} {'x' * 40}\n" for i in range(8000)))

    res = _run_lib(tmp_path, 'sup_log "newest entry"', PREP_SUPERVISOR_HISTORY_MAX_KB="64")
    assert res.returncode == 0, res.stderr

    assert hist.stat().st_size <= 32 * 1024 + 512
    lines = hist.read_text().splitlines()
    assert lines[0].startswith("[test] ") and "history.log passed 64 KB" in lines[0]
    # The cut lands mid-line; the partial line is dropped.
    assert lines[1].startswith("old line ") and lines[1].endswith("x" * 40)
    assert lines[-2].startswith("old line 07999")
    assert lines[-1] == "[test] newest entry"


def test_history_log_under_the_cap_is_left_alone(tmp_path: Path) -> None:
    hist = tmp_path / "logs" / "history.log"
    hist.parent.mkdir()
    hist.write_text("first\n")
    res = _run_lib(tmp_path, 'sup_log "second"')
    assert res.returncode == 0, res.stderr
    assert hist.read_text() == "first\n[test] second\n"
