"""Canonical, provider-neutral scene contract.

This module is the single definition of a scene. It is used by generation,
validation, assembly, persistence, and (in future) the API layer. Other layers
must import these models rather than redefining scene fields.

Design rules:
- Requested durations and measured durations are separate fields.
- Artifact references are storage keys, never absolute paths.
- A scene cannot be validated or assembled without generated media.
- Validation failures are structured and machine-readable.
"""

from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from typing import Any, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
    field_validator,
    model_validator,
)

from ai_video_generator.core.constants import (
    BLOCKING_SEVERITIES,
    LEGAL_SCENE_TRANSITIONS,
    SCENE_SCHEMA_VERSION,
    VALIDATION_POLICY_VERSION,
    CheckStatus,
    MediaKind,
    SceneStatus,
    Severity,
    TextRenderMode,
)
from ai_video_generator.core.exceptions import SceneContractError, SceneStateError
from ai_video_generator.utils.paths import normalize_artifact_key

_HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_SECRET_MARKERS = (
    "api_key",
    "apikey",
    "authorization",
    "bearer",
    "credential",
    "password",
    "secret",
    "token",
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _sanitize_mapping(value: dict[str, Any]) -> dict[str, Any]:
    sanitized: dict[str, Any] = {}
    for key, item in value.items():
        if any(marker in key.lower() for marker in _SECRET_MARKERS):
            sanitized[key] = "<redacted>"
        elif isinstance(item, dict):
            sanitized[key] = _sanitize_mapping(item)
        else:
            sanitized[key] = item
    return sanitized


class SourceReference(BaseModel):
    """Reference to authoritative source material for a scene."""

    model_config = ConfigDict(extra="forbid")

    document_id: str | None = None
    page_numbers: list[int] = Field(default_factory=list)
    reference: str | None = None
    excerpt: str | None = None

    @field_validator("page_numbers")
    @classmethod
    def _valid_pages(cls, value: list[int]) -> list[int]:
        if any(page < 1 for page in value):
            raise ValueError("page_numbers must contain positive page numbers")
        if len(set(value)) != len(value):
            raise ValueError("page_numbers must not contain duplicates")
        return value


class TextElement(BaseModel):
    """A piece of text intentionally shown on the whiteboard."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1)
    kind: Literal["title", "body", "code", "equation", "label", "caption"] = "body"
    emphasis: bool = False
    language: Literal["auto", "en", "ar-EG", "math", "code", "mixed"] = "auto"
    direction: Literal["auto", "ltr", "rtl"] = "auto"
    alignment: Literal["auto", "left", "right", "center"] = "auto"
    semantic_role: str | None = Field(default=None, max_length=64)
    explanation: str | None = Field(default=None, max_length=600)

    @field_validator("text")
    @classmethod
    def _strip_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Text element must not be blank")
        return value


class DrawingPoint(BaseModel):
    """A normalized point on the whiteboard canvas."""

    model_config = ConfigDict(extra="forbid")

    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)


class DrawingRegion(BaseModel):
    """Normalized board region carried into the runtime renderer."""

    model_config = ConfigDict(extra="forbid")

    region_id: str = Field(min_length=1)
    kind: Literal[
        "title",
        "content",
        "example",
        "diagram",
        "code",
        "equation",
        "summary",
        "caption",
    ]
    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    width: float = Field(gt=0.0, le=1.0)
    height: float = Field(gt=0.0, le=1.0)
    label: str | None = None

    @model_validator(mode="after")
    def _inside_canvas(self) -> Self:
        if self.x + self.width > 1.000001:
            raise ValueError("drawing region x + width must not exceed 1.0")
        if self.y + self.height > 1.000001:
            raise ValueError("drawing region y + height must not exceed 1.0")
        return self


class DrawingActionSpec(BaseModel):
    """One runtime drawing action with normalized geometry and timing.

    The planning contract owns the primitive list. This runtime copy adds
    normalized reveal fractions derived from the planning timeline so the
    renderer can animate actions without inventing absolute audio timestamps.
    """

    model_config = ConfigDict(extra="forbid")

    action_id: str = Field(min_length=1)
    action_type: Literal[
        "write_text",
        "write_equation",
        "draw_line",
        "draw_arrow",
        "draw_rectangle",
        "draw_circle",
        "draw_path",
        "erase",
    ]
    order: int = Field(ge=1)
    points: list[DrawingPoint] = Field(default_factory=list)
    text: str | None = None
    label: str | None = None
    label_position: Literal["above", "below", "left", "right", "inside"] | None = None
    label_required: bool = False
    color: str | None = Field(default=None, max_length=32)
    fill: str | None = Field(default=None, max_length=32)
    stroke_width: float | None = Field(default=None, ge=0.5, le=20.0)
    duration_seconds: float | None = Field(default=None, ge=0.1, le=600.0)
    segment_id: str | None = None
    region_id: str | None = None
    region: DrawingRegion | None = None
    start_fraction: float = Field(default=0.0, ge=0.0, le=1.0)
    end_fraction: float = Field(default=1.0, ge=0.0, le=1.0)
    # Legacy actions use end_fraction as the reveal end and remain visible for
    # readback.  New sentence-scoped text (headlines, handoffs, detail chips)
    # opts in to display expiry explicitly.
    expires: bool = False
    handwriting_mode: Literal["handwrite", "code", "equation"] | None = None
    emphasis: bool = False
    language: Literal["auto", "en", "ar-EG", "math", "code", "mixed"] = "auto"
    direction: Literal["auto", "ltr", "rtl"] = "auto"
    alignment: Literal["auto", "left", "right", "center"] = "auto"
    semantic_role: str | None = Field(default=None, max_length=64)
    explanation: str | None = Field(default=None, max_length=600)
    # Professional motion primitives. "draw" preserves the historical
    # progressive line/path reveal and remains the default for every legacy
    # action and plan.
    motion: Literal[
        "draw",
        "fade",
        "slide_up",
        "scale_in",
        "grow_up",
        "grow_right",
        "none",
    ] = "draw"
    easing: Literal["linear", "ease_out", "ease_in_out"] = "linear"

    @model_validator(mode="after")
    def _valid_shape(self) -> Self:
        if self.end_fraction < self.start_fraction:
            raise ValueError("drawing action end_fraction must be >= start_fraction")
        write = self.action_type in {"write_text", "write_equation"}
        if write:
            if not self.text or not self.text.strip():
                raise ValueError("write drawing actions require non-blank text")
            if self.points:
                raise ValueError("write drawing actions must not have points")
        else:
            if not self.points:
                raise ValueError("geometry drawing actions require points")
            if self.action_type in {
                "draw_line",
                "draw_arrow",
                "draw_rectangle",
                "draw_circle",
            } and len(self.points) != 2:
                raise ValueError(
                    f"{self.action_type} requires exactly two points"
                )
            if self.action_type in {"draw_path", "erase"} and len(self.points) < 2:
                raise ValueError(f"{self.action_type} requires at least two points")
        return self


class HighlightSpec(BaseModel):
    """One runtime emphasis cue targeting a drawing action."""

    model_config = ConfigDict(extra="forbid")

    highlight_id: str = Field(min_length=1)
    target_action_id: str = Field(min_length=1)
    style: Literal["marker", "underline", "circle", "box"]
    color: str | None = Field(default=None, max_length=32)
    start_fraction: float = Field(default=0.0, ge=0.0, le=1.0)
    end_fraction: float = Field(default=1.0, ge=0.0, le=1.0)
    # Legacy actions use end_fraction as the reveal end and remain visible for
    # readback.  New sentence-scoped text (headlines, handoffs, detail chips)
    # opts in to display expiry explicitly.
    expires: bool = False

    @model_validator(mode="after")
    def _valid_window(self) -> Self:
        if self.end_fraction < self.start_fraction:
            raise ValueError("highlight end_fraction must be >= start_fraction")
        return self


class FigureBox(BaseModel):
    """Normalized rectangle inside a source figure or the video frame."""

    model_config = ConfigDict(extra="forbid")

    x: float = Field(ge=0.0, le=1.0)
    y: float = Field(ge=0.0, le=1.0)
    width: float = Field(gt=0.0, le=1.0)
    height: float = Field(gt=0.0, le=1.0)

    @model_validator(mode="after")
    def _inside_unit_square(self) -> Self:
        if self.x + self.width > 1.000001:
            raise ValueError("figure box x + width must not exceed 1.0")
        if self.y + self.height > 1.000001:
            raise ValueError("figure box y + height must not exceed 1.0")
        return self


class SourceFigureSpec(BaseModel):
    """A grounded original/extracted PDF figure permitted to appear on screen.

    This contract deliberately distinguishes the extracted source image from an
    AI interpretation or a generated whiteboard diagram. The ``artifact_key`` is
    resolved relative to the workflow's ``figures`` root by the renderer, never
    treated as an absolute path.
    """

    model_config = ConfigDict(extra="forbid")

    figure_id: str = Field(min_length=1, max_length=64)
    page_number: int = Field(ge=1)
    source_pdf_sha256: str
    figure_sha256: str
    artifact_key: str
    mime_type: str = Field(pattern=r"^image/(png|jpeg|gif)$")
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)
    caption: str | None = Field(default=None, max_length=1_000)
    bounding_box: FigureBox | None = None
    extraction_method: str = Field(default="pdf_embedded_image", min_length=1, max_length=80)
    source_origin: Literal["pdf_embedded_figure", "pdf_page_crop"] = "pdf_embedded_figure"
    visual_origin: Literal["original_source_figure", "extracted_image"] = "extracted_image"
    ai_interpretation: bool = False
    generated_whiteboard_diagram: Literal[False] = False
    association_confidence: Literal["confirmed", "probable", "unmapped"]
    association_source: str | None = Field(default=None, max_length=500)
    source_excerpt: str | None = Field(default=None, max_length=2_000)
    usage: Literal["source_only", "source_with_explanation"]
    layout: Literal["full_width", "source_with_caption", "side_by_side", "highlight"]
    highlight_box: FigureBox | None = None
    reviewed: bool = False
    decision_reason: str = Field(default="", max_length=600)

    @field_validator("figure_id")
    @classmethod
    def _valid_figure_id(cls, value: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", value):
            raise ValueError("figure_id must be a safe 1-64 character identifier")
        return value

    @field_validator("artifact_key")
    @classmethod
    def _valid_artifact_key(cls, value: str) -> str:
        return normalize_artifact_key(value)

    @field_validator("source_pdf_sha256", "figure_sha256")
    @classmethod
    def _valid_figure_hash(cls, value: str) -> str:
        value = value.lower()
        if not _SHA256_RE.fullmatch(value):
            raise ValueError("figure hashes must be SHA-256 hexadecimal digests")
        return value

    @field_validator("caption", "association_source", "source_excerpt")
    @classmethod
    def _clean_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @model_validator(mode="after")
    def _reviewed_when_uncertain(self) -> Self:
        if self.association_confidence in {"probable", "unmapped"} and not self.reviewed:
            raise ValueError(
                "probable or unmapped source figures require explicit review"
            )
        if self.layout == "highlight" and self.highlight_box is None:
            raise ValueError("highlight layout requires a reliable highlight_box")
        if self.highlight_box is not None and self.bounding_box is None:
            # A highlight is a region of the extracted image itself, so no source
            # page bounding box is required; this branch documents that choice.
            pass
        return self


class StoryEvent(BaseModel):
    """One narration-linked visual beat for storytelling and coverage QA."""

    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(min_length=1, max_length=96)
    segment_id: str = Field(min_length=1, max_length=128)
    start_fraction: float = Field(ge=0.0, le=1.0)
    end_fraction: float = Field(ge=0.0, le=1.0)
    start_seconds: float = Field(ge=0.0)
    end_seconds: float = Field(ge=0.0)
    objective: str = Field(min_length=1, max_length=600)
    visual_type: Literal[
        "concept",
        "illustration",
        "workflow",
        "comparison",
        "chart",
        "code",
        "emphasis",
        "summary",
    ]
    key_terms: list[str] = Field(default_factory=list, max_length=20)
    narration_excerpt: str = Field(default="", max_length=800)
    action_ids: list[str] = Field(default_factory=list, max_length=80)
    # Structured teaching semantics for professional planning and QA. These
    # fields are optional so every existing SceneSet and renderer remains
    # backward compatible.
    concept: str | None = Field(default=None, max_length=160)
    concept_id: str | None = Field(default=None, max_length=96)
    composition_family: str | None = Field(default=None, max_length=64)
    unsupported_concept: bool = False
    relationships: list[str] = Field(default_factory=list, max_length=12)
    expected_understanding: str | None = Field(default=None, max_length=600)
    visual_intent: str | None = Field(default=None, max_length=600)
    semantic_source: Literal[
        "narration",
        "narration+design",
        "lesson_structure",
        "illustration",
    ] = "narration"

    @model_validator(mode="after")
    def _ordering(self) -> Self:
        if self.end_fraction < self.start_fraction:
            raise ValueError("story event end_fraction must be >= start_fraction")
        if self.end_seconds < self.start_seconds:
            raise ValueError("story event end_seconds must be >= start_seconds")
        return self


class VisualSpec(BaseModel):
    """Whiteboard style and deterministic visual instructions."""

    model_config = ConfigDict(extra="forbid")

    whiteboard_style: str = Field(default="clean_whiteboard", min_length=1)
    background_color: str = "#F8FAFC"
    accent_color: str = "#2563EB"
    instructions: list[str] = Field(min_length=1)
    text_elements: list[TextElement] = Field(default_factory=list)
    drawing_steps: list[str] = Field(default_factory=list)
    drawing_actions: list[DrawingActionSpec] = Field(default_factory=list)
    story_events: list[StoryEvent] = Field(default_factory=list)
    highlight_cues: list[HighlightSpec] = Field(default_factory=list)
    source_figures: list[SourceFigureSpec] = Field(default_factory=list)
    show_scene_title: bool = True
    allow_presenter: Literal[False] = False

    @model_validator(mode="after")
    def _drawing_references(self) -> Self:
        action_ids = [action.action_id for action in self.drawing_actions]
        if len(action_ids) != len(set(action_ids)):
            raise ValueError("drawing action IDs must be unique")
        for cue in self.highlight_cues:
            if cue.target_action_id not in action_ids:
                raise ValueError(
                    "highlight target_action_id must reference a drawing action"
                )
        known_actions = set(action_ids)
        for event in self.story_events:
            missing = set(event.action_ids) - known_actions
            if missing:
                raise ValueError(
                    f"story event {event.event_id!r} references unknown "
                    f"drawing action(s): {', '.join(sorted(missing))}"
                )
        figure_ids = [figure.figure_id for figure in self.source_figures]
        if len(figure_ids) != len(set(figure_ids)):
            raise ValueError("source figure IDs must be unique within a scene")
        if len(self.source_figures) > 1:
            raise ValueError(
                "a scene may render at most one source figure to protect layout"
            )
        return self

    @field_validator("whiteboard_style", "instructions", "drawing_steps")
    @classmethod
    def _strip_strings(cls, value: Any) -> Any:
        if isinstance(value, str):
            value = value.strip()
            if not value:
                raise ValueError("Visual fields must not be blank")
            return value
        cleaned = [item.strip() for item in value]
        if any(not item for item in cleaned):
            raise ValueError("Visual instructions must not contain blank items")
        return cleaned

    @field_validator("background_color", "accent_color")
    @classmethod
    def _valid_color(cls, value: str) -> str:
        if not _HEX_COLOR_RE.fullmatch(value):
            raise ValueError("Colors must use #RRGGBB format")
        return value.upper()


class MediaAsset(BaseModel):
    """Measured metadata for one stored media artifact."""

    model_config = ConfigDict(extra="forbid")

    artifact_key: str
    kind: MediaKind
    mime_type: str = "application/octet-stream"
    size_bytes: int = Field(ge=0)
    sha256: str
    duration_seconds: float | None = Field(default=None, gt=0)
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)
    fps: float | None = Field(default=None, gt=0)
    video_codec: str | None = None
    audio_codec: str | None = None
    container: str | None = None
    has_audio: bool | None = None
    sample_rate: int | None = Field(default=None, gt=0)
    channels: int | None = Field(default=None, gt=0)
    video_streams: int = Field(default=0, ge=0)
    audio_streams: int = Field(default=0, ge=0)
    created_at: datetime = Field(default_factory=utc_now)

    @field_validator("artifact_key")
    @classmethod
    def _valid_key(cls, value: str) -> str:
        return normalize_artifact_key(value)

    @field_validator("sha256")
    @classmethod
    def _valid_sha(cls, value: str) -> str:
        value = value.lower()
        if not _SHA256_RE.fullmatch(value):
            raise ValueError("sha256 must be a 64-character hexadecimal digest")
        return value

    @field_validator("kind")
    @classmethod
    def _kind_video_audio(cls, value: MediaKind) -> MediaKind:
        return value


class SceneMedia(BaseModel):
    """Artifact references for a generated scene."""

    model_config = ConfigDict(extra="forbid")

    video: MediaAsset | None = None
    audio: MediaAsset | None = None
    manifest: MediaAsset | None = None
    extras: dict[str, MediaAsset] = Field(default_factory=dict)
    audio_embedded: bool = False

    @model_validator(mode="after")
    def _embedded_audio_consistency(self) -> Self:
        if self.audio_embedded and self.video is not None:
            if self.video.has_audio is False:
                raise ValueError(
                    "audio_embedded is true but the video metadata reports no audio"
                )
        return self

    @property
    def has_audio(self) -> bool:
        return bool(self.audio is not None or (self.video and self.video.has_audio))


class GenerationInfo(BaseModel):
    """Provider provenance and requested/selected duration information."""

    model_config = ConfigDict(extra="forbid")

    provider: str = Field(min_length=1)
    model: str | None = None
    request_id: str | None = None
    requested_duration_seconds: float = Field(gt=0)
    selected_duration_seconds: float | None = Field(default=None, gt=0)
    duration_control: bool = False
    duration_note: str | None = None
    text_render_mode: TextRenderMode = TextRenderMode.UNKNOWN
    renderer: str | None = None
    narration_sha256: str | None = None
    input_fingerprint: str | None = None
    generated_at: datetime = Field(default_factory=utc_now)
    provider_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("narration_sha256")
    @classmethod
    def _valid_narration_hash(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.lower()
        if not _SHA256_RE.fullmatch(value):
            raise ValueError("narration_sha256 must be a hexadecimal SHA-256 digest")
        return value

    @field_validator("provider_metadata")
    @classmethod
    def _no_secrets(cls, value: dict[str, Any]) -> dict[str, Any]:
        return _sanitize_mapping(value)


class SyncMetadata(BaseModel):
    """Measurable audio/video alignment information.

    This does not assert semantic synchronization between narration and visual
    events; that requires human or model review and is tracked separately.
    """

    model_config = ConfigDict(extra="forbid")

    audio_video_duration_delta_seconds: float | None = Field(default=None, ge=0)
    audio_start_offset_seconds: float | None = None
    tolerance_seconds: float = Field(default=0.35, ge=0)
    within_tolerance: bool | None = None
    semantic_alignment_checked: bool = False
    notes: list[str] = Field(default_factory=list)
    measured_at: datetime = Field(default_factory=utc_now)


class RetryInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attempts: int = Field(default=0, ge=0)
    max_attempts: int = Field(default=1, ge=1)
    last_error_code: str | None = None
    last_error: str | None = None
    retryable: bool = False
    next_retry_seconds: float | None = Field(default=None, ge=0)


class FailureDetail(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    stage: str
    retryable: bool = False
    check_id: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    occurred_at: datetime = Field(default_factory=utc_now)

    @field_validator("details")
    @classmethod
    def _no_secrets(cls, value: dict[str, Any]) -> dict[str, Any]:
        return _sanitize_mapping(value)


class ValidationCheck(BaseModel):
    """One measurable or explicitly unavailable validation check."""

    model_config = ConfigDict(extra="forbid")

    check_id: str
    category: str
    status: CheckStatus
    severity: Severity = Severity.ERROR
    message: str
    expected: Any | None = None
    observed: Any | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    blocking: bool = True
    retryable: bool = False
    duration_ms: float | None = Field(default=None, ge=0)

    @property
    def blocks_assembly(self) -> bool:
        return (
            self.status == CheckStatus.FAIL
            and self.blocking
            and self.severity in BLOCKING_SEVERITIES
        )


class ValidationReport(BaseModel):
    """Structured validation result for one scene or the scene set."""

    model_config = ConfigDict(extra="forbid")

    scene_id: str
    policy_version: str = VALIDATION_POLICY_VERSION
    checks: list[ValidationCheck] = Field(default_factory=list)
    block_on_warnings: bool = False
    checked_at: datetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def _unique_checks(self) -> Self:
        ids = [check.check_id for check in self.checks]
        if len(ids) != len(set(ids)):
            raise ValueError("Validation check_id values must be unique")
        return self

    @property
    def failures(self) -> list[ValidationCheck]:
        return [c for c in self.checks if c.status == CheckStatus.FAIL]

    @property
    def warnings(self) -> list[ValidationCheck]:
        return [c for c in self.checks if c.status == CheckStatus.WARNING]

    @property
    def unavailable(self) -> list[ValidationCheck]:
        return [c for c in self.checks if c.status == CheckStatus.UNAVAILABLE]

    @property
    def blocking_failures(self) -> list[ValidationCheck]:
        blocking = [c for c in self.failures if c.blocks_assembly]
        if self.block_on_warnings:
            blocking.extend(c for c in self.warnings if c.blocking)
        return blocking

    @property
    def is_blocked(self) -> bool:
        return bool(self.blocking_failures)

    @property
    def passed(self) -> bool:
        return not self.is_blocked

    @property
    def retry_recommended(self) -> bool:
        return any(check.retryable for check in self.blocking_failures)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def blocking_failure_count(self) -> int:
        return len(self.blocking_failures)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def warning_count(self) -> int:
        return len(self.warnings)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def unavailable_count(self) -> int:
        return len(self.unavailable)

    def human_summary(self) -> str:
        lines = [
            f"Scene {self.scene_id}: "
            f"{'BLOCKED' if self.is_blocked else 'PASSED'} "
            f"({self.blocking_failure_count} blocking, {self.warning_count} warnings, "
            f"{self.unavailable_count} unavailable)"
        ]
        for check in self.checks:
            if check.status in {CheckStatus.FAIL, CheckStatus.WARNING, CheckStatus.UNAVAILABLE}:
                lines.append(
                    f"- [{check.status.value}/{check.severity.value}] "
                    f"{check.check_id}: {check.message}"
                )
        return "\n".join(lines)


class NarrationPauseHintSpec(BaseModel):
    """A text-anchored pause request preserved for provider adaptation."""

    model_config = ConfigDict(extra="forbid")

    after_text: str = Field(min_length=1, max_length=300)
    duration_ms: int = Field(ge=60, le=2_000)
    kind: Literal["sentence", "clause", "emphasis", "transition"] = "clause"


class NarrationPronunciationHintSpec(BaseModel):
    """Provider-independent pronunciation metadata for one term."""

    model_config = ConfigDict(extra="forbid")

    term: str = Field(min_length=1, max_length=300)
    spoken: str | None = Field(default=None, max_length=300)
    ipa: str | None = Field(default=None, max_length=300)
    language: str = Field(default="en", min_length=1, max_length=32)


class NarrationSegmentSpec(BaseModel):
    """One spoken segment with canonical, visible, and provider input forms.

    ``text`` remains the canonical educational wording. ``speech_text`` is the
    exact text sent to TTS after deterministic Arabic terminology planning.
    ``visual_text`` stays available for whiteboard/display review. Metadata is
    preserved even when the selected provider cannot express it.
    """

    model_config = ConfigDict(extra="forbid")

    segment_id: str = Field(min_length=1, max_length=128)
    text: str = Field(min_length=1, max_length=4_000)
    speech_text: str = Field(min_length=1, max_length=4_000)
    visual_text: str = Field(min_length=1, max_length=4_000)
    delivery_intent: Literal[
        "explain",
        "emphasize",
        "question",
        "reassure",
        "example",
        "contrast",
        "conclude",
    ] = "explain"
    pause_hints: list[NarrationPauseHintSpec] = Field(default_factory=list, max_length=12)
    emphasis_hints: list[str] = Field(default_factory=list, max_length=12)
    pronunciation_hints: list[NarrationPronunciationHintSpec] = Field(
        default_factory=list, max_length=20
    )
    key_point_ids: list[str] = Field(default_factory=list, max_length=20)
    estimated_duration_seconds: float | None = Field(default=None, gt=0, le=600)
    terminology_source: Literal[
        "explicit", "terminology_map", "verbatim", "preserve_english_terms"
    ] = "verbatim"


class SceneSpec(BaseModel):
    """One coherent educational scene moving through the pipeline."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1.0"] = SCENE_SCHEMA_VERSION
    scene_id: str
    scene_index: int = Field(ge=0)
    title: str = Field(min_length=1)
    learning_objective: str = Field(min_length=1)
    section_title: str | None = None
    source_references: list[SourceReference] = Field(default_factory=list)
    narration: str = Field(min_length=1)
    speech_narration: str | None = None
    narration_segments: list[NarrationSegmentSpec] = Field(default_factory=list)
    language: str = "en"
    narration_reference: str | None = None
    visual: VisualSpec
    target_duration_seconds: float = Field(gt=0, le=600)
    status: SceneStatus = SceneStatus.PENDING
    media: SceneMedia = Field(default_factory=SceneMedia)
    generation: GenerationInfo | None = None
    sync: SyncMetadata | None = None
    retry: RetryInfo = Field(default_factory=RetryInfo)
    validation: ValidationReport | None = None
    failure: FailureDetail | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("scene_id")
    @classmethod
    def _valid_scene_id(cls, value: str) -> str:
        if not re.fullmatch(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$", value):
            raise ValueError(
                "scene_id must be 1-64 characters using letters, digits, dot, "
                "underscore, or hyphen, starting with a letter or digit"
            )
        return value

    @field_validator("language")
    @classmethod
    def _valid_language(cls, value: str) -> str:
        from ..core.languages import normalize_language

        return normalize_language(value)

    @field_validator(
        "title",
        "learning_objective",
        "narration",
        "speech_narration",
        "section_title",
    )
    @classmethod
    def _strip_required_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("Scene text fields must not be blank")
        return value

    @model_validator(mode="after")
    def _state_invariants(self) -> Self:
        media_statuses = {
            SceneStatus.GENERATED,
            SceneStatus.VALIDATING,
            SceneStatus.VALIDATED,
            SceneStatus.REJECTED,
        }
        if self.status in media_statuses and self.media.video is None:
            raise ValueError(f"A {self.status.value} scene must reference generated video")
        if self.status in media_statuses and self.generation is None:
            raise ValueError(f"A {self.status.value} scene must have generation metadata")
        if self.status == SceneStatus.VALIDATED:
            if self.validation is None:
                raise ValueError("A validated scene must include a validation report")
            if self.validation.is_blocked:
                raise ValueError("A validated scene cannot have blocking validation failures")
        if self.status == SceneStatus.REJECTED and self.validation is None:
            raise ValueError("A rejected scene must include a validation report")
        if self.status == SceneStatus.FAILED and self.failure is None:
            raise ValueError("A failed scene must include failure details")
        if self.status == SceneStatus.GENERATING and self.validation is not None:
            raise ValueError("A generating scene must not retain a prior validation report")
        if self.visual.allow_presenter:
            raise ValueError("Presenter video is not permitted by the product contract")
        if self.narration_segments:
            ids = [segment.segment_id for segment in self.narration_segments]
            if len(ids) != len(set(ids)):
                raise ValueError("narration_segments segment_id values must be unique")
            if not self.speech_narration:
                raise ValueError(
                    "a scene with narration_segments must include speech_narration"
                )
        return self

    @property
    def spoken_narration(self) -> str:
        """Return provider input, falling back to canonical narration for legacy jobs."""
        return self.speech_narration or self.narration

    @property
    def speech_narration_sha256(self) -> str:
        return hashlib.sha256(self.spoken_narration.encode("utf-8")).hexdigest()

    @property
    def expected_visible_texts(self) -> list[str]:
        texts = (
            [element.text for element in self.visual.text_elements]
            if not any(
                figure.layout != "side_by_side"
                for figure in self.visual.source_figures
            )
            else []
        )
        if self.visual.show_scene_title:
            texts.insert(0, self.title)
        texts.extend(
            figure.caption
            for figure in self.visual.source_figures
            if figure.caption
        )
        return texts

    @property
    def narration_sha256(self) -> str:
        return hashlib.sha256(self.narration.encode("utf-8")).hexdigest()

    def transition_to(self, new_status: SceneStatus) -> None:
        if new_status == self.status:
            return
        allowed = LEGAL_SCENE_TRANSITIONS.get(self.status, frozenset())
        if new_status not in allowed:
            raise SceneStateError(
                f"Illegal scene transition {self.status.value!r} -> "
                f"{new_status.value!r} for {self.scene_id}",
                details={
                    "scene_id": self.scene_id,
                    "from": self.status.value,
                    "to": new_status.value,
                    "allowed": sorted(item.value for item in allowed),
                },
            )
        self.status = new_status
        self.updated_at = utc_now()

    def assembly_blockers(self) -> list[str]:
        blockers: list[str] = []
        if self.status != SceneStatus.VALIDATED:
            blockers.append(
                f"scene {self.scene_id!r} status is {self.status.value!r}, "
                "expected 'validated'"
            )
        if self.validation is None:
            blockers.append(f"scene {self.scene_id!r} has no validation report")
        elif self.validation.is_blocked:
            blockers.append(
                f"scene {self.scene_id!r} has "
                f"{self.validation.blocking_failure_count} blocking validation failure(s)"
            )
        if self.media.video is None:
            blockers.append(f"scene {self.scene_id!r} has no generated video")
        if self.generation is None:
            blockers.append(f"scene {self.scene_id!r} has no generation metadata")
        return blockers


class SceneSet(BaseModel):
    """Ordered collection of all scenes required for one video job."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal["1.0"] = SCENE_SCHEMA_VERSION
    owner_id: str | None = None
    project_id: str | None = None
    course_title: str | None = None
    expected_style: str | None = None
    scenes: list[SceneSpec] = Field(min_length=1)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)

    @field_validator("course_title", "expected_style")
    @classmethod
    def _strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("owner_id")
    @classmethod
    def _valid_owner(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", value):
            raise ValueError("owner_id must be a safe 1-64 character identifier")
        return value

    @model_validator(mode="after")
    def _unique_and_ordered(self) -> Self:
        ids = [scene.scene_id for scene in self.scenes]
        if len(ids) != len(set(ids)):
            raise ValueError("Scene IDs must be unique within a scene set")
        indices = sorted(scene.scene_index for scene in self.scenes)
        if len(indices) != len(set(indices)):
            raise ValueError("Scene indices must be unique within a scene set")
        if indices != list(range(len(self.scenes))):
            raise ValueError(
                "Scene indices must be contiguous and start at 0; "
                f"received {indices}"
            )
        return self

    @property
    def ordered_scenes(self) -> list[SceneSpec]:
        return sorted(self.scenes, key=lambda scene: scene.scene_index)

    def require_assembly_ready(self) -> None:
        issues: list[str] = []
        for scene in self.ordered_scenes:
            issues.extend(scene.assembly_blockers())
        if issues:
            raise SceneContractError(
                "Scene set is not ready for assembly: " + "; ".join(issues),
                details={"issues": issues},
            )

    def replace_scene(self, updated: SceneSpec) -> None:
        for index, scene in enumerate(self.scenes):
            if scene.scene_id == updated.scene_id:
                self.scenes[index] = updated
                self.updated_at = utc_now()
                return
        raise SceneContractError(
            f"Scene {updated.scene_id!r} does not belong to this scene set",
            details={"scene_id": updated.scene_id},
        )
