"""Archeology data contracts (Plan 2026-09-08, task F1).

Single source of truth for the shapes written to the four archeology output
files. The status block in ``api/routers/pipeline.py`` reads
``cluster_id, name, state, tokens_in, tokens_out, state_machine,
workarounds`` from each blueprint line and ``convergences, divergences,
absences, convergence_rate`` from the audit. Do not rename those keys.

Levels (addendum G3): L0 executive lives in the manifest ``executive``
field, L1 is a ``ClusterDossier`` minus ``narrative`` and ``claims``, L2 is
``claims``, L3 is ``narrative``.
"""
from __future__ import annotations

import enum
from dataclasses import asdict, dataclass, field, fields
from typing import Any, Dict, List, Optional


class Verdict(str, enum.Enum):
    VERIFIED = "verified"    # matches a parser edge (trace_edges.jsonl)
    PLAUSIBLE = "plausible"  # matches only an inferred edge
    ABSENT = "absent"        # matches neither
    UNCHECKED = "unchecked"  # claim kind has no edge form


class ClaimKind(str, enum.Enum):
    CALLS = "calls"
    IMPORTS = "imports"
    PROTOCOL = "protocol"          # cross-cluster; source/target are cluster ids
    TRANSITION = "transition"
    INVARIANT = "invariant"
    WORKAROUND = "workaround"
    CONTRADICTION = "contradiction"
    SCENARIO_STEP = "scenario_step"


EDGE_FORM_KINDS: frozenset = frozenset(
    {ClaimKind.CALLS.value, ClaimKind.IMPORTS.value, ClaimKind.PROTOCOL.value}
)


@dataclass
class Evidence:
    file: str
    line: Optional[int] = None


@dataclass
class Claim:
    claim_id: str
    cluster_id: str
    kind: str
    statement: str
    source: Optional[str] = None
    target: Optional[str] = None
    evidence: List[Evidence] = field(default_factory=list)
    verdict: str = Verdict.UNCHECKED.value
    matched_edge_kind: Optional[str] = None


@dataclass
class Transition:
    state: str
    event: str
    guard: str
    action: str
    next_state: str
    evidence: List[Evidence] = field(default_factory=list)


@dataclass
class ProtocolEnvelope:
    protocol_id: str
    name: str
    kind: str                      # rpc | event | wire | ipc
    ingress_cluster: str
    egress_cluster: str
    message_schema: Dict[str, Any] = field(default_factory=dict)
    evidence: List[Evidence] = field(default_factory=list)
    verdict: str = Verdict.UNCHECKED.value


@dataclass
class Workaround:
    where: str
    what: str
    why: str
    evidence: List[Evidence] = field(default_factory=list)


@dataclass
class Invariant:
    statement: str
    holds_over: List[str] = field(default_factory=list)
    evidence: List[Evidence] = field(default_factory=list)


@dataclass
class ScenarioStep:
    file: str
    line: Optional[int]
    description: str


@dataclass
class Scenario:
    entry_point: str
    title: str
    steps: List[ScenarioStep] = field(default_factory=list)


@dataclass
class Contradiction:
    kind: str                      # doc_vs_code | comment_vs_behaviour | cross_module
    statement: str
    a: Evidence
    b: Evidence


@dataclass
class Unknown:
    question: str
    why_unanswerable: str


@dataclass
class ClusterDossier:
    """One line of ``trace_subsystem_blueprints.jsonl``."""
    cluster_id: str
    name: str
    state: str = "pending"         # pending | running | complete | failed | cancelled
    input_hash: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    member_files: List[str] = field(default_factory=list)
    # module-synthesis keys (cluster.py MODULE_SYNTHESIS_PROMPT), unchanged
    summary: str = ""
    component_status: str = ""
    data_flow: str = ""
    dependencies: List[str] = field(default_factory=list)
    tech_debt_summary: Optional[str] = None
    # archeology keys (addendum F2, G2)
    state_machine: List[Transition] = field(default_factory=list)
    protocols: List[ProtocolEnvelope] = field(default_factory=list)
    workarounds: List[Workaround] = field(default_factory=list)
    invariants: List[Invariant] = field(default_factory=list)
    scenarios: List[Scenario] = field(default_factory=list)
    contradictions: List[Contradiction] = field(default_factory=list)
    unknowns: List[Unknown] = field(default_factory=list)
    glossary: Dict[str, str] = field(default_factory=dict)
    claims: List[Claim] = field(default_factory=list)
    narrative: str = ""


