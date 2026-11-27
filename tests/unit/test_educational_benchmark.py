"""Tests for the educational benchmark dataset, validators, runner, and video eval."""

from __future__ import annotations

import json
from ai_video_generator.education.benchmark import default_benchmark_dir, load_benchmark_suite
from ai_video_generator.education.evidence import (
    BenchmarkEvidence,
    SceneEvidence,
    _merge_scene,
)
from ai_video_generator.education.mathcheck import (
    evaluate_math_check,
    evaluate_expression,
)
from ai_video_generator.education.runner import _build_lesson_plan, _build_scene_set
from ai_video_generator.education.validators import (
    _contradictory_equalities,
    _formula_present,
    _term_present,
    evaluate_case,
)
from ai_video_generator.education.video_eval import evaluate_final_video
from tests.helpers import create_test_clip


def test_core_benchmark_is_versioned_and_covers_required_subjects():
    suite = load_benchmark_suite(default_benchmark_dir())
    assert suite.benchmark_version == "1.0.0"
    assert len(suite.cases) == 12
    ids = {case.case_id for case in suite.cases}
    assert {
        "fractions-core",
        "algebra-linear",
        "geometry-area",
        "coordinate-graph",
        "cs-loop",
        "physics-speed",
        "source-figure-circle",
        "worked-example-equation",
        "multi-concept-fraction-decimal-percent",
        "pdf-mini-lesson",
        "ocr-mixed",
        "cached-demo-fractions",
    } == ids
    assert all(case.expected_objectives for case in suite.cases)
    assert all(case.essential_concepts for case in suite.cases)
    assert all(case.math_checks or case.required_facts for case in suite.cases)
    assert all(case.excerpts for case in suite.cases)
    assert suite.case_by_id("fractions-core").canonical_hash()


def test_math_checks_are_deterministic_and_do_not_guess_unsupported_problems():
    assert evaluate_expression("1/5 + 2/5") == evaluate_expression("3/5")
    assert evaluate_math_check(
        {
            "check_id": "linear",
            "kind": "linear_equation",
            "equation": "2*x + 3 = 11",
            "expected": "4",
        }
    ).status == "pass"
    assert evaluate_math_check(
        {
            "check_id": "wrong",
            "kind": "fraction_arithmetic",
            "expression": "1/5 + 2/5",
            "expected": "1/2",
        }
    ).status == "fail"
    assert evaluate_math_check(
        {
            "check_id": "unsupported",
            "kind": "theorem_proof",
            "expected": "true",
        }
    ).status == "needs_review"


def test_false_arithmetic_equalities_are_detected_but_percentages_are_not_false():
    assert _contradictory_equalities(
        "The false line says 1/5 + 2/5 = 3/10."
    )
    assert not _contradictory_equalities("0.5 = 50% and 1/2 = 0.5")


def test_division_operator_does_not_create_a_false_contradiction():
    assert not _contradictory_equalities(
        "Example: 6 units × 4 units ÷ 2 = 12 square units."
    )
    assert not _contradictory_equalities("1/2 × 6 × 4 = 12")
    # A standalone false statement is still detected.
    assert _contradictory_equalities("2 = 12")


def test_evidence_excludes_generated_axis_tick_labels():
    scene = _merge_scene(
        "scene-001",
        planning={
            "scene": {"scene_id": "scene-001"},
            "script": {"narration": "Plot the point (3,4)."},
            "whiteboard": {
                "diagrams": [
                    {
                        "diagram_type": "coordinate_graph",
                        "objects": [
                            {"object_id": "axis", "role": "axis", "action_ids": ["tick0"]},
                            {"object_id": "point1", "role": "point", "action_ids": ["p1"]},
                        ],
                    }
                ]
            },
        },
        runtime={
            "visual": {
                "drawing_actions": [
                    {"action_id": "tick0", "label": "0"},
                    {"action_id": "p1", "label": "(3,4)"},
                ]
            }
        },
    )

    assert "0" not in scene.visible_texts
    assert "(3,4)" in scene.visible_texts


