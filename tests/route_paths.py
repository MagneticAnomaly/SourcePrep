"""List the paths an app serves, whatever the FastAPI version.

Up to FastAPI 0.135, ``include_router`` copied each route into ``app.routes``.
Later releases keep one ``_IncludedRouter`` entry per included router there, so
``app.routes`` lists only the routes added on the app itself;
``fastapi.routing.iter_route_contexts`` walks into the included routers.
"""
from __future__ import annotations

from typing import Any


def app_route_paths(app: Any) -> set[str]:
    """Every route path ``app`` serves, routes of included routers too."""
    try:
        from fastapi.routing import iter_route_contexts
    except ImportError:
        routes: Any = app.routes
    else:
        routes = iter_route_contexts(app.routes)
    return {path for route in routes if (path := getattr(route, "path", None))}
