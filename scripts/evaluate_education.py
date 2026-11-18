#!/usr/bin/env python
"""Evaluate educational-quality dimensions for persisted artifacts."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_video_generator.video.educational_quality import (  # noqa: E402
    evaluate_educational_quality,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workflow-dir", default=None)
    parser.add_argument("--job-dir", default=None)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    checks, coverage = evaluate_educational_quality(
        workflow_dir=args.workflow_dir,
        job_dir=args.job_dir,
    )
    payload = {
        "status": (
            "failed"
            if any(check.status == "fail" for check in checks)
            else "warning"
            if any(check.status == "warning" for check in checks)
            else "passed"
        ),
        "checks": [
            {"name": check.name, "status": check.status, "message": check.message}
            for check in checks
        ],
        "coverage": coverage,
    }
    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        print(f"Education: {payload['status']}")
        for check in payload["checks"]:
            print(f"  {check['status'].upper():7} {check['name']}: {check['message']}")
    return 0 if payload["status"] in {"passed", "warning"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
