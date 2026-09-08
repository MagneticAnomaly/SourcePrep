"""ArcheologyBuild: three passes, four files, one manifest (plan O3)."""
import json
import threading

import pytest

from prep.core.archeology import (
    BLUEPRINTS_FILE,
    MANIFEST_FILE,
    PROTOCOLS_FILE,
    REFLEXION_FILE,
)
from prep.core.archeology.build import ArcheologyBuild
from prep.core.archeology.models import ConsentRecord
from prep.core.archeology.prompts import REQUIRED_COORDINATOR_KEYS, REQUIRED_WORKER_KEYS

FILES = ["net/a.py", "net/b.py", "net/c.py", "store/x.py", "store/y.py", "store/z.py"]
EDGES = [
    {"source": "file:net/a.py", "target": "file:net/b.py", "kind": "imports"},
    {"source": "file:net/b.py", "target": "file:net/c.py", "kind": "imports"},
    {"source": "file:net/c.py", "target": "file:net/a.py", "kind": "calls"},
    {"source": "file:store/x.py", "target": "file:store/y.py", "kind": "imports"},
    {"source": "file:store/y.py", "target": "file:store/z.py", "kind": "imports"},
    {"source": "file:store/z.py", "target": "file:store/x.py", "kind": "calls"},
    {"source": "file:net/a.py", "target": "file:store/x.py", "kind": "imports"},
]
NET, STORE = "cluster:net:0", "cluster:store:1"


class FakeClient:
    """Records every call; returns a canned response."""

    def __init__(self, text, provider="testprov", model="test-model", endpoint_id="ep-1"):
        self.text = text
        self.provider, self.model, self.endpoint_id = provider, model, endpoint_id
        self.calls, self.prompts = 0, []

    def generate(self, prompt, **kw):
        self.calls += 1
        self.prompts.append(prompt)
        return self.text, 500


def worker_payload(claims=()):
    p = {k: [] for k in REQUIRED_WORKER_KEYS}
    p.update({
        "name": "analysed", "summary": "s", "component_status": "complete",
        "data_flow": "d", "tech_debt_summary": None, "glossary": {},
        "narrative": "n", "claims": list(claims),
    })
    return json.dumps(p)


def coordinator_payload(**over):
    p = {k: [] for k in REQUIRED_COORDINATOR_KEYS}
    p.update({"naming": {}, "glossary": {}, "executive": "one codebase, two halves"})
    p.update(over)
    return json.dumps(p)


@pytest.fixture
def tree(tmp_path):
    repo, idx = tmp_path / "repo", tmp_path / "idx"
    idx.mkdir()
    for f in FILES:
        p = repo / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"# {f}\ndef go():\n    return 1\n")
    (idx / "trace_manifest.json").write_text(json.dumps({"file_hashes": {f: "h" for f in FILES}}))
    with open(idx / "trace_edges.jsonl", "w") as fh:
        for e in EDGES:
            fh.write(json.dumps(e) + "\n")
    return repo, idx


def _build(idx, repo, worker, coordinator, **kw):
    kw.setdefault("token_ceiling", 10**7)
    kw.setdefault("consent", ConsentRecord("2026-09-08T00:00:00Z", "public github repo", "local"))
    return ArcheologyBuild(
        idx_dir=idx, repo_root=repo,
        worker_client_factory=lambda: worker,
        coordinator_client_factory=lambda: coordinator,
        **kw,
    )


def _lines(path):
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]


def test_build_writes_all_four_files_and_finishes(tree):
    repo, idx = tree
    b = _build(idx, repo, FakeClient(worker_payload()), FakeClient(coordinator_payload()))
    manifest = b.run()

    for name in (BLUEPRINTS_FILE, PROTOCOLS_FILE, REFLEXION_FILE, MANIFEST_FILE):
        assert (idx / name).is_file(), f"{name} missing"
    assert manifest.finished
    assert manifest.executive == "one codebase, two halves"
    assert set(manifest.clusters) == {NET, STORE}
    assert all(r.state == "complete" for r in manifest.clusters.values())
    assert manifest.tokens_in_total > 0
    on_disk = json.loads((idx / MANIFEST_FILE).read_text())
    assert on_disk["finished"] == manifest.finished


