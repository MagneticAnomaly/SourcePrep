"""Tests for the native OS folder/file picker (``POST /folders/pick``)."""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

import prep.core.folder_picker as fp
from prep.api.disconnect import RequestCancellationToken
from prep.core.folder_picker import is_local_client, pick_folder_native, resolve_start_dir

DAEMON = "http://127.0.0.1:8400"


class _FakeProcess:
    def __init__(
        self,
        returncode: int = 0,
        stdout: bytes = b"",
        stderr: bytes = b"",
        hang: bool = False,
    ) -> None:
        self.returncode: int | None = None if hang else returncode
        self._final_rc = returncode
        self._stdout = stdout
        self._stderr = stderr
        self._hang = hang
        self.terminated = False
        self.killed = False
        self._done = asyncio.Event()

    async def communicate(self) -> tuple[bytes, bytes]:
        if self._hang:
            await self._done.wait()
        self.returncode = self._final_rc
        return self._stdout, self._stderr

    def terminate(self) -> None:
        self.terminated = True
        self.returncode = -15
        self._done.set()

    def kill(self) -> None:
        self.killed = True
        self.returncode = -9
        self._done.set()

    async def wait(self) -> int:
        if self._hang:
            await self._done.wait()
        return self.returncode or 0


# ── helpers: local client & start dir ───────────────────────────────


def test_is_local_client_accepts_loopback_and_tauri_origins() -> None:
    assert is_local_client("127.0.0.1", "http://localhost:5274")
    assert is_local_client("::1", "http://127.0.0.1:8400")
    assert is_local_client("127.0.0.1", "tauri://localhost")
    assert is_local_client("127.0.0.1", "https://tauri.localhost")
    assert is_local_client("testclient", None)


def test_is_local_client_refuses_remote_peer_or_lan_origin() -> None:
    assert not is_local_client("192.168.1.42", "http://127.0.0.1:8400")
    # A LAN browser proxied through Vite still carries its LAN Origin.
    assert not is_local_client("127.0.0.1", "http://192.168.1.42:5274")
    assert not is_local_client("127.0.0.1", "https://evil.example")


def test_resolve_start_dir_walks_up_partial_typed_path(tmp_path: Path) -> None:
    existing = tmp_path / "projects"
    existing.mkdir()
    partial = existing / "half-typed-repo"
    assert resolve_start_dir(str(partial)) == str(existing)


def test_resolve_start_dir_falls_back_to_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    assert resolve_start_dir("relative/path") == str(tmp_path)
    assert resolve_start_dir("") == str(tmp_path)


# ── platform command execution ──────────────────────────────────────


@pytest.mark.asyncio
async def test_macos_finder_returns_normalized_picked_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: list[tuple[Any, ...]] = []

    async def fake_exec(*argv: Any, **_kwargs: Any) -> _FakeProcess:
        captured.append(argv)
        # macOS `POSIX path of (choose folder)` carries a trailing slash.
        return _FakeProcess(0, stdout=f"{tmp_path}/\n".encode())

    monkeypatch.setattr(fp.sys, "platform", "darwin")
    monkeypatch.setattr(fp.shutil, "which", lambda name: "/usr/bin/osascript" if name == "osascript" else None)
    monkeypatch.setattr(fp.asyncio, "create_subprocess_exec", fake_exec)

    res = await pick_folder_native(str(tmp_path), directory=True, prompt="Pick Repo")
    assert res == {"supported": True, "cancelled": False, "path": str(tmp_path)}
    assert captured[0][0] == "/usr/bin/osascript"
    assert captured[0][-3:] == ("Pick Repo", "1", str(tmp_path))


