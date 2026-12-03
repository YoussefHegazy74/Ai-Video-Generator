#!/usr/bin/env python
"""Run one persisted video-generation job using the existing pipeline CLI."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_video_generator.assistant.config import AssistantConfig
from ai_video_generator.assistant.generation_worker import GenerationWorker
from ai_video_generator.assistant.repository import AssistantRepository
from ai_video_generator.core.settings import Settings


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job-id", required=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    settings = Settings.load()
    config = AssistantConfig.from_settings(settings)
    config.ensure_directories()
    repository = AssistantRepository(config.db_path)
    repository.initialize()
    worker = GenerationWorker(settings, config, repository)
    return worker.run(args.job_id)


if __name__ == "__main__":
    raise SystemExit(main())
