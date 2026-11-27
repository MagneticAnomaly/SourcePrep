"""The daemon lists folders so a browser can pick a project path.

A page in a browser cannot learn the absolute path of a folder the user picks:
the File System Access API hands back a name, never a path. The dashboard
served at ``/ui`` therefore asks the daemon, which runs on the same machine,
to list folders, and the user picks one from that list.

The listing names directories only. It never returns a file name or any file
content, and a cross-site page cannot call it.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import prep.core.folder_listing as fl
from prep.core.folder_listing import FolderListingError, list_folder, places

DAEMON = "http://127.0.0.1:8400"


@pytest.fixture
def tree(tmp_path: Path) -> Path:
    """A folder holding directories, a hidden directory, a repo and a file."""
    root = tmp_path / "work"
    (root / "beta").mkdir(parents=True)
    (root / "Alpha").mkdir()
    (root / ".cache").mkdir()
    (root / "repo" / ".git").mkdir(parents=True)
    (root / "notes.txt").write_text("secret words")
    return root


def _names(listing: dict) -> list[str]:
    return [e["name"] for e in listing["entries"]]


# ── what a listing holds ─────────────────────────────────────────────


def test_lists_directories_sorted_without_regard_to_case(tree):
    assert _names(list_folder(str(tree))) == ["Alpha", "beta", "repo"]


def test_never_names_a_file(tree):
    listing = list_folder(str(tree), show_hidden=True)
    assert "notes.txt" not in _names(listing)
    assert "secret words" not in repr(listing)


def test_hidden_folders_are_left_out_unless_asked_for(tree):
    assert ".cache" not in _names(list_folder(str(tree)))
    assert _names(list_folder(str(tree), show_hidden=True)) == [".cache", "Alpha", "beta", "repo"]


def test_each_entry_carries_its_absolute_path(tree):
    entries = {e["name"]: e["path"] for e in list_folder(str(tree))["entries"]}
    assert entries["beta"] == str(tree / "beta")


def test_a_folder_holding_a_git_directory_is_marked_as_a_repo(tree):
    marks = {e["name"]: e["is_repo"] for e in list_folder(str(tree))["entries"]}
    assert marks == {"Alpha": False, "beta": False, "repo": True}


def test_the_listing_names_its_own_path_and_parent(tree):
    listing = list_folder(str(tree / "beta"))
    assert listing["path"] == str(tree / "beta")
    assert listing["parent"] == str(tree)


def test_crumbs_walk_from_the_root_to_the_folder(tree):
    crumbs = list_folder(str(tree))["crumbs"]
    assert crumbs[0]["path"] == os.path.abspath(os.sep)
    assert crumbs[-1] == {"name": "work", "path": str(tree)}
    # Each crumb is the parent of the next.
    for parent, child in zip(crumbs, crumbs[1:], strict=False):
        assert os.path.dirname(child["path"]) == parent["path"]


def test_the_root_has_no_parent():
    listing = list_folder(os.path.abspath(os.sep))
    assert listing["parent"] is None
    assert len(listing["crumbs"]) == 1


def test_a_symlink_to_a_folder_is_listed_and_a_broken_one_is_not(tree):
    (tree / "link").symlink_to(tree / "beta", target_is_directory=True)
    (tree / "dangling").symlink_to(tree / "nowhere", target_is_directory=True)
    names = _names(list_folder(str(tree)))
    assert "link" in names and "dangling" not in names


def test_the_path_is_not_rewritten_through_symlinks(tree):
    """The user sees the path they walked, not where a symlink leads."""
    (tree / "link").symlink_to(tree / "beta", target_is_directory=True)
    assert list_folder(str(tree / "link"))["path"] == str(tree / "link")


def test_a_long_listing_is_cut_and_says_so(tree):
    for i in range(5):
        (tree / f"dir{i}").mkdir()
    listing = list_folder(str(tree), limit=3)
    assert len(listing["entries"]) == 3
    assert listing["truncated"] is True
    assert list_folder(str(tree))["truncated"] is False


# ── which folder is listed ───────────────────────────────────────────


def test_no_path_means_the_home_folder(tree, monkeypatch):
    monkeypatch.setattr(fl, "_home", lambda: str(tree))
    for nothing in (None, "", "   "):
        assert list_folder(nothing)["path"] == str(tree)


def test_a_tilde_is_the_home_folder(tree, monkeypatch):
    monkeypatch.setenv("HOME", str(tree))
    monkeypatch.setenv("USERPROFILE", str(tree))
    assert list_folder("~/beta")["path"] == str(tree / "beta")


def test_dots_and_trailing_slashes_are_tidied(tree):
    assert list_folder(str(tree / "beta" / "..") + os.sep)["path"] == str(tree)


# ── refusals ─────────────────────────────────────────────────────────


def _refusal(path: str) -> FolderListingError:
    with pytest.raises(FolderListingError) as caught:
        list_folder(path)
    return caught.value


def test_a_relative_path_is_refused():
    assert _refusal("some/folder").code == "PATH_NOT_ABSOLUTE"


def test_a_missing_folder_is_refused(tree):
    err = _refusal(str(tree / "gone"))
    assert (err.code, err.status_code) == ("PATH_NOT_FOUND", 404)


def test_a_file_is_refused(tree):
    assert _refusal(str(tree / "notes.txt")).code == "NOT_A_DIRECTORY"


@pytest.mark.skipif(
    sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
    reason="needs POSIX permissions and a non-root user",
)
def test_a_folder_that_cannot_be_read_is_refused(tree):
    locked = tree / "locked"
    locked.mkdir()
    locked.chmod(0o000)
    try:
        err = _refusal(str(locked))
    finally:
        locked.chmod(0o755)
    assert (err.code, err.status_code) == ("PATH_NOT_READABLE", 403)


# ── places ───────────────────────────────────────────────────────────


def test_places_start_with_the_home_folder(tree, monkeypatch):
    monkeypatch.setattr(fl, "_home", lambda: str(tree))
    monkeypatch.setattr(fl, "_volume_parents", lambda: [])
    assert places() == [{"label": "Home", "path": str(tree)}]


def test_places_list_mounted_volumes(tree, tmp_path, monkeypatch):
    volumes = tmp_path / "Volumes"
    (volumes / "Fast Disk").mkdir(parents=True)
    (volumes / ".hidden").mkdir()
    (volumes / "a-file").write_text("x")
    # macOS lists the boot volume as a symlink to the root: not a second place.
    (volumes / "Boot").symlink_to(os.path.abspath(os.sep), target_is_directory=True)
    monkeypatch.setattr(fl, "_home", lambda: str(tree))
    monkeypatch.setattr(fl, "_volume_parents", lambda: [str(volumes), str(tmp_path / "absent")])
    assert places() == [
        {"label": "Home", "path": str(tree)},
        {"label": "Fast Disk", "path": str(volumes / "Fast Disk")},
    ]


def test_places_leave_out_macos_system_mounts(tree, tmp_path, monkeypatch):
    """/Volumes also holds mounts macOS makes for itself, such as Time Machine snapshots."""
    volumes = tmp_path / "Volumes"
    (volumes / "com.apple.TimeMachine.localsnapshots").mkdir(parents=True)
    (volumes / "Data").mkdir()
    monkeypatch.setattr(fl, "_home", lambda: str(tree))
    monkeypatch.setattr(fl, "_volume_parents", lambda: [str(volumes)])
    assert [p["label"] for p in places()] == ["Home", "Data"]


def test_places_list_windows_drives(tree, monkeypatch):
    """Windows has no single root, so each drive is a place."""
    monkeypatch.setattr(fl, "_home", lambda: str(tree))
    monkeypatch.setattr(fl, "_volume_parents", lambda: [])
    monkeypatch.setattr(fl, "_drive_roots", lambda: ["C:\\", "D:\\"])
    assert places()[1:] == [{"label": "C:", "path": "C:\\"}, {"label": "D:", "path": "D:\\"}]


def test_a_refused_folder_on_macos_says_where_to_grant_access(tree, monkeypatch):
    """macOS privacy controls refuse Desktop, Documents and external disks by default."""

    def deny(_path):
        raise PermissionError(1, "Operation not permitted")

    monkeypatch.setattr(fl.os, "scandir", deny)
    monkeypatch.setattr(fl.sys, "platform", "darwin")
    err = _refusal(str(tree))
    assert err.code == "PATH_NOT_READABLE"
    assert "Privacy & Security" in (err.hint or "")


def test_an_ordinary_permission_refusal_does_not_blame_macos_privacy(tree, monkeypatch):
    """Privacy controls answer EPERM. EACCES is the folder's own permissions."""

    def deny(_path):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(fl.os, "scandir", deny)
    monkeypatch.setattr(fl.sys, "platform", "darwin")
    err = _refusal(str(tree))
    assert (err.code, err.status_code) == ("PATH_NOT_READABLE", 403)
    assert "Privacy" not in (err.hint or "")


