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

from ai_video_generator.video.quality_report import evaluate_job  # noqa: E402


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job-dir", required=True, help="artifacts/jobs/<job_id>")
    parser.add_argument("--json", action="store_true", help="Print JSON")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    report = evaluate_job(Path(args.job_dir).expanduser())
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
