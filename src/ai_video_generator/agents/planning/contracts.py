"""Contracts for PDF/source-to-LessonPlan planning.

Responsibility: define the deterministic request and result boundary between
document ingestion and the lesson-planning agent.
Workflow: ``PDFWorkflow`` builds a ``LessonPlannerRequest`` from selected source
excerpts, the agent returns a ``LessonPlanningResult`` containing a validated
``LessonPlan`` plus provenance metadata.
Inputs: selected ``PageRange`` values, ``SourceExcerpt`` objects, learner
preferences, an optional fixed title, and duration constraints.
Outputs: validated request/result contracts with stable serialization.
Interacts with: ``ingestion``, ``services.pdf_workflow``, the planner agent, and
the existing ``LessonPlanningPipeline``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ...models.base import (
    ContractError,
    ContractModel,
    ensure_sequence,
    require_enum,
    require_id,
    require_int,
    require_keys,
    require_number,
    require_text,
    require_text_tuple,
)
from ...models.lesson_plan import AudienceLevel, LessonPlan
from ...models.source import (
    PageRange,
    SourceExcerpt,
    require_source_pages_selected,
    require_unique_source_ids,
    source_excerpts_from_sequence,
)

PLANNER_SCHEMA_VERSION = "1.0"
MIN_REQUESTED_DURATION_SECONDS = 5.0
MAX_REQUESTED_DURATION_SECONDS = 14_400.0
MAX_PLANNER_SCENES = 8
MAX_PLANNER_TOPICS = 12
MAX_PLANNER_OBJECTIVES = 30


@dataclass(frozen=True, slots=True)
class LessonPlannerRequest(ContractModel):
    """Everything the planner needs, with no hidden provider state.

    ``source_excerpts`` are passed to the model in full. Scene ids are owned by
    the planner, so the model never invents identifiers that downstream agents
    must trust.
    """

    lesson_id: str
    document_id: str
    document_title: str
    selected_pages: tuple[PageRange, ...]
    source_excerpts: tuple[SourceExcerpt, ...]
    language: str
    audience_level: AudienceLevel
    requested_duration_seconds: float
    teaching_style: str
    style_guidance: str = ""
    lesson_title: str | None = None
    learning_objectives: tuple[str, ...] = ()
    min_scene_duration_seconds: float = 4.0
    max_scene_duration_seconds: float = 120.0
    max_scenes: int = MAX_PLANNER_SCENES
    schema_version: str = PLANNER_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != PLANNER_SCHEMA_VERSION:
            raise ContractError(
                f"planner_request.schema_version must be {PLANNER_SCHEMA_VERSION!r}"
            )
        require_id(self.lesson_id, "planner_request.lesson_id")
        require_id(self.document_id, "planner_request.document_id")
        require_text(
            self.document_title,
            "planner_request.document_title",
            max_length=500,
        )
        pages = ensure_sequence(self.selected_pages, "planner_request.selected_pages")
        if not pages or not all(isinstance(item, PageRange) for item in pages):
            raise ContractError(
                "planner_request.selected_pages must contain PageRange objects"
            )
        object.__setattr__(self, "selected_pages", tuple(pages))
        excerpts = self.source_excerpts
        if not isinstance(excerpts, tuple) or not excerpts:
            raise ContractError(
                "planner_request.source_excerpts must contain at least one excerpt"
            )
        if not all(isinstance(item, SourceExcerpt) for item in excerpts):
            raise ContractError(
                "planner_request.source_excerpts must contain SourceExcerpt objects"
            )
        require_unique_source_ids(excerpts, "planner_request.source_excerpts")
        require_source_pages_selected(
            excerpts,
            self.selected_pages,
            "planner_request.source_excerpts",
        )
        for excerpt in excerpts:
            if excerpt.reference.document_id != self.document_id:
                raise ContractError(
                    "planner_request.source_excerpts must reference document_id "
                    f"'{self.document_id}', got '{excerpt.reference.document_id}'"
                )
        require_text(self.language, "planner_request.language", max_length=64)
        if not isinstance(self.audience_level, AudienceLevel):
            object.__setattr__(
                self,
                "audience_level",
                require_enum(
                    self.audience_level,
                    AudienceLevel,
                    "planner_request.audience_level",
                ),
            )
        require_number(
            self.requested_duration_seconds,
            "planner_request.requested_duration_seconds",
            min_value=MIN_REQUESTED_DURATION_SECONDS,
            max_value=MAX_REQUESTED_DURATION_SECONDS,
        )
        require_text(
            self.teaching_style,
            "planner_request.teaching_style",
            max_length=120,
        )
        require_text(
            self.style_guidance,
            "planner_request.style_guidance",
            max_length=4_000,
            allow_empty=True,
        )
        if self.lesson_title is not None:
            require_text(
                self.lesson_title,
                "planner_request.lesson_title",
                max_length=500,
            )
        objectives = require_text_tuple(
            self.learning_objectives,
            "planner_request.learning_objectives",
            max_items=MAX_PLANNER_OBJECTIVES,
            max_length=1_000,
        )
        object.__setattr__(self, "learning_objectives", objectives)
        require_number(
            self.min_scene_duration_seconds,
            "planner_request.min_scene_duration_seconds",
            min_value=1.0,
            max_value=600.0,
        )
        require_number(
            self.max_scene_duration_seconds,
            "planner_request.max_scene_duration_seconds",
            min_value=1.0,
            max_value=3_600.0,
        )
        if self.max_scene_duration_seconds < self.min_scene_duration_seconds:
            raise ContractError(
                "planner_request.max_scene_duration_seconds must be >= "
                "min_scene_duration_seconds"
            )
        require_int(
            self.max_scenes,
            "planner_request.max_scenes",
            min_value=1,
            max_value=MAX_PLANNER_SCENES,
        )

    @property
    def allowed_source_ids(self) -> tuple[str, ...]:
        return tuple(excerpt.source_id for excerpt in self.source_excerpts)

    @classmethod
    def from_dict(cls, data: Any) -> "LessonPlannerRequest":
        mapping = require_keys(
            data,
            allowed={
                "lesson_id",
                "document_id",
                "document_title",
                "selected_pages",
                "source_excerpts",
                "language",
                "audience_level",
                "requested_duration_seconds",
                "teaching_style",
                "style_guidance",
                "lesson_title",
                "learning_objectives",
                "min_scene_duration_seconds",
                "max_scene_duration_seconds",
                "max_scenes",
                "schema_version",
            },
            required={
                "lesson_id",
                "document_id",
                "document_title",
                "selected_pages",
                "source_excerpts",
                "language",
                "audience_level",
                "requested_duration_seconds",
                "teaching_style",
            },
            field="planner_request",
        )
        pages = ensure_sequence(mapping["selected_pages"], "planner_request.selected_pages")
        return cls(
            lesson_id=require_id(mapping["lesson_id"], "planner_request.lesson_id"),
            document_id=require_id(
                mapping["document_id"], "planner_request.document_id"
            ),
            document_title=require_text(
                mapping["document_title"], "planner_request.document_title", max_length=500
            ),
            selected_pages=tuple(PageRange.from_dict(item) for item in pages),
            source_excerpts=source_excerpts_from_sequence(
                mapping["source_excerpts"], "planner_request.source_excerpts"
            ),
            language=require_text(
                mapping["language"], "planner_request.language", max_length=64
            ),
            audience_level=require_enum(
                mapping["audience_level"],
                AudienceLevel,
                "planner_request.audience_level",
            ),
            requested_duration_seconds=require_number(
                mapping["requested_duration_seconds"],
                "planner_request.requested_duration_seconds",
                min_value=MIN_REQUESTED_DURATION_SECONDS,
                max_value=MAX_REQUESTED_DURATION_SECONDS,
            ),
            teaching_style=require_text(
                mapping["teaching_style"],
                "planner_request.teaching_style",
                max_length=120,
            ),
            style_guidance=require_text(
                mapping.get("style_guidance", ""),
                "planner_request.style_guidance",
                max_length=4_000,
                allow_empty=True,
            ),
            lesson_title=(
                require_text(
                    mapping["lesson_title"],
                    "planner_request.lesson_title",
                    max_length=500,
                )
                if mapping.get("lesson_title") is not None
                else None
            ),
            learning_objectives=require_text_tuple(
                mapping.get("learning_objectives", []),
                "planner_request.learning_objectives",
                max_items=MAX_PLANNER_OBJECTIVES,
                max_length=1_000,
            ),
            min_scene_duration_seconds=require_number(
                mapping.get("min_scene_duration_seconds", 4.0),
                "planner_request.min_scene_duration_seconds",
                min_value=1.0,
                max_value=600.0,
            ),
            max_scene_duration_seconds=require_number(
                mapping.get("max_scene_duration_seconds", 120.0),
                "planner_request.max_scene_duration_seconds",
                min_value=1.0,
                max_value=3_600.0,
            ),
            max_scenes=require_int(
                mapping.get("max_scenes", MAX_PLANNER_SCENES),
                "planner_request.max_scenes",
                min_value=1,
                max_value=MAX_PLANNER_SCENES,
            ),
            schema_version=require_text(
                mapping.get("schema_version", PLANNER_SCHEMA_VERSION),
                "planner_request.schema_version",
                max_length=32,
            ),
        )


@dataclass(frozen=True, slots=True)
class LessonPlanningResult(ContractModel):
    """A validated lesson plan plus generation and provenance metadata."""

    lesson_plan: LessonPlan
    request: LessonPlannerRequest
    prompt_version: str
    provider: str | None = None
    model: str | None = None
    warnings: tuple[str, ...] = ()
    schema_version: str = PLANNER_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != PLANNER_SCHEMA_VERSION:
            raise ContractError(
                f"lesson_planning_result.schema_version must be {PLANNER_SCHEMA_VERSION!r}"
            )
        if not isinstance(self.lesson_plan, LessonPlan):
            raise ContractError(
                "lesson_planning_result.lesson_plan must be a LessonPlan"
            )
        if not isinstance(self.request, LessonPlannerRequest):
            raise ContractError(
                "lesson_planning_result.request must be a LessonPlannerRequest"
            )
        require_text(
            self.prompt_version,
            "lesson_planning_result.prompt_version",
            max_length=32,
        )
        if self.provider is not None:
            require_text(
                self.provider, "lesson_planning_result.provider", max_length=200
            )
        if self.model is not None:
            require_text(self.model, "lesson_planning_result.model", max_length=200)
        warnings = require_text_tuple(
            self.warnings,
            "lesson_planning_result.warnings",
            max_items=100,
            max_length=2_000,
        )
        object.__setattr__(self, "warnings", warnings)

    @property
    def source_ids_used(self) -> tuple[str, ...]:
        return tuple(
            source_id
            for scene in self.lesson_plan.scenes
            for source_id in scene.source_ids
        )

    @property
    def source_pages_used(self) -> tuple[int, ...]:
        return tuple(
            sorted(
                {
                    excerpt.page_number
                    for scene in self.lesson_plan.scenes
                    for excerpt in scene.source_excerpts
                }
            )
        )

    @property
    def source_ids_unused(self) -> tuple[str, ...]:
        used = set(self.source_ids_used)
        return tuple(
            excerpt.source_id
            for excerpt in self.request.source_excerpts
            if excerpt.source_id not in used
        )


__all__ = [
    "LessonPlannerRequest",
    "LessonPlanningResult",
    "MAX_PLANNER_OBJECTIVES",
    "MAX_PLANNER_SCENES",
    "MAX_PLANNER_TOPICS",
    "MAX_REQUESTED_DURATION_SECONDS",
    "MIN_REQUESTED_DURATION_SECONDS",
    "PLANNER_SCHEMA_VERSION",
]
