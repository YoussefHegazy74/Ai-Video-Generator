#!/usr/bin/env python3
"""Plan or apply explicit ownership for legacy single-user web records."""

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
from ai_video_generator.services.ownership_migration import (  # noqa: E402
    OwnershipMigrationError,
    apply_ownership_migration,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--owner",
        required=True,
        help="Explicit owner ID, usually 'local' or a usr_... account ID",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply the migration; without this flag it is a read-only dry run",
    )
    parser.add_argument(
        "--backup-dir",
        default=None,
        help="Verified backup destination (default: <storage>/backups/ownership-<time>)",
    )
    parser.add_argument(
        "--web-job-id",
        action="append",
        default=None,
        help="Limit migration to specific web job IDs (repeatable)",
    )
    parser.add_argument(
        "--no-uploads",
        action="store_true",
        help="Skip upload ownership sidecars",
    )
    parser.add_argument("--config-dir", default=None)
    args = parser.parse_args(argv)
    try:
        settings = load_settings(config_dir=args.config_dir)
        result = apply_ownership_migration(
            settings.storage_root,
            target_owner=args.owner,
            web_job_ids=set(args.web_job_id) if args.web_job_id else None,
            include_uploads=not args.no_uploads,
            dry_run=not args.apply,
            backup_dir=args.backup_dir,
        )
    except (OwnershipMigrationError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if result.get("conflicting_jobs") or result.get("conflicting_uploads"):
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
