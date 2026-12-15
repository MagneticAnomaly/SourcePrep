"""ArcheologyBuild — the three passes, the manifest, the ceiling (plan O3).

Every step is file-backed before the next one starts, so a crash or a restart
loses at most the cluster that was in flight (D6):

1. structural clusters (deterministic, no LLM)
2. manifest written with every cluster ``pending``
3. pass 1 — one frontier call per cluster, appended as it completes
4. pass 2 — deterministic Reflexion over the real edge graph
5. pass 3 — coordinator: protocols, adjudications, naming, the L0 executive
6. one bounded red-team round
7. manifest ``finished``

Cancellation is cooperative and cheap-first: the coordinator and the red-team
round are skipped entirely when the run was cancelled, because they are the
calls that cost money. Reflexion still runs — it is deterministic and free,
and it makes the partial snapshot useful.

The token ceiling is a cap on the *whole snapshot*, not on one process. Spend
recorded in the checkpoint is carried into a resumed run, so authorising N
tokens in the pre-flight modal means N tokens across every attempt.
"""
from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from prep.core.archeology import (
    BLUEPRINTS_FILE,
    DEFAULT_RESOLUTION,
    MANIFEST_FILE,
    PROTOCOLS_FILE,
    TASK_PROTOCOL,
    TASK_REDTEAM,
    TASK_SUBSYSTEM,
)
from prep.core.archeology.bundle import member_paths
from prep.core.archeology.clustering import (
    cluster_for_archeology,
    cluster_map,
    compute_trace_files_hash,
)
from prep.core.archeology.coordinator import coordinate, redteam_questions
from prep.core.archeology.estimator import tokens_for_chars
from prep.core.archeology.models import (
    ArcheologyManifest,
    Claim,
    ClaimKind,
    ClusterDossier,
    ClusterRunRecord,
    ConsentRecord,
    Unknown,
    dossier_from_dict,
    to_dict,
)
from prep.core.archeology.reflexion_verifier import index_edges, run_reflexion, verify_claim
from prep.core.archeology.subsystem_worker import SubsystemWorker

logger = logging.getLogger(__name__)

# The red-team round is skipped unless this share of the ceiling is unspent.
REDTEAM_MIN_REMAINING_RATIO = 0.10


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _describe(client: Any) -> Tuple[str, str, str]:
    """(endpoint_id, provider, model_name) for the manifest."""
    return (
        str(getattr(client, "endpoint_id", "") or ""),
        str(getattr(client, "provider", "") or ""),
        str(getattr(client, "model", "") or ""),
    )


class _CountingClient:
    """Applies the worker's token rule to the coordinator and red-team calls.

    ``generate`` returns prompt+completion combined, so the deterministic
    prompt estimate is booked as input and the remainder as output.
    """

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.tokens_in = 0
        self.tokens_out = 0

    def generate(self, prompt: str, **kw: Any) -> Tuple[str, int]:
        est = tokens_for_chars(len(prompt))
        text, total = self.inner.generate(prompt, **kw)
        self.tokens_in += est
        self.tokens_out += max(0, int(total or 0) - est)
        return text, total

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)


def assert_local_models(repo_root: Path, clients: Dict[str, Any]) -> None:
    """Refuse a run whose models cannot be proven to run on this machine.

    Archeology sends a project's *entire source* to the assigned endpoint —
    more than any of the 15 pipeline stages. Those stages are gated at their
    group entry points by ``PipelineOrchestrator._locality_gate_blocks``;
    archeology starts through ``BuildOrchestrator`` instead and never passes
    that check, so it enforces the same policy here.

    Checking the resolved clients rather than scanning the slot table is
    deliberate: it is the same check in structured and mapped mode, and it
    covers exactly the endpoints this run will call.

    A no-op for projects that have not set ``require_local_models``.
    """
    from prep.core.model_locality import enforce_model_locality
    from prep.core.team_config import load_admin_policy

    policy = load_admin_policy(Path(repo_root))
    if not policy.model.require_local_models:
        return
    for task_id, client in sorted(clients.items()):
        if client is None:
            continue
        enforce_model_locality(
            policy,
            provider=str(getattr(client, "provider", "") or ""),
            model=str(getattr(client, "model", "") or ""),
            endpoint_url=str(getattr(client, "endpoint_url", "") or ""),
            context=task_id,
        )