@pytest.mark.asyncio
async def test_macos_finder_reports_user_cancel(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_exec(*_argv: Any, **_kwargs: Any) -> _FakeProcess:
        return _FakeProcess(1, stderr=b"execution error: User canceled. (-128)\n")

    monkeypatch.setattr(fp.sys, "platform", "darwin")
    monkeypatch.setattr(fp.shutil, "which", lambda _name: "/usr/bin/osascript")
    monkeypatch.setattr(fp.asyncio, "create_subprocess_exec", fake_exec)

    res = await pick_folder_native()
    assert res == {"supported": True, "cancelled": True, "path": None}


@pytest.mark.asyncio
async def test_macos_headless_failure_reports_unsupported(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_exec(*_argv: Any, **_kwargs: Any) -> _FakeProcess:
        return _FakeProcess(1, stderr=b"execution error: No user interaction allowed. (-1713)\n")

    monkeypatch.setattr(fp.sys, "platform", "darwin")
    monkeypatch.setattr(fp.shutil, "which", lambda _name: "/usr/bin/osascript")
    monkeypatch.setattr(fp.asyncio, "create_subprocess_exec", fake_exec)

    res = await pick_folder_native()
    assert res == {"supported": False, "cancelled": False, "path": None}


@pytest.mark.asyncio
async def test_linux_headless_without_display_reports_unsupported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(fp.sys, "platform", "linux")
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setattr(fp.shutil, "which", lambda _name: "/usr/bin/zenity")

    res = await pick_folder_native()
    assert res == {"supported": False, "cancelled": False, "path": None}


@pytest.mark.asyncio
async def test_linux_zenity_picks_and_cancels(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fp.sys, "platform", "linux")
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setattr(fp.shutil, "which", lambda name: "/usr/bin/zenity" if name == "zenity" else None)

    async def pick_exec(*_argv: Any, **_kwargs: Any) -> _FakeProcess:
        return _FakeProcess(0, stdout=f"{tmp_path}\n".encode())

    monkeypatch.setattr(fp.asyncio, "create_subprocess_exec", pick_exec)
    assert await pick_folder_native(str(tmp_path)) == {
        "supported": True,
        "cancelled": False,
        "path": str(tmp_path),
    }

    async def cancel_exec(*_argv: Any, **_kwargs: Any) -> _FakeProcess:
        return _FakeProcess(1)

    monkeypatch.setattr(fp.asyncio, "create_subprocess_exec", cancel_exec)
    assert await pick_folder_native(str(tmp_path)) == {
        "supported": True,
        "cancelled": True,
        "path": None,
    }


@pytest.mark.asyncio
async def test_windows_powershell_picks_and_cancels(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fp.sys, "platform", "win32")
    monkeypatch.setattr(
        fp.shutil,
        "which",
        lambda name: "C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe"
        if name == "powershell"
        else None,
    )

    async def pick_exec(*_argv: Any, **_kwargs: Any) -> _FakeProcess:
        return _FakeProcess(0, stdout=b"/work/repo")

    monkeypatch.setattr(fp.asyncio, "create_subprocess_exec", pick_exec)
    res = await pick_folder_native()
    assert res["supported"] is True and res["cancelled"] is False and res["path"] is not None

    async def cancel_exec(*_argv: Any, **_kwargs: Any) -> _FakeProcess:
        return _FakeProcess(2)

    monkeypatch.setattr(fp.asyncio, "create_subprocess_exec", cancel_exec)
    assert await pick_folder_native() == {"supported": True, "cancelled": True, "path": None}


@pytest.mark.asyncio
async def test_client_disconnect_terminates_open_picker_dialog(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    proc = _FakeProcess(hang=True)

    async def fake_exec(*_argv: Any, **_kwargs: Any) -> _FakeProcess:
        return proc

    monkeypatch.setattr(fp.sys, "platform", "darwin")
    monkeypatch.setattr(fp.shutil, "which", lambda _name: "/usr/bin/osascript")
    monkeypatch.setattr(fp.asyncio, "create_subprocess_exec", fake_exec)

    token = RequestCancellationToken(loop=asyncio.get_running_loop())
    task = asyncio.create_task(pick_folder_native(cancel_token=token))
    await asyncio.sleep(0.02)
    token.cancel("client disconnected")
    res = await task

    assert proc.terminated is True
    assert res == {"supported": True, "cancelled": True, "path": None}


# ── FastAPI endpoint ────────────────────────────────────────────────


@pytest.fixture
def client() -> TestClient:
    import prep.server as server

    return TestClient(server.app, base_url=DAEMON)


def test_pick_endpoint_returns_selected_path(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_pick(*_args: Any, **_kwargs: Any) -> fp.PickResult:
        return {"supported": True, "cancelled": False, "path": str(tmp_path)}

    monkeypatch.setattr("prep.api.routers.folders.pick_folder_native", fake_pick)
    resp = client.post(
        "/folders/pick",
        json={"initial_path": str(tmp_path), "directory": True},
        headers={"Origin": DAEMON},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"] == {
        "supported": True,
        "cancelled": False,
        "path": str(tmp_path),
    }


@pytest.mark.parametrize("origin", ["https://evil.example", "http://127.0.0.1:9999", "null"])
def test_cross_site_page_cannot_open_native_picker(client: TestClient, origin: str) -> None:
    resp = client.post("/folders/pick", json={}, headers={"Origin": origin})
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "ORIGIN_NOT_ALLOWED"
