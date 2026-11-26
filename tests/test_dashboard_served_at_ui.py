"""The built dashboard must load when the daemon serves it at ``/ui``.

A user without the desktop app runs ``prep serve`` and opens
``http://localhost:8400/ui``. The page is only usable if every file its
``index.html`` asks for resolves under ``/ui/``. A bundle built with Vite's
default ``base: '/'`` asks for ``/assets/...`` at the daemon's root instead,
which is a 404 and a blank page.

The bundle is a build artifact (``npm run build`` in ``src/prep/dashboard``)
and is not in git, so these tests skip when it is absent. CI builds it first
and sets ``PREP_REQUIRE_DASHBOARD_BUNDLE=1``, which turns the skip into a
failure.
"""
from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urljoin

import pytest
from fastapi.testclient import TestClient

from tools.check_wheel import asset_urls

BUNDLE = Path(__file__).resolve().parent.parent / "src" / "prep" / "dashboard" / "dist"


@pytest.fixture(scope="module")
def index_html() -> str:
    index = BUNDLE / "index.html"
    if not index.is_file():
        message = f"no built dashboard at {BUNDLE}; run `npm run build` in src/prep/dashboard"
        if os.environ.get("PREP_REQUIRE_DASHBOARD_BUNDLE") == "1":
            pytest.fail(message)
        pytest.skip(message)
    return index.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def client() -> TestClient:
    from prep.server import app, mount_dashboard

    mount_dashboard()
    return TestClient(app)


def test_the_page_itself_is_served(index_html, client):
    r = client.get("/ui/")
    assert r.status_code == 200
    assert '<div id="root">' in r.text


def test_the_page_asks_for_nothing_at_the_daemon_root(index_html):
    """``/assets/x.js`` only works when the bundle is served from ``/``."""
    rooted = [url for url in asset_urls(index_html) if url.startswith("/")]
    assert not rooted, f"root-absolute URLs cannot load under /ui: {rooted}"


def test_every_file_the_page_asks_for_loads_under_ui(index_html, client):
    urls = asset_urls(index_html)
    assert any(url.endswith(".js") for url in urls), "the page loads no script at all"
    missing = {}
    for url in urls:
        r = client.get(urljoin("/ui/", url))
        if r.status_code != 200:
            missing[url] = r.status_code
    assert not missing, f"the page asks for files the daemon does not serve: {missing}"
