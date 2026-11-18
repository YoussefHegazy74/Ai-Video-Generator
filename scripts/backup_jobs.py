#!/usr/bin/env python
"""Create, verify, or restore a hash-verified local job backup."""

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
from ai_video_generator.services.backup import (  # noqa: E402
    BackupError,
    create_backup,
    restore_backup,
    verify_backup,
)


def _args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create")
    create.add_argument("--job-id", required=True)
    create.add_argument("--web-job-id", default=None)
    create.add_argument("--backup-dir", required=True)
    create.add_argument("--config-dir", default=None)
    create.add_argument("--no-source-upload", action="store_true")
    create.add_argument("--no-workflow", action="store_true")
    create.add_argument("--owner", default=None, help="Required owner ID for verification")
    verify = sub.add_parser("verify")
    verify.add_argument("--backup-dir", required=True)
    restore = sub.add_parser("restore")
    restore.add_argument("--backup-dir", required=True)
    restore.add_argument("--target-root", required=True)
    restore.add_argument("--apply", action="store_true")
    restore.add_argument("--overwrite", action="store_true")
    restore.add_argument("--owner", default=None, help="Require this owner ID")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _args(argv)
    try:
        if args.command == "create":
            settings = load_settings(config_dir=args.config_dir)
            result = create_backup(
                storage_root=settings.storage_root,
                backup_dir=args.backup_dir,
                job_id=args.job_id,
                web_job_id=args.web_job_id,
                include_source_upload=not args.no_source_upload,
                include_workflow=not args.no_workflow,
                owner_id=args.owner,
            )
        elif args.command == "verify":
            verification = verify_backup(args.backup_dir)
            result = {
                "valid": verification.valid,
                "entries": verification.entries,
                "missing": list(verification.missing),
                "mismatched": list(verification.mismatched),
                "unsafe": list(verification.unsafe),
            }
        else:
            result = restore_backup(
                backup_dir=args.backup_dir,
                target_storage_root=args.target_root,
                dry_run=not args.apply,
                overwrite=args.overwrite,
                owner_id=args.owner,
            )
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0 if result.get("valid", True) else 1
    except (BackupError, ValueError, OSError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
