"""The daemon's two supervisors share its port without fighting over it.

scripts/dev.sh runs scripts/daemon_watchdog.sh; the launchd agent runs
scripts/launchagent_bootstrap.sh. Each used to start a daemon whenever its
own child was gone, so with both running, the one that lost the race for
:8400 started a fresh daemon every 10-40 s. Each ran the whole FastAPI
startup and exited on "[Errno 48] address already in use"; between
2026-11-19 and 2026-11-27 that left 44,628 run logs and a 236 MB
history.log in the agent's folder.

These tests run the real scripts against a fake daemon on a free port. The
fake is a stand-in prep.cli module, started as `python -m prep.cli serve
--port N`, the command line both supervisors use, so it looks like the other
supervisor's daemon.

Nothing here touches the live setup: every test uses a free port, a temp
HOME, temp log folders and temp stop files, and the dev.sh tests refuse to
run a cleanup that kills by pattern.
"""

from __future__ import annotations

import contextlib
import os
import plistlib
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
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPTS = REPO / "scripts"
BOOTSTRAP = SCRIPTS / "launchagent_bootstrap.sh"
WATCHDOG = SCRIPTS / "daemon_watchdog.sh"
LIB = SCRIPTS / "daemon_supervisor_lib.sh"
INSTALLER = SCRIPTS / "install_launchagent.sh"
DEV = SCRIPTS / "dev.sh"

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
import signal
import sys
import time

port = int(sys.argv[sys.argv.index("--port") + 1])
with open(os.environ["FAKE_SPAWNS"], "a") as f:
    f.write(f"{os.getpid()}\n")
if os.environ.get("FAKE_ENV_DUMP"):
    with open(os.environ["FAKE_ENV_DUMP"], "w") as f:
        for key in ("TOKENIZERS_PARALLELISM", "HF_HUB_DISABLE_IMPLICIT_TOKEN"):
            f.write(f"{key}={os.environ.get(key, '')}\n")

# FAKE_CRASH_FLAG: crash while the file exists. FAKE_CRASH_ONCE: crash once,
# taking the file away.
crash = os.environ.get("FAKE_CRASH_FLAG", "")
once = os.environ.get("FAKE_CRASH_ONCE", "")
if (crash and os.path.exists(crash)) or (once and os.path.exists(once)):
    if once and os.path.exists(once):
        os.unlink(once)
    print("fake daemon: crashing", flush=True)
    sys.exit(1)


def stop(signum, frame):
    # The real daemon logs its shutdown; the watchdog's run log must keep it.
    print("fake daemon: shutting down", flush=True)
    os._exit(0)


signal.signal(signal.SIGTERM, stop)

# The real daemon runs its lifespan startup before it binds the port.
time.sleep(float(os.environ.get("FAKE_STARTUP_SEC", "0")))

if os.environ.get("FAKE_SHUTTING_DOWN"):
    # uvicorn's graceful shutdown: the listener is closed, and the process
    # waits for an attached client to hang up (up to PREP_SHUTDOWN_GRACE_SEC
    # since run_daemon, with no limit before it). Here it waits an hour.
    import socket

    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", port))
    srv.listen(1)
    with open(os.environ["FAKE_SHUTTING_DOWN"] + ".listening", "w"):
        pass
    conn, _ = srv.accept()
    srv.close()
    with open(os.environ["FAKE_SHUTTING_DOWN"], "w"):
        pass
    time.sleep(3600)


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


def _load_scale() -> float:
    """1, or more on a loaded Mac: the supervisors' checks run ps and lsof,
    which take seconds at a load average of 100 (the review's runs saw
    72-165), so a fixed budget for them fails there now and then."""
    try:
        per_cpu = os.getloadavg()[0] / (os.cpu_count() or 1)
    except OSError:
        return 1.0
    return min(4.0, max(1.0, per_cpu))


def _wait_until(cond: Callable[[], bool], timeout: float = 15.0) -> bool:
    """Poll cond until it holds or timeout (scaled by the load) runs out."""
    deadline = time.monotonic() + timeout * _load_scale()
    while time.monotonic() < deadline:
        if cond():
            return True
        time.sleep(0.1)
    return cond()


def _alive(pid: int) -> bool:
    return subprocess.run(["ps", "-p", str(pid)], capture_output=True).returncode == 0


