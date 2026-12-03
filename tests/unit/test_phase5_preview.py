"""Policy 4.0.0 tests: visibility, takeaway readability, and preview mode."""

from __future__ import annotations

import importlib.util
from dataclasses import replace
from pathlib import Path

from ai_video_generator.agents.orchestration.workflow_orchestrator import (
    WorkflowOrchestrator,
)
from ai_video_generator.agents.scene_planning.prompts import (
    WHITEBOARD_SYSTEM_PROMPT,
)
from ai_video_generator.agents.visual_design.prompts import (
    VISUAL_SYSTEM_PROMPT,
)
from ai_video_generator.models.lesson_plan import LessonPlan
from ai_video_generator.prompts import (
    ANNOTATION_LAYOUT_POLICY,
    KEY_TAKEAWAY_FONT_SIZE,
    KEY_TAKEAWAY_POLICY,
    MAX_OPAQUE_LABEL_BACKGROUND,
    MAX_VISIBLE_LABELS,
    MIN_TAKEAWAY_FONT_SIZE,
    PREVIEW_POLICY,
    PROJECT_POLICY_VERSION,
)
from ai_video_generator.video.visual_qa import (
    _label_metrics,
    _presentation_metrics,
)

ROOT = Path(__file__).resolve().parents[2]


def _load_generate_video_module():
    path = ROOT / "scripts" / "generate_video.py"
    spec = importlib.util.spec_from_file_location("phase5_generate_video", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_policy_4_runtime_visibility_and_preview_rules_are_persistent():
    assert PROJECT_POLICY_VERSION == "4.0.0"
    assert "ANNOTATION / DRAWING-VISIBILITY POLICY" in WHITEBOARD_SYSTEM_PROMPT
    assert "ANNOTATION / DRAWING-VISIBILITY POLICY" in VISUAL_SYSTEM_PROMPT
    assert "KEY TAKEAWAY READABILITY POLICY" in VISUAL_SYSTEM_PROMPT
    assert "transparent text" in ANNOTATION_LAYOUT_POLICY
    assert "18-22 px" in KEY_TAKEAWAY_POLICY
    assert "60 seconds" in PREVIEW_POLICY
    assert MIN_TAKEAWAY_FONT_SIZE >= 18
    assert KEY_TAKEAWAY_FONT_SIZE >= MIN_TAKEAWAY_FONT_SIZE
    assert MAX_OPAQUE_LABEL_BACKGROUND <= 0.10
    assert MAX_VISIBLE_LABELS <= 14


def test_presentation_metrics_enforce_takeaway_and_annotation_limits():
    metrics = _presentation_metrics(
        {
            "generationMode": "preview",
            "annotationStyle": {
                "backgroundOpacity": 0.85,
                "maxVisibleLabels": 12,
                "shapeAvoidance": True,
                "leaderLines": True,
            },
            "typography": {
                "takeawayFontSize": 12,
                "panelBodyMinFontSize": 10,
            },
        }
    )
    assert metrics["generation_mode"] == "preview"
    assert metrics["background_opacity"] == 0.85
    assert metrics["takeaway_font_size"] == 12
    assert metrics["panel_body_min_font_size"] == 10
    assert metrics["max_visible_labels"] == 12
    assert metrics["shape_avoidance"] is True


def test_label_metrics_detect_density_and_edge_anchors():
    scene = {
        "actions": [
            {
                "actionId": f"label-{index}",
                "actionType": "write_label",
                "points": [{"x": 0.5, "y": 0.5}],
            }
            for index in range(15)
        ]
        + [
            {
                "actionId": "edge",
                "actionType": "write_label",
                "points": [{"x": 0.005, "y": 0.5}],
            }
        ]
    }
    metrics = _label_metrics(scene)
    assert metrics["anchored_label_count"] == 16
    assert metrics["density_exceeded"] is True
    assert metrics["edge_anchor_count"] == 1


def test_preview_scene_selection_prefers_a_rich_mid_lesson_concept(planning_input):
    base = planning_input.scene
    intro = replace(
        base,
        scene_id="scene-intro",
        sequence=1,
        title="Introduction",
        main_concept="What deep learning is",
        visual_focus="A simple hierarchy diagram.",
        target_duration_seconds=45.0,
    )
    gradient = replace(
        base,
        scene_id="scene-gradient",
        sequence=2,
        title="Gradient Descent and Optimizers",
        main_concept="How gradient descent moves parameters",
        visual_focus="A loss contour plot with axes, a curve, and optimizer paths.",
        target_duration_seconds=60.0,
    )
    conclusion = replace(
        base,
        scene_id="scene-conclusion",
        sequence=3,
        title="Conclusion",
        main_concept="Key takeaways",
        visual_focus="A summary checklist.",
        target_duration_seconds=50.0,
    )
    plan = LessonPlan(
        lesson_id="preview-select",
        title="Preview selection",
        selected_pages=planning_input.selected_pages,
        preferences=planning_input.preferences,
        scenes=(intro, gradient, conclusion),
    )
    selected = WorkflowOrchestrator._select_preview_scene(plan)
    assert selected.sequence == 2
    assert "Gradient" in selected.title


def test_cli_mode_defaults_are_isolated_and_full_remains_default():
    module = _load_generate_video_module()
    preview_name, preview_id, preview_seconds = module.resolve_mode_defaults(
        "preview", None, None, None
    )
    assert preview_name.endswith("_preview_60s.mp4")
    assert preview_id.endswith("_preview_60s")
    assert preview_seconds == 60.0

    full_name, full_id, full_seconds = module.resolve_mode_defaults(
        "full", None, None, None
    )
    assert full_name == "deep_learning_intermediate_whiteboard.mp4"
    assert full_id == "deep_learning_intermediate_whiteboard"
    assert full_seconds is None

    custom = module.resolve_mode_defaults("preview", "x.mp4", "x-id", 52.0)
    assert custom == ("x.mp4", "x-id", 52.0)


def test_preview_and_full_share_policy_and_artifact_paths():
    module = _load_generate_video_module()
    preview = module.parse_args.__globals__
    assert preview["PROJECT_POLICY_VERSION"] == "4.0.0"
    assert "deep_learning_intermediate_whiteboard_preview_60s.mp4" in (
        ROOT / "scripts" / "generate_video.py"
    ).read_text(encoding="utf-8")
    assert "deep_learning_intermediate_whiteboard.mp4" in (
        ROOT / "scripts" / "generate_video.py"
    ).read_text(encoding="utf-8")
