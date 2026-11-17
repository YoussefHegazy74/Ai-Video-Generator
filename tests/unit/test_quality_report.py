"""Tests for deterministic persisted-job quality evaluation."""

from __future__ import annotations

import json
from pathlib import Path

from ai_video_generator.video.quality_report import evaluate_job


def _write_job(root: Path, *, status: str = "completed") -> Path:
    (root / "final").mkdir(parents=True)
    (root / "job.json").write_text(
        json.dumps({"job_id": "job-test", "status": status, "failures": []})
    )
    (root / "scene_set.json").write_text(
        json.dumps(
            {
                "scenes": [
                    {
                        "scene_id": "scene-1",
                        "status": "validated",
                        "validation": {
                            "blocking_failure_count": 0,
                            "checks": [
                                {
                                    "check_id": "duration.target_delta",
                                    "status": "pass",
                                    "message": "within tolerance",
                                }
                            ],
                        },
                        "visual": {
                            "text_elements": [{"text": "Title", "kind": "body"}],
                            "drawing_actions": [
                                {"action_id": "a1", "action_type": "draw_circle"}
                            ],
                            "highlight_cues": [{"highlight_id": "h1"}],
                        },
                    }
                ]
            }
        )
    )
    (root / "final" / "final.mp4").write_bytes(b"not-a-real-video")
    (root / "final" / "assembly_manifest.json").write_text(
        json.dumps(
            {
                "duration_seconds": 12.0,
                "scene_order": ["scene-1"],
                "verification": {
                    "output_exists": True,
                    "output_non_empty": True,
                    "video_stream_present": True,
                    "audio_stream_present": True,
                    "duration_within_tolerance": True,
                    "audio_not_silent": True,
                },
            }
        )
    )
    return root


def test_completed_job_passes_quality_checks(tmp_path):
    report = evaluate_job(_write_job(tmp_path / "job"))

    assert report.status == "passed"
    assert report.job_id == "job-test"
    assert report.coverage["drawing_actions"] == 1
    assert report.coverage["action_types"] == ["draw_circle"]


def test_incomplete_job_fails_with_actionable_checks(tmp_path):
    root = _write_job(tmp_path / "job", status="failed")
    (root / "final" / "final.mp4").unlink()

    report = evaluate_job(root)

    assert report.status == "failed"
    names = {check.name for check in report.checks if check.status == "fail"}
    assert "job.status" in names
    assert "video.final" in names


def test_missing_artifacts_are_reported_not_crashed(tmp_path):
    report = evaluate_job(tmp_path / "missing")

    assert report.status == "failed"
    assert any(check.name == "job.manifest" for check in report.checks)
