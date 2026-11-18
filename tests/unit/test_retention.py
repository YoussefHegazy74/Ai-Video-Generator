from __future__ import annotations

import json
import os
import time
from pathlib import Path

from ai_video_generator.services.retention import cleanup_uploads, inspect_uploads


def test_upload_retention_keeps_referenced_files(tmp_path):
    uploads = tmp_path / "uploads" / "web"
    uploads.mkdir(parents=True)
    referenced = uploads / "referenced.pdf"
    orphan = uploads / "orphan.pdf"
    referenced.write_bytes(b"%PDF-ref")
    orphan.write_bytes(b"%PDF-orphan")
    web = tmp_path / "web" / "jobs"
    web.mkdir(parents=True)
    (web / "job.json").write_text(
        json.dumps({"config": {"upload_id": "referenced"}})
    )
    old = time.time() - 10 * 86400
    os.utime(referenced, (old, old))
    os.utime(orphan, (old, old))

    entries = inspect_uploads(tmp_path)
    assert {entry["upload_id"] for entry in entries if entry["referenced"]} == {"referenced"}
    result = cleanup_uploads(tmp_path, max_age_days=1, dry_run=True)
    assert [item["upload_id"] for item in result["candidates"]] == ["orphan"]
    assert orphan.exists()
    cleanup_uploads(tmp_path, max_age_days=1, dry_run=False)
    assert referenced.exists()
    assert not orphan.exists()