@dataclass
class ClusterRunRecord:
    input_hash: str
    state: str
    tokens_in: int = 0
    tokens_out: int = 0


@dataclass
class ConsentRecord:
    acknowledged_at: str
    origin: str                    # free text: where the code came from
    by: str                        # user id or "local"


@dataclass
class ArcheologyManifest:
    started: str
    trace_manifest_hash: str
    endpoint_id: str
    provider: str
    model_name: str
    coordinator_endpoint_id: str = ""
    coordinator_provider: str = ""
    coordinator_model_name: str = ""
    finished: Optional[str] = None
    resolution: float = 0.8
    token_ceiling: int = 0
    tokens_in_total: int = 0
    tokens_out_total: int = 0
    clusters: Dict[str, ClusterRunRecord] = field(default_factory=dict)
    consent: Optional[ConsentRecord] = None
    executive: str = ""            # L0
    version: int = 1


@dataclass
class ReflexionAudit:
    """``reflexion_audit.json``. Counts are over edge-form claims only."""
    convergences: int = 0          # verified claims
    plausible: int = 0             # matched only an inferred edge
    absences: int = 0              # claims matching no edge
    divergences: int = 0           # parser edges no claim covers
    unchecked: int = 0
    convergence_rate: float = 0.0  # convergences / (convergences+plausible+absences)
    per_cluster: Dict[str, Dict[str, int]] = field(default_factory=dict)
    divergent_edges: List[Dict[str, str]] = field(default_factory=list)


# ── (de)serialisation helpers ─────────────────────────────────────────

def to_dict(obj: Any) -> Dict[str, Any]:
    return asdict(obj)


def _build(cls, d: Dict[str, Any]):
    """Construct *cls* from *d*, ignoring unknown keys and nesting."""
    known = {f.name: f for f in fields(cls)}
    kwargs: Dict[str, Any] = {}
    for k, v in d.items():
        if k not in known:
            continue
        kwargs[k] = _coerce(known[k].type, v)
    return cls(**kwargs)


_LIST_TYPES = {
    "List[Evidence]": Evidence,
    "List[Transition]": Transition,
    "List[ProtocolEnvelope]": ProtocolEnvelope,
    "List[Workaround]": Workaround,
    "List[Invariant]": Invariant,
    "List[Scenario]": Scenario,
    "List[ScenarioStep]": ScenarioStep,
    "List[Contradiction]": Contradiction,
    "List[Unknown]": Unknown,
    "List[Claim]": Claim,
}
_OBJ_TYPES = {
    "Evidence": Evidence,
    "Optional[ConsentRecord]": ConsentRecord,
    "ConsentRecord": ConsentRecord,
}


def _coerce(type_name: Any, v: Any) -> Any:
    tn = type_name if isinstance(type_name, str) else getattr(type_name, "__name__", str(type_name))
    if v is None:
        return None
    if tn in _LIST_TYPES and isinstance(v, list):
        return [_build(_LIST_TYPES[tn], x) if isinstance(x, dict) else x for x in v]
    if tn in _OBJ_TYPES and isinstance(v, dict):
        return _build(_OBJ_TYPES[tn], v)
    if tn == "Dict[str, ClusterRunRecord]" and isinstance(v, dict):
        return {k: _build(ClusterRunRecord, x) if isinstance(x, dict) else x for k, x in v.items()}
    return v


def claim_from_dict(d: Dict[str, Any]) -> Claim:
    return _build(Claim, d)


def dossier_from_dict(d: Dict[str, Any]) -> ClusterDossier:
    return _build(ClusterDossier, d)


def manifest_from_dict(d: Dict[str, Any]) -> ArcheologyManifest:
    return _build(ArcheologyManifest, d)
