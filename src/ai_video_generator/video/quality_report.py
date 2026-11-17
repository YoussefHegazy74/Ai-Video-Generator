"""Deterministic post-run quality checks over persisted job artifacts.

Responsibility: evaluate a completed/failed job for structural, validation,
visual-coverage, and assembly evidence without calling an LLM or fabricating
semantic scores.
Workflow: after a pipeline run, read ``job.json``, ``scene_set.json``, scene
records, and ``assembly_manifest.json`` from the job directory.
Inputs: a job directory containing persisted artifacts.
Outputs: a structured report with pass/warning/fail checks and drawing coverage.
Interacts with: generation/validation/assembly manifests and the evaluator CLI.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class QualityCheck:
    name: str
    status: str  # pass | warning | fail
    message: str


@dataclass(frozen=True, slots=True)
class QualityReport:
    job_dir: str
    job_id: str | None
    status: str
    checks: tuple[QualityCheck, ...]
    coverage: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_dir": self.job_dir,
            "job_id": self.job_id,
            "status": self.status,
            "checks": [
                {"name": check.name, "status": check.status, "message": check.message}
                for check in self.checks
            ],
            "coverage": self.coverage,
        }


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _scene_validation(scene: dict[str, Any]) -> dict[str, Any]:
    return scene.get("validation") or {}


def _checks_for_scene(scene: dict[str, Any]) -> list[QualityCheck]:
    scene_id = str(scene.get("scene_id", "unknown"))
    checks: list[QualityCheck] = []
    validation = _scene_validation(scene)
    if scene.get("status") != "validated":
        checks.append(
            QualityCheck(
                f"{scene_id}.status",
                "fail",
                f"scene status is {scene.get('status')!r}, expected 'validated'",
            )
        )
    else:
        checks.append(QualityCheck(f"{scene_id}.status", "pass", "scene validated"))
    if validation.get("blocking_failure_count", 0):
        checks.append(
            QualityCheck(
                f"{scene_id}.blocking_validation",
                "fail",
                f"{validation.get('blocking_failure_count')} blocking validation failure(s)",
            )
        )
    duration_checks = [
        check
        for check in validation.get("checks", [])
        if check.get("check_id", "").startswith("duration.")
    ]
    for check in duration_checks:
        status = check.get("status")
        if status == "fail":
            checks.append(
                QualityCheck(
                    f"{scene_id}.{check.get('check_id')}",
                    "fail",
                    check.get("message", "duration check failed"),
                )
            )
        elif status == "warning":
            checks.append(
                QualityCheck(
                    f"{scene_id}.{check.get('check_id')}",
                    "warning",
                    check.get("message", "duration warning"),
                )
            )
    if not validation:
        checks.append(
            QualityCheck(
                f"{scene_id}.validation",
                "fail",
                "scene has no validation report",
            )
        )
    visual = scene.get("visual") or {}
    actions = visual.get("drawing_actions") or []
    text_elements = visual.get("text_elements") or []
    highlights = visual.get("highlight_cues") or []
    checks.append(
        QualityCheck(
            f"{scene_id}.coverage",
            "pass",
            (
                f"{len(text_elements)} text element(s), {len(actions)} drawing "
                f"action(s), {len(highlights)} highlight(s)"
            ),
        )
    )
    return checks


def evaluate_job(job_dir: Path | str) -> QualityReport:
    """Evaluate one persisted job; incomplete artifacts produce fail checks."""
    root = Path(job_dir)
    checks: list[QualityCheck] = []
    job_id: str | None = None
    coverage: dict[str, Any] = {}

    job_path = root / "job.json"
    scene_set_path = root / "scene_set.json"
    final_path = root / "final" / "final.mp4"
    manifest_path = root / "final" / "assembly_manifest.json"

    if not job_path.is_file():
        checks.append(QualityCheck("job.manifest", "fail", "job.json is missing"))
        job: dict[str, Any] = {}
    else:
        job = _load_json(job_path)
        job_id = job.get("job_id")
        if job.get("status") == "completed":
            checks.append(QualityCheck("job.status", "pass", "job completed"))
        else:
            checks.append(
                QualityCheck(
                    "job.status",
                    "fail",
                    f"job status is {job.get('status')!r}, expected 'completed'",
                )
            )
        if job.get("failures"):
            checks.append(
                QualityCheck(
                    "job.failures",
                    "fail",
                    f"job recorded {len(job['failures'])} failure(s)",
                )
            )

    scene_set: dict[str, Any] = {}
    if not scene_set_path.is_file():
        checks.append(
            QualityCheck("scene_set.manifest", "fail", "scene_set.json is missing")
        )
    else:
        scene_set = _load_json(scene_set_path)
        scenes = scene_set.get("scenes") or []
        if not scenes:
            checks.append(
                QualityCheck("scene_set.scenes", "fail", "scene set has no scenes")
            )
        for scene in scenes:
            checks.extend(_checks_for_scene(scene))
        coverage["scenes"] = len(scenes)
        coverage["text_elements"] = sum(
            len((scene.get("visual") or {}).get("text_elements") or [])
            for scene in scenes
        )
        coverage["drawing_actions"] = sum(
            len((scene.get("visual") or {}).get("drawing_actions") or [])
            for scene in scenes
        )
        coverage["action_types"] = sorted(
            {
                action.get("action_type")
                for scene in scenes
                for action in ((scene.get("visual") or {}).get("drawing_actions") or [])
                if action.get("action_type")
            }
        )
        coverage["highlights"] = sum(
            len((scene.get("visual") or {}).get("highlight_cues") or [])
            for scene in scenes
        )

    if not final_path.is_file() or final_path.stat().st_size <= 0:
        checks.append(
            QualityCheck(
                "video.final",
                "fail",
                "final/final.mp4 is missing or empty",
            )
        )
    else:
        checks.append(
            QualityCheck(
                "video.final",
                "pass",
                f"final video exists ({final_path.stat().st_size} bytes)",
            )
        )

    if not manifest_path.is_file():
        checks.append(
            QualityCheck(
                "assembly.manifest",
                "fail",
                "final/assembly_manifest.json is missing",
            )
        )
    else:
        manifest = _load_json(manifest_path)
        verification = manifest.get("verification") or {}
        required = {
            "output_exists": True,
            "output_non_empty": True,
            "video_stream_present": True,
            "audio_stream_present": True,
            "duration_within_tolerance": True,
            "audio_not_silent": True,
        }
        for key, expected in required.items():
            if verification.get(key) is expected:
                checks.append(
                    QualityCheck(f"assembly.{key}", "pass", f"{key} verified")
                )
            else:
                checks.append(
                    QualityCheck(
                        f"assembly.{key}",
                        "fail",
                        f"{key} is {verification.get(key)!r}, expected {expected!r}",
                    )
                )
        coverage["assembly_duration_seconds"] = manifest.get("duration_seconds")
        coverage["scene_order"] = manifest.get("scene_order", [])

    failing = [check for check in checks if check.status == "fail"]
    status = "failed" if failing else ("warning" if any(c.status == "warning" for c in checks) else "passed")
    return QualityReport(
        job_dir=str(root.resolve()),
        job_id=job_id,
        status=status,
        checks=tuple(checks),
        coverage=coverage,
    )


__all__ = ["QualityCheck", "QualityReport", "evaluate_job"]
