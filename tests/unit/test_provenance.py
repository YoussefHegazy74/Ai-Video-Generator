"""Tests for deterministic educational provenance classification."""

from __future__ import annotations

import json
from types import SimpleNamespace

from ai_video_generator.education.provenance import (
    DERIVED_EXPLANATION,
    ILLUSTRATIVE_EXAMPLE,
    PROVENANCE_REPORT_NAME,
    SOURCE_SUPPORTED,
    UNSUPPORTED,
    ProvenanceReport,
    SceneProvenance,
    SourceRecord,
    build_scene_provenance,
    check_source_id,
    classify_diagram_value,
    classify_statement,
    normalize_for_matching,
    numeric_tokens,
    _whiteboard_visible_texts,
    write_provenance_report,
)
from ai_video_generator.models.lesson_plan import (
    AudienceLevel,
    PersonalizationBrief,
    SceneBrief,
)
from ai_video_generator.models.scene import (
    KeyPoint,
    NarrationSegment,
    PageRange,
    ScenePlanningInput,
    SceneScript,
)
from ai_video_generator.models.source import SourceExcerpt, SourceReference
from ai_video_generator.whiteboard.semantic_plan import (
    SemanticWhiteboardPlan,
    compile_semantic_whiteboard,
)

PAGE_ONE = SourceRecord(
    source_id="src-p1",
    text=(
        "What Is a Fraction?\n"
        "A fraction represents a part of a whole.\n"
        "The numerator is the top number.\n"
        "The denominator is the bottom number."
    ),
    page_number=1,
    section_title="What Is a Fraction?",
)
PAGE_TWO = SourceRecord(
    source_id="src-p2",
    text=(
        "Adding Fractions\n"
        "To add fractions with the same denominator, add the numerators.\n"
        "Keep the denominator unchanged.\n"
        "One fifth plus two fifths equals three fifths."
    ),
    page_number=2,
    section_title="Adding Fractions",
)


def test_fraction_words_and_trailing_punctuation_normalize_to_one_token():
    assert normalize_for_matching(
        "One fifth plus two fifths equals three fifths."
    ) == "1/5 + 2/5 = 3/5."
    assert numeric_tokens(
        "One fifth plus two fifths equals three fifths."
    ) == ("1/5", "2/5", "3/5")
    assert numeric_tokens("The value is 3/5.") == ("3/5",)
    assert numeric_tokens("See page 2 and source-p1.") == ()


def test_source_supported_derived_illustrative_and_unsupported_are_distinct():
    exact = classify_statement(
        "A fraction represents a part of a whole.", [PAGE_ONE]
    )
    assert exact.classification == SOURCE_SUPPORTED
    assert exact.source_ids == ("src-p1",)
    assert exact.page_numbers == (1,)

    derived = classify_statement(
        "A fraction is a part of a whole.", [PAGE_ONE]
    )
    assert derived.classification == DERIVED_EXPLANATION
    assert derived.source_ids == ("src-p1",)

    illustrative = classify_statement(
        "For example, one fifth plus two fifths equals three fifths.",
        [PAGE_ONE],
    )
    assert illustrative.classification == ILLUSTRATIVE_EXAMPLE
    assert illustrative.source_ids == ("src-p1",)

    unsupported = classify_statement(
        "One fifth plus two fifths equals three fifths.", [PAGE_ONE]
    )
    assert unsupported.classification == UNSUPPORTED
    assert unsupported.reason


def test_statement_quoted_from_a_source_sentence_is_supported():
    statement = (
        "From page 2, we see the instruction: 'To add fractions with the same "
        "denominator, add the numerators.' This is our key point."
    )
    result = classify_statement(statement, [PAGE_TWO])
    assert result.classification == SOURCE_SUPPORTED
    assert result.source_ids == ("src-p2",)


def test_count_descriptor_is_not_a_mathematical_claim():
    result = classify_statement(
        "Let's learn how to add two fractions when they have the same "
        "denominator.",
        [PAGE_TWO],
    )
    assert result.classification == UNSUPPORTED
    assert result.numeric_tokens == ()

    measured = classify_statement(
        "The area is 2 square units.", [PAGE_ONE]
    )
    assert measured.numeric_tokens == ("2",)


