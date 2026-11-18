#!/usr/bin/env python
"""Resume a persisted job from its verified job/scene manifests.

Examples:
    python scripts/resume_job.py --job-id rel-cache-2
    python scripts/resume_job.py --job-id rel-cache-2 --force-rebuild
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
SCRIPTS = Path(__file__).resolve().parent
for extra in (SRC, SCRIPTS):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

from ai_video_generator.agents.orchestration.workflow_orchestrator import (  # noqa: E402
    WorkflowOrchestrator,
)
from ai_video_generator.core.exceptions import AppError  # noqa: E402
from ai_video_generator.core.logging import configure_logging, get_logger  # noqa: E402
from ai_video_generator.core.settings import load_settings  # noqa: E402
from ai_video_generator.services.job_recovery import (  # noqa: E402
    JobRecoveryError,
    load_job_for_resume,
)
from ai_video_generator.services.pipeline_factory import (  # noqa: E402
    build_runtime_pipeline,
)

from _shared import build_summary  # noqa: E402

logger = get_logger(__name__)


def _args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job-id", required=True, help="Persisted job ID")
    parser.add_argument("--config-dir", default=None, help="Configuration directory")
    parser.add_argument(
        "--force-rebuild",
        action="store_true",
        help="Ignore verified scene clips while resuming",
    )
    parser.add_argument("--plain-logs", action="store_true")
    parser.add_argument("--log-level", default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _args(argv)
    try:
        settings = load_settings(config_dir=args.config_dir)
        configure_logging(
            args.log_level or settings.log_level,
            json_logs=not args.plain_logs,
        )
        recovered = load_job_for_resume(settings.storage_root, args.job_id)
        logger.info(
            "Loaded persisted job",
            extra={
                "job_id": recovered.job.job_id,
                "status": recovered.job.status.value,
                "verified_scenes": len(recovered.verified_scene_ids),
                "reset_scenes": list(recovered.reset_scene_ids),
            },
        )
        components = build_runtime_pipeline(
            settings,
            sleep=time.sleep,
            scene_cache_enabled=(False if args.force_rebuild else None),
            source_root=settings.storage_root / "jobs" / args.job_id,
        )
        components.media_tools.ensure_available()
        orchestrator: WorkflowOrchestrator = components.orchestrator
        job = orchestrator.resume(recovered.job, recovered.scene_set)
        summary = build_summary(job, recovered.scene_set, components.storage)
        summary["resumed"] = True
        summary["verified_scenes"] = list(recovered.verified_scene_ids)
        summary["reset_scenes"] = list(recovered.reset_scene_ids)
        print(json.dumps(summary, indent=2, ensure_ascii=False, default=str))
        return 0 if job.status.value == "completed" else 1
    except (JobRecoveryError, AppError, ValueError, OSError) as exc:
        logger.error(
            "Job resume failed",
            extra={"error": f"{type(exc).__name__}: {exc}"},
        )
        print(
            json.dumps(
                {
                    "status": "error",
                    "error": f"{type(exc).__name__}: {exc}",
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
