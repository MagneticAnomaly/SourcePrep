"""Pass-1 worker tests (plan O1): checkpoint, resume, ceiling, cancel."""
import json
import threading

from prep.core.archeology import BLUEPRINTS_FILE
from prep.core.archeology.bundle import (
    boundary_surface,
    input_hash,
    member_paths,
    neighbour_ids,
    read_files,
)
from prep.core.archeology.prompts import REQUIRED_WORKER_KEYS
from prep.core.archeology.subsystem_worker import SubsystemWorker, TokenCeilingExceeded


def _ok_payload():
    p = {k: [] for k in REQUIRED_WORKER_KEYS}
    p.update({
        "name": "net", "summary": "s", "component_status": "complete",
        "data_flow": "d", "tech_debt_summary": None, "glossary": {}, "narrative": "n",
    })
    return json.dumps(p)


class FakeClient:
    def __init__(self, text):
        self.text, self.calls, self.prompts = text, 0, []

    def generate(self, prompt, **kw):
        self.calls += 1
        self.prompts.append(prompt)
        return self.text, 7


def _repo(root):
    root.mkdir(parents=True, exist_ok=True)
    (root / "a.py").write_text("import b\n")
    (root / "b.py").write_text("x=1\n")
    return root


def _dirs(tmp_path):
    repo = _repo(tmp_path / "repo")
    idx = tmp_path / "idx"
    idx.mkdir()
    return repo, idx


# ── bundle.py ────────────────────────────────────────────────────────

def test_member_paths_reduces_file_node_ids():
    ids = ["file:src/b.py", "file:src/a.py", "sym:x@src/a.py:3", "file:src/a.py"]
    assert member_paths(ids) == ["src/a.py", "src/b.py"]


def test_input_hash_is_order_independent_and_content_sensitive():
    a = {"x.py": "1", "y.py": "2"}
    assert input_hash(a) == input_hash({"y.py": "2", "x.py": "1"})
    assert input_hash(a) != input_hash({"x.py": "1", "y.py": "3"})


def test_read_files_skips_missing_and_truncates(tmp_path):
    repo = _repo(tmp_path / "repo")
    out = read_files(repo, ["a.py", "gone.py"], max_chars_per_file=4)
    assert set(out) == {"a.py"} and out["a.py"] == "impo"


def test_boundary_surface_keeps_signatures_only():
    text = boundary_surface({"n.py": "def go(x):\n    secret = 1\nclass K:\n    pass\n"})
    assert "def go(x):" in text and "class K:" in text and "secret" not in text


def test_boundary_surface_empty_is_none_marker():
    assert boundary_surface({}) == "(none)"


def test_neighbour_ids_uses_file_ids_on_both_directions():
    clusters = {"c1": ["a.py"], "c2": ["b.py"], "c3": ["z.py"]}
    edges = [{"source": "file:a.py", "target": "file:b.py", "kind": "imports"}]
    assert neighbour_ids("c1", clusters, edges) == ["c2"]
    assert neighbour_ids("c2", clusters, edges) == ["c1"]
    assert neighbour_ids("c3", clusters, edges) == []


# ── subsystem_worker.py ──────────────────────────────────────────────

def test_worker_writes_one_line_per_cluster_and_resumes(tmp_path):
    repo, idx = _dirs(tmp_path)
    fc = FakeClient(_ok_payload())
    w = SubsystemWorker(idx, repo, lambda: fc, token_ceiling=10**7, cancel=threading.Event())
    w.run({"c1": ["a.py"], "c2": ["b.py"]}, edges=[], names={"c1": "net", "c2": "store"})
    assert len((idx / BLUEPRINTS_FILE).read_text().splitlines()) == 2
    assert fc.calls == 2

    w2 = SubsystemWorker(idx, repo, lambda: fc, token_ceiling=10**7, cancel=threading.Event())
    done = w2.run({"c1": ["a.py"], "c2": ["b.py"]}, edges=[], names={})
    assert fc.calls == 2  # resumed from checkpoint, no new calls
    assert set(done) == {"c1", "c2"}


def test_worker_reruns_when_source_changed(tmp_path):
    repo, idx = _dirs(tmp_path)
    fc = FakeClient(_ok_payload())
    SubsystemWorker(idx, repo, lambda: fc, 10**7, threading.Event()).run({"c1": ["a.py"]}, [], {})
    assert fc.calls == 1
    (repo / "a.py").write_text("import b  # changed\n")
    SubsystemWorker(idx, repo, lambda: fc, 10**7, threading.Event()).run({"c1": ["a.py"]}, [], {})
    assert fc.calls == 2