def _arm_locality_gate(repo_root: Path, clients: Dict[str, Any]) -> None:
    """Turn on ``LLMClient``'s own per-call refusal for this run's clients.

    The entry check above is what stops a restricted project before anything
    is sent, but it is a snapshot: the LLM configuration can change under a
    long run (``swap_model`` exists precisely to do that). Arming each client
    makes the last line of defence the wire itself, where
    ``LLMClient.generate`` refuses before sanitization or transport.
    """
    from prep.core.team_config import load_admin_policy

    try:
        if not load_admin_policy(Path(repo_root)).model.require_local_models:
            return
    except Exception:
        return
    for client in clients.values():
        if client is None:
            continue
        try:
            client.require_local_models = True
        except AttributeError:  # pragma: no cover — defensive
            logger.debug("could not arm the locality gate on %r", type(client).__name__)


class ArcheologyBuild:
    """One archeology snapshot over one project index."""

    def __init__(
        self,
        *,
        idx_dir: Path,
        repo_root: Path,
        worker_client_factory: Callable[[], Any],
        coordinator_client_factory: Callable[[], Any],
        token_ceiling: int,
        resolution: float = DEFAULT_RESOLUTION,
        consent: Optional[ConsentRecord] = None,
        cancel: Optional[threading.Event] = None,
        on_progress: Optional[Callable[[str, int, int], None]] = None,
        redteam_client_factory: Optional[Callable[[], Any]] = None,
        max_cluster_abs: Optional[int] = None,
        project_id: Optional[str] = None,
    ) -> None:
        self.idx_dir = Path(idx_dir)
        self.repo_root = Path(repo_root)
        self.worker_client_factory = worker_client_factory
        self.coordinator_client_factory = coordinator_client_factory
        self.redteam_client_factory = redteam_client_factory or coordinator_client_factory
        self.token_ceiling = token_ceiling
        self.resolution = resolution
        self.consent = consent
        self.cancel = cancel or threading.Event()
        self.on_progress = on_progress or (lambda *_: None)
        self.max_cluster_abs = max_cluster_abs
        self.project_id = project_id
        self._step = 0
        self._total = 1
        self._redteam_in = 0
        self._redteam_out = 0

    # ── progress ─────────────────────────────────────────────────────

    def _progress(self, message: str, advance: bool = True) -> None:
        if advance:
            self._step = min(self._step + 1, self._total)
        self.on_progress(message, self._step, self._total)

    # ── file IO ──────────────────────────────────────────────────────

    def _write_blueprints(self, dossiers: Dict[str, ClusterDossier]) -> None:
        """Rewrite the blueprint file, one line per cluster, atomically."""
        tmp = self.idx_dir / (BLUEPRINTS_FILE + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            for cid in sorted(dossiers):
                f.write(json.dumps(to_dict(dossiers[cid]), ensure_ascii=False) + "\n")
        tmp.replace(self.idx_dir / BLUEPRINTS_FILE)

    def _read_blueprints(self) -> Dict[str, ClusterDossier]:
        path = self.idx_dir / BLUEPRINTS_FILE
        if not path.is_file():
            return {}
        out: Dict[str, ClusterDossier] = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = dossier_from_dict(json.loads(line))
                out[d.cluster_id] = d
        return out

    def _write_manifest(self, manifest: ArcheologyManifest) -> None:
        tmp = self.idx_dir / (MANIFEST_FILE + ".tmp")
        tmp.write_text(json.dumps(to_dict(manifest), indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.idx_dir / MANIFEST_FILE)

    def _write_protocols(self, protocols: List[Any]) -> None:
        tmp = self.idx_dir / (PROTOCOLS_FILE + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            for p in protocols:
                f.write(json.dumps(to_dict(p), ensure_ascii=False) + "\n")
        tmp.replace(self.idx_dir / PROTOCOLS_FILE)

    # ── run ──────────────────────────────────────────────────────────

    def run(self) -> ArcheologyManifest:
        import contextlib
        try:
            from prep.services.token_telemetry import set_telemetry_context
            telemetry_ctx = set_telemetry_context(self.project_id or self.idx_dir.name, "archeology")
        except Exception:
            telemetry_ctx = contextlib.nullcontext()
        with telemetry_ctx:
            return self._run_with_telemetry()

    def _run_with_telemetry(self) -> ArcheologyManifest:
        from prep.core.trace.loaders import load_all_build_edges

        clusters = cluster_map(cluster_for_archeology(
            self.idx_dir, resolution=self.resolution, max_cluster_abs=self.max_cluster_abs,
        ))
        paths = {cid: member_paths(c.member_node_ids) for cid, c in clusters.items()}
        names = {cid: c.primary_tag for cid, c in clusters.items()}
        edges = load_all_build_edges(self.idx_dir)

        # clusters + reflexion + coordinator + red-team
        self._total = len(paths) + 3
        self._step = 0

        # Resolve both clients up front: an unconfigured coordinator must
        # refuse the run before the workers spend anything (D1).
        worker_client = self.worker_client_factory()
        if worker_client is None:
            raise RuntimeError(f"no client for {TASK_SUBSYSTEM} (unconfigured or blocked by policy)")
        coordinator_client = _CountingClient(self.coordinator_client_factory())
        if coordinator_client.inner is None:
            raise RuntimeError(f"no client for {TASK_PROTOCOL} (unconfigured or blocked by policy)")

        # Before the manifest is written and before the first call: a project
        # that requires local inference must not have its source leave the
        # machine, and must not be left with a half-written snapshot either.
        run_clients = {
            TASK_SUBSYSTEM: worker_client,
            TASK_PROTOCOL: coordinator_client.inner,
            TASK_REDTEAM: self.redteam_client_factory(),
        }
        assert_local_models(self.repo_root, run_clients)
        _arm_locality_gate(self.repo_root, run_clients)

        w_ep, w_prov, w_model = _describe(worker_client)
        c_ep, c_prov, c_model = _describe(coordinator_client.inner)
        manifest = ArcheologyManifest(
            started=_now(),
            trace_files_hash=compute_trace_files_hash(self.idx_dir) or "",
            endpoint_id=w_ep, provider=w_prov, model_name=w_model,
            coordinator_endpoint_id=c_ep, coordinator_provider=c_prov,
            coordinator_model_name=c_model,
            resolution=self.resolution, token_ceiling=self.token_ceiling,
            consent=self.consent,
            clusters={cid: ClusterRunRecord(input_hash="", state="pending") for cid in paths},
        )
        self._write_manifest(manifest)

        # ── pass 1 ───────────────────────────────────────────────────
        worker = SubsystemWorker(
            self.idx_dir, self.repo_root, lambda: worker_client,
            self.token_ceiling, self.cancel,
            on_progress=lambda cid, state, ti, to: self._on_cluster(manifest, names, cid, state),
        )
        carried = worker.load_checkpoint()
        worker.tokens_in = sum(d.tokens_in for d in carried.values())
        worker.tokens_out = sum(d.tokens_out for d in carried.values())

        try:
            done = worker.run(paths, edges, names)
        finally:
            manifest.tokens_in_total = worker.tokens_in
            manifest.tokens_out_total = worker.tokens_out
            self._write_manifest(manifest)

        done = {cid: d for cid, d in done.items() if cid in paths}
        for cid, d in done.items():
            manifest.clusters[cid] = ClusterRunRecord(d.input_hash, d.state, d.tokens_in, d.tokens_out)
        cancelled = self.cancel.is_set()
        if cancelled:
            for cid, rec in manifest.clusters.items():
                if rec.state == "pending":
                    rec.state = "cancelled"
        self._step = len(done)
        self._write_blueprints(done)

        # ── pass 2: deterministic ────────────────────────────────────
        audit = run_reflexion(self.idx_dir)
        self._progress(f"Reflexion: {audit.convergences} verified, {audit.divergences} divergent")

        if cancelled:
            logger.info("[Archeology] cancelled — skipping the coordinator and red-team rounds")
            self._step = self._total
            manifest.finished = _now()
            self._write_manifest(manifest)
            self._progress("Cancelled", advance=False)
            return manifest

        # ── pass 3: coordinator ──────────────────────────────────────
        dossiers = self._read_blueprints()
        boundary = self._boundary_edges(paths, edges)
        payload = coordinate(dossiers, boundary, lambda: coordinator_client)
        manifest.executive = str(payload.get("executive") or "")[:4000]
        self._write_protocols(self._verify_protocols(payload, dossiers, edges))
        # Book the coordinator's spend before the red-team round: it decides
        # on the remaining budget, and a crash here must not lose the figure.
        manifest.tokens_in_total = worker.tokens_in + coordinator_client.tokens_in
        manifest.tokens_out_total = worker.tokens_out + coordinator_client.tokens_out
        self._write_manifest(manifest)
        self._progress("Coordinator: protocols and adjudications applied")

        # ── red-team ─────────────────────────────────────────────────
        self._redteam(manifest, dossiers)

        self._write_blueprints(dossiers)
        manifest.tokens_in_total = worker.tokens_in + coordinator_client.tokens_in + self._redteam_in
        manifest.tokens_out_total = worker.tokens_out + coordinator_client.tokens_out + self._redteam_out
        manifest.finished = _now()
        self._write_manifest(manifest)
        self._step = self._total
        self._progress("Archeology snapshot complete", advance=False)
        return manifest

    # ── steps ────────────────────────────────────────────────────────

    def _on_cluster(
        self, manifest: ArcheologyManifest, names: Dict[str, str], cid: str, state: str,
    ) -> None:
        rec = manifest.clusters.get(cid)
        if rec is not None:
            rec.state = state
        if state != "running":
            self._progress(f"{names.get(cid, cid)} ({cid}): {state}")
        else:
            self.on_progress(f"{names.get(cid, cid)} ({cid}): running", self._step, self._total)
        self._write_manifest(manifest)

    @staticmethod
    def _boundary_edges(paths: Dict[str, List[str]], edges: List[dict]) -> List[dict]:
        """Edges whose endpoints sit in two different clusters."""
        from prep.core.archeology.reflexion_verifier import node_file

        owner = {p: cid for cid, members in paths.items() for p in members}
        out = []
        for e in edges:
            s, t = owner.get(node_file(str(e.get("source", "")))), owner.get(node_file(str(e.get("target", ""))))
            if s and t and s != t:
                out.append(e)
        return out

    @staticmethod
    def _verify_protocols(
        payload: Dict[str, Any], dossiers: Dict[str, ClusterDossier], edges: List[dict],
    ) -> List[Any]:
        parser = index_edges(edges, inferred=False)
        inferred = index_edges(edges, inferred=True)
        members = {cid: list(d.member_files) for cid, d in dossiers.items()}
        protocols = payload.get("protocol_objects") or []
        for p in protocols:
            probe = Claim(
                claim_id=p.protocol_id, cluster_id=p.ingress_cluster,
                kind=ClaimKind.PROTOCOL.value, statement=p.name,
                source=p.ingress_cluster, target=p.egress_cluster,
            )
            p.verdict = verify_claim(probe, parser, inferred, members).verdict
        return protocols

    def _redteam(
        self, manifest: ArcheologyManifest, dossiers: Dict[str, ClusterDossier],
    ) -> None:
        """One bounded round. Questions become unknowns on the owning dossier.

        The questions are recorded rather than answered: answering them would
        need a per-question source bundle, and routing that through
        ``SubsystemWorker`` would write bogus ``q-N`` cluster lines into the
        blueprint store that then flow into Reflexion, L0 and the panel.
        """
        spent = manifest.tokens_in_total + manifest.tokens_out_total
        remaining = self.token_ceiling - spent
        if remaining < self.token_ceiling * REDTEAM_MIN_REMAINING_RATIO:
            logger.info("[Archeology] skipping the red-team round: %d of %d tokens left",
                        max(0, remaining), self.token_ceiling)
            self._progress("Red-team round skipped (budget)")
            return

        inner = self.redteam_client_factory()
        if inner is None:
            logger.info("[Archeology] no client for the red-team round — skipping")
            self._progress("Red-team round skipped (no model assigned)")
            return
        client = _CountingClient(inner)
        questions = redteam_questions(dossiers, lambda: client)
        self._redteam_in, self._redteam_out = client.tokens_in, client.tokens_out
        for q in questions:
            d = dossiers.get(str(q.get("cluster_id") or ""))
            if d is None or not q.get("question"):
                continue
            files = ", ".join(str(x) for x in (q.get("files_needed") or [])) or "unspecified"
            d.unknowns.append(Unknown(
                question=str(q["question"]),
                why_unanswerable=f"raised by the red-team round; would need: {files}",
            ))
        self._progress(f"Red-team round: {len(questions)} open question(s)")


# ── BuildOrchestrator adapter ────────────────────────────────────────

class _TokenAsEvent:
    """Presents a ``CancellationToken`` with the ``Event`` API the passes use."""

    def __init__(self, token: Any) -> None:
        self._token = token

    def is_set(self) -> bool:
        return bool(self._token is not None and getattr(self._token, "is_cancelled", False))


def make_archeology_worker(
    *,
    idx_dir: Path,
    repo_root: Path,
    worker_client_factory: Callable[[], Any],
    coordinator_client_factory: Callable[[], Any],
    token_ceiling: int,
    resolution: float = DEFAULT_RESOLUTION,
    consent: Optional[ConsentRecord] = None,
    redteam_client_factory: Optional[Callable[[], Any]] = None,
    max_cluster_abs: Optional[int] = None,
    project_id: Optional[str] = None,
) -> Callable[[Any, Callable[[str, int, int], None]], Dict[str, Any]]:
    """Build a ``WorkerFn`` for ``BuildOrchestrator.start(...)``.

    The orchestrator hands the worker ``(slot, progress_cb)`` and signals
    cancellation through ``slot.cancel_token`` (``CancellationToken``), not a
    ``threading.Event`` — ``_TokenAsEvent`` bridges the two.
    """

    def worker(slot: Any, progress_cb: Callable[[str, int, int], None]) -> Dict[str, Any]:
        build = ArcheologyBuild(
            idx_dir=idx_dir, repo_root=repo_root,
            worker_client_factory=worker_client_factory,
            coordinator_client_factory=coordinator_client_factory,
            redteam_client_factory=redteam_client_factory,
            token_ceiling=token_ceiling, resolution=resolution, consent=consent,
            cancel=_TokenAsEvent(getattr(slot, "cancel_token", None)),
            on_progress=progress_cb, max_cluster_abs=max_cluster_abs,
            project_id=project_id,
        )
        manifest = build.run()
        return {
            "clusters": len(manifest.clusters),
            "tokens_in": manifest.tokens_in_total,
            "tokens_out": manifest.tokens_out_total,
            "finished": manifest.finished,
        }

    return worker
