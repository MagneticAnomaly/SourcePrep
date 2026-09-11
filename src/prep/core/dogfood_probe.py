"""Fixed probe set for one project, run through the daemon HTTP API.

Passive telemetry (``mcp_tool_call`` rows) only covers projects an agent is
working in.  The probe asks every registered project the same questions,
so a regression in an idle project surfaces before someone trips over it:

  context    ambient ``prep`` — the index is built and returns modules
  hub_files  the trace graph knows its hub files
  locate     symbol search finds the top hub file's own module name
  impact     the top hub file has at least one dependent (it is a hub)
  search     semantic search answers a question about that hub

Scores are recorded as ``dogfood_probe`` audit rows so the roll-up report
shows the latest scorecard per project next to the passive signal.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Any, Protocol
from urllib.parse import quote

if TYPE_CHECKING:
    from prep.core.audit_log import AuditLog

PROBE_NAMES = ("context", "atlas", "hub_files", "locate", "impact", "search")
UNBUILT_MARKER = "setup in progress"  # in ambient context text
UNBUILT_CODE = "INDEX_NOT_BUILT"  # daemon error code (HTTP 409)
MAX_CHARS = 4000


class DaemonError(Exception):
    """The daemon answered with success=false, an HTTP error, or not at all."""


class DaemonClient(Protocol):
    def get(self, path: str) -> Any: ...

    def post(self, path: str, payload: dict[str, Any]) -> Any: ...


def unwrap(envelope: Any) -> Any:
    """Return ``data`` from the daemon's ``{success, data, error}`` envelope."""
    if not isinstance(envelope, dict) or "success" not in envelope:
        return envelope
    if not envelope.get("success"):
        raise DaemonError(str(envelope.get("error") or "daemon returned success=false"))
    return envelope.get("data")


class HttpDaemonClient:
    """Synchronous httpx client that raises DaemonError for any failure."""

    def __init__(self, base_url: str = "http://127.0.0.1:8400", timeout: float = 30.0) -> None:
        import httpx

        self._client = httpx.Client(base_url=base_url, timeout=timeout)

    def get(self, path: str) -> Any:
        return self._send(lambda: self._client.get(path))

    def post(self, path: str, payload: dict[str, Any]) -> Any:
        return self._send(lambda: self._client.post(path, json=payload))

    def _send(self, request: Callable[[], Any]) -> Any:
        import httpx

        try:
            resp = request()
        except httpx.HTTPError as e:
            raise DaemonError(f"{type(e).__name__}: {e}") from e
        if resp.status_code >= 400:
            raise DaemonError(f"HTTP {resp.status_code}: {resp.text[:200]}")
        return unwrap(resp.json())

    def close(self) -> None:
        self._client.close()


@dataclass
class ProbeResult:
    name: str
    status: str  # pass | fail | skip
    ms: float = 0.0
    note: str = ""


@dataclass
class ProjectScore:
    project_id: str
    project_name: str
    results: list[ProbeResult] = field(default_factory=list)

    def _count(self, status: str) -> int:
        return sum(1 for r in self.results if r.status == status)

    @property
    def passed(self) -> int:
        return self._count("pass")

    @property
    def failed(self) -> int:
        return self._count("fail")

    @property
    def skipped(self) -> int:
        return self._count("skip")

    @property
    def failed_probes(self) -> list[str]:
        return [r.name for r in self.results if r.status == "fail"]


def list_projects(client: DaemonClient) -> list[dict[str, Any]]:
    """Registered projects; the daemon wraps them as ``{"projects": [...]}``."""
    data = client.get("/projects") or []
    items = data.get("projects", []) if isinstance(data, dict) else data
    return [p for p in items if isinstance(p, dict) and p.get("id")]


def _run(name: str, probe: Callable[[], tuple[bool, str]]) -> ProbeResult:
    """Time one probe.  A daemon error is a failed probe, not a crash."""
    started = time.monotonic()
    try:
        ok, note = probe()
        status = "pass" if ok else "fail"
    except DaemonError as e:
        status, note = "fail", str(e)[:200]
    return ProbeResult(name, status, round((time.monotonic() - started) * 1000, 1), note)


def _skip(names: Iterable[str], note: str) -> list[ProbeResult]:
    return [ProbeResult(n, "skip", note=note) for n in names]


def _trace_exists(client: DaemonClient, base: str) -> bool:
    """False only when the daemon says so; on error let hub_files decide."""
    try:
        data = client.get(f"{base}/trace/status")
    except DaemonError:
        return True
    return bool((data or {}).get("exists", True))


def _locate_probe(client: DaemonClient, base: str, hub: str) -> Callable[[], tuple[bool, str]]:
    stem = PurePosixPath(hub).stem

    def _locate() -> tuple[bool, str]:
        data = client.post(f"{base}/trace/search", {"query": stem, "limit": 5})
        nodes = (data or {}).get("nodes", [])
        return bool(nodes), f"{len(nodes)} symbols for '{stem}'"

    return _locate