def _ps_args(pid: int) -> str:
    res = subprocess.run(["ps", "-o", "args=", "-p", str(pid)], capture_output=True, text=True)
    return res.stdout.strip()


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
        # Each supervisor has its own stop file, as on a real Mac.
        self.stop_file = tmp_path / "stop"
        self.agent_stop_file = tmp_path / "agent_stop"
        self.spawn_lock = tmp_path / "spawnlock"
        self.spawns_file = tmp_path / "spawns"
        self.env_dump = tmp_path / "daemon_env"
        self.health_hits = tmp_path / "health_hits"
        self.project = tmp_path / "project"
        venv_bin = self.project / ".venv" / "bin"
        venv_bin.mkdir(parents=True)
        (tmp_path / "home").mkdir()
        # A stand-in prep.cli: `python -m prep.cli serve --port N` runs the
        # fake, and ps shows exactly that command line.
        pkg = tmp_path / "fakepkg" / "prep"
        pkg.mkdir(parents=True)
        (pkg / "__init__.py").write_text("")
        (pkg / "cli.py").write_text(FAKE_DAEMON)
        # The watchdog runs <root>/.venv/bin/python; the agent gets it from
        # PREP_PYTHON_BIN. exec keeps the pid, so lsof and pgrep see the fake.
        self.python = venv_bin / "python"
        self.python.write_text(
            f'#!/bin/sh\nPYTHONPATH="{pkg.parent}" exec "{sys.executable}" "$@"\n'
        )
        self.python.chmod(0o755)
        self._procs: list[subprocess.Popen[bytes]] = []
        self._other: subprocess.Popen[bytes] | None = None

    def _env(self, **extra: str) -> dict[str, str]:
        env = {
            "PATH": SYSTEM_PATH,
            "HOME": str(self.tmp / "home"),
            # Never the live /tmp/prep_daemon_stop, /tmp/prep_agent_stop or
            # /tmp/prep_daemon_<port>.spawnlock: the real supervisors use them.
            "PREP_DAEMON_STOP_FILE": str(self.stop_file),
            "PREP_AGENT_STOP_FILE": str(self.agent_stop_file),
            "PREP_SUPERVISOR_SPAWN_LOCK": str(self.spawn_lock),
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

    def stop_file_for(self, supervisor: str) -> Path:
        return self.agent_stop_file if supervisor == "agent" else self.stop_file

    def start_other_daemon(
        self, startup_sec: float = 0, console_script: bool = False, **extra: str
    ) -> subprocess.Popen[bytes]:
        """A daemon the supervisor under test did not start, as the other
        supervisor's would be. console_script starts it the way the VS Code
        extension does, `prep serve --host 127.0.0.1 --port N`."""
        marker = self.tmp / "other_spawns"
        env = self._env(
            FAKE_SPAWNS=str(marker),
            FAKE_STARTUP_SEC=str(startup_sec),
            FAKE_HEALTH_HITS=str(self.health_hits),
            **extra,
        )
        del env["FAKE_ENV_DUMP"]
        if console_script:
            # The installed `prep` script runs as `python <venv>/bin/prep ...`.
            prep = self.project / ".venv" / "bin" / "prep"
            prep.write_text(FAKE_DAEMON)
            cmd = [sys.executable, str(prep), "serve", "--host", "127.0.0.1"]
        else:
            cmd = [str(self.python), "-m", "prep.cli", "serve"]
        proc = subprocess.Popen(
            [*cmd, "--port", str(self.port)],
            env=env,
            cwd=self.tmp,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        self._procs.append(proc)
        self._other = proc
        assert _wait_until(marker.exists), "the other daemon did not start"
        if startup_sec == 0 and not extra:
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
            if proc.poll() is None:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    pass
            # Also when the leader has already exited: whatever it left in its
            # process group (a poll sleep, a background prune) goes too.
            with contextlib.suppress(ProcessLookupError, PermissionError):
                os.killpg(proc.pid, signal.SIGKILL)
            with contextlib.suppress(subprocess.TimeoutExpired):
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
        rig.stop_file_for(supervisor).touch()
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


def _process_group(pgid: int) -> list[str]:
    res = subprocess.run(["ps", "-Ao", "pid=,pgid=,args="], capture_output=True, text=True)
    return [line for line in res.stdout.splitlines() if line.split()[1:2] == [str(pgid)]]


@pytest.mark.parametrize("supervisor", SUPERVISORS)
def test_supervisor_exits_at_once_on_sigterm_while_waiting(rig: Rig, supervisor: str) -> None:
    """launchd's bootout sends SIGTERM and SIGKILLs after 20 s; a supervisor
    asleep in its poll must still exit at once, and take its poll sleep with
    it rather than leave it running."""
    rig.start_other_daemon()
    proc = rig.start(supervisor, PREP_SUPERVISOR_POLL_SEC="60")
    assert _wait_until(lambda: "served by a healthy daemon" in rig.history(), 10)
    proc.send_signal(signal.SIGTERM)
    # Well inside launchd's 20 s, and far short of the 60 s poll.
    assert proc.wait(10) == 0
    assert _wait_until(lambda: _process_group(proc.pid) == [], 3), _process_group(proc.pid)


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
    # Pruning runs in the background.
    assert _wait_until(lambda: "removed 26 old run log(s)" in rig.history(), 20), rig.history()

    # No wait on a free port, and nothing about waiting in the log.
    assert "served by" not in rig.history()
    # Given back once the new daemon shows up in the other supervisor's check.
    assert _wait_until(lambda: not rig.spawn_lock.exists(), 5), "the spawn lock was kept"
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
    installed_lib = agent_dir / "daemon_supervisor_lib.sh"
    # Copies, not links into the repo: launchd cannot read /Volumes.
    assert not installed.is_symlink() and not installed_lib.is_symlink()
    assert installed.read_bytes() == BOOTSTRAP.read_bytes()
    assert installed_lib.read_bytes() == LIB.read_bytes()
    plist_path = home / "Library" / "LaunchAgents" / "com.magneticanomaly.sourceprep.daemon.plist"
    plist = plistlib.loads(plist_path.read_bytes())
    assert plist["ProgramArguments"] == [str(installed)]

    rig.start("agent", script=installed)
    assert _wait_until(lambda: "served by a healthy daemon" in rig.history(), 10), (
        rig.tmp / "agent.out"
    ).read_text()
    assert rig.spawns() == []


# ── The lib's log bounds on their own ────────────────────────────


def _run_lib(
    tmp_path: Path, body: str, timeout: float = 60, **env: str
) -> subprocess.CompletedProcess[str]:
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
        timeout=timeout,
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


def _start_lib(tmp_path: Path, body: str, **env: str) -> subprocess.Popen[str]:
    """_run_lib for a body that blocks: returns the running process."""
    logs = tmp_path / "logs"
    logs.mkdir(exist_ok=True)
    return subprocess.Popen(
        ["bash", "-c", f'set -u\n. "{LIB}"\n{body}\n'],
        env={
            "PATH": SYSTEM_PATH,
            "SUP_TAG": "[test]",
            "LOG_DIR": str(logs),
            "HISTORY_LOG": str(logs / "history.log"),
            "STOP_FILE": str(tmp_path / "stop"),
            "PREP_SUPERVISOR_SPAWN_LOCK": str(tmp_path / "spawnlock"),
            "PREP_SUPERVISOR_POLL_SEC": "1",
            "PREP_SUPERVISOR_HEALTH_TIMEOUT_SEC": "1",
            **env,
        },
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )


@contextlib.contextmanager
def _lib_proc(tmp_path: Path, body: str, **env: str) -> Iterator[subprocess.Popen[str]]:
    proc = _start_lib(tmp_path, body, **env)
    try:
        yield proc
    finally:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, signal.SIGKILL)
        proc.wait(5)


def _lib_history(tmp_path: Path) -> str:
    hist = tmp_path / "logs" / "history.log"
    return hist.read_text() if hist.exists() else ""


# ── A listener that has stopped accepting still holds the port ───


@pytest.mark.skipif(not HAVE_LSOF, reason="needs lsof")
def test_a_listener_that_never_accepts_still_holds_the_port(tmp_path: Path) -> None:
    """A daemon whose event loop hangs stops calling accept(). Once its accept
    queue is full, macOS refuses some new connects (44 of 60 in the review's
    run, 5 of 20 here), so the bare connect alone would call the port free
    and start a daemon that cannot bind. Which connects fail is down to
    timing, so the test makes every one fail, as a full queue can."""
    port = _free_port()
    holder = socket.socket()
    holder.bind(("127.0.0.1", port))
    holder.listen(1)  # and never accept()
    try:
        body = 'sup_port_listening() { return 1; }\nsup_wait_for_free_port\necho "returned $?"'
        with _lib_proc(tmp_path, body, DAEMON_PORT=str(port)) as proc:
            assert _wait_until(lambda: "held by pid" in _lib_history(tmp_path), 15)
            time.sleep(3)
            assert proc.poll() is None, proc.communicate()[0]
        hist = _lib_history(tmp_path)
        assert f"held by pid {os.getpid()}, which does not answer /health" in hist
        assert hist.count("held by pid") == 1, "logs once, not once per check"
    finally:
        holder.close()


# ── Two supervisors deciding to start a daemon at the same moment ─


def test_spawn_lock_held_by_the_other_supervisor_makes_this_one_wait(tmp_path: Path) -> None:
    """Both supervisors waiting on a third daemon see it exit on the same
    check; the one that takes the spawn lock starts a daemon and the other
    waits for it."""
    lock = tmp_path / "spawnlock"
    lock.mkdir()
    (lock / "pid").write_text(f"{os.getpid()}\n")
    body = 'sup_wait_for_free_port\necho "returned $?"\necho "lock $(cat "$PREP_SUPERVISOR_SPAWN_LOCK/pid")"\necho "me $$"'
    with _lib_proc(tmp_path, body, DAEMON_PORT=str(_free_port())) as proc:
        assert _wait_until(lambda: "another supervisor is starting" in _lib_history(tmp_path), 10)
        time.sleep(2)
        assert proc.poll() is None, "started a daemon while the other supervisor held the lock"

        (lock / "pid").unlink()
        lock.rmdir()
        out = proc.communicate(timeout=10)[0]
    assert "returned 0" in out
    me = out.split("me ")[1].split()[0]
    assert f"lock {me}" in out, "returns holding the lock"
    assert f"pid {os.getpid()}" in _lib_history(tmp_path)


def test_spawn_lock_left_by_a_dead_supervisor_is_taken_over(tmp_path: Path) -> None:
    dead = subprocess.Popen(["true"])
    dead.wait()
    lock = tmp_path / "spawnlock"
    lock.mkdir()
    (lock / "pid").write_text(f"{dead.pid}\n")
    res = _run_lib(
        tmp_path,
        'sup_wait_for_free_port\necho "returned $?"',
        DAEMON_PORT=str(_free_port()),
        PREP_SUPERVISOR_SPAWN_LOCK=str(lock),
    )
    assert "returned 0" in res.stdout, res.stdout + res.stderr
    assert f"took over a spawn lock left by pid {dead.pid}" in _lib_history(tmp_path)


def test_both_supervisors_taking_over_from_a_third_daemon_start_one(rig: Rig) -> None:
    """The review's race: both supervisors wait on a daemon neither started
    (a manual `prep serve`), and it exits. Their checks line up, and without
    the spawn lock both started a daemon (4 of 4 trials)."""
    rig.start_other_daemon()
    rig.start("watchdog")
    rig.start("agent")
    assert _wait_until(lambda: rig.history().count("served by a healthy daemon") == 2, 15), (
        rig.history()
    )

    rig.stop_other_daemon()
    assert _wait_until(lambda: len(rig.spawns()) == 1, 15), rig.history()
    assert _wait_until(rig.healthy, 10)
    time.sleep(6)  # long enough for a second spawn to show up and fail
    assert len(rig.spawns()) == 1, rig.history()
    assert "[Errno 48]" not in rig.history()


# ── Daemons started some other way ───────────────────────────────


def test_agent_waits_for_a_prep_serve_console_script_that_is_starting(rig: Rig) -> None:
    """The VS Code extension starts `prep serve --host 127.0.0.1 --port N`."""
    rig.start_other_daemon(startup_sec=4, console_script=True)
    rig.start("agent")
    assert _wait_until(lambda: "is starting" in rig.history(), 10), rig.history()
    assert _wait_until(lambda: "served by a healthy daemon" in rig.history(), 15)
    assert rig.spawns() == []


DAEMON_PS_LINES = [
    # Matched, on 51234
    "  101 /v/.venv/bin/python -m prep.cli serve --port 51234",
    "  102 /v/.venv/bin/python /v/.venv/bin/prep serve --host 127.0.0.1 --port 51234",
    "  103 /v/.venv/bin/python /v/.venv/bin/prep serve --port=51234 --host 127.0.0.1",
    "  104 /v/.venv/bin/python -m prep.cli serve -p 51234",
    "  110 /v/.venv/bin/python -u -X dev -m prep.cli serve -p51234",
    "  111 /v/.venv/bin/python -m prep.server --repo-root /r --port 51234",
    "  112 /v/.venv/bin/python3.11 -m prep --port=51234",
    "  113 /v/.venv/bin/python /v/src/prep/server.py --port 51234",
    "  114 /v/.venv/bin/python /v/.venv/bin/uvicorn prep.server:app --reload --port 51234",
    "  115 /Users/x/My Projects/.venv/bin/python -m prep.cli serve --port 51234",
    "  116 /Applications/SourcePrep.app/Contents/MacOS/prep-daemon --port 51234",
    # Matched, on 8400 (each start path's default)
    "  106 /v/.venv/bin/python /v/.venv/bin/prep serve",
    "  120 python3.11 -m prep.cli serve",
    "  121 /v/.venv/bin/python -m prep.server",
    "  122 /Applications/SourcePrep.app/Contents/MacOS/prep-daemon",
    "  123 /d/src-tauri/binaries/prep-daemon-aarch64-apple-darwin",
    "  124 /v/.venv/bin/uvicorn prep.server:app --port 8400",
    # Not matched: other ports, other programs, or only mentioning a daemon
    "  105 /v/.venv/bin/python -m prep.cli serve --port 512345",
    "  107 /v/.venv/bin/python -m prep.cli serve --port 5123",
    "  108 /v/.venv/bin/python -m prep.cli mcp --port 51234",
    "  109 /bin/bash /v/scripts/daemon_watchdog.sh",
    "  201 grep prep serve",
    "  202 vim prep serve notes.md",
    "  203 /v/.venv/bin/python /v/.venv/bin/pytest -k prep serve",
    "  204 pkill -f prep serve",
    "  205 /v/.venv/bin/python -m prep.cli serve --port 8400.5",
    "  206 /usr/bin/vim prep serve",
    "  207 /usr/bin/grep /v/.venv/bin/python -m prep.cli serve",
    "  208 /v/.venv/bin/python -c prep serve",
    "  209 /v/.venv/bin/python /v/.venv/bin/uvicorn prep.server:app --reload",  # :8000
    "  210 /v/.venv/bin/uvicorn other.app:app --port 8400",
    "  211 /v/.venv/bin/python -m prep.cli serve --port",
]


@pytest.mark.parametrize(
    ("port", "expected"),
    [
        ("51234", ["101", "102", "103", "104", "110", "111", "112", "113", "114", "115", "116"]),
        ("8400", ["106", "120", "121", "122", "123", "124"]),
        ("8000", ["209"]),
    ],
)
def test_daemon_command_lines_are_matched_by_port(
    tmp_path: Path, port: str, expected: list[str]
) -> None:
    """Every way a daemon is started, with its default port, and nothing that
    only mentions one: a `grep "prep serve"` counted as a starting daemon cost
    a takeover the whole 120 s grace."""
    ps_lines = DAEMON_PS_LINES
    res = _run_lib(
        tmp_path,
        "printf '%s\\n' \"$LINES\" | _sup_daemon_pids_from_ps",
        DAEMON_PORT=port,
        LINES="\n".join(ps_lines),
    )
    assert res.stdout.split() == expected, res.stderr


@pytest.mark.skipif(not HAVE_LSOF, reason="needs lsof")
def test_agent_does_not_wait_for_a_daemon_that_is_shutting_down(rig: Rig) -> None:
    """uvicorn's graceful shutdown closes the listener and then waits, with no
    time limit, for an attached SSE client. That process is not about to bind
    the port, so it gets no starting grace."""
    marker = rig.tmp / "shutting_down"
    rig.start_other_daemon(FAKE_SHUTTING_DOWN=str(marker))
    assert _wait_until(Path(f"{marker}.listening").exists, 10)
    client = socket.create_connection(("127.0.0.1", rig.port))
    try:
        assert _wait_until(marker.exists, 10)
        rig.start("agent", PREP_SUPERVISOR_STARTING_GRACE_SEC="600")
        assert _wait_until(lambda: len(rig.spawns()) == 1, 15), rig.history()
        assert "is starting" not in rig.history()
    finally:
        client.close()


# ── Stop files ───────────────────────────────────────────────────


def test_the_watchdogs_stop_file_does_not_stop_the_agent(rig: Rig) -> None:
    """dev.sh touches its stop file when it exits. The agent used to read the
    same file, so a waiting agent could take the stop meant for the watchdog
    (and launchd restarted the agent anyway)."""
    rig.start_other_daemon()
    watchdog = rig.start("watchdog")
    agent = rig.start("agent")
    assert _wait_until(lambda: rig.history().count("served by a healthy daemon") == 2, 15)

    rig.stop_file_for("watchdog").touch()
    assert watchdog.wait(5) == 0
    time.sleep(2)
    assert agent.poll() is None
    assert "[agent] stop file present" not in rig.history()


# ── Startup pruning and the crash-loop pause ─────────────────────


def _blocking_stub(tmp_path: Path, name: str, real: str, when: str = "") -> Path:
    """A PATH directory whose `name` waits for tmp_path/release before it runs
    the real command; with `when`, only when its arguments include that word."""
    stub_bin = tmp_path / "stubbin"
    stub_bin.mkdir(exist_ok=True)
    release = tmp_path / "release"
    block = f'while [ ! -f "{release}" ]; do sleep 0.2; done'
    if when:
        block = f'case " $* " in *" {when} "*) {block} ;; esac'
    stub = stub_bin / name
    stub.write_text(f'#!/bin/sh\n{block}\nexec {real} "$@"\n')
    stub.chmod(0o755)
    return stub_bin


def test_pruning_a_big_backlog_does_not_delay_the_first_spawn(rig: Rig) -> None:
    """The agent's first start after the upgrade had 44,632 run logs to
    delete, 72 s of work at launchd's Background priority, and the installer
    gave up on the port after 30 s. An xargs that waits to be released stands
    in for that here, so the test does not race a clock."""
    rig.logs.mkdir()
    for i in range(30):
        (rig.logs / f"daemon_20261120_{i:06d}.log").write_text("old run\n")
    stub_bin = _blocking_stub(rig.tmp, "xargs", "/usr/bin/xargs")

    rig.start("agent", PATH=f"{stub_bin}:{SYSTEM_PATH}", PREP_SUPERVISOR_KEEP_RUN_LOGS="5")
    assert _wait_until(lambda: len(rig.spawns()) == 1, 15), rig.history()
    assert _wait_until(rig.healthy, 10)
    assert "removed" not in rig.history(), "the prune was not held up, so this proves nothing"

    (rig.tmp / "release").touch()
    assert _wait_until(lambda: "removed 26 old run log(s)" in rig.history(), 20), rig.history()
    logs = rig.run_logs()
    assert len(logs) == 5, logs
    assert logs[-1] not in [f"daemon_20261120_{i:06d}.log" for i in range(30)], (
        "the running daemon's log is kept"
    )


# ── The lib on its own ───────────────────────────────────────────


@pytest.mark.skipif(not HAVE_LSOF, reason="needs lsof")
def test_pruning_keeps_a_run_log_another_daemon_still_writes(tmp_path: Path) -> None:
    """Two supervisors sharing a folder: one that respawns often must not
    delete the other's live run log, however old its name."""
    logs = tmp_path / "logs"
    logs.mkdir()
    names = [f"daemon_20261120_{i:06d}.log" for i in range(10)]
    for name in names:
        (logs / name).write_text("run\n")
    writer = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import sys, time; f = open(sys.argv[1], 'a'); time.sleep(60)",
            str(logs / names[0]),
        ]
    )
    try:
        assert _wait_until(
            lambda: (
                names[0]
                in subprocess.run(
                    ["lsof", "-Fn", "-p", str(writer.pid)], capture_output=True, text=True
                ).stdout
            ),
            10,
        )
        res = _run_lib(tmp_path, "sup_prune_run_logs", PREP_SUPERVISOR_KEEP_RUN_LOGS="3")
        assert res.returncode == 0, res.stderr
    finally:
        writer.kill()
        writer.wait()
    remaining = sorted(p.name for p in logs.glob("daemon_*.log"))
    assert remaining == [names[0], *names[-2:]]