def test_number_words_and_digits_match_equivalently():
    assert _term_present(
        "A 6 by 4 rectangle has area 24 square units.",
        "twenty-four",
    )
    assert _term_present("The distance is 5 units.", "five")
    assert _formula_present(
        "6 * 4 = 24",
        "six * four = twenty-four",
    )
    assert _formula_present("3^2 + 4^2 = 25", "three squared plus four squared") is False


def test_case_compilation_produces_source_grounded_lesson_and_scene_contracts(tmp_path):
    suite = load_benchmark_suite(default_benchmark_dir())
    case = suite.case_by_id("source-figure-circle")
    lesson = _build_lesson_plan(case)
    scene_set = _build_scene_set(case, tmp_path)
    assert lesson.learning_objectives == case.expected_objectives
    assert lesson.scenes[0].covered_objectives
    assert scene_set.scenes[0].visual.source_figures
    figure = scene_set.scenes[0].visual.source_figures[0]
    assert figure.figure_id == "fig-p1-1"
    assert figure.reviewed is True
    assert (tmp_path / figure.artifact_key).is_file()


def test_evaluation_reports_dimensions_and_missing_artifacts_without_fabrication(tmp_path):
    suite = load_benchmark_suite(default_benchmark_dir())
    case = suite.case_by_id("fractions-core")
    lesson = _build_lesson_plan(case)
    scene_set = _build_scene_set(case, tmp_path)
    workflow = tmp_path / "workflow"
    workflow.mkdir()
    (workflow / "lesson_plan.json").write_text(
        json.dumps(lesson.to_dict(), ensure_ascii=False)
    )
    job = tmp_path / "job"
    job.mkdir()
    (job / "scene_set.json").write_text(
        json.dumps(scene_set.model_dump(mode="json"), ensure_ascii=False)
    )
    evaluation = evaluate_case(
        case,
        workflow_dir=workflow,
        job_dir=job,
        evaluate_video=False,
    )
    names = {dimension.name for dimension in evaluation.dimensions}
    assert {
        "subject_accuracy",
        "source_fidelity",
        "objective_coverage",
        "explanation_quality",
        "visual_pedagogy",
        "narration_quality",
        "agent_consistency",
    } <= names
    assert evaluation.evidence_summary["has_lesson_plan"] is True
    assert evaluation.overall in {
        "ready_for_review",
        "ready_for_educational_use_after_review",
        "needs_human_review",
        "needs_revision",
        "rejected",
    }
    # No MP4 was supplied; the video dimension must not pretend it passed.
    if evaluation.video is not None:
        assert evaluation.video.status in {"not_applicable", "fail"}


def test_final_mp4_inspection_extracts_frames_and_checks_streams(tmp_path, media_tools):
    clip = create_test_clip(
        tmp_path / "job" / "final" / "final.mp4",
        media_tools,
        duration=2.0,
        width=320,
        height=180,
        fps=10,
        audio=True,
    )
    assembly = {
        "duration_seconds": 2.0,
        "scene_order": ["scene-1"],
        "scenes": [{"scene_id": "scene-1", "duration_seconds": 2.0}],
        "intro_included": False,
        "verification": {"audio_not_silent": True},
    }
    (tmp_path / "job" / "final" / "assembly_manifest.json").write_text(
        json.dumps(assembly)
    )
    evidence = BenchmarkEvidence(
        job_dir=tmp_path / "job",
        final_video=clip,
        assembly=assembly,
        scenes=(
            SceneEvidence(
                scene_id="scene-1",
                title="Test",
                narration="This is a test scene narration.",
                target_duration_seconds=2.0,
            ),
        ),
    )
    result = evaluate_final_video(
        evidence,
        media_tools=media_tools,
        output_dir=tmp_path / "evaluation",
    )
    assert result.metrics["video_streams"] == 1
    assert result.metrics["audio_streams"] == 1
    assert result.metrics["frames_extracted"] == 3
    assert any(check.check_id == "video.video_stream" and check.status == "pass" for check in result.checks)
    assert any(check.check_id == "video.blank_frame" for check in result.checks)