def test_diagram_values_are_supported_derived_or_marked_illustrative():
    supported = classify_diagram_value("3/5", [PAGE_TWO])
    assert supported.classification == SOURCE_SUPPORTED

    derived = classify_diagram_value(
        "24",
        [
            SourceRecord(
                "src-geo",
                "A rectangle that is 6 units long and 4 units wide has an area "
                "of 24 square units.",
            )
        ],
    )
    assert derived.classification == SOURCE_SUPPORTED

    equation = classify_diagram_value(
        "6 * 4 = 24",
        [
            SourceRecord(
                "src-geo",
                "The area of a rectangle is length times width. A rectangle "
                "that is 6 units long and 4 units wide has an area of 24 "
                "square units.",
            )
        ],
    )
    assert equation.classification == SOURCE_SUPPORTED

    invented = classify_diagram_value("3/5", [PAGE_ONE])
    assert invented.classification == UNSUPPORTED

    marked = classify_diagram_value(
        "3/5", [PAGE_ONE], presented_as_example=True
    )
    assert marked.classification == ILLUSTRATIVE_EXAMPLE
    assert marked.source_ids == ("src-p1",)

    marked_label = classify_diagram_value(
        "3/5", [PAGE_ONE], context="For example, 3/5."
    )
    assert marked_label.classification == ILLUSTRATIVE_EXAMPLE


def test_source_id_check_rejects_unknown_ids_and_page_mismatches():
    unknown = check_source_id("src-missing", [PAGE_ONE])
    assert unknown["valid"] is False
    mismatch = check_source_id("src-p1", [PAGE_ONE], cited_page=2)
    assert mismatch["valid"] is False
    assert "page 2" in mismatch["reason"]
    valid = check_source_id("src-p1", [PAGE_ONE], cited_page=1)
    assert valid["valid"] is True


def test_scene_provenance_records_every_statement_and_numeric_value():
    result = build_scene_provenance(
        scene_id="scene-001",
        sources=[PAGE_ONE],
        narration=(
            "A fraction represents a part of a whole. "
            "For example, 3/5 is shaded."
        ),
        visible_texts=("3/5", "numerator"),
        cited_source_ids=("src-p1",),
    )
    assert [item.classification for item in result.statements] == [
        SOURCE_SUPPORTED,
        ILLUSTRATIVE_EXAMPLE,
    ]
    assert result.diagram_values[0].classification == ILLUSTRATIVE_EXAMPLE
    assert result.diagram_values[0].source_ids == ("src-p1",)
    assert result.source_id_checks[0]["valid"] is True
    assert result.summary[SOURCE_SUPPORTED] == 1


def test_example_caption_protects_raw_diagram_label_from_unsupported():
    result = build_scene_provenance(
        scene_id="scene-001",
        sources=[PAGE_ONE],
        narration="A fraction represents a part of a whole.",
        visible_texts=(
            "1/2",
            "For example, the whole is divided into two equal parts, "
            "and 1/2 is shaded.",
        ),
    )
    labels = {record.text: record.classification for record in result.diagram_values}
    assert labels["1/2"] == ILLUSTRATIVE_EXAMPLE
    assert result.summary[UNSUPPORTED] == 0
    assert all(
        record.source_ids
        for record in result.diagram_values
        if record.classification == ILLUSTRATIVE_EXAMPLE
    )


def test_report_serialization_contains_counts_and_references(tmp_path):
    scene = build_scene_provenance(
        scene_id="scene-001",
        sources=[PAGE_ONE],
        narration="A fraction represents a part of a whole.",
        visible_texts=("3/5",),
    )
    report = ProvenanceReport(
        lesson_id="lesson-1", scenes=(scene,)
    )
    path = tmp_path / PROVENANCE_REPORT_NAME
    payload = write_provenance_report(path, report)
    assert path.is_file()
    assert payload["schema_version"] == "1.0"
    assert payload["summary"][SOURCE_SUPPORTED] == 1
    assert json.loads(path.read_text(encoding="utf-8")) == payload


def _planning_input(excerpts: tuple[SourceExcerpt, ...]) -> ScenePlanningInput:
    brief = SceneBrief(
        scene_id="scene-001",
        sequence=1,
        title="What Is a Fraction?",
        objective="Explain fractions.",
        topics=("fraction",),
        target_duration_seconds=12.0,
        source_excerpts=excerpts,
    )
    return ScenePlanningInput(
        lesson_id="lesson-1",
        scene=brief,
        preferences=PersonalizationBrief(
            audience_level=AudienceLevel.BEGINNER,
            language="en",
            teaching_style="clear step-by-step explanation",
        ),
        selected_pages=(PageRange(1, 2),),
    )


def _excerpt(source_id: str, page: int, text: str) -> SourceExcerpt:
    return SourceExcerpt(
        source_id=source_id,
        reference=SourceReference(
            document_id="mini_lesson", page_number=page
        ),
        text=text,
    )


def _script() -> SceneScript:
    return SceneScript(
        scene_id="scene-001",
        language="en",
        segments=(
            NarrationSegment(
                segment_id="seg-1",
                text="A fraction represents a part of a whole.",
                estimated_duration_seconds=5.0,
                key_point_ids=("kp-1",),
            ),
        ),
        key_points=(
            KeyPoint(
                key_point_id="kp-1",
                text="A fraction represents a part of a whole.",
                source_ids=("src-p1",),
            ),
        ),
    )


