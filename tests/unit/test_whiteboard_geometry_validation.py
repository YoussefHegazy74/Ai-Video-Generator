"""Deterministic geometry/semantic validation tests for whiteboard plans."""

from __future__ import annotations

import copy

import pytest

from ai_video_generator.agents.scene_planning.validation import validate_whiteboard
from ai_video_generator.models.base import ContractError
from ai_video_generator.models.scene import SceneScript
from ai_video_generator.whiteboard.plan import WhiteboardPlan


def _validated(payload, planning_input, script_payload):
    plan = WhiteboardPlan.from_dict(copy.deepcopy(payload))
    script = SceneScript.from_dict(copy.deepcopy(script_payload))
    return validate_whiteboard(plan, script, planning_input)


def _codes(report):
    return {issue.code for issue in report.issues}


def test_degenerate_line_is_rejected(planning_input, script_payload, whiteboard_payload):
    payload = copy.deepcopy(whiteboard_payload)
    payload["drawing"]["actions"][2]["points"] = [
        {"x": 0.2, "y": 0.4},
        {"x": 0.2, "y": 0.4},
    ]
    report = _validated(payload, planning_input, script_payload)
    assert "whiteboard.degenerate_line" in _codes(report)
    assert not report.is_valid


def test_degenerate_rectangle_is_rejected(
    planning_input, script_payload, whiteboard_payload
):
    payload = copy.deepcopy(whiteboard_payload)
    payload["drawing"]["actions"][2]["action_type"] = "draw_rectangle"
    payload["drawing"]["actions"][2]["points"] = [
        {"x": 0.2, "y": 0.4},
        {"x": 0.2, "y": 0.6},
    ]
    report = _validated(payload, planning_input, script_payload)
    assert "whiteboard.degenerate_rectangle" in _codes(report)
    assert not report.is_valid


def test_degenerate_circle_is_rejected(planning_input, script_payload, whiteboard_payload):
    payload = copy.deepcopy(whiteboard_payload)
    payload["drawing"]["actions"].append(
        {
            "action_id": "act-5",
            "action_type": "draw_circle",
            "segment_id": "seg-3",
            "region_id": "main",
            "order": 5,
            "points": [
                {"x": 0.5, "y": 0.5},
                {"x": 0.5, "y": 0.5},
            ],
        }
    )
    report = _validated(payload, planning_input, script_payload)
    assert "whiteboard.degenerate_circle" in _codes(report)
    assert not report.is_valid


def test_points_outside_region_are_rejected_by_the_contract(
    planning_input, script_payload, whiteboard_payload
):
    payload = copy.deepcopy(whiteboard_payload)
    payload["drawing"]["actions"][2]["points"] = [
        {"x": 0.9, "y": 0.95},
        {"x": 0.95, "y": 0.98},
    ]
    with pytest.raises(ContractError, match="outside its region"):
        WhiteboardPlan.from_dict(payload)


def test_line_beyond_circle_radius_is_a_warning(
    planning_input, script_payload, whiteboard_payload
):
    payload = copy.deepcopy(whiteboard_payload)
    payload["drawing"]["actions"].extend(
        [
            {
                "action_id": "circle-1",
                "action_type": "draw_circle",
                "segment_id": "seg-2",
                "region_id": "main",
                "order": 5,
                "points": [
                    {"x": 0.5, "y": 0.5},
                    {"x": 0.6, "y": 0.5},
                ],
            },
            {
                "action_id": "radius-1",
                "action_type": "draw_line",
                "segment_id": "seg-2",
                "region_id": "main",
                "order": 6,
                "points": [
                    {"x": 0.5, "y": 0.5},
                    {"x": 0.85, "y": 0.5},
                ],
            },
        ]
    )
    report = _validated(payload, planning_input, script_payload)
    assert "whiteboard.line_outside_circle" in _codes(report)
    assert report.is_valid


def test_incomplete_fraction_circle_is_flagged(
    planning_input, script_payload, whiteboard_payload
):
    payload = copy.deepcopy(whiteboard_payload)
    payload["drawing"]["actions"].extend(
        [
            {
                "action_id": "fraction-circle",
                "action_type": "draw_circle",
                "segment_id": "seg-2",
                "region_id": "main",
                "order": 5,
                "points": [
                    {"x": 0.2, "y": 0.3},
                    {"x": 0.8, "y": 0.8},
                ],
            },
            {
                "action_id": "fraction-line",
                "action_type": "draw_line",
                "segment_id": "seg-2",
                "region_id": "main",
                "order": 6,
                "points": [
                    {"x": 0.5, "y": 0.55},
                    {"x": 0.5, "y": 0.3},
                ],
            },
        ]
    )
    payload["drawing"]["actions"][2]["text"] = (
        "One quarter means one of four equal parts."
    )
    report = _validated(payload, planning_input, script_payload)
    assert "whiteboard.incomplete_fraction_diagram" in _codes(report)
    assert report.is_valid


def test_two_perpendicular_diameters_form_four_sectors(
    planning_input, script_payload, whiteboard_payload
):
    payload = copy.deepcopy(whiteboard_payload)
    payload["drawing"]["actions"].extend(
        [
            {
                "action_id": "sector-circle",
                "action_type": "draw_circle",
                "segment_id": "seg-2",
                "region_id": "main",
                "order": 5,
                "points": [
                    {"x": 0.2, "y": 0.25},
                    {"x": 0.8, "y": 0.85},
                ],
            },
            {
                "action_id": "sector-horizontal",
                "action_type": "draw_line",
                "segment_id": "seg-2",
                "region_id": "main",
                "order": 6,
                "points": [
                    {"x": 0.2, "y": 0.55},
                    {"x": 0.8, "y": 0.55},
                ],
            },
            {
                "action_id": "sector-vertical",
                "action_type": "draw_line",
                "segment_id": "seg-2",
                "region_id": "main",
                "order": 7,
                "points": [
                    {"x": 0.5, "y": 0.25},
                    {"x": 0.5, "y": 0.85},
                ],
            },
        ]
    )
    payload["drawing"]["actions"][2]["text"] = (
        "The circle has four equal sectors."
    )
    report = _validated(payload, planning_input, script_payload)
    codes = _codes(report)
    assert "whiteboard.incomplete_fraction_diagram" not in codes
    assert "whiteboard.circle_nonuniform_box" not in codes
    assert report.is_valid