def test_planner_schema_exposes_objective_coverage_field():
    from ai_video_generator.agents.planning.schemas import LESSON_PLAN_OUTPUT_SCHEMA

    scene_schema = LESSON_PLAN_OUTPUT_SCHEMA["properties"]["scenes"]["items"]
    assert "covered_objectives" in scene_schema["properties"]
    assert scene_schema["properties"]["covered_objectives"]["maxItems"] == 10


def test_narration_and_objective_validators_catch_missing_duplicate_and_uncovered():
    from ai_video_generator.education.validators import (
        _narration_quality,
        _objective_coverage,
        _subject_accuracy,
    )

    suite = load_benchmark_suite(default_benchmark_dir())
    case = suite.case_by_id("fractions-core")
    scenes = (
        SceneEvidence(
            scene_id="scene-1",
            title="One",
            objective="Identify the numerator and denominator of a fraction.",
            narration="A fraction is part of a whole. The numerator is the top number.",
            target_duration_seconds=8.0,
            measured_duration_seconds=24.0,
            visible_texts=("Numerator = top number",),
        ),
        SceneEvidence(
            scene_id="scene-2",
            title="Two",
            objective="Add fractions with the same denominator.",
            narration="A fraction is part of a whole. The numerator is the top number.",
            target_duration_seconds=8.0,
            measured_duration_seconds=2.0,
            visible_texts=("1/5 + 2/5 = 3/10",),
        ),
        SceneEvidence(scene_id="scene-3", title="Empty", objective="No narration."),
    )
    evidence = BenchmarkEvidence(scenes=scenes)
    narration = _narration_quality(case, evidence)
    assert narration.status == "fail"
    assert any(check.check_id == "narration.scene-3.presence" for check in narration.checks)
    assert any(check.check_id == "narration.duplicate" for check in narration.checks)
    assert any(check.check_id == "narration.scene-1.duration" for check in narration.checks)

    coverage = _objective_coverage(case, evidence)
    assert coverage.status in {"fail", "warning"}
    assert any(check.status == "fail" for check in coverage.checks)

    accuracy = _subject_accuracy(case, evidence)
    assert accuracy.status == "fail"
    assert any(check.status == "fail" and check.severity == "critical" for check in accuracy.checks)


def test_source_claim_and_forbidden_claim_checks_are_explicit():
    from ai_video_generator.education.validators import _source_fidelity, _subject_accuracy

    suite = load_benchmark_suite(default_benchmark_dir())
    case = suite.case_by_id("fractions-core")
    evidence = BenchmarkEvidence(
        scenes=(
            SceneEvidence(
                scene_id="scene-1",
                title="Fractions",
                objective="Identify numerator and denominator.",
                narration="Add the denominators and write 3/10.",
                visible_texts=("3/10",),
                source_ids=("src-frac-1",),
            ),
        )
    )
    accuracy = _subject_accuracy(case, evidence)
    assert any(
        check.check_id == "claim.bad-fraction-sum" and check.status == "fail"
        for check in accuracy.checks
    )
    fidelity = _source_fidelity(case, evidence)
    assert any(
        check.check_id == "source.forbidden.bad-fraction-sum"
        and check.status == "fail"
        for check in fidelity.checks
    )


def test_equation_chain_verifies_equivalent_transformations():
    assert evaluate_math_check(
        {
            "check_id": "chain",
            "kind": "equation_chain",
            "steps": [
                {"equation": "2*x + 3 = 11", "result": "2*x = 8"},
                {"equation": "2*x = 8", "result": "x = 4"},
            ],
            "expected": "4",
        }
    ).status == "pass"
    assert evaluate_math_check(
        {
            "check_id": "bad-chain",
            "kind": "equation_chain",
            "steps": [{"equation": "2*x + 3 = 11", "result": "2*x = 7"}],
            "expected": "4",
        }
    ).status == "fail"