def test_worker_stops_at_token_ceiling(tmp_path):
    repo, idx = _dirs(tmp_path)
    w = SubsystemWorker(idx, repo, lambda: FakeClient(_ok_payload()), token_ceiling=10,
                        cancel=threading.Event())
    try:
        w.run({"c1": ["a.py"]}, edges=[], names={})
    except TokenCeilingExceeded:
        pass
    else:
        raise AssertionError("expected TokenCeilingExceeded")


def test_worker_honours_cancel(tmp_path):
    repo, idx = _dirs(tmp_path)
    ev = threading.Event()
    ev.set()
    fc = FakeClient(_ok_payload())
    SubsystemWorker(idx, repo, lambda: fc, 10**7, ev).run({"c1": ["a.py"]}, [], {})
    assert fc.calls == 0


def test_missing_keys_mark_cluster_failed(tmp_path):
    repo, idx = _dirs(tmp_path)
    w = SubsystemWorker(idx, repo, lambda: FakeClient('{"name": "x"}'), 10**7, threading.Event())
    done = w.run({"c1": ["a.py"]}, [], {})
    assert done["c1"].state == "failed"


def test_non_json_response_marks_cluster_failed(tmp_path):
    repo, idx = _dirs(tmp_path)
    w = SubsystemWorker(idx, repo, lambda: FakeClient("sorry, no"), 10**7, threading.Event())
    done = w.run({"c1": ["a.py"]}, [], {})
    assert done["c1"].state == "failed" and done["c1"].member_files == ["a.py"]


def test_missing_client_is_a_refusal(tmp_path):
    repo, idx = _dirs(tmp_path)
    w = SubsystemWorker(idx, repo, lambda: None, 10**7, threading.Event())
    try:
        w.run({"c1": ["a.py"]}, [], {})
    except RuntimeError as exc:
        assert "archeology.subsystem" in str(exc)
    else:
        raise AssertionError("expected RuntimeError for an unresolved client")


def test_returned_total_is_split_not_double_counted(tmp_path):
    """generate() returns prompt+completion; tokens_in must not be added twice."""
    repo, idx = _dirs(tmp_path)
    fc = FakeClient(_ok_payload())
    w = SubsystemWorker(idx, repo, lambda: fc, 10**7, threading.Event())
    done = w.run({"c1": ["a.py"]}, [], {})
    d = done["c1"]
    assert d.tokens_in > 0
    assert d.tokens_in + d.tokens_out == max(7, d.tokens_in)
    assert w.tokens_in == d.tokens_in and w.tokens_out == d.tokens_out


def test_edge_filter_matches_whole_paths_not_suffixes(tmp_path):
    """A cluster owning 'a.py' must not absorb edges belonging to 'data.py'."""
    repo, idx = _dirs(tmp_path)
    (repo / "data.py").write_text("y=2\n")
    fc = FakeClient(_ok_payload())
    edges = [
        {"source": "file:data.py", "target": "file:b.py", "kind": "imports"},
        {"source": "file:a.py", "target": "file:b.py", "kind": "imports"},
    ]
    SubsystemWorker(idx, repo, lambda: fc, 10**7, threading.Event()).run(
        {"c1": ["a.py"], "c2": ["data.py"]}, edges, {})
    c1_prompt = fc.prompts[0]
    assert "file:a.py -> file:b.py" in c1_prompt
    assert "file:data.py -> file:b.py" not in c1_prompt


def test_progress_callback_reports_running_then_final_state(tmp_path):
    repo, idx = _dirs(tmp_path)
    seen = []
    w = SubsystemWorker(idx, repo, lambda: FakeClient(_ok_payload()), 10**7, threading.Event(),
                        on_progress=lambda cid, state, ti, to: seen.append((cid, state)))
    w.run({"c1": ["a.py"]}, [], {})
    assert seen == [("c1", "running"), ("c1", "complete")]


# ── coordinator.py (plan O2) ─────────────────────────────────────────

def _dossier(cid, name, claims=()):
    from prep.core.archeology.models import ClusterDossier
    return ClusterDossier(cid, name, state="complete", claims=list(claims), narrative="long")


def _claim(cid, n, verdict="verified", statement="calls b"):
    from prep.core.archeology.models import Claim
    return Claim(claim_id=f"{cid}-c{n}", cluster_id=cid, kind="calls",
                 statement=statement, source="a.py", target="b.py", verdict=verdict)