def test_blueprints_have_one_deduped_line_per_cluster(tree):
    repo, idx = tree
    _build(idx, repo, FakeClient(worker_payload()), FakeClient(coordinator_payload())).run()
    ids = [d["cluster_id"] for d in _lines(idx / BLUEPRINTS_FILE)]
    assert sorted(ids) == [NET, STORE]


def test_audit_has_convergence_rate(tree):
    repo, idx = tree
    _build(idx, repo, FakeClient(worker_payload()), FakeClient(coordinator_payload())).run()
    audit = json.loads((idx / REFLEXION_FILE).read_text())
    assert "convergence_rate" in audit and "per_cluster" in audit
    assert set(audit["per_cluster"]) == {NET, STORE}


def test_claim_backed_by_a_real_edge_is_verified(tree):
    repo, idx = tree
    claims = [{"claim_id": "c-1", "cluster_id": NET, "kind": "imports",
               "statement": "a imports b", "source": "net/a.py", "target": "net/b.py"}]
    _build(idx, repo, FakeClient(worker_payload(claims)), FakeClient(coordinator_payload())).run()
    verdicts = {c["claim_id"]: c["verdict"]
                for d in _lines(idx / BLUEPRINTS_FILE) for c in d["claims"]}
    assert verdicts["c-1"] == "verified"


def test_protocols_are_written_with_verdicts(tree):
    repo, idx = tree
    coord = FakeClient(coordinator_payload(protocols=[{
        "protocol_id": "x-1", "name": "net-to-store", "kind": "wire",
        "ingress_cluster": NET, "egress_cluster": STORE}]))
    _build(idx, repo, FakeClient(worker_payload()), coord).run()
    protocols = _lines(idx / PROTOCOLS_FILE)
    assert len(protocols) == 1
    assert protocols[0]["verdict"] == "verified"  # net/a.py imports store/x.py


def test_coordinator_naming_reaches_the_blueprint_file(tree):
    repo, idx = tree
    coord = FakeClient(coordinator_payload(naming={NET: "Networking Layer"}))
    _build(idx, repo, FakeClient(worker_payload()), coord).run()
    names = {d["cluster_id"]: d["name"] for d in _lines(idx / BLUEPRINTS_FILE)}
    assert names[NET] == "Networking Layer"


def test_second_run_makes_no_new_worker_calls(tree):
    repo, idx = tree
    w = FakeClient(worker_payload())
    _build(idx, repo, w, FakeClient(coordinator_payload())).run()
    assert w.calls == 2
    _build(idx, repo, w, FakeClient(coordinator_payload())).run()
    assert w.calls == 2


def test_cancel_before_the_first_cluster_spends_nothing(tree):
    repo, idx = tree
    ev = threading.Event()
    ev.set()
    w, c = FakeClient(worker_payload()), FakeClient(coordinator_payload())
    manifest = _build(idx, repo, w, c, cancel=ev).run()
    assert w.calls == 0 and c.calls == 0  # the coordinator is the expensive one
    assert manifest.finished
    assert all(r.state == "cancelled" for r in manifest.clusters.values())


def test_manifest_records_model_identity_and_consent(tree):
    repo, idx = tree
    w = FakeClient(worker_payload(), provider="p1", model="m1", endpoint_id="e1")
    c = FakeClient(coordinator_payload(), provider="p2", model="m2", endpoint_id="e2")
    manifest = _build(idx, repo, w, c).run()
    assert (manifest.provider, manifest.model_name, manifest.endpoint_id) == ("p1", "m1", "e1")
    assert (manifest.coordinator_provider, manifest.coordinator_model_name,
            manifest.coordinator_endpoint_id) == ("p2", "m2", "e2")
    assert manifest.consent.origin == "public github repo"
    assert manifest.trace_files_hash


