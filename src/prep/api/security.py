"""Host and Origin checks for the loopback daemon and the standalone MCP transport.

Binding to 127.0.0.1 keeps other machines out, not the user's browser, which
runs code from any website and can reach loopback. Two attacks follow from
that (Phase 154, C3):

* DNS rebinding. A page on ``rebind.attacker.example:8400`` re-resolves its
  own name to 127.0.0.1. The browser then treats the daemon as same-origin
  and lets the page read every response. The request still names the
  attacker in its ``Host`` header, so the daemon refuses any Host that is not
  a loopback name (``LoopbackHostMiddleware``).
* Cross-site requests. A page on any origin can send a body-less POST without
  a CORS preflight, and CORS never stops a request from running, it only
  hides the response. The browser marks such requests with ``Origin``, so a
  write whose Origin is not one of ours is refused (``OriginGuardMiddleware``).

Non-browser clients (httpx, requests, Node's fetch in the VS Code extension,
mcp-remote) send no ``Origin``, so a missing Origin passes; the Host check
still applies to them.

Both allowlists can be widened from the environment, read on every request
so a test can set them without rebuilding the app:

* ``PREP_ALLOWED_HOSTS``: comma-separated host names for a deliberate
  non-loopback bind.
* ``PREP_DEV_ORIGINS``: comma-separated origins of development pages that
  call the daemon, such as the dashboard's Vite dev server.

Starlette's ``TrustedHostMiddleware`` is not used: it splits the header on
the first ``:`` and so misreads ``[::1]:8400``.
"""
from __future__ import annotations

import ipaddress
import logging
import os
from collections.abc import Set as AbstractSet
from functools import lru_cache
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

logger = logging.getLogger(__name__)

ALLOWED_HOSTS_ENV = "PREP_ALLOWED_HOSTS"
DEV_ORIGINS_ENV = "PREP_DEV_ORIGINS"

LOOPBACK_HOSTS: frozenset[str] = frozenset({"127.0.0.1", "localhost", "::1"})

# Webview origins of the Tauri desktop app: macOS and Linux load the UI from
# tauri://localhost, Windows from https://tauri.localhost. The http spelling
# is left out on purpose: the app is Tauri v1 without dangerousUseHttpScheme,
# and *.localhost resolves to loopback, so http://tauri.localhost is any local
# web server on port 80. Add it only together with a per-install token if
# the app ever moves to the http scheme.
APP_ORIGINS: frozenset[str] = frozenset({"tauri://localhost", "https://tauri.localhost"})

# The methods a cross-site page can use for side effects. GET and HEAD stay
# open: without rebinding, which the Host check stops, a cross-site page
# cannot read their responses.
WRITE_METHODS: frozenset[str] = frozenset({"POST", "PUT", "PATCH", "DELETE"})

# WebSocket close code for a policy violation. Sent before the handshake is
# accepted, ASGI servers answer it with HTTP 403.
_WS_POLICY_VIOLATION = 1008

_MAX_LOGGED_HEADER = 100


# ── Host parsing ────────────────────────────────────────────────


def _parse_port(text: str) -> bool:
    return text.isascii() and text.isdigit() and len(text) <= 5 and int(text) <= 65535


def _host_name(authority: str) -> str | None:
    """Return the lowercased name in ``name[:port]`` or ``[v6][:port]``, or None.

    None means the value is malformed and must not match anything: an empty
    value, whitespace, an empty or non-numeric port, a bare IPv6 address
    without brackets, or a trailing dot. ``localhost.`` resolves like
    ``localhost`` but is refused, so the allowlist has one spelling per name.
    """
    if not authority or any(ch.isspace() for ch in authority):
        return None
    value = authority.lower()
    if value.startswith("["):
        end = value.find("]")
        if end == -1:
            return None
        name, rest = value[1:end], value[end + 1:]
        try:
            ipaddress.IPv6Address(name)
        except ValueError:
            return None
    else:
        name, sep, port = value.partition(":")
        if ":" in port:
            return None
        rest = sep + port
    if rest and not (rest.startswith(":") and _parse_port(rest[1:])):
        return None
    if not name or name.endswith("."):
        return None
    return name


def host_is_allowed(host_header: str | None, allowed: AbstractSet[str]) -> bool:
    """True when ``host_header`` names a host in ``allowed``.

    A missing header is refused: every HTTP/1.1 client sends one, and a
    request without it cannot be told apart from a rebound one.
    """
    if host_header is None:
        return False
    name = _host_name(host_header)
    return name is not None and name in allowed


