#!/usr/bin/env python
"""Evaluate a persisted pipeline job for structural and visual coverage evidence."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_video_generator.video.quality_report import (  # noqa: E402
    evaluate_job,
    evaluate_pdf_workflow,
)


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job-dir", default=None, help="artifacts/jobs/<job_id>")
    parser.add_argument(
        "--workflow-dir",
        default=None,
        help=(
            "PDF workflow directory containing ingestion.json, lesson_plan.json, "
            "and planning/ (enables source and provenance checks)"
        ),
    )
    parser.add_argument("--json", action="store_true", help="Print JSON")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.workflow_dir:
        report = evaluate_pdf_workflow(
            workflow_dir=Path(args.workflow_dir).expanduser(),
            job_dir=(
                Path(args.job_dir).expanduser()
                if args.job_dir
                else None
            ),
        )
    elif args.job_dir:
        report = evaluate_job(Path(args.job_dir).expanduser())
    else:
        print("error: --job-dir or --workflow-dir is required")
        return 2
    payload = report.to_dict()
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(f"Job: {payload['job_id']} ({payload['status']})")
        for check in payload["checks"]:
            print(f"  {check['status'].upper():7} {check['name']}: {check['message']}")
        print(f"Coverage: {json.dumps(payload['coverage'], ensure_ascii=False)}")
    return 0 if report.status in {"passed", "warning"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
