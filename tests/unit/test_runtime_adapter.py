"""Tests for the planning-to-runtime scene adapter.

Responsibility: verify the contract bridge from ``ScenePackage`` to the runtime
``SceneSpec``/``SceneSet`` without media work.
Workflow: unit tests over deterministic planning fixtures.
Inputs: conftest planning script, whiteboard, and visual plans.
Outputs: assertions on narration, provenance, text, ordering, and typed errors.
Interacts with: ``agents.orchestration.runtime_adapter``, ``video.scene_contract``,
and ``video.generation_contract``.
"""

from __future__ import annotations

import copy
from dataclasses import replace
from typing import Any

import pytest

from ai_video_generator.agents.orchestration.runtime_adapter import (
    RuntimeAdapterError,
    RuntimeSceneOptions,
    SceneRuntimeAdapter,
)
from ai_video_generator.models.lesson_plan import LessonPlan
from ai_video_generator.models.scene import SceneScript
from ai_video_generator.models.visual_plan import VisualPlan
from ai_video_generator.video.scene_contract import ScenePackage
from ai_video_generator.video.scene_timing import (
    DurationLimits,
    build_scene_timeline,
)
from ai_video_generator.whiteboard.plan import WhiteboardPlan

LIMITS = DurationLimits(minimum_seconds=5.0, maximum_seconds=120.0)


def _script(payload: dict[str, Any]) -> SceneScript:
    return SceneScript.from_dict(copy.deepcopy(payload))


def _visual(scene_id: str = "scene-001", *exact_text: str) -> VisualPlan:
    item: dict[str, Any] = {
        "visual_id": "vis-1",
        "purpose": "explain_concept",
        "kind": "diagram",
        "description": "Show how layers pass information forward.",
        "segment_ids": ["seg-1"],
        "key_point_ids": ["kp-1"],
        "source_ids": ["src-1"],
    }
    if exact_text:
        item["exact_text"] = list(exact_text)
    return VisualPlan.from_dict({"scene_id": scene_id, "items": [item]})


def _package(
    planning_input,
    script: SceneScript,
    whiteboard: WhiteboardPlan,
    visual: VisualPlan | None = None,
) -> ScenePackage:
    script = copy.deepcopy(script)
    timeline = build_scene_timeline(
        script,
        LIMITS,
        target_duration_seconds=planning_input.scene.target_duration_seconds,
    )
    return ScenePackage(
        lesson_id=planning_input.lesson_id,
        scene_id=script.scene_id,
        script=script,
        visual=visual or _visual(script.scene_id, "E = mc^2"),
        whiteboard=whiteboard,
        timeline=timeline,
        source_excerpts=planning_input.scene.source_excerpts,
    )


def _lesson_plan(planning_input) -> LessonPlan:
    return LessonPlan(
        lesson_id=planning_input.lesson_id,
        title="Neural Networks",
        selected_pages=planning_input.selected_pages,
        preferences=planning_input.preferences,
        scenes=(planning_input.scene,),
    )


def test_scene_adaptation_preserves_narration_and_provenance(
    planning_input, script_payload, whiteboard_payload
):
    script = _script(script_payload)
    whiteboard = WhiteboardPlan.from_dict(copy.deepcopy(whiteboard_payload))
    package = _package(planning_input, script, whiteboard)

    scene = SceneRuntimeAdapter().adapt_scene(
        package, planning_input.scene, scene_index=0
    )

    assert scene.scene_id == "scene-001"
    assert scene.scene_index == 0
    assert scene.title == planning_input.scene.title
    assert scene.learning_objective == planning_input.scene.objective
    assert scene.narration == script.narration
    assert scene.target_duration_seconds == pytest.approx(30.0)
    # The source section title equals the scene title and is not duplicated in
    # the assembly overlay label.
    assert scene.section_title is None
    assert len(scene.source_references) == 2
    first = scene.source_references[0]
    assert first.document_id == "book-1"
    assert first.page_numbers == [12]
    assert first.reference == "Neural Networks"
    assert first.excerpt == planning_input.scene.source_excerpts[0].text
    assert scene.visual.whiteboard_style == "clean_whiteboard"
    assert scene.status.value == "pending"


