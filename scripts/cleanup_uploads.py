#!/usr/bin/env python
"""Inspect or safely clean unreferenced uploaded PDFs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_video_generator.core.settings import load_settings  # noqa: E402
from ai_video_generator.services.retention import (  # noqa: E402
    cleanup_uploads,
    inspect_uploads,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config-dir", default=None)
    parser.add_argument("--max-age-days", type=float, default=30.0)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    settings = load_settings(config_dir=args.config_dir)
    if args.apply:
        result = cleanup_uploads(
            settings.storage_root,
            max_age_days=args.max_age_days,
            dry_run=False,
        )
    else:
        entries = inspect_uploads(settings.storage_root)
        result = {
            "uploads": len(entries),
            "total_bytes": sum(entry["size_bytes"] for entry in entries),
            "referenced": sum(1 for entry in entries if entry["referenced"]),
            "dry_run": True,
            "candidates": [
                entry
                for entry in entries
                if not entry["referenced"]
                and entry["age_seconds"] >= args.max_age_days * 86400
            ],
        }
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