def test_pruning_follows_a_symlinked_log_dir(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    names = [f"daemon_20261120_{i:06d}.log" for i in range(10)]
    for name in names:
        (real / name).write_text("run\n")
    link = tmp_path / "logs"
    link.symlink_to(real)
    res = _run_lib(tmp_path, "sup_prune_run_logs", PREP_SUPERVISOR_KEEP_RUN_LOGS="3")
    assert res.returncode == 0, res.stderr
    assert sorted(p.name for p in real.glob("daemon_*.log")) == names[-2:]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("7", "7"),
        ("0", "0"),
        ("08", "5"),
        ("010", "5"),
        ("", "5"),
        ("1x", "5"),
        ("99999999999999999999", "5"),
    ],
)
def test_supervisor_settings_must_be_plain_decimals(
    tmp_path: Path, value: str, expected: str
) -> None:
    res = _run_lib(tmp_path, '_sup_int "$V" 5', V=value)
    assert res.stdout.strip() == expected


@pytest.mark.parametrize(("value", "expected"), [("0", "1"), ("7", "7"), ("", "5"), ("08", "5")])
def test_settings_where_zero_means_no_limit_count_zero_as_one(
    tmp_path: Path, value: str, expected: str
) -> None:
    res = _run_lib(tmp_path, '_sup_min1 "$V" 5', V=value)
    assert res.stdout.strip() == expected


