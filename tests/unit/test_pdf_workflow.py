"""Tests for the PDF -> LessonPlan -> planning -> quality workflow."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter

from ai_video_generator.agents.scene_planning.llm import LLMRequest, LLMResponse
from ai_video_generator.core.settings import load_settings
from ai_video_generator.ingestion.figure_usage import FigureUsageDecision
from ai_video_generator.models.source import PageRange
from ai_video_generator.services.pdf_workflow import (
    PDFWorkflow,
    PDFWorkflowError,
    PDFWorkflowRequest,
    WorkflowCacheError,
)
from ai_video_generator.video.quality_report import evaluate_pdf_workflow

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE = REPO_ROOT / "examples" / "mini_lesson.pdf"


class FakeWorkflowLLM:
    def __init__(self, *responses: object) -> None:
        self.responses = list(responses)
        self.requests: list[LLMRequest] = []

    def check_ready(self) -> None:
        return None

    def generate(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        if not self.responses:
            raise AssertionError(
                f"unexpected LLM call for schema {request.response_schema_name}"
            )
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        if isinstance(response, LLMResponse):
            return response
        if isinstance(response, str):
            return LLMResponse(content=response)
        return LLMResponse(content=json.dumps(response))


def _settings(tmp_path):
    settings = load_settings(config_dir=REPO_ROOT / "config", project_root=REPO_ROOT)
    return settings.model_copy(
        update={
            "storage": settings.storage.model_copy(
                update={
                    "root": tmp_path / "artifacts",
                    "temp_root": tmp_path / "work",
                    "registry_path": tmp_path / "artifacts" / "registry.json",
                }
            ),
            "planning": settings.planning.model_copy(
                update={
                    "calibrate_script_durations": False,
                    "min_scene_duration_seconds": 1.0,
                    "max_scene_duration_seconds": 120.0,
                }
            ),
        }
    )


def _planner_payload() -> dict:
    return {
        "title": "Understanding Fractions",
        "description": (
            "A beginner lesson that explains what a fraction is and how to add "
            "fractions with the same denominator."
        ),
        "learning_objectives": [
            "Identify the numerator and denominator of a fraction.",
            "Add fractions with the same denominator.",
        ],
        "prerequisites": ["Whole-number addition"],
        "scenes": [
            {
                "title": "Parts of a Whole",
                "objective": "Explain numerator and denominator in a fraction.",
                "topics": ["fraction", "numerator", "denominator"],
                "target_duration_seconds": 30.0,
                "source_ids": ["src-p1"],
            }
        ],
    }


def _script_payload() -> dict:
    return {
        "schema_version": "1.0",
        "scene_id": "scene-001",
        "language": "en",
        "segments": [
            {
                "segment_id": "seg-1",
                "text": "A fraction is a part of a whole.",
                "estimated_duration_seconds": 30.0,
                "key_point_ids": ["kp-1"],
            }
        ],
        "key_points": [
            {
                "key_point_id": "kp-1",
                "text": "A fraction represents a part of a whole.",
                "source_ids": ["src-p1"],
                "importance": "core",
            }
        ],
        "delivery_notes": ["Pause after the definition."],
    }


def _whiteboard_payload() -> dict:
    return {
        "schema_version": "1.0",
        "scene_id": "scene-001",
        "layout": {
            "regions": [
                {
                    "region_id": "main",
                    "kind": "content",
                    "x": 0.0,
                    "y": 0.0,
                    "width": 1.0,
                    "height": 1.0,
                }
            ]
        },
        "drawing": {
            "actions": [
                {
                    "action_id": "act-1",
                    "action_type": "write_text",
                    "segment_id": "seg-1",
                    "region_id": "main",
                    "order": 1,
                    "text": "A fraction is part of a whole",
                }
            ]
        },
        "handwriting": {"cues": []},
        "highlights": {"cues": []},
        "continuity": {
            "mode": "fresh_board",
            "carry_over_action_ids": [],
            "clear_region_ids": [],
            "notes": [],
        },
        "presentation_notes": ["Keep the board clean."],
    }


def _visual_payload() -> dict:
    return {
        "scene_id": "scene-001",
        "items": [
            {
                "visual_id": "vis-1",
                "purpose": "explain_concept",
                "kind": "diagram",
                "description": "Show one whole split into parts.",
                "segment_ids": ["seg-1"],
                "key_point_ids": ["kp-1"],
                "source_ids": ["src-p1"],
                "exact_text": ["1/2"],
            }
        ],
    }


def _request(**overrides) -> PDFWorkflowRequest:
    values = dict(
        pdf_path=FIXTURE,
        page_ranges=(PageRange(1, 2),),
        requested_duration_seconds=30.0,
        max_scenes=1,
        min_scene_duration_seconds=1.0,
        max_scene_duration_seconds=120.0,
    )
    values.update(overrides)
    return PDFWorkflowRequest(**values)


def _planning_responses() -> list[dict]:
    return [_script_payload(), _whiteboard_payload(), _visual_payload()]


def _live_workflow(tmp_path, output_dir: Path, llm: FakeWorkflowLLM) -> PDFWorkflow:
    return PDFWorkflow(
        _request(),
        _settings(tmp_path),
        output_dir,
        llm_client=llm,
    )


def test_dry_run_extracts_pdf_and_never_calls_the_llm(tmp_path):
    output = tmp_path / "workflow"
    workflow = PDFWorkflow(
        _request(),
        _settings(tmp_path),
        output,
        llm_client=FakeWorkflowLLM(),  # any call would fail the test
    )

    result = workflow.run(dry_run=True)

    assert result.status == "dry_run"
    assert result.lesson_plan_path is None
    assert result.provenance["document_id"] == "mini_lesson"
    assert result.provenance["selected_pages"] == ["1-2"]
    assert result.provenance["excerpt_ids"] == ["src-p1", "src-p2"]
    assert any("Page 3" in warning for warning in result.warnings)
    manifest = json.loads((output / "ingestion.json").read_text())
    assert manifest["document"]["title"] == "mini lesson"
    assert manifest["selection"]["pages"] == [1, 2]
    assert manifest["excerpts"][0]["reference"]["section_title"] == (
        "What Is a Fraction?"
    )
    assert not (output / "lesson_plan.json").exists()


def test_planning_only_generates_lesson_and_scene_planning_artifacts(tmp_path):
    output = tmp_path / "workflow"
    llm = FakeWorkflowLLM(_planner_payload(), *_planning_responses())
    workflow = _live_workflow(tmp_path, output, llm)

    result = workflow.run(planning_only=True)

    assert result.status == "planned"
    assert result.lesson_plan_path.is_file()
    assert (output / "lesson_plan.meta.json").is_file()
    assert (output / "planning" / "planning_manifest.json").is_file()
    assert (output / "planning" / "scene-001.scene_planning.json").is_file()
    assert (output / "quality_report.json").is_file()
    assert len(llm.requests) == 4
    assert [request.response_schema_name for request in llm.requests] == [
        "LessonPlanDraft",
        "SceneScript",
        "SemanticWhiteboardPlan",
        "VisualPlan",
    ]

    plan = json.loads(result.lesson_plan_path.read_text())
    assert plan["lesson_id"] == "lesson-mini_lesson"
    assert plan["scenes"][0]["scene_id"] == "scene-001"
    assert plan["scenes"][0]["source_excerpts"][0]["source_id"] == "src-p1"
    assert plan["scenes"][0]["source_excerpts"][0]["reference"]["page_number"] == 1

    provenance_path = output / "planning" / "provenance.json"
    assert provenance_path.is_file()
    provenance = json.loads(provenance_path.read_text())
    assert provenance["schema_version"] == "1.0"
    assert provenance["summary"]["derived_explanation"] == 1
    assert provenance["summary"]["source_id_errors"] == 0
    assert provenance["scenes"][0]["statements"][0]["source_ids"] == ["src-p1"]

    manifest = json.loads(
        (output / "planning" / "planning_manifest.json").read_text()
    )
    assert manifest["provenance_file"] == "provenance.json"
    assert manifest["provenance_summary"]["derived_explanation"] == 1
    assert manifest["scenes"][0]["planned_target_seconds"] == 30.0
    assert manifest["scenes"][0]["predicted_narration_seconds"] > 0
    assert manifest["metadata"]["duration_model"] == {"model": "disabled"}

    report = evaluate_pdf_workflow(workflow_dir=output)
    assert report.status in {"passed", "warning"}
    assert not [check for check in report.checks if check.status == "fail"]
    assert report.coverage["lesson_scenes"] == 1
    assert report.coverage["source_ids_used"] == ["src-p1"]
    assert report.coverage["source_pages_used"] == [1]


def test_cached_lesson_plan_is_reused_without_an_llm_call(tmp_path):
    output = tmp_path / "workflow"
    first = _live_workflow(
        tmp_path,
        output,
        FakeWorkflowLLM(_planner_payload()),
    )
    first_result = first.plan_lesson()
    assert len(first._llm_client.requests) == 1  # type: ignore[union-attr]

    second = _live_workflow(tmp_path, output, FakeWorkflowLLM())
    second_result = second.plan_lesson(reuse=True)

    assert second._llm_client.requests == []  # type: ignore[union-attr]
    assert second_result.lesson_plan.to_dict() == first_result.lesson_plan.to_dict()
    assert second._reused_lesson_plan is True


def test_stale_lesson_plan_request_is_rejected(tmp_path):
    output = tmp_path / "workflow"
    first = _live_workflow(tmp_path, output, FakeWorkflowLLM(_planner_payload()))
    first.plan_lesson()

    stale = PDFWorkflow(
        _request(requested_duration_seconds=45.0),
        _settings(tmp_path),
        output,
        llm_client=FakeWorkflowLLM(),
    )
    with pytest.raises(WorkflowCacheError, match="stale"):
        stale.plan_lesson(reuse=True)


def test_cached_planning_artifacts_are_reused_and_verified(tmp_path):
    output = tmp_path / "workflow"
    first = _live_workflow(
        tmp_path,
        output,
        FakeWorkflowLLM(_planner_payload(), *_planning_responses()),
    )
    result = first.plan_lesson()
    first_packages, _ = first.run_scene_planning(result.lesson_plan)

    second = _live_workflow(tmp_path, output, FakeWorkflowLLM())
    reused_plan = second.plan_lesson(reuse=True)
    reused_packages, planning_dir = second.run_scene_planning(
        reused_plan.lesson_plan, reuse=True
    )

    assert second._llm_client.requests == []  # type: ignore[union-attr]
    assert second._reused_planning is True
    assert [package.scene_id for package in reused_packages] == ["scene-001"]
    assert reused_packages[0].script.to_dict() == first_packages[0].script.to_dict()
    assert planning_dir == output / "planning"


def test_tampered_planning_artifact_is_not_reused(tmp_path):
    output = tmp_path / "workflow"
    first = _live_workflow(
        tmp_path,
        output,
        FakeWorkflowLLM(_planner_payload(), *_planning_responses()),
    )
    result = first.plan_lesson()
    first.run_scene_planning(result.lesson_plan)
    artifact = output / "planning" / "scene-001.scene_planning.json"
    artifact.write_text(artifact.read_text() + "\n")

    llm = FakeWorkflowLLM(*_planning_responses())
    second = _live_workflow(tmp_path, output, llm)
    reused_plan = second.plan_lesson(reuse=True)
    packages, _ = second.run_scene_planning(reused_plan.lesson_plan, reuse=True)

    assert second._reused_planning is False
    assert len(llm.requests) == 3
    assert packages[0].scene_id == "scene-001"
    assert any("not reused" in warning for warning in second.cache_warnings)


def test_missing_scene_planning_artifacts_fall_back_to_live_planning(tmp_path):
    output = tmp_path / "workflow"
    first = _live_workflow(tmp_path, output, FakeWorkflowLLM(_planner_payload()))
    first.plan_lesson()

    llm = FakeWorkflowLLM(*_planning_responses())
    second = _live_workflow(tmp_path, output, llm)
    reused_plan = second.plan_lesson(reuse=True)
    packages, _ = second.run_scene_planning(reused_plan.lesson_plan, reuse=True)

    assert second._reused_planning is False
    assert len(llm.requests) == 3
    assert packages[0].scene_id == "scene-001"


def test_reuse_planning_requires_existing_artifacts(tmp_path):
    workflow = _live_workflow(tmp_path, tmp_path / "empty", FakeWorkflowLLM())
    with pytest.raises(WorkflowCacheError, match="No cached lesson plan"):
        workflow.plan_lesson(reuse=True)


def test_dry_run_rejects_reuse_planning(tmp_path):
    workflow = _live_workflow(tmp_path, tmp_path / "workflow", FakeWorkflowLLM())
    with pytest.raises(PDFWorkflowError, match="cannot be combined"):
        workflow.run(dry_run=True, reuse_planning=True)


def _run_cli(*args: str, timeout: int = 120) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "scripts/run_pdf_to_video.py", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def test_pdf_cli_dry_run_is_offline_and_reports_provenance(tmp_path):
    completed = _run_cli(
        "--pdf",
        "examples/mini_lesson.pdf",
        "--pages",
        "1-2",
        "--dry-run",
        "--output-dir",
        str(tmp_path / "dry"),
        "--plain-logs",
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["status"] == "dry_run"
    assert payload["provenance"]["excerpt_ids"] == ["src-p1", "src-p2"]
    assert payload["planned_request"]["source_excerpts"][0]["section_title"] == (
        "What Is a Fraction?"
    )
    assert any("Page 3" in warning for warning in payload["warnings"])


def test_pdf_cli_dry_run_honors_max_chars_per_page(tmp_path):
    completed = _run_cli(
        "--pdf",
        "examples/mini_lesson.pdf",
        "--pages",
        "1",
        "--dry-run",
        "--max-chars-per-page",
        "120",
        "--output-dir",
        str(tmp_path / "dry"),
        "--plain-logs",
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["planned_request"]["source_excerpts"]
    assert all(
        excerpt["char_count"] <= 120
        for excerpt in payload["planned_request"]["source_excerpts"]
    )


def test_pdf_cli_rejects_missing_pdf_and_bad_page_range(tmp_path):
    missing = _run_cli(
        "--pdf",
        "examples/does-not-exist.pdf",
        "--dry-run",
        "--output-dir",
        str(tmp_path / "missing"),
        "--plain-logs",
    )
    assert missing.returncode == 1
    assert json.loads(missing.stdout)["status"] == "error"

    bad_pages = _run_cli(
        "--pdf",
        "examples/mini_lesson.pdf",
        "--pages",
        "9-10",
        "--dry-run",
        "--output-dir",
        str(tmp_path / "pages"),
        "--plain-logs",
    )
    assert bad_pages.returncode == 1
    assert "exceeds" in json.loads(bad_pages.stdout)["error"]


def test_pdf_cli_reuse_without_cache_fails_before_any_llm_call(tmp_path):
    completed = _run_cli(
        "--pdf",
        "examples/mini_lesson.pdf",
        "--pages",
        "1-2",
        "--reuse-planning",
        "--output-dir",
        str(tmp_path / "reuse"),
        "--plain-logs",
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "error"
    assert "No cached lesson plan" in payload["error"]


def _cli_module():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "run_pdf_to_video_cli",
        REPO_ROOT / "scripts" / "run_pdf_to_video.py",
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_pdf_cli_planning_only_and_verified_reuse(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AIVG_PLANNING_CALIBRATE_SCRIPT_DURATIONS", "false")
    monkeypatch.setenv("AIVG_PLANNING_MIN_SCENE_DURATION_SECONDS", "1")
    fake = FakeWorkflowLLM(_planner_payload(), *_planning_responses())
    monkeypatch.setattr(
        "ai_video_generator.services.pdf_workflow.build_llm_client",
        lambda settings: fake,
    )
    cli = _cli_module()
    output = tmp_path / "cli-workflow"
    args = [
        "--pdf",
        "examples/mini_lesson.pdf",
        "--pages",
        "1-2",
        "--duration",
        "30",
        "--max-scenes",
        "1",
        "--planning-only",
        "--output-dir",
        str(output),
        "--plain-logs",
    ]

    code = cli.main(args)
    printed = capsys.readouterr().out
    payload = json.loads(printed)
    assert code == 0, payload
    assert payload["status"] == "planned"
    assert payload["reused_planning"] is False
    assert (output / "lesson_plan.json").is_file()
    assert (output / "quality_report.json").is_file()
    assert len(fake.requests) == 4

    no_llm = FakeWorkflowLLM()
    monkeypatch.setattr(
        "ai_video_generator.services.pdf_workflow.build_llm_client",
        lambda settings: no_llm,
    )
    code = cli.main([*args, "--reuse-planning"])
    reused = json.loads(capsys.readouterr().out)
    assert code == 0
    assert reused["reused_lesson_plan"] is True
    assert reused["reused_planning"] is True
    assert no_llm.requests == []


def _pdf_with_figure(path: Path) -> Path:
    """Merge a real raster figure into the first page of the text fixture."""
    image_path = path.parent / "figure.png"
    image = Image.new("RGB", (280, 360), (214, 92, 48))
    draw = ImageDraw.Draw(image)
    draw.ellipse((50, 80, 230, 260), fill=(247, 241, 227))
    image.save(image_path)
    image_pdf = path.parent / "figure-page.pdf"
    image.save(image_pdf, "PDF")

    base = PdfReader(str(FIXTURE))
    overlay = PdfReader(str(image_pdf)).pages[0]
    first = base.pages[0]
    first.merge_page(overlay)
    writer = PdfWriter()
    writer.add_page(first)
    for page in base.pages[1:]:
        writer.add_page(page)
    writer.write(str(path))
    return path


def test_pdf_workflow_attaches_only_reviewed_source_figures(tmp_path):
    pdf_path = _pdf_with_figure(tmp_path / "figured.pdf")
    output = tmp_path / "workflow"
    llm = FakeWorkflowLLM(_planner_payload(), *_planning_responses())
    request = _request(
        pdf_path=pdf_path,
        figure_decisions=(
            FigureUsageDecision(
                figure_id="fig-p1-1",
                usage="source_with_explanation",
                layout="auto",
                reviewed=True,
                reason="Reviewed the probable association against the lesson section.",
            ),
        ),
    )
    workflow = PDFWorkflow(
        request, _settings(tmp_path), output, llm_client=llm
    )

    result = workflow.run(planning_only=True)

    ingestion = json.loads((output / "ingestion.json").read_text())
    assert ingestion["figures"][0]["figure_id"] == "fig-p1-1"
    scene_figures = result.scenes[0]["source_figures"]
    assert len(scene_figures) == 1
    figure = scene_figures[0]
    assert figure["figure_id"] == "fig-p1-1"
    assert figure["page_number"] == 1
    assert figure["association_confidence"] == "probable"
    assert figure["reviewed"] is True
    assert figure["layout"] == "side_by_side"
    assert figure["source_pdf_sha256"] == ingestion["source"]["sha256"]
    assert figure["figure_sha256"] == ingestion["figures"][0]["sha256"]
    assert len(figure["source_pdf_sha256"]) == 64

    decisions = json.loads(
        (output / "figures" / "figure_decisions.json").read_text()
    )
    assert decisions["decisions"][0]["reviewed"] is True
    associations = json.loads(
        (output / "figures" / "figure_associations.json").read_text()
    )
    assert associations["source_pdf_sha256"] == ingestion["source"]["sha256"]
    assert associations["associations"][0]["figure_sha256"] == (
        ingestion["figures"][0]["sha256"]
    )


def test_pdf_workflow_does_not_render_unreviewed_probable_figures(tmp_path):
    pdf_path = _pdf_with_figure(tmp_path / "figured.pdf")
    output = tmp_path / "workflow"
    llm = FakeWorkflowLLM(_planner_payload(), *_planning_responses())
    result = PDFWorkflow(
        _request(pdf_path=pdf_path),
        _settings(tmp_path),
        output,
        llm_client=llm,
    ).run(planning_only=True)

    assert result.scenes[0]["source_figures"] == []
    decisions = json.loads(
        (output / "figures" / "figure_decisions.json").read_text()
    )
    assert decisions["decisions"][0]["usage"] == "preserve_for_review"
    assert decisions["decisions"][0]["reviewed"] is False


def test_rejected_planning_diagnostics_redact_secrets_and_keep_details(tmp_path):
    from ai_video_generator.agents.scene_planning.errors import AgentOutputError

    output = tmp_path / "workflow"
    workflow = PDFWorkflow(
        _request(), _settings(tmp_path), output, llm_client=FakeWorkflowLLM()
    )
    error = AgentOutputError(
        "whiteboard_director_agent",
        "whiteboard plan failed semantic validation: whiteboard.overlap: bad region",
        details=("whiteboard.overlap: regions 'a' and 'b' overlap",),
        raw_output='{"api_key":"super-secret","plan":"invalid"}',
    )

    workflow._write_planning_diagnostics(error)

    diagnostics = list((output / "diagnostics").glob("planning_rejection_*.json"))
    assert len(diagnostics) == 1
    payload = json.loads(diagnostics[0].read_text())
    assert payload["details"] == ["whiteboard.overlap: regions 'a' and 'b' overlap"]
    assert payload["raw_output_chars"] > 0
    assert "super-secret" not in json.dumps(payload)
    assert payload["raw_output_sha256"]
