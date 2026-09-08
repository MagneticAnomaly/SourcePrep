"""MCP levels of detail over an archeology snapshot (plan O5)."""
from __future__ import annotations

import json

import pytest

from prep.core.archeology import BLUEPRINTS_FILE, MANIFEST_FILE, REFLEXION_FILE
from prep.mcp.archeology_lod import (
    L0_MAX_CHARS,
    attach_to_hits,
    has_snapshot,
    is_stale,
    load_l0,
    load_l1,
    load_l2,
    load_l3,
    render_attachments,
)


def _dossier(cid, name, files, claims=(), narrative="long form"):
    return {
        "cluster_id": cid, "name": name, "state": "complete", "member_files": list(files),
        "summary": "s", "claims": list(claims), "narrative": narrative,
        "state_machine": [], "workarounds": [], "unknowns": [],
    }


def _claim(cid, n, source, target, verdict="verified", evidence=()):
    return {"claim_id": f"{cid}-c{n}", "cluster_id": cid, "kind": "calls",
            "statement": f"{source} calls {target}", "source": source, "target": target,
            "verdict": verdict, "evidence": list(evidence)}


@pytest.fixture
def snapshot(tmp_path):
    idx = tmp_path / "idx"
    idx.mkdir()
    dossiers = [
        _dossier("c1", "Networking", ["net/a.py", "net/b.py"],
                 claims=[_claim("c1", 1, "net/a.py", "net/b.py"),
                         _claim("c1", 2, "net/b.py", "net/a.py", verdict="absent")]),
        _dossier("c2", "Storage", ["store/x.py"], claims=[], narrative="storage story"),
    ]
    with open(idx / BLUEPRINTS_FILE, "w") as f:
        for d in dossiers:
            f.write(json.dumps(d) + "\n")
    (idx / MANIFEST_FILE).write_text(json.dumps({
        "started": "2026-09-08T00:00:00Z", "finished": "2026-09-08T01:00:00Z",
        "trace_files_hash": "hash-1", "executive": "Two halves: networking and storage.",
        "clusters": {}, "version": 1,
    }))
    (idx / REFLEXION_FILE).write_text(json.dumps({
        "convergences": 1, "plausible": 0, "absences": 1, "divergences": 0,
        "convergence_rate": 0.5,
        "per_cluster": {"c1": {"convergences": 1, "absences": 1},
                        "c2": {"convergences": 0}},
    }))
    return idx


# ── L0 ───────────────────────────────────────────────────────────────

def test_l0_fits_the_budget_and_lists_every_cluster(snapshot):
    text = load_l0(snapshot)
    assert len(text) <= L0_MAX_CHARS
    assert "Networking" in text and "Storage" in text
    assert "Two halves" in text
    assert "1 verified" in text and "1 absent" in text


def test_l0_is_empty_without_a_snapshot(tmp_path):
    assert load_l0(tmp_path) == ""
    assert has_snapshot(tmp_path) is False


def test_l0_truncates_a_huge_executive_to_the_budget(snapshot):
    m = json.loads((snapshot / MANIFEST_FILE).read_text())
    m["executive"] = "x" * 50_000
    (snapshot / MANIFEST_FILE).write_text(json.dumps(m))
    text = load_l0(snapshot)
    assert len(text) <= L0_MAX_CHARS
    assert "Networking" in text and "Storage" in text  # cluster lines survive


def test_l0_flags_a_stale_snapshot(snapshot, monkeypatch):
    monkeypatch.setattr("prep.core.archeology.clustering.compute_trace_files_hash",
                        lambda _d: "hash-2")
    assert is_stale(snapshot) is True
    assert "Stale" in load_l0(snapshot)


def test_l0_flags_an_unfinished_snapshot(snapshot):
    m = json.loads((snapshot / MANIFEST_FILE).read_text())
    m["finished"] = None
    (snapshot / MANIFEST_FILE).write_text(json.dumps(m))
    assert "Partial" in load_l0(snapshot)


def test_stale_is_false_when_the_hash_is_unknown(snapshot, monkeypatch):
    monkeypatch.setattr("prep.core.archeology.clustering.compute_trace_files_hash",
                        lambda _d: None)
    assert is_stale(snapshot) is False


# ── L1 / L2 / L3 ─────────────────────────────────────────────────────

def test_l1_drops_claims_and_narrative(snapshot):
    view = load_l1(snapshot, "c1")
    assert view["name"] == "Networking"
    assert "claims" not in view and "narrative" not in view


def test_l1_is_none_for_an_unknown_cluster(snapshot):
    assert load_l1(snapshot, "nope") is None


def test_l2_returns_claims_with_verdicts_and_filters_by_kind(snapshot):
    claims = load_l2(snapshot, "c1")
    assert {c["verdict"] for c in claims} == {"verified", "absent"}
    assert load_l2(snapshot, "c1", kind="imports") == []
    assert len(load_l2(snapshot, "c1", kind="calls")) == 2


