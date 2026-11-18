#!/usr/bin/env python
"""Inspect and safely clean scene/assembly caches.

Examples:
    python scripts/cache_admin.py --json
    python scripts/cache_admin.py --clean-invalid
    python scripts/cache_admin.py --clean-invalid --apply
    python scripts/cache_admin.py --max-age-days 14 --clean-valid --dry-run
"""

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
from ai_video_generator.services.cache_admin import (  # noqa: E402
    cleanup_cache,
    inspect_cache,
)


def _args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config-dir", default=None)
    parser.add_argument("--max-age-days", type=float, default=30.0)
    parser.add_argument("--clean-invalid", action="store_true")
    parser.add_argument("--clean-valid", action="store_true")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Delete selected entries; otherwise dry-run",
    )
    parser.add_argument("--json", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _args(argv)
    settings = load_settings(config_dir=args.config_dir)
    entries = inspect_cache(settings.storage_root)
    if args.clean_invalid or args.clean_valid:
        result = cleanup_cache(
            settings.storage_root,
            max_age_days=args.max_age_days,
            include_valid=args.clean_valid,
            dry_run=not args.apply,
        )
    else:
        result = {
            "entries": len(entries),
            "total_bytes": sum(entry.size_bytes for entry in entries),
            "invalid_entries": sum(1 for entry in entries if not entry.valid),
            "dry_run": True,
            "candidates": [],
            "candidate_bytes": 0,
            "deleted": [],
            "deleted_bytes": 0,
        }
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print(
            f"cache entries={result['entries']} bytes={result['total_bytes']} "
            f"invalid={result['invalid_entries']}"
        )
        for candidate in result["candidates"]:
            print(
                f"  {candidate['kind']} {candidate['key'][:16]} "
                f"valid={candidate['valid']} age={candidate['age_seconds']:.0f}s "
                f"bytes={candidate['size_bytes']} {candidate['reason']}"
            )
        if result["dry_run"]:
            print("dry-run; pass --apply to delete selected entries")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
