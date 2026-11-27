"""Validator-level provenance regression tests for source fidelity."""

from __future__ import annotations

from ai_video_generator.education.benchmark import (
    default_benchmark_dir,
    load_benchmark_suite,
)
from ai_video_generator.education.evidence import BenchmarkEvidence, SceneEvidence
from ai_video_generator.education.provenance import (
    PROVENANCE_REPORT_NAME,
    ProvenanceReport,
    SourceRecord,
    build_scene_provenance,
    write_provenance_report,
)
from ai_video_generator.education.validators import _source_fidelity

LESSON_PLAN = {
    "scenes": [
        {
            "scene_id": "scene-001",
            "source_excerpts": [
                {
                    "source_id": "src-p1",
                    "reference": {
                        "page_number": 1,
                        "section_title": "What Is a Fraction?",
                    },
                    "text": (
                        "What Is a Fraction?\n"
                        "A fraction represents a part of a whole.\n"
                        "The numerator is the top number.\n"
                        "The denominator is the bottom number."
                    ),
                }
            ],
        }
    ]
}


def _fractions_case():
    return load_benchmark_suite(default_benchmark_dir()).case_by_id(
        "fractions-core"
    )


def _checks(result, check_id):
    return [check for check in result.checks if check.check_id == check_id]


def test_unmarked_fraction_value_outside_the_source_fails():
    evidence = BenchmarkEvidence(
        lesson_plan=LESSON_PLAN,
        scenes=(
            SceneEvidence(
                scene_id="scene-001",
                narration="A fraction represents a part of a whole.",
                visible_texts=("3/5",),
                source_ids=("src-p1",),
            ),
        ),
    )
    result = _source_fidelity(_fractions_case(), evidence)
    values = _checks(result, "source.provenance.diagram_values")
    assert values and values[0].status == "fail"
    assert values[0].evidence["failures"][0]["text"] == "3/5"


def test_example_marked_fraction_value_passes_with_a_source_reference():
    evidence = BenchmarkEvidence(
        lesson_plan=LESSON_PLAN,
        scenes=(
            SceneEvidence(
                scene_id="scene-001",
                narration="A fraction represents a part of a whole.",
                visible_texts=("For example, 3/5.",),
                source_ids=("src-p1",),
            ),
        ),
    )
    result = _source_fidelity(_fractions_case(), evidence)
    values = _checks(result, "source.provenance.diagram_values")
    assert values and values[0].status == "pass"
    references = _checks(result, "source.provenance.references")
    assert references and references[0].status == "pass"


def test_numeric_narration_claim_outside_the_source_fails():
    evidence = BenchmarkEvidence(
        lesson_plan=LESSON_PLAN,
        scenes=(
            SceneEvidence(
                scene_id="scene-001",
                narration="One fifth plus two fifths equals three fifths.",
                source_ids=("src-p1",),
            ),
        ),
    )
    result = _source_fidelity(_fractions_case(), evidence)
    statements = _checks(result, "source.provenance.statements")
    assert statements and statements[0].status == "fail"


def test_source_id_confusion_is_reported():
    evidence = BenchmarkEvidence(
        lesson_plan=LESSON_PLAN,
        scenes=(
            SceneEvidence(
                scene_id="scene-001",
                narration="A fraction represents a part of a whole.",
                source_ids=("src-p2",),
            ),
        ),
    )
    result = _source_fidelity(_fractions_case(), evidence)
    source_ids = _checks(result, "source.provenance.source_ids")
    assert source_ids and source_ids[0].status == "fail"
    assert source_ids[0].evidence["failures"][0]["source_id"] == "src-p2"


def test_missing_provenance_report_is_a_review_warning_not_a_false_pass():
    evidence = BenchmarkEvidence(
        lesson_plan=LESSON_PLAN,
        scenes=(
            SceneEvidence(
                scene_id="scene-001",
                narration="A fraction represents a part of a whole.",
                source_ids=("src-p1",),
            ),
        ),
    )
    result = _source_fidelity(_fractions_case(), evidence)
    report = _checks(result, "source.provenance.report")
    assert report and report[0].status == "needs_review"
    assert "recomputed" in report[0].message


def test_persisted_provenance_report_in_the_planning_dir_is_verified(tmp_path):
    narration = "A fraction represents a part of a whole."
    source = SourceRecord(
        source_id="src-p1",
        text=LESSON_PLAN["scenes"][0]["source_excerpts"][0]["text"],
        page_number=1,
        section_title="What Is a Fraction?",
    )
    scene = build_scene_provenance(
        scene_id="scene-001",
        sources=[source],
        narration=narration,
        cited_source_ids=("src-p1",),
    )
    planning = tmp_path / "planning"
    planning.mkdir()
    write_provenance_report(
        planning / PROVENANCE_REPORT_NAME,
        ProvenanceReport(lesson_id="lesson-1", scenes=(scene,)),
    )
    evidence = BenchmarkEvidence(
        workflow_dir=tmp_path,
        lesson_plan=LESSON_PLAN,
        scenes=(
            SceneEvidence(
                scene_id="scene-001",
                narration=narration,
                source_ids=("src-p1",),
            ),
        ),
    )
    result = _source_fidelity(_fractions_case(), evidence)
    report = _checks(result, "source.provenance.report")
    assert report and report[0].status == "pass"
    assert report[0].evidence["path"] == str(
        planning / PROVENANCE_REPORT_NAME
    )
