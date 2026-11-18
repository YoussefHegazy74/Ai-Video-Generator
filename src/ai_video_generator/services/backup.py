"""Portable local backup, verification, and restore for job artifacts.

Responsibility: create hash-verified directory backups of a persisted job and
its optional web record/source upload, then restore safely into a separate root.
Workflow: operator CLI; never includes .env or unowned filesystem paths.
Inputs: storage root, job/web identifiers, target directory, dry-run/overwrite.
Outputs: backup directory with manifest.json and a restore summary.
Interacts with: job/scene artifacts, web-job manifests, and source uploads.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MANIFEST_NAME = "backup_manifest.json"
BACKUP_SCHEMA_VERSION = "1.0"


class BackupError(ValueError):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _safe_relative(path: Path) -> str:
    return path.as_posix().lstrip("./")


def _write_manifest(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )


@dataclass(frozen=True, slots=True)
class BackupVerification:
    valid: bool
    entries: int
    missing: tuple[str, ...]
    mismatched: tuple[str, ...]
    unsafe: tuple[str, ...]


def verify_backup(backup_dir: Path | str) -> BackupVerification:
    root = Path(backup_dir).expanduser().resolve()
    manifest_path = root / MANIFEST_NAME
    if not manifest_path.is_file():
        raise BackupError(f"backup manifest is missing: {manifest_path}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise BackupError("backup manifest is not readable JSON") from exc
    if manifest.get("schema_version") != BACKUP_SCHEMA_VERSION:
        raise BackupError("unsupported backup manifest schema")
    missing: list[str] = []
    mismatched: list[str] = []
    unsafe: list[str] = []
    entries = manifest.get("entries") or []
    for entry in entries:
        relative = str(entry.get("path") or "")
        candidate = (root / relative).resolve()
        try:
            candidate.relative_to(root)
        except ValueError:
            unsafe.append(relative)
            continue
        if not candidate.is_file():
            missing.append(relative)
            continue
        if candidate.stat().st_size != entry.get("size_bytes"):
            mismatched.append(relative)
            continue
        if _sha256(candidate) != entry.get("sha256"):
            mismatched.append(relative)
    return BackupVerification(
        valid=not missing and not mismatched and not unsafe,
        entries=len(entries),
        missing=tuple(missing),
        mismatched=tuple(mismatched),
        unsafe=tuple(unsafe),
    )


def create_backup(
    *,
    storage_root: Path | str,
    backup_dir: Path | str,
    job_id: str,
    web_job_id: str | None = None,
    include_source_upload: bool = True,
    include_workflow: bool = True,
    owner_id: str | None = None,
) -> dict[str, Any]:
    root = Path(storage_root).expanduser().resolve()
    destination = Path(backup_dir).expanduser().resolve()
    if destination.exists() and any(destination.iterdir()):
        raise BackupError("backup destination must be empty or absent")
    destination.mkdir(parents=True, exist_ok=True)
    sources: list[tuple[Path, str]] = []
    job_dir = root / "jobs" / job_id
    if not job_dir.is_dir():
        raise BackupError("job directory does not exist")
    for path in job_dir.rglob("*"):
        if path.is_file():
            sources.append((path, _safe_relative(Path("jobs") / job_id / path.relative_to(job_dir))))
    web_record: dict[str, Any] | None = None
    if web_job_id:
        record_path = root / "web" / "jobs" / f"{web_job_id}.json"
        if record_path.is_file():
            web_record = json.loads(record_path.read_text(encoding="utf-8"))
            record_owner = str(web_record.get("owner_id") or "local")
            if owner_id is not None and record_owner != owner_id:
                raise BackupError("job does not belong to this owner")
            sources.append(
                (
                    record_path,
                    _safe_relative(Path("web") / "jobs" / record_path.name),
                )
            )
            if include_source_upload:
                upload_id = (web_record.get("config") or {}).get("upload_id")
                upload_path = root / "uploads" / "web" / f"{upload_id}.pdf"
                if upload_id and upload_path.is_file():
                    sources.append(
                        (
                            upload_path,
                            _safe_relative(Path("uploads") / "web" / upload_path.name),
                        )
                    )
            if include_workflow and web_record.get("workflow_dir"):
                workflow_dir = Path(str(web_record["workflow_dir"])).resolve()
                try:
                    workflow_relative = workflow_dir.relative_to(root)
                except ValueError:
                    workflow_relative = None
                if workflow_relative is not None and workflow_dir.is_dir():
                    for path in workflow_dir.rglob("*"):
                        if path.is_file():
                            sources.append(
                                (
                                    path,
                                    _safe_relative(
                                        workflow_relative / path.relative_to(workflow_dir)
                                    ),
                                )
                            )
    entries = []
    for source, relative in sources:
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        entries.append(
            {
                "path": relative,
                "size_bytes": target.stat().st_size,
                "sha256": _sha256(target),
            }
        )
    manifest_owner = owner_id
    if web_record is not None:
        manifest_owner = str(web_record.get("owner_id") or "local")
    manifest = {
        "schema_version": BACKUP_SCHEMA_VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "job_id": job_id,
        "web_job_id": web_job_id,
        "owner_id": manifest_owner or "local",
        "entries": entries,
        "notes": [
            "Backup contains only the selected job, optional web record, optional source upload, and optional PDF workflow review artifacts.",
            "Environment files and credentials are never included.",
        ],
    }
    _write_manifest(destination / MANIFEST_NAME, manifest)
    return manifest


def restore_backup(
    *,
    backup_dir: Path | str,
    target_storage_root: Path | str,
    dry_run: bool = True,
    overwrite: bool = False,
    owner_id: str | None = None,
) -> dict[str, Any]:
    source = Path(backup_dir).expanduser().resolve()
    target = Path(target_storage_root).expanduser().resolve()
    verification = verify_backup(source)
    if not verification.valid:
        raise BackupError(
            "backup failed integrity verification: "
            f"missing={list(verification.missing)}, "
            f"mismatched={list(verification.mismatched)}, "
            f"unsafe={list(verification.unsafe)}"
        )
    manifest = json.loads((source / MANIFEST_NAME).read_text(encoding="utf-8"))
    manifest_owner = str(manifest.get("owner_id") or "local")
    if owner_id is not None and manifest_owner != owner_id:
        raise BackupError("backup does not belong to this owner")
    # Restore must never overwrite a web record owned by another account, even
    # when overwrite=True was requested for ordinary file conflicts.
    web_job_id = manifest.get("web_job_id")
    if web_job_id:
        existing_path = target / "web" / "jobs" / f"{web_job_id}.json"
        if existing_path.is_file():
            try:
                existing = json.loads(existing_path.read_text(encoding="utf-8"))
            except Exception:
                existing = {}
            existing_owner = str(existing.get("owner_id") or "local")
            if existing_owner != manifest_owner:
                raise BackupError(
                    "restore would overwrite a job owned by another user"
                )
    conflicts = [
        entry["path"]
        for entry in manifest.get("entries") or []
        if (target / entry["path"]).exists()
    ]
    if conflicts and not overwrite and not dry_run:
        raise BackupError(
            "restore target already contains files: " + ", ".join(conflicts[:10])
        )
    restored: list[str] = []
    if not dry_run:
        for entry in manifest.get("entries") or []:
            relative = entry["path"]
            source_path = (source / relative).resolve()
            destination = (target / relative).resolve()
            try:
                destination.relative_to(target)
            except ValueError as exc:
                raise BackupError("restore path escapes target root") from exc
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists() and not overwrite:
                continue
            shutil.copy2(source_path, destination)
            restored.append(relative)
    return {
        "valid": verification.valid,
        "job_id": manifest.get("job_id"),
        "web_job_id": manifest.get("web_job_id"),
        "entries": verification.entries,
        "conflicts": conflicts,
        "dry_run": dry_run,
        "restored": restored,
    }


__all__ = [
    "BACKUP_SCHEMA_VERSION",
    "BackupError",
    "BackupVerification",
    "MANIFEST_NAME",
    "create_backup",
    "restore_backup",
    "verify_backup",
]
