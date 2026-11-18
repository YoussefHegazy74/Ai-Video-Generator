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
    figures = visual.get("source_figures") or []
    checks.append(
        QualityCheck(
            f"{scene_id}.coverage",
            "pass",
            (
                f"{len(text_elements)} text element(s), {len(actions)} drawing "
                f"action(s), {len(highlights)} highlight(s), {len(figures)} "
                f"source figure(s)"
            ),
        )
    )
    if figures:
        invalid = [
            figure.get("figure_id")
            for figure in figures
            if not figure.get("figure_sha256")
            or not figure.get("source_pdf_sha256")
            or (
                figure.get("association_confidence") in {"probable", "unmapped"}
                and not figure.get("reviewed")
            )
        ]
        checks.append(
            QualityCheck(
                f"{scene_id}.source_figure_provenance",
                "fail" if invalid else "pass",
                "invalid source figure provenance: "
                + ", ".join(str(item) for item in invalid)
                if invalid
                else f"{len(figures)} source figure(s) retain hashes and review state",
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
        coverage["source_figures"] = sum(
            len((scene.get("visual") or {}).get("source_figures") or [])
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


def _word_set(text: str) -> set[str]:
    import re

    return {
        word.casefold()
        for word in re.findall(r"[A-Za-z\u0600-\u06FF]{4,}", text or "")
    }


def _quality_rect(value: Any) -> bool:
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return False
    try:
        left, top, right, bottom = (float(item) for item in value)
    except (TypeError, ValueError):
        return False
    return 0 <= left < right <= 1.000001 and 0 <= top < bottom <= 1.000001


def _figure_quality_checks(
    *,
    root: Path,
    job_dir: Path | None,
    ingestion: dict[str, Any],
    coverage: dict[str, Any],
) -> list[QualityCheck]:
    checks: list[QualityCheck] = []
    association_path = root / "figures" / "figure_associations.json"
    if not association_path.is_file():
        return checks
    try:
        association_payload = _load_json(association_path)
    except Exception as exc:
        checks.append(
            _pdf_check(
                "figure.provenance",
                "fail",
                f"figure association artifact is unreadable: {exc}",
            )
        )
        return checks
    associations = association_payload.get("associations") or []
    figures = {
        str(item.get("figure_id")): item
        for item in ingestion.get("figures") or []
        if isinstance(item, dict)
    }
    source_sha = str((ingestion.get("source") or {}).get("sha256") or "")
    association_sha = str(association_payload.get("source_pdf_sha256") or "")
    provenance_errors: list[str] = []
    for item in associations:
        figure_id = str(item.get("figure_id") or "")
        extracted = figures.get(figure_id)
        if extracted is None:
            provenance_errors.append(f"{figure_id}: missing ingestion metadata")
            continue
        if association_sha != source_sha:
            provenance_errors.append(f"{figure_id}: source PDF hash mismatch")
        if extracted.get("sha256") != item.get("figure_sha256"):
            # Older association files did not repeat the figure hash; compare
            # only when the field is present.
            if item.get("figure_sha256") is not None:
                provenance_errors.append(f"{figure_id}: figure hash mismatch")
    if provenance_errors:
        checks.append(
            _pdf_check(
                "figure.provenance",
                "fail",
                "source-figure provenance is incomplete: "
                + "; ".join(provenance_errors[:8]),
            )
        )
        coverage["figure_provenance"] = "fail"
    else:
        checks.append(
            _pdf_check(
                "figure.provenance",
                "pass",
                f"{len(associations)} figure association(s) retain page and source-PDF "
                "provenance",
            )
        )
        coverage["figure_provenance"] = "pass"

    statuses = [str(item.get("status") or "unmapped") for item in associations]
    if associations:
        checks.append(
            _pdf_check(
                "figure.association",
                "pass",
                f"figure associations: {statuses.count('confirmed')} confirmed, "
                f"{statuses.count('probable')} probable, "
                f"{statuses.count('unmapped')} unmapped",
            )
        )
        coverage["figure_association"] = "pass"

    decisions_path = root / "figures" / "figure_decisions.json"
    decisions: dict[str, dict[str, Any]] = {}
    legacy_associations = str(association_payload.get("schema_version") or "1.0") == "1.0"
    if decisions_path.is_file():
        try:
            payload = _load_json(decisions_path)
            decisions = {
                str(item.get("figure_id")): item
                for item in payload.get("decisions") or []
                if isinstance(item, dict)
            }
        except Exception as exc:
            checks.append(
                _pdf_check(
                    "figure.usage_justification",
                    "fail",
                    f"figure decision artifact is unreadable: {exc}",
                )
            )
            coverage["figure_usage_justification"] = "fail"
            decisions = {}
    missing_decisions = [
        str(item.get("figure_id"))
        for item in associations
        if str(item.get("figure_id")) not in decisions
    ]
    bad_justification: list[str] = []
    for figure_id, decision in decisions.items():
        usage = str(decision.get("usage") or "")
        if not str(decision.get("reason") or "").strip():
            bad_justification.append(f"{figure_id}: missing reason")
        if usage in {"display_source_figure", "source_with_explanation"}:
            association = next(
                (
                    item
                    for item in associations
                    if str(item.get("figure_id")) == figure_id
                ),
                None,
            )
            if association is None:
                bad_justification.append(f"{figure_id}: unknown association")
            elif (
                association.get("status") != "confirmed"
                and not decision.get("reviewed")
            ):
                bad_justification.append(
                    f"{figure_id}: uncertain association rendered without review"
                )
    if associations and missing_decisions and not decisions_path.is_file() and legacy_associations:
        checks.append(
            _pdf_check(
                "figure.usage_justification",
                "warning",
                "legacy figure associations have no usage decisions; review is "
                "required before rendering them",
            )
        )
        coverage["figure_usage_justification"] = "warning"
    elif bad_justification or (associations and missing_decisions):
        checks.append(
            _pdf_check(
                "figure.usage_justification",
                "fail",
                "figure usage is not fully justified: "
                + "; ".join(bad_justification + [
                    f"{item}: missing decision" for item in missing_decisions
                ])[:1000],
            )
        )
        coverage["figure_usage_justification"] = "fail"
    elif associations:
        checks.append(
            _pdf_check(
                "figure.usage_justification",
                "pass",
                f"{len(decisions)} explicit figure usage decision(s) have reasons",
            )
        )
        coverage["figure_usage_justification"] = "pass"

    if job_dir is None:
        rendered = 0
        for decision in decisions.values():
            if decision.get("usage") in {
                "display_source_figure",
                "source_with_explanation",
            }:
                rendered += 1
        if rendered:
            checks.append(
                _pdf_check(
                    "figure.rendering_integrity",
                    "warning",
                    f"{rendered} source figure(s) approved for rendering, but no "
                    "media job exists yet",
                )
            )
            coverage["figure_rendering_integrity"] = "warning"
        return checks

    scene_set_path = job_dir / "scene_set.json"
    try:
        scene_set = _load_json(scene_set_path)
    except Exception as exc:
        checks.append(
            _pdf_check(
                "figure.rendering_integrity",
                "fail",
                f"scene set is unavailable for figure verification: {exc}",
            )
        )
        coverage["figure_rendering_integrity"] = "fail"
        return checks
    scenes = scene_set.get("scenes") or []
    rendered_figures: list[dict[str, Any]] = []
    for scene in scenes:
        visual = scene.get("visual") or {}
        for figure in visual.get("source_figures") or []:
            if isinstance(figure, dict):
                rendered_figures.append({"scene": scene, "figure": figure})
    coverage["figures_rendered"] = len(rendered_figures)
    integrity_errors: list[str] = []
    caption_errors: list[str] = []
    layout_errors: list[str] = []
    relevance_warnings: list[str] = []
    for item in rendered_figures:
        scene = item["scene"]
        figure = item["figure"]
        figure_id = str(figure.get("figure_id") or "")
        if figure.get("association_confidence") == "unmapped" and not figure.get("reviewed"):
            integrity_errors.append(f"{figure_id}: unmapped figure rendered")
        asset_key = str(figure.get("artifact_key") or "")
        candidate = (root / asset_key).resolve()
        try:
            candidate.relative_to(root.resolve())
        except ValueError:
            integrity_errors.append(f"{figure_id}: asset path escapes workflow root")
        else:
            if not candidate.is_file():
                integrity_errors.append(f"{figure_id}: asset missing")
            else:
                import hashlib

                if hashlib.sha256(candidate.read_bytes()).hexdigest() != figure.get(
                    "figure_sha256"
                ):
                    integrity_errors.append(f"{figure_id}: asset hash mismatch")
        # Renderer manifests are recorded through the scene media metadata, and
        # validator checks already inspect them. Here we verify the scene
        # contract's layout/caption metadata remains coherent.
        if figure.get("caption") and not figure.get("association_source"):
            caption_errors.append(f"{figure_id}: caption without section provenance")
        if figure.get("layout") == "highlight" and not figure.get("highlight_box"):
            layout_errors.append(f"{figure_id}: highlight layout without coordinates")
        if figure.get("association_confidence") == "probable" and not figure.get("reviewed"):
            integrity_errors.append(f"{figure_id}: probable figure rendered unreviewed")
        caption_words = _word_set(str(figure.get("caption") or ""))
        excerpt_words = _word_set(str(figure.get("source_excerpt") or ""))
        narration_words = _word_set(str(scene.get("narration") or ""))
        anchors = caption_words or excerpt_words
        if anchors and not (anchors & narration_words):
            relevance_warnings.append(
                f"{figure_id}: no shared content word between caption/excerpt and narration"
            )
    if integrity_errors:
        checks.append(
            _pdf_check(
                "figure.rendering_integrity",
                "fail",
                "; ".join(integrity_errors[:8]),
            )
        )
        coverage["figure_rendering_integrity"] = "fail"
    else:
        checks.append(
            _pdf_check(
                "figure.rendering_integrity",
                "pass",
                f"{len(rendered_figures)} rendered source figure(s) retain verified "
                "assets, review state, and provenance",
            )
        )
        coverage["figure_rendering_integrity"] = "pass"
    if caption_errors or layout_errors:
        checks.append(
            _pdf_check(
                "figure.caption_layout",
                "fail",
                "; ".join(caption_errors + layout_errors)[:1000],
            )
        )
        coverage["figure_caption_layout"] = "fail"
    else:
        checks.append(
            _pdf_check(
                "figure.caption_layout",
                "pass",
                "rendered figure captions and layout declarations are coherent",
            )
        )
        coverage["figure_caption_layout"] = "pass"
    if relevance_warnings:
        checks.append(
            _pdf_check(
                "figure.narration_relevance",
                "warning",
                "; ".join(relevance_warnings[:8]),
            )
        )
        coverage["figure_narration_relevance"] = "warning"
    else:
        checks.append(
            _pdf_check(
                "figure.narration_relevance",
                "pass",
                "rendered figure captions/excerpts share vocabulary with narration"
                if rendered_figures
                else "no source figures were rendered",
            )
        )
        coverage["figure_narration_relevance"] = "pass"
    return checks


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
                    "page provenance; usage is decided separately after review",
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
        checks.extend(
            _figure_quality_checks(
                root=root,
                job_dir=Path(job_dir) if job_dir is not None else None,
                ingestion=ingestion,
                coverage=coverage,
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

    # Educational dimensions are part of the persisted quality report, not a
    # separate opt-in score. Figure checks are already emitted above; add the
    # education.* dimensions and keep their coverage separate.
    try:
        from .educational_quality import evaluate_educational_quality

        education_checks, education_coverage = evaluate_educational_quality(
            workflow_dir=root, job_dir=job_dir
        )
        checks.extend(
            check
            for check in education_checks
            if check.name.startswith("education.")
        )
        coverage["education"] = education_coverage
    except Exception as exc:  # pragma: no cover - defensive report path
        checks.append(
            _pdf_check(
                "education.evaluator",
                "warning",
                f"educational evaluator failed: {type(exc).__name__}: {exc}",
            )
        )

    failing = [check for check in checks if check.status == "fail"]
    blocking_education = [
        check
        for check in checks
        if check.name.startswith("education.") and check.status == "fail"
    ]
    coverage["quality_gate"] = (
        "blocked"
        if failing
        else "review_required"
        if blocking_education or any(check.status == "warning" for check in checks)
        else "passed"
    )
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
