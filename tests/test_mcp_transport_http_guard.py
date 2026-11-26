"""Tests for the MCP HTTP transport dependency guard.

The guard in prep.mcp.transport must reflect reality: if FastAPI and uvicorn
are importable, the HTTP transport must consider itself available. A guard that
reports "not installed" when the packages ARE installed sends debugging in
entirely the wrong direction.
"""
import pytest


def test_http_transport_available_when_fastapi_and_uvicorn_installed():
    """FastAPI/uvicorn present => the transport guard must not null them out."""
    pytest.importorskip("fastapi")
    pytest.importorskip("uvicorn")

    from prep.mcp import transport

    assert transport.FastAPI is not None, (
        "transport.FastAPI is None even though fastapi imports fine — "
        "the guard is catching an unrelated ImportError and disabling "
        "the whole HTTP transport."
    )
    assert transport.uvicorn is not None, (
        "transport.uvicorn is None even though uvicorn imports fine."
    )


def test_origin_middleware_base_is_a_real_class_not_the_object_fallback():
    """TrustedOriginMiddleware must subclass the real Origin guard, not the `object` stub."""
    pytest.importorskip("starlette")

    from prep.api.security import OriginGuardMiddleware
    from prep.mcp import transport

    assert transport.OriginGuardMiddleware is not object, (
        "OriginGuardMiddleware fell back to `object`, so the transport's "
        "Origin middleware silently loses its ASGI behaviour."
    )
    assert issubclass(transport.TrustedOriginMiddleware, OriginGuardMiddleware)