@lru_cache(maxsize=8)
def _parse_allowed_hosts(raw: str) -> frozenset[str]:
    names: set[str] = set()
    for entry in raw.split(","):
        entry = entry.strip()
        if not entry:
            continue
        # A bare IPv6 address is the natural way to write one in a list,
        # even though a Host header needs the brackets.
        if entry.count(":") > 1 and not entry.startswith("["):
            entry = f"[{entry}]"
        name = _host_name(entry)
        if name is None:
            logger.warning("Ignoring malformed %s entry %r", ALLOWED_HOSTS_ENV, entry)
            continue
        names.add(name)
    return frozenset(names)


def allowed_hosts() -> frozenset[str]:
    """Loopback names plus the hosts listed in ``PREP_ALLOWED_HOSTS``."""
    return LOOPBACK_HOSTS | _parse_allowed_hosts(os.environ.get(ALLOWED_HOSTS_ENV, ""))


def bind_host_warning(bind_host: str) -> str | None:
    """Explain why clients of a non-loopback bind will be refused, or None.

    A client that connects through the bind address sends that address as
    its Host, and the Host check refuses it unless it is a loopback name or
    listed in ``PREP_ALLOWED_HOSTS``. The VS Code extension, for one, uses a
    single setting as both the bind address and the address it connects to.
    Without a startup warning the only hint is the body of each 403.
    """
    value = bind_host.strip()
    # uvicorn takes IPv6 addresses without brackets; a Host header needs them.
    if value.count(":") > 1 and not value.startswith("["):
        value = f"[{value}]"
    if host_is_allowed(value, allowed_hosts()):
        return None
    return (
        f"--host {bind_host} is not a loopback address. The daemon refuses requests whose "
        f"Host header is not 127.0.0.1, localhost, ::1 or a name in {ALLOWED_HOSTS_ENV} "
        f"(403 HOST_NOT_ALLOWED), so clients that connect through {bind_host} or another "
        f"address of this machine are refused. List the names and addresses they use in "
        f"{ALLOWED_HOSTS_ENV}, comma-separated."
    )


# ── Origin policy ───────────────────────────────────────────────


@lru_cache(maxsize=8)
def _parse_dev_origins(raw: str) -> frozenset[str]:
    origins: set[str] = set()
    for entry in raw.split(","):
        entry = entry.strip().lower().rstrip("/")
        if not entry:
            continue
        if entry == "null":
            # The opaque origin of sandboxed frames and file:// pages is
            # shared by every such page, so it can never identify ours.
            logger.warning(
                "Ignoring 'null' in %s: the opaque origin is never allowed", DEV_ORIGINS_ENV
            )
            continue
        parts = urlsplit(entry)
        if not parts.scheme or not parts.netloc or parts.path or parts.query or parts.fragment:
            logger.warning("Ignoring malformed %s entry %r", DEV_ORIGINS_ENV, entry)
            continue
        origins.add(entry)
    return frozenset(origins)


def dev_origins() -> frozenset[str]:
    """Origins listed in ``PREP_DEV_ORIGINS``, lowercased, without a trailing slash."""
    return _parse_dev_origins(os.environ.get(DEV_ORIGINS_ENV, ""))


def cors_origin_allowed(origin: str) -> bool:
    """True when a cross-origin page at ``origin`` may read daemon responses.

    Same-origin pages, such as the built dashboard under ``/ui``, need no
    CORS, so only the desktop app's webview and listed dev origins qualify.
    """
    value = origin.strip().lower()
    return value in APP_ORIGINS or value in dev_origins()


def _is_same_origin(origin: str, scheme: str, host: str | None) -> bool:
    # Checking the Host here, and not only in LoopbackHostMiddleware, keeps a
    # rebound page from passing as same-origin whatever order the middlewares
    # run in or wherever a route reuses this policy.
    if host is None or not host_is_allowed(host, allowed_hosts()):
        return False
    http_scheme = {"ws": "http", "wss": "https"}.get(scheme, scheme)
    return origin == f"{http_scheme}://{host.lower()}"