def _coord_payload(**over):
    p = {"protocols": [], "adjudications": [], "naming": {}, "glossary": {},
         "unknowns": [], "executive": "the codebase"}
    p.update(over)
    return json.dumps(p)


def test_l1_drops_claims_and_narrative():
    from prep.core.archeology.coordinator import l1
    view = l1(_dossier("c1", "net", [_claim("c1", 1)]))
    assert "claims" not in view and "narrative" not in view and view["name"] == "net"


def test_coordinate_renames_clusters_and_withdraws_claims():
    from prep.core.archeology.coordinator import coordinate
    dossiers = {"c1": _dossier("c1", "net", [_claim("c1", 1), _claim("c1", 2)])}
    fc = FakeClient(_coord_payload(
        naming={"c1": "Networking"},
        adjudications=[{"claim_id": "c1-c1", "decision": "withdraw", "reason": "no edge"}],
    ))
    payload = coordinate(dossiers, [], lambda: fc)
    assert dossiers["c1"].name == "Networking"
    assert [c.claim_id for c in dossiers["c1"].claims] == ["c1-c2"]
    assert payload["executive"] == "the codebase"


def test_coordinate_rewords_a_claim():
    from prep.core.archeology.coordinator import coordinate
    dossiers = {"c1": _dossier("c1", "net", [_claim("c1", 1)])}
    fc = FakeClient(_coord_payload(adjudications=[
        {"claim_id": "c1-c1", "decision": "reword", "reworded": "imports b lazily"}]))
    coordinate(dossiers, [], lambda: fc)
    assert dossiers["c1"].claims[0].statement == "imports b lazily"


def test_coordinate_passes_absent_claims_as_absences():
    from prep.core.archeology.coordinator import coordinate
    dossiers = {"c1": _dossier("c1", "net", [
        _claim("c1", 1, verdict="absent", statement="phantom call"),
        _claim("c1", 2, verdict="verified"),
    ])}
    fc = FakeClient(_coord_payload())
    coordinate(dossiers, [], lambda: fc)
    assert "phantom call" in fc.prompts[0]


def test_coordinate_builds_protocol_objects():
    from prep.core.archeology.coordinator import coordinate
    from prep.core.archeology.models import ProtocolEnvelope
    fc = FakeClient(_coord_payload(protocols=[{
        "protocol_id": "x-1", "name": "tick", "kind": "event",
        "ingress_cluster": "c1", "egress_cluster": "c2"}]))
    payload = coordinate({"c1": _dossier("c1", "net")}, [], lambda: fc)
    assert isinstance(payload["protocol_objects"][0], ProtocolEnvelope)
    assert payload["protocol_objects"][0].name == "tick"


def test_coordinate_rejects_a_response_missing_executive():
    from prep.core.archeology.coordinator import coordinate
    p = json.loads(_coord_payload())
    del p["executive"]
    try:
        coordinate({"c1": _dossier("c1", "net")}, [], lambda: FakeClient(json.dumps(p)))
    except ValueError as exc:
        assert "executive" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_coordinate_rejects_non_json():
    from prep.core.archeology.coordinator import coordinate
    try:
        coordinate({"c1": _dossier("c1", "net")}, [], lambda: FakeClient("not json"))
    except ValueError:
        pass
    else:
        raise AssertionError("expected ValueError")


def test_coordinate_without_a_client_is_a_refusal():
    from prep.core.archeology.coordinator import coordinate
    try:
        coordinate({"c1": _dossier("c1", "net")}, [], lambda: None)
    except RuntimeError as exc:
        assert "archeology.protocol" in str(exc)
    else:
        raise AssertionError("expected RuntimeError")


def test_redteam_questions_caps_at_the_limit():
    from prep.core.archeology.coordinator import redteam_questions
    from prep.core.archeology.prompts import MAX_REDTEAM_QUESTIONS
    many = [{"cluster_id": "c1", "question": f"q{i}", "files_needed": []} for i in range(30)]
    fc = FakeClient(json.dumps({"questions": many}))
    assert len(redteam_questions({"c1": _dossier("c1", "net")}, lambda: fc)) == MAX_REDTEAM_QUESTIONS


def test_redteam_questions_is_empty_on_bad_json_or_no_client():
    from prep.core.archeology.coordinator import redteam_questions
    d = {"c1": _dossier("c1", "net")}
    assert redteam_questions(d, lambda: FakeClient("<html>")) == []
    assert redteam_questions(d, lambda: FakeClient("[1,2]")) == []
    assert redteam_questions(d, lambda: None) == []