def test_a_listing_carries_the_places(tree, monkeypatch):
    monkeypatch.setattr(fl, "_home", lambda: str(tree))
    monkeypatch.setattr(fl, "_volume_parents", lambda: [])
    assert list_folder(str(tree))["places"] == [{"label": "Home", "path": str(tree)}]


# ── the endpoint ─────────────────────────────────────────────────────


@pytest.fixture
def client() -> TestClient:
    import prep.server as server

    return TestClient(server.app, base_url=DAEMON)


def test_the_endpoint_returns_the_listing(client, tree):
    resp = client.post("/folders/list", json={"path": str(tree)})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["success"] is True
    assert [e["name"] for e in body["data"]["entries"]] == ["Alpha", "beta", "repo"]
    assert body["data"]["path"] == str(tree)


def test_the_endpoint_shows_hidden_folders_on_request(client, tree):
    resp = client.post("/folders/list", json={"path": str(tree), "show_hidden": True})
    assert ".cache" in [e["name"] for e in resp.json()["data"]["entries"]]


def test_the_endpoint_lists_the_home_folder_when_no_path_is_given(client, tree, monkeypatch):
    monkeypatch.setattr(fl, "_home", lambda: str(tree))
    resp = client.post("/folders/list", json={})
    assert resp.json()["data"]["path"] == str(tree)


def test_the_endpoint_reports_a_missing_folder(client, tree):
    resp = client.post("/folders/list", json={"path": str(tree / "gone")})
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "PATH_NOT_FOUND"


def test_a_same_origin_page_may_list_folders(client, tree):
    resp = client.post("/folders/list", json={"path": str(tree)}, headers={"Origin": DAEMON})
    assert resp.status_code == 200, resp.text


@pytest.mark.parametrize("origin", ["https://evil.example", "http://127.0.0.1:9999", "null"])
def test_a_cross_site_page_cannot_list_folders(client, tree, origin):
    resp = client.post("/folders/list", json={"path": str(tree)}, headers={"Origin": origin})
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "ORIGIN_NOT_ALLOWED"


def test_the_listing_is_not_offered_over_get(client, tree):
    """GET skips the Origin check and puts the path in the URL and the access log."""
    resp = client.get("/folders/list", params={"path": str(tree)})
    assert resp.status_code in (404, 405)
