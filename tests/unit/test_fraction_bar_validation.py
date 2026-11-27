"""Fraction-bar semantic bounds must fail before rendering."""

from __future__ import annotations

import pytest

from ai_video_generator.models.scene import SceneScript
from ai_video_generator.whiteboard.semantic_plan import (
    SemanticWhiteboardError,
    SemanticWhiteboardPlan,
    compile_semantic_whiteboard,
)


def _plan(partitions: int, selected: int):
    return SemanticWhiteboardPlan.model_validate(
        {
            "schema_version": "2.0",
            "scene_id": "scene-001",
            "steps": [
                {"step_id": "s1", "segment_id": "seg-1", "diagram_id": "d1"}
            ],
            "diagrams": [
                {
                    "diagram_id": "d1",
                    "diagram_type": "fraction_bar",
                    "segment_id": "seg-1",
                    "labels": [f"{selected}/{partitions}"],
                    "data": {
                        "partitions": partitions,
                        "selected_partitions": selected,
                    },
                }
            ],
        }
    )


def test_invalid_selected_partitions_is_rejected_at_parse_time():
    with pytest.raises(Exception, match="selected_partitions must be between"):
        _plan(4, 5)


def test_valid_fraction_bar_compiles(planning_input, script_payload):
    script = SceneScript.from_dict(script_payload)
    compiled = compile_semantic_whiteboard(
        _plan(4, 3), script=script, planning_input=planning_input
    )
    labels = [
        action.label
        for action in compiled.drawing.actions
        if action.label
    ]
    assert "3/4" in labels
