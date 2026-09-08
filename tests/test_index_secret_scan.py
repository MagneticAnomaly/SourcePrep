"""Pre-embed secret scanning: keep credentials out of the index in the first place.

`detect_secrets` exists but runs only on the LLM-enrichment path and in a
security-health spot check. Nothing scans content on its way into the
embedding index, so a credential in an indexed file is embedded verbatim and
comes back out of search. That is the exposure the Halbert review flagged for
host-scope projects, whose indexed content is a machine's own configuration.

Redacting at query time would be too late: the vectors are already built from
the secret and the stored chunk already holds it. The scan therefore runs
before the chunk is embedded or stored.
"""

from __future__ import annotations

import json

from prep.core.secret_scan import (
    SECRET_PLACEHOLDER,
    apply_secret_policy,
    resolve_index_secret_mode,
)
from prep.core.team_config import parse_admin_policy

# A syntactically valid AWS access key that is not a real credential.
FAKE_KEY = "AKIAIOSFODNN7EXAMPLE"
CLEAN_TEXT = "def connect(host, port):\n    return (host, port)\n"
DIRTY_TEXT = f"AWS_ACCESS_KEY_ID = '{FAKE_KEY}'\n{CLEAN_TEXT}"


# ── apply_secret_policy ──────────────────────────────────────────────


def test_off_mode_leaves_content_untouched():
    text, findings = apply_secret_policy(DIRTY_TEXT, "off")
    assert text == DIRTY_TEXT
    assert findings == []


def test_redact_mode_removes_the_secret_and_keeps_the_rest():
    text, findings = apply_secret_policy(DIRTY_TEXT, "redact")
    assert FAKE_KEY not in text
    assert SECRET_PLACEHOLDER in text
    assert "def connect(host, port):" in text
    assert findings


def test_skip_mode_drops_the_chunk_entirely():
    text, findings = apply_secret_policy(DIRTY_TEXT, "skip")
    assert text is None
    assert findings


def test_clean_content_passes_through_every_mode():
    for mode in ("off", "redact", "skip"):
        text, findings = apply_secret_policy(CLEAN_TEXT, mode)
        assert text == CLEAN_TEXT
        assert findings == []


def test_empty_content_is_not_dropped():
    text, findings = apply_secret_policy("", "skip")
    assert text == ""
    assert findings == []


def test_unknown_mode_uses_the_strictest_behavior():
    """A typo in a security setting must not silently disable it."""
    text, findings = apply_secret_policy(DIRTY_TEXT, "redcat")
    assert text is None
    assert findings


# ── policy resolution ────────────────────────────────────────────────


def test_mode_defaults_to_off():
    assert parse_admin_policy({"admin_policy": {}}).data.index_secret_scan == "off"


def test_mode_parsed_from_team_config():
    policy = parse_admin_policy(
        {"admin_policy": {"data": {"index_secret_scan": "skip"}}}
    )
    assert policy.data.index_secret_scan == "skip"


def test_resolve_reads_the_project_root(tmp_path):
    config = tmp_path / ".sourceprep" / "team_config.json"
    config.parent.mkdir(parents=True)
    config.write_text(
        json.dumps(
            {
                "format_version": 1,
                "admin_policy": {"data": {"index_secret_scan": "redact"}},
            }
        ),
        encoding="utf-8",
    )
    assert resolve_index_secret_mode(tmp_path) == "redact"


def test_resolve_defaults_to_off_without_a_config(tmp_path):
    assert resolve_index_secret_mode(tmp_path) == "off"


# ── end to end through a real index build ────────────────────────────


class TestBuildDoesNotStoreSecrets:
    """The seam that matters: a real build over a file holding a credential."""

    def _repo(self, tmp_path, mode: str):
        repo = tmp_path / "repo"
        repo.mkdir()
        (repo / "settings.py").write_text(DIRTY_TEXT)
        (repo / "utils.py").write_text(CLEAN_TEXT)
        if mode != "off":
            config = repo / ".sourceprep" / "team_config.json"
            config.parent.mkdir(parents=True)
            config.write_text(
                json.dumps(
                    {
                        "format_version": 1,
                        "admin_policy": {"data": {"index_secret_scan": mode}},
                    }
                ),
                encoding="utf-8",
            )
        return repo

    def _stored_content(self, index_dir) -> str:
        docs = json.loads((index_dir / "documents.json").read_text())
        return "\n".join(d.get("content", "") for d in docs)

    def test_skip_mode_keeps_the_secret_out_of_the_index(self, tmp_path, fake_embedder):
        from prep.core.index import CodeIndex

        repo = self._repo(tmp_path, "skip")
        index_dir = tmp_path / "idx"
        CodeIndex(index_dir=index_dir, embedder=fake_embedder).build(repo_root=repo)

        stored = self._stored_content(index_dir)
        assert FAKE_KEY not in stored
        assert "def connect" in stored, "clean files must still be indexed"

    def test_redact_mode_keeps_the_chunk_without_the_secret(self, tmp_path, fake_embedder):
        from prep.core.index import CodeIndex

        repo = self._repo(tmp_path, "redact")
        index_dir = tmp_path / "idx"
        CodeIndex(index_dir=index_dir, embedder=fake_embedder).build(repo_root=repo)

        stored = self._stored_content(index_dir)
        assert FAKE_KEY not in stored
        assert SECRET_PLACEHOLDER in stored

    def test_off_mode_is_todays_behavior(self, tmp_path, fake_embedder):
        """Pinned deliberately: this is the exposure, and it is the default."""
        from prep.core.index import CodeIndex

        repo = self._repo(tmp_path, "off")
        index_dir = tmp_path / "idx"
        CodeIndex(index_dir=index_dir, embedder=fake_embedder).build(repo_root=repo)

        assert FAKE_KEY in self._stored_content(index_dir)

    def test_a_detection_is_recorded_in_the_audit_log(self, tmp_path, fake_embedder):
        """A silent drop is indistinguishable from a bug, so it must be logged."""
        from prep.core.audit_log import get_audit_log
        from prep.core.index import CodeIndex

        repo = self._repo(tmp_path, "skip")
        CodeIndex(index_dir=tmp_path / "idx", embedder=fake_embedder).build(repo_root=repo)

        events = get_audit_log().query(event_type="secret_detected", limit=10)
        assert len(events) == 1
        assert "settings.py" in json.dumps(events[0].details)

    def test_no_audit_event_when_nothing_matched(self, tmp_path, fake_embedder):
        from prep.core.audit_log import get_audit_log
        from prep.core.index import CodeIndex

        repo = tmp_path / "repo"
        repo.mkdir()
        (repo / "utils.py").write_text(CLEAN_TEXT)
        config = repo / ".sourceprep" / "team_config.json"
        config.parent.mkdir(parents=True)
        config.write_text(
            json.dumps(
                {"format_version": 1, "admin_policy": {"data": {"index_secret_scan": "skip"}}}
            ),
            encoding="utf-8",
        )
        CodeIndex(index_dir=tmp_path / "idx", embedder=fake_embedder).build(repo_root=repo)

        assert get_audit_log().query(event_type="secret_detected", limit=10) == []
