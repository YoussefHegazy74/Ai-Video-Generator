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
        coverage["scene_cache_hits"] = sum(
            1
            for scene in scenes
            if ((scene.get("generation") or {}).get("provider_metadata") or {})
            .get("cache_hit")
            is True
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


def _pdf_check(name: str, status: str, message: str) -> QualityCheck:
    return QualityCheck(name, status, message)


def evaluate_pdf_workflow(
    *,
    workflow_dir: Path | str,
    job_dir: Path | str | None = None,
) -> QualityReport:
    """Evaluate PDF ingestion, planning, provenance, and optional media.

    All findings come from persisted artifacts. A missing planning artifact is a
    failure; an unused selected page is a warning. No semantic correctness is
    claimed merely because files exist.
    """
    root = Path(workflow_dir)
    checks: list[QualityCheck] = []
    coverage: dict[str, Any] = {}
    job_id: str | None = None

    if job_dir is not None:
        job_report = evaluate_job(job_dir)
        checks.extend(job_report.checks)
        coverage.update(job_report.coverage)
        coverage["job_dir"] = str(Path(job_dir).resolve())
        job_id = job_report.job_id
        coverage["mode"] = "full"
    else:
        coverage["mode"] = "planning_only"

    ingestion_path = root / "ingestion.json"
    ingestion: dict[str, Any] = {}
    excerpt_pages: dict[str, int] = {}
    selected_pages: set[int] = set()
    if not ingestion_path.is_file():
        checks.append(_pdf_check("source.manifest", "fail", "ingestion.json is missing"))
    else:
        ingestion = _load_json(ingestion_path)
        source = ingestion.get("source") or {}
        document = ingestion.get("document") or {}
        selection = ingestion.get("selection") or {}
        excerpts = ingestion.get("excerpts") or []
        checks.append(_pdf_check("source.manifest", "pass", "ingestion manifest present"))
        source_path = Path(str(source.get("path", "")))
        expected_sha = source.get("sha256")
        if not source_path.is_file():
            checks.append(
                _pdf_check(
                    "source.input_pdf",
                    "warning",
                    f"source PDF is no longer present at {source_path}",
                )
            )
        else:
            try:
                import hashlib

                actual = hashlib.sha256(source_path.read_bytes()).hexdigest()
            except OSError as exc:
                checks.append(
                    _pdf_check(
                        "source.input_pdf",
                        "fail",
                        f"source PDF could not be read: {exc}",
                    )
                )
            else:
                if actual != expected_sha:
                    checks.append(
                        _pdf_check(
                            "source.input_pdf",
                            "fail",
                            "source PDF content hash changed after ingestion",
                        )
                    )
                else:
                    checks.append(
                        _pdf_check(
                            "source.input_pdf", "pass", "source PDF hash verified"
                        )
                    )
        pages = selection.get("pages") or []
        if not pages:
            checks.append(
                _pdf_check("source.page_selection", "fail", "no pages were selected")
            )
        else:
            selected_pages = {int(page) for page in pages}
            coverage["source_pages_selected"] = sorted(selected_pages)
            checks.append(
                _pdf_check(
                    "source.page_selection",
                    "pass",
                    f"{len(selected_pages)} page(s) selected",
                )
            )
        page_chars = selection.get("page_char_counts") or {}
        extraction_sources = selection.get("page_extraction_sources") or {}
        ocr_pages = sorted(
            page
            for page, source in extraction_sources.items()
            if str(source).startswith("ocr:")
        )
        coverage["ocr_pages"] = ocr_pages
        if ocr_pages:
            checks.append(
                _pdf_check(
                    "source.ocr_pages",
                    "pass",
                    "OCR-derived page(s) explicitly marked: " + ", ".join(ocr_pages),
                )
            )
        if not excerpts:
            checks.append(
                _pdf_check(
                    "source.excerpts",
                    "fail",
                    "selected pages produced no source excerpts",
                )
            )
        else:
            duplicate_ids = len({item.get("source_id") for item in excerpts}) != len(
                excerpts
            )
            if duplicate_ids:
                checks.append(
                    _pdf_check(
                        "source.excerpts",
                        "fail",
                        "ingestion contains duplicate source_id values",
                    )
                )
            else:
                excerpt_pages = {
                    str(item["source_id"]): int(item["reference"]["page_number"])
                    for item in excerpts
                }
                coverage["excerpts_selected"] = len(excerpt_pages)
                checks.append(
                    _pdf_check(
                        "source.excerpts",
                        "pass",
                        f"{len(excerpt_pages)} planning excerpt(s) available",
                    )
                )
        if not any(
            int(count) > 0 for count in page_chars.values()
        ):
            checks.append(
                _pdf_check(
                    "source.extracted_text",
                    "fail",
                    "selected pages have no extractable text",
                )
            )
        else:
            checks.append(
                _pdf_check(
                    "source.extracted_text",
                    "pass",
                    "selected pages contain extractable text",
                )
            )
        figures = ingestion.get("figures") or []
        coverage["figures_extracted"] = len(figures)
        if figures:
            checks.append(
                _pdf_check(
                    "source.figures",
                    "pass",
                    f"{len(figures)} embedded source figure(s) extracted with "
                    "page provenance; figure-to-lesson mapping is not implemented",
                )
            )
        for warning in ingestion.get("figure_warnings") or []:
            checks.append(
                _pdf_check("source.figure_warnings", "warning", str(warning))
            )
        association_path = root / "figures" / "figure_associations.json"
        if association_path.is_file():
            try:
                association_payload = _load_json(association_path)
                associations = association_payload.get("associations") or []
                confirmed = sum(
                    1 for item in associations if item.get("status") == "confirmed"
                )
                probable = sum(
                    1 for item in associations if item.get("status") == "probable"
                )
                unmapped = sum(
                    1 for item in associations if item.get("status") == "unmapped"
                )
                coverage["figure_associations"] = {
                    "confirmed": confirmed,
                    "probable": probable,
                    "unmapped": unmapped,
                }
                checks.append(
                    _pdf_check(
                        "provenance.figure_associations",
                        "pass" if associations else "warning",
                        f"figure associations: {confirmed} confirmed, "
                        f"{probable} probable, {unmapped} unmapped",
                    )
                )
            except Exception as exc:
                checks.append(
                    _pdf_check(
                        "provenance.figure_associations",
                        "fail",
                        f"figure association artifact is invalid: {exc}",
                    )
                )
        warnings = list(document.get("warnings") or [])
        coverage["ingestion_warnings"] = warnings
        if warnings:
            checks.append(
                _pdf_check(
                    "source.extraction_warnings",
                    "warning",
                    f"{len(warnings)} extraction warning(s) preserved: "
                    + "; ".join(warnings),
                )
            )
        else:
            checks.append(
                _pdf_check(
                    "source.extraction_warnings", "pass", "no extraction warnings"
                )
            )

    plan_path = root / "lesson_plan.json"
    meta_path = root / "lesson_plan.meta.json"
    lesson_plan = None
    meta: dict[str, Any] = {}
    if not plan_path.is_file():
        checks.append(
            _pdf_check("lesson.plan", "fail", "lesson_plan.json is missing")
        )
    else:
        try:
            from ..models.lesson_plan import LessonPlan

            lesson_plan = LessonPlan.from_dict(_load_json(plan_path))
        except Exception as exc:
            checks.append(
                _pdf_check(
                    "lesson.plan", "fail", f"lesson_plan.json is invalid: {exc}"
                )
            )
        else:
            checks.append(
                _pdf_check("lesson.plan", "pass", "lesson plan validates")
            )
            if lesson_plan.learning_objectives:
                checks.append(
                    _pdf_check(
                        "lesson.objectives",
                        "pass",
                        f"{len(lesson_plan.learning_objectives)} learning objective(s)",
                    )
                )
            else:
                checks.append(
                    _pdf_check(
                        "lesson.objectives", "fail", "lesson plan has no objectives"
                    )
                )
            if lesson_plan.description.strip():
                checks.append(
                    _pdf_check(
                        "lesson.description", "pass", "lesson description present"
                    )
                )
            else:
                checks.append(
                    _pdf_check(
                        "lesson.description", "fail", "lesson description is empty"
                    )
                )
            coverage["lesson_scenes"] = len(lesson_plan.scenes)
            coverage["lesson_title"] = lesson_plan.title
            coverage["lesson_target_duration_seconds"] = (
                lesson_plan.total_target_duration_seconds
            )
            if lesson_plan.scenes:
                checks.append(
                    _pdf_check(
                        "lesson.scenes",
                        "pass",
                        f"{len(lesson_plan.scenes)} ordered scene(s)",
                    )
                )
            else:
                checks.append(
                    _pdf_check("lesson.scenes", "fail", "lesson plan has no scenes")
                )
            source_ids_in_plan = {
                source_id
                for scene in lesson_plan.scenes
                for source_id in scene.source_ids
            }
            unknown = sorted(source_ids_in_plan - set(excerpt_pages))
            if unknown:
                checks.append(
                    _pdf_check(
                        "lesson.source_references",
                        "fail",
                        "lesson cites source_id(s) missing from ingestion: "
                        + ", ".join(unknown),
                    )
                )
            else:
                checks.append(
                    _pdf_check(
                        "lesson.source_references",
                        "pass",
                        f"{len(source_ids_in_plan)} source reference(s) resolve",
                    )
                )
            mismatched_pages = [
                excerpt.source_id
                for scene in lesson_plan.scenes
                for excerpt in scene.source_excerpts
                if excerpt_pages.get(excerpt.source_id) != excerpt.page_number
            ]
            if mismatched_pages:
                checks.append(
                    _pdf_check(
                        "lesson.page_references",
                        "fail",
                        "lesson excerpts disagree with ingestion page numbers: "
                        + ", ".join(sorted(set(mismatched_pages))),
                    )
                )
            else:
                checks.append(
                    _pdf_check(
                        "lesson.page_references",
                        "pass",
                        "source page references match ingestion",
                    )
                )

    if meta_path.is_file():
        meta = _load_json(meta_path)
        requested = (meta.get("request") or {}).get(
            "requested_duration_seconds"
        )
        if lesson_plan is not None and requested is not None:
            delta = abs(
                lesson_plan.total_target_duration_seconds - float(requested)
            )
            if delta <= 0.05:
                checks.append(
                    _pdf_check(
                        "lesson.duration",
                        "pass",
                        f"planned duration matches {float(requested):.3f}s request",
                    )
                )
            else:
                checks.append(
                    _pdf_check(
                        "lesson.duration",
                        "fail",
                        f"planned duration differs from the request by {delta:.3f}s",
                    )
                )
        if lesson_plan is not None:
            from ..services.planning_artifacts import lesson_plan_sha256

            if meta.get("lesson_plan_sha256") == lesson_plan_sha256(lesson_plan):
                checks.append(
                    _pdf_check(
                        "lesson.cache_integrity",
                        "pass",
                        "lesson plan hash matches its metadata",
                    )
                )
            else:
                checks.append(
                    _pdf_check(
                        "lesson.cache_integrity",
                        "fail",
                        "lesson plan no longer matches its cached metadata",
                    )
                )
    else:
        checks.append(
            _pdf_check(
                "lesson.metadata",
                "warning",
                "lesson_plan.meta.json is missing; cache provenance is unavailable",
            )
        )

    if lesson_plan is not None:
        planning_dir = root / "planning"
        try:
            from ..services.planning_artifacts import load_planning_artifacts

            artifacts = load_planning_artifacts(
                planning_dir, lesson_plan, require_manifest=True
            )
        except Exception as exc:
            checks.append(
                _pdf_check(
                    "planning.artifacts",
                    "fail",
                    f"planning artifacts are missing or stale: {exc}",
                )
            )
        else:
            checks.append(
                _pdf_check(
                    "planning.artifacts",
                    "pass",
                    f"{len(artifacts)} scene planning artifact set(s) verified",
                )
            )
            coverage["planning_scenes"] = len(artifacts)
            semantic_errors: list[str] = []
            semantic_warnings: list[str] = []
            semantic_error_categories: dict[str, list[str]] = {}
            diagram_types: set[str] = set()
            strict_layout_scenes = 0
            for brief, (planning_result, _visual_result) in zip(
                lesson_plan.scenes, artifacts
            ):
                whiteboard = planning_result.whiteboard
                if whiteboard.layout_contract is not None:
                    strict_layout_scenes += 1
                else:
                    semantic_warnings.append(
                        f"{brief.scene_id} has no layout_contract"
                    )
                if whiteboard.diagrams:
                    diagram_types.update(
                        diagram.diagram_type.value
                        for diagram in whiteboard.diagrams
                    )
                else:
                    semantic_warnings.append(
                        f"{brief.scene_id} has no semantic diagram metadata"
                    )
                from ..whiteboard.diagram_validation import (
                    validate_diagram_intents,
                    validate_layout_contract,
                )

                for semantic_report in (
                    validate_diagram_intents(whiteboard),
                    validate_layout_contract(whiteboard),
                ):
                    for finding in semantic_report.errors:
                        message = (
                            f"{brief.scene_id} {finding.code}: {finding.message}"
                        )
                        semantic_errors.append(message)
                        code = finding.code
                        if "highlight" in code:
                            category = "highlight_policy"
                        elif "label" in code:
                            category = "label_policy"
                        elif any(
                            token in code
                            for token in (
                                "fraction",
                                "partition",
                                "diameter",
                                "circle",
                                "bar_",
                                "segment",
                                "graph",
                                "flowchart",
                                "axis",
                                "geometry",
                                "perpendicular",
                                "parallel",
                                "endpoint",
                            )
                        ):
                            category = "geometry_semantics"
                        else:
                            category = "semantic_structure"
                        semantic_error_categories.setdefault(
                            category, []
                        ).append(message)
                    semantic_warnings.extend(
                        f"{brief.scene_id} {finding.code}: {finding.message}"
                        for finding in semantic_report.warnings
                    )
            coverage["diagram_types"] = sorted(diagram_types)
            coverage["strict_layout_scenes"] = strict_layout_scenes
            if semantic_errors:
                checks.append(
                    _pdf_check(
                        "planning.semantic_diagrams",
                        "fail",
                        "; ".join(semantic_errors),
                    )
                )
            elif diagram_types:
                checks.append(
                    _pdf_check(
                        "planning.semantic_diagrams",
                        "pass",
                        "semantic diagram metadata validates for "
                        + ", ".join(sorted(diagram_types)),
                    )
                )
            else:
                checks.append(
                    _pdf_check(
                        "planning.semantic_diagrams",
                        "warning",
                        "no semantic diagram metadata; diagrams cannot be "
                        "proven complete",
                    )
                )
            for category, messages in sorted(
                semantic_error_categories.items()
            ):
                checks.append(
                    _pdf_check(
                        f"planning.{category}",
                        "fail",
                        "; ".join(messages),
                    )
                )
            if semantic_warnings:
                checks.append(
                    _pdf_check(
                        "planning.semantic_warnings",
                        "warning",
                        "; ".join(dict.fromkeys(semantic_warnings)),
                    )
                )
            provenance_errors: list[str] = []
            for brief, (planning_result, _visual_result) in zip(
                lesson_plan.scenes, artifacts
            ):
                if tuple(planning_result.scene.source_ids) != tuple(brief.source_ids):
                    provenance_errors.append(
                        f"{brief.scene_id} source excerpts changed during packaging"
                    )
                allowed = set(brief.source_ids)
                for point in planning_result.script.key_points:
                    unknown = set(point.source_ids) - allowed
                    if unknown:
                        provenance_errors.append(
                            f"{brief.scene_id} key point {point.key_point_id} "
                            f"cites {', '.join(sorted(unknown))}"
                        )
            if provenance_errors:
                checks.append(
                    _pdf_check(
                        "provenance.planning",
                        "fail",
                        "; ".join(provenance_errors),
                    )
                )
            else:
                checks.append(
                    _pdf_check(
                        "provenance.planning",
                        "pass",
                        "source references survive planning and packaging",
                    )
                )

        used_pages = sorted(
            {
                excerpt.page_number
                for scene in lesson_plan.scenes
                for excerpt in scene.source_excerpts
            }
        )
        coverage["source_pages_used"] = used_pages
        coverage["source_ids_used"] = sorted(
            {
                source_id
                for scene in lesson_plan.scenes
                for source_id in scene.source_ids
            }
        )
        coverage["source_ids_unused"] = sorted(
            set(excerpt_pages) - set(coverage["source_ids_used"])
        )
        if used_pages and selected_pages:
            unused_pages = sorted(selected_pages - set(used_pages))
            coverage["source_pages_unused"] = unused_pages
            if unused_pages:
                checks.append(
                    _pdf_check(
                        "provenance.page_coverage",
                        "warning",
                        "selected page(s) not cited by the lesson: "
                        + ", ".join(str(page) for page in unused_pages),
                    )
                )
            else:
                checks.append(
                    _pdf_check(
                        "provenance.page_coverage",
                        "pass",
                        "every selected page contributed at least one source excerpt",
                    )
                )

    failing = [check for check in checks if check.status == "fail"]
    status = (
        "failed"
        if failing
        else (
            "warning"
            if any(check.status == "warning" for check in checks)
            else "passed"
        )
    )
    return QualityReport(
        job_dir=str(root.resolve()),
        job_id=job_id,
        status=status,
        checks=tuple(checks),
        coverage=coverage,
    )


__all__ = ["QualityCheck", "QualityReport", "evaluate_job", "evaluate_pdf_workflow"]
