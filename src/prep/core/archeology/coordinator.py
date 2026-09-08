"""Pass 3 coordinator and the single red-team round (plan O2; addendum G5).

The coordinator sees every cluster at L1 — the dossier without its claims or
its narrative — plus the physical edges that cross cluster boundaries and the
claims the deterministic verifier could not confirm. It returns cross-cluster
protocols, an adjudication per unconfirmed claim, final names, a reconciled
glossary, and the L0 executive.

Adjudications are applied here, in the dossiers, so the blueprint file the
build rewrites afterwards is already the adjudicated one.

The red-team round is deliberately bounded and best-effort: it asks what the
dossiers cannot answer, and a malformed or unavailable answer yields no
questions rather than failing the build.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Callable, Dict, List

from prep.core.archeology import TASK_PROTOCOL
from prep.core.archeology.models import (
    ClusterDossier,
    ProtocolEnvelope,
    Verdict,
    _build,
    to_dict,
)
from prep.core.archeology.prompts import (
    COORDINATOR_SYSTEM,
    MAX_REDTEAM_QUESTIONS,
    REQUIRED_COORDINATOR_KEYS,
    missing_keys,
    render_coordinator_prompt,
    render_redteam_prompt,
)

logger = logging.getLogger(__name__)

COORDINATOR_NUM_PREDICT = 32_000
REDTEAM_NUM_PREDICT = 4_000


def l1(d: ClusterDossier) -> Dict[str, Any]:
    """Level 1 view: the dossier without its claims (L2) or narrative (L3)."""
    x = to_dict(d)
    x.pop("claims", None)
    x.pop("narrative", None)
    return x


def coordinate(
    dossiers: Dict[str, ClusterDossier],
    boundary_edges: List[dict],
    client_factory: Callable[[], Any],
) -> Dict[str, Any]:
    """Run the coordinator pass and apply its naming and adjudications."""
    absences = [
        to_dict(c)
        for d in dossiers.values()
        for c in d.claims
        if c.verdict == Verdict.ABSENT.value
    ]
    prompt = render_coordinator_prompt(
        dossiers=[l1(d) for d in dossiers.values()],
        boundary_edges=boundary_edges,
        absences=absences,
    )

    client = client_factory()
    if client is None:
        raise RuntimeError(f"no client for {TASK_PROTOCOL} (unconfigured or blocked by policy)")
    text, _ = client.generate(
        prompt, system=COORDINATOR_SYSTEM, num_predict=COORDINATOR_NUM_PREDICT,
        json_mode=True, think=True,
    )

    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"coordinator response was not JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"coordinator response was {type(payload).__name__}, not an object")
    gaps = missing_keys(payload, REQUIRED_COORDINATOR_KEYS)
    if gaps:
        raise ValueError(f"coordinator response missing {gaps}")

    _apply_naming(dossiers, payload.get("naming"))
    _apply_adjudications(dossiers, payload.get("adjudications"))

    protocols = payload.get("protocols") or []
    payload["protocol_objects"] = [
        _build(ProtocolEnvelope, p) for p in protocols if isinstance(p, dict)
    ]
    return payload


def _apply_naming(dossiers: Dict[str, ClusterDossier], naming: Any) -> None:
    if not isinstance(naming, dict):
        return
    for cid, name in naming.items():
        if cid in dossiers and isinstance(name, str) and name.strip():
            dossiers[cid].name = name


def _apply_adjudications(dossiers: Dict[str, ClusterDossier], adjudications: Any) -> None:
    """withdraw removes the claim; reword replaces its statement; keep is a no-op."""
    if not isinstance(adjudications, list):
        return
    decisions = {
        a["claim_id"]: a
        for a in adjudications
        if isinstance(a, dict) and a.get("claim_id")
    }
    if not decisions:
        return
    for d in dossiers.values():
        kept = []
        for c in d.claims:
            a = decisions.get(c.claim_id)
            if a is None:
                kept.append(c)
                continue
            decision = a.get("decision")
            if decision == "withdraw":
                logger.debug("[Archeology] withdrew %s: %s", c.claim_id, a.get("reason"))
                continue
            if decision == "reword" and a.get("reworded"):
                c.statement = a["reworded"]
            kept.append(c)
        d.claims = kept


def redteam_questions(
    dossiers: Dict[str, ClusterDossier],
    client_factory: Callable[[], Any],
) -> List[Dict[str, Any]]:
    """One bounded round. Best-effort: any failure yields no questions."""
    client = client_factory()
    if client is None:
        return []
    text, _ = client.generate(
        render_redteam_prompt(dossiers=[l1(d) for d in dossiers.values()]),
        system=COORDINATOR_SYSTEM, num_predict=REDTEAM_NUM_PREDICT, json_mode=True,
    )
    try:
        questions = json.loads(text).get("questions") or []
    except (json.JSONDecodeError, AttributeError, TypeError):
        logger.warning("[Archeology] red-team round returned no usable questions")
        return []
    if not isinstance(questions, list):
        return []
    return [q for q in questions if isinstance(q, dict)][:MAX_REDTEAM_QUESTIONS]