def test_arabic_runtime_can_preserve_standard_english_terms(
    planning_input, script_payload, whiteboard_payload
):
    script_data = copy.deepcopy(script_payload)
    script_data["language"] = "ar-EG"
    script_data["segments"][0]["text"] = (
        "الـ Machine Learning أو تعلم الآلة، فكرته إن الكمبيوتر بيتعلم "
        "من الأمثلة والبيانات."
    )
    script = _script(script_data)
    whiteboard = WhiteboardPlan.from_dict(copy.deepcopy(whiteboard_payload))
    package = _package(planning_input, script, whiteboard)

    preserved = SceneRuntimeAdapter().adapt_scene(
        package,
        planning_input.scene,
        scene_index=0,
        options=RuntimeSceneOptions(preserve_english_terms=True),
        language="ar-EG",
    )
    mapped = SceneRuntimeAdapter().adapt_scene(
        package,
        planning_input.scene,
        scene_index=0,
        options=RuntimeSceneOptions(preserve_english_terms=False),
        language="ar-EG",
    )

    assert "Machine Learning" in preserved.speech_narration
    assert "تعلّم الآلة" not in preserved.speech_narration
    assert preserved.narration_segments[0].terminology_source == (
        "preserve_english_terms"
    )
    assert "تعلّم الآلة" in mapped.speech_narration
    assert mapped.narration_segments[0].terminology_source == "terminology_map"


def test_scene_adaptation_builds_visual_text_from_whiteboard_and_visual_plan(
    planning_input, script_payload, whiteboard_payload
):
    whiteboard = WhiteboardPlan.from_dict(copy.deepcopy(whiteboard_payload))
    package = _package(
        planning_input,
        _script(script_payload),
        whiteboard,
        _visual("scene-001", "E = mc^2", "Neural network = connected layers"),
    )

    scene = SceneRuntimeAdapter().adapt_scene(
        package, planning_input.scene, scene_index=0
    )

    texts = [element.text for element in scene.visual.text_elements]
    assert texts == [
        "Neural network = connected layers",
        "Training adjusts weights",
        "Predict the next play",
        "E = mc^2",
    ]
    by_text = {element.text: element for element in scene.visual.text_elements}
    assert by_text["Training adjusts weights"].emphasis is True
    assert by_text["Neural network = connected layers"].emphasis is False
    assert any(
        step.startswith("3. draw_arrow") for step in scene.visual.drawing_steps
    )
    assert scene.visual.instructions[0].startswith("Show how layers")
    assert any(
        "reveal one idea" in instruction.lower()
        for instruction in scene.visual.instructions
    )
    assert scene.expected_visible_texts[0] == "Neural Networks"


def test_lesson_adaptation_assigns_contiguous_indices_and_lesson_metadata(
    planning_input, script_payload, whiteboard_payload
):
    lesson_plan = _lesson_plan(planning_input)
    package = _package(
        planning_input,
        _script(script_payload),
        WhiteboardPlan.from_dict(copy.deepcopy(whiteboard_payload)),
    )

    scene_set = SceneRuntimeAdapter().adapt_lesson(
        [package],
        lesson_plan,
        options=RuntimeSceneOptions(whiteboard_style="marker_board"),
    )

    assert scene_set.project_id == "lesson-001"
    assert scene_set.course_title == "Neural Networks"
    assert scene_set.expected_style == "marker_board"
    assert [scene.scene_index for scene in scene_set.scenes] == [0]
    assert scene_set.scenes[0].visual.whiteboard_style == "marker_board"


def test_lesson_adaptation_requires_a_package_for_every_scene(
    planning_input, script_payload, whiteboard_payload
):
    lesson_plan = _lesson_plan(planning_input)
    package = _package(
        planning_input,
        _script(script_payload),
        WhiteboardPlan.from_dict(copy.deepcopy(whiteboard_payload)),
    )

    with pytest.raises(RuntimeAdapterError, match="no scene package"):
        SceneRuntimeAdapter().adapt_lesson(
            [], lesson_plan
        )

    script_data = copy.deepcopy(script_payload)
    script_data["scene_id"] = "scene-002"
    whiteboard_data = copy.deepcopy(whiteboard_payload)
    whiteboard_data["scene_id"] = "scene-002"
    script = SceneScript.from_dict(script_data)
    whiteboard = WhiteboardPlan.from_dict(whiteboard_data)
    extra_timeline = build_scene_timeline(
        script, LIMITS, target_duration_seconds=planning_input.scene.target_duration_seconds
    )
    extra = ScenePackage(
        lesson_id=planning_input.lesson_id,
        scene_id="scene-002",
        script=script,
        visual=_visual("scene-002"),
        whiteboard=whiteboard,
        timeline=extra_timeline,
        source_excerpts=planning_input.scene.source_excerpts,
    )
    with pytest.raises(RuntimeAdapterError, match="do not belong"):
        SceneRuntimeAdapter().adapt_lesson(
            [package, extra], lesson_plan
        )


