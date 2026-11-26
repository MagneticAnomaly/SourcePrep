"""Durable file ownership for an explicit rebuild Stop operation."""
from __future__ import annotations

import contextlib
import functools
import hashlib
import json
import os
import re
import shutil
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypeVar

_F = TypeVar("_F", bound=Callable[..., Any])


def _locked(method: _F) -> _F:
    """Run a method under the attempt's own lock (review round 3, (a))."""

    @functools.wraps(method)
    def wrapper(self: RebuildAttempt, *args: Any, **kwargs: Any) -> Any:
        with self._lock:
            return method(self, *args, **kwargs)

    return wrapper  # type: ignore[return-value]

# Runtime metadata and the manifest itself are never attempt outputs.
_UNTRACKED = frozenset({"pipeline_run_metadata.json", "rebuild_attempt.json"})


def _untracked(relative: str) -> bool:
    """Files an attempt never records, restores or reports.

    ``*.signal`` files (atlas_updated.signal) are change notifications that
    readers compare by mtime, not data: restoring an older one would hide
    the restored outputs from them, and any stage may touch one (the rules
    worker writes the atlas signal). A rollback writes a fresh signal
    instead.
    """
    return relative in _UNTRACKED or relative.endswith(".signal")
# The only checkpoint ids create() writes. A manifest naming anything else
# (another checkpoint, a path outside the index) has no trusted evidence.
_CHECKPOINT_ID = re.compile(r"pre_rebuild_[0-9a-f]{32}")


@dataclass(frozen=True)
class _Observation:
    """A file's state, read without the attempt's lock."""

    relative: str
    present: bool
    exists: bool
    sha256: str | None
    snapshot: str
    snapshot_present: bool


