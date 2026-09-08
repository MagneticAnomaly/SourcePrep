"""Murphy-style Reflexion verifier (Plan 2026-09-08, task F2). Deterministic.

Compares the edge-form claims a frontier model made about a cluster against
the physical graph:

* ``verified``  — a parser edge in ``trace_edges.jsonl`` matches.
* ``plausible`` — only an inferred edge (``trace_inferred_edges.jsonl``) matches.
* ``absent``    — no edge matches.
* ``unchecked`` — the claim kind has no edge form (invariants, workarounds...).

It also reports *divergences*: parser ``calls``/``imports`` edges between a
cluster's member files that no claim covers (hidden coupling, addendum B5).
No model is called here.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from prep.core.archeology import BLUEPRINTS_FILE, REFLEXION_FILE
from prep.core.archeology.models import (
    EDGE_FORM_KINDS, Claim, ClaimKind, ClusterDossier, ReflexionAudit, Verdict,
    dossier_from_dict, to_dict,
)

logger = logging.getLogger(__name__)

PARSER_EDGE_FILE = "trace_edges.jsonl"
INFERRED_EDGE_FILE = "trace_inferred_edges.jsonl"
EDGE_SOURCE_KEY = "_edge_source_file"

# Which physical edge kinds satisfy which claim kinds.
_KIND_MATCH: Dict[str, frozenset] = {
    ClaimKind.CALLS.value: frozenset({"calls", "references", "implements"}),
    ClaimKind.IMPORTS.value: frozenset({"imports"}),
    ClaimKind.PROTOCOL.value: frozenset({"calls", "imports", "references", "configures"}),
}
_DIVERGENCE_KINDS = frozenset({"calls", "imports"})


def node_file(node_id: str) -> str:
    """Reduce a graph node id to its repo-relative file path.

    ``file:src/a.py`` -> ``src/a.py``; ``sym:foo@src/a.py:12`` -> ``src/a.py``;
    anything else is returned unchanged.
    """
    if node_id.startswith("file:"):
        return node_id[5:]
    if node_id.startswith("sym:") and "@" in node_id:
        tail = node_id.split("@", 1)[1]
        return tail.rsplit(":", 1)[0] if ":" in tail else tail
    return node_id


EdgeIndex = Dict[Tuple[str, str], Set[str]]   # (src_file, tgt_file) -> kinds


def index_edges(edges: Iterable[Dict[str, Any]], *, inferred: bool) -> EdgeIndex:
    """Index edges by (source file, target file) -> set of kinds.

    ``inferred`` selects edges whose ``_edge_source_file`` is the inferred
    file; when the tag is missing every edge is treated as a parser edge.
    """
    out: EdgeIndex = {}
    for e in edges:
        origin = e.get(EDGE_SOURCE_KEY, PARSER_EDGE_FILE)
        if (origin == INFERRED_EDGE_FILE) != inferred:
            continue
        src = node_file(str(e.get("source", "")))
        tgt = node_file(str(e.get("target", "")))
        if not src or not tgt:
            continue
        out.setdefault((src, tgt), set()).add(str(e.get("kind", "")))
    return out


def _match(index: EdgeIndex, src: str, tgt: str, kinds: frozenset) -> Optional[str]:
    hit = index.get((src, tgt))
    if not hit:
        return None
    for k in sorted(hit):
        if k in kinds:
            return k
    return None


def verify_claim(
    claim: Claim,
    parser: EdgeIndex,
    inferred: EdgeIndex,
    members_by_cluster: Optional[Dict[str, List[str]]] = None,
) -> Claim:
    """Return *claim* with ``verdict`` and ``matched_edge_kind`` set."""
    if claim.kind not in EDGE_FORM_KINDS:
        claim.verdict = Verdict.UNCHECKED.value
        return claim
    kinds = _KIND_MATCH[claim.kind]
    pairs: List[Tuple[str, str]]
    if claim.kind == ClaimKind.PROTOCOL.value:
        # source/target are cluster ids; any edge between member files counts
        mb = members_by_cluster or {}
        a = mb.get(claim.source or "", [])
        b = mb.get(claim.target or "", [])
        pairs = [(x, y) for x in a for y in b]
    else:
        pairs = [(claim.source or "", claim.target or "")]
    for src, tgt in pairs:
        k = _match(parser, src, tgt, kinds)
        if k:
            claim.verdict, claim.matched_edge_kind = Verdict.VERIFIED.value, k
            return claim
    for src, tgt in pairs:
        k = _match(inferred, src, tgt, kinds)
        if k:
            claim.verdict, claim.matched_edge_kind = Verdict.PLAUSIBLE.value, k
            return claim
    claim.verdict, claim.matched_edge_kind = Verdict.ABSENT.value, None
    return claim


def divergent_edges(
    cluster: ClusterDossier, parser: EdgeIndex
) -> List[Dict[str, str]]:
    """Parser calls/imports edges between member files no verified claim covers."""
    members = set(cluster.member_files)
    covered = {
        (c.source, c.target)
        for c in cluster.claims
        if c.verdict == Verdict.VERIFIED.value and c.kind in (ClaimKind.CALLS.value, ClaimKind.IMPORTS.value)
    }
    out: List[Dict[str, str]] = []
    for (src, tgt), kinds in sorted(parser.items()):
        if src == tgt or src not in members or tgt not in members:
            continue
        if not (kinds & _DIVERGENCE_KINDS):
            continue
        if (src, tgt) in covered:
            continue
        out.append({"cluster_id": cluster.cluster_id, "source": src, "target": tgt,
                    "kind": sorted(kinds & _DIVERGENCE_KINDS)[0]})
    return out


def build_audit(
    dossiers: List[ClusterDossier], edges: List[Dict[str, Any]]
) -> ReflexionAudit:
    """Verify every claim in place and return the audit. Deterministic."""
    parser = index_edges(edges, inferred=False)
    inferred = index_edges(edges, inferred=True)
    members = {d.cluster_id: list(d.member_files) for d in dossiers}
    audit = ReflexionAudit()
    for d in dossiers:
        counts = {"convergences": 0, "plausible": 0, "absences": 0, "unchecked": 0, "divergences": 0}
        for c in d.claims:
            verify_claim(c, parser, inferred, members)
            if c.verdict == Verdict.VERIFIED.value:
                counts["convergences"] += 1
            elif c.verdict == Verdict.PLAUSIBLE.value:
                counts["plausible"] += 1
            elif c.verdict == Verdict.ABSENT.value:
                counts["absences"] += 1
            else:
                counts["unchecked"] += 1
        for p in d.protocols:
            pc = Claim(p.protocol_id, d.cluster_id, ClaimKind.PROTOCOL.value, p.name,
                       source=p.ingress_cluster, target=p.egress_cluster)
            p.verdict = verify_claim(pc, parser, inferred, members).verdict
        div = divergent_edges(d, parser)
        counts["divergences"] = len(div)
        audit.divergent_edges.extend(div)
        audit.per_cluster[d.cluster_id] = counts
        for k in counts:
            setattr(audit, k, getattr(audit, k) + counts[k])
    checked = audit.convergences + audit.plausible + audit.absences
    audit.convergence_rate = round(audit.convergences / checked, 4) if checked else 0.0
    return audit


def _load_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.is_file():
        return []
    out: List[Dict[str, Any]] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                out.append(json.loads(line))
    return out


def run_reflexion(idx_dir: Path) -> ReflexionAudit:
    """Verify the blueprint file in place and write ``reflexion_audit.json``."""
    from prep.core.trace.loaders import load_all_build_edges

    dossiers = [dossier_from_dict(d) for d in _load_jsonl(idx_dir / BLUEPRINTS_FILE)]
    edges = load_all_build_edges(idx_dir)
    audit = build_audit(dossiers, edges)
    tmp = idx_dir / (BLUEPRINTS_FILE + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        for d in dossiers:
            f.write(json.dumps(to_dict(d), ensure_ascii=False) + "\n")
    tmp.replace(idx_dir / BLUEPRINTS_FILE)
    (idx_dir / REFLEXION_FILE).write_text(
        json.dumps(to_dict(audit), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    logger.info("[Reflexion] %d verified, %d plausible, %d absent, %d divergent",
                audit.convergences, audit.plausible, audit.absences, audit.divergences)
    return audit