def test_a_zero_health_timeout_still_times_out(tmp_path: Path) -> None:
    """curl --max-time 0 means no limit: against a hung daemon the supervisor
    blocked in its health check, where its TERM trap cannot run."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(5)  # connects complete, nothing ever answers
    try:
        res = _run_lib(
            tmp_path,
            'sup_daemon_healthy; echo "rc $?"',
            timeout=15,
            DAEMON_PORT=str(srv.getsockname()[1]),
            PREP_SUPERVISOR_HEALTH_TIMEOUT_SEC="0",
        )
    finally:
        srv.close()
    assert "rc 1" in res.stdout


def test_history_log_with_a_bad_octal_cap_still_logs(tmp_path: Path) -> None:
    """bash reads 08 as a bad octal number, and the cap's arithmetic failed
    before the line was written. The cap is read only when history.log
    exists, so it must exist here."""
    hist = tmp_path / "logs" / "history.log"
    hist.parent.mkdir()
    hist.write_text("first\n")
    res = _run_lib(tmp_path, 'sup_log "entry"', PREP_SUPERVISOR_HISTORY_MAX_KB="08")
    assert res.returncode == 0, res.stderr
    assert hist.read_text() == "first\n[test] entry\n", res.stderr


# ── The installer ────────────────────────────────────────────────


def _stub_launchctl(tmp_path: Path, list_output: str) -> tuple[Path, Path]:
    stub_bin = tmp_path / "bin"
    stub_bin.mkdir(exist_ok=True)
    calls = tmp_path / "launchctl-calls"
    listing = tmp_path / "launchctl-list"
    listing.write_text(list_output)
    launchctl = stub_bin / "launchctl"
    launchctl.write_text(
        f'#!/bin/sh\necho "$*" >> "{calls}"\n[ "$1" = list ] && cat "{listing}"\nexit 0\n'
    )
    launchctl.chmod(0o755)
    return stub_bin, calls


def test_unload_finds_the_agent_in_a_long_launchctl_listing(tmp_path: Path) -> None:
    """grep -q stopped reading at the agent's line, awk got SIGPIPE writing
    the rest, and under the installer's pipefail --unload said "not loaded"
    and left the agent running."""
    label = "com.magneticanomaly.sourceprep.daemon"
    listing = "PID\tStatus\tLabel\n" + f"123\t0\t{label}\n"
    listing += "".join(f"-\t0\tcom.example.filler.{i}\n" for i in range(5000))
    stub_bin, calls = _stub_launchctl(tmp_path, listing)
    (tmp_path / "home").mkdir()
    res = subprocess.run(
        ["bash", str(INSTALLER), "--unload"],
        env={"PATH": f"{stub_bin}:{SYSTEM_PATH}", "HOME": str(tmp_path / "home")},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert res.returncode == 0, res.stderr
    assert "agent unloaded" in res.stdout, res.stdout
    assert "bootout" in calls.read_text()
    # It no longer tells the user to kill the :8400 listener, which after an
    # unload is dev.sh's daemon.
    assert "kill" not in res.stdout


def test_plist_carries_the_supervisor_settings_set_at_install(tmp_path: Path) -> None:
    stub_bin, _ = _stub_launchctl(tmp_path, "")
    (tmp_path / "home").mkdir()

    def render(**extra: str) -> dict[str, Any]:
        res = subprocess.run(
            ["bash", str(INSTALLER), "--print-plist"],
            env={
                "PATH": f"{stub_bin}:{SYSTEM_PATH}",
                "HOME": str(tmp_path / "home"),
                "PREP_PYTHON_BIN": sys.executable,
                **extra,
            },
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert res.returncode == 0, res.stderr
        plist: dict[str, Any] = plistlib.loads(res.stdout.encode())
        return plist

    plain = render()["EnvironmentVariables"]
    assert not any(k.startswith("PREP_SUPERVISOR_") for k in plain)
    assert "PREP_AGENT_STOP_FILE" not in plain

    plist = render(
        PREP_SUPERVISOR_POLL_SEC="7",
        PREP_SUPERVISOR_CRASH_PAUSE_SEC="120",
        PREP_AGENT_STOP_FILE="/tmp/a&b<c>",
        # The agent and dev.sh's watchdog must use the same lock, and the
        # watchdog never sees the plist.
        PREP_SUPERVISOR_SPAWN_LOCK="/tmp/elsewhere",
        # Every value is escaped, not only the supervisor settings: a checkout
        # under ~/R&D broke the plist after the old agent was booted out.
        PREP_PROJECT_ROOT="/tmp/R&D <x>",
        PREP_PYTHON_BIN="/tmp/R&D <x>/.venv/bin/python",
        PREP_AGENT_LOG_DIR="/tmp/logs & more",
        PREP_DEV_ORIGINS="http://a.test:1?x=1&y=2",
    )
    env = plist["EnvironmentVariables"]
    assert env["PREP_SUPERVISOR_POLL_SEC"] == "7"
    assert env["PREP_SUPERVISOR_CRASH_PAUSE_SEC"] == "120"
    assert env["PREP_AGENT_STOP_FILE"] == "/tmp/a&b<c>"
    assert "PREP_SUPERVISOR_SPAWN_LOCK" not in env
    assert env["PREP_PROJECT_ROOT"] == "/tmp/R&D <x>"
    assert env["PREP_PYTHON_BIN"] == "/tmp/R&D <x>/.venv/bin/python"
    assert env["PREP_AGENT_LOG_DIR"] == "/tmp/logs & more"
    assert env["PREP_DEV_ORIGINS"].startswith("http://a.test:1?x=1&y=2,")
    assert plist["StandardOutPath"] == "/tmp/logs & more/launchagent.log"


# ── The agent's crash-loop pause ─────────────────────────────────

CRASH_LOOP = {
    "PREP_SUPERVISOR_MIN_UPTIME_SEC": "3",
    "PREP_SUPERVISOR_CRASH_COOLDOWN_SEC": "0",
}


def test_agent_crash_pause_doubles_and_a_daemon_that_stays_up_ends_it(rig: Rig) -> None:
    """KeepAlive starts the agent again as soon as it exits, so its crash
    guard pauses instead: the first pause, then twice that while the crashes
    go on. A daemon that stays up MIN_UPTIME ends the streak while it is still
    running; a healthy daemon may run until the agent is stopped, and a
    streak noticed only when the daemon exits was never ended at all."""
    flag = rig.tmp / "crash"
    flag.touch()
    rig.start("agent", FAKE_CRASH_FLAG=str(flag), PREP_SUPERVISOR_CRASH_PAUSE_SEC="1", **CRASH_LOOP)
    assert _wait_until(lambda: "waiting 1s before the next daemon" in rig.history(), 60), (
        rig.history()
    )
    assert _wait_until(lambda: "waiting 2s before the next daemon" in rig.history(), 60), (
        rig.history()
    )
    flag.unlink()
    assert len(rig.spawns()) == 10
    assert _wait_until(rig.healthy, 30), rig.history()
    assert _wait_until(lambda: "the crash streak is over" in rig.history(), 15), rig.history()

    # The next streak starts again from the first pause, not from 4 s.
    flag.touch()
    os.kill(int(rig.spawns()[-1]), signal.SIGKILL)
    assert _wait_until(lambda: rig.history().count("waiting 1s before the next daemon") == 2, 60), (
        rig.history()
    )
    assert "waiting 4s" not in rig.history()


def test_a_restarted_agent_starts_without_the_crash_pause(rig: Rig) -> None:
    """A logout, reboot, reinstall or --unload in a crash pause used to leave
    the pause behind in a file, and every later start waited it out (up to an
    hour) on a free port, with the MCP bridges of apps started meanwhile never
    recovering. The pause now lives only in the agent process."""
    flag = rig.tmp / "crash"
    flag.touch()
    agent = rig.start(
        "agent", FAKE_CRASH_FLAG=str(flag), PREP_SUPERVISOR_CRASH_PAUSE_SEC="600", **CRASH_LOOP
    )
    assert _wait_until(lambda: "waiting 600s before the next daemon" in rig.history(), 60)
    agent.send_signal(signal.SIGTERM)  # launchd's stop at logout
    assert agent.wait(10) == 0

    flag.unlink()
    spawned = len(rig.spawns())
    rig.start("agent")  # launchd's start at the next login
    assert _wait_until(lambda: len(rig.spawns()) == spawned + 1, 15), rig.history()
    assert _wait_until(rig.healthy, 10)
    assert list(rig.logs.glob("crash_pause*")) == []


@pytest.mark.parametrize("ender", ["stop_file", "healthy_daemon"])
def test_a_crash_pause_ends_early(rig: Rig, ender: str) -> None:
    """The stop file is read during the pause, and a healthy daemon (the other
    supervisor's) ends it: the agent then waits for the port as usual and
    takes over at once when that daemon goes away."""
    flag = rig.tmp / "crash"
    flag.touch()
    agent = rig.start(
        "agent", FAKE_CRASH_FLAG=str(flag), PREP_SUPERVISOR_CRASH_PAUSE_SEC="600", **CRASH_LOOP
    )
    assert _wait_until(lambda: "waiting 600s before the next daemon" in rig.history(), 60)
    if ender == "stop_file":
        rig.agent_stop_file.touch()
        assert agent.wait(15) == 0
        assert "[agent] stop file present" in rig.history()
    else:
        rig.start_other_daemon()
        assert _wait_until(lambda: "ending the crash pause" in rig.history(), 15)
        assert _wait_until(lambda: "served by a healthy daemon" in rig.history(), 15)
        flag.unlink()
        spawned = len(rig.spawns())
        rig.stop_other_daemon()
        assert _wait_until(lambda: len(rig.spawns()) == spawned + 1, 15), rig.history()


# ── The watchdog's run log ───────────────────────────────────────


def test_watchdog_logs_the_daemons_exit_code_and_shutdown_lines(rig: Rig) -> None:
    """The daemon ran in a pipe to tee, and $! was tee: every exit was logged
    as code=0, and the TERM trap killed tee first, so the daemon's shutdown
    lines never reached its run log."""
    once = rig.tmp / "crash_once"
    once.touch()
    watchdog = rig.start(
        "watchdog", FAKE_CRASH_ONCE=str(once), PREP_SUPERVISOR_CRASH_COOLDOWN_SEC="0"
    )
    assert _wait_until(lambda: "daemon exited code=1" in rig.history(), 20), rig.history()
    assert "fake daemon: crashing" in rig.history()

    assert _wait_until(rig.healthy, 20), rig.history()
    daemon = int(rig.spawns()[-1])
    watchdog.send_signal(signal.SIGTERM)
    assert watchdog.wait(10) == 0
    assert _wait_until(lambda: not _alive(daemon), 10)
    run_log = rig.logs / rig.run_logs()[-1]
    assert _wait_until(lambda: "fake daemon: shutting down" in run_log.read_text(), 5), (
        run_log.read_text()
    )


# ── The starting grace, per process ──────────────────────────────


def _wait_for_daemon_in_ps(pid: int) -> None:
    """Until the wrapper's sh has exec'd python (a framework build shows up as
    .../Python.app/Contents/MacOS/Python): the sh is no daemon."""

    def execd() -> bool:
        args = _ps_args(pid)
        return " -m prep.cli serve --port" in args and not args.startswith("/bin/sh")

    assert _wait_until(execd, 10), _ps_args(pid)


def test_starting_grace_is_timed_per_process_and_spent_once(rig: Rig) -> None:
    """The grace was timed from when the state turned "starting", not per
    process: when a starting daemon died and the other supervisor's
    replacement was starting by the next check, the replacement was charged
    the old one's wait, written off, and a second daemon started beside it.
    And a process whose grace ran out is not waited for again."""
    first = rig.start_other_daemon(startup_sec=600)
    _wait_for_daemon_in_ps(first.pid)
    rig.start(
        "agent", PREP_SUPERVISOR_STARTING_GRACE_SEC="4", PREP_SUPERVISOR_CRASH_COOLDOWN_SEC="0"
    )
    assert _wait_until(lambda: f"is starting (pid {first.pid})" in rig.history(), 15)
    seen_first = time.monotonic()

    time.sleep(2)
    second = rig.start_other_daemon(startup_sec=600)
    _wait_for_daemon_in_ps(second.pid)
    first.terminate()
    first.wait(5)
    assert _wait_until(lambda: f"is starting (pid {second.pid})" in rig.history(), 15), (
        rig.history()
    )
    # The first one's grace would have run out 4 s after it was seen.
    time.sleep(max(0.0, seen_first + 5.5 - time.monotonic()))
    assert rig.spawns() == [], rig.history()

    assert _wait_until(lambda: len(rig.spawns()) == 1, 20), rig.history()
    assert f"pid {second.pid} has not bound" in rig.history()
    assert f"pid {first.pid} has not bound" not in rig.history()

    # Its own daemon gone, the agent starts another at once: the second one
    # used up its grace and is not waited for again.
    assert _wait_until(rig.healthy, 10)
    os.kill(int(rig.spawns()[-1]), signal.SIGKILL)
    assert _wait_until(lambda: len(rig.spawns()) == 2, 15), rig.history()
    assert rig.history().count(f"is starting (pid {second.pid})") == 1


# ── The background prune ─────────────────────────────────────────


def _old_logs(logs: Path, n: int) -> list[str]:
    logs.mkdir(exist_ok=True)
    names = [f"daemon_20261120_{i:06d}.log" for i in range(n)]
    for name in names:
        (logs / name).write_text("run\n")
    return names


def test_a_finished_prunes_pid_is_never_signalled(tmp_path: Path) -> None:
    """SUP_PRUNE_PID outlived the prune. Pids wrap every 7-25 minutes here, so
    the exit trap signalled whatever had the pid by then (about 3% of stops),
    and while that process lived no prune ran. Here a sleep stands in for the
    process that got the pid."""
    names = _old_logs(tmp_path / "logs", 10)
    other = subprocess.Popen(["sleep", "60"])
    try:
        body = f"""
SUP_PRUNE_PID={other.pid}
sup_prune_run_logs_bg
[ "$SUP_PRUNE_PID" != {other.pid} ] && wait "$SUP_PRUNE_PID"
SUP_PRUNE_PID={other.pid}
sup_stop_helpers
echo done
"""
        res = _run_lib(tmp_path, body, PREP_SUPERVISOR_KEEP_RUN_LOGS="3")
        assert "done" in res.stdout, res.stderr
        assert other.poll() is None, "signalled a process that only had the prune's old pid"
    finally:
        other.kill()
        other.wait()
    assert sorted(p.name for p in (tmp_path / "logs").glob("daemon_*.log")) == names[-2:], (
        "skipped the prune while another process had the old pid"
    )


@pytest.mark.skipif(not HAVE_LSOF, reason="needs lsof")
@pytest.mark.parametrize("how", ["sigterm", "stop_file"])
def test_agent_exit_takes_its_whole_prune_with_it(rig: Rig, how: str) -> None:
    """The prune's lsof runs in a command substitution, a grandchild that
    `pkill -P` did not reach; and the stop-file exit skipped the helpers
    altogether. A held-up lsof +d stands in for a long prune."""
    _old_logs(rig.logs, 30)
    stub_bin = _blocking_stub(rig.tmp, "lsof", "/usr/sbin/lsof", when="+d")
    rig.start_other_daemon()  # the agent waits, and reads its stop file
    agent = rig.start("agent", PATH=f"{stub_bin}:{SYSTEM_PATH}", PREP_SUPERVISOR_KEEP_RUN_LOGS="5")
    assert _wait_until(lambda: "served by a healthy daemon" in rig.history(), 15)
    assert _wait_until(lambda: any(" +d " in line for line in _process_group(agent.pid)), 10), (
        _process_group(agent.pid)
    )

    if how == "sigterm":
        agent.send_signal(signal.SIGTERM)
    else:
        rig.agent_stop_file.touch()
    assert agent.wait(15) == 0
    assert _wait_until(lambda: _process_group(agent.pid) == [], 5), _process_group(agent.pid)


@pytest.mark.skipif(not HAVE_LSOF, reason="needs lsof")
def test_history_is_not_trimmed_while_the_prune_runs(tmp_path: Path) -> None:
    """A line the prune appends between the trim's tail and its mv goes to the
    replaced file, so the supervisor does not trim while its prune runs."""
    _old_logs(tmp_path / "logs", 10)
    hist = tmp_path / "logs" / "history.log"
    hist.write_text("".join(f"old line {i:05d} {'x' * 40}\n" for i in range(2000)))
    stub_bin = _blocking_stub(tmp_path, "lsof", "/usr/sbin/lsof", when="+d")
    body = f"""
sup_prune_run_logs_bg
sleep 1
sup_log "while pruning"
echo "trims while pruning: $(grep -c 'history.log passed' "$HISTORY_LOG")"
touch "{tmp_path / "release"}"
wait "$SUP_PRUNE_PID"
sup_log "after the prune"
"""
    res = _run_lib(
        tmp_path,
        body,
        PATH=f"{stub_bin}:{SYSTEM_PATH}",
        PREP_SUPERVISOR_KEEP_RUN_LOGS="3",
        PREP_SUPERVISOR_HISTORY_MAX_KB="64",
    )
    assert "trims while pruning: 0" in res.stdout, res.stdout + res.stderr
    text = hist.read_text()
    assert "history.log passed 64 KB" in text
    for line in ("while pruning", "removed 8 old run log(s)", "after the prune"):
        assert line in text, line
    assert hist.stat().st_size < 64 * 1024


# ── The spawn lock ───────────────────────────────────────────────


def _dead_pid() -> int:
    dead = subprocess.Popen(["true"])
    dead.wait()
    return dead.pid


def test_two_supervisors_finding_a_stale_spawn_lock_at_once_take_it_once(
    tmp_path: Path,
) -> None:
    """Both judged a lock left by a dead pid stale, and the second one's
    rm/rmdir removed the first one's fresh lock: both started a daemon. That
    needs the second to lag the first by a few ms, so the trials sweep its
    lag over 0-14 ms, twice (the old lib: 5-7 double winners in 30). A
    takeover lock lets one through."""
    logs = tmp_path / "logs"
    logs.mkdir()
    lock = tmp_path / "spawnlock"
    go = tmp_path / "go"
    # A winner keeps the lock a moment, as a supervisor does until its daemon
    # shows up; one that exited at once would leave a stale lock to take.
    script = (
        f'set -u\n. "{LIB}"\n'
        f'while [ ! -f "{go}" ]; do :; done\n'
        'sleep "$LAG"\n'
        'if sup_take_spawn_lock && [ "$SUP_LOCK_HELD" = 1 ]; then echo WON; sleep 0.5; fi\n'
    )
    env = {
        "PATH": SYSTEM_PATH,
        "SUP_TAG": "[test]",
        "LOG_DIR": str(logs),
        "HISTORY_LOG": str(logs / "history.log"),
        "DAEMON_PORT": "1",
        "STOP_FILE": str(tmp_path / "stop"),
        "PREP_SUPERVISOR_SPAWN_LOCK": str(lock),
    }
    winners = []
    for trial in range(30):
        shutil.rmtree(lock, ignore_errors=True)
        shutil.rmtree(f"{lock}.takeover", ignore_errors=True)
        go.unlink(missing_ok=True)
        lock.mkdir()
        (lock / "pid").write_text(f"{_dead_pid()}\n")
        procs = [
            subprocess.Popen(
                ["bash", "-c", script],
                env={**env, "LAG": f"{lag:.3f}"},
                stdout=subprocess.PIPE,
                text=True,
            )
            for lag in (0, (trial % 15) * 0.001)
        ]
        time.sleep(0.3)
        go.touch()
        winners.append(sum("WON" in p.communicate(timeout=30)[0] for p in procs))
    assert winners == [1] * 30


@pytest.mark.parametrize("kind", ["symlink", "file", "missing_parent"])
def test_a_spawn_lock_that_cannot_be_used_does_not_stop_a_spawn(tmp_path: Path, kind: str) -> None:
    """A lock path that is a symlink, a file, or under a missing folder made
    the supervisor wait forever on a free port, and through a symlink the
    takeover deleted <target>/pid. It now logs once and goes on without."""
    target = tmp_path / "target"
    target.mkdir()
    (target / "pid").write_text(f"{_dead_pid()}\n")
    lock = tmp_path / "spawnlock"
    if kind == "symlink":
        lock.symlink_to(target)
    elif kind == "file":
        lock.write_text("not a lock\n")
    else:
        lock = tmp_path / "missing" / "spawnlock"
    res = _run_lib(
        tmp_path,
        'sup_wait_for_free_port\necho "returned $?"',
        timeout=30,
        DAEMON_PORT=str(_free_port()),
        PREP_SUPERVISOR_SPAWN_LOCK=str(lock),
    )
    assert "returned 0" in res.stdout, res.stdout + res.stderr
    assert "cannot use the spawn lock" in _lib_history(tmp_path)
    assert (target / "pid").exists()


# ── An IPv6-only listener ────────────────────────────────────────


@pytest.mark.skipif(not HAVE_LSOF, reason="needs lsof")
def test_an_ipv6_only_listener_leaves_the_port_free(tmp_path: Path) -> None:
    """lsof shows a listener on [::] as *:PORT, as it does one on 0.0.0.0.
    Taken for a holder, an IPv6-only one kept the supervisor waiting forever,
    though a daemon's bind to 127.0.0.1 would succeed."""
    if not socket.has_ipv6:
        pytest.skip("no IPv6")
    v6 = socket.socket(socket.AF_INET6)
    v6.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
    v6.bind(("::", 0))
    v6.listen(1)
    port = v6.getsockname()[1]
    try:
        with socket.socket() as v4:
            v4.bind(("127.0.0.1", port))  # 127.0.0.1 is free
        res = _run_lib(
            tmp_path,
            'sup_wait_for_free_port\necho "returned $?"',
            timeout=30,
            DAEMON_PORT=str(port),
            PREP_SUPERVISOR_SPAWN_LOCK=str(tmp_path / "spawnlock"),
        )
    finally:
        v6.close()
    assert "returned 0" in res.stdout, _lib_history(tmp_path)


# ── dev.sh ───────────────────────────────────────────────────────


def _run_dev(
    tmp_path: Path, body: str, path: str = SYSTEM_PATH, timeout: float = 60, **env: str
) -> subprocess.CompletedProcess[str]:
    """Source dev.sh for its functions and run body, with HOME in tmp_path.

    Refuses a dev.sh that would start its services when sourced, or whose
    cleanup_all kills by pattern or touches a stop file: run against one,
    these tests would reach the real supervisors and dev servers on this
    Mac (the default stop file is the live watchdog's)."""
    text = DEV.read_text()
    assert '[ "${BASH_SOURCE[0]}" = "$0" ] || return 0' in text, "dev.sh runs main when sourced"
    body_lines = text.split("cleanup_all() {", 1)[1].split("\n}\n", 1)[0].splitlines()
    cleanup = "\n".join(line for line in body_lines if not line.lstrip().startswith("#"))
    assert "pkill -f" not in cleanup, "cleanup_all kills by pattern"
    assert "STOP_FILE" not in cleanup, "cleanup_all touches a stop file"
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    return subprocess.run(
        ["bash", "-c", f'. "{DEV}"\n{body}\n'],
        env={
            "PATH": path,
            "HOME": str(home),
            "PREP_DAEMON_STOP_FILE": str(tmp_path / "dev_stop"),
            **env,
        },
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _dev_ports(port: int) -> str:
    """Point cleanup_all's kill_port calls at a port nothing listens on."""
    names = "DASHBOARD STORYBOOK STORYBOOK_PUBLIC MARKETING DOCS SUPPORT PAYMENTS"
    return "".join(f"{n}_PORT={port}\n" for n in names.split())


LISTENER = r"""
import socket, sys, time
srv = socket.socket()
srv.bind(("127.0.0.1", int(sys.argv[1])))
srv.listen(8)
open(sys.argv[2], "w").close()
conns = []
while True:
    conns.append(srv.accept()[0])
"""

CLIENT = r"""
import socket, sys, time
s = socket.create_connection(("127.0.0.1", int(sys.argv[1])))
open(sys.argv[2], "w").close()
time.sleep(120)
"""


@pytest.mark.skipif(not HAVE_LSOF, reason="needs lsof")
def test_dev_kill_port_kills_the_listener_not_its_clients(tmp_path: Path) -> None:
    """`lsof -ti :PORT` listed every client of the port too: on :8400 that
    killed the mcp-remote bridges of Claude's apps, which never restart
    them."""
    port = _free_port()
    listening, connected = tmp_path / "listening", tmp_path / "connected"
    listener = subprocess.Popen([sys.executable, "-c", LISTENER, str(port), str(listening)])
    client = None
    try:
        assert _wait_until(listening.exists, 10)
        client = subprocess.Popen([sys.executable, "-c", CLIENT, str(port), str(connected)])
        assert _wait_until(connected.exists, 10)
        res = _run_dev(tmp_path, f"kill_port {port}")
        assert f"Port {port} in use by PID {listener.pid}" in res.stdout, res.stdout + res.stderr
        assert listener.wait(5) is not None
        assert client.poll() is None, "killed a client of the port"
    finally:
        for proc in (listener, client):
            if proc is not None and proc.poll() is None:
                proc.kill()
                proc.wait()


def test_dev_stop_pids_does_not_kill_a_pid_that_now_runs_something_else(
    tmp_path: Path,
) -> None:
    """stop_pids SIGKILLs what is left after 10 s. A pid that exited in that
    time may belong to another process by then; one whose command changed is
    left alone. A process that execs another program stands in for that."""
    body = """
same=$(sh -c 'sleep 60 >/dev/null 2>&1 & echo $!')
changed=$(sh -c 'sh -c "sleep 2; exec sleep 61" >/dev/null 2>&1 & echo $!')
stop_pids "$same" "$changed"
echo "same=$same changed=$changed"
"""
    res = _run_dev(tmp_path, body)
    pids = dict(item.split("=") for item in res.stdout.split() if item.count("=") == 1)
    same, changed = int(pids["same"]), int(pids["changed"])
    try:
        assert _wait_until(lambda: not _alive(same), 5), "left a process that kept its command"
        assert _alive(changed), "killed a pid whose command had changed"
        assert f"PID {same} did not exit in 10 s" in res.stdout
    finally:
        for pid in (same, changed):
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)


def test_dev_cleanup_leaves_a_pid_that_is_no_longer_its_watchdog(tmp_path: Path) -> None:
    """cleanup_all trusted DAEMON_PID: after its watchdog had exited and the
    pid had gone to another process, Ctrl-C SIGKILLed that process's
    children. DAEMON_PID from the environment was trusted as well."""
    stranger = subprocess.Popen(
        ["sh", "-c", "sleep 60 & wait"], stdout=subprocess.DEVNULL, start_new_session=True
    )
    try:
        assert _wait_until(lambda: bool(_children(stranger.pid)), 5)
        kids = _children(stranger.pid)
        body = f"""{_dev_ports(_free_port())}
echo "after sourcing: [$DAEMON_PID]"
DAEMON_PID={stranger.pid}
cleanup_all
"""
        res = _run_dev(tmp_path, body, DAEMON_PID=str(stranger.pid))
        assert "after sourcing: []" in res.stdout, res.stdout + res.stderr
        assert "All services stopped" in res.stdout, res.stdout + res.stderr
        assert stranger.poll() is None
        assert all(_alive(int(k)) for k in kids), "killed the children of a stranger"
    finally:
        os.killpg(stranger.pid, signal.SIGKILL)
        stranger.wait()


def _children(pid: int) -> list[str]:
    return subprocess.run(["pgrep", "-P", str(pid)], capture_output=True, text=True).stdout.split()


def test_dev_cleanup_stops_its_own_watchdog_and_no_other(rig: Rig) -> None:
    """Exit ran `pkill -f daemon_watchdog.sh` and touched the shared stop file,
    which reached every watchdog on the Mac, other worktrees' too, and each
    one's trap stopped its daemon."""
    rig.start("watchdog")  # someone else's watchdog, on rig.port
    assert _wait_until(rig.healthy, 15), rig.history()
    other_daemon = int(rig.spawns()[0])

    port = _free_port()
    spawns = rig.tmp / "own_spawns"
    body = f"""{_dev_ports(_free_port())}
export FAKE_SPAWNS="{spawns}"
PROJECT_ROOT="{rig.project}" DAEMON_PORT={port} LOG_DIR="{rig.tmp / "own_logs"}" \\
  PREP_DAEMON_STOP_FILE="{rig.tmp / "own_stop"}" \\
  PREP_SUPERVISOR_SPAWN_LOCK="{rig.tmp / "own_lock"}" \\
  "{WATCHDOG}" >/dev/null 2>&1 &
DAEMON_PID=$!
i=0
until curl -s -o /dev/null "http://127.0.0.1:{port}/health" || [ $i -ge 150 ]; do
  sleep 0.2; i=$((i + 1))
done
cleanup_all
"""
    res = _run_dev(rig.tmp, body, timeout=90)
    assert "All services stopped" in res.stdout, res.stdout + res.stderr
    assert spawns.exists(), res.stdout + res.stderr
    own_daemon = int(spawns.read_text().split()[0])
    assert _wait_until(lambda: not _alive(own_daemon), 10), "its own daemon kept running"
    assert rig.healthy() and _alive(other_daemon), "stopped another watchdog's daemon"
    assert not rig.stop_file.exists()
    time.sleep(2)
    assert rig.healthy() and len(rig.spawns()) == 1


@pytest.mark.parametrize("installed", ["not_loaded", "before_waiting", "differs", "same"])
def test_dev_says_what_the_loaded_launchagent_will_do(tmp_path: Path, installed: str) -> None:
    """Any byte difference used to read as "may not wait": a comment-only edit
    in a worktree warned like an agent from before the supervisors waited."""
    label = "com.magneticanomaly.sourceprep.daemon"
    listing = "PID\tStatus\tLabel\n" + ("" if installed == "not_loaded" else f"1\t0\t{label}\n")
    stub_bin, _ = _stub_launchctl(tmp_path, listing)
    agent_dir = tmp_path / "home" / ".local" / "share" / "sourceprep" / "launchagent"
    agent_dir.mkdir(parents=True)
    shutil.copy(BOOTSTRAP, agent_dir / "launchagent_bootstrap.sh")
    if installed == "differs":
        (agent_dir / "daemon_supervisor_lib.sh").write_text("sup_wait_for_free_port() {\n  :\n}\n")
    elif installed in ("same", "not_loaded"):
        shutil.copy(LIB, agent_dir / "daemon_supervisor_lib.sh")
    res = _run_dev(
        tmp_path, "DAEMON_PORT=8400\nwarn_about_launchagent", path=f"{stub_bin}:{SYSTEM_PATH}"
    )
    out = res.stdout
    waits = "Whichever daemon binds first serves" in out
    old = "does not wait for this watchdog's daemon" in out
    stale = "differ from this checkout's" in out
    assert (waits, old, stale) == {
        "not_loaded": (False, False, False),
        "before_waiting": (False, True, False),
        "differs": (True, False, True),
        "same": (True, False, False),
    }[installed], out + res.stderr