@dataclass
class RebuildAttempt:
    attempt_id: str
    scope: str
    checkpoint_id: str
    created_at: float = field(default_factory=time.time)
    files: dict[str, dict[str, Any]] = field(default_factory=dict)
    shared_store_evidence: list[str] = field(default_factory=list)
    # Stages whose derived store (SQLite rows) the rebuild's setup cleared
    # without a snapshot. Their manifests are never restored: left absent,
    # the stages re-run and rebuild the rows (review round 2, finding 2).
    rerun_stages: list[str] = field(default_factory=list)
    # Each stage the attempt dispatched: "dispatched" until its completion
    # is recorded ("completed"), or until a confirmation records what the
    # interrupted stage left ("stopped"). Persisted, so a restart keeps it.
    stage_progress: dict[str, str] = field(default_factory=dict)
    # Journal run IDs by group. Hydration uses these, not the barrier alone,
    # to decide whether a paused run belongs to this attempt.
    run_ids: dict[str, str] = field(default_factory=dict)
    # Set by load() for a checkpoint_id create() could not have written:
    # nothing is read from it and every file is missing evidence.
    checkpoint_untrusted: bool = field(default=False, compare=False, repr=False)
    # Dispatch, completion and worker-exit threads record into the attempt
    # while a preview or a confirmation reads it: every mutation and every
    # snapshot takes this lock. Reentrant, as the recorders call each other.
    _lock: threading.RLock = field(
        default_factory=threading.RLock, init=False, compare=False, repr=False,
    )
    # save() serializes a snapshot under _lock and writes it outside, in
    # order: a later snapshot is never overwritten by an earlier one.
    _write_lock: threading.Lock = field(
        default_factory=threading.Lock, init=False, compare=False, repr=False,
    )
    _save_seq: int = field(default=0, init=False, compare=False, repr=False)
    _written_seq: int = field(default=0, init=False, compare=False, repr=False)

    @classmethod
    def create(cls, scope: str) -> RebuildAttempt:
        return cls(uuid.uuid4().hex, scope, f"pre_rebuild_{uuid.uuid4().hex}")

    @property
    def checkpoint_path(self) -> str:
        return f".checkpoints/{self.checkpoint_id}"

    @_locked
    def bind_run(self, group: str, run_id: str | None) -> bool:
        """Records a durable run identity when the journal assigns one."""
        if not run_id or self.run_ids.get(group) == run_id:
            return False
        self.run_ids[group] = run_id
        return True

    def owns_run(self, group: str, run_id: str | None) -> bool:
        """Whether a persisted journal identity belongs to this attempt."""
        return bool(run_id) and self.run_ids.get(group) == run_id

    # File I/O and hashing happen outside _lock (review round 4, item 2):
    # each recorder observes the files first, then takes the lock only to
    # commit the observation to the in-memory manifest.

    def _observe(self, path: Path, root: Path, checkpoint: Path | None = None) -> _Observation:
        relative = path.relative_to(root).as_posix()
        present = path.is_file()
        if checkpoint is not None:
            snapshot = checkpoint if checkpoint.is_file() else checkpoint / relative
        else:
            snapshot = root / ".checkpoints" / self.checkpoint_id / relative
        return _Observation(
            relative=relative,
            present=present,
            exists=present or path.exists(),
            sha256=digest(path) if present else None,
            snapshot=str(snapshot.relative_to(root)) if snapshot.is_relative_to(root) else "",
            snapshot_present=snapshot.is_file() if present else False,
        )

    def _commit_record(self, obs: _Observation, explicit_checkpoint: bool) -> None:
        """Under _lock: the first record of a file is its pre-attempt state."""
        relative = obs.relative
        entry: dict[str, Any] = {
            "existed": obs.present,
            "created_by_attempt": not obs.present,
            "checkpoint": None,
            "attempt_backup": None,
            "last_write_sha256": None,
            "pre_attempt_sha256": obs.sha256,
            "restoration_pending": not obs.present,
        }
        if obs.present:
            entry["checkpoint"] = obs.snapshot
            entry["evidence"] = (
                "pre_rebuild_checkpoint" if obs.snapshot_present
                else "missing_pre_attempt_checkpoint"
            )
        current = self.files.get(relative)
        if current is None:
            self.files[relative] = entry
            return
        if not explicit_checkpoint:
            return
        if obs.present and not current.get("existed"):
            current["existed"] = True
            current["created_by_attempt"] = False
            current["pre_attempt_sha256"] = obs.sha256
        current.update({"checkpoint": entry["checkpoint"], "evidence": entry.get("evidence")})

    def _commit_write(self, obs: _Observation) -> None:
        """Under _lock: the observed bytes (or absence) are the attempt's."""
        if obs.relative not in self.files:
            self._commit_record(obs, explicit_checkpoint=False)
        entry = self.files[obs.relative]
        if obs.present:
            entry["last_write_sha256"] = obs.sha256
            entry["last_write_deleted"] = False
            entry["restoration_pending"] = False
        elif entry.get("existed") and not obs.exists:
            entry["last_write_sha256"] = None
            entry["last_write_deleted"] = True
            entry["restoration_pending"] = False

    def record(self, path: Path, root: Path, *, checkpoint: Path | None = None) -> None:
        """Capture pre-attempt bytes or record an attempt-created file.

        Only files beneath the index root are eligible. An attempt never
        restores from a checkpoint outside its own namespace. The first
        record is the pre-attempt observation: a later stage that records
        the same file (deepening records enrichment's manifest) sees the
        attempt's own bytes, not pre-attempt ones.
        """
        relative = path.relative_to(root).as_posix()
        if _untracked(relative):
            return
        with self._lock:
            if relative in self.files and checkpoint is None:
                return
        obs = self._observe(path, root, checkpoint)
        with self._lock:
            self._commit_record(obs, explicit_checkpoint=checkpoint is not None)

    def record_write(self, path: Path, root: Path) -> None:
        """Mark the bytes this attempt wrote for conflict detection at Stop."""
        relative = path.relative_to(root).as_posix()
        if _untracked(relative) or not path.is_file():
            return
        obs = self._observe(path, root)
        with self._lock:
            self._commit_write(obs)

    def record_deletion(self, path: Path, root: Path) -> None:
        """Mark that this attempt deleted a file it recorded (a stage wipe).

        Absence is then the attempt's last write: a file still absent at
        Stop restores its pre-attempt bytes from the checkpoint.
        """
        relative = path.relative_to(root).as_posix()
        if _untracked(relative) or path.exists():
            return
        with self._lock:
            entry = self.files.get(relative)
            if entry is None or path.exists():
                return
            entry["last_write_sha256"] = None
            entry["last_write_deleted"] = True
            entry["restoration_pending"] = False

    def _observe_stage(self, root: Path, filenames: set[str]) -> list[_Observation]:
        return [
            self._observe(root / filename, root)
            for filename in sorted(filenames) if not _untracked(filename)
        ]

    def record_stage_result(self, root: Path, filenames: set[str]) -> None:
        """Record what a completed stage left in its files: present bytes
        are the attempt's writes, and a recorded pre-existing file that is
        gone is the attempt's deletion."""
        observations = self._observe_stage(root, filenames)
        with self._lock:
            for obs in observations:
                if obs.present or obs.relative in self.files:
                    self._commit_write(obs)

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

    @_locked
    def mark_store_cleared(self, stage: str, evidence: str) -> None:
        """Record that the rebuild cleared ``stage``'s rows with no snapshot."""
        if evidence not in self.shared_store_evidence:
            self.shared_store_evidence.append(evidence)
        if stage not in self.rerun_stages:
            self.rerun_stages.append(stage)

    def _snapshot(self) -> tuple[dict[str, dict[str, Any]], list[str], list[str]]:
        """Copies of the files, shared-store evidence and rerun stages, taken
        under the lock, for a plan computed without holding it."""
        with self._lock:
            return (
                {relative: dict(entry) for relative, entry in self.files.items()},
                list(self.shared_store_evidence),
                list(self.rerun_stages),
            )

    def _rerun_manifests(self, rerun_stages: list[str] | None = None) -> set[str]:
        from .stages import STAGE_MANIFEST_FILE, StageId

        names = set()
        for stage in self.rerun_stages if rerun_stages is None else rerun_stages:
            try:
                name = STAGE_MANIFEST_FILE.get(StageId(stage))
            except ValueError:
                continue
            if name:
                names.add(name)
        return names

    def record_stage_outputs(self, root: Path, stage: str) -> None:
        """Capture the pre-attempt state of a stage's declared output allowlist
        as the attempt dispatches it."""
        with self._lock:
            unrecorded = {
                filename for filename in self.stage_files(stage) if filename not in self.files
            }
        observations = self._observe_stage(root, unrecorded)
        with self._lock:
            for obs in observations:
                self._commit_record(obs, explicit_checkpoint=False)
            self.stage_progress[stage] = "dispatched"
        self.save(root)

    @_locked
    def mark_stage_completed(self, stage: str) -> None:
        self.stage_progress[stage] = "completed"

    @_locked
    def interrupted_stages(self) -> list[str]:
        """Stages dispatched but neither completed nor recorded at a Stop."""
        return sorted(
            stage for stage, state in self.stage_progress.items() if state == "dispatched"
        )

    @_locked
    def mark_stage_stopped(self, stage: str) -> None:
        self.stage_progress[stage] = "stopped"

    def record_stage_exit(self, root: Path, stage: str, filenames: set[str]) -> bool:
        """The attempt's own worker for ``stage`` has exited: what it left in
        the stage's files is the attempt's last write, and the stage is
        frozen ("stopped"). Only a stage still "dispatched" is recorded;
        once frozen, any later change to its files is foreign (review
        round 3, finding 1). The files are hashed outside the lock and the
        result committed only if the stage is still "dispatched" then: a
        freeze in between (another run admitted) wins."""
        with self._lock:
            if self.stage_progress.get(stage) != "dispatched":
                return False
        observations = self._observe_stage(root, filenames)
        with self._lock:
            if self.stage_progress.get(stage) != "dispatched":
                return False
            for obs in observations:
                if obs.present or obs.relative in self.files:
                    self._commit_write(obs)
            self.stage_progress[stage] = "stopped"
        return True

    @_locked
    def stop_dispatched_stages(self) -> bool:
        """A run outside the attempt was admitted: freeze every stage still
        "dispatched" without recording anything, so nothing written from
        now on can be attributed to the attempt."""
        changed = False
        for stage, state in self.stage_progress.items():
            if state == "dispatched":
                self.stage_progress[stage] = "stopped"
                changed = True
        return changed

    def save(self, root: Path) -> None:
        """Persist the manifest atomically for the same ownership rules after restart.

        The snapshot is serialized under _lock and written outside it (a
        temporary file, then os.replace). Writes are ordered by a sequence
        number taken with the snapshot: a later snapshot already on disk is
        never overwritten by an earlier one.
        """
        with self._lock:
            self._save_seq += 1
            sequence = self._save_seq
            payload = json.dumps({
                "attempt_id": self.attempt_id,
                "scope": self.scope,
                "checkpoint_id": self.checkpoint_id,
                "created_at": self.created_at,
                "files": self.files,
                "shared_store_evidence": self.shared_store_evidence,
                "rerun_stages": self.rerun_stages,
                "stage_progress": self.stage_progress,
                "run_ids": self.run_ids,
            }, indent=2)
        with self._write_lock:
            if sequence <= self._written_seq:
                return
            path = root / "rebuild_attempt.json"
            temp = root / f"rebuild_attempt.json.{uuid.uuid4().hex}.tmp"
            try:
                temp.write_text(payload, encoding="utf-8")
                os.replace(temp, path)
            finally:
                with contextlib.suppress(OSError):
                    temp.unlink(missing_ok=True)
            self._written_seq = sequence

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
            evidence = data.get("shared_store_evidence", [])
            rerun_stages = data.get("rerun_stages")
            if rerun_stages is None:
                # A manifest from before rerun_stages: its evidence says which.
                rerun_stages = [
                    stage for stage in ("concepts", "antibodies")
                    if any(str(item).startswith(f"{stage}:") for item in evidence)
                ]
            if not isinstance(rerun_stages, list) or not all(
                isinstance(stage, str) for stage in rerun_stages
            ):
                return None
            stage_progress = data.get("stage_progress", {})
            if not isinstance(stage_progress, dict) or not all(
                isinstance(stage, str) and isinstance(state, str)
                for stage, state in stage_progress.items()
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
                shared_store_evidence=evidence,
                rerun_stages=rerun_stages,
                stage_progress=stage_progress,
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
        self, root: Path, in_flight_files: frozenset[str] = frozenset(),
    ) -> tuple[list[str], list[str], dict[str, Path | None], bool, list[str]]:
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

        ``in_flight_files`` are the files of stages whose attempt worker is
        still running (a preview of an active Stop). The confirmation will
        record them when that worker exits, so they are classified as if it
        had exited now; one the confirmation would then restore or remove
        is reported in the last returned list (``in_flight``), not acted on.
        Without it, preview and confirmation compute the same plan.
        """
        files, _evidence, rerun_stages = self._snapshot()
        if self.checkpoint_untrusted:
            checkpoint = root / ".checkpoints" / "untrusted-checkpoint-id"
            checkpoint_missing = bool(files)
        else:
            checkpoint = root / self.checkpoint_path
            checkpoint_missing = bool(files) and not checkpoint.is_dir()
        conflicts: list[str] = []
        missing: list[str] = []
        actions: dict[str, Path | None] = {}
        rerun_manifests = self._rerun_manifests(rerun_stages)
        for relative, entry in files.items():
            if relative in rerun_manifests:
                continue
            if relative in in_flight_files:
                entry = _as_recorded_at_exit(entry, root / relative)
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
        for relative in sorted(rerun_manifests):
            # A cleared store's manifest describes rows that no longer exist:
            # removed when it holds the pre-attempt bytes or the attempt's
            # write, so the stage re-runs. Never restored. Other bytes are
            # another actor's: a conflict.
            current = root / relative
            if not current.exists():
                continue
            entry = files.get(relative, {})
            snapshot = checkpoint / relative
            current_digest = digest(current) if current.is_file() else None
            if current_digest is not None and (
                current_digest == entry.get("last_write_sha256")
                or (not self.checkpoint_untrusted and snapshot.is_file()
                    and current_digest == digest(snapshot))
            ):
                actions[relative] = None
            else:
                conflicts.append(relative)
        in_flight = sorted(relative for relative in actions if relative in in_flight_files)
        for relative in in_flight:
            del actions[relative]
        return conflicts, missing, actions, checkpoint_missing, in_flight

    def preview(
        self, root: Path, in_flight_files: frozenset[str] = frozenset(),
    ) -> dict[str, Any]:
        """Report the exact actions and conflicts restore would apply.

        ``in_flight`` lists the running stage's files that the confirmation
        restores once that stage's worker has stopped (an active Stop).
        """
        conflicts, missing, actions, checkpoint_missing, in_flight = self._restoration_plan(
            root, in_flight_files,
        )
        files, evidence, rerun_stages = self._snapshot()
        rerun_manifests = self._rerun_manifests(rerun_stages)
        return {
            # Exactly what a confirmation restores now (a cleared store's
            # manifest it removes is reported through rerun_stages instead).
            "to_restore": sorted(relative for relative in actions if relative not in rerun_manifests),
            "in_flight": in_flight,
            "attempt_id": self.attempt_id,
            "scope": self.scope,
            "checkpoint": self.checkpoint_path,
            "files": sorted(files),
            "conflicts": conflicts,
            "missing_checkpoint": checkpoint_missing,
            "missing_evidence": sorted(missing + evidence),
            "rerun_stages": sorted(rerun_stages),
        }

    def restore(self, root: Path) -> dict[str, Any]:
        """Apply only the preview's evidence-backed restoration actions.

        Each copy goes to a temporary file beside its target and replaces it
        atomically, so an interrupted copy (a full disk, an I/O error) leaves
        the file holding the attempt's bytes, still restorable on a retry.
        A failed copy or deletion is reported in ``restore_failures`` and
        makes the result incomplete; it is never raised.
        """
        conflicts, missing, actions, _checkpoint_missing, _in_flight = self._restoration_plan(root)
        _files, evidence, rerun_stages = self._snapshot()
        rerun_manifests = self._rerun_manifests(rerun_stages)
        restored: list[str] = []
        failures: list[str] = []
        for relative, source in actions.items():
            if _untracked(relative):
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
            if relative in rerun_manifests:
                # Removed so its stage re-runs; never reported as restored.
                continue
            restored.append(relative)
            # Kept in the manifest an incomplete restore retains, so the pass
            # that completes can mark every restored stage, not only its own.
            with self._lock:
                self.files[relative]["restored"] = True
        return {
            "restored": restored,
            "preserved_conflicts": conflicts,
            "missing_evidence": sorted(missing + evidence),
            "restore_failures": sorted(failures),
            "rerun_stages": sorted(rerun_stages),
            "complete": not conflicts and not missing and not failures and not evidence,
        }


def _as_recorded_at_exit(entry: dict[str, Any], current: Path) -> dict[str, Any]:
    """An entry as record_stage_result would leave it if the file's stage
    worker exited now: present bytes are the last write; a recorded
    pre-existing file now absent is the attempt's deletion."""
    simulated = dict(entry)
    if current.is_file():
        simulated.update(last_write_sha256=digest(current), last_write_deleted=False)
    elif entry.get("existed") and not current.exists():
        simulated.update(last_write_sha256=None, last_write_deleted=True)
    return simulated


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