def test_l3_returns_the_narrative(snapshot):
    assert load_l3(snapshot, "c2") == "storage story"
    assert load_l3(snapshot, "nope") == ""


# ── search attachments ───────────────────────────────────────────────

def test_attach_puts_the_verdict_on_the_hit(snapshot):
    hits = [{"source_path": "net/a.py"}, {"source_path": "unrelated/z.py"}]
    assert attach_to_hits(snapshot, hits) == 1
    assert hits[0]["archeology"]["cluster_name"] == "Networking"
    assert hits[0]["archeology"]["claims"][0]["verdict"] == "verified"
    assert "archeology" not in hits[1]


def test_attach_matches_evidence_citations_too(snapshot):
    d = [json.loads(x) for x in (snapshot / BLUEPRINTS_FILE).read_text().splitlines()]
    d[1]["member_files"].append("store/y.py")
    d[1]["claims"] = [_claim("c2", 1, "store/x.py", "store/x.py",
                             evidence=[{"file": "store/y.py", "line": 3}])]
    with open(snapshot / BLUEPRINTS_FILE, "w") as f:
        for x in d:
            f.write(json.dumps(x) + "\n")
    hits = [{"source_path": "store/y.py"}]
    assert attach_to_hits(snapshot, hits) == 1
    assert hits[0]["archeology"]["claims"][0]["verdict"] == "verified"


def test_attach_caps_the_claims_per_hit(snapshot):
    d = [json.loads(x) for x in (snapshot / BLUEPRINTS_FILE).read_text().splitlines()]
    d[0]["claims"] = [_claim("c1", i, "net/a.py", "net/b.py") for i in range(20)]
    with open(snapshot / BLUEPRINTS_FILE, "w") as f:
        for x in d:
            f.write(json.dumps(x) + "\n")
    hits = [{"source_path": "net/a.py"}]
    attach_to_hits(snapshot, hits)
    assert len(hits[0]["archeology"]["claims"]) == 5


def test_attach_is_a_no_op_without_a_snapshot(tmp_path):
    hits = [{"source_path": "net/a.py"}]
    assert attach_to_hits(tmp_path, hits) == 0
    assert "archeology" not in hits[0]


def test_attach_tolerates_non_dict_hits(snapshot):
    hits = ["not a dict", {"source_path": "net/a.py"}]
    assert attach_to_hits(snapshot, hits) == 1


def test_render_attachments_shows_verdicts(snapshot):
    hits = [{"source_path": "net/a.py"}]
    attach_to_hits(snapshot, hits)
    md = render_attachments(hits)
    assert "Networking" in md and "[verified]" in md
    assert render_attachments([{"source_path": "x"}]) == ""


# ── MCP wiring (plan O5) ─────────────────────────────────────────────

def test_prep_archeology_prompt_is_advertised():
    from prep.mcp_server import MCPServer
    names = {p["name"] for p in MCPServer._PROMPTS}
    assert "prep-archeology" in names
    prompt = next(p for p in MCPServer._PROMPTS if p["name"] == "prep-archeology")
    assert prompt["arguments"][0]["name"] == "cluster" and prompt["arguments"][0]["required"]


@pytest.mark.asyncio
async def test_prep_archeology_prompt_returns_l1_and_l3(snapshot, monkeypatch):
    from prep.mcp_server import MCPServer
    import prep.mcp.archeology_lod as lod

    monkeypatch.setattr(lod, "resolve_idx_dir", lambda _pid: snapshot)
    srv = MCPServer(daemon_url="http://127.0.0.1:8400", project_id="p1", auto_detect=False)
    out = await srv.handle_prompts_get({"name": "prep-archeology", "arguments": {"cluster": "Storage"}})
    text = out["messages"][0]["content"]["text"]
    assert "storage story" in text          # L3
    assert '"member_files"' in text          # L1
    assert "verified" in text                # the verdict guidance


@pytest.mark.asyncio
async def test_prep_archeology_prompt_handles_an_unknown_cluster(snapshot, monkeypatch):
    from prep.mcp_server import MCPServer
    import prep.mcp.archeology_lod as lod

    monkeypatch.setattr(lod, "resolve_idx_dir", lambda _pid: snapshot)
    srv = MCPServer(daemon_url="http://127.0.0.1:8400", project_id="p1", auto_detect=False)
    out = await srv.handle_prompts_get({"name": "prep-archeology", "arguments": {"cluster": "nope"}})
    assert "No archeology snapshot" in out["messages"][0]["content"]["text"]


@pytest.mark.asyncio
async def test_prep_archeology_prompt_accepts_a_cluster_id(snapshot, monkeypatch):
    from prep.mcp_server import MCPServer
    import prep.mcp.archeology_lod as lod

    monkeypatch.setattr(lod, "resolve_idx_dir", lambda _pid: snapshot)
    srv = MCPServer(daemon_url="http://127.0.0.1:8400", project_id="p1", auto_detect=False)
    out = await srv.handle_prompts_get({"name": "prep-archeology", "arguments": {"cluster": "c1"}})
    assert "Networking" in out["messages"][0]["content"]["text"]
