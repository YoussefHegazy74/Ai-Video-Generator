"""Safe migration of legacy single-user web records to explicit ownership.

Responsibility: inventory jobs/uploads whose owner is implicit (legacy
single-user data), optionally assign them to one explicit owner, and create a
verified backup before changing anything.
Workflow: operator CLI after upgrading a local deployment; dry-run first.
Inputs: storage root, target owner ID, optional record selection, backup dir.
Outputs: a migration plan or applied summary with conflict detection.
Interacts with: web-job manifests, upload ownership sidecars, backup tooling.

Defaults are non-destructive: planning is read-only, and apply requires an
explicit flag. Existing records owned by a different user are never overwritten.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MIGRATION_SCHEMA_VERSION = "1.0"
_OWNER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_WEB_JOB_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_UPLOAD_RE = re.compile(r"^[a-f0-9]{32}$")


class OwnershipMigrationError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class OwnershipMigrationPlan:
    target_owner: str
    legacy_jobs: tuple[str, ...]
    owned_jobs: tuple[str, ...]
    conflicting_jobs: dict[str, str]
    legacy_uploads: tuple[str, ...]
    missing_upload_sidecars: tuple[str, ...]
    owned_uploads: tuple[str, ...]
    conflicting_uploads: dict[str, str]
    backup_dir: Path | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": MIGRATION_SCHEMA_VERSION,
            "target_owner": self.target_owner,
            "legacy_jobs": list(self.legacy_jobs),
            "owned_jobs": list(self.owned_jobs),
            "conflicting_jobs": dict(self.conflicting_jobs),
            "legacy_uploads": list(self.legacy_uploads),
            "missing_upload_sidecars": list(self.missing_upload_sidecars),
            "owned_uploads": list(self.owned_uploads),
            "conflicting_uploads": dict(self.conflicting_uploads),
            "backup_dir": str(self.backup_dir) if self.backup_dir else None,
        }


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _validate_owner(owner: str) -> str:
    value = str(owner or "").strip()
    if not _OWNER_RE.fullmatch(value):
        raise OwnershipMigrationError(
            "owner must be 1-64 letters, digits, dots, underscores, or hyphens"
        )
    return value


def _read_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise OwnershipMigrationError(f"record is not readable JSON: {path.name}") from exc
    if not isinstance(payload, dict):
        raise OwnershipMigrationError(f"record must be a JSON object: {path.name}")
    return payload


def plan_ownership_migration(
    storage_root: Path | str,
    *,
    target_owner: str,
    web_job_ids: set[str] | None = None,
    include_uploads: bool = True,
) -> OwnershipMigrationPlan:
    root = Path(storage_root).expanduser().resolve()
    owner = _validate_owner(target_owner)
    jobs_dir = root / "web" / "jobs"
    uploads_dir = root / "uploads" / "web"
    legacy_jobs: list[str] = []
    owned_jobs: list[str] = []
    conflicts: dict[str, str] = {}
    referenced_uploads: set[str] = set()

    if jobs_dir.is_dir():
        for path in sorted(jobs_dir.glob("*.json")):
            if not _WEB_JOB_RE.fullmatch(path.stem):
                continue
            if web_job_ids is not None and path.stem not in web_job_ids:
                continue
            record = _read_json(path)
            upload_id = str((record.get("config") or {}).get("upload_id") or "")
            if _UPLOAD_RE.fullmatch(upload_id):
                referenced_uploads.add(upload_id)
            existing = str(record.get("owner_id") or "").strip()
            if not existing:
                legacy_jobs.append(path.stem)
            elif existing == owner:
                owned_jobs.append(path.stem)
            else:
                conflicts[path.stem] = existing

    legacy_uploads: list[str] = []
    missing_sidecars: list[str] = []
    seen_uploads: set[str] = set()
    owned_uploads: list[str] = []
    upload_conflicts: dict[str, str] = {}
    if include_uploads and uploads_dir.is_dir():
        for path in sorted(uploads_dir.glob("*.json")):
            if not _UPLOAD_RE.fullmatch(path.stem):
                continue
            if web_job_ids is not None and path.stem not in referenced_uploads:
                continue
            record = _read_json(path)
            seen_uploads.add(path.stem)
            existing = str(record.get("owner_id") or "").strip()
            if not existing:
                legacy_uploads.append(path.stem)
            elif existing == owner:
                owned_uploads.append(path.stem)
            else:
                upload_conflicts[path.stem] = existing
    if include_uploads:
        # Old single-user uploads predate ownership sidecars. Only migrate a
        # sidecar-less PDF when a selected legacy job references it; orphaned
        # PDFs are left untouched so migration never assigns arbitrary files.
        for upload_id in sorted(referenced_uploads - seen_uploads):
            if (uploads_dir / f"{upload_id}.pdf").is_file():
                missing_sidecars.append(upload_id)

    return OwnershipMigrationPlan(
        target_owner=owner,
        legacy_jobs=tuple(legacy_jobs),
        owned_jobs=tuple(owned_jobs),
        conflicting_jobs=conflicts,
        legacy_uploads=tuple(legacy_uploads),
        missing_upload_sidecars=tuple(missing_sidecars),
        owned_uploads=tuple(owned_uploads),
        conflicting_uploads=upload_conflicts,
    )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _backup_records(
    root: Path,
    plan: OwnershipMigrationPlan,
    backup_dir: Path,
) -> Path:
    if backup_dir.exists() and any(backup_dir.iterdir()):
        raise OwnershipMigrationError("backup directory must be absent or empty")
    backup_dir.mkdir(parents=True, exist_ok=True)
    entries: list[dict[str, Any]] = []
    paths: list[tuple[Path, Path]] = []
    for job_id in plan.legacy_jobs:
        paths.append(
            (
                root / "web" / "jobs" / f"{job_id}.json",
                backup_dir / "web" / "jobs" / f"{job_id}.json",
            )
        )
    for upload_id in plan.legacy_uploads:
        paths.append(
            (
                root / "uploads" / "web" / f"{upload_id}.json",
                backup_dir / "uploads" / "web" / f"{upload_id}.json",
            )
        )
    for source, target in paths:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        entries.append(
            {
                "path": target.relative_to(backup_dir).as_posix(),
                "size_bytes": target.stat().st_size,
                "sha256": _sha256(target),
            }
        )
    missing_inventory = []
    for upload_id in plan.missing_upload_sidecars:
        pdf = root / "uploads" / "web" / f"{upload_id}.pdf"
        if pdf.is_file():
            missing_inventory.append(
                {
                    "upload_id": upload_id,
                    "pdf_sha256": _sha256(pdf),
                    "sidecar_missing": True,
                }
            )
    manifest = {
        "schema_version": MIGRATION_SCHEMA_VERSION,
        "created_at": _utc_now(),
        "target_owner": plan.target_owner,
        "entries": entries,
        "missing_sidecars": missing_inventory,
        "notes": [
            "Backup contains only legacy job records and upload ownership sidecars.",
            "No PDFs, videos, environment files, or credentials are included.",
        ],
    }
    (backup_dir / "migration_backup_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return backup_dir


def verify_migration_backup(backup_dir: Path | str) -> bool:
    root = Path(backup_dir).expanduser().resolve()
    manifest_path = root / "migration_backup_manifest.json"
    if not manifest_path.is_file():
        raise OwnershipMigrationError("migration backup manifest is missing")
    manifest = _read_json(manifest_path)
    for entry in manifest.get("entries") or []:
        path = (root / str(entry.get("path") or "")).resolve()
        try:
            path.relative_to(root)
        except ValueError as exc:
            raise OwnershipMigrationError(
                "migration backup contains an unsafe path"
            ) from exc
        if not path.is_file():
            return False
        if path.stat().st_size != entry.get("size_bytes"):
            return False
        if _sha256(path) != entry.get("sha256"):
            return False
    return True


def apply_ownership_migration(
    storage_root: Path | str,
    *,
    target_owner: str,
    web_job_ids: set[str] | None = None,
    include_uploads: bool = True,
    dry_run: bool = True,
    backup_dir: Path | str | None = None,
) -> dict[str, Any]:
    root = Path(storage_root).expanduser().resolve()
    plan = plan_ownership_migration(
        root,
        target_owner=target_owner,
        web_job_ids=web_job_ids,
        include_uploads=include_uploads,
    )
    destination = (
        Path(backup_dir).expanduser().resolve()
        if backup_dir is not None
        else root
        / "backups"
        / f"ownership-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}"
    )
    if dry_run:
        return {
            **plan.to_dict(),
            "dry_run": True,
            "applied": False,
            "planned_backup_dir": str(destination),
        }
    if plan.conflicting_jobs or plan.conflicting_uploads:
        raise OwnershipMigrationError(
            "migration refused because records belong to another owner: "
            + ", ".join(
                sorted(
                    list(plan.conflicting_jobs) + list(plan.conflicting_uploads)
                )
            )[:1000]
        )
    backup = _backup_records(root, plan, destination)
    if not verify_migration_backup(backup):
        raise OwnershipMigrationError("migration backup failed verification")
    updated_jobs: list[str] = []
    updated_uploads: list[str] = []
    for job_id in plan.legacy_jobs:
        path = root / "web" / "jobs" / f"{job_id}.json"
        record = _read_json(path)
        record["owner_id"] = plan.target_owner
        record["updated_at"] = _utc_now()
        temporary = path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(record, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, path)
        updated_jobs.append(job_id)
    for upload_id in plan.legacy_uploads:
        path = root / "uploads" / "web" / f"{upload_id}.json"
        record = _read_json(path)
        record["owner_id"] = plan.target_owner
        temporary = path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(record, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, path)
        updated_uploads.append(upload_id)
    for upload_id in plan.missing_upload_sidecars:
        path = root / "uploads" / "web" / f"{upload_id}.json"
        record = {
            "schema_version": "1.0",
            "upload_id": upload_id,
            "owner_id": plan.target_owner,
            "filename": f"{upload_id}.pdf",
            "created_at": _utc_now(),
            "migrated_sidecar": True,
        }
        temporary = path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(record, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        os.replace(temporary, path)
        updated_uploads.append(upload_id)
    return {
        **plan.to_dict(),
        "dry_run": False,
        "applied": True,
        "backup_dir": str(backup),
        "updated_jobs": updated_jobs,
        "updated_uploads": updated_uploads,
    }


__all__ = [
    "MIGRATION_SCHEMA_VERSION",
    "OwnershipMigrationError",
    "OwnershipMigrationPlan",
    "apply_ownership_migration",
    "plan_ownership_migration",
    "verify_migration_backup",
]