def test_unsafe_runtime_identifier_is_rejected_with_a_clear_error(
    planning_input, script_payload, whiteboard_payload
):
    unsafe_id = "scene:001"
    brief = planning_input.scene
    unsafe_brief = replace(brief, scene_id=unsafe_id)

    script_data = copy.deepcopy(script_payload)
    script_data["scene_id"] = unsafe_id
    whiteboard_data = copy.deepcopy(whiteboard_payload)
    whiteboard_data["scene_id"] = unsafe_id
    script = SceneScript.from_dict(script_data)
    whiteboard = WhiteboardPlan.from_dict(whiteboard_data)

    timeline = build_scene_timeline(
        script, LIMITS, target_duration_seconds=brief.target_duration_seconds
    )
    package = ScenePackage(
        lesson_id=planning_input.lesson_id,
        scene_id=unsafe_id,
        script=script,
        visual=_visual(unsafe_id),
        whiteboard=whiteboard,
        timeline=timeline,
        source_excerpts=brief.source_excerpts,
    )

    with pytest.raises(RuntimeAdapterError, match="runtime-safe"):
        SceneRuntimeAdapter().adapt_scene(package, unsafe_brief, scene_index=0)


def test_scene_title_is_not_duplicated_from_a_whiteboard_action(
    planning_input, script_payload, whiteboard_payload
):
    whiteboard_data = copy.deepcopy(whiteboard_payload)
    whiteboard_data["drawing"]["actions"][0]["text"] = planning_input.scene.title
    whiteboard = WhiteboardPlan.from_dict(whiteboard_data)
    package = _package(
        planning_input,
        _script(script_payload),
        whiteboard,
        _visual("scene-001", "E = mc^2"),
    )

    scene = SceneRuntimeAdapter().adapt_scene(
        package, planning_input.scene, scene_index=0
    )

    texts = [element.text for element in scene.visual.text_elements]
    assert planning_input.scene.title not in texts
    assert "Training adjusts weights" in texts
    assert scene.expected_visible_texts.count(planning_input.scene.title) == 1


def test_adapter_carries_geometry_timing_regions_and_highlights(
    planning_input, script_payload, whiteboard_payload
):
    package = _package(
        planning_input,
        _script(script_payload),
        WhiteboardPlan.from_dict(copy.deepcopy(whiteboard_payload)),
    )

    scene = SceneRuntimeAdapter().adapt_scene(
        package, planning_input.scene, scene_index=0
    )

    actions = {action.action_id: action for action in scene.visual.drawing_actions}
    assert set(actions) == {"act-1", "act-2", "act-3", "act-4"}
    assert actions["act-3"].action_type == "draw_arrow"
    assert [point.x for point in actions["act-3"].points] == [0.2, 0.5]
    assert actions["act-1"].region is not None
    assert actions["act-1"].region.region_id == "main"
    assert 0.0 <= actions["act-3"].start_fraction <= actions["act-3"].end_fraction <= 1.0
    assert scene.visual.highlight_cues[0].target_action_id == "act-2"
    assert scene.visual.highlight_cues[0].style == "marker"
    assert scene.visual.highlight_cues[0].start_fraction >= actions["act-2"].end_fraction - 1e-9


def test_title_write_action_is_removed_from_runtime_drawing_actions(
    planning_input, script_payload, whiteboard_payload
):
    whiteboard_data = copy.deepcopy(whiteboard_payload)
    whiteboard_data["drawing"]["actions"][0]["text"] = planning_input.scene.title
    package = _package(
        planning_input,
        _script(script_payload),
        WhiteboardPlan.from_dict(whiteboard_data),
    )

    scene = SceneRuntimeAdapter().adapt_scene(
        package, planning_input.scene, scene_index=0
    )

    assert planning_input.scene.title not in [
        action.text for action in scene.visual.drawing_actions
    ]
    assert planning_input.scene.title not in [
        element.text for element in scene.visual.text_elements
    ]