def origin_allowed(origin: str | None, *, scheme: str, host: str | None) -> bool:
    """True when a request carrying ``origin`` may proceed.

    Allowed: no Origin at all (non-browser clients), the request's own
    ``scheme://Host`` when Host is an allowed name, the desktop app's webview
    origins and the origins in ``PREP_DEV_ORIGINS``. The literal ``null`` is
    never allowed. Comparison is on the full origin, so another port on
    localhost, or ``http://localhost.evil.com``, does not pass.
    """
    if origin is None:
        return True
    value = origin.strip().lower()
    if not value or value == "null":
        return False
    if value in APP_ORIGINS or value in dev_origins():
        return True
    return _is_same_origin(value, scheme, host)


# ── Middlewares ─────────────────────────────────────────────────


def _refusal(code: str, message: str, hint: str) -> JSONResponse:
    return JSONResponse(
        status_code=403,
        content={
            "success": False,
            "data": None,
            "error": {"code": code, "message": message, "hint": hint},
        },
    )


def _for_log(value: str | None) -> str:
    return repr((value or "")[:_MAX_LOGGED_HEADER])


class LoopbackHostMiddleware:
    """Refuse HTTP requests and WebSocket handshakes whose Host is not allowed.

    Add it last so it is the outermost middleware and a rebound request is
    refused before anything else sees it. Lifespan events pass through.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        host = Headers(scope=scope).get("host")
        if host_is_allowed(host, allowed_hosts()):
            await self.app(scope, receive, send)
            return
        logger.warning(
            "Refused %s request with Host %s; allowed: loopback names and %s",
            scope["type"],
            _for_log(host),
            ALLOWED_HOSTS_ENV,
        )
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": _WS_POLICY_VIOLATION, "reason": ""})
            return
        response = _refusal(
            "HOST_NOT_ALLOWED",
            "The Host header does not name this machine's loopback interface.",
            "Address the daemon as 127.0.0.1 or localhost, "
            f"or list the host in {ALLOWED_HOSTS_ENV}.",
        )
        await response(scope, receive, send)


class OriginGuardMiddleware:
    """Refuse requests whose Origin header is present and not allowed.

    ``methods`` limits the check to those HTTP methods; ``None`` checks every
    method. The daemon checks writes only, since the Host check already stops
    a cross-site page from reading GET responses. The standalone MCP
    transport checks every method because its GET opens an MCP session.

    WebSocket handshakes are checked whatever ``methods`` says. CORS does not
    gate them, and a cross-site page opening ``ws://127.0.0.1:8400`` sends an
    allowed Host, so the Origin is the only thing that marks it as foreign.
    """

    def __init__(self, app: ASGIApp, methods: AbstractSet[str] | None = WRITE_METHODS) -> None:
        self.app = app
        self.methods = None if methods is None else frozenset(m.upper() for m in methods)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        kind = scope["type"]
        if kind == "http":
            if self.methods is not None and scope["method"] not in self.methods:
                await self.app(scope, receive, send)
                return
        elif kind != "websocket":
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        origin = headers.get("origin")
        if origin_allowed(origin, scheme=scope.get("scheme", "http"), host=headers.get("host")):
            await self.app(scope, receive, send)
            return
        logger.warning(
            "Refused %s %s with Origin %s; allowed: same origin, the desktop app and %s",
            scope.get("method", "WEBSOCKET"),
            scope.get("path", ""),
            _for_log(origin),
            DEV_ORIGINS_ENV,
        )
        if kind == "websocket":
            await send({"type": "websocket.close", "code": _WS_POLICY_VIOLATION, "reason": ""})
            return
        response = _refusal(
            "ORIGIN_NOT_ALLOWED",
            "Requests from this web origin are not allowed.",
            f"To call the daemon from a development page, list its origin in {DEV_ORIGINS_ENV}.",
        )
        await response(scope, receive, send)


class LoopbackCORSMiddleware(CORSMiddleware):
    """CORS that admits only the desktop app's webview and ``PREP_DEV_ORIGINS``.

    Origins are checked per request through ``cors_origin_allowed``, so this
    and ``OriginGuardMiddleware`` share one definition of a dev origin. Pages
    on other localhost ports get no ``Access-Control-Allow-Origin`` and so
    cannot read responses: any local web server (a dev server, a docs
    preview, a notebook) could otherwise serve a page that reads saved keys.
    """

    def is_allowed_origin(self, origin: str) -> bool:
        return cors_origin_allowed(origin)
