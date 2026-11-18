"""Safe retention reporting and cleanup for uploaded source PDFs."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any


def inspect_uploads(storage_root: Path | str) -> list[dict[str, Any]]:
    root = Path(storage_root).expanduser().resolve()
    uploads = root / "uploads" / "web"
    if not uploads.is_dir():
        return []
    referenced: set[str] = set()
    for record_path in (root / "web" / "jobs").glob("*.json"):
        try:
            record = json.loads(record_path.read_text(encoding="utf-8"))
        except Exception:
            continue
        upload_id = (record.get("config") or {}).get("upload_id")
        if upload_id:
            referenced.add(str(upload_id))
    now = time.time()
    entries = []
    for path in sorted(uploads.glob("*.pdf")):
        stat = path.stat()
        entries.append(
            {
                "upload_id": path.stem,
                "path": str(path),
                "size_bytes": stat.st_size,
                "age_seconds": max(0.0, now - stat.st_mtime),
                "referenced": path.stem in referenced,
            }
        )
    return entries


def cleanup_uploads(
    storage_root: Path | str,
    *,
    max_age_days: float = 30.0,
    dry_run: bool = True,
    min_age_seconds: float = 3600.0,
) -> dict[str, Any]:
    entries = inspect_uploads(storage_root)
    threshold = max(0.0, float(max_age_days)) * 86400.0
    candidates = [
        entry
        for entry in entries
        if not entry["referenced"]
        and entry["age_seconds"] >= min_age_seconds
        and entry["age_seconds"] >= threshold
    ]
    deleted = []
    if not dry_run:
        for entry in candidates:
            try:
                Path(entry["path"]).unlink()
            except OSError as exc:
                deleted.append({"upload_id": entry["upload_id"], "deleted": False, "error": str(exc)})
            else:
                deleted.append({"upload_id": entry["upload_id"], "deleted": True, "bytes": entry["size_bytes"]})
    return {
        "uploads": len(entries),
        "total_bytes": sum(entry["size_bytes"] for entry in entries),
        "referenced": sum(1 for entry in entries if entry["referenced"]),
        "candidates": candidates,
        "candidate_bytes": sum(entry["size_bytes"] for entry in candidates),
        "dry_run": dry_run,
        "deleted": deleted,
        "deleted_bytes": sum(item.get("bytes", 0) for item in deleted if item.get("deleted")),
    }


__all__ = ["cleanup_uploads", "inspect_uploads"]