def _semantic() -> SemanticWhiteboardPlan:
    return SemanticWhiteboardPlan(
        scene_id="scene-001",
        steps=[
            {
                "step_id": "step-1",
                "segment_id": "seg-1",
                "text": "A fraction represents a part of a whole.",
                "diagram_id": "diagram-1",
            }
        ],
        diagrams=[
            {
                "diagram_id": "diagram-1",
                "diagram_type": "fraction_bar",
                "purpose": "Show equal parts.",
                "segment_id": "seg-1",
                "data": {"partitions": 5, "selected_partitions": 3},
            }
        ],
    )


def test_compiler_marks_unsupported_fraction_as_an_example():
    page_one = _excerpt("src-p1", 1, PAGE_ONE.text)
    plan = compile_semantic_whiteboard(
        _semantic(),
        script=_script(),
        planning_input=_planning_input((page_one,)),
    )
    texts = [action.text for action in plan.drawing.actions if action.text]
    assert any(text.startswith("For example,") for text in texts)
    assert "3/5" in " ".join(texts)
    assert plan.diagrams[0].purpose.endswith("(illustrative example)")
    assert any(
        "illustrative_example 3/5" in note
        and "src-p1" in note
        for note in plan.presentation_notes
    )


def test_compiler_does_not_mark_source_supported_fraction_as_an_example():
    page_one = _excerpt("src-p1", 1, PAGE_ONE.text)
    page_two = _excerpt("src-p2", 2, PAGE_TWO.text)
    plan = compile_semantic_whiteboard(
        _semantic(),
        script=_script(),
        planning_input=_planning_input((page_one, page_two)),
    )
    texts = [action.text for action in plan.drawing.actions if action.text]
    assert not any(text.startswith("For example,") for text in texts)
    assert not plan.diagrams[0].purpose.endswith("(illustrative example)")
    assert not any("illustrative_example" in note for note in plan.presentation_notes)


GEOMETRY_SOURCE = SourceRecord(
    source_id="src-geo-1",
    text=(
        "Area of Rectangles and Triangles\n"
        "The area of a rectangle is length times width. A rectangle that is "
        "6 units long and 4 units wide has an area of 24 square units.\n"
        "The area of a triangle is one half times base times height. A "
        "triangle with base 6 units and height 4 units has an area of 12 "
        "square units.\n"
        "Area is measured in square units. Perimeter is a different "
        "measurement and is not the same as area."
    ),
    page_number=1,
    section_title="Area",
)

COORDINATE_SOURCE = SourceRecord(
    source_id="src-coord-1",
    text=(
        "Distance on the Coordinate Plane\n"
        "An ordered pair names a point by an x-coordinate and a y-coordinate. "
        "The origin is (0,0).\n"
        "The point (3,4) is 3 units right and 4 units up from the origin. The "
        "distance between (0,0) and (3,4) is 5 units.\n"
        "To check the distance, compute 3 squared plus 4 squared. This equals "
        "9 + 16 = 25. The square root of 25 is 5."
    ),
    page_number=1,
    section_title="Coordinate distance",
)


def test_geometry_lesson_values_and_narration_need_no_example_marking():
    result = build_scene_provenance(
        scene_id="scene-001",
        sources=[GEOMETRY_SOURCE],
        narration=(
            "The area of a rectangle is length times width. A rectangle six "
            "units long and four units wide has area twenty-four square units."
        ),
        visible_texts=("6", "4", "Area = 6 * 4 = 24", "24"),
        cited_source_ids=("src-geo-1",),
    )
    assert UNSUPPORTED not in {item.classification for item in result.statements}
    assert UNSUPPORTED not in {
        item.classification for item in result.diagram_values
    }
    assert result.source_id_checks[0]["valid"] is True
    for record in (*result.statements, *result.diagram_values):
        if record.classification in {DERIVED_EXPLANATION, ILLUSTRATIVE_EXAMPLE}:
            assert record.source_ids == ("src-geo-1",)


def test_geometry_triangle_formula_is_source_supported():
    record = classify_diagram_value("Area = 1/2 * 6 * 4 = 12", [GEOMETRY_SOURCE])
    assert record.classification == SOURCE_SUPPORTED
    assert record.source_ids == ("src-geo-1",)


