"""`prep serve` cannot run without the Rust engine, and says how to get it.

The engine (`prep-engine`) is a separate, platform-specific wheel. Without
it the daemon used to die on a bare ``ModuleNotFoundError`` from deep inside
an import chain.
"""
from __future__ import annotations

from typer.testing import CliRunner

import prep.api.shutdown as shutdown
import prep.cli as cli
from prep.cli import app


def test_serve_explains_how_to_install_a_missing_engine(monkeypatch):
    started = []
    monkeypatch.setattr(shutdown, "run_daemon", lambda *a, **k: started.append(a))
    monkeypatch.setattr(cli, "_engine_installed", lambda: False)

    result = CliRunner().invoke(app, ["serve"])

    assert not started, "the server started without its engine"
    assert result.exit_code == 1
    assert 'pip install "prep[engine]"' in result.output


def test_serve_starts_when_the_engine_is_present(monkeypatch):
    started = []
    monkeypatch.setattr(shutdown, "run_daemon", lambda *a, **k: started.append(a))
    monkeypatch.setattr(cli, "_engine_installed", lambda: True)

    result = CliRunner().invoke(app, ["serve"])

    assert result.exit_code == 0, result.output
    assert len(started) == 1
