"""Tests for deterministic long-form chapter planning and validation."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_video_generator.long_form.models import (
    LongFormChapter,
    LongFormLessonPlan,
    validate_long_form_plan,
)
from ai_video_generator.long_form.planner import (
    LongFormPlanningError,
    allocate_chapter_durations,
    build_long_form_plan,
    chapter_count_for_duration,
)

SOURCE = (
    Path(__file__).resolve().parents[2]
    / "benchmarks"
    / "long_form"
    / "v1"
    / "source"
    / "foundations_math.pdf"
)


def test_chapter_count_matches_duration_milestones():
    assert chapter_count_for_duration(300, 10) == 5
    assert chapter_count_for_duration(600, 10) == 10
    assert chapter_count_for_duration(1800, 10) == 10
    assert chapter_count_for_duration(1800, 20) == 20
    assert chapter_count_for_duration(1800, 3) == 3
    assert chapter_count_for_duration(2400, 30) == 30
    assert chapter_count_for_duration(3600, 30) == 30


def test_long_form_plan_accepts_more_than_thirty_minutes():
    source = SOURCE.with_name("foundations_math_30min_full.pdf")
    plan = build_long_form_plan(
        source,
        requested_duration_seconds=2400,
        lesson_id="test-over-thirty-minutes",
    )

    assert plan.requested_duration_seconds == pytest.approx(2400, abs=0.1)
    assert len(plan.chapters) == 30
    assert sum(chapter.target_duration_seconds for chapter in plan.chapters) == pytest.approx(
        2400, abs=1.0
    )


def test_duration_allocation_preserves_total_and_bounds():
    durations = allocate_chapter_durations([1, 2, 3], 300, minimum_seconds=20)
    assert sum(durations) == pytest.approx(300.0, abs=0.01)
    assert all(value >= 20 for value in durations)
    assert max(durations) - min(durations) > 20


def test_five_minute_plan_is_ordered_and_source_linked():
    plan = build_long_form_plan(
        SOURCE,
        requested_duration_seconds=300,
        lesson_id="test-five",
        lesson_title="Foundations",
    )

    assert len(plan.chapters) == 5
    assert [c.sequence for c in plan.chapters] == [1, 2, 3, 4, 5]
    assert sum(c.target_duration_seconds for c in plan.chapters) == pytest.approx(
        300.0, abs=0.1
    )
    assert all(c.source_excerpt_ids for c in plan.chapters)
    assert all(c.learning_objectives for c in plan.chapters)
    assert all(c.required_examples >= 1 for c in plan.chapters)
    assert plan.chapters[1].dependencies == [plan.chapters[0].chapter_id]
    assert validate_long_form_plan(plan).is_valid


def test_thirty_minute_plan_uses_all_ten_chapters():
    plan = build_long_form_plan(
        SOURCE,
        requested_duration_seconds=1800,
        lesson_id="test-thirty",
    )

    assert len(plan.chapters) == 10
    assert sum(c.target_duration_seconds for c in plan.chapters) == pytest.approx(
        1800.0, abs=0.1
    )
    assert validate_long_form_plan(plan).is_valid


def test_insufficient_source_for_duration_is_rejected(tmp_path):
    small = tmp_path / "small.pdf"
    import reportlab.pdfgen.canvas as canvas

    pdf = canvas.Canvas(str(small))
    pdf.drawString(72, 720, "Chapter 1: Tiny")
    pdf.drawString(72, 700, "One short sentence.")
    pdf.save()

    with pytest.raises(LongFormPlanningError, match="Add more source material"):
        build_long_form_plan(
            small,
            requested_duration_seconds=1800,
            lesson_id="too-small",
        )


def _plan_with_chapters() -> LongFormLessonPlan:
    chapters = [
        LongFormChapter(
            chapter_id="ch01",
            sequence=1,
            title="One",
            page_start=1,
            page_end=1,
            source_pages=[1],
            source_excerpt_ids=["src-p1"],
            learning_objectives=["Explain one."],
            concepts=["one"],
            target_duration_seconds=150,
            expected_scene_count=3,
        ),
        LongFormChapter(
            chapter_id="ch02",
            sequence=2,
            title="Two",
            page_start=2,
            page_end=2,
            source_pages=[2],
            source_excerpt_ids=["src-p2"],
            learning_objectives=["Explain two."],
            concepts=["two"],
            target_duration_seconds=150,
            expected_scene_count=3,
            dependencies=["ch01"],
        ),
    ]
    return LongFormLessonPlan(
        lesson_id="lesson",
        title="Lesson",
        document_id="doc",
        source_sha256="a" * 64,
        requested_duration_seconds=300,
        chapters=chapters,
    )


def test_validation_rejects_duplicate_pages_and_bad_dependency():
    plan = _plan_with_chapters()
    payload = plan.to_dict()
    payload["chapters"][1]["source_pages"] = [1]
    payload["chapters"][1]["dependencies"] = ["ch99"]
    import json

    broken = LongFormLessonPlan.from_dict(json.loads(json.dumps(payload)))
    result = validate_long_form_plan(broken, available_pages=[1, 2])

    codes = {issue.code for issue in result.issues}
    assert "content.duplicate_pages" in codes
    assert "dependency.invalid" in codes


def test_validation_rejects_unbalanced_and_empty_chapter():
    plan = _plan_with_chapters()
    payload = plan.to_dict()
    payload["chapters"][0]["target_duration_seconds"] = 280
    payload["chapters"][1]["target_duration_seconds"] = 20
    payload["chapters"][1]["learning_objectives"] = [" "]
    import json

    broken = LongFormLessonPlan.from_dict(json.loads(json.dumps(payload)))
    result = validate_long_form_plan(broken)

    codes = {issue.code for issue in result.issues}
    assert "duration.unbalanced" in codes
    assert "objectives.missing" in codes


def test_thirty_page_workbook_uses_thirty_one_minute_chapters():
    source = SOURCE.with_name("foundations_math_30min_full.pdf")
    plan = build_long_form_plan(
        source,
        requested_duration_seconds=1800,
        lesson_id="test-thirty-chapters",
    )
    assert len(plan.chapters) == 30
    assert sum(c.target_duration_seconds for c in plan.chapters) == pytest.approx(
        1800.0, abs=0.2
    )
    assert len({c.title for c in plan.chapters}) == 30


def test_terminology_glossary_is_deterministic_and_language_independent():
    english = build_long_form_plan(
        SOURCE,
        requested_duration_seconds=300,
        lesson_id="test-glossary-en",
    )
    arabic = build_long_form_plan(
        SOURCE,
        requested_duration_seconds=300,
        lesson_id="test-glossary-ar",
        language="ar-EG",
    )

    assert english.terminology == arabic.terminology
    assert "fraction" in english.terminology
    assert "denominator" in english.terminology