def test_coordinate_lesson_values_and_narration_need_no_example_marking():
    result = build_scene_provenance(
        scene_id="scene-002",
        sources=[COORDINATE_SOURCE],
        narration=(
            "The distance between (0,0) and (3,4) is 5 units. To check the "
            "distance, compute 3 squared plus 4 squared. This equals "
            "9 + 16 = 25. The square root of 25 is 5."
        ),
        visible_texts=("(3,4)", "5", "3^2 + 4^2 = 25", "sqrt(25) = 5"),
        cited_source_ids=("src-coord-1",),
    )
    assert UNSUPPORTED not in {item.classification for item in result.statements}
    assert UNSUPPORTED not in {
        item.classification for item in result.diagram_values
    }
    assert result.summary[DERIVED_EXPLANATION] >= 0
    assert all(
        record.source_ids
        for record in result.diagram_values
        if record.classification == DERIVED_EXPLANATION
    )


def test_generated_axis_ticks_are_not_treated_as_educational_claims():
    whiteboard = SimpleNamespace(
        drawing=SimpleNamespace(
            actions=[
                SimpleNamespace(action_id="bar1", text="", label="3/5"),
                SimpleNamespace(action_id="tick0", text="", label="0"),
            ]
        ),
        diagrams=[
            SimpleNamespace(
                diagram_type="number_line",
                objects=(
                    SimpleNamespace(
                        object_id="tick0",
                        role="line",
                        action_ids=("tick0",),
                    ),
                    SimpleNamespace(
                        object_id="point1",
                        role="point",
                        action_ids=("point1",),
                    ),
                ),
                labels=(
                    SimpleNamespace(text="0", target_object_id="tick0"),
                    SimpleNamespace(text="2.4", target_object_id="tick0"),
                    SimpleNamespace(text="(3,4)", target_object_id="point1"),
                ),
            )
        ],
    )

    assert _whiteboard_visible_texts(whiteboard) == ["3/5", "(3,4)"]


def test_fraction_page_two_supports_the_worked_example_page_one_does_not():
    page_one_only = build_scene_provenance(
        scene_id="scene-001",
        sources=[PAGE_ONE],
        narration="One fifth plus two fifths equals three fifths.",
        visible_texts=("3/5",),
        cited_source_ids=("src-p1",),
    )
    page_two_only = build_scene_provenance(
        scene_id="scene-002",
        sources=[PAGE_TWO],
        narration="One fifth plus two fifths equals three fifths.",
        visible_texts=("3/5",),
        cited_source_ids=("src-p2",),
    )
    assert page_one_only.statements[0].classification == UNSUPPORTED
    assert page_one_only.diagram_values[0].classification == UNSUPPORTED
    assert page_two_only.statements[0].classification == SOURCE_SUPPORTED
    assert page_two_only.diagram_values[0].classification == SOURCE_SUPPORTED
    assert page_two_only.statements[0].page_numbers == (2,)


def test_true_derived_equation_gets_source_context():
    result = classify_statement(
        "C = 2 × 3.14 × 3 = 18.84",
        [SourceRecord(source_id="src-p9", text="A circle with radius 3 has circumference about 18.84.", page_number=9)],
    )
    assert result.classification == DERIVED_EXPLANATION
    assert result.source_ids


def test_false_equation_is_not_upgraded():
    result = classify_statement(
        "2 + 2 = 5",
        [SourceRecord(source_id="src-1", text="Two plus two equals four.", page_number=1)],
    )
    assert result.classification == UNSUPPORTED


def test_consistent_diagram_equation_without_lexical_match_is_derived():
    result = classify_diagram_value(
        "A = 3.14 × 3^2 = 28.26",
        [SourceRecord(source_id="src-p9", text="The area is about 28.26 square units.", page_number=9)],
    )
    assert result.classification == DERIVED_EXPLANATION
    assert result.source_ids


def test_arabic_spoken_arithmetic_is_classified_as_derived():
    source = SourceRecord(
        source_id="src-dec",
        text="The decimals 1.25 and 0.4 can be added using place value.",
        page_number=3,
        section_title="Decimals",
    )
    result = classify_statement(
        "يعني 1.25 زائد 0.4 يساوي 1.65.", [source]
    )
    assert result.classification == DERIVED_EXPLANATION


def test_equivalent_decimal_forms_are_classified_as_derived():
    source = SourceRecord(
        source_id="src-dec",
        text="The decimals 0.5 and 0.50 name the same value.",
        page_number=3,
        section_title="Decimals",
    )
    result = classify_statement(
        "والأصفار الزائدة في الآخر مش بتغير القيمة: 0.5 زي 0.50 بالظبط.",
        [source],
    )
    assert result.classification == DERIVED_EXPLANATION


def test_arabic_example_marker_is_illustrative_not_unsupported():
    source = SourceRecord(
        source_id="src-frac",
        text="Equivalent fractions name the same value, such as one half and two quarters.",
        page_number=1,
        section_title="Fractions",
    )
    result = classify_statement(
        "مثال: واحد على اتنين يساوي اتنين على أربعة.", [source]
    )
    assert result.classification in {SOURCE_SUPPORTED, ILLUSTRATIVE_EXAMPLE}
