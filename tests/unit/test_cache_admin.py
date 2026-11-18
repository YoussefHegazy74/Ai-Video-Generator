"""Tests for cache inspection and safe cleanup."""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

from ai_video_generator.services.cache_admin import cleanup_cache, inspect_cache


def _scene_entry(root: Path, key: str = "abc") -> Path:
    path = root / "cache" / "scenes" / key
    path.mkdir(parents=True)
    video = b"fake video bytes"
    (path / "video.mp4").write_bytes(video)
    (path / "cache.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "files": {
                    "video": {
                        "key": f"cache/scenes/{key}/video.mp4",
                        "sha256": hashlib.sha256(video).hexdigest(),
                        "size_bytes": len(video),
                    }
                },
            }
        )
    )
    old = time.time() - 7200
    os.utime(path, (old, old))
    return path


def test_cache_inspection_and_dry_run_cleanup(tmp_path):
    entry = _scene_entry(tmp_path)
    (entry / "video.mp4").write_bytes(b"corrupt")
    entries = inspect_cache(tmp_path)
    assert len(entries) == 1
    assert entries[0].valid is False

    result = cleanup_cache(tmp_path, max_age_days=1, dry_run=True)
    assert result["invalid_entries"] == 1
    assert len(result["candidates"]) == 1
    assert entry.exists()


def test_cache_cleanup_deletes_only_selected_invalid_entries(tmp_path):
    invalid = _scene_entry(tmp_path, "invalid")
    valid = _scene_entry(tmp_path, "valid")
    (invalid / "video.mp4").write_bytes(b"corrupt")
    old = time.time() - 7200
    for path in (invalid, valid):
        os.utime(path, (old, old))

    result = cleanup_cache(tmp_path, dry_run=False)
    assert result["deleted_bytes"] > 0
    assert not invalid.exists()
    assert valid.exists()