def _impact_probe(client: DaemonClient, base: str, hub: str) -> Callable[[], tuple[bool, str]]:
    def _impact() -> tuple[bool, str]:
        node = quote(f"file:{hub}", safe="/:")
        data = client.get(f"{base}/trace/impact/{node}?max_hops=1&max_nodes=30")
        deps = (data or {}).get("dependents", [])
        return bool(deps), f"{len(deps)} dependents of {hub}"

    return _impact


def probe_project(client: DaemonClient, project_id: str, project_name: str) -> ProjectScore:
    base = f"/projects/{project_id}"
    score = ProjectScore(project_id, project_name)

    # ── context: also the gate; an unbuilt index skips everything ──
    unbuilt = False

    ambient: dict = {}

    def _context() -> tuple[bool, str]:
        nonlocal unbuilt, ambient
        try:
            data = client.post(
                f"{base}/context", {"query": "", "max_chars": MAX_CHARS, "include_atlas": True}
            )
        except DaemonError as e:
            if UNBUILT_CODE not in str(e):
                raise
            unbuilt = True
            return False, "index not built"
        ambient = data or {}
        text = ambient.get("context") or ""
        if UNBUILT_MARKER in text:
            unbuilt = True
            return False, "index not built"
        return bool(text.strip()), f"{len(text)} chars"

    context = _run("context", _context)
    if unbuilt:
        context.status = "skip"
        score.results = [context, *_skip(PROBE_NAMES[1:], "index not built")]
        return score
    score.results.append(context)

    # ── atlas: the context probe above ASKED for it (include_atlas=True) ──
    # It used to stop at "some text came back", which is how the atlas could
    # go missing from every ambient response for three dogfood cycles while
    # this harness reported a pass. Ask for a thing, then check the thing.
    def _atlas() -> tuple[bool, str]:
        meta = (ambient.get("atlas") or {}) if isinstance(ambient, dict) else {}
        text = (ambient.get("context") or "") if isinstance(ambient, dict) else ""
        if meta.get("included"):
            return True, f"{meta.get('chars', 0)} chars"
        if "[ATLAS" in text or "## Codebase Atlas" in text:
            return True, "present (no metadata)"
        return False, "requested include_atlas but no atlas came back"

    score.results.append(_run("atlas", _atlas))

    # ── graph probes: need a trace graph, then a hub file to target ──
    hub: str | None = None
    if not _trace_exists(client, base):
        score.results += _skip(("hub_files", "locate", "impact"), "no trace graph")
    else:

        def _hub_files() -> tuple[bool, str]:
            nonlocal hub
            data = client.get(f"{base}/trace/hub_files?k=3")
            hubs = [
                h["path"]
                for h in (data or {}).get("hub_files", [])
                if isinstance(h, dict) and h.get("path")
            ]
            hub = hubs[0] if hubs else None
            return bool(hubs), ", ".join(hubs) if hubs else "no hub files"

        score.results.append(_run("hub_files", _hub_files))
        if hub is None:
            score.results += _skip(("locate", "impact"), "no hub file")
        else:
            score.results.append(_run("locate", _locate_probe(client, base, hub)))
            score.results.append(_run("impact", _impact_probe(client, base, hub)))

    stem = PurePosixPath(hub).stem if hub else None

    def _search() -> tuple[bool, str]:
        query = f"what does {stem} do" if stem else "main entry point"
        data = client.post(f"{base}/context", {"query": query, "max_chars": MAX_CHARS})
        text = (data or {}).get("context") or ""
        return bool(text.strip()), f"{len(text)} chars for '{query}'"

    score.results.append(_run("search", _search))
    return score


def record_scores(scores: Iterable[ProjectScore], audit: AuditLog | None = None) -> None:
    """Write one ``dogfood_probe`` audit row per project score."""
    from prep.core.audit_log import get_audit_log

    log = audit or get_audit_log()
    for s in scores:
        log.record(
            "dogfood_probe",
            f"dogfood probe: {s.passed}/{len(s.results)} passed for {s.project_name}",
            severity="info",
            project_id=s.project_id,
            passed=s.passed,
            failed=s.failed,
            skipped=s.skipped,
            results=[asdict(r) for r in s.results],
        )


def render_score(score: ProjectScore) -> str:
    """One line per project, plus a line per failed probe."""
    total = len(score.results)
    timings = ", ".join(f"{r.name} {r.ms:.0f}ms" for r in score.results if r.status != "skip")
    lines = [f"{score.project_name:<26}{score.passed}/{total} pass  {timings}"]
    for r in score.results:
        if r.status == "fail":
            lines.append(f"    FAIL {r.name}: {r.note}")
    skipped = [r for r in score.results if r.status == "skip"]
    if skipped:
        lines.append(f"    skip {', '.join(r.name for r in skipped)}: {skipped[0].note}")
    return "\n".join(lines)