def test_case_record_includes_reproducibility_context(tmp_path):
    suite = load_benchmark_suite(default_benchmark_dir())
    case = suite.case_by_id("fractions-core")
    lesson = _build_lesson_plan(case)
    scene_set = _build_scene_set(case, tmp_path)
    workflow = tmp_path / "workflow"
    workflow.mkdir()
    (workflow / "lesson_plan.json").write_text(json.dumps(lesson.to_dict()))
    job = tmp_path / "job"
    job.mkdir()
    (job / "scene_set.json").write_text(
        json.dumps(scene_set.model_dump(mode="json"))
    )
    evaluation = evaluate_case(
        case,
        workflow_dir=workflow,
        job_dir=job,
        evaluate_video=False,
        run_context={
            "started_at": "2026-11-18T00:00:00+00:00",
            "finished_at": "2026-11-18T00:00:01+00:00",
            "provider": "test-provider",
            "model": "test-model",
            "prompt_versions": {"script": "1.2.0"},
            "schema_versions": {"benchmark": "1.0"},
            "cache_status": "disabled",
        },
    )
    payload = evaluation.to_dict()
    assert payload["provider"] == "test-provider"
    assert payload["model"] == "test-model"
    assert payload["prompt_versions"]["script"] == "1.2.0"
    assert payload["cache_status"] == "disabled"
    assert payload["started_at"] and payload["finished_at"]


def test_source_provenance_resolves_pdf_page_ids_by_page_and_section():
    from ai_video_generator.education.validators import _source_fidelity

    suite = load_benchmark_suite(default_benchmark_dir())
    case = suite.case_by_id("fractions-core")
    lesson_plan = {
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
                        "text": "A fraction is part of a whole.",
                    }
                ],
            },
            {
                "scene_id": "scene-002",
                "source_excerpts": [
                    {
                        "source_id": "src-p2",
                        "reference": {
                            "page_number": 2,
                            "section_title": "Adding Fractions",
                        },
                        "text": "Add the numerators and keep the denominator.",
                    }
                ],
            },
        ]
    }
    evidence = BenchmarkEvidence(
        lesson_plan=lesson_plan,
        scenes=(
            SceneEvidence(
                scene_id="scene-001",
                source_ids=("src-p1",),
                narration="A fraction is part of a whole with equal parts.",
                visible_texts=("numerator", "denominator"),
            ),
            SceneEvidence(
                scene_id="scene-002",
                source_ids=("src-p2",),
                narration="Add the numerators and keep the denominator.",
                visible_texts=("1/5 + 2/5 = 3/5",),
            ),
        ),
    )

    result = _source_fidelity(case, evidence)
    provenance = next(
        check for check in result.checks if check.check_id == "source.provenance"
    )
    assert provenance.status == "pass"
    assert provenance.evidence["resolved_source_aliases"] == {
        "src-frac-1": "src-p1",
        "src-frac-2": "src-p2",
    }


def test_source_provenance_rejects_a_page_mismatch_alias():
    from ai_video_generator.education.validators import _source_fidelity

    suite = load_benchmark_suite(default_benchmark_dir())
    case = suite.case_by_id("fractions-core")
    lesson_plan = {
        "scenes": [
            {
                "scene_id": "scene-001",
                "source_excerpts": [
                    {
                        "source_id": "src-other",
                        "reference": {
                            "page_number": 9,
                            "section_title": "Unrelated section",
                        },
                        "text": "Unrelated.",
                    }
                ],
            }
        ]
    }
    evidence = BenchmarkEvidence(
        lesson_plan=lesson_plan,
        scenes=(
            SceneEvidence(
                scene_id="scene-001",
                source_ids=("src-other",),
                narration="A fraction is part of a whole.",
            ),
        ),
    )

    result = _source_fidelity(case, evidence)
    provenance = next(
        check for check in result.checks if check.check_id == "source.provenance"
    )
    assert provenance.status == "fail"
    assert "src-frac-1" in provenance.evidence["missing_source_ids"]
