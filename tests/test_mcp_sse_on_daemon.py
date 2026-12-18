"""The daemon must serve MCP itself.

A separate `prep mcp --transport http` process on its own port means a second
thing to install, run and keep in sync. Mounting the MCP SSE transport on the
daemon gives one process, one port, and a URL any MCP client can point at —
including sandboxed hosts that cannot exec a local binary at all.
"""


from tests.route_paths import app_route_paths


def _daemon_paths():
    from prep.server import app
    return app_route_paths(app)


def test_daemon_exposes_mcp_sse_endpoint():
    """The SSE stream endpoint must live on the daemon app."""
    assert "/mcp/sse" in _daemon_paths(), (
        "daemon does not serve /mcp/sse — MCP over HTTP still requires a "
        "second process on a second port."
    )


def test_daemon_exposes_mcp_message_endpoint():
    """The client->server POST channel must live on the daemon app."""
    assert "/mcp/message" in _daemon_paths(), (
        "daemon does not serve /mcp/message — the SSE session has no way to "
        "receive client requests."
    )
