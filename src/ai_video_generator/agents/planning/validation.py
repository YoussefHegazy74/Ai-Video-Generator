"""Validation and construction for generated lesson plans.

Responsibility: keep source fidelity and structural checks deterministic instead
of trusting the model to validate itself.
Workflow: parse the planner payload into drafts, validate drafts against the
request, normalize durations, then construct the strict ``LessonPlan`` contract.
Inputs: a parsed planner payload and ``LessonPlannerRequest``.
Outputs: validated ``LessonPlan`` values, warnings, and validation reports.
Interacts with: ``lesson_planner_agent.py``, ``duration`` allocation, source
contracts, and the PDF workflow's quality report.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

from ...models.base import (
    ContractError,
    ensure_sequence,
    require_id_tuple,
    require_keys,
    require_number,
    require_text,
    require_text_tuple,
    require_unique,
)
from ...models.lesson_plan import LessonPlan, PersonalizationBrief, SceneBrief
from ...models.source import require_source_pages_selected
from ..scene_planning.validation import (
    IssueSeverity,
    ValidationIssue,
    ValidationReport,
)
from .contracts import LessonPlannerRequest, MAX_PLANNER_TOPICS
from .durations import DurationAllocationError, normalize_scene_durations

_MAX_SCENE_SECONDS = 600.0


class PlannerOutputError(ValueError):
    """Raised when planner output cannot be converted into a valid lesson."""


@dataclass(frozen=True, slots=True)
class SceneDraft:
    title: str
    objective: str
    topics: tuple[str, ...]
    target_duration_seconds: float
    source_ids: tuple[str, ...]
    covered_objectives: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class LessonPlanDraft:
    title: str
    description: str
    learning_objectives: tuple[str, ...]
    prerequisites: tuple[str, ...]
    scenes: tuple[SceneDraft, ...]


def _error(code: str, message: str, path: str | None = None) -> ValidationIssue:
    return ValidationIssue(
        severity=IssueSeverity.ERROR, code=code, message=message, path=path
    )


def _warning(code: str, message: str, path: str | None = None) -> ValidationIssue:
    return ValidationIssue(
        severity=IssueSeverity.WARNING, code=code, message=message, path=path
    )


def _report(issues: Iterable[ValidationIssue]) -> ValidationReport:
    return ValidationReport(issues=tuple(issues))


def _normalized_text(value: str) -> str:
    return " ".join(value.casefold().split())


def parse_planner_output(
    payload: Any,
    request: LessonPlannerRequest,
) -> LessonPlanDraft:
    """Parse a model payload into drafts without silently filling missing data."""
    mapping = require_keys(
        payload,
        allowed={
            "title",
            "description",
            "learning_objectives",
            "prerequisites",
            "scenes",
        },
        required={
            "title",
            "description",
            "learning_objectives",
            "prerequisites",
            "scenes",
        },
        field="lesson_plan",
    )
    scene_items = ensure_sequence(mapping["scenes"], "lesson_plan.scenes")
    if not scene_items:
        raise ContractError("lesson_plan.scenes must contain at least one scene")
    if len(scene_items) > request.max_scenes:
        raise ContractError(
            f"lesson_plan.scenes must contain at most {request.max_scenes} scenes"
        )

    scenes: list[SceneDraft] = []
    for index, item in enumerate(scene_items):
        field = f"lesson_plan.scenes[{index}]"
        scene = require_keys(
            item,
            allowed={
                "title",
                "objective",
                "topics",
                "target_duration_seconds",
                "source_ids",
                "covered_objectives",
            },
            required={
                "title",
                "objective",
                "topics",
                "target_duration_seconds",
                "source_ids",
            },
            field=field,
        )
        scenes.append(
            SceneDraft(
                title=require_text(scene["title"], f"{field}.title", max_length=300),
                objective=require_text(
                    scene["objective"], f"{field}.objective", max_length=4_000
                ),
                topics=require_text_tuple(
                    scene["topics"],
                    f"{field}.topics",
                    min_items=1,
                    max_items=MAX_PLANNER_TOPICS,
                    max_length=300,
                ),
                target_duration_seconds=require_number(
                    scene["target_duration_seconds"],
                    f"{field}.target_duration_seconds",
                    min_value=1.0,
                    max_value=_MAX_SCENE_SECONDS,
                ),
                source_ids=require_id_tuple(
                    scene["source_ids"],
                    f"{field}.source_ids",
                    min_items=1,
                    max_items=20,
                ),
                covered_objectives=require_text_tuple(
                    scene.get("covered_objectives", []),
                    f"{field}.covered_objectives",
                    max_items=10,
                    max_length=1_000,
                ),
            )
        )

    return LessonPlanDraft(
        title=require_text(mapping["title"], "lesson_plan.title", max_length=500),
        description=require_text(
            mapping["description"], "lesson_plan.description", max_length=4_000
        ),
        learning_objectives=require_text_tuple(
            mapping["learning_objectives"],
            "lesson_plan.learning_objectives",
            min_items=1,
            max_items=10,
            max_length=1_000,
        ),
        prerequisites=require_text_tuple(
            mapping["prerequisites"],
            "lesson_plan.prerequisites",
            max_items=10,
            max_length=1_000,
        ),
        scenes=tuple(scenes),
    )


def validate_planner_draft(
    draft: LessonPlanDraft,
    request: LessonPlannerRequest,
) -> ValidationReport:
    """Validate draft semantics before constructing the lesson contract."""
    if not isinstance(draft, LessonPlanDraft):
        return _report([_error("planner.type", "lesson draft has an invalid type")])
    if not isinstance(request, LessonPlannerRequest):
        return _report([_error("planner.request_type", "request has an invalid type")])

    issues: list[ValidationIssue] = []
    if request.lesson_title is not None and draft.title != request.lesson_title:
        issues.append(
            _warning(
                "planner.title_replaced",
                "planner title differed from the requested title; the requested "
                "title will be used",
                "lesson_plan.title",
            )
        )

    allowed_sources = set(request.allowed_source_ids)
    scene_titles: set[str] = set()
    scene_objectives: set[str] = set()
    cited: set[str] = set()

    for index, scene in enumerate(draft.scenes):
        path = f"lesson_plan.scenes[{index}]"
        title_key = _normalized_text(scene.title)
        objective_key = _normalized_text(scene.objective)
        if title_key in scene_titles:
            issues.append(
                _error(
                    "planner.duplicate_scene_title",
                    f"scene title {scene.title!r} is repeated; split the lesson "
                    "into distinct teaching ideas",
                    f"{path}.title",
                )
            )
        scene_titles.add(title_key)
        if objective_key in scene_objectives:
            issues.append(
                _error(
                    "planner.duplicate_scene_objective",
                    f"scene objective at index {index} repeats another scene; "
                    "avoid arbitrary scene fragmentation",
                    f"{path}.objective",
                )
            )
        scene_objectives.add(objective_key)

        if len(scene.title.strip()) < 3:
            issues.append(
                _error(
                    "planner.meaningless_scene_title",
                    f"scene title at index {index} is too short to be meaningful",
                    f"{path}.title",
                )
            )
        if len(scene.objective.strip()) < 10:
            issues.append(
                _error(
                    "planner.meaningless_scene_objective",
                    f"scene objective at index {index} is too short to describe a "
                    "teaching goal",
                    f"{path}.objective",
                )
            )
        if len(set(_normalized_text(topic) for topic in scene.topics)) != len(
            scene.topics
        ):
            issues.append(
                _error(
                    "planner.duplicate_topic",
                    f"scene at index {index} repeats a topic",
                    f"{path}.topics",
                )
            )
        try:
            require_unique(scene.source_ids, f"{path}.source_ids")
        except ContractError as exc:
            issues.append(_error("planner.duplicate_source_id", str(exc), f"{path}.source_ids"))
        unknown = set(scene.source_ids) - allowed_sources
        if unknown:
            issues.append(
                _error(
                    "planner.unknown_source_ids",
                    f"scene at index {index} cites source_id(s) not present in the "
                    f"selected pages: {', '.join(sorted(unknown))}",
                    f"{path}.source_ids",
                )
            )
        cited.update(scene.source_ids)

    declared_objectives = {
        _normalized_text(objective)
        for objective in (*request.learning_objectives, *draft.learning_objectives)
    }
    covered_objectives: set[str] = set()
    for index, scene in enumerate(draft.scenes):
        unknown = [
            objective
            for objective in scene.covered_objectives
            if _normalized_text(objective) not in declared_objectives
        ]
        if unknown:
            issues.append(
                _error(
                    "planner.unknown_covered_objective",
                    f"scene at index {index} covers objective text that is not "
                    "declared by the lesson: " + "; ".join(unknown),
                    f"lesson_plan.scenes[{index}].covered_objectives",
                )
            )
        covered_objectives.update(
            _normalized_text(objective) for objective in scene.covered_objectives
        )
    uncovered = [
        objective
        for objective in (*request.learning_objectives, *draft.learning_objectives)
        if _normalized_text(objective) not in covered_objectives
    ]
    if uncovered:
        issues.append(
            _warning(
                "planner.objective_not_explicitly_covered",
                "objective(s) are not explicitly mapped to a scene: "
                + "; ".join(uncovered),
                "lesson_plan.learning_objectives",
            )
        )

    raw_total = sum(scene.target_duration_seconds for scene in draft.scenes)
    requested = request.requested_duration_seconds
    if abs(raw_total - requested) > max(2.0, requested * 0.5):
        issues.append(
            _warning(
                "planner.duration_normalized",
                f"model allocated {raw_total:.1f}s for a {requested:.1f}s lesson; "
                "scene durations will be normalized deterministically",
                "lesson_plan.scenes",
            )
        )

    minimum = len(draft.scenes) * request.min_scene_duration_seconds
    maximum = len(draft.scenes) * request.max_scene_duration_seconds
    if requested < minimum - 1e-9:
        issues.append(
            _error(
                "planner.duration_too_short",
                f"{len(draft.scenes)} scene(s) need at least {minimum:.1f}s but the "
                f"requested duration is {requested:.1f}s",
                "lesson_plan.scenes",
            )
        )
    if requested > maximum + 1e-9:
        issues.append(
            _error(
                "planner.duration_too_long",
                f"{len(draft.scenes)} scene(s) can cover at most {maximum:.1f}s but "
                f"the requested duration is {requested:.1f}s",
                "lesson_plan.scenes",
            )
        )

    if len(draft.description.strip()) < 20:
        issues.append(
            _warning(
                "planner.short_description",
                "lesson description is very short; verify that it describes the "
                "lesson rather than restating the title",
                "lesson_plan.description",
            )
        )

    unused = [
        excerpt.source_id
        for excerpt in request.source_excerpts
        if excerpt.source_id not in cited
    ]
    if unused:
        issues.append(
            _warning(
                "planner.unused_source_excerpts",
                "the plan does not cite these supplied excerpts: "
                + ", ".join(unused),
                "lesson_plan.scenes",
            )
        )

    return _report(issues)


def build_lesson_plan(
    draft: LessonPlanDraft,
    request: LessonPlannerRequest,
    *,
    duration_report: ValidationReport | None = None,
) -> LessonPlan:
    """Construct the strict ``LessonPlan`` contract from a validated draft.

    Raises:
        PlannerOutputError: scene durations cannot satisfy the limits, or the
            strict lesson contract rejects the assembled values.
    """
    report = duration_report or validate_planner_draft(draft, request)
    if not report.is_valid:
        raise PlannerOutputError(report.summary)

    durations = _allocate(draft, request)
    title = request.lesson_title or draft.title
    objectives = _merge_text(
        request.learning_objectives,
        draft.learning_objectives,
        limit=30,
    )
    scenes = tuple(
        SceneBrief(
            scene_id=f"scene-{index:03d}",
            sequence=index,
            title=scene.title,
            objective=scene.objective,
            topics=scene.topics,
            target_duration_seconds=durations[index - 1],
            source_excerpts=tuple(
                excerpt
                for excerpt in request.source_excerpts
                if excerpt.source_id in set(scene.source_ids)
            ),
            covered_objectives=scene.covered_objectives,
        )
        for index, scene in enumerate(draft.scenes, start=1)
    )
    try:
        plan = LessonPlan(
            lesson_id=request.lesson_id,
            title=title,
            description=draft.description,
            learning_objectives=objectives,
            prerequisites=draft.prerequisites,
            selected_pages=request.selected_pages,
            preferences=PersonalizationBrief(
                audience_level=request.audience_level,
                language=request.language,
                teaching_style=request.teaching_style,
                style_guidance=request.style_guidance,
            ),
            scenes=scenes,
        )
    except ContractError as exc:
        raise PlannerOutputError(f"lesson plan contract validation failed: {exc}") from exc

    post_report = validate_lesson_plan(plan, request)
    if not post_report.is_valid:
        raise PlannerOutputError(post_report.summary)
    return plan


def _allocate(
    draft: LessonPlanDraft,
    request: LessonPlannerRequest,
) -> tuple[float, ...]:
    try:
        return normalize_scene_durations(
            [scene.target_duration_seconds for scene in draft.scenes],
            total_seconds=request.requested_duration_seconds,
            min_seconds=request.min_scene_duration_seconds,
            max_seconds=request.max_scene_duration_seconds,
        )
    except DurationAllocationError as exc:
        raise PlannerOutputError(str(exc)) from exc


def _merge_text(
    preferred: tuple[str, ...],
    generated: tuple[str, ...],
    *,
    limit: int,
) -> tuple[str, ...]:
    merged: list[str] = []
    seen: set[str] = set()
    for value in (*preferred, *generated):
        key = _normalized_text(value)
        if key in seen:
            continue
        seen.add(key)
        merged.append(value)
        if len(merged) >= limit:
            break
    return tuple(merged)


def validate_lesson_plan(
    plan: LessonPlan,
    request: LessonPlannerRequest,
) -> ValidationReport:
    """Validate a finished plan against the source request.

    The strict contract already checks identifiers, ordering, page selection, and
    per-scene source uniqueness. This report adds planner-specific invariants and
    actionable warnings for the workflow quality report.
    """
    if not isinstance(plan, LessonPlan):
        return _report([_error("planner.plan_type", "lesson plan has an invalid type")])
    if not isinstance(request, LessonPlannerRequest):
        return _report([_error("planner.request_type", "request has an invalid type")])

    issues: list[ValidationIssue] = []
    if plan.lesson_id != request.lesson_id:
        issues.append(
            _error(
                "planner.lesson_id_mismatch",
                f"plan lesson_id {plan.lesson_id!r} does not match request "
                f"{request.lesson_id!r}",
                "lesson.lesson_id",
            )
        )
    if not plan.learning_objectives:
        issues.append(
            _error(
                "planner.no_objectives",
                "lesson plan must contain at least one learning objective",
                "lesson.learning_objectives",
            )
        )
    if not plan.description.strip():
        issues.append(
            _error(
                "planner.no_description",
                "lesson plan must contain a description",
                "lesson.description",
            )
        )
    if not plan.scenes:
        issues.append(
            _error("planner.no_scenes", "lesson plan has no scenes", "lesson.scenes")
        )
    if len(plan.scenes) > request.max_scenes:
        issues.append(
            _error(
                "planner.too_many_scenes",
                f"lesson plan has {len(plan.scenes)} scenes, maximum is "
                f"{request.max_scenes}",
                "lesson.scenes",
            )
        )

    allowed_sources = set(request.allowed_source_ids)
    for index, scene in enumerate(plan.scenes):
        path = f"lesson.scenes[{index}]"
        unknown = set(scene.source_ids) - allowed_sources
        if unknown:
            issues.append(
                _error(
                    "planner.unknown_source_ids",
                    f"scene {scene.scene_id!r} cites unknown source_id(s): "
                    f"{', '.join(sorted(unknown))}",
                    f"{path}.source_excerpts",
                )
            )
        if not (
            request.min_scene_duration_seconds - 1e-6
            <= scene.target_duration_seconds
            <= request.max_scene_duration_seconds + 1e-6
        ):
            issues.append(
                _error(
                    "planner.scene_duration_out_of_range",
                    f"scene {scene.scene_id!r} duration "
                    f"{scene.target_duration_seconds:.3f}s is outside "
                    f"[{request.min_scene_duration_seconds:.3f}, "
                    f"{request.max_scene_duration_seconds:.3f}]",
                    f"{path}.target_duration_seconds",
                )
            )
    require_source_pages_selected(
        [excerpt for scene in plan.scenes for excerpt in scene.source_excerpts],
        request.selected_pages,
        "planner.lesson_plan",
    )

    total = plan.total_target_duration_seconds
    if abs(total - request.requested_duration_seconds) > 0.05:
        issues.append(
            _error(
                "planner.total_duration_mismatch",
                f"normalized lesson duration {total:.3f}s does not match requested "
                f"{request.requested_duration_seconds:.3f}s",
                "lesson.scenes",
            )
        )

    used_pages = {
        excerpt.page_number
        for scene in plan.scenes
        for excerpt in scene.source_excerpts
    }
    selected_pages = {
        page
        for page_range in request.selected_pages
        for page in range(page_range.start_page, page_range.end_page + 1)
    }
    unused_pages = sorted(selected_pages - used_pages)
    if unused_pages:
        issues.append(
            _warning(
                "planner.unused_selected_pages",
                "no scene cites source material from page(s): "
                + ", ".join(str(page) for page in unused_pages),
                "lesson.scenes",
            )
        )
    unused_sources = [
        excerpt.source_id
        for excerpt in request.source_excerpts
        if excerpt.source_id not in {
            source_id for scene in plan.scenes for source_id in scene.source_ids
        }
    ]
    if unused_sources:
        issues.append(
            _warning(
                "planner.unused_source_excerpts",
                "the lesson does not cite these supplied excerpts: "
                + ", ".join(unused_sources),
                "lesson.scenes",
            )
        )
    return _report(issues)


__all__ = [
    "LessonPlanDraft",
    "PlannerOutputError",
    "SceneDraft",
    "build_lesson_plan",
    "parse_planner_output",
    "validate_lesson_plan",
    "validate_planner_draft",
]
