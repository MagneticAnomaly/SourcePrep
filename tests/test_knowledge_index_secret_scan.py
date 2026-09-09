"""The knowledge index is an embedding index too, so it gets the same scan.

The pre-embed secret scan landed in ``CodeIndex.build`` and covers raw file
text. The knowledge index is a second embedding path: it embeds *derived*
text -- model-written summaries from ``trace_augmented.jsonl``, epistemic
notes, module descriptions. A summary of a config file can quote the value it
summarizes, and on the host project those artifacts were written by a cloud
model before the locality gate existed. Re-embedding them unscanned would
reopen, through the side door, what the code-index scan closed.

The knowledge index knows its project only by id, so the factory now hands it
the project root; without one the scan stays off, exactly like a project that
has not opted in.
"""

from __future__ import annotations

import json

from prep.core.knowledge import KnowledgeIndex
from prep.core.secret_scan import SECRET_PLACEHOLDER

FAKE_KEY = "AKIAIOSFODNN7EXAMPLE"


def _project_root(tmp_path, mode: str | None):
    root = tmp_path / "project"
    root.mkdir()
    if mode is not None:
        cfg = root / ".sourceprep" / "team_config.json"
        cfg.parent.mkdir(parents=True)
        cfg.write_text(
            json.dumps(
                {"format_version": 1, "admin_policy": {"data": {"index_secret_scan": mode}}}
            ),
            encoding="utf-8",
        )
    return root


def _index_dir_with_summaries(tmp_path):
    """Two augmented entries: one whose summary quotes a credential, one clean."""
    idx_dir = tmp_path / "idx"
    idx_dir.mkdir()
    entries = [
        {
            "node_id": "host/etc/app.env",
            "role": "config",
            "summary": f"Sets the deploy key AWS_ACCESS_KEY_ID={FAKE_KEY} for the uploader.",
            "confidence": 0.9,
        },
        {
            "node_id": "host/etc/hosts",
            "role": "config",
            "summary": "Maps local hostnames to loopback addresses.",
            "confidence": 0.9,
        },
    ]
    with open(idx_dir / "trace_augmented.jsonl", "w", encoding="utf-8") as f:
        for e in entries:
            f.write(json.dumps(e) + "\n")
    return idx_dir


def _stored(idx_dir) -> list[dict]:
    return json.loads((idx_dir / "knowledge_documents.json").read_text(encoding="utf-8"))


def test_skip_mode_drops_the_summary_that_quotes_a_secret(tmp_path, fake_embedder):
    root = _project_root(tmp_path, "skip")
    idx_dir = _index_dir_with_summaries(tmp_path)

    KnowledgeIndex(idx_dir, fake_embedder, project_id="p", project_root=root).build()

    docs = _stored(idx_dir)
    text = "\n".join(d["content"] for d in docs)
    assert FAKE_KEY not in text
    assert "loopback" in text, "the clean summary must still be indexed"
    assert len(docs) == 1


def test_redact_mode_keeps_the_summary_without_the_secret(tmp_path, fake_embedder):
    root = _project_root(tmp_path, "redact")
    idx_dir = _index_dir_with_summaries(tmp_path)

    KnowledgeIndex(idx_dir, fake_embedder, project_id="p", project_root=root).build()

    text = "\n".join(d["content"] for d in _stored(idx_dir))
    assert FAKE_KEY not in text
    assert SECRET_PLACEHOLDER in text
    assert len(_stored(idx_dir)) == 2


def test_off_is_todays_behavior_and_the_default(tmp_path, fake_embedder):
    """Pinned so the exposure cannot be closed by accident and reopened unnoticed."""
    root = _project_root(tmp_path, None)
    idx_dir = _index_dir_with_summaries(tmp_path)

    KnowledgeIndex(idx_dir, fake_embedder, project_id="p", project_root=root).build()

    assert FAKE_KEY in "\n".join(d["content"] for d in _stored(idx_dir))


def test_no_project_root_means_no_scan(tmp_path, fake_embedder):
    """Callers that cannot say which project this is get today's behavior."""
    idx_dir = _index_dir_with_summaries(tmp_path)

    KnowledgeIndex(idx_dir, fake_embedder, project_id="p").build()

    assert FAKE_KEY in "\n".join(d["content"] for d in _stored(idx_dir))


def test_factory_passes_the_project_root(tmp_path, monkeypatch):
    """The wiring that makes the scan reach a real build."""
    from prep.core.project_registry import Project
    from prep.services import build_manager as bm_mod

    proj = Project(
        id="p-root", name="root", path=str(tmp_path / "proj"), mode="standalone",
        config={}, created_at="2026-01-01T00:00:00Z", updated_at="2026-01-01T00:00:00Z",
    )
    (tmp_path / "proj").mkdir()
    monkeypatch.setattr(bm_mod, "project_index_dir", lambda p: tmp_path / "idx")
    bm = bm_mod.BuildManager()
    monkeypatch.setattr(bm, "create_embedder", lambda: object())

    idx = bm.get_project_knowledge_index(proj)

    assert str(idx.project_root) == str(tmp_path / "proj")
