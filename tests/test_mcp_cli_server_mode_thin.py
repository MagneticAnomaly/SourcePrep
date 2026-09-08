"""Server mode must not drag in the direct-mode engine.

`prep mcp --mode server` is a thin proxy to the daemon. It should be
installable and runnable without the in-process engine stack (onnxruntime,
numpy, tokenizers). Importing prep.mcp_direct pulls prep.core and therefore
all of it, which makes a lightweight bridge install impossible.
"""
import sys


def test_server_mode_does_not_import_direct_mode_engine(monkeypatch):
    """Server mode must leave prep.mcp_direct unimported."""
    import prep.mcp_server as mcp_server

    called = {}

    def fake_main(**kwargs):
        called["ok"] = True

    monkeypatch.setattr(mcp_server, "main", fake_main)
    monkeypatch.delitem(sys.modules, "prep.mcp_direct", raising=False)

    from typer.testing import CliRunner
    from prep.cli import app

    result = CliRunner().invoke(app, ["mcp", "--mode", "server"])

    assert called.get("ok"), f"server mode never dispatched (exit={result.exit_code})"
    assert "prep.mcp_direct" not in sys.modules, (
        "server mode imported prep.mcp_direct, which pulls prep.core and the "
        "entire ML engine — a thin bridge install cannot work while this holds."
    )
