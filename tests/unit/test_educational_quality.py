"""Tests for separate educational-quality dimensions."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from ai_video_generator.video.educational_quality import (
    evaluate_educational_quality,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEMO = REPO_ROOT / "examples" / "demo_lesson"


def test_missing_learning_objectives_is_a_failure():
    checks, coverage = evaluate_educational_quality(workflow_dir=DEMO)
    assert coverage["objectives"] == "fail"
    assert any(check.name == "education.objectives" and check.status == "fail" for check in checks)
    assert coverage["source_grounding"] == "pass"


def test_quality_dimensions_are_reported_separately(tmp_path):
    workflow = tmp_path / "workflow"
    workflow.mkdir()
    plan = json.loads((DEMO / "lesson_plan.json").read_text())
    plan["learning_objectives"] = [
        "Identify the numerator and denominator.",
        "Add fractions with a common denominator.",
    ]
    (workflow / "lesson_plan.json").write_text(json.dumps(plan))
    shutil.copytree(DEMO / "planning", workflow / "planning")

    checks, coverage = evaluate_educational_quality(workflow_dir=workflow)
    names = {check.name for check in checks}
    assert "education.objectives" in names
    assert "education.source_grounding" in names
    assert "education.visual_relevance" in names
    assert "education.narration" in names
    assert "education.diagram_intent" in names
    assert coverage["objectives"] == "pass"
    assert coverage["source_grounding"] == "pass"


def test_no_artifacts_is_an_explicit_warning():
    checks, coverage = evaluate_educational_quality()
    assert coverage == {}
    assert checks[0].status == "warning"
    assert "lesson plan is unavailable" in checks[0].message


def test_pdf_quality_report_integrates_education_dimensions_and_gate():
    from ai_video_generator.video.quality_report import evaluate_pdf_workflow

    report = evaluate_pdf_workflow(workflow_dir=DEMO)
    assert "education" in report.coverage
    assert "quality_gate" in report.coverage
    assert report.coverage["quality_gate"] in {"blocked", "review_required", "passed"}