def test_redteam_questions_land_as_unknowns(tree):
    repo, idx = tree
    coord = FakeClient(coordinator_payload())
    redteam = FakeClient(json.dumps({"questions": [
        {"cluster_id": NET, "question": "who closes the socket?", "files_needed": ["net/a.py"]}]}))
    _build(idx, repo, FakeClient(worker_payload()), coord,
           redteam_client_factory=lambda: redteam).run()
    net = [d for d in _lines(idx / BLUEPRINTS_FILE) if d["cluster_id"] == NET][0]
    assert any("socket" in u["question"] for u in net["unknowns"])


def test_redteam_is_skipped_when_the_ceiling_is_nearly_spent(tree):
    repo, idx = tree
    m = _build(idx, repo, FakeClient(worker_payload()), FakeClient(coordinator_payload())).run()
    # A ceiling the checkpointed pass-1 spend alone already consumes: by the
    # time the red-team round is reached, the coordinator has taken it past.
    spent = sum(r.tokens_in + r.tokens_out for r in m.clusters.values())
    redteam = FakeClient(json.dumps({"questions": []}))
    _build(idx, repo, FakeClient(worker_payload()), FakeClient(coordinator_payload()),
           token_ceiling=spent, redteam_client_factory=lambda: redteam).run()
    assert redteam.calls == 0


def test_ceiling_counts_spend_carried_over_from_the_checkpoint(tree):
    repo, idx = tree
    m = _build(idx, repo, FakeClient(worker_payload()), FakeClient(coordinator_payload())).run()
    again = _build(idx, repo, FakeClient(worker_payload()), FakeClient(coordinator_payload())).run()
    assert again.tokens_in_total >= m.tokens_in_total > 0


def test_progress_reports_every_cluster(tree):
    repo, idx = tree
    seen = []
    _build(idx, repo, FakeClient(worker_payload()), FakeClient(coordinator_payload()),
           on_progress=lambda msg, cur, tot: seen.append((msg, cur, tot))).run()
    assert any("net" in m for m, _, _ in seen)
    assert seen[-1][1] == seen[-1][2]  # finished at 100%


def test_provenance_reads_the_archeology_manifest(tree):
    """The manifest map must point at the file the build actually writes."""
    from prep.services.pipeline_provenance import _STAGE_MANIFEST_FILE
    assert _STAGE_MANIFEST_FILE["archeology"] == MANIFEST_FILE


# ── the BuildOrchestrator contract (plan O3) ─────────────────────────

def test_make_archeology_worker_matches_the_orchestrator_contract(tree):
    """start() hands the worker (slot, progress_cb) and signals via cancel_token."""
    from prep.core.archeology.build import make_archeology_worker
    from prep.services.build_orchestrator import BuildOrchestrator, BuildType

    repo, idx = tree
    w, c = FakeClient(worker_payload()), FakeClient(coordinator_payload())
    worker = make_archeology_worker(
        idx_dir=idx, repo_root=repo,
        worker_client_factory=lambda: w,
        coordinator_client_factory=lambda: c,
        token_ceiling=10**7,
        consent=ConsentRecord("2026-09-08T00:00:00Z", "probe", "local"),
    )

    orch = BuildOrchestrator()
    assert orch.start("p1", BuildType.ARCHEOLOGY, worker) is True
    slot = orch.status("p1", BuildType.ARCHEOLOGY)
    slot.thread.join(timeout=30)
    assert slot.error is None, slot.error
    assert slot.result["clusters"] == 2
    assert slot.result["finished"]
    assert (idx / MANIFEST_FILE).is_file()


def test_cancel_token_reaches_the_worker(tree):
    """orchestrator.cancel() must actually stop the passes, via _TokenAsEvent."""
    from prep.core.archeology.build import _TokenAsEvent
    from prep.services.cancellation import CancellationToken

    token = CancellationToken()
    event = _TokenAsEvent(token)
    assert event.is_set() is False
    token.cancel()
    assert event.is_set() is True
    assert _TokenAsEvent(None).is_set() is False
