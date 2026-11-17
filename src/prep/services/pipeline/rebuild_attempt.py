"""Durable file ownership for an explicit rebuild Stop operation."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import shutil
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Runtime metadata and the manifest itself are never attempt outputs.
_UNTRACKED = frozenset({"pipeline_run_metadata.json", "rebuild_attempt.json"})
# The only checkpoint ids create() writes. A manifest naming anything else
# (another checkpoint, a path outside the index) has no trusted evidence.
_CHECKPOINT_ID = re.compile(r"pre_rebuild_[0-9a-f]{32}")


@dataclass
class RebuildAttempt:
    attempt_id: str
    scope: str
    checkpoint_id: str
    created_at: float = field(default_factory=time.time)
    files: dict[str, dict[str, Any]] = field(default_factory=dict)
    shared_store_evidence: list[str] = field(default_factory=list)
    # Journal run IDs by group. Hydration uses these, not the barrier alone,
    # to decide whether a paused run belongs to this attempt.
    run_ids: dict[str, str] = field(default_factory=dict)
    # Set by load() for a checkpoint_id create() could not have written:
    # nothing is read from it and every file is missing evidence.
    checkpoint_untrusted: bool = field(default=False, compare=False, repr=False)

    @classmethod
    def create(cls, scope: str) -> RebuildAttempt:
        return cls(uuid.uuid4().hex, scope, f"pre_rebuild_{uuid.uuid4().hex}")

    @property
    def checkpoint_path(self) -> str:
        return f".checkpoints/{self.checkpoint_id}"

    def bind_run(self, group: str, run_id: str | None) -> bool:
        """Records a durable run identity when the journal assigns one."""
        if not run_id or self.run_ids.get(group) == run_id:
            return False
        self.run_ids[group] = run_id
        return True

    def owns_run(self, group: str, run_id: str | None) -> bool:
        """Whether a persisted journal identity belongs to this attempt."""
        return bool(run_id) and self.run_ids.get(group) == run_id

    def record(self, path: Path, root: Path, *, checkpoint: Path | None = None) -> None:
        """Capture pre-attempt bytes or record an attempt-created file.

        Only files beneath the index root are eligible. An attempt never
        restores from a checkpoint outside its own namespace.
        """
        relative = path.relative_to(root).as_posix()
        if relative in _UNTRACKED:
            return
        if relative in self.files and checkpoint is None:
            # The first record is the pre-attempt observation. A later stage
            # that records the same file (deepening records enrichment's
            # manifest) sees the attempt's own bytes, not pre-attempt ones.
            return
        existed = path.is_file()
        entry: dict[str, Any] = {
            "existed": existed,
            "created_by_attempt": not existed,
            "checkpoint": None,
            "attempt_backup": None,
            "last_write_sha256": None,
            "pre_attempt_sha256": None,
            "restoration_pending": not existed,
        }
        if existed:
            entry["pre_attempt_sha256"] = digest(path)
            if checkpoint is not None:
                snapshot_path = checkpoint if checkpoint.is_file() else checkpoint / relative
                entry["checkpoint"] = str(snapshot_path.relative_to(root))
                entry["evidence"] = (
                    "pre_rebuild_checkpoint" if snapshot_path.is_file()
                    else "missing_pre_attempt_checkpoint"
                )
            else:
                entry["checkpoint"] = f".checkpoints/{self.checkpoint_id}/{relative}"
                snapshot = root / entry["checkpoint"]
                if snapshot.is_file():
                    entry["evidence"] = "pre_rebuild_checkpoint"
                else:
                    entry["evidence"] = "missing_pre_attempt_checkpoint"
        if relative in self.files:
            if existed and not self.files[relative].get("existed"):
                self.files[relative]["existed"] = True
                self.files[relative]["created_by_attempt"] = False
                self.files[relative]["pre_attempt_sha256"] = digest(path)
            if checkpoint is not None:
                self.files[relative].update({
                    "checkpoint": entry["checkpoint"],
                    "evidence": entry["evidence"],
                })
            return
        self.files[relative] = entry

    def record_write(self, path: Path, root: Path) -> None:
        """Mark the bytes this attempt wrote for conflict detection at Stop."""
        relative = path.relative_to(root).as_posix()
        if relative in _UNTRACKED:
            return
        if relative not in self.files:
            self.record(path, root)
        if path.is_file():
            # The hash is the evidence restore compares; it never needs a
            # copy of the attempt's bytes (restore reads the checkpoint).
            self.files[relative]["last_write_sha256"] = digest(path)
            self.files[relative]["last_write_deleted"] = False
            self.files[relative]["restoration_pending"] = False

    def record_deletion(self, path: Path, root: Path) -> None:
        """Mark that this attempt deleted a file it recorded (a stage wipe).

        Absence is then the attempt's last write: a file still absent at
        Stop restores its pre-attempt bytes from the checkpoint.
        """
        relative = path.relative_to(root).as_posix()
        if relative in _UNTRACKED or relative not in self.files or path.exists():
            return
        self.files[relative]["last_write_sha256"] = None
        self.files[relative]["last_write_deleted"] = True
        self.files[relative]["restoration_pending"] = False

    def record_stage_result(self, root: Path, filenames: set[str]) -> None:
        """Record what a completed stage left in its files: present bytes
        are the attempt's writes, and a recorded pre-existing file that is
        gone is the attempt's deletion."""
        for filename in sorted(filenames):
            path = root / filename
            if path.is_file():
                self.record_write(path, root)
            elif self.files.get(filename, {}).get("existed"):
                self.record_deletion(path, root)

    @staticmethod
    def stage_files(stage: str) -> set[str]:
        """A stage's declared outputs, output file and manifest."""
        from ..pipeline_checkpoint import STAGE_OUTPUTS
        from .stages import STAGE_MANIFEST_FILE, STAGE_OUTPUT_FILE, StageId

        stage_id = StageId(stage)
        filenames = set(STAGE_OUTPUTS.get(stage, []))
        filenames.update({
            "knowledge": ["knowledge_documents.json", "knowledge_embeddings.npy"],
            "deep_knowledge": ["knowledge_documents.json", "knowledge_embeddings.npy"],
        }.get(stage, []))
        filenames.update((STAGE_OUTPUT_FILE.get(stage_id), STAGE_MANIFEST_FILE.get(stage_id)))
        return {filename for filename in filenames if filename}

    def record_stage_outputs(self, root: Path, stage: str) -> None:
        """Capture the pre-attempt state of a stage's declared output allowlist."""
        for filename in self.stage_files(stage):
            self.record(root / filename, root)
        self.save(root)

    def save(self, root: Path) -> None:
        """Persist the manifest atomically for the same ownership rules after restart."""
        path = root / "rebuild_attempt.json"
        temp = root / "rebuild_attempt.json.tmp"
        temp.write_text(json.dumps({
            "attempt_id": self.attempt_id,
            "scope": self.scope,
            "checkpoint_id": self.checkpoint_id,
            "created_at": self.created_at,
            "files": self.files,
            "shared_store_evidence": self.shared_store_evidence,
            "run_ids": self.run_ids,
        }, indent=2), encoding="utf-8")
        temp.replace(path)

    @classmethod
    def load(cls, root: Path) -> RebuildAttempt | None:
        """Load a complete manifest, returning None for missing or corrupt evidence."""
        path = root / "rebuild_attempt.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            files = data["files"]
            run_ids = data.get("run_ids", {})
            if not isinstance(files, dict) or not all(
                isinstance(name, str)
                and name
                and not Path(name).is_absolute()
                and ".." not in Path(name).parts
                and isinstance(entry, dict)
                for name, entry in files.items()
            ):
                return None
            if not isinstance(run_ids, dict) or not all(
                isinstance(group, str) and isinstance(run_id, str)
                for group, run_id in run_ids.items()
            ):
                return None
            checkpoint_id = data["checkpoint_id"]
            return cls(
                attempt_id=data["attempt_id"], scope=data["scope"],
                checkpoint_id=checkpoint_id, created_at=data["created_at"],
                checkpoint_untrusted=not (
                    isinstance(checkpoint_id, str) and _CHECKPOINT_ID.fullmatch(checkpoint_id)
                ),
                files=files,
                shared_store_evidence=data.get("shared_store_evidence", []),
                run_ids=run_ids,
            )
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def restored_stages(self, restored: list[str]) -> list[str]:
        """Map restored outputs and manifests back to their declared stages."""
        from ..pipeline_checkpoint import STAGE_OUTPUTS
        from .stages import STAGE_MANIFEST_FILE, STAGE_OUTPUT_FILE

        stage_files: dict[str, set[str]] = {}
        for stage, filename in STAGE_MANIFEST_FILE.items():
            stage_files.setdefault(stage.value, set()).add(filename)
        for stage, filename in STAGE_OUTPUT_FILE.items():
            if filename:
                stage_files.setdefault(stage.value, set()).add(filename)
        for stage, filenames in STAGE_OUTPUTS.items():
            stage_files.setdefault(stage, set()).update(filenames)
        stage_files["knowledge"].update({"knowledge_documents.json", "knowledge_embeddings.npy"})
        stage_files["deep_knowledge"].update({"knowledge_documents.json", "knowledge_embeddings.npy"})
        return sorted({stage for stage, filenames in stage_files.items() if filenames.intersection(restored)})

    def _restoration_plan(
        self, root: Path,
    ) -> tuple[list[str], list[str], dict[str, Path | None], bool]:
        """Classify every file and return only actions justified by its evidence.

        Preview and restore both call this, so a preview never advertises an
        action restore would perform differently. A None action value means
        deletion of an attempt-created file. A Path value is that file's own
        pre-attempt checkpoint. Absence of a recorded write never authorizes
        a deletion or an overwrite.

        - Created by the attempt: its pre-attempt state is absence, which
          only the attempt's own checkpoint corroborates (the checkpoint
          exists and does not hold the file). Without that, the file is
          missing evidence. An absent file needs no action. A present one is
          removed only when its bytes are the attempt's last recorded write;
          any other bytes are a conflict.
        - Pre-existing: the pre-attempt bytes are the attempt's checkpoint
          copy. Without it, the file is missing evidence. A file already
          holding those bytes needs no action (a retry after an incomplete
          restore finds the first pass's work this way). A file holding the
          attempt's last recorded write is restored, and so is an absent
          file the attempt recorded deleting. Any other absence or bytes is
          a conflict.
        """
        if self.checkpoint_untrusted:
            checkpoint = root / ".checkpoints" / "untrusted-checkpoint-id"
            checkpoint_missing = bool(self.files)
        else:
            checkpoint = root / self.checkpoint_path
            checkpoint_missing = bool(self.files) and not checkpoint.is_dir()
        conflicts: list[str] = []
        missing: list[str] = []
        actions: dict[str, Path | None] = {}
        for relative, entry in self.files.items():
            current = root / relative
            snapshot = checkpoint / relative
            last_write = entry.get("last_write_sha256")
            has_recorded_write = isinstance(last_write, str) and bool(last_write)
            if entry.get("created_by_attempt") and not entry.get("existed"):
                if checkpoint_missing or snapshot.exists():
                    missing.append(relative)
                elif not current.exists():
                    continue
                elif (
                    has_recorded_write
                    and current.is_file()
                    and digest(current) == last_write
                ):
                    actions[relative] = None
                else:
                    conflicts.append(relative)
                continue

            snapshot_name = entry.get("checkpoint")
            recorded_snapshot = root / snapshot_name if isinstance(snapshot_name, str) else None
            if (
                checkpoint_missing
                or entry.get("evidence") == "missing_pre_attempt_checkpoint"
                or recorded_snapshot != snapshot
                or not snapshot.is_file()
            ):
                missing.append(relative)
                continue
            snapshot_digest = digest(snapshot)
            # The file changed between the checkpoint and the attempt's first
            # record of it: which bytes predate the attempt is ambiguous.
            pre_attempt = entry.get("pre_attempt_sha256")
            drifted = isinstance(pre_attempt, str) and pre_attempt != snapshot_digest
            if not current.is_file():
                # Absent: restorable only when deleting it was the attempt's
                # last recorded write. Otherwise another actor may have
                # deleted it, which only a conflict report can surface.
                if entry.get("last_write_deleted") and not current.exists() and not drifted:
                    actions[relative] = snapshot
                else:
                    conflicts.append(relative)
                continue
            current_digest = digest(current)
            if current_digest == snapshot_digest:
                continue
            if has_recorded_write and current_digest == last_write and not drifted:
                actions[relative] = snapshot
            else:
                # Changed without a matching attempt write, or drifted before
                # the attempt saw it: the bytes may be foreign work. Leave
                # them alone and report them.
                conflicts.append(relative)
        return conflicts, missing, actions, checkpoint_missing

    def preview(self, root: Path) -> dict[str, Any]:
        """Report the exact actions and conflicts restore would apply."""
        conflicts, missing, _actions, checkpoint_missing = self._restoration_plan(root)
        return {
            "attempt_id": self.attempt_id,
            "scope": self.scope,
            "checkpoint": self.checkpoint_path,
            "files": sorted(self.files),
            "conflicts": conflicts,
            "missing_checkpoint": checkpoint_missing,
            "missing_evidence": sorted(missing + self.shared_store_evidence),
        }

    def restore(self, root: Path) -> dict[str, Any]:
        """Apply only the preview's evidence-backed restoration actions.

        Each copy goes to a temporary file beside its target and replaces it
        atomically, so an interrupted copy (a full disk, an I/O error) leaves
        the file holding the attempt's bytes, still restorable on a retry.
        A failed copy or deletion is reported in ``restore_failures`` and
        makes the result incomplete; it is never raised.
        """
        conflicts, missing, actions, _checkpoint_missing = self._restoration_plan(root)
        restored: list[str] = []
        failures: list[str] = []
        for relative, source in actions.items():
            if relative in _UNTRACKED:
                continue
            current = root / relative
            try:
                if source is None:
                    current.unlink()
                else:
                    _replace_atomically(source, current)
            except OSError:
                failures.append(relative)
                continue
            restored.append(relative)
            # Kept in the manifest an incomplete restore retains, so the pass
            # that completes can mark every restored stage, not only its own.
            self.files[relative]["restored"] = True
        return {
            "restored": restored,
            "preserved_conflicts": conflicts,
            "missing_evidence": sorted(missing + self.shared_store_evidence),
            "restore_failures": sorted(failures),
            "complete": (
                not conflicts and not missing and not failures
                and not self.shared_store_evidence
            ),
        }


def _replace_atomically(source: Path, target: Path) -> None:
    """Copy ``source`` over ``target`` through a temporary sibling file."""
    temp = target.with_name(f".{target.name}.rollback-{uuid.uuid4().hex}.tmp")
    try:
        shutil.copy2(source, temp)
        os.replace(temp, target)
    finally:
        with contextlib.suppress(OSError):
            temp.unlink(missing_ok=True)


def digest(path: Path) -> str:
    """Hash file bytes for attempt-write and external-change comparison."""
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()
