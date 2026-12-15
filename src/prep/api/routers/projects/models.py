"""
Pydantic request/response models for the projects router.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class BuildRequest(BaseModel):
    project_root: Optional[str] = None
    repo_root: Optional[str] = None
    roots: Optional[List[str]] = None
    include_globs: Optional[List[str]] = None
    exclude_globs: Optional[List[str]] = None
    max_file_bytes: Optional[int] = None
    hard_limit_bytes: Optional[int] = None
    use_gitignore: bool = False
    included_paths: Optional[List[str]] = None


class PolicyRequest(BaseModel):
    repo_root: Optional[str] = None
    force: bool = False


class WatchRequest(BaseModel):
    repo_root: Optional[str] = None
    debounce_ms: Optional[int] = None
    min_rebuild_gap_ms: Optional[int] = None


class SearchRequest(BaseModel):
    query: str
    k: int = 8
    min_score: float = 0.15
    score_drop_ratio: float = 0.4
    mmr_lambda: float = 0.7
    exclude_paths: List[str] = []
    role: Optional[str] = None  # Phase 67: agent role for scoped search
    scope: Optional[str] = None  # Phase 120: named scope filter


class ContextRequest(BaseModel):
    query: str = ""  # Phase 34 C4: optional — empty triggers ambient context mode
    k: int = 5
    max_chars: int = 12000  # Phase 34c E2: increased from 6000 — LOD compression means more files fit
    include_sources: bool = True
    include_scores: bool = False
    min_score: float = 0.15
    score_drop_ratio: float = 0.4
    mmr_lambda: float = 0.7
    exclude_paths: List[str] = []
    structured: bool = False
    trace_expand: bool = True  # Follow trace edges to include structurally related code (Phase 34: on by default)
    trace_max_chars: int = 4000  # Phase 34c B2: increased from 2000 — trace neighbors are LOD-compressed
    context_tier: Optional[int] = None  # Phase 73.3b: 1=Tier1, 2=Tier2, 3=Tier2.5. None=auto from max_chars.
    # Explicit opt-in: prepend atlas text to the assembled context.
    #
    # This used to read "Routing (Phase 29B) handles segment selection
    # automatically; atlas text is primarily accessed via the prep_atlas
    # tool." Both halves were wrong, and the comment is why it went
    # unquestioned for three dogfood cycles:
    #   - Phase 29B routing is a retrieval-side ranking boost. Its own
    #     README is explicit that it never reaches the agent ("the Atlas
    #     tells prep *where* to search — not the AI *what* was found";
    #     "AI sees results, not atlas text"). It was never a substitute
    #     for orientation.
    #   - There is no prep_atlas tool. `git log --all -S` finds no *_atlas
    #     tool has ever been registered.
    #
    # The split that does hold: atlas text on the ambient path (the
    # orientation call), routing metadata on the query path (the retrieval
    # call). The ambient assembler honours this flag as of Phase 151.
    include_atlas: bool = False
    role: Optional[str] = None  # Phase 67: agent role for scoped search filtering
    scope: Optional[str] = None  # Phase 120: named scope filter
    scope_mode: str = "boost"  # "boost" (default) or "hard" (exclude non-matching files)
    verbose: bool = False  # FIX-16-1: lift the per-tier module-list cap and emit full module summaries (firehose mode).


class ChunkRequest(BaseModel):
    chunk_id: str


class AddProjectRequest(BaseModel):
    path: str
    name: Optional[str] = None
    mode: str = "standalone"
    index_path: Optional[str] = None


class UpdateProjectRequest(BaseModel):
    name: Optional[str] = None
    path: Optional[str] = None
    confirm: bool = False
    config: Optional[Dict[str, Any]] = None
    path_weights: Optional[Dict[str, float]] = None
    touch: bool = True


class PathWeightsRequest(BaseModel):
    path_weights: Dict[str, float]


class IncludedPathsRequest(BaseModel):
    included_paths: List[str]


class DetectStackResponse(BaseModel):
    recommended_globs: List[str]
    detected_presets: List[str]
    all_presets: Dict[str, List[str]]
