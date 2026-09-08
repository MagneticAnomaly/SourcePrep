"""Archeology contracts round-trip (Plan 2026-09-08, F1)."""
from __future__ import annotations

from prep.core.archeology.models import (
    ArcheologyManifest, Claim, ClusterDossier, ClusterRunRecord, ConsentRecord,
    Evidence, Transition, Verdict, claim_from_dict, dossier_from_dict,
    manifest_from_dict, to_dict,
)


def test_dossier_round_trip_preserves_nested_types() -> None:
    d = ClusterDossier(
        cluster_id="c1", name="networking", state="complete",
        state_machine=[Transition("idle", "connect", "true", "open()", "open",
                                  evidence=[Evidence("net.py", 10)])],
        claims=[Claim("k1", "c1", "calls", "a calls b", source="a.py", target="b.py",
                      evidence=[Evidence("a.py", 3)])],
    )
    back = dossier_from_dict(to_dict(d))
    assert back.state_machine[0].evidence[0].line == 10
    assert back.claims[0].verdict == Verdict.UNCHECKED.value
    assert back.claims[0].evidence[0].file == "a.py"


def test_status_block_keys_present_on_dossier() -> None:
    keys = to_dict(ClusterDossier("c1", "n")).keys()
    for k in ("cluster_id", "name", "state", "tokens_in", "tokens_out",
              "state_machine", "workarounds"):
        assert k in keys


def test_unknown_keys_are_ignored() -> None:
    c = claim_from_dict({"claim_id": "x", "cluster_id": "c", "kind": "calls",
                         "statement": "s", "extra": 1})
    assert c.claim_id == "x"


def test_manifest_round_trip() -> None:
    m = ArcheologyManifest(
        started="2026-09-08T00:00:00Z", trace_manifest_hash="abc",
        endpoint_id="ep", provider="p", model_name="m",
        clusters={"c1": ClusterRunRecord("h", "complete", 10, 2)},
        consent=ConsentRecord("2026-09-08T00:00:00Z", "decompiled", "local"),
    )
    back = manifest_from_dict(to_dict(m))
    assert back.clusters["c1"].tokens_in == 10
    assert back.consent.origin == "decompiled"
