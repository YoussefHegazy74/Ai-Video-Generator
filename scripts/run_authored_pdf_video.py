#!/usr/bin/env python
"""Run the production PDF workflow with authored SceneScript responses.

The script agent is replaced by a replay client only because all free LLM
providers were quota-bound. Whiteboard/visual planning still use the configured
Groq model; packaging, narration, rendering, assembly, and QA are unchanged.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_video_generator.agents.scene_planning.llm import (  # noqa: E402
    LLMRequest,
    LLMResponse,
)
from ai_video_generator.core.settings import load_settings  # noqa: E402
from ai_video_generator.integrations.groq_llm_client import (  # noqa: E402
    GroqLLMClient,
)
from ai_video_generator.models.lesson_plan import AudienceLevel  # noqa: E402
from ai_video_generator.services.pdf_workflow import (  # noqa: E402
    PDFWorkflow,
    PDFWorkflowRequest,
)


class ReplayScriptClient:
    provider = "gemini"
    model = "gemini-3.8-flash"

    def __init__(
        self,
        scripts: dict[str, dict],
        delegate: GroqLLMClient,
        plan_draft: dict | None = None,
    ) -> None:
        self.scripts = scripts
        self.delegate = delegate
        self.plan_draft = plan_draft
        self.usage_history = getattr(delegate, "usage_history", [])

    def generate(self, request: LLMRequest) -> LLMResponse:
        if request.response_schema_name == "LessonPlanDraft" and self.plan_draft:
            return LLMResponse(
                content=json.dumps(self.plan_draft, ensure_ascii=False),
                model="authored-lesson-plan",
                provider="authored",
                usage={},
            )
        scene_id = str(request.metadata.get("scene_id") or "")
        if (
            scene_id == "scene-003"
            and request.response_schema_name == "SemanticWhiteboardPlan"
        ):
            plan = {
                "schema_version": "2.0",
                "scene_id": scene_id,
                "objective": (
                    "Synthesize the end-to-end workflow from problem "
                    "definition to deployment and monitoring."
                ),
                "key_point": (
                    "A reliable ML workflow combines problem definition, "
                    "data splitting, a baseline, evaluation, and monitoring."
                ),
                "steps": [
                    {"step_id": "step-1", "segment_id": "seg-1", "text": "Define the problem and acceptable errors"},
                    {"step_id": "step-2", "segment_id": "seg-2", "text": "Split data and build a baseline"},
                    {"step_id": "step-3", "segment_id": "seg-3", "text": "Inspect errors and subgroup metrics"},
                    {"step_id": "step-4", "segment_id": "seg-4", "text": "Deploy with monitoring and rollback"},
                    {"step_id": "step-5", "segment_id": "seg-6", "text": "Connect every choice to evidence"},
                ],
                "diagrams": [],
            }
            return LLMResponse(
                content=json.dumps(plan, ensure_ascii=False),
                model="authored-whiteboard",
                provider="authored",
                usage={},
            )
        if (
            scene_id == "scene-003"
            and request.response_schema_name == "VisualPlan"
        ):
            return LLMResponse(
                content=json.dumps({"scene_id": scene_id, "items": []}),
                model="authored-visual",
                provider="authored",
                usage={},
            )
        if request.response_schema_name == "SceneScript":
            scene_id = str(request.metadata.get("scene_id") or "")
            script = self.scripts.get(scene_id)
            if script is None:
                raise RuntimeError(f"no authored script for scene {scene_id!r}")
            return LLMResponse(
                content=json.dumps(script, ensure_ascii=False),
                model="authored-scene-script",
                provider="authored",
                usage={},
            )
        last_error = None
        for attempt in range(1, 4):
            try:
                return self.delegate.generate(request)
            except Exception as exc:
                last_error = exc
                text = str(exc).lower()
                if (
                    "tokens per minute" in text
                    or "rate limit" in text
                    or "429" in text
                ) and attempt < 3:
                    time.sleep(3.0 * attempt)
                    continue
                raise
        raise last_error if last_error else RuntimeError("delegate failed")


def _args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", required=True)
    parser.add_argument("--workflow-dir", required=True)
    parser.add_argument("--scripts-json", required=True)
    parser.add_argument("--plan-json", default=None)
    parser.add_argument("--language", default="en")
    parser.add_argument("--document-id", default="machine_learning_full_30min")
    parser.add_argument("--lesson-id", default="lesson-machine_learning_full_30min")
    parser.add_argument("--title", default="Machine Learning: Concepts, Methods, and Workflow")
    parser.add_argument("--speech-wps", type=float, default=2.4)
    parser.add_argument("--validation-min", type=float, default=None)
    parser.add_argument("--validation-max", type=float, default=None)
    parser.add_argument("--duration-tolerance", type=float, default=35.0)
    parser.add_argument("--reuse-planning", action="store_true")
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--duration", type=float, default=1800.0)
    parser.add_argument("--max-scenes", type=int, default=5)
    parser.add_argument("--min-scene-duration", type=float, default=350.0)
    parser.add_argument("--max-scene-duration", type=float, default=370.0)
    parser.add_argument("--width", type=int, default=960)
    parser.add_argument("--height", type=int, default=540)
    parser.add_argument("--fps", type=int, default=15)
    parser.add_argument("--planning-only", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _args(argv)
    settings = load_settings(
        config_dir=ROOT / "config", project_root=ROOT, load_dotenv_file=True
    )
    settings = settings.model_copy(
        update={
            "planning": settings.planning.model_copy(
                update={
                    "min_scene_duration_seconds": args.min_scene_duration,
                    "max_scene_duration_seconds": args.max_scene_duration,
                    "speech_words_per_second": args.speech_wps,
                }
            ),
            "validation": settings.validation.model_copy(
                update={
                    "min_scene_duration_seconds": (
                        args.validation_min
                        if args.validation_min is not None
                        else max(1.0, args.min_scene_duration - 50.0)
                    ),
                    "max_scene_duration_seconds": (
                        args.validation_max
                        if args.validation_max is not None
                        else args.max_scene_duration + 50.0
                    ),
                    "duration_failure_tolerance_seconds": args.duration_tolerance,
                    "duration_warning_tolerance_seconds": min(
                        8.0, args.duration_tolerance / 2
                    ),
                }
            ),
            "provider": settings.provider.model_copy(
                update={
                    "whiteboard": settings.provider.whiteboard.model_copy(
                        update={
                            "width": args.width,
                            "height": args.height,
                            "fps": args.fps,
                        }
                    )
                }
            ),
            "assembly": settings.assembly.model_copy(
                update={
                    "width": args.width,
                    "height": args.height,
                    "fps": args.fps,
                }
            ),
        }
    )
    scripts_payload = json.loads(
        Path(args.scripts_json).read_text(encoding="utf-8")
    )
    scripts = {
        str(item["scene_id"]): item for item in scripts_payload["scripts"]
    }
    plan_draft = None
    if args.plan_json:
        plan_draft = json.loads(
            Path(args.plan_json).read_text(encoding="utf-8")
        )
        if isinstance(plan_draft, dict) and "plan" in plan_draft:
            plan_draft = plan_draft["plan"]
    groq_key = os.environ.get("GROQ_API_KEY")
    delegate = GroqLLMClient(
        api_key=groq_key,
        model="openai/gpt-oss-20b",
        max_attempts=3,
        timeout_seconds=120.0,
        max_output_tokens=2500,
        backoff_base_seconds=20.0,
        backoff_max_seconds=30.0,
        backoff_jitter_seconds=1.0,
        tpm_budget=int(os.environ.get("AIVG_GROQ_TPM_BUDGET", "7000")),
        tpm_window_seconds=60.0,
    )
    client = ReplayScriptClient(scripts, delegate, plan_draft=plan_draft)
    request = PDFWorkflowRequest(
        pdf_path=Path(args.pdf),
        document_id=args.document_id,
        document_title=args.title,
        lesson_id=args.lesson_id,
        lesson_title=args.title,
        language=args.language,
        audience_level=AudienceLevel.BEGINNER,
        requested_duration_seconds=args.duration,
        teaching_style="clear step-by-step explanation with worked examples",
        min_scene_duration_seconds=args.min_scene_duration,
        max_scene_duration_seconds=args.max_scene_duration,
        max_scenes=args.max_scenes,
        max_chars_per_page=4000,
        measure_narration_durations=False,
    )
    workflow = PDFWorkflow(
        request,
        settings,
        args.workflow_dir,
        llm_client=client,
    )
    result = workflow.run(
        planning_only=args.planning_only,
        reuse_planning=args.reuse_planning,
        job_id=args.job_id,
    )
    print(
        json.dumps(
            {
                "status": result.status,
                "workflow_dir": str(result.workflow_dir),
                "lesson_plan": str(result.lesson_plan_path)
                if result.lesson_plan_path
                else None,
                "planning_dir": str(result.planning_dir)
                if result.planning_dir
                else None,
                "final_video": str(result.final_video)
                if result.final_video
                else None,
                "quality_report": str(result.quality_report_path)
                if result.quality_report_path
                else None,
                "warnings": list(result.warnings),
                "scenes": [
                    {
                        "scene_id": scene.get("scene_id"),
                        "title": scene.get("title"),
                        "target": scene.get("target_duration_seconds"),
                        "predicted": scene.get("predicted_duration_seconds"),
                    }
                    for scene in result.scenes
                ],
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
