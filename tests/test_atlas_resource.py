"""The prep://<project>/atlas MCP resource must serve the atlas.

It used to fetch the atlas by POSTing to /context with an empty query and
include_atlas=True — the ambient path, where the flag was unreachable —
then gate on an `included` flag that therefore never arrived. The resource
reported "(Atlas not yet generated)" for projects carrying a 14,000-char
atlas on disk.

Routing it through the ambient path is also wasteful even once that path
works: it makes the daemon assemble hub files and modules only to slice
them off, inside a 2-4k budget the atlas then has to fight for. GET
/projects/<id>/atlas returns the atlas directly.
"""
from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from prep.mcp_server import MCPServer

ATLAS = "IDENTITY: A test project.\nSTACK: Python."


@pytest.fixture
def server():
    return MCPServer(daemon_url="http://127.0.0.1:8400", project_id="proj_test")


@pytest.mark.asyncio
async def test_resource_serves_the_atlas(server):
    with patch.object(server, "_api_get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = {"exists": True, "content": ATLAS}
        out = await server._resource_atlas("proj_test")

    assert "IDENTITY: A test project." in out
    assert mock_get.call_args[0][0].endswith("/atlas"), "resource must use the atlas endpoint"


@pytest.mark.asyncio
async def test_resource_does_not_route_through_the_context_endpoint(server):
    """The circular dependency that broke it: /atlas must not need /context."""
    with patch.object(server, "_api_get", new_callable=AsyncMock) as mock_get, \
         patch.object(server, "_api_post", new_callable=AsyncMock) as mock_post:
        mock_get.return_value = {"exists": True, "content": ATLAS}
        await server._resource_atlas("proj_test")

    assert mock_post.call_count == 0, "resource still POSTs to /context"


@pytest.mark.asyncio
async def test_resource_reports_absence_only_when_truly_absent(server):
    with patch.object(server, "_api_get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = {"exists": False, "content": ""}
        out = await server._resource_atlas("proj_test")

    assert "not yet generated" in out.lower()


@pytest.mark.asyncio
async def test_resource_truncates_to_the_budget(server):
    big = "IDENTITY: x\n" + ("y" * 50_000)
    with patch.object(server, "_api_get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = {"exists": True, "content": big}
        out = await server._resource_atlas("proj_test")

    assert len(out) <= 4000, f"resource returned {len(out)} chars, over the 4k ceiling"
