"""Inspection and safe cleanup of scene/assembly caches.

Responsibility: report cache size, validate entry metadata/hashes, and remove
only explicitly selected old/invalid entries.
Workflow: operator CLI; never invoked by the generation pipeline.
Inputs: storage root, retention policy, and apply/dry-run flags.
Outputs: machine-readable cache entry report and cleanup summary.
Interacts with: verified cache layouts created by scene/assembly services.

Cleanup is dry-run by default. Entries younger than ``min_age_seconds`` are never
removed, which avoids deleting an in-progress write or a just-created entry.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..video.media_probe import file_sha256


@dataclass(frozen=True, slots=True)
class CacheEntry:
    kind: str
    key: str
    path: Path
    size_bytes: int
    age_seconds: float
    valid: bool
    reason: str


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _entry_size(path: Path) -> int:
    return sum(
        item.stat().st_size for item in path.rglob("*") if item.is_file()
    )


def _scene_entry(path: Path, now: float) -> CacheEntry:
    metadata_path = path / "cache.json"
    valid = True
    reason = "ok"
    try:
        metadata = _read_json(metadata_path)
        files = metadata.get("files") or {}
        video = files.get("video")
        if not isinstance(video, dict):
            raise ValueError("video entry missing")
        video_path = path / "video.mp4"
        if not video_path.is_file():
            raise ValueError("video file missing")
        if video_path.stat().st_size != video.get("size_bytes"):
            raise ValueError("video size mismatch")
        if file_sha256(video_path) != video.get("sha256"):
            raise ValueError("video hash mismatch")
    except Exception as exc:
        valid = False
        reason = f"{type(exc).__name__}: {exc}"
    stat = path.stat()
    return CacheEntry(
        kind="scene",
        key=path.name,
        path=path,
        size_bytes=_entry_size(path),
        age_seconds=max(0.0, now - stat.st_mtime),
        valid=valid,
        reason=reason,
    )


def _assembly_entry(path: Path, now: float) -> CacheEntry:
    manifest_path = path / "assembly_manifest.json"
    valid = True
    reason = "ok"
    try:
        manifest = _read_json(manifest_path)
        output_key = str(manifest.get("output_key") or "")
        output_name = Path(output_key).name
        output_path = path / output_name
        if not output_path.is_file():
            raise ValueError("output file missing")
        if output_path.stat().st_size != manifest.get("size_bytes"):
            raise ValueError("output size mismatch")
        if file_sha256(output_path) != manifest.get("output_sha256"):
            raise ValueError("output hash mismatch")
    except Exception as exc:
        valid = False
        reason = f"{type(exc).__name__}: {exc}"
    stat = path.stat()
    return CacheEntry(
        kind="assembly",
        key=path.name,
        path=path,
        size_bytes=_entry_size(path),
        age_seconds=max(0.0, now - stat.st_mtime),
        valid=valid,
        reason=reason,
    )


def inspect_cache(storage_root: Path | str) -> tuple[CacheEntry, ...]:
    root = Path(storage_root).expanduser().resolve() / "cache"
    now = time.time()
    entries: list[CacheEntry] = []
    for kind, loader in (("scenes", _scene_entry), ("assemblies", _assembly_entry)):
        directory = root / kind
        if not directory.is_dir():
            continue
        for path in sorted(directory.iterdir()):
            if path.is_dir():
                entries.append(loader(path, now))
    return tuple(entries)


def cleanup_cache(
    storage_root: Path | str,
    *,
    max_age_days: float = 30.0,
    include_valid: bool = False,
    dry_run: bool = True,
    min_age_seconds: float = 3600.0,
) -> dict[str, Any]:
    entries = inspect_cache(storage_root)
    max_age_seconds = max(0.0, float(max_age_days)) * 86400.0
    candidates = [
        entry
        for entry in entries
        if entry.age_seconds >= min_age_seconds
        and (not entry.valid or (include_valid and entry.age_seconds >= max_age_seconds))
    ]
    deleted: list[dict[str, Any]] = []
    if not dry_run:
        for entry in candidates:
            try:
                import shutil

                shutil.rmtree(entry.path)
            except OSError as exc:
                deleted.append(
                    {
                        "kind": entry.kind,
                        "key": entry.key,
                        "deleted": False,
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )
            else:
                deleted.append(
                    {
                        "kind": entry.kind,
                        "key": entry.key,
                        "deleted": True,
                        "bytes": entry.size_bytes,
                    }
                )
    return {
        "entries": len(entries),
        "total_bytes": sum(entry.size_bytes for entry in entries),
        "invalid_entries": sum(1 for entry in entries if not entry.valid),
        "candidates": [
            {
                "kind": entry.kind,
                "key": entry.key,
                "valid": entry.valid,
                "age_seconds": round(entry.age_seconds, 3),
                "size_bytes": entry.size_bytes,
                "reason": entry.reason,
            }
            for entry in candidates
        ],
        "candidate_bytes": sum(entry.size_bytes for entry in candidates),
        "dry_run": dry_run,
        "deleted": deleted,
        "deleted_bytes": sum(
            item.get("bytes", 0) for item in deleted if item.get("deleted")
        ),
    }


__all__ = ["CacheEntry", "cleanup_cache", "inspect_cache"]