def test_adapter_carries_declared_label_position(
    planning_input, script_payload, whiteboard_payload
):
    whiteboard_data = copy.deepcopy(whiteboard_payload)
    whiteboard_data["drawing"]["actions"][0]["label"] = "training"
    whiteboard_data["diagrams"] = [
        {
            "diagram_id": "label-diagram",
            "diagram_type": "geometry",
            "purpose": "Attach a label to a node.",
            "region_id": "main",
            "segment_id": "seg-1",
            "objects": [
                {
                    "object_id": "node",
                    "role": "node",
                    "action_ids": ["act-1"],
                }
            ],
            "labels": [
                {
                    "label_id": "node-label",
                    "text": "training",
                    "target_object_id": "node",
                    "position": "below",
                    "priority": 90,
                }
            ],
        }
    ]
    package = _package(
        planning_input,
        _script(script_payload),
        WhiteboardPlan.from_dict(whiteboard_data),
    )
    scene = SceneRuntimeAdapter().adapt_scene(
        package, planning_input.scene, scene_index=0
    )
    actions = {action.action_id: action for action in scene.visual.drawing_actions}
    assert actions["act-1"].label_position == "below"


def test_long_visual_exact_text_that_repeats_narration_is_not_duplicated(
    planning_input, script_payload, whiteboard_payload
):
    script = _script(script_payload)
    package = _package(
        planning_input,
        script,
        WhiteboardPlan.from_dict(copy.deepcopy(whiteboard_payload)),
        _visual("scene-001", script.narration),
    )

    scene = SceneRuntimeAdapter().adapt_scene(
        package, planning_input.scene, scene_index=0
    )

    texts = [element.text for element in scene.visual.text_elements]
    assert script.narration not in texts
    assert all(len(text.split()) <= 12 or "=" in text for text in texts)


def test_mixed_script_text_elements_get_explicit_language_and_direction(
    planning_input, script_payload, whiteboard_payload
):
    data = copy.deepcopy(whiteboard_payload)
    actions = data["drawing"]["actions"]
    actions[0]["text"] = "Gradient Descent (طريقة لتقليل الخطأ)"
    actions[1]["text"] = "Input Layer → Hidden Layer → Output Layer"
    actions[3]["action_type"] = "write_equation"
    actions[3]["text"] = "w := w - alpha * grad(L)"
    data["handwriting"]["cues"][2]["mode"] = "equation"

    package = _package(
        planning_input,
        _script(script_payload),
        WhiteboardPlan.from_dict(data),
    )
    scene = SceneRuntimeAdapter().adapt_scene(
        package, planning_input.scene, scene_index=0
    )
    by_text = {element.text: element for element in scene.visual.text_elements}

    mixed = by_text["Gradient Descent (طريقة لتقليل الخطأ)"]
    assert mixed.language == "mixed"
    assert mixed.direction == "rtl"
    assert mixed.alignment == "right"

    english = by_text["Input Layer → Hidden Layer → Output Layer"]
    assert english.language == "en"
    assert english.direction == "ltr"
    assert english.alignment == "left"

    equation = by_text["w := w - alpha * grad(L)"]
    assert equation.language == "math"
    assert equation.direction == "ltr"
    assert equation.alignment == "left"


def test_explicit_planning_language_metadata_wins_over_inference(
    planning_input, script_payload, whiteboard_payload
):
    data = copy.deepcopy(whiteboard_payload)
    action = data["drawing"]["actions"][0]
    action["text"] = "Gradient Descent"
    action["language"] = "ar-EG"
    action["direction"] = "rtl"
    action["alignment"] = "center"
    action["semantic_role"] = "technical_heading"

    package = _package(
        planning_input,
        _script(script_payload),
        WhiteboardPlan.from_dict(data),
    )
    scene = SceneRuntimeAdapter().adapt_scene(
        package, planning_input.scene, scene_index=0
    )
    element = next(
        item
        for item in scene.visual.text_elements
        if item.text == "Gradient Descent"
    )

    assert element.language == "ar-EG"
    assert element.direction == "rtl"
    assert element.alignment == "center"
    assert element.semantic_role == "technical_heading"


def test_storytelling_option_adds_narration_linked_visual_events(
    planning_input, script_payload, whiteboard_payload
):
    package = _package(
        planning_input,
        _script(script_payload),
        WhiteboardPlan.from_dict(copy.deepcopy(whiteboard_payload)),
    )

    scene = SceneRuntimeAdapter().adapt_scene(
        package,
        planning_input.scene,
        scene_index=0,
        options=RuntimeSceneOptions(visual_storytelling=True),
    )

    assert scene.visual.story_events
    action_ids = {action.action_id for action in scene.visual.drawing_actions}
    for event in scene.visual.story_events:
        assert event.segment_id
        assert set(event.action_ids) <= action_ids
        assert 0.0 <= event.start_fraction <= event.end_fraction <= 1.0
