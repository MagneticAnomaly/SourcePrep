"""Reflexion verifier: three verdicts, protocol claims, divergences (F2)."""
from __future__ import annotations

import json

from prep.core.archeology import BLUEPRINTS_FILE, REFLEXION_FILE
from prep.core.archeology.models import (
    Claim, ClusterDossier, ProtocolEnvelope, Verdict, to_dict,
)
from prep.core.archeology.reflexion_verifier import (
    build_audit, index_edges, node_file, run_reflexion, verify_claim,
)

PARSER = {"_edge_source_file": "trace_edges.jsonl"}
INFERRED = {"_edge_source_file": "trace_inferred_edges.jsonl"}


def _edge(src, tgt, kind, origin):
    return {"source": f"file:{src}", "target": f"file:{tgt}", "kind": kind, **origin}


def test_node_file_reduces_symbol_ids() -> None:
    assert node_file("file:src/a.py") == "src/a.py"
    assert node_file("sym:Foo@src/a.py:12") == "src/a.py"
    assert node_file("ext:react") == "ext:react"


def test_three_verdicts() -> None:
    edges = [_edge("a.py", "b.py", "calls", PARSER), _edge("a.py", "c.py", "calls", INFERRED)]
    parser, inferred = index_edges(edges, inferred=False), index_edges(edges, inferred=True)
    v = verify_claim(Claim("1", "c", "calls", "", source="a.py", target="b.py"), parser, inferred)
    p = verify_claim(Claim("2", "c", "calls", "", source="a.py", target="c.py"), parser, inferred)
    a = verify_claim(Claim("3", "c", "calls", "", source="a.py", target="z.py"), parser, inferred)
    u = verify_claim(Claim("4", "c", "invariant", "lock order"), parser, inferred)
    assert (v.verdict, p.verdict, a.verdict, u.verdict) == ("verified", "plausible", "absent", "unchecked")
    assert v.matched_edge_kind == "calls"


def test_untagged_edges_count_as_parser_edges() -> None:
    parser = index_edges([{"source": "file:a.py", "target": "file:b.py", "kind": "imports"}], inferred=False)
    c = verify_claim(Claim("1", "c", "imports", "", source="a.py", target="b.py"), parser, {})
    assert c.verdict == Verdict.VERIFIED.value


def test_protocol_claim_matches_any_cross_cluster_edge() -> None:
    edges = [_edge("net/a.py", "store/b.py", "calls", PARSER)]
    d1 = ClusterDossier("c1", "net", member_files=["net/a.py"],
                        protocols=[ProtocolEnvelope("p1", "put", "rpc", "c1", "c2")])
    d2 = ClusterDossier("c2", "store", member_files=["store/b.py"])
    build_audit([d1, d2], edges)
    assert d1.protocols[0].verdict == "verified"


def test_divergences_and_rate() -> None:
    edges = [
        _edge("a.py", "b.py", "calls", PARSER),
        _edge("b.py", "c.py", "imports", PARSER),   # nobody claims this one
        _edge("a.py", "x.py", "calls", PARSER),     # x.py outside the cluster: ignored
    ]
    d = ClusterDossier("c1", "n", member_files=["a.py", "b.py", "c.py"], claims=[
        Claim("1", "c1", "calls", "", source="a.py", target="b.py"),
        Claim("2", "c1", "calls", "", source="c.py", target="a.py"),
    ])
    audit = build_audit([d], edges)
    assert audit.convergences == 1 and audit.absences == 1 and audit.divergences == 1
    assert audit.divergent_edges[0]["source"] == "b.py"
    assert audit.convergence_rate == 0.5
    assert audit.per_cluster["c1"]["divergences"] == 1


def test_run_reflexion_rewrites_blueprints_and_writes_audit(tmp_path) -> None:
    d = ClusterDossier("c1", "n", member_files=["a.py", "b.py"],
                       claims=[Claim("1", "c1", "calls", "", source="a.py", target="b.py")])
    (tmp_path / BLUEPRINTS_FILE).write_text(json.dumps(to_dict(d)) + "\n")
    (tmp_path / "trace_edges.jsonl").write_text(
        json.dumps({"source": "file:a.py", "target": "file:b.py", "kind": "calls"}) + "\n")
    audit = run_reflexion(tmp_path)
    assert audit.convergences == 1
    written = json.loads((tmp_path / BLUEPRINTS_FILE).read_text().splitlines()[0])
    assert written["claims"][0]["verdict"] == "verified"
    assert json.loads((tmp_path / REFLEXION_FILE).read_text())["convergence_rate"] == 1.0
