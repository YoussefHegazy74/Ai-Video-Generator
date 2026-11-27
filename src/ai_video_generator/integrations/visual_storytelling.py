"""Narration-linked visual storytelling planner.

The planner turns each scene's spoken segments into timed visual events. It is
deterministic, language-aware, and produces runtime drawing actions for the
existing Pillow/FFmpeg renderer. No LLM or network call is required.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Iterable, Sequence

from ai_video_generator.video.generation_contract import (
    DrawingActionSpec,
    DrawingPoint,
    DrawingRegion,
    StoryEvent,
    VisualSpec,
)
from ai_video_generator.video.concept_registry import (
    FALLBACK,
    classify_concept,
)

STORYBOARD_VERSION = "visual_story_v2"
BACKGROUND = "#F8FAFC"
PANEL_BORDER = "#CBD5E1"
BLUE = "#2563EB"
LIGHT_BLUE = "#EFF6FF"
GREEN = "#16A34A"
LIGHT_GREEN = "#ECFDF5"
AMBER = "#D97706"
LIGHT_AMBER = "#FFFBEB"
RED = "#DC2626"
LIGHT_RED = "#FEF2F2"
SLATE = "#334155"
DARK = "#0F172A"

_VISUAL = DrawingRegion(
    region_id="story-visual", kind="diagram", x=0.50, y=0.18, width=0.45, height=0.66
)
_VISUAL_BG = DrawingRegion(
    region_id="story-visual-bg", kind="content", x=0.50, y=0.18, width=0.45, height=0.66
)
_TEXT = DrawingRegion(
    region_id="story-text", kind="content", x=0.04, y=0.18, width=0.42, height=0.66
)
_PREM_HEAD = DrawingRegion(
    region_id="premium-head", kind="caption", x=0.045, y=0.235, width=0.405, height=0.070
)
_PREM_BODY = DrawingRegion(
    region_id="premium-body", kind="content", x=0.045, y=0.315, width=0.405, height=0.460
)
_PREM_FOOT = DrawingRegion(
    region_id="premium-foot", kind="caption", x=0.045, y=0.792, width=0.405, height=0.075
)
_PREM_DETAIL = DrawingRegion(
    region_id="premium-detail", kind="content", x=0.045, y=0.580, width=0.405, height=0.195
)
_METRIC_VALUE = DrawingRegion(
    region_id="metric-value", kind="content", x=0.530, y=0.325, width=0.180, height=0.135
)
_PREM_PANEL = "#FFFFFF"
_PREM_PANEL_BORDER = "#DCE3EE"
_PREM_BG = "#FBFAF6"
_PREM_ACCENT = "#1D4ED8"
_CODE = DrawingRegion(
    region_id="story-code", kind="code", x=0.52, y=0.22, width=0.42, height=0.50
)
_CODE_BG = DrawingRegion(
    region_id="story-code-bg", kind="content", x=0.51, y=0.21, width=0.44, height=0.54
)

_X0, _X1 = 0.52, 0.94
_Y0, _Y1 = 0.20, 0.82

_ML_TERMS = (
    "machine learning",
    "artificial intelligence",
    "neural",
    "dataset",
    "features",
    "labels",
    "training",
    "model",
    "prediction",
    "classification",
    "regression",
    "clustering",
    "overfitting",
    "underfitting",
    "gradient",
    "loss",
    "تعلّم الآلة",
    "تعلم الآلة",
    "الذكاء الاصطناعي",
    "البيانات",
    "الميزات",
    "النموذج",
    "التدريب",
    "التنبؤ",
    "التصنيف",
    "الانحدار",
    "التجميع",
    "الخسارة",
    "التقييم",
)

_KEYWORDS = {
    "spam": ("spam", "email", "fraud", "filter", "سبام", "بريد", "احتيال", "فلتر"),
    "house": ("house", "price", "rent", "property", "بيت", "سعر", "عقار", "إيجار"),
    "dataset": ("dataset", "data", "feature", "label", "sample", "table", "بيانات", "ميزة", "ميزات", "تسمية", "عينة", "جدول"),
    "comparison": ("versus", " vs ", "compare", "comparison", "difference", "traditional", "supervised", "unsupervised", "regression", "classification", "underfitting", "overfitting", "مقارنة", "الفرق", "تقليدي", "مراقب", "غير مراقب", "انحدار", "تصنيف", "إفراط", "تقصير"),
    "network": ("neural", "network", "layer", "weight", "bias", "activation", "neuron", "شبكة", "طبقة", "طبقات", "وزن", "أوزان", "انحياز", "تفعيل", "عصبون"),
    "loss": ("loss", "gradient", "learning rate", "epoch", "batch", "backprop", "optimizer", "خسارة", "انحدار", "معدل التعلم", "دفعة", "عصر", "تحسين"),
    "evaluation": ("accuracy", "precision", "recall", "confusion", "validation", "test set", "metric", "f1", "دقة", "استدعاء", "التحقق", "اختبار", "مقياس", "مصفوفة"),
    "clustering": ("cluster", "clustering", "customer", "group", "segment", "تجميع", "عميل", "مجموعة", "تقسيم"),
    "recommend": ("recommend", "product", "user", "توصية", "منتج", "مستخدم"),
    "code": ("python", "scikit", "sklearn", "fit(", "predict(", "kmeans", "code", "كود", "بايثون"),
    "workflow": ("workflow", "pipeline", "preprocess", "deploy", "monitor", "production", "سير العمل", "خط الأنابيب", "معالجة", "نشر", "مراقبة"),
    "curve": ("curve", "plot", "graph", "منحنى", "رسم", "مخطط"),
}


@dataclass(frozen=True, slots=True)
class _EventDraft:
    event_id: str
    segment_id: str
    start_fraction: float
    end_fraction: float
    start_seconds: float
    end_seconds: float
    objective: str
    visual_type: str
    key_terms: tuple[str, ...]
    narration_excerpt: str


class _Builder:
    def __init__(
        self, scene_id: str, *, reveal_fraction: float = 0.20
    ) -> None:
        self.scene_id = re.sub(r"[^A-Za-z0-9_-]+", "-", scene_id)[:30]
        self.actions: list[DrawingActionSpec] = []
        self.events: list[StoryEvent] = []
        self._order = 0
        self._event_index = 0
        self.reveal_fraction = max(0.05, min(0.95, float(reveal_fraction)))
        # The pilot builder uses this to make the first few shapes of a new
        # act visible at the exact act boundary, then resumes progressive
        # reveal for the rest of the composition.
        self.instant_remaining = 0

    def _id(self, event_id: str, suffix: str) -> str:
        return f"st-{self.scene_id}-{event_id}-{suffix}"[:90]

    def add_event(
        self,
        *,
        segment_id: str,
        start: float,
        end: float,
        objective: str,
        visual_type: str,
        key_terms: Sequence[str],
        excerpt: str,
        actions: Sequence[tuple[str, dict[str, Any]]],
        instant: bool = False,
    ) -> list[str]:
        self._event_index += 1
        event_id = f"ev{self._event_index:02d}"
        action_ids: list[str] = []
        span = max(1e-6, end - start)
        for suffix, spec in actions:
            self._order += 1
            kind = spec.pop("kind")
            local0 = float(spec.pop("t0", 0.0))
            local1 = float(spec.pop("t1", 1.0))
            # Finish the drawing early in the beat so the completed diagram can
            # be read while the narrator explains it. The remaining time is a
            # deliberate hold, not an empty reveal.
            instant_now = instant or self.instant_remaining > 0
            if instant_now:
                reveal0 = 0.0
                reveal1 = 0.0
                if not instant and self.instant_remaining > 0:
                    self.instant_remaining -= 1
            else:
                reveal0 = 0.02 + self.reveal_fraction * max(
                    0.0, min(1.0, local0)
                )
                reveal1 = 0.02 + self.reveal_fraction * max(
                    local0, min(1.0, local1)
                )
            a_start = start + span * reveal0
            a_end = start + span * reveal1
            region = spec.pop("region", _VISUAL)
            points = [
                DrawingPoint(x=float(x), y=float(y))
                for x, y in spec.pop("points", [])
            ]
            action = DrawingActionSpec(
                action_id=self._id(event_id, suffix),
                action_type=kind,
                order=self._order,
                points=points,
                text=spec.pop("text", None),
                label=spec.pop("label", None),
                label_position=spec.pop("label_position", None),
                label_required=False,
                color=spec.pop("color", None),
                fill=spec.pop("fill", None),
                stroke_width=spec.pop("stroke_width", None),
                segment_id=segment_id,
                region_id=region.region_id,
                region=region,
                start_fraction=round(a_start, 6),
                end_fraction=round(a_end, 6),
                handwriting_mode=spec.pop("handwriting_mode", None),
                language=spec.pop("language", "auto"),
                direction=spec.pop("direction", "auto"),
                alignment=spec.pop("alignment", "auto"),
                semantic_role=spec.pop("semantic_role", None),
                motion=spec.pop("motion", "draw"),
                easing=spec.pop("easing", "linear"),
                **spec,
            )
            self.actions.append(action)
            action_ids.append(action.action_id)
        return action_ids

    def record_event(
        self,
        *,
        segment_id: str,
        start_fraction: float,
        end_fraction: float,
        start_seconds: float,
        end_seconds: float,
        objective: str,
        visual_type: str,
        key_terms: Sequence[str],
        excerpt: str,
        action_ids: Sequence[str],
        concept: str | None = None,
        concept_id: str | None = None,
        composition_family: str | None = None,
        unsupported_concept: bool = False,
        relationships: Sequence[str] = (),
        expected_understanding: str | None = None,
        visual_intent: str | None = None,
        semantic_source: str = "narration",
    ) -> None:
        self.events.append(
            StoryEvent(
                event_id=f"ev{len(self.events) + 1:02d}",
                segment_id=segment_id,
                start_fraction=round(start_fraction, 6),
                end_fraction=round(end_fraction, 6),
                start_seconds=round(start_seconds, 3),
                end_seconds=round(end_seconds, 3),
                objective=objective[:600],
                visual_type=visual_type,  # type: ignore[arg-type]
                key_terms=list(key_terms)[:20],
                narration_excerpt=excerpt[:800],
                action_ids=list(action_ids),
                concept=concept,
                concept_id=concept_id,
                composition_family=composition_family,
                unsupported_concept=unsupported_concept,
                relationships=list(relationships)[:12],
                expected_understanding=expected_understanding,
                visual_intent=visual_intent,
                semantic_source=semantic_source,
            )
        )


def _contains_term(text: str, term: str) -> bool:
    """Case-insensitive term match that respects word boundaries for Latin text."""
    lowered = text.casefold()
    needle = term.casefold()
    if not needle:
        return False
    if any("\u0600" <= char <= "\u06ff" for char in needle) or not needle.isascii():
        return needle in lowered
    pattern = rf"(?<![A-Za-z0-9]){re.escape(needle)}(?![A-Za-z0-9])"
    return re.search(pattern, lowered) is not None


def _has(text: str, group: str) -> bool:
    return any(_contains_term(text, term) for term in _KEYWORDS[group])


def _terms(text: str, limit: int = 4) -> tuple[str, ...]:
    found: list[str] = []
    for group in _KEYWORDS.values():
        for term in group:
            if _contains_term(text, term) and term.strip() not in found:
                found.append(term.strip())
    return tuple(found[:limit]) or tuple(text.split()[:2])


def _is_ml(text: str) -> bool:
    lowered = text.casefold()
    return any(term in lowered for term in _ML_TERMS)


def _text_action(
    b: _Builder,
    *,
    event_id: str,
    segment_id: str,
    text: str,
    start: float,
    end: float,
    language: str,
    region: DrawingRegion = _TEXT,
    semantic_role: str | None = None,
    t0: float = 0.0,
    t1: float = 0.25,
    instant: bool = False,
    expires: bool = False,
) -> list[str]:
    # Text is added directly because it belongs to a stable reading region,
    # not to the visual panel's replacement layer.
    return b.add_event(
        segment_id=segment_id,
        start=start,
        end=end,
        objective="Key idea",
        visual_type="concept",
        key_terms=(),
        excerpt=text,
        instant=instant,
        actions=[
            (
                f"text-{len(b.actions)}",
                {
                    "kind": "write_text",
                    "text": text,
                    "region": region,
                    "t0": t0,
                    "t1": t1,
                    "language": "ar-EG" if language == "ar-EG" else "en",
                    "direction": "rtl" if language == "ar-EG" else "ltr",
                    "alignment": "right" if language == "ar-EG" else "left",
                    "semantic_role": semantic_role or "key_idea",
                    "expires": expires,
                },
            )
        ],
    )


def _panel_fill(
    b: _Builder,
    *,
    event_id: str,
    segment_id: str,
    start: float,
    end: float,
    fill: str = BACKGROUND,
    instant: bool = False,
    border: str = PANEL_BORDER,
) -> None:
    b.add_event(
        segment_id=segment_id,
        start=start,
        end=end,
        objective="Clear visual panel",
        visual_type="concept",
        key_terms=(),
        excerpt="",
        instant=instant,
        actions=[
            (
                "bg",
                {
                    "kind": "draw_rectangle",
                    "region": _VISUAL_BG,
                    "points": [(0.50, 0.18), (0.96, 0.84)],
                    "fill": fill,
                    "color": border,
                    "stroke_width": 1.0,
                    "t0": 0.0,
                    "t1": 0.04,
                },
            )
        ],
    )


def _cover_panel(
    b: _Builder,
    *,
    segment_id: str,
    start: float,
    end: float,
    t0: float,
    t1: float,
) -> None:
    """Replace the visual panel with a timed opaque background.

    The action id ends in ``-bg`` so the renderer treats it as a beat boundary:
    earlier panel geometry is culled, while left-column narration text remains.
    """
    b.add_event(
        segment_id=segment_id,
        start=start,
        end=end,
        objective="Replace panel for the next beat",
        visual_type="concept",
        key_terms=(),
        excerpt="",
        actions=[
            (
                "bg",
                {
                    "kind": "draw_rectangle",
                    "region": _VISUAL_BG,
                    "points": [(0.50, 0.18), (0.96, 0.84)],
                    "fill": "#FFFFFF",
                    "color": "#FFFFFF",
                    "stroke_width": 0.5,
                    "semantic_role": "beat_cover",
                    "t0": t0,
                    "t1": t1,
                },
            )
        ],
    )


def _rect(
    b: _Builder,
    event_id: str,
    segment_id: str,
    suffix: str,
    box: tuple[float, float, float, float],
    *,
    start: float,
    end: float,
    t0: float,
    t1: float,
    fill: str | None = None,
    color: str = BLUE,
    label: str | None = None,
    position: str = "inside",
    stroke: float = 2.2,
) -> None:
    x0, y0, x1, y1 = box
    b.add_event(
        segment_id=segment_id,
        start=start,
        end=end,
        objective=label or "Diagram element",
        visual_type="concept",
        key_terms=(),
        excerpt="",
        actions=[
            (
                suffix,
                {
                    "kind": "draw_rectangle",
                    "points": [(x0, y0), (x1, y1)],
                    "fill": fill,
                    "color": color,
                    "stroke_width": stroke,
                    "label": label,
                    "label_position": position,
                    "t0": t0,
                    "t1": t1,
                },
            )
        ],
    )


def _line(
    b: _Builder,
    event_id: str,
    segment_id: str,
    suffix: str,
    points: Sequence[tuple[float, float]],
    *,
    start: float,
    end: float,
    t0: float,
    t1: float,
    color: str = SLATE,
    kind: str = "draw_line",
    label: str | None = None,
    stroke: float = 2.0,
) -> None:
    if kind in {"draw_line", "draw_arrow"} and len(points) > 2:
        kind = "draw_path"
    b.add_event(
        segment_id=segment_id,
        start=start,
        end=end,
        objective=label or "Connector",
        visual_type="concept",
        key_terms=(),
        excerpt="",
        actions=[
            (
                suffix,
                {
                    "kind": kind,
                    "points": list(points),
                    "color": color,
                    "stroke_width": stroke,
                    "label": label,
                    "t0": t0,
                    "t1": t1,
                },
            )
        ],
    )


def _circle(
    b: _Builder,
    event_id: str,
    segment_id: str,
    suffix: str,
    center: tuple[float, float],
    radius: float,
    *,
    start: float,
    end: float,
    t0: float,
    t1: float,
    color: str = BLUE,
    fill: str | None = None,
    label: str | None = None,
    stroke: float = 2.2,
) -> None:
    b.add_event(
        segment_id=segment_id,
        start=start,
        end=end,
        objective=label or "Point",
        visual_type="concept",
        key_terms=(),
        excerpt="",
        actions=[
            (
                suffix,
                {
                    "kind": "draw_circle",
                    "points": [center, (center[0] + radius, center[1])],
                    "color": color,
                    "fill": fill,
                    "stroke_width": stroke,
                    "label": label,
                    "t0": t0,
                    "t1": t1,
                },
            )
        ],
    )


def _msg(language: str, english: str, arabic: str) -> str:
    """Pick a visible label without changing canonical narration."""
    return arabic if language.startswith("ar") else english


def _ellipse(
    b: _Builder,
    segment_id: str,
    suffix: str,
    box: tuple[float, float, float, float],
    *,
    start: float,
    end: float,
    t0: float,
    t1: float,
    color: str = SLATE,
    stroke: float = 1.8,
) -> None:
    x0, y0, x1, y1 = box
    b.add_event(
        segment_id=segment_id,
        start=start,
        end=end,
        objective="Ellipse",
        visual_type="concept",
        key_terms=(),
        excerpt="",
        actions=[
            (
                suffix,
                {
                    "kind": "draw_circle",
                    "points": [(x0, y0), (x1, y1)],
                    "color": color,
                    "stroke_width": stroke,
                    "t0": t0,
                    "t1": t1,
                },
            )
        ],
    )


def _check_mark(
    b: _Builder,
    segment_id: str,
    suffix: str,
    center: tuple[float, float],
    size: float,
    *,
    start: float,
    end: float,
    t0: float,
    t1: float,
    color: str = GREEN,
    stroke: float = 3.0,
) -> None:
    x, y = center
    _line(
        b,
        "",
        segment_id,
        suffix,
        [(x - size, y), (x - size * 0.25, y + size * 0.65), (x + size, y - size * 0.55)],
        start=start,
        end=end,
        t0=t0,
        t1=t1,
        color=color,
        kind="draw_path",
        stroke=stroke,
    )


def _cross_mark(
    b: _Builder,
    segment_id: str,
    suffix: str,
    center: tuple[float, float],
    size: float,
    *,
    start: float,
    end: float,
    t0: float,
    t1: float,
    color: str = RED,
    stroke: float = 3.0,
) -> None:
    x, y = center
    _line(
        b, "", segment_id, f"{suffix}-a",
        [(x - size, y - size), (x + size, y + size)],
        start=start, end=end, t0=t0, t1=t1, color=color, stroke=stroke,
    )
    _line(
        b, "", segment_id, f"{suffix}-b",
        [(x + size, y - size), (x - size, y + size)],
        start=start, end=end, t0=t0, t1=t1, color=color, stroke=stroke,
    )


def _warning_icon(
    b: _Builder,
    segment_id: str,
    suffix: str,
    box: tuple[float, float, float, float],
    *,
    start: float,
    end: float,
    t0: float,
    t1: float,
    color: str = RED,
) -> None:
    x0, y0, x1, y1 = box
    mid = (x0 + x1) / 2.0
    _line(
        b, "", segment_id, f"{suffix}-tri",
        [(x0, y1), (mid, y0), (x1, y1), (x0, y1)],
        start=start, end=end, t0=t0, t1=t1, color=color,
        kind="draw_path", stroke=2.0,
    )
    _line(
        b, "", segment_id, f"{suffix}-bar",
        [(mid, y0 + 0.015), (mid, y1 - 0.018)],
        start=start, end=end, t0=t0, t1=t1, color=color, stroke=2.0,
    )
    _circle(
        b, "", segment_id, f"{suffix}-dot",
        (mid, y1 - 0.008), 0.004,
        start=start, end=end, t0=t1, t1=t1, color=color,
    )


def _envelope_icon(
    b: _Builder,
    segment_id: str,
    suffix: str,
    box: tuple[float, float, float, float],
    *,
    start: float,
    end: float,
    t0: float,
    t1: float,
    color: str = SLATE,
    fill: str = "#FFFFFF",
) -> None:
    x0, y0, x1, y1 = box
    _rect(
        b, "", segment_id, f"{suffix}-body", box,
        start=start, end=end, t0=t0, t1=t1, fill=fill, color=color, stroke=1.6,
    )
    _line(
        b, "", segment_id, f"{suffix}-flap",
        [(x0, y0), ((x0 + x1) / 2.0, (y0 + y1) / 2.0), (x1, y0)],
        start=start, end=end, t0=t0 + 0.02, t1=t1, color=color, stroke=1.4,
    )


def _database_icon(
    b: _Builder,
    segment_id: str,
    suffix: str,
    box: tuple[float, float, float, float],
    *,
    start: float,
    end: float,
    t0: float,
    t1: float,
    color: str = BLUE,
) -> None:
    x0, y0, x1, y1 = box
    _rect(
        b, "", segment_id, f"{suffix}-body",
        (x0, y0 + 0.012, x1, y1 - 0.012),
        start=start, end=end, t0=t0, t1=t1,
        fill="#FFFFFF", color=color, stroke=1.4,
    )
    _ellipse(
        b, segment_id, f"{suffix}-top",
        (x0, y0, x1, y0 + 0.024),
        start=start, end=end, t0=t0, t1=t1, color=color, stroke=1.4,
    )
    _line(
        b, "", segment_id, f"{suffix}-mid",
        [(x0, (y0 + y1) / 2.0), (x1, (y0 + y1) / 2.0)],
        start=start, end=end, t0=t0 + 0.02, t1=t1, color=color, stroke=1.0,
    )


def _mini_chart(
    b: _Builder,
    segment_id: str,
    suffix: str,
    box: tuple[float, float, float, float],
    *,
    start: float,
    end: float,
    t0: float,
    t1: float,
    color: str = GREEN,
) -> None:
    x0, y0, x1, y1 = box
    _line(
        b, "", segment_id, f"{suffix}-axis",
        [(x0, y1), (x1, y1)],
        start=start, end=end, t0=t0, t1=t1, color=SLATE, stroke=1.2,
    )
    _line(
        b, "", segment_id, f"{suffix}-trend",
        [
            (x0 + 0.006, y1 - 0.012),
            (x0 + 0.020, y0 + 0.012),
            (x0 + 0.034, y0 + 0.020),
            (x1 - 0.006, y0 + 0.004),
        ],
        start=start, end=end, t0=t0 + 0.02, t1=t1, color=color,
        kind="draw_path", stroke=2.0,
    )


def _deployment(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    language: str = "en",
) -> None:
    """A lifecycle loop rather than a row of generic boxes."""
    stages = (
        ("data", 0.515, 0.235, 0.625, 0.325, _msg(language, "Dataset", "البيانات"), BLUE, LIGHT_BLUE),
        ("train", 0.645, 0.215, 0.765, 0.305, _msg(language, "Training", "التدريب"), BLUE, LIGHT_BLUE),
        ("eval", 0.805, 0.255, 0.945, 0.345, _msg(language, "Evaluation", "التقييم"), AMBER, LIGHT_AMBER),
        ("deploy", 0.825, 0.455, 0.955, 0.545, _msg(language, "Deployment", "النشر"), GREEN, LIGHT_GREEN),
        ("monitor", 0.685, 0.635, 0.815, 0.725, _msg(language, "Monitoring", "المراقبة"), AMBER, LIGHT_AMBER),
        ("retrain", 0.515, 0.535, 0.645, 0.625, _msg(language, "Retraining", "إعادة التدريب"), RED, LIGHT_RED),
    )
    for index, (suffix, x0, y0, x1, y1, label, color, fill) in enumerate(stages):
        _rect(
            b, "", segment_id, f"life-{suffix}", (x0, y0, x1, y1),
            start=start, end=end,
            t0=0.03 + index * 0.08, t1=0.11 + index * 0.08,
            fill=fill, color=color, label=label, stroke=1.8,
        )

    # Stage icons sit just above the cards so the labels stay readable.
    _database_icon(
        b, segment_id, "life-db-icon", (0.550, 0.188, 0.590, 0.230),
        start=start, end=end, t0=0.12, t1=0.18, color=BLUE,
    )
    _mini_chart(
        b, segment_id, "life-chart-icon", (0.858, 0.220, 0.900, 0.246),
        start=start, end=end, t0=0.30, t1=0.36, color=AMBER,
    )
    _line(
        b, "", segment_id, "life-deploy-up",
        [(0.888, 0.500), (0.888, 0.468)],
        start=start, end=end, t0=0.44, t1=0.50,
        kind="draw_arrow", color=GREEN, stroke=2.2,
    )
    _ellipse(
        b, segment_id, "life-eye", (0.733, 0.612, 0.778, 0.628),
        start=start, end=end, t0=0.56, t1=0.62, color=AMBER, stroke=1.4,
    )
    _circle(
        b, "", segment_id, "life-eye-dot", (0.7555, 0.620), 0.005,
        start=start, end=end, t0=0.60, t1=0.64, color=AMBER,
    )

    # Circular information flow, with a visible feedback path.
    arrows = (
        ("d2t", (0.625, 0.280), (0.643, 0.262), BLUE),
        ("t2e", (0.765, 0.260), (0.803, 0.290), BLUE),
        ("e2d", (0.875, 0.345), (0.888, 0.453), GREEN),
        ("d2m", (0.875, 0.545), (0.806, 0.660), GREEN),
        ("m2r", (0.685, 0.675), (0.645, 0.610), RED),
        ("r2t", (0.590, 0.535), (0.665, 0.305), RED),
    )
    for index, (suffix, p0, p1, color) in enumerate(arrows):
        _line(
            b, "", segment_id, f"life-arrow-{suffix}", (p0, p1),
            start=start, end=end, t0=0.34 + index * 0.07, t1=0.42 + index * 0.07,
            kind="draw_arrow", color=color, stroke=1.8,
        )

    _rect(
        b, "", segment_id, "life-center-title", (0.655, 0.355, 0.820, 0.405),
        start=start, end=end, t0=0.46, t1=0.54,
        fill="#FFFFFF", color=SLATE, label=_msg(language, "ML lifecycle", "دورة حياة النموذج"),
        stroke=1.0,
    )
    _rect(
        b, "", segment_id, "life-drift", (0.655, 0.435, 0.820, 0.505),
        start=start, end=end, t0=0.54, t1=0.66,
        fill=LIGHT_RED, color=RED, label=None, stroke=1.4,
    )
    _warning_icon(
        b, segment_id, "life-drift-warning", (0.665, 0.455, 0.690, 0.485),
        start=start, end=end, t0=0.62, t1=0.70, color=RED,
    )
    _rect(
        b, "", segment_id, "life-drift-label", (0.695, 0.452, 0.810, 0.498),
        start=start, end=end, t0=0.66, t1=0.74,
        fill="#FFFFFF", color=RED, label=_msg(language, "data drift", "انحراف البيانات"),
        stroke=1.0,
    )
    _rect(
        b, "", segment_id, "life-repeat", (0.555, 0.745, 0.945, 0.805),
        start=start, end=end, t0=0.72, t1=0.84,
        fill=LIGHT_AMBER, color=AMBER,
        label=_msg(
            language,
            "monitor  >  detect drift  >  retrain",
            "راقب  >  اكتشف الانحراف  >  أعد التدريب",
        ),
        stroke=1.2,
    )


def _workflow(b: _Builder, segment_id: str, start: float, end: float, excerpt: str, terms: tuple[str, ...]) -> None:
    lowered = excerpt.casefold()
    if any(term in lowered for term in ("house", "price", "بيت", "سعر", "عقار")):
        labels = ("House data", "Features", "Regression", "Price")
        colors = (LIGHT_BLUE, LIGHT_BLUE, LIGHT_BLUE, LIGHT_GREEN)
        border = (BLUE, BLUE, BLUE, GREEN)
    elif any(term in lowered for term in ("spam", "email", "سبام", "إيميل")):
        labels = ("Email", "Features", "Classifier", "Spam?")
        colors = (LIGHT_AMBER, LIGHT_AMBER, LIGHT_BLUE, LIGHT_RED)
        border = (AMBER, AMBER, BLUE, RED)
    elif any(term in lowered for term in ("cluster", "customer", "تجميع", "عميل")):
        labels = ("Customers", "Features", "Clustering", "Groups")
        colors = (LIGHT_BLUE, LIGHT_BLUE, LIGHT_AMBER, LIGHT_GREEN)
        border = (BLUE, BLUE, AMBER, GREEN)
    else:
        labels = ("Data", "Preprocess", "Model", "Prediction")
        colors = (LIGHT_BLUE, LIGHT_BLUE, LIGHT_BLUE, LIGHT_GREEN)
        border = (BLUE, BLUE, BLUE, GREEN)
    y_positions = (0.22, 0.38, 0.54, 0.70)
    for index, (label, y) in enumerate(zip(labels, y_positions)):
        _rect(
            b, "", segment_id, f"flow{index}",
            (0.58, y, 0.90, y + 0.10),
            start=start, end=end,
            t0=0.04 + index * 0.13, t1=0.16 + index * 0.13,
            fill=colors[index],
            color=border[index],
            label=label,
        )
        if index:
            _line(
                b, "", segment_id, f"arrow{index}",
                ((0.74, y - 0.055), (0.74, y - 0.005)),
                start=start, end=end,
                t0=0.02 + index * 0.13, t1=0.10 + index * 0.13,
                kind="draw_arrow", color=BLUE,
            )
    _rect(
        b, "", segment_id, "flow-highlight",
        (0.56, 0.20, 0.92, 0.80),
        start=start, end=end, t0=0.70, t1=0.88,
        fill=None, color=AMBER, stroke=2.6, label=None,
    )


def _comparison(b: _Builder, segment_id: str, start: float, end: float, excerpt: str, terms: tuple[str, ...]) -> None:
    lowered = excerpt.casefold()
    left, right = "Traditional", "Machine Learning"
    left_hint, right_hint = "hand-written rules", "learns from data"
    if "supervised" in lowered and "unsupervised" in lowered:
        left, right = "Supervised", "Unsupervised"
        left_hint, right_hint = "labels", "no labels"
    elif "reinforcement" in lowered and ("supervised" in lowered or "unsupervised" in lowered):
        left, right = "Supervised", "Reinforcement"
        left_hint, right_hint = "labels", "rewards"
    elif "regression" in lowered and "classification" in lowered:
        left, right = "Regression", "Classification"
        left_hint, right_hint = "exact price", "category"
    elif ("underfitting" in lowered or "underfit" in lowered) and (
        "overfitting" in lowered or "overfit" in lowered
    ):
        left, right = "Underfitting", "Overfitting"
        left_hint, right_hint = "too simple", "too complex"
    elif "precision" in lowered and "recall" in lowered:
        left, right = "Precision", "Recall"
        left_hint, right_hint = "false alarms", "missed cases"
    elif "training" in lowered and "test" in lowered and "set" in lowered:
        left, right = "Training", "Test"
        left_hint, right_hint = "fit", "evaluate"
    elif "traditional" not in lowered and "machine learning" in lowered:
        left = "Rules"
        left_hint = "explicit"

    _rect(b, "", segment_id, "cmp-left", (0.52, 0.23, 0.72, 0.68), start=start, end=end, t0=0.02, t1=0.14, fill=LIGHT_BLUE, color=BLUE, label=None)
    _rect(b, "", segment_id, "cmp-right", (0.75, 0.23, 0.95, 0.68), start=start, end=end, t0=0.12, t1=0.26, fill=LIGHT_AMBER, color=AMBER, label=None)
    _rect(b, "", segment_id, "cmp-left-head", (0.525, 0.24, 0.715, 0.31), start=start, end=end, t0=0.10, t1=0.20, fill="#FFFFFF", color=BLUE, label=left, stroke=1.4)
    _rect(b, "", segment_id, "cmp-right-head", (0.755, 0.24, 0.945, 0.31), start=start, end=end, t0=0.20, t1=0.32, fill="#FFFFFF", color=AMBER, label=right, stroke=1.4)
    for index, y in enumerate((0.38, 0.47, 0.56)):
        _line(b, "", segment_id, f"cmp-l{index}", ((0.55, y), (0.69, y)), start=start, end=end, t0=0.26 + index * 0.05, t1=0.36 + index * 0.05, color=BLUE, stroke=2.5)
        _line(b, "", segment_id, f"cmp-r{index}", ((0.78, y), (0.92, y)), start=start, end=end, t0=0.34 + index * 0.05, t1=0.44 + index * 0.05, color=AMBER, stroke=2.5)
    _rect(b, "", segment_id, "cmp-left-hint", (0.545, 0.610, 0.695, 0.665), start=start, end=end, t0=0.48, t1=0.58, fill="#FFFFFF", color=BLUE, label=left_hint, stroke=1.0)
    _rect(b, "", segment_id, "cmp-right-hint", (0.775, 0.610, 0.925, 0.665), start=start, end=end, t0=0.56, t1=0.66, fill="#FFFFFF", color=AMBER, label=right_hint, stroke=1.0)
    _line(b, "", segment_id, "cmp-div", ((0.735, 0.22), (0.735, 0.70)), start=start, end=end, t0=0.30, t1=0.40, color=PANEL_BORDER, stroke=2.0)
    _circle(b, "", segment_id, "cmp-vs", (0.735, 0.335), 0.018, start=start, end=end, t0=0.38, t1=0.48, color=SLATE, fill="#FFFFFF", label="vs")


def _spam(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    normal: bool = False,
    language: str = "en",
) -> None:
    """A recognizable inbox, message detail, features, classifier, and verdict."""
    lowered = excerpt.casefold()
    if any(term in lowered for term in ("not spam", "ordinary", "normal", "ham", "عادي", "مش سبام")):
        normal = True
    selected_index = 1 if normal else 0
    result_label = _msg(language, "NOT SPAM", "ليس سبام") if normal else _msg(language, "SPAM", "سبام")
    result_fill = LIGHT_GREEN if normal else LIGHT_RED
    result_color = GREEN if normal else RED
    feature_color = GREEN if normal else RED
    feature_fill = LIGHT_GREEN if normal else LIGHT_RED

    # Inbox list.
    _rect(
        b, "", segment_id, "inbox", (0.505, 0.21, 0.705, 0.79),
        start=start, end=end, t0=0.01, t1=0.08,
        fill="#FFFFFF", color=SLATE, label=None, stroke=1.8,
    )
    _rect(
        b, "", segment_id, "inbox-head", (0.505, 0.21, 0.705, 0.275),
        start=start, end=end, t0=0.05, t1=0.12,
        fill=LIGHT_BLUE, color=SLATE,
        label=_msg(language, "Inbox (3)", "الوارد (3)"), stroke=1.4,
    )
    cards = (
        ("0", 0.29, _msg(language, "unknown", "مجهول"), _msg(language, "Prize!", "جائزة!"), True),
        ("1", 0.385, _msg(language, "team", "الفريق"), _msg(language, "Meeting", "اجتماع"), False),
        ("2", 0.48, _msg(language, "bank", "البنك"), _msg(language, "Statement", "كشف"), False),
    )
    for index, (suffix, y, sender, subject, suspicious) in enumerate(cards):
        is_selected = index == selected_index
        _rect(
            b, "", segment_id, f"mail-{suffix}",
            (0.512, y, 0.698, y + 0.08),
            start=start, end=end, t0=0.10 + index * 0.07, t1=0.18 + index * 0.07,
            fill=LIGHT_RED if is_selected and not normal else "#FFFFFF",
            color=RED if is_selected else PANEL_BORDER,
            label=None, stroke=2.2 if is_selected else 1.2,
        )
        if suspicious and not normal:
            _warning_icon(
                b, segment_id, f"mail-{suffix}-warn", (0.522, y + 0.018, 0.545, y + 0.055),
                start=start, end=end, t0=0.16 + index * 0.07, t1=0.22 + index * 0.07,
                color=RED,
            )
        else:
            _envelope_icon(
                b, segment_id, f"mail-{suffix}-env", (0.52, y + 0.020, 0.552, y + 0.052),
                start=start, end=end, t0=0.14 + index * 0.07, t1=0.20 + index * 0.07,
                color=RED if is_selected and not normal else SLATE,
            )
        _rect(
            b, "", segment_id, f"mail-{suffix}-sender", (0.56, y + 0.012, 0.638, y + 0.060),
            start=start, end=end, t0=0.15 + index * 0.07, t1=0.21 + index * 0.07,
            fill="#FFFFFF", color=SLATE, label=sender, stroke=0.8,
        )
        _rect(
            b, "", segment_id, f"mail-{suffix}-subject", (0.645, y + 0.012, 0.705, y + 0.060),
            start=start, end=end, t0=0.16 + index * 0.07, t1=0.22 + index * 0.07,
            fill="#FFFFFF", color=SLATE, label=subject, stroke=0.8,
        )
        _line(
            b, "", segment_id, f"mail-{suffix}-preview",
            [(0.56, y + 0.071), (0.698, y + 0.071)],
            start=start, end=end, t0=0.18 + index * 0.07, t1=0.23 + index * 0.07,
            color=PANEL_BORDER, stroke=1.0,
        )

    # Message detail.
    _rect(
        b, "", segment_id, "detail", (0.72, 0.21, 0.955, 0.565),
        start=start, end=end, t0=0.24, t1=0.32,
        fill="#FFFFFF", color=SLATE, label=None, stroke=1.8,
    )
    _rect(
        b, "", segment_id, "detail-head", (0.72, 0.21, 0.955, 0.275),
        start=start, end=end, t0=0.28, t1=0.36,
        fill=LIGHT_RED if not normal else LIGHT_GREEN,
        color=result_color,
        label=_msg(language, "Suspicious email", "إيميل مشبوه") if not normal else _msg(language, "Normal email", "إيميل عادي"),
        stroke=1.4,
    )
    _envelope_icon(
        b, segment_id, "detail-env", (0.730, 0.285, 0.770, 0.325),
        start=start, end=end, t0=0.34, t1=0.42,
        color=result_color,
    )
    _rect(
        b, "", segment_id, "detail-sender", (0.780, 0.285, 0.865, 0.333),
        start=start, end=end, t0=0.36, t1=0.44,
        fill="#FFFFFF", color=SLATE,
        label=_msg(language, "sender?", "المرسل؟") if not normal else _msg(language, "known sender", "مرسل معروف"),
        stroke=1.0,
    )
    _rect(
        b, "", segment_id, "detail-subject", (0.872, 0.285, 0.945, 0.333),
        start=start, end=end, t0=0.38, t1=0.46,
        fill="#FFFFFF", color=SLATE,
        label=_msg(language, "subject", "الموضوع"), stroke=1.0,
    )
    _rect(
        b, "", segment_id, "detail-subject-value", (0.735, 0.340, 0.945, 0.388),
        start=start, end=end, t0=0.42, t1=0.50,
        fill="#FFFFFF", color=SLATE,
        label=_msg(language, "You won a prize!", "كسبت جائزة!") if not normal else _msg(language, "Meeting notes", "ملاحظات الاجتماع"),
        stroke=1.0,
    )
    for index, y in enumerate((0.400, 0.420, 0.440)):
        _line(
            b, "", segment_id, f"detail-body{index}",
            [(0.735, y), (0.935, y)],
            start=start, end=end, t0=0.46 + index * 0.03, t1=0.52 + index * 0.03,
            color=PANEL_BORDER, stroke=1.0,
        )

    feature_pairs = (
        (_msg(language, "prize wording", "صياغة جائزة") if not normal else _msg(language, "known sender", "مرسل معروف"), (0.755, 0.455, 0.858, 0.500)),
        (_msg(language, "unknown link", "رابط مجهول") if not normal else _msg(language, "safe link", "رابط آمن"), (0.865, 0.455, 0.945, 0.500)),
        (_msg(language, "urgent tone", "لهجة مستعجلة") if not normal else _msg(language, "normal tone", "لهجة عادية"), (0.755, 0.505, 0.858, 0.550)),
        (_msg(language, "short link", "رابط قصير") if not normal else _msg(language, "reply chain", "سلسلة ردود"), (0.865, 0.505, 0.945, 0.550)),
    )
    _warning_icon(
        b, segment_id, "detail-feature-warn", (0.730, 0.466, 0.748, 0.490),
        start=start, end=end, t0=0.54, t1=0.61,
        color=feature_color,
    )
    for index, (label, box) in enumerate(feature_pairs):
        _rect(
            b, "", segment_id, f"feature-{index}", box,
            start=start, end=end, t0=0.56 + index * 0.03, t1=0.64 + index * 0.03,
            fill=feature_fill, color=feature_color, label=label, stroke=1.0,
        )

    _line(
        b, "", segment_id, "feature-arrow",
        [(0.850, 0.565), (0.850, 0.590)],
        start=start, end=end, t0=0.64, t1=0.70,
        kind="draw_arrow", color=SLATE, stroke=1.8,
    )
    _rect(
        b, "", segment_id, "classifier", (0.790, 0.600, 0.945, 0.670),
        start=start, end=end, t0=0.66, t1=0.74,
        fill=LIGHT_BLUE, color=BLUE,
        label=_msg(language, "ML classifier", "مصنّف ML"), stroke=2.0,
    )
    _line(
        b, "", segment_id, "classifier-arrow",
        [(0.840, 0.670), (0.840, 0.704)],
        start=start, end=end, t0=0.74, t1=0.80,
        kind="draw_arrow", color=result_color, stroke=2.0,
    )
    _rect(
        b, "", segment_id, "result", (0.725, 0.715, 0.945, 0.790),
        start=start, end=end, t0=0.78, t1=0.88,
        fill=result_fill, color=result_color, label=result_label, stroke=2.6,
    )
    if normal:
        _check_mark(
            b, segment_id, "result-check", (0.708, 0.748), 0.014,
            start=start, end=end, t0=0.84, t1=0.90, color=GREEN,
        )
    else:
        _cross_mark(
            b, segment_id, "result-cross", (0.708, 0.752), 0.012,
            start=start, end=end, t0=0.84, t1=0.90, color=RED,
        )


def _spam_compare(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    language: str = "en",
) -> None:
    """Two outcomes shown as complete message cards with icons and features."""
    _rect(
        b, "", segment_id, "cmp-spam", (0.515, 0.22, 0.945, 0.46),
        start=start, end=end, t0=0.01, t1=0.08,
        fill=LIGHT_RED, color=RED, label=None, stroke=1.8,
    )
    _rect(
        b, "", segment_id, "cmp-spam-head", (0.515, 0.22, 0.945, 0.29),
        start=start, end=end, t0=0.05, t1=0.12,
        fill="#FFFFFF", color=RED,
        label=_msg(language, "SPAM EMAIL", "إيميل سبام"), stroke=1.4,
    )
    _envelope_icon(
        b, segment_id, "cmp-spam-env", (0.530, 0.310, 0.570, 0.350),
        start=start, end=end, t0=0.12, t1=0.18, color=RED,
    )
    _rect(
        b, "", segment_id, "cmp-spam-sender", (0.580, 0.298, 0.735, 0.346),
        start=start, end=end, t0=0.16, t1=0.22,
        fill="#FFFFFF", color=SLATE,
        label=_msg(language, "unknown sender", "مرسل مجهول"), stroke=1.0,
    )
    _rect(
        b, "", segment_id, "cmp-spam-subject", (0.742, 0.298, 0.930, 0.346),
        start=start, end=end, t0=0.20, t1=0.26,
        fill="#FFFFFF", color=SLATE,
        label=_msg(language, "You won a prize!", "كسبت جائزة!"), stroke=1.0,
    )
    spam_chips = (
        (_msg(language, "prize wording", "صياغة جائزة"), (0.580, 0.355, 0.710, 0.400)),
        (_msg(language, "unknown link", "رابط مجهول"), (0.718, 0.355, 0.835, 0.400)),
        (_msg(language, "urgent tone", "لهجة مستعجلة"), (0.843, 0.355, 0.930, 0.400)),
    )
    for index, (label, box) in enumerate(spam_chips):
        _rect(
            b, "", segment_id, f"cmp-spam-chip{index}", box,
            start=start, end=end, t0=0.26 + index * 0.03, t1=0.34 + index * 0.03,
            fill="#FFFFFF", color=RED, label=label, stroke=1.0,
        )
    _rect(
        b, "", segment_id, "cmp-spam-result", (0.760, 0.405, 0.930, 0.450),
        start=start, end=end, t0=0.38, t1=0.46,
        fill=LIGHT_RED, color=RED, label="SPAM", stroke=2.2,
    )
    _cross_mark(
        b, segment_id, "cmp-spam-cross", (0.742, 0.426), 0.008,
        start=start, end=end, t0=0.44, t1=0.50, color=RED,
    )

    _rect(
        b, "", segment_id, "cmp-ham", (0.515, 0.505, 0.945, 0.785),
        start=start, end=end, t0=0.48, t1=0.56,
        fill=LIGHT_GREEN, color=GREEN, label=None, stroke=1.8,
    )
    _rect(
        b, "", segment_id, "cmp-ham-head", (0.515, 0.505, 0.945, 0.575),
        start=start, end=end, t0=0.52, t1=0.60,
        fill="#FFFFFF", color=GREEN,
        label=_msg(language, "NORMAL EMAIL", "إيميل عادي"), stroke=1.4,
    )
    _envelope_icon(
        b, segment_id, "cmp-ham-env", (0.530, 0.595, 0.570, 0.635),
        start=start, end=end, t0=0.58, t1=0.64, color=GREEN,
    )
    _rect(
        b, "", segment_id, "cmp-ham-sender", (0.580, 0.582, 0.735, 0.630),
        start=start, end=end, t0=0.62, t1=0.68,
        fill="#FFFFFF", color=SLATE,
        label=_msg(language, "known sender", "مرسل معروف"), stroke=1.0,
    )
    _rect(
        b, "", segment_id, "cmp-ham-subject", (0.742, 0.582, 0.930, 0.630),
        start=start, end=end, t0=0.66, t1=0.72,
        fill="#FFFFFF", color=SLATE,
        label=_msg(language, "Project update", "تحديث المشروع"), stroke=1.0,
    )
    ham_chips = (
        (_msg(language, "safe link", "رابط آمن"), (0.580, 0.638, 0.710, 0.683)),
        (_msg(language, "normal tone", "لهجة عادية"), (0.718, 0.638, 0.835, 0.683)),
    )
    for index, (label, box) in enumerate(ham_chips):
        _rect(
            b, "", segment_id, f"cmp-ham-chip{index}", box,
            start=start, end=end, t0=0.70 + index * 0.03, t1=0.76 + index * 0.03,
            fill="#FFFFFF", color=GREEN, label=label, stroke=1.0,
        )
    _rect(
        b, "", segment_id, "cmp-ham-result", (0.760, 0.700, 0.930, 0.750),
        start=start, end=end, t0=0.78, t1=0.86,
        fill=LIGHT_GREEN, color=GREEN, label="NOT SPAM", stroke=2.2,
    )
    _check_mark(
        b, segment_id, "cmp-ham-check", (0.742, 0.725), 0.010,
        start=start, end=end, t0=0.84, t1=0.90, color=GREEN,
    )


def _house(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    language: str = "en",
    show_prediction: bool = True,
) -> None:
    """Property attributes visibly feed a regression estimate and a price range."""
    _rect(
        b, "", segment_id, "property-card", (0.505, 0.21, 0.735, 0.570),
        start=start, end=end, t0=0.01, t1=0.08,
        fill="#FFFFFF", color=SLATE, label=None, stroke=1.8,
    )
    _rect(
        b, "", segment_id, "property-head", (0.505, 0.21, 0.735, 0.275),
        start=start, end=end, t0=0.05, t1=0.12,
        fill=LIGHT_BLUE, color=SLATE,
        label=_msg(language, "Property", "العقار"), stroke=1.4,
    )
    _rect(
        b, "", segment_id, "house-body", (0.545, 0.355, 0.675, 0.505),
        start=start, end=end, t0=0.10, t1=0.18,
        fill="#FFFFFF", color=SLATE, label=None, stroke=1.8,
    )
    _line(
        b, "", segment_id, "house-roof",
        [(0.530, 0.355), (0.610, 0.258), (0.690, 0.355), (0.530, 0.355)],
        start=start, end=end, t0=0.14, t1=0.24,
        color=RED, kind="draw_path", stroke=3.0,
    )
    _rect(
        b, "", segment_id, "house-door", (0.598, 0.435, 0.628, 0.505),
        start=start, end=end, t0=0.20, t1=0.26,
        fill=LIGHT_AMBER, color=AMBER, label=None, stroke=1.4,
    )
    for index, x in enumerate((0.560, 0.638)):
        _rect(
            b, "", segment_id, f"house-window{index}", (x, 0.385, x + 0.025, 0.420),
            start=start, end=end, t0=0.24 + index * 0.03, t1=0.30 + index * 0.03,
            fill=LIGHT_BLUE, color=BLUE, label=None, stroke=1.2,
        )
    _rect(
        b, "", segment_id, "house-chimney", (0.650, 0.285, 0.668, 0.350),
        start=start, end=end, t0=0.28, t1=0.34,
        fill=LIGHT_RED, color=RED, label=None, stroke=1.2,
    )
    _line(
        b, "", segment_id, "house-ground",
        [(0.520, 0.525), (0.710, 0.525)],
        start=start, end=end, t0=0.30, t1=0.38,
        color=GREEN, stroke=2.0,
    )
    _line(
        b, "", segment_id, "tree-trunk",
        [(0.700, 0.455), (0.700, 0.520)],
        start=start, end=end, t0=0.34, t1=0.40,
        color=SLATE, stroke=2.0,
    )
    _circle(
        b, "", segment_id, "tree-crown", (0.705, 0.443), 0.018,
        start=start, end=end, t0=0.36, t1=0.42, color=GREEN,
    )

    attributes = (
        ("size", 0.235, _msg(language, "Size 120 m²", "المساحة 120 م²")),
        ("age", 0.315, _msg(language, "Age 5 yrs", "العمر 5 سنوات")),
        ("rooms", 0.395, _msg(language, "Rooms 3", "الغرف 3")),
    )
    for index, (suffix, y, label) in enumerate(attributes):
        _rect(
            b, "", segment_id, f"attr-{suffix}", (0.745, y, 0.945, y + 0.060),
            start=start, end=end, t0=0.24 + index * 0.08, t1=0.32 + index * 0.08,
            fill=LIGHT_BLUE if index < 2 else LIGHT_AMBER,
            color=BLUE if index < 2 else AMBER, label=label, stroke=1.2,
        )
        _line(
            b, "", segment_id, f"attr-{suffix}-tick",
            [(0.735, y + 0.050), (0.742, y + 0.050)],
            start=start, end=end, t0=0.30 + index * 0.08, t1=0.34 + index * 0.08,
            color=SLATE, stroke=1.0,
        )
        _line(
            b, "", segment_id, f"attr-{suffix}-to-model",
            [(0.742, y + 0.030), (0.745, y + 0.030)],
            start=start, end=end, t0=0.32 + index * 0.08, t1=0.38 + index * 0.08,
            color=AMBER, stroke=1.0,
        )

    if not show_prediction:
        return
    _rect(
        b, "", segment_id, "house-model", (0.555, 0.610, 0.745, 0.680),
        start=start, end=end, t0=0.52, t1=0.62,
        fill=LIGHT_BLUE, color=BLUE,
        label=_msg(language, "Regression model", "نموذج انحدار"), stroke=2.0,
    )
    _line(
        b, "", segment_id, "house-to-model",
        [(0.620, 0.528), (0.620, 0.606)],
        start=start, end=end, t0=0.46, t1=0.54,
        kind="draw_arrow", color=BLUE, stroke=2.0,
    )
    _line(
        b, "", segment_id, "feature-bracket",
        [(0.742, 0.250), (0.742, 0.640), (0.748, 0.640)],
        start=start, end=end, t0=0.46, t1=0.58,
        kind="draw_path", color=AMBER, stroke=1.6,
    )
    _line(
        b, "", segment_id, "feature-bracket-arrow",
        [(0.742, 0.640), (0.750, 0.640)],
        start=start, end=end, t0=0.56, t1=0.62,
        kind="draw_arrow", color=AMBER, stroke=1.8,
    )
    _line(
        b, "", segment_id, "model-to-price",
        [(0.745, 0.645), (0.762, 0.645)],
        start=start, end=end, t0=0.58, t1=0.64,
        kind="draw_arrow", color=GREEN, stroke=2.0,
    )
    _rect(
        b, "", segment_id, "price-card", (0.765, 0.575, 0.945, 0.690),
        start=start, end=end, t0=0.60, t1=0.68,
        fill=LIGHT_GREEN, color=GREEN, label=None, stroke=1.8,
    )
    _rect(
        b, "", segment_id, "price-head", (0.765, 0.575, 0.945, 0.620),
        start=start, end=end, t0=0.64, t1=0.70,
        fill="#FFFFFF", color=GREEN,
        label=_msg(language, "Predicted price", "السعر المتوقع"), stroke=1.0,
    )
    _rect(
        b, "", segment_id, "price-value", (0.778, 0.626, 0.932, 0.682),
        start=start, end=end, t0=0.68, t1=0.76,
        fill=LIGHT_GREEN, color=GREEN, label="$300k", stroke=1.2,
    )

    # A range bar makes the number read as an estimate, not a fact.
    _rect(
        b, "", segment_id, "price-range", (0.765, 0.715, 0.945, 0.748),
        start=start, end=end, t0=0.72, t1=0.80,
        fill="#FFFFFF", color=PANEL_BORDER, label=None, stroke=1.0,
    )
    for index, x in enumerate((0.778, 0.855, 0.932)):
        _line(
            b, "", segment_id, f"price-tick{index}", [(x, 0.715), (x, 0.748)],
            start=start, end=end, t0=0.78 + index * 0.02, t1=0.84 + index * 0.02,
            color=GREEN if index == 1 else SLATE, stroke=2.4 if index == 1 else 1.4,
        )
    _rect(
        b, "", segment_id, "range-low", (0.748, 0.752, 0.805, 0.797),
        start=start, end=end, t0=0.82, t1=0.88,
        fill="#FFFFFF", color=PANEL_BORDER, label="220k", stroke=0.8,
    )
    _rect(
        b, "", segment_id, "range-pred", (0.817, 0.752, 0.880, 0.797),
        start=start, end=end, t0=0.84, t1=0.90,
        fill=LIGHT_GREEN, color=GREEN, label="300k", stroke=1.0,
    )
    _rect(
        b, "", segment_id, "range-high", (0.890, 0.752, 0.945, 0.797),
        start=start, end=end, t0=0.86, t1=0.92,
        fill="#FFFFFF", color=PANEL_BORDER, label="410k", stroke=0.8,
    )
    _rect(
        b, "", segment_id, "estimate-note", (0.515, 0.748, 0.715, 0.805),
        start=start, end=end, t0=0.86, t1=0.94,
        fill=LIGHT_AMBER, color=AMBER,
        label=_msg(language, "estimate, not a guarantee", "تقدير وليس ضمان"),
        stroke=1.0,
    )


def _price_label(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    language: str = "en",
) -> None:
    """The sale-price label appears only when the narration introduces it."""
    _rect(
        b, "", segment_id, "pl-card", (0.555, 0.280, 0.900, 0.550),
        start=start, end=end, t0=0.01, t1=0.08,
        fill=LIGHT_GREEN, color=GREEN, label=None, stroke=1.8,
    )
    _rect(
        b, "", segment_id, "pl-head", (0.555, 0.280, 0.900, 0.360),
        start=start, end=end, t0=0.05, t1=0.12,
        fill="#FFFFFF", color=GREEN,
        label=_msg(language, "label = sale price", "التسمية = سعر البيع"),
        stroke=1.2,
    )
    _rect(
        b, "", segment_id, "pl-value", (0.600, 0.380, 0.855, 0.515),
        start=start, end=end, t0=0.14, t1=0.26,
        fill="#FFFFFF", color=GREEN, label="$300k", stroke=1.6,
    )
    _rect(
        b, "", segment_id, "pl-note", (0.555, 0.585, 0.900, 0.650),
        start=start, end=end, t0=0.30, t1=0.42,
        fill=LIGHT_AMBER, color=AMBER,
        label=_msg(
            language,
            "the answer we want the model to predict",
            "الإجابة اللي عايزين النموذج يتوقعها",
        ),
        stroke=1.0,
    )
    _circle(
        b, "", segment_id, "pl-coin", (0.545, 0.345), 0.016,
        start=start, end=end, t0=0.42, t1=0.52, color=GREEN,
    )
    _line(
        b, "", segment_id, "pl-coin-mark",
        [(0.540, 0.345), (0.550, 0.345)],
        start=start, end=end, t0=0.48, t1=0.56, color=GREEN, stroke=1.2,
    )


def _dataset(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    language: str = "en",
) -> None:
    rtl = language.startswith("ar")
    _rect(b, "", segment_id, "table", (0.535, 0.22, 0.935, 0.64), start=start, end=end, t0=0.03, t1=0.14, fill="#FFFFFF", color=SLATE, label=None, stroke=1.8)
    columns = ((0.535, 0.665), (0.665, 0.795), (0.795, 0.935))
    if rtl:
        columns = tuple(reversed(columns))
    headers = (
        _msg(language, "Size", "المساحة"),
        _msg(language, "Age", "العمر"),
        _msg(language, "Price", "السعر"),
    )
    rows = (("120", "5", "300k"), ("80", "12", "220k"), ("150", "3", "410k"))
    for index, ((x0, x1), label) in enumerate(zip(columns, headers)):
        _rect(b, "", segment_id, f"head{index}", (x0, 0.22, x1, 0.295), start=start, end=end, t0=0.08 + index * 0.04, t1=0.16 + index * 0.04, fill=LIGHT_AMBER if (rtl and index == 0) or (not rtl and index == 2) else LIGHT_BLUE, color=SLATE, label=label, stroke=1.2)
    for row_index, values in enumerate(rows):
        y0 = 0.305 + row_index * 0.105
        y1 = y0 + 0.095
        for col_index, ((x0, x1), value) in enumerate(zip(columns, values)):
            is_label = (col_index == 0) if rtl else (col_index == 2)
            _rect(b, "", segment_id, f"cell{row_index}{col_index}", (x0, y0, x1, y1), start=start, end=end, t0=0.16 + row_index * 0.10 + col_index * 0.03, t1=0.26 + row_index * 0.10 + col_index * 0.03, fill=LIGHT_AMBER if is_label else "#FFFFFF", color=SLATE, label=value, stroke=1.0)
    _rect(b, "", segment_id, "sample-row", (0.53, 0.30, 0.94, 0.405), start=start, end=end, t0=0.58, t1=0.70, fill=None, color=GREEN, label=None, stroke=2.2)
    _rect(b, "", segment_id, "label-col", (0.525, 0.215, 0.680, 0.645) if rtl else (0.79, 0.215, 0.94, 0.645), start=start, end=end, t0=0.64, t1=0.76, fill=None, color=AMBER, label=None, stroke=2.2)
    sample_box = (0.75, 0.67, 0.93, 0.74) if rtl else (0.545, 0.67, 0.745, 0.74)
    label_box = (0.545, 0.67, 0.745, 0.74) if rtl else (0.75, 0.67, 0.93, 0.74)
    _rect(b, "", segment_id, "sample-tag", sample_box, start=start, end=end, t0=0.70, t1=0.82, fill=LIGHT_GREEN, color=GREEN, label=_msg(language, "one row = sample", "صف = Sample"), stroke=1.2)
    _rect(b, "", segment_id, "label-tag", label_box, start=start, end=end, t0=0.76, t1=0.88, fill=LIGHT_AMBER, color=AMBER, label=_msg(language, "answer = label", "الإجابة = Label"), stroke=1.2)


def _network(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    language: str = "en",
) -> None:
    """Layer cards, nodes, connections, and one highlighted forward path."""
    _rect(
        b, "", segment_id, "net-input-card", (0.515, 0.240, 0.645, 0.680),
        start=start, end=end, t0=0.01, t1=0.08,
        fill=LIGHT_BLUE, color=BLUE, label=None, stroke=1.6,
    )
    _rect(
        b, "", segment_id, "net-input-head", (0.515, 0.240, 0.645, 0.295),
        start=start, end=end, t0=0.04, t1=0.10,
        fill="#FFFFFF", color=BLUE, label=_msg(language, "Input", "الإدخال"), stroke=1.2,
    )
    _rect(
        b, "", segment_id, "net-hidden-card", (0.685, 0.220, 0.815, 0.700),
        start=start, end=end, t0=0.05, t1=0.12,
        fill=LIGHT_AMBER, color=AMBER, label=None, stroke=1.6,
    )
    _rect(
        b, "", segment_id, "net-hidden-head", (0.685, 0.220, 0.815, 0.275),
        start=start, end=end, t0=0.08, t1=0.14,
        fill="#FFFFFF", color=AMBER, label=_msg(language, "Hidden", "مخفية"), stroke=1.2,
    )
    _rect(
        b, "", segment_id, "net-output-card", (0.855, 0.290, 0.955, 0.630),
        start=start, end=end, t0=0.09, t1=0.16,
        fill=LIGHT_GREEN, color=GREEN, label=None, stroke=1.6,
    )
    _rect(
        b, "", segment_id, "net-output-head", (0.855, 0.290, 0.955, 0.345),
        start=start, end=end, t0=0.12, t1=0.18,
        fill="#FFFFFF", color=GREEN, label=_msg(language, "Output", "المخرجات"), stroke=1.2,
    )

    input_nodes = [(0.580, y) for y in (0.345, 0.425, 0.505, 0.585)]
    hidden_nodes = [(0.750, y) for y in (0.320, 0.390, 0.460, 0.530, 0.600)]
    output_nodes = [(0.905, y) for y in (0.430, 0.520)]
    for index, (x, y) in enumerate(input_nodes):
        _circle(
            b, "", segment_id, f"net-in{index}", (x, y), 0.014,
            start=start, end=end, t0=0.14 + index * 0.02, t1=0.22 + index * 0.02,
            color=BLUE,
        )
    for index, (x, y) in enumerate(hidden_nodes):
        _circle(
            b, "", segment_id, f"net-hid{index}", (x, y), 0.014,
            start=start, end=end, t0=0.20 + index * 0.02, t1=0.28 + index * 0.02,
            color=AMBER,
        )
    for index, (x, y) in enumerate(output_nodes):
        _circle(
            b, "", segment_id, f"net-out{index}", (x, y), 0.014,
            start=start, end=end, t0=0.26 + index * 0.02, t1=0.34 + index * 0.02,
            color=GREEN,
        )

    for left_index, (x0, y0) in enumerate(input_nodes):
        for right_index, (x1, y1) in enumerate(hidden_nodes):
            _line(
                b, "", segment_id, f"net-edge-a{left_index}{right_index}",
                [(x0 + 0.014, y0), (x1 - 0.014, y1)],
                start=start, end=end,
                t0=0.30 + left_index * 0.01, t1=0.42 + left_index * 0.01,
                color=PANEL_BORDER, stroke=0.9,
            )
    for left_index, (x0, y0) in enumerate(hidden_nodes):
        for right_index, (x1, y1) in enumerate(output_nodes):
            _line(
                b, "", segment_id, f"net-edge-b{left_index}{right_index}",
                [(x0 + 0.014, y0), (x1 - 0.014, y1)],
                start=start, end=end,
                t0=0.42 + left_index * 0.01, t1=0.52 + left_index * 0.01,
                color=PANEL_BORDER, stroke=0.9,
            )

    # One emphasized path makes the forward pass concrete.
    _line(
        b, "", segment_id, "net-highlight-a",
        [(0.580 + 0.014, 0.505), (0.750 - 0.014, 0.530)],
        start=start, end=end, t0=0.56, t1=0.68,
        kind="draw_arrow", color=AMBER, stroke=2.6,
    )
    _line(
        b, "", segment_id, "net-highlight-b",
        [(0.750 + 0.014, 0.530), (0.905 - 0.014, 0.520)],
        start=start, end=end, t0=0.66, t1=0.78,
        kind="draw_arrow", color=GREEN, stroke=2.6,
    )
    _circle(
        b, "", segment_id, "net-focus-in", (0.580, 0.505), 0.024,
        start=start, end=end, t0=0.52, t1=0.60, color=AMBER, stroke=2.2,
    )
    _circle(
        b, "", segment_id, "net-focus-hid", (0.750, 0.530), 0.024,
        start=start, end=end, t0=0.62, t1=0.70, color=AMBER, stroke=2.2,
    )
    _circle(
        b, "", segment_id, "net-focus-out", (0.905, 0.520), 0.024,
        start=start, end=end, t0=0.72, t1=0.80, color=GREEN, stroke=2.2,
    )
    _rect(
        b, "", segment_id, "net-weight", (0.660, 0.548, 0.710, 0.593),
        start=start, end=end, t0=0.70, t1=0.78,
        fill="#FFFFFF", color=AMBER, label="w=0.8", stroke=1.0,
    )

    _rect(
        b, "", segment_id, "net-input-note", (0.530, 0.690, 0.630, 0.735),
        start=start, end=end, t0=0.78, t1=0.84,
        fill="#FFFFFF", color=BLUE, label=_msg(language, "features", "الميزات"), stroke=1.0,
    )
    _rect(
        b, "", segment_id, "net-hidden-note", (0.700, 0.710, 0.800, 0.755),
        start=start, end=end, t0=0.80, t1=0.86,
        fill="#FFFFFF", color=AMBER, label=_msg(language, "pattern", "النمط"), stroke=1.0,
    )
    _rect(
        b, "", segment_id, "net-output-note", (0.865, 0.640, 0.955, 0.685),
        start=start, end=end, t0=0.82, t1=0.88,
        fill="#FFFFFF", color=GREEN, label=_msg(language, "prediction", "التنبؤ"), stroke=1.0,
    )
    _rect(
        b, "", segment_id, "net-flow-note", (0.535, 0.765, 0.945, 0.815),
        start=start, end=end, t0=0.86, t1=0.94,
        fill=LIGHT_BLUE, color=BLUE,
        label=_msg(
            language,
            "features  >  hidden pattern  >  prediction",
            "الميزات  >  النمط المخفي  >  التنبؤ",
        ),
        stroke=1.0,
    )


def _loss_curve(b: _Builder, segment_id: str, start: float, end: float, excerpt: str, terms: tuple[str, ...]) -> None:
    _line(b, "", segment_id, "xaxis", ((0.56, 0.62), (0.93, 0.62)), start=start, end=end, t0=0.02, t1=0.12, color=SLATE, stroke=2.0)
    _line(b, "", segment_id, "yaxis", ((0.56, 0.62), (0.56, 0.24)), start=start, end=end, t0=0.06, t1=0.16, color=SLATE, stroke=2.0)
    _rect(b, "", segment_id, "axis-epoch", (0.83, 0.22, 0.93, 0.28), start=start, end=end, t0=0.12, t1=0.22, fill="#FFFFFF", color=SLATE, label="Epoch", stroke=1.0)
    _rect(b, "", segment_id, "axis-loss", (0.52, 0.23, 0.59, 0.29), start=start, end=end, t0=0.14, t1=0.24, fill="#FFFFFF", color=SLATE, label="Loss", stroke=1.0)
    good = [(0.57, 0.30), (0.64, 0.34), (0.72, 0.40), (0.82, 0.45), (0.92, 0.47)]
    over = [(0.57, 0.31), (0.66, 0.36), (0.76, 0.40), (0.84, 0.50), (0.92, 0.58)]
    under = [(0.57, 0.49), (0.68, 0.48), (0.80, 0.47), (0.92, 0.46)]
    _line(b, "", segment_id, "under", under, start=start, end=end, t0=0.18, t1=0.42, color=BLUE, stroke=2.4)
    _line(b, "", segment_id, "good", good, start=start, end=end, t0=0.36, t1=0.62, color=GREEN, stroke=2.8)
    _line(b, "", segment_id, "over", over, start=start, end=end, t0=0.58, t1=0.82, color=RED, stroke=2.4)
    _rect(b, "", segment_id, "curve-under-lbl", (0.56, 0.66, 0.66, 0.72), start=start, end=end, t0=0.44, t1=0.54, fill=LIGHT_BLUE, color=BLUE, label="Underfit", stroke=1.0)
    _rect(b, "", segment_id, "curve-good-lbl", (0.69, 0.66, 0.79, 0.72), start=start, end=end, t0=0.64, t1=0.74, fill=LIGHT_GREEN, color=GREEN, label="Good fit", stroke=1.0)
    _rect(b, "", segment_id, "curve-over-lbl", (0.82, 0.66, 0.92, 0.72), start=start, end=end, t0=0.82, t1=0.92, fill=LIGHT_RED, color=RED, label="Overfit", stroke=1.0)


def _confusion(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    language: str = "en",
) -> None:
    """A labeled 2x2 matrix with counts, plain-language outcomes, and metrics."""
    _rect(
        b, "", segment_id, "conf-pred-spam", (0.600, 0.205, 0.745, 0.255),
        start=start, end=end, t0=0.01, t1=0.08,
        fill="#FFFFFF", color=SLATE,
        label=_msg(language, "Pred Spam", "توقع سبام"), stroke=1.0,
    )
    _rect(
        b, "", segment_id, "conf-pred-normal", (0.755, 0.205, 0.900, 0.255),
        start=start, end=end, t0=0.04, t1=0.11,
        fill="#FFFFFF", color=SLATE,
        label=_msg(language, "Pred Normal", "توقع عادي"), stroke=1.0,
    )
    _rect(
        b, "", segment_id, "conf-actual-spam", (0.505, 0.270, 0.595, 0.360),
        start=start, end=end, t0=0.07, t1=0.14,
        fill="#FFFFFF", color=SLATE,
        label=_msg(language, "Actual Spam", "فعلي سبام"), stroke=1.0,
    )
    _rect(
        b, "", segment_id, "conf-actual-normal", (0.505, 0.435, 0.595, 0.525),
        start=start, end=end, t0=0.10, t1=0.17,
        fill="#FFFFFF", color=SLATE,
        label=_msg(language, "Actual Normal", "فعلي عادي"), stroke=1.0,
    )

    cells = (
        ("TP", 0.600, 0.265, 0.745, 0.425, "15", LIGHT_GREEN, GREEN,
         _msg(language, "caught spam", "سبام صحيح"), True),
        ("FP", 0.755, 0.265, 0.900, 0.425, "5", LIGHT_RED, RED,
         _msg(language, "false alarm", "إنذار خاطئ"), False),
        ("FN", 0.600, 0.435, 0.745, 0.595, "10", LIGHT_RED, RED,
         _msg(language, "missed spam", "سبام فائت"), False),
        ("TN", 0.755, 0.435, 0.900, 0.595, "70", LIGHT_GREEN, GREEN,
         _msg(language, "correct normal", "عادي صحيح"), True),
    )
    for index, (code, x0, y0, x1, y1, count, fill, color, description, good) in enumerate(cells):
        _rect(
            b, "", segment_id, f"conf-cell-{code}", (x0, y0, x1, y1),
            start=start, end=end, t0=0.14 + index * 0.07, t1=0.22 + index * 0.07,
            fill=fill, color=color, label=None, stroke=1.6,
        )
        _rect(
            b, "", segment_id, f"conf-head-{code}", (x0, y0, x1, y0 + 0.050),
            start=start, end=end, t0=0.18 + index * 0.07, t1=0.24 + index * 0.07,
            fill="#FFFFFF", color=color, label=code, stroke=1.0,
        )
        _rect(
            b, "", segment_id, f"conf-count-{code}", (x0 + 0.024, y0 + 0.055, x1 - 0.008, y0 + 0.105),
            start=start, end=end, t0=0.22 + index * 0.07, t1=0.28 + index * 0.07,
            fill="#FFFFFF", color=color, label=count, stroke=0.8,
        )
        if good:
            _check_mark(
                b, segment_id, f"conf-icon-{code}", (x0 + 0.014, y0 + 0.080), 0.007,
                start=start, end=end, t0=0.26 + index * 0.07, t1=0.30 + index * 0.07,
                color=GREEN, stroke=2.2,
            )
        else:
            _cross_mark(
                b, segment_id, f"conf-icon-{code}", (x0 + 0.014, y0 + 0.080), 0.006,
                start=start, end=end, t0=0.26 + index * 0.07, t1=0.30 + index * 0.07,
                color=RED, stroke=2.2,
            )
        _rect(
            b, "", segment_id, f"conf-desc-{code}", (x0 + 0.006, y0 + 0.112, x1 - 0.006, y0 + 0.156),
            start=start, end=end, t0=0.30 + index * 0.07, t1=0.36 + index * 0.07,
            fill="#FFFFFF", color=color, label=description, stroke=0.8,
        )

    # The precision callout refers to the true-positive cell, so keep one
    # persistent focus there instead of accumulating four competing outlines.
    _rect(
        b, "", segment_id, "conf-focus-TP", (0.595, 0.260, 0.750, 0.430),
        start=start, end=end, t0=0.44, t1=0.52,
        fill=None, color=AMBER, label=None, stroke=2.6,
    )

    _rect(
        b, "", segment_id, "conf-precision", (0.600, 0.620, 0.760, 0.680),
        start=start, end=end, t0=0.62, t1=0.72,
        fill=LIGHT_GREEN, color=GREEN,
        label=_msg(language, "Precision = 0.75", "الدقة = 0.75"), stroke=1.2,
    )
    _rect(
        b, "", segment_id, "conf-recall", (0.770, 0.620, 0.930, 0.680),
        start=start, end=end, t0=0.70, t1=0.80,
        fill=LIGHT_AMBER, color=AMBER,
        label=_msg(language, "Recall = 0.60", "الاستدعاء = 0.60"), stroke=1.2,
    )
    _rect(
        b, "", segment_id, "conf-note", (0.600, 0.705, 0.930, 0.765),
        start=start, end=end, t0=0.78, t1=0.88,
        fill="#FFFFFF", color=SLATE,
        label=_msg(
            language,
            "actual rows  vs  predicted columns",
            "الصفوف الفعلية  مقابل  الأعمدة المتوقعة",
        ),
        stroke=1.0,
    )


def _clustering(b: _Builder, segment_id: str, start: float, end: float, excerpt: str, terms: tuple[str, ...]) -> None:
    groups = (
        ((0.60, 0.30), (0.64, 0.35), (0.61, 0.40), (0.67, 0.31)),
        ((0.76, 0.33), (0.80, 0.38), (0.77, 0.43), (0.83, 0.36)),
        ((0.67, 0.53), (0.72, 0.57), (0.69, 0.61), (0.75, 0.54)),
    )
    colors = (BLUE, AMBER, GREEN)
    for gi, points in enumerate(groups):
        for pi, (x, y) in enumerate(points):
            _circle(b, "", segment_id, f"c{gi}{pi}", (x, y), 0.012, start=start, end=end, t0=0.04 + gi * 0.16 + pi * 0.03, t1=0.12 + gi * 0.16 + pi * 0.03, color=colors[gi], fill=colors[gi])
        _circle(b, "", segment_id, f"cent{gi}", (sum(p[0] for p in points) / 4, sum(p[1] for p in points) / 4), 0.026, start=start, end=end, t0=0.52 + gi * 0.08, t1=0.64 + gi * 0.08, color=colors[gi], fill=None, label=None)
    for gi, (x0, y0) in enumerate(((0.55, 0.45), (0.73, 0.47), (0.64, 0.65))):
        _rect(b, "", segment_id, f"grp{gi}", (x0, y0, x0 + 0.10, y0 + 0.06), start=start, end=end, t0=0.66 + gi * 0.06, t1=0.76 + gi * 0.06, fill="#FFFFFF", color=colors[gi], label=f"Group {gi + 1}", stroke=1.2)


def _recommend(b: _Builder, segment_id: str, start: float, end: float, excerpt: str, terms: tuple[str, ...]) -> None:
    _circle(b, "", segment_id, "user", (0.60, 0.34), 0.045, start=start, end=end, t0=0.04, t1=0.16, color=BLUE, fill=LIGHT_BLUE)
    _line(b, "", segment_id, "user-body", ((0.60, 0.39), (0.60, 0.52)), start=start, end=end, t0=0.12, t1=0.22, color=BLUE, stroke=3.0)
    for index, (label, y) in enumerate((("Product A", 0.27), ("Product B", 0.39), ("Product C", 0.51))):
        _rect(b, "", segment_id, f"prod{index}", (0.72, y, 0.90, y + 0.08), start=start, end=end, t0=0.18 + index * 0.12, t1=0.30 + index * 0.12, fill=LIGHT_GREEN if index == 1 else "#FFFFFF", color=GREEN if index == 1 else SLATE, label=label)
    _line(b, "", segment_id, "rec-arrow", ((0.65, 0.42), (0.71, 0.42)), start=start, end=end, t0=0.52, t1=0.62, kind="draw_arrow", color=GREEN, stroke=2.5)
    _rect(b, "", segment_id, "user-tag", (0.55, 0.45, 0.66, 0.51), start=start, end=end, t0=0.24, t1=0.34, fill="#FFFFFF", color=BLUE, label="User", stroke=1.0)
    _rect(b, "", segment_id, "rec-result", (0.64, 0.60, 0.88, 0.69), start=start, end=end, t0=0.64, t1=0.78, fill=LIGHT_AMBER, color=AMBER, label="Recommended for you")


def _code(b: _Builder, segment_id: str, start: float, end: float, excerpt: str, terms: tuple[str, ...]) -> None:
    lowered = excerpt.casefold()
    if "kmeans" in lowered or "cluster" in lowered or "تجميع" in lowered:
        lines = (
            "model = KMeans(n_clusters=3)",
            "labels = model.fit_predict(X)",
            "print(model.cluster_centers_)",
        )
    elif "regression" in lowered or "price" in lowered or "سعر" in lowered:
        lines = (
            "model = LinearRegression()",
            "model.fit(X_train, y_train)",
            "pred = model.predict(X_test)",
        )
    else:
        lines = (
            "model = LogisticRegression()",
            "model.fit(X_train, y_train)",
            "pred = model.predict(X_test)",
        )
    b.add_event(
        segment_id=segment_id, start=start, end=end,
        objective="Code demonstration",
        visual_type="code", key_terms=terms, excerpt=excerpt,
        actions=[
            ("code-bg", {
                "kind": "draw_rectangle", "region": _CODE_BG,
                "points": [(0.51, 0.21), (0.95, 0.78)],
                "fill": "#F8FAFC", "color": PANEL_BORDER, "stroke_width": 1.2,
                "t0": 0.0, "t1": 0.05,
            }),
        ],
    )
    for index, line in enumerate(lines):
        b.add_event(
            segment_id=segment_id, start=start, end=end,
            objective="Code line",
            visual_type="code", key_terms=terms, excerpt=line,
            actions=[(
                f"code{index}",
                {
                    "kind": "write_equation", "text": line, "region": _CODE,
                    "t0": 0.08 + index * 0.12, "t1": 0.18 + index * 0.12,
                    "language": "code", "handwriting_mode": "code",
                    "semantic_role": "code",
                },
            )],
        )
    _rect(b, "", segment_id, "code-out", (0.53, 0.64, 0.93, 0.72), start=start, end=end, t0=0.52, t1=0.66, fill=LIGHT_GREEN, color=GREEN, label="Output: prediction / score", stroke=1.4)
    _rect(b, "", segment_id, "code-highlight", (0.52, 0.31, 0.94, 0.39), start=start, end=end, t0=0.60, t1=0.82, fill=None, color=AMBER, stroke=2.0)


def _split(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    include_validation: bool = True,
) -> None:
    lowered = excerpt.casefold()
    if "cross-validation" in lowered or "fold" in lowered or "فولد" in lowered:
        labels = ("Fold 1", "Fold 2", "Fold 3", "Fold 4")
        widths = (0.10, 0.10, 0.10, 0.10)
        colors = (LIGHT_BLUE, LIGHT_GREEN, LIGHT_AMBER, LIGHT_BLUE)
    elif include_validation:
        labels = ("Training", "Validation", "Test")
        widths = (0.20, 0.10, 0.10)
        colors = (LIGHT_BLUE, LIGHT_AMBER, LIGHT_GREEN)
    else:
        labels = ("Training", "Test")
        widths = (0.24, 0.14)
        colors = (LIGHT_BLUE, LIGHT_GREEN)
    x = 0.54
    for index, (label, width, fill) in enumerate(zip(labels, widths, colors)):
        _rect(b, "", segment_id, f"split{index}", (x, 0.32, x + width, 0.46), start=start, end=end, t0=0.04 + index * 0.10, t1=0.16 + index * 0.10, fill=fill, color=SLATE, label=label, stroke=1.4)
        x += width + 0.012
    _line(b, "", segment_id, "split-line", ((0.54, 0.53), (0.94, 0.53)), start=start, end=end, t0=0.48, t1=0.58, color=SLATE, stroke=1.5)
    _rect(b, "", segment_id, "split-fit", (0.54, 0.57, 0.72, 0.65), start=start, end=end, t0=0.52, t1=0.64, fill=LIGHT_BLUE, color=BLUE, label="Fit", stroke=1.2)
    _rect(b, "", segment_id, "split-choose", (0.74, 0.57, 0.94, 0.65), start=start, end=end, t0=0.58, t1=0.70, fill=LIGHT_AMBER, color=AMBER, label="Choose" if include_validation else "Evaluate", stroke=1.2)
    _rect(b, "", segment_id, "split-once", (0.54, 0.68, 0.78, 0.76), start=start, end=end, t0=0.66, t1=0.78, fill=LIGHT_GREEN, color=GREEN, label="Test once", stroke=1.2)


def _decision(b: _Builder, segment_id: str, start: float, end: float, excerpt: str, terms: tuple[str, ...]) -> None:
    _rect(b, "", segment_id, "dec-q", (0.60, 0.22, 0.90, 0.31), start=start, end=end, t0=0.02, t1=0.14, fill=LIGHT_BLUE, color=BLUE, label="What feedback is available?", stroke=1.6)
    branches = (
        ("Labels", "Supervised", 0.36, LIGHT_GREEN, GREEN),
        ("No labels", "Unsupervised", 0.52, LIGHT_AMBER, AMBER),
        ("Rewards", "Reinforcement", 0.68, LIGHT_RED, RED),
    )
    for index, (left, right, y, fill, color) in enumerate(branches):
        _line(b, "", segment_id, f"dec-a{index}", ((0.68, 0.31), (0.68, y - 0.02)), start=start, end=end, t0=0.10 + index * 0.10, t1=0.18 + index * 0.10, kind="draw_arrow", color=SLATE, stroke=1.8)
        _rect(b, "", segment_id, f"dec-l{index}", (0.54, y, 0.66, y + 0.075), start=start, end=end, t0=0.16 + index * 0.10, t1=0.26 + index * 0.10, fill="#FFFFFF", color=SLATE, label=left, stroke=1.2)
        _rect(b, "", segment_id, f"dec-r{index}", (0.72, y, 0.94, y + 0.075), start=start, end=end, t0=0.20 + index * 0.10, t1=0.30 + index * 0.10, fill=fill, color=color, label=right, stroke=1.6)
        _line(b, "", segment_id, f"dec-b{index}", ((0.66, y + 0.037), (0.72, y + 0.037)), start=start, end=end, t0=0.24 + index * 0.10, t1=0.30 + index * 0.10, color=SLATE, stroke=1.4)


def _metrics(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    mae_only: bool = False,
) -> None:
    _line(b, "", segment_id, "met-x", ((0.56, 0.66), (0.94, 0.66)), start=start, end=end, t0=0.02, t1=0.10, color=SLATE, stroke=1.8)
    _line(b, "", segment_id, "met-y", ((0.56, 0.66), (0.56, 0.24)), start=start, end=end, t0=0.04, t1=0.12, color=SLATE, stroke=1.8)
    _rect(b, "", segment_id, "met-score", (0.52, 0.23, 0.59, 0.29), start=start, end=end, t0=0.12, t1=0.22, fill="#FFFFFF", color=SLATE, label="Score", stroke=1.0)
    lowered = excerpt.casefold()
    if mae_only:
        labels = ("MAE",)
        heights = (0.26,)
        values = ("2.1",)
    elif all(
        term in lowered
        for term in ("mean absolute", "mean squared", "root mean squared")
    ):
        labels = ("MAE", "MSE", "RMSE")
        heights = (0.20, 0.30, 0.24)
        values = ("2.1", "5.3", "2.3")
    elif "f1" in lowered:
        labels = ("Precision", "Recall", "F1")
        heights = (0.24, 0.20, 0.28)
        values = ("0.75", "0.60", "0.67")
    elif any(term in lowered for term in ("mae", "rmse", "mse", "absolute error", "squared error")):
        labels = ("MAE", "RMSE")
        heights = (0.20, 0.29)
        values = ("2.1", "3.4")
    else:
        labels = ("Accuracy", "Precision", "Recall")
        heights = (0.34, 0.24, 0.20)
        values = ("0.92", "0.81", "0.74")
    positions = (
        (0.69,)
        if len(labels) == 1
        else tuple(0.61 + index * 0.10 for index in range(len(labels)))
    )
    for index, (label, height, value, x) in enumerate(
        zip(labels, heights, values, positions)
    ):
        _rect(b, "", segment_id, f"bar{index}", (x, 0.66 - height, x + 0.06, 0.66), start=start, end=end, t0=0.12 + index * 0.12, t1=0.24 + index * 0.12, fill=LIGHT_BLUE, color=BLUE, label=None, stroke=1.4)
        _rect(b, "", segment_id, f"barval{index}", (x, 0.625 - height, x + 0.06, 0.665 - height), start=start, end=end, t0=0.18 + index * 0.12, t1=0.28 + index * 0.12, fill="#FFFFFF", color=BLUE, label=value, stroke=1.0)
        _rect(b, "", segment_id, f"barlbl{index}", (x - 0.01, 0.69, x + 0.085, 0.75), start=start, end=end, t0=0.20 + index * 0.12, t1=0.30 + index * 0.12, fill="#FFFFFF", color=SLATE, label=label, stroke=1.0)


def _training_loop(b: _Builder, segment_id: str, start: float, end: float, excerpt: str, terms: tuple[str, ...]) -> None:
    steps = (
        ("Mini-batch input", 0.24, LIGHT_BLUE, BLUE),
        ("Forward pass", 0.35, LIGHT_BLUE, BLUE),
        ("Loss", 0.46, LIGHT_AMBER, AMBER),
        ("Backprop gradient", 0.57, LIGHT_RED, RED),
        ("Update weights", 0.68, LIGHT_GREEN, GREEN),
    )
    for index, (label, y, fill, color) in enumerate(steps):
        _rect(b, "", segment_id, f"loop{index}", (0.55, y, 0.83, y + 0.075), start=start, end=end, t0=0.03 + index * 0.10, t1=0.14 + index * 0.10, fill=fill, color=color, label=label, stroke=1.6)
        if index:
            _line(b, "", segment_id, f"looparr{index}", ((0.69, y - 0.028), (0.69, y - 0.002)), start=start, end=end, t0=0.08 + index * 0.10, t1=0.14 + index * 0.10, kind="draw_arrow", color=SLATE, stroke=1.8)
    _line(b, "", segment_id, "loop-back", ((0.85, 0.72), (0.88, 0.72), (0.88, 0.39), (0.85, 0.39)), start=start, end=end, t0=0.58, t1=0.78, kind="draw_arrow", color=GREEN, stroke=2.2)
    _rect(b, "", segment_id, "loop-repeat", (0.83, 0.50, 0.95, 0.57), start=start, end=end, t0=0.72, t1=0.84, fill="#FFFFFF", color=GREEN, label="repeat", stroke=1.0)


def _capacity(b: _Builder, segment_id: str, start: float, end: float, excerpt: str, terms: tuple[str, ...]) -> None:
    _line(b, "", segment_id, "cap-x", ((0.56, 0.62), (0.94, 0.62)), start=start, end=end, t0=0.02, t1=0.10, color=SLATE, stroke=1.8)
    _line(b, "", segment_id, "cap-y", ((0.56, 0.62), (0.56, 0.24)), start=start, end=end, t0=0.05, t1=0.13, color=SLATE, stroke=1.8)
    _rect(b, "", segment_id, "cap-x-lbl", (0.78, 0.64, 0.94, 0.70), start=start, end=end, t0=0.14, t1=0.24, fill="#FFFFFF", color=SLATE, label="Complexity", stroke=1.0)
    _rect(b, "", segment_id, "cap-y-lbl", (0.52, 0.23, 0.59, 0.29), start=start, end=end, t0=0.16, t1=0.26, fill="#FFFFFF", color=SLATE, label="Error", stroke=1.0)
    train = [(0.58, 0.30), (0.66, 0.38), (0.76, 0.48), (0.86, 0.55), (0.93, 0.58)]
    valid = [(0.58, 0.57), (0.66, 0.47), (0.76, 0.37), (0.86, 0.33), (0.93, 0.29)]
    _line(b, "", segment_id, "cap-train", train, start=start, end=end, t0=0.16, t1=0.44, color=BLUE, stroke=2.6)
    _line(b, "", segment_id, "cap-valid", valid, start=start, end=end, t0=0.36, t1=0.64, color=RED, stroke=2.6)
    _line(b, "", segment_id, "cap-under", ((0.62, 0.24), (0.62, 0.62)), start=start, end=end, t0=0.48, t1=0.56, color=AMBER, stroke=1.2)
    _line(b, "", segment_id, "cap-over", ((0.84, 0.24), (0.84, 0.62)), start=start, end=end, t0=0.54, t1=0.62, color=AMBER, stroke=1.2)
    _rect(b, "", segment_id, "cap-under-lbl", (0.57, 0.66, 0.70, 0.73), start=start, end=end, t0=0.58, t1=0.70, fill=LIGHT_AMBER, color=AMBER, label="Underfit", stroke=1.0)
    _rect(b, "", segment_id, "cap-good-lbl", (0.71, 0.66, 0.81, 0.73), start=start, end=end, t0=0.64, t1=0.76, fill=LIGHT_GREEN, color=GREEN, label="Good", stroke=1.0)
    _rect(b, "", segment_id, "cap-over-lbl", (0.82, 0.66, 0.93, 0.73), start=start, end=end, t0=0.70, t1=0.82, fill=LIGHT_RED, color=RED, label="Overfit", stroke=1.0)
    _rect(b, "", segment_id, "cap-train-lbl", (0.86, 0.49, 0.94, 0.55), start=start, end=end, t0=0.46, t1=0.56, fill="#FFFFFF", color=BLUE, label="Train", stroke=1.0)
    _rect(b, "", segment_id, "cap-valid-lbl", (0.86, 0.25, 0.94, 0.31), start=start, end=end, t0=0.66, t1=0.76, fill="#FFFFFF", color=RED, label="Valid", stroke=1.0)


def _error_analysis(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    language: str = "en",
) -> None:
    """Actual-vs-predicted scatter with residuals for the worst rows."""
    _line(
        b, "", segment_id, "err-xaxis", [(0.56, 0.640), (0.94, 0.640)],
        start=start, end=end, t0=0.01, t1=0.08, color=SLATE, stroke=1.8,
    )
    _line(
        b, "", segment_id, "err-yaxis", [(0.56, 0.640), (0.56, 0.240)],
        start=start, end=end, t0=0.03, t1=0.10, color=SLATE, stroke=1.8,
    )
    _rect(
        b, "", segment_id, "err-xlabel", (0.780, 0.655, 0.940, 0.705),
        start=start, end=end, t0=0.08, t1=0.14,
        fill="#FFFFFF", color=SLATE,
        label=_msg(language, "predicted price", "السعر المتوقع"), stroke=1.0,
    )
    _rect(
        b, "", segment_id, "err-ylabel", (0.508, 0.240, 0.610, 0.290),
        start=start, end=end, t0=0.10, t1=0.16,
        fill="#FFFFFF", color=SLATE,
        label=_msg(language, "actual price", "السعر الفعلي"), stroke=1.0,
    )
    _line(
        b, "", segment_id, "err-perfect", [(0.58, 0.620), (0.92, 0.280)],
        start=start, end=end, t0=0.14, t1=0.30,
        color=PANEL_BORDER, stroke=1.6,
    )
    points = (
        (0.600, 0.590), (0.640, 0.555), (0.680, 0.525),
        (0.720, 0.500), (0.760, 0.465), (0.800, 0.435),
        (0.840, 0.405), (0.880, 0.360),
    )
    for index, (x, y) in enumerate(points):
        _circle(
            b, "", segment_id, f"err-point{index}", (x, y), 0.007,
            start=start, end=end, t0=0.18 + index * 0.02, t1=0.24 + index * 0.02,
            color=BLUE, stroke=1.6,
        )
    for index, (x, y, label, box) in enumerate(
        (
            (0.660, 0.400, _msg(language, "small apartment", "شقة صغيرة"), (0.575, 0.335, 0.720, 0.380)),
            (0.830, 0.555, _msg(language, "renovated house", "بيت مجدد"), (0.780, 0.570, 0.930, 0.615)),
        )
    ):
        _circle(
            b, "", segment_id, f"err-outlier{index}", (x, y), 0.010,
            start=start, end=end, t0=0.38 + index * 0.08, t1=0.44 + index * 0.08,
            color=RED, stroke=2.2,
        )
        _line(
            b, "", segment_id, f"err-residual{index}",
            [(x, y), (x, 0.620 - (x - 0.58) * 1.0)],
            start=start, end=end, t0=0.44 + index * 0.08, t1=0.52 + index * 0.08,
            color=RED, stroke=1.6,
        )
        _rect(
            b, "", segment_id, f"err-label{index}", box,
            start=start, end=end, t0=0.50 + index * 0.08, t1=0.58 + index * 0.08,
            fill="#FFFFFF", color=RED, label=label, stroke=1.0,
        )
    _rect(
        b, "", segment_id, "err-note", (0.585, 0.720, 0.940, 0.780),
        start=start, end=end, t0=0.64, t1=0.74,
        fill=LIGHT_AMBER, color=AMBER,
        label=_msg(
            language,
            "inspect the worst rows, not only the average",
            "افحص أسوأ الصفوف، مش المتوسط بس",
        ),
        stroke=1.0,
    )


def _data_quality(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    language: str = "en",
) -> None:
    """Turn a large error into three inspectable causes."""
    _rect(
        b, "", segment_id, "dq-question", (0.535, 0.235, 0.680, 0.315),
        start=start, end=end, t0=0.02, t1=0.12,
        fill=LIGHT_BLUE, color=BLUE,
        label=_msg(language, "Why is the error large?", "ليه الخطأ كبير؟"), stroke=1.4,
    )
    _rect(
        b, "", segment_id, "dq-error", (0.545, 0.355, 0.670, 0.445),
        start=start, end=end, t0=0.10, t1=0.20,
        fill=LIGHT_RED, color=RED,
        label=_msg(language, "large error", "خطأ كبير"), stroke=1.8,
    )
    causes = (
        ("feature", 0.235, _msg(language, "missing feature", "ميزة ناقصة"), AMBER, LIGHT_AMBER),
        ("data", 0.390, _msg(language, "data problem", "مشكلة بيانات"), AMBER, LIGHT_AMBER),
        ("label", 0.545, _msg(language, "label issue", "مشكلة تسمية"), RED, LIGHT_RED),
    )
    for index, (suffix, y, label, color, fill) in enumerate(causes):
        _rect(
            b, "", segment_id, f"dq-{suffix}", (0.720, y, 0.940, y + 0.110),
            start=start, end=end, t0=0.24 + index * 0.10, t1=0.34 + index * 0.10,
            fill=fill, color=color, label=label, stroke=1.6,
        )
        _line(
            b, "", segment_id, f"dq-arrow-{suffix}",
            [(0.670, 0.400), (0.716, y + 0.055)],
            start=start, end=end, t0=0.20 + index * 0.10, t1=0.28 + index * 0.10,
            kind="draw_arrow", color=color, stroke=1.8,
        )
    _rect(
        b, "", segment_id, "dq-note", (0.535, 0.720, 0.940, 0.785),
        start=start, end=end, t0=0.58, t1=0.70,
        fill="#FFFFFF", color=SLATE,
        label=_msg(
            language,
            "inspect the worst rows to find the cause",
            "افحص أسوأ الصفوف عشان تعرف السبب",
        ),
        stroke=1.0,
    )


def _subgroup_gap(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    language: str = "en",
) -> None:
    """A chart showing that an overall score can hide a weak subgroup."""
    _line(
        b, "", segment_id, "sub-xaxis", [(0.56, 0.640), (0.94, 0.640)],
        start=start, end=end, t0=0.01, t1=0.08, color=SLATE, stroke=1.8,
    )
    _line(
        b, "", segment_id, "sub-yaxis", [(0.56, 0.640), (0.56, 0.240)],
        start=start, end=end, t0=0.03, t1=0.10, color=SLATE, stroke=1.8,
    )
    _rect(
        b, "", segment_id, "sub-ylabel", (0.508, 0.240, 0.610, 0.290),
        start=start, end=end, t0=0.08, t1=0.14,
        fill="#FFFFFF", color=SLATE,
        label=_msg(language, "score", "النتيجة"), stroke=1.0,
    )
    bars = (
        ("overall", 0.600, 0.400, "0.92", BLUE, LIGHT_BLUE, 0.19),
        ("group-a", 0.720, 0.240, "0.55", RED, LIGHT_RED, 0.35),
        ("group-b", 0.840, 0.160, "0.38", AMBER, LIGHT_AMBER, 0.44),
    )
    for index, (suffix, x, height, value, color, fill, value_y) in enumerate(bars):
        _rect(
            b, "", segment_id, f"sub-bar-{suffix}", (x, 0.640 - height, x + 0.080, 0.640),
            start=start, end=end, t0=0.14 + index * 0.08, t1=0.22 + index * 0.08,
            fill=fill, color=color, label=None, stroke=1.6,
        )
        _rect(
            b, "", segment_id, f"sub-value-{suffix}", (x, value_y, x + 0.080, value_y + 0.045),
            start=start, end=end, t0=0.20 + index * 0.08, t1=0.28 + index * 0.08,
            fill="#FFFFFF", color=color, label=value, stroke=0.8,
        )
    labels = (
        (_msg(language, "Overall", "الكل"), (0.580, 0.655, 0.700, 0.705)),
        (_msg(language, "Subgroup A", "مجموعة A"), (0.700, 0.655, 0.820, 0.705)),
        (_msg(language, "Subgroup B", "مجموعة B"), (0.820, 0.655, 0.940, 0.705)),
    )
    for index, (label, box) in enumerate(labels):
        _rect(
            b, "", segment_id, f"sub-label{index}", box,
            start=start, end=end, t0=0.34 + index * 0.04, t1=0.40 + index * 0.04,
            fill="#FFFFFF", color=SLATE, label=label, stroke=1.0,
        )
    _rect(
        b, "", segment_id, "sub-note", (0.580, 0.735, 0.940, 0.795),
        start=start, end=end, t0=0.50, t1=0.62,
        fill=LIGHT_RED, color=RED,
        label=_msg(
            language,
            "an average can hide a weak subgroup",
            "المتوسط ممكن يخفي مجموعة ضعيفة",
        ),
        stroke=1.2,
    )


def _calibration(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    language: str = "en",
) -> None:
    """A reliability diagram: predicted probability versus observed frequency."""
    _line(
        b, "", segment_id, "cal-xaxis", [(0.56, 0.640), (0.94, 0.640)],
        start=start, end=end, t0=0.01, t1=0.08, color=SLATE, stroke=1.8,
    )
    _line(
        b, "", segment_id, "cal-yaxis", [(0.56, 0.640), (0.56, 0.250)],
        start=start, end=end, t0=0.03, t1=0.10, color=SLATE, stroke=1.8,
    )
    _rect(
        b, "", segment_id, "cal-xlabel", (0.800, 0.648, 0.940, 0.710),
        start=start, end=end, t0=0.08, t1=0.14,
        fill="#FFFFFF", color=SLATE,
        label=_msg(language, "Predicted", "المتوقع"), stroke=1.0,
    )
    _rect(
        b, "", segment_id, "cal-ylabel", (0.500, 0.260, 0.610, 0.325),
        start=start, end=end, t0=0.10, t1=0.16,
        fill="#FFFFFF", color=SLATE,
        label=_msg(language, "Observed", "الملاحظ"), stroke=1.0,
    )
    for index in range(5):
        x0 = 0.585 + index * 0.070
        y0 = 0.605 - index * 0.055
        _line(
            b, "", segment_id, f"cal-diag{index}",
            [(x0, y0), (x0 + 0.040, y0 - 0.031)],
            start=start, end=end, t0=0.16 + index * 0.02, t1=0.24 + index * 0.02,
            color=PANEL_BORDER, stroke=2.0,
        )
    bars = (
        (0.600, 0.080), (0.670, 0.130), (0.740, 0.185),
        (0.810, 0.215), (0.880, 0.170),
    )
    for index, (x, height) in enumerate(bars):
        _rect(
            b, "", segment_id, f"cal-bar{index}",
            (x, 0.640 - height, x + 0.050, 0.640),
            start=start, end=end, t0=0.02 + index * 0.04, t1=0.10 + index * 0.04,
            fill=LIGHT_BLUE if index < 3 else LIGHT_AMBER,
            color=BLUE if index < 3 else AMBER, label=None, stroke=1.2,
        )
        _circle(
            b, "", segment_id, f"cal-point{index}", (x + 0.025, 0.640 - height - 0.010),
            0.006, start=start, end=end, t0=0.06 + index * 0.04, t1=0.12 + index * 0.04,
            color=AMBER,
        )
    _rect(
        b, "", segment_id, "cal-perfect", (0.790, 0.260, 0.930, 0.305),
        start=start, end=end, t0=0.22, t1=0.30,
        fill="#FFFFFF", color=PANEL_BORDER,
        label=_msg(language, "perfect", "مثالي"), stroke=1.0,
    )
    _rect(
        b, "", segment_id, "cal-highlight", (0.800, 0.420, 0.938, 0.640),
        start=start, end=end, t0=0.66, t1=0.74,
        fill=None, color=RED, label=None, stroke=2.2,
    )
    _line(
        b, "", segment_id, "cal-gap",
        [(0.905, 0.455), (0.905, 0.320)],
        start=start, end=end, t0=0.76, t1=0.84,
        kind="draw_arrow", color=RED, stroke=2.0,
    )
    _rect(
        b, "", segment_id, "cal-gap-label", (0.845, 0.328, 0.935, 0.383),
        start=start, end=end, t0=0.82, t1=0.90,
        fill="#FFFFFF", color=RED,
        label=_msg(language, "gap", "فرق"), stroke=1.0,
    )
    _rect(
        b, "", segment_id, "cal-callout", (0.600, 0.718, 0.940, 0.773),
        start=start, end=end, t0=0.32, t1=0.42,
        fill=LIGHT_GREEN, color=GREEN,
        label=_msg(language, "0.9 = about 90%", "0.9 = حوالي 90%"), stroke=1.2,
    )
    _rect(
        b, "", segment_id, "cal-note", (0.600, 0.782, 0.940, 0.837),
        start=start, end=end, t0=0.44, t1=0.54,
        fill="#FFFFFF", color=SLATE,
        label=_msg(
            language,
            "ranking can be good; calibration can still be off",
            "الترتيب ممكن يكون كويس والمعايرة لأ",
        ),
        stroke=1.0,
    )


def _concept(b: _Builder, segment_id: str, start: float, end: float, excerpt: str, terms: tuple[str, ...]) -> None:
    _rect(b, "", segment_id, "card", (0.56, 0.24, 0.90, 0.62), start=start, end=end, t0=0.02, t1=0.14, fill=LIGHT_BLUE, color=BLUE, label=None)
    variant = sum(ord(char) for char in excerpt[:80]) % 3
    if variant == 1:
        # Document / example card.
        _rect(b, "", segment_id, "doc", (0.59, 0.29, 0.76, 0.48), start=start, end=end, t0=0.10, t1=0.24, fill="#FFFFFF", color=SLATE, label=None, stroke=1.6)
        for index, y in enumerate((0.33, 0.37, 0.41, 0.45)):
            _line(b, "", segment_id, f"docline{index}", ((0.61, y), (0.74, y)), start=start, end=end, t0=0.22 + index * 0.03, t1=0.30 + index * 0.03, color=SLATE, stroke=1.4)
        _circle(b, "", segment_id, "docmark", (0.73, 0.33), 0.018, start=start, end=end, t0=0.34, t1=0.42, color=GREEN, fill=LIGHT_GREEN)
    elif variant == 2:
        # Process / gear card.
        _circle(b, "", segment_id, "gear", (0.66, 0.36), 0.035, start=start, end=end, t0=0.10, t1=0.22, color=BLUE, fill=LIGHT_BLUE)
        for index, angle in enumerate((0, 60, 120, 180, 240, 300)):
            dx = 0.052 * math.cos(math.radians(angle))
            dy = 0.052 * math.sin(math.radians(angle))
            _line(b, "", segment_id, f"tooth{index}", ((0.66 + dx, 0.36 + dy), (0.66 + dx * 1.25, 0.36 + dy * 1.25)), start=start, end=end, t0=0.20 + index * 0.02, t1=0.28 + index * 0.02, color=BLUE, stroke=2.0)
    else:
        # Lightbulb card.
        _circle(b, "", segment_id, "idea", (0.63, 0.36), 0.035, start=start, end=end, t0=0.12, t1=0.26, color=AMBER, fill=LIGHT_AMBER)
        for index, angle in enumerate((0, 45, 90, 135, 180, 225, 270, 315)):
            dx = 0.055 * math.cos(math.radians(angle))
            dy = 0.055 * math.sin(math.radians(angle))
            _line(b, "", segment_id, f"ray{index}", ((0.63 + dx * 0.8, 0.36 + dy * 0.8), (0.63 + dx, 0.36 + dy)), start=start, end=end, t0=0.22 + index * 0.01, t1=0.32 + index * 0.01, color=AMBER, stroke=1.8)
    stopwords = {
        "a", "an", "the", "this", "that", "these", "those", "it", "its",
        "is", "are", "was", "were", "and", "or", "in", "on", "of", "to",
        "for", "with", "as", "by", "from", "we", "you", "they", "be",
        "في", "من", "على", "عن", "إلى", "الـ", "ده", "دي", "هو", "هي",
    }
    candidate_terms = [
        term
        for term in terms
        if term.casefold() not in stopwords and len(term.strip()) > 2
    ]
    label = (
        candidate_terms[0].replace("_", " ")
        if candidate_terms
        else _short_point(excerpt, 30)
    )[:32]
    description = _short_point(excerpt, 42)
    _rect(b, "", segment_id, "desc", (0.57, 0.47, 0.89, 0.55), start=start, end=end, t0=0.34, t1=0.48, fill="#FFFFFF", color=SLATE, label=description, stroke=1.0)
    _rect(b, "", segment_id, "term", (0.57, 0.57, 0.89, 0.64), start=start, end=end, t0=0.42, t1=0.54, fill=LIGHT_AMBER if variant != 1 else LIGHT_GREEN, color=AMBER if variant != 1 else GREEN, label=label, stroke=1.2)


def _summary(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    labels: Sequence[str] | None = None,
) -> None:
    _rect(b, "", segment_id, "sum-bg", (0.54, 0.22, 0.94, 0.72), start=start, end=end, t0=0.02, t1=0.10, fill=LIGHT_GREEN, color=GREEN, label=None)
    labels = (
        list(labels)[:3]
        if labels
        else list(dict.fromkeys([*terms, "Data", "Model", "Evaluate"]))[:3]
    )
    for index, label in enumerate(labels):
        y = 0.30 + index * 0.13
        _line(b, "", segment_id, f"check{index}", ((0.58, y + 0.025), (0.60, y + 0.065), (0.65, y - 0.015)), start=start, end=end, t0=0.16 + index * 0.12, t1=0.30 + index * 0.12, color=GREEN, stroke=3.0)
        _rect(b, "", segment_id, f"sumlbl{index}", (0.67, y - 0.02, 0.91, y + 0.06), start=start, end=end, t0=0.20 + index * 0.12, t1=0.34 + index * 0.12, fill="#FFFFFF", color=GREEN, label=label, stroke=1.0)


def _emphasis(b: _Builder, segment_id: str, start: float, end: float, excerpt: str, terms: tuple[str, ...]) -> None:
    color = RED if any(term in excerpt.casefold() for term in ("warning", "danger", "overfit", "leak", "خطأ", "تحذير")) else AMBER
    fill = LIGHT_RED if color == RED else LIGHT_AMBER
    _rect(b, "", segment_id, "focus", (0.56, 0.26, 0.92, 0.62), start=start, end=end, t0=0.02, t1=0.12, fill=fill, color=color, label=None, stroke=3.0)
    _line(b, "", segment_id, "focus-arrow", ((0.60, 0.68), (0.60, 0.58)), start=start, end=end, t0=0.18, t1=0.30, kind="draw_arrow", color=color, stroke=2.6)
    label = (terms[0] if terms else "Important").replace("_", " ")[:35]
    _rect(b, "", segment_id, "focus-label", (0.64, 0.44, 0.88, 0.53), start=start, end=end, t0=0.32, t1=0.48, fill="#FFFFFF", color=color, label=label, stroke=1.2)


def _is_arabic(language: str) -> bool:
    return language.startswith("ar")


def _short_complete_statement(text: str, limit: int = 140) -> str:
    """Choose a complete short clause for a compact card, never an ellipsis."""
    text = " ".join((text or "").split())
    if not text:
        return ""
    if len(text) <= limit:
        return text.rstrip(".") + "." if not text.endswith((".", "!", "?", "؟")) else text
    sentences = [part.strip() for part in _SENTENCE_RE.split(text) if part.strip()]
    first = sentences[0] if sentences else text
    if len(first) <= limit:
        return first if first.endswith((".", "!", "?", "؟")) else first + "."
    for separator in (": ", "; ", " — ", " – ", ", ", "، "):
        if separator in first:
            clause = first.split(separator, 1)[0].strip()
            if 35 <= len(clause) <= limit:
                return clause.rstrip(",;:،") + "."
    words = first.split()
    chosen: list[str] = []
    for word in words:
        if len(" ".join([*chosen, word])) > limit:
            break
        chosen.append(word)
    return " ".join(chosen).rstrip(",;:،") + "." if chosen else first[:limit].rstrip() + "."


def _compact_tag(text: str, limit: int = 26) -> str:
    text = " ".join((text or "").replace("_", " ").split())
    if len(text) <= limit:
        return text
    words = text.split()
    chosen: list[str] = []
    for word in words:
        candidate = " ".join([*chosen, word])
        if len(candidate) > limit:
            break
        chosen.append(word)
    return " ".join(chosen) or text[:limit]


def _premium_concept(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    language: str,
) -> None:
    arabic = _is_arabic(language)
    _rect(
        b, "", segment_id, "pc-idea-chip", (0.515, 0.225, 0.655, 0.270),
        start=start, end=end, t0=0.01, t1=0.08,
        fill=LIGHT_BLUE, color=BLUE,
        label=_msg(language, "CORE IDEA", "الفكرة الأساسية"), stroke=1.0,
    )
    labels = (
        (_msg(language, "Data", "البيانات"), BLUE, LIGHT_BLUE),
        (_msg(language, "Model", "الموديل"), AMBER, LIGHT_AMBER),
        (_msg(language, "Output", "المخرجات"), GREEN, LIGHT_GREEN),
    )
    xs = (0.515, 0.695, 0.875)
    for index, ((label, color, fill), x) in enumerate(zip(labels, xs)):
        _rect(
            b, "", segment_id, f"pc-node{index}", (x, 0.300, x + 0.075, 0.355),
            start=start, end=end, t0=0.08 + index * 0.06, t1=0.18 + index * 0.06,
            fill=fill, color=color, label=label, stroke=1.4,
        )
        if index < 2:
            _line(
                b, "", segment_id, f"pc-arrow{index}",
                ((x + 0.077, 0.328), (xs[index + 1] - 0.006, 0.328)),
                start=start, end=end, t0=0.18 + index * 0.08, t1=0.28 + index * 0.08,
                kind="draw_arrow", color=SLATE, stroke=1.6,
            )
    _rect(
        b, "", segment_id, "pc-insight", (0.515, 0.390, 0.945, 0.700),
        start=start, end=end, t0=0.26, t1=0.38,
        fill="#FFFFFF", color=BLUE, label=None, stroke=2.0,
    )
    _rect(
        b, "", segment_id, "pc-insight-bar", (0.515, 0.390, 0.525, 0.700),
        start=start, end=end, t0=0.30, t1=0.40,
        fill=BLUE, color=BLUE, label=None, stroke=0.5,
    )
    _rect(
        b, "", segment_id, "pc-insight-text", (0.535, 0.405, 0.930, 0.685),
        start=start, end=end, t0=0.34, t1=0.48,
        fill="#FFFFFF", color="#FFFFFF",
        label=_short_complete_statement(excerpt, 150), stroke=0.5,
    )
    tags = [_compact_tag(term) for term in terms if term.strip()][:3]
    if not tags:
        tags = [_msg(language, "pattern", "نمط"), _msg(language, "evidence", "دليل"), _msg(language, "decision", "قرار")]
    for index, tag in enumerate(tags):
        x = 0.515 + index * 0.145
        _rect(
            b, "", segment_id, f"pc-tag{index}", (x, 0.725, x + 0.130, 0.775),
            start=start, end=end, t0=0.52 + index * 0.06, t1=0.64 + index * 0.06,
            fill=LIGHT_BLUE if index == 0 else "#FFFFFF", color=BLUE if index == 0 else PANEL_BORDER,
            label=tag, stroke=1.0,
        )
    _rect(
        b, "", segment_id, "pc-footer", (0.515, 0.792, 0.945, 0.835),
        start=start, end=end, t0=0.68, t1=0.80,
        fill=LIGHT_AMBER, color=AMBER,
        label=_msg(language, "Ask: what decision does this idea support?", "اسأل: الفكرة دي بتدعم أنهي قرار؟"),
        stroke=1.0,
    )


def _premium_house(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    language: str,
    show_prediction: bool,
) -> None:
    card_bottom = 0.545 if show_prediction else 0.700
    _rect(b, "", segment_id, "ph-card", (0.505, 0.220, 0.735, card_bottom), start=start, end=end, t0=0.01, t1=0.08, fill="#FFFFFF", color=SLATE, label=None, stroke=1.6)
    _rect(b, "", segment_id, "ph-head", (0.505, 0.220, 0.735, 0.282), start=start, end=end, t0=0.05, t1=0.12, fill=LIGHT_BLUE, color=SLATE, label=_msg(language, "Property", "العقار"), stroke=1.2)
    _rect(b, "", segment_id, "ph-body", (0.550, 0.385, 0.675, 0.520), start=start, end=end, t0=0.10, t1=0.18, fill="#FFFFFF", color=SLATE, label=None, stroke=1.8)
    _line(b, "", segment_id, "ph-roof", [(0.540, 0.385), (0.612, 0.305), (0.685, 0.385), (0.540, 0.385)], start=start, end=end, t0=0.14, t1=0.24, color=RED, kind="draw_path", stroke=3.0)
    _rect(b, "", segment_id, "ph-door", (0.604, 0.455, 0.632, 0.520), start=start, end=end, t0=0.20, t1=0.26, fill=LIGHT_AMBER, color=AMBER, label=None, stroke=1.2)
    for index, x in enumerate((0.566, 0.640)):
        _rect(b, "", segment_id, f"ph-window{index}", (x, 0.425, x + 0.022, 0.458), start=start, end=end, t0=0.24 + index * 0.03, t1=0.30 + index * 0.03, fill=LIGHT_BLUE, color=BLUE, label=None, stroke=1.0)
    _rect(b, "", segment_id, "ph-chimney", (0.650, 0.325, 0.668, 0.380), start=start, end=end, t0=0.28, t1=0.34, fill=LIGHT_RED, color=RED, label=None, stroke=1.0)
    _line(b, "", segment_id, "ph-ground", [(0.532, 0.538), (0.706, 0.538)], start=start, end=end, t0=0.30, t1=0.38, color=GREEN, stroke=2.0)
    _line(b, "", segment_id, "ph-tree-trunk", [(0.700, 0.475), (0.700, 0.534)], start=start, end=end, t0=0.34, t1=0.40, color=SLATE, stroke=1.8)
    _circle(b, "", segment_id, "ph-tree-crown", (0.705, 0.462), 0.016, start=start, end=end, t0=0.36, t1=0.42, color=GREEN)
    attributes = (
        ("size", 0.300, _msg(language, "Size 120 m²", "المساحة 120 م²")),
        ("age", 0.380, _msg(language, "Age 5 yrs", "العمر 5 سنوات")),
        ("rooms", 0.460, _msg(language, "Rooms 3", "الغرف 3")),
    )
    for index, (suffix, y, label) in enumerate(attributes):
        _rect(b, "", segment_id, f"ph-attr-{suffix}", (0.745, y, 0.945, y + 0.058), start=start, end=end, t0=0.24 + index * 0.08, t1=0.32 + index * 0.08, fill=LIGHT_BLUE if index < 2 else LIGHT_AMBER, color=BLUE if index < 2 else AMBER, label=label, stroke=1.0)
        _line(b, "", segment_id, f"ph-attr-{suffix}-tick", [(0.738, y + 0.030), (0.745, y + 0.030)], start=start, end=end, t0=0.30 + index * 0.08, t1=0.34 + index * 0.08, color=SLATE, stroke=1.0)
    if show_prediction:
        _rect(b, "", segment_id, "ph-model", (0.555, 0.585, 0.745, 0.650), start=start, end=end, t0=0.52, t1=0.62, fill=LIGHT_BLUE, color=BLUE, label=_msg(language, "Regression model", "نموذج انحدار"), stroke=1.8)
        _line(b, "", segment_id, "ph-to-model", [(0.620, 0.540), (0.620, 0.582)], start=start, end=end, t0=0.46, t1=0.54, kind="draw_arrow", color=BLUE, stroke=2.0)
        _line(b, "", segment_id, "ph-feature-bracket", [(0.742, 0.270), (0.742, 0.615), (0.748, 0.615)], start=start, end=end, t0=0.46, t1=0.58, kind="draw_path", color=AMBER, stroke=1.4)
        _line(b, "", segment_id, "ph-feature-arrow", [(0.742, 0.615), (0.752, 0.615)], start=start, end=end, t0=0.56, t1=0.62, kind="draw_arrow", color=AMBER, stroke=1.6)
        _line(b, "", segment_id, "ph-model-to-price", [(0.745, 0.617), (0.765, 0.617)], start=start, end=end, t0=0.58, t1=0.64, kind="draw_arrow", color=GREEN, stroke=2.0)
        _rect(b, "", segment_id, "ph-price", (0.765, 0.565, 0.945, 0.700), start=start, end=end, t0=0.60, t1=0.68, fill=LIGHT_GREEN, color=GREEN, label=None, stroke=1.6)
        _rect(b, "", segment_id, "ph-price-head", (0.765, 0.565, 0.945, 0.615), start=start, end=end, t0=0.64, t1=0.70, fill="#FFFFFF", color=GREEN, label=_msg(language, "Predicted price", "السعر المتوقع"), stroke=1.0)
        _rect(b, "", segment_id, "ph-price-value", (0.780, 0.622, 0.930, 0.682), start=start, end=end, t0=0.68, t1=0.76, fill=LIGHT_GREEN, color=GREEN, label="$300k", stroke=1.0)
        _rect(b, "", segment_id, "ph-range", (0.765, 0.720, 0.945, 0.755), start=start, end=end, t0=0.72, t1=0.80, fill="#FFFFFF", color=PANEL_BORDER, label=None, stroke=1.0)
        for index, x in enumerate((0.778, 0.855, 0.932)):
            _line(b, "", segment_id, f"ph-range-tick{index}", [(x, 0.720), (x, 0.755)], start=start, end=end, t0=0.78 + index * 0.02, t1=0.84 + index * 0.02, color=GREEN if index == 1 else SLATE, stroke=2.2 if index == 1 else 1.2)
        _rect(b, "", segment_id, "ph-range-low", (0.748, 0.760, 0.805, 0.803), start=start, end=end, t0=0.82, t1=0.88, fill="#FFFFFF", color=PANEL_BORDER, label="220k", stroke=0.8)
        _rect(b, "", segment_id, "ph-range-pred", (0.817, 0.760, 0.880, 0.803), start=start, end=end, t0=0.84, t1=0.90, fill=LIGHT_GREEN, color=GREEN, label="300k", stroke=1.0)
        _rect(b, "", segment_id, "ph-range-high", (0.890, 0.760, 0.945, 0.803), start=start, end=end, t0=0.86, t1=0.92, fill="#FFFFFF", color=PANEL_BORDER, label="410k", stroke=0.8)
    else:
        _rect(b, "", segment_id, "ph-note-inputs", (0.535, 0.590, 0.730, 0.655), start=start, end=end, t0=0.58, t1=0.70, fill=LIGHT_BLUE, color=BLUE, label=_msg(language, "Inputs = features", "المدخلات = الميزات"), stroke=1.0)
        _rect(b, "", segment_id, "ph-note-label", (0.745, 0.590, 0.945, 0.655), start=start, end=end, t0=0.66, t1=0.78, fill=LIGHT_AMBER, color=AMBER, label=_msg(language, "Answer = label", "الإجابة = التسمية"), stroke=1.0)
        _rect(b, "", segment_id, "ph-note-caption", (0.535, 0.680, 0.945, 0.735), start=start, end=end, t0=0.74, t1=0.86, fill="#FFFFFF", color=PANEL_BORDER, label=_msg(language, "Features map to a price.", "الميزات بتتوصل بسعر."), stroke=1.0)


def _premium_network(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    language: str,
) -> None:
    rtl = language.startswith("ar")
    input_layer = (
        ("input", 0.880, 0.955, _msg(language, "Input", "الإدخال"), BLUE, LIGHT_BLUE)
        if rtl
        else ("input", 0.515, 0.625, _msg(language, "Input", "الإدخال"), BLUE, LIGHT_BLUE)
    )
    hidden_layer = ("hidden", 0.690, 0.815, _msg(language, "Hidden layers", "طبقات مخفية"), AMBER, LIGHT_AMBER)
    output_layer = (
        ("output", 0.515, 0.625, _msg(language, "Output", "المخرجات"), GREEN, LIGHT_GREEN)
        if rtl
        else ("output", 0.880, 0.955, _msg(language, "Output", "المخرجات"), GREEN, LIGHT_GREEN)
    )
    layers = (
        (output_layer, hidden_layer, input_layer)
        if rtl
        else (input_layer, hidden_layer, output_layer)
    )
    for index, (suffix, x0, x1, label, color, fill) in enumerate(layers):
        _rect(
            b, "", segment_id, f"pn-band-{suffix}", (x0, 0.235, x1, 0.650),
            start=start, end=end, t0=0.01 + index * 0.05, t1=0.10 + index * 0.05,
            fill=fill, color=color, label=None, stroke=1.2,
        )
        _rect(
            b, "", segment_id, f"pn-head-{suffix}", (x0, 0.235, x1, 0.285),
            start=start, end=end, t0=0.06 + index * 0.05, t1=0.15 + index * 0.05,
            fill="#FFFFFF", color=color, label=label, stroke=1.0,
        )
    input_x = 0.918 if rtl else 0.570
    output_x = 0.570 if rtl else 0.918
    input_nodes = [(input_x, y) for y in (0.340, 0.410, 0.480, 0.550)]
    hidden_nodes = [(0.752, y) for y in (0.330, 0.400, 0.470, 0.540)]
    output_nodes = [(output_x, y) for y in (0.415, 0.500)]
    for prefix, nodes, color, delay in (
        ("in", input_nodes, BLUE, 0.14),
        ("hid", hidden_nodes, AMBER, 0.22),
        ("out", output_nodes, GREEN, 0.32),
    ):
        for index, (x, y) in enumerate(nodes):
            _circle(
                b, "", segment_id, f"pn-{prefix}{index}", (x, y), 0.012,
                start=start, end=end, t0=delay + index * 0.018, t1=delay + 0.06 + index * 0.018,
                color=color, fill="#FFFFFF", stroke=1.8,
            )
    for left_index, (x0, y0) in enumerate(input_nodes):
        for right_index, (x1, y1) in enumerate(hidden_nodes):
            _line(
                b, "", segment_id, f"pn-edge-a{left_index}{right_index}",
                ((x0 + (0.012 if not rtl else -0.012), y0), (x1 - (0.012 if not rtl else -0.012), y1)),
                start=start, end=end, t0=0.34 + left_index * 0.008, t1=0.48 + left_index * 0.008,
                color=PANEL_BORDER, stroke=0.9,
            )
    for left_index, (x0, y0) in enumerate(hidden_nodes):
        for right_index, (x1, y1) in enumerate(output_nodes):
            _line(
                b, "", segment_id, f"pn-edge-b{left_index}{right_index}",
                ((x0 + (0.012 if not rtl else -0.012), y0), (x1 - (0.012 if not rtl else -0.012), y1)),
                start=start, end=end, t0=0.44 + left_index * 0.008, t1=0.56 + left_index * 0.008,
                color=PANEL_BORDER, stroke=0.9,
            )
    if rtl:
        fwd = (((0.906, 0.425), (0.764, 0.405)), ((0.740, 0.405), (0.582, 0.415)))
        back = (((0.582, 0.490), (0.740, 0.475)), ((0.764, 0.475), (0.906, 0.480)))
        error_box = (0.630, 0.520, 0.725, 0.560)
    else:
        fwd = (((0.582, 0.425), (0.740, 0.405)), ((0.764, 0.405), (0.906, 0.415)))
        back = (((0.906, 0.490), (0.764, 0.475)), ((0.740, 0.475), (0.582, 0.480)))
        error_box = (0.790, 0.520, 0.885, 0.560)
    _line(b, "", segment_id, "pn-forward-a", fwd[0], start=start, end=end, t0=0.08, t1=0.18, kind="draw_arrow", color=AMBER, stroke=3.0)
    _line(b, "", segment_id, "pn-forward-b", fwd[1], start=start, end=end, t0=0.12, t1=0.22, kind="draw_arrow", color=GREEN, stroke=3.0)
    _rect(b, "", segment_id, "pn-weight", (0.820, 0.335, 0.905, 0.378), start=start, end=end, t0=0.16, t1=0.24, fill="#FFFFFF", color=AMBER, label="w = 0.8", stroke=1.0)
    _line(b, "", segment_id, "pn-back-a", back[0], start=start, end=end, t0=0.40, t1=0.52, kind="draw_arrow", color=RED, stroke=2.4)
    _line(b, "", segment_id, "pn-back-b", back[1], start=start, end=end, t0=0.48, t1=0.60, kind="draw_arrow", color=RED, stroke=2.0)
    _rect(b, "", segment_id, "pn-back-label", error_box, start=start, end=end, t0=0.50, t1=0.58, fill="#FFFFFF", color=RED, label=_msg(language, "error", "الخطأ"), stroke=0.6)
    if rtl:
        update_t0, update_t1 = 0.74, 0.84
    else:
        update_t0, update_t1 = 0.67, 0.77
    _rect(b, "", segment_id, "pn-update", (0.690, 0.575, 0.782, 0.615), start=start, end=end, t0=update_t0, t1=update_t1, fill=LIGHT_GREEN, color=GREEN, label="w → 0.7", stroke=0.7)
    footer_en = ("forward pass → prediction", "backprop → weight update")
    footer_ar = ("تمرير أمامي ثم توقع", "انتشار عكسي ثم تحديث الأوزان")
    if rtl:
        forward_label, backward_label = footer_ar
        _rect(b, "", segment_id, "pn-footer-a", (0.735, 0.700, 0.945, 0.760), start=start, end=end, t0=0.84, t1=0.92, fill="#FFFFFF", color=BLUE, label=forward_label, stroke=0.8)
        _rect(b, "", segment_id, "pn-footer-b", (0.515, 0.700, 0.725, 0.760), start=start, end=end, t0=0.88, t1=0.96, fill="#FFFFFF", color=RED, label=backward_label, stroke=0.8)
    else:
        forward_label, backward_label = footer_en
        _rect(b, "", segment_id, "pn-footer-a", (0.515, 0.700, 0.725, 0.760), start=start, end=end, t0=0.77, t1=0.85, fill="#FFFFFF", color=BLUE, label=forward_label, stroke=0.8)
        _rect(b, "", segment_id, "pn-footer-b", (0.735, 0.700, 0.945, 0.760), start=start, end=end, t0=0.79, t1=0.87, fill="#FFFFFF", color=RED, label=backward_label, stroke=0.8)

def _premium_workflow(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    language: str,
    deployment: bool = False,
) -> None:
    if deployment:
        stages = (
            (_msg(language, "Data", "البيانات"), _msg(language, "clean + split", "تنظيف وتقسيم"), BLUE, LIGHT_BLUE),
            (_msg(language, "Train", "التدريب"), _msg(language, "fit the model", "تدريب الموديل"), BLUE, LIGHT_BLUE),
            (_msg(language, "Test", "اختبار"), _msg(language, "test once", "اختبار مرة واحدة"), AMBER, LIGHT_AMBER),
            (_msg(language, "Deploy", "النشر"), _msg(language, "serve + log", "خدمة وتسجيل"), GREEN, LIGHT_GREEN),
            (_msg(language, "Monitor", "المراقبة"), _msg(language, "watch drift", "راقب الانحراف"), RED, LIGHT_RED),
        )
    else:
        stages = (
            (_msg(language, "Define", "الهدف"), _msg(language, "define the target", "حدد الهدف"), BLUE, LIGHT_BLUE),
            (_msg(language, "Data", "البيانات"), _msg(language, "clean + split", "تنظيف وتقسيم"), BLUE, LIGHT_BLUE),
            (_msg(language, "Train", "التدريب"), _msg(language, "fit the model", "تدريب الموديل"), BLUE, LIGHT_BLUE),
            (_msg(language, "Test", "اختبار"), _msg(language, "test once", "اختبار مرة واحدة"), AMBER, LIGHT_AMBER),
            (_msg(language, "Deploy", "النشر"), _msg(language, "serve + log", "خدمة وتسجيل"), GREEN, LIGHT_GREEN),
        )
    width = 0.078
    gap = 0.009
    x0 = 0.515
    for index, (title, caption, color, fill) in enumerate(stages):
        x = x0 + index * (width + gap)
        _rect(
            b, "", segment_id, f"pw-num{index}", (x + 0.020, 0.218, x + 0.058, 0.262),
            start=start, end=end, t0=0.02 + index * 0.05, t1=0.10 + index * 0.05,
            fill=color, color=color, label=str(index + 1), stroke=0.5,
        )
        _rect(
            b, "", segment_id, f"pw-card{index}", (x, 0.285, x + width, 0.455),
            start=start, end=end, t0=0.08 + index * 0.06, t1=0.20 + index * 0.06,
            fill=fill, color=color, label=title, stroke=1.6,
        )
        _rect(
            b, "", segment_id, f"pw-cap{index}", (x, 0.475, x + width, 0.560),
            start=start, end=end, t0=0.16 + index * 0.06, t1=0.28 + index * 0.06,
            fill="#FFFFFF", color=PANEL_BORDER, label=caption, stroke=1.0,
        )
        if index < len(stages) - 1:
            _line(
                b, "", segment_id, f"pw-arrow{index}",
                ((x + width + 0.002, 0.370), (x + width + gap - 0.002, 0.370)),
                start=start, end=end, t0=0.22 + index * 0.06, t1=0.30 + index * 0.06,
                kind="draw_arrow", color=SLATE, stroke=1.8,
            )
    _line(
        b, "", segment_id, "pw-feedback",
        ((x0 + 4 * (width + gap) + width / 2, 0.585), (x0 + 4 * (width + gap) + width / 2, 0.665), (x0 + (width + gap) + width / 2, 0.665), (x0 + (width + gap) + width / 2, 0.585)),
        start=start, end=end, t0=0.62, t1=0.80, kind="draw_path", color=RED, stroke=1.8,
    )
    _line(
        b, "", segment_id, "pw-feedback-head",
        ((x0 + (width + gap) + width / 2, 0.610), (x0 + (width + gap) + width / 2, 0.585)),
        start=start, end=end, t0=0.78, t1=0.84, kind="draw_arrow", color=RED, stroke=1.8,
    )
    _rect(
        b, "", segment_id, "pw-feedback-label", (0.640, 0.690, 0.920, 0.745),
        start=start, end=end, t0=0.74, t1=0.88,
        fill=LIGHT_RED, color=RED,
        label=_msg(language, "monitor  >  detect drift  >  retrain", "راقب  >  اكتشف الانحراف  >  أعد التدريب"),
        stroke=1.0,
    )


def _metric_data(excerpt: str, *, mae_only: bool = False) -> tuple[tuple[str, ...], tuple[float, ...], tuple[str, ...]]:
    lowered = excerpt.casefold()
    if mae_only:
        return ("MAE",), (0.26,), ("2.1",)
    if all(term in lowered for term in ("mean absolute", "mean squared", "root mean squared")):
        return ("MAE", "MSE", "RMSE"), (0.20, 0.30, 0.24), ("2.1", "5.3", "2.3")
    if "f1" in lowered:
        return ("Precision", "Recall", "F1"), (0.24, 0.20, 0.28), ("0.75", "0.60", "0.67")
    if any(term in lowered for term in ("mae", "rmse", "mse", "absolute error", "squared error")):
        return ("MAE", "RMSE"), (0.20, 0.29), ("2.1", "3.4")
    return ("Accuracy", "Precision", "Recall"), (0.34, 0.24, 0.20), ("0.92", "0.81", "0.74")


def _premium_metrics(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    mae_only: bool = False,
    language: str = "en",
) -> None:
    labels, heights, values = _metric_data(excerpt, mae_only=mae_only)
    single = len(labels) == 1
    _rect(
        b, "", segment_id, "pm-title", (0.515, 0.230, 0.945, 0.285),
        start=start, end=end, t0=0.01, t1=0.10,
        fill="#FFFFFF", color=PANEL_BORDER,
        label=(
            labels[0]
            if single
            else _msg(language, "METRIC COMPARISON", "مقارنة المقاييس")
        ),
        stroke=1.0,
    )
    if single:
        label = labels[0]
        value = values[0]
        numeric = float(value)
        _rect(b, "", segment_id, "pm-one-card", (0.520, 0.310, 0.945, 0.560), start=start, end=end, t0=0.10, t1=0.22, fill="#FFFFFF", color=PANEL_BORDER, label=None, stroke=1.2)
        _text_action(b, event_id="pm-one-value", segment_id=segment_id, text=value, start=start, end=end, language=language, region=_METRIC_VALUE, semantic_role="metric_value", t0=0.16, t1=0.34)
        _rect(b, "", segment_id, "pm-one-caption", (0.720, 0.360, 0.925, 0.505), start=start, end=end, t0=0.24, t1=0.36, fill="#FFFFFF", color="#FFFFFF", label=_msg(language, "average absolute error\nSame units as the target", "متوسط الخطأ المطلق\nبنفس وحدة الهدف"), stroke=0.5)
        _rect(b, "", segment_id, "pm-one-scale", (0.530, 0.615, 0.935, 0.660), start=start, end=end, t0=0.36, t1=0.46, fill="#F1F5F9", color="#E2E8F0", label=None, stroke=1.0)
        marker_x = 0.530 + min(0.390, numeric / 3.0 * 0.390)
        _line(b, "", segment_id, "pm-one-marker", ((marker_x, 0.600), (marker_x, 0.675)), start=start, end=end, t0=0.46, t1=0.54, color=AMBER, stroke=3.0)
        for tick_index, tick in enumerate(("0", "1", "2", "3")):
            tick_x = 0.530 + tick_index * 0.130
            _rect(b, "", segment_id, f"pm-one-tick{tick_index}", (tick_x, 0.670, tick_x + 0.040, 0.705), start=start, end=end, t0=0.50 + tick_index * 0.03, t1=0.58 + tick_index * 0.03, fill="#FFFFFF", color=PANEL_BORDER, label=tick, stroke=0.6)
        _rect(b, "", segment_id, "pm-one-footer", (0.520, 0.745, 0.945, 0.800), start=start, end=end, t0=0.62, t1=0.76, fill=LIGHT_GREEN, color=GREEN, label=_msg(language, "Report the metric with its units and the data it came from.", "اذكر المقياس بوحدته والبيانات اللي جاله منها."), stroke=1.0)
        return
    max_width = 0.200
    for index, (label, height, value) in enumerate(zip(labels, heights, values)):
        y = 0.325 + index * 0.095
        _rect(
            b, "", segment_id, f"pm-label{index}", (0.520, y, 0.665, y + 0.060),
            start=start, end=end, t0=0.08 + index * 0.10, t1=0.18 + index * 0.10,
            fill="#FFFFFF", color=PANEL_BORDER, label=label, stroke=1.0,
        )
        _rect(
            b, "", segment_id, f"pm-track{index}", (0.680, y + 0.010, 0.680 + max_width, y + 0.050),
            start=start, end=end, t0=0.12 + index * 0.10, t1=0.20 + index * 0.10,
            fill="#F1F5F9", color="#F1F5F9", label=None, stroke=0.5,
        )
        _rect(
            b, "", segment_id, f"pm-bar{index}", (0.680, y + 0.010, 0.680 + max_width * min(1.0, height / 0.36), y + 0.050),
            start=start, end=end, t0=0.18 + index * 0.10, t1=0.30 + index * 0.10,
            fill=LIGHT_BLUE if index == 0 else LIGHT_AMBER, color=BLUE if index == 0 else AMBER,
            label=None, stroke=1.2,
        )
        _rect(
            b, "", segment_id, f"pm-value{index}", (0.895, y + 0.004, 0.945, y + 0.058),
            start=start, end=end, t0=0.26 + index * 0.10, t1=0.36 + index * 0.10,
            fill="#FFFFFF", color=PANEL_BORDER, label=value, stroke=1.0,
        )
    _rect(
        b, "", segment_id, "pm-footer", (0.520, 0.675, 0.945, 0.745),
        start=start, end=end, t0=0.58, t1=0.72,
        fill=LIGHT_BLUE, color=BLUE,
        label=_msg(language, "Report the metric with the data and the error cost.", "اذكر المقياس مع البيانات وتكلفة الخطأ."),
        stroke=1.0,
    )


def _premium_loss_curve(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    language: str = "en",
) -> None:
    """Training versus validation error across model complexity.

    The diagnostic dimension is capacity, not time: underfitting is on the
    left, a good fit in the middle, and overfitting on the right. Training
    error keeps falling; validation error falls and then rises. The annotation
    points at the rising validation segment instead of sitting over the
    training curve.
    """
    for index in range(4):
        y = 0.300 + index * 0.085
        _line(
            b, "", segment_id, f"pl-grid{index}",
            ((0.565, y), (0.930, y)), start=start, end=end,
            t0=0.01 + index * 0.01, t1=0.05 + index * 0.01,
            color="#E2E8F0", stroke=1.0,
        )
    _line(b, "", segment_id, "pl-x", ((0.565, 0.640), (0.930, 0.640)), start=start, end=end, t0=0.02, t1=0.07, color=SLATE, stroke=1.8)
    _line(b, "", segment_id, "pl-y", ((0.565, 0.640), (0.565, 0.245)), start=start, end=end, t0=0.03, t1=0.08, color=SLATE, stroke=1.8)
    _rect(b, "", segment_id, "pl-x-label", (0.770, 0.642, 0.935, 0.687), start=start, end=end, t0=0.12, t1=0.20, fill="#FFFFFF", color=PANEL_BORDER, label=_msg(language, "Model complexity", "تعقيد الموديل"), stroke=0.8)
    _rect(b, "", segment_id, "pl-y-label", (0.500, 0.255, 0.560, 0.300), start=start, end=end, t0=0.14, t1=0.22, fill="#FFFFFF", color=PANEL_BORDER, label=_msg(language, "Loss", "الخسارة"), stroke=0.8)

    # Higher on the panel means higher loss. Training keeps improving; the
    # validation curve has a minimum in the good-fit region and then rises.
    training = [
        (0.575, 0.315), (0.650, 0.380), (0.725, 0.445),
        (0.800, 0.500), (0.875, 0.535), (0.925, 0.548),
    ]
    validation = [
        (0.575, 0.315), (0.650, 0.390), (0.725, 0.455),
        (0.800, 0.475), (0.875, 0.425), (0.925, 0.345),
    ]
    _line(b, "", segment_id, "pl-train", training, start=start, end=end, t0=0.04, t1=0.16, color=BLUE, stroke=3.0)
    _line(b, "", segment_id, "pl-valid", validation, start=start, end=end, t0=0.08, t1=0.22, color=RED, stroke=3.2)
    _line(b, "", segment_id, "pl-gap", ((0.900, 0.535), (0.900, 0.360)), start=start, end=end, t0=0.20, t1=0.28, color=RED, stroke=1.2)
    _rect(b, "", segment_id, "pl-gap-label", (0.870, 0.455, 0.940, 0.500), start=start, end=end, t0=0.24, t1=0.32, fill="#FFFFFF", color=RED, label=_msg(language, "gap", "الفجوة"), stroke=0.7)

    _rect(b, "", segment_id, "pl-train-key", (0.575, 0.575, 0.705, 0.610), start=start, end=end, t0=0.16, t1=0.24, fill=LIGHT_BLUE, color=BLUE, label=_msg(language, "Training", "التدريب"), stroke=0.8)
    _rect(b, "", segment_id, "pl-valid-key", (0.755, 0.292, 0.885, 0.327), start=start, end=end, t0=0.18, t1=0.26, fill=LIGHT_RED, color=RED, label=_msg(language, "Validation", "التحقق"), stroke=0.8)

    _rect(b, "", segment_id, "pl-under-lbl", (0.570, 0.690, 0.675, 0.745), start=start, end=end, t0=0.34, t1=0.44, fill=LIGHT_BLUE, color=BLUE, label=_msg(language, "Underfit", "تقصير"), stroke=1.0)
    _rect(b, "", segment_id, "pl-good-lbl", (0.690, 0.690, 0.795, 0.745), start=start, end=end, t0=0.38, t1=0.48, fill=LIGHT_GREEN, color=GREEN, label=_msg(language, "Good fit", "ملاءمة"), stroke=1.0)
    _rect(b, "", segment_id, "pl-over-lbl", (0.810, 0.690, 0.930, 0.745), start=start, end=end, t0=0.10, t1=0.18, fill=LIGHT_RED, color=RED, label=_msg(language, "Overfit", "إفراط"), stroke=1.0)

    _rect(b, "", segment_id, "pl-note", (0.700, 0.225, 0.935, 0.280), start=start, end=end, t0=0.72, t1=0.86, fill=LIGHT_RED, color=RED, label=_msg(language, "Validation error rises", "خطأ التحقق بيزيد"), stroke=1.0)
    _line(b, "", segment_id, "pl-note-arrow", ((0.890, 0.280), (0.900, 0.370)), start=start, end=end, t0=0.84, t1=0.92, kind="draw_arrow", color=RED, stroke=1.4)


def _premium_comparison(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
) -> None:
    lowered = excerpt.casefold()
    left, right = "Traditional", "Machine Learning"
    left_rows = ("Hand-written rules", "Explicit logic", "Same path")
    right_rows = ("Learns from examples", "Learns a pattern", "Generalizes")
    if "regression" in lowered and "classification" in lowered:
        left, right = "Regression", "Classification"
        left_rows = ("Continuous number", "Price or demand", "Error = distance")
        right_rows = ("Discrete category", "Spam or not spam", "Error = wrong class")
    elif "precision" in lowered and "recall" in lowered:
        left, right = "Precision", "Recall"
        left_rows = ("Few false alarms", "Trust the alert", "TP / (TP + FP)")
        right_rows = ("Few missed cases", "Catch the risk", "TP / (TP + FN)")
    elif "supervised" in lowered and "unsupervised" in lowered:
        left, right = "Supervised", "Unsupervised"
        left_rows = ("Labels available", "Predict an answer", "Classification / regression")
        right_rows = ("No labels", "Find structure", "Clustering / compression")
    elif "overfitting" in lowered or "overfit" in lowered:
        left, right = "Underfitting", "Overfitting"
        left_rows = ("Too simple", "High bias", "Misses the pattern")
        right_rows = ("Too complex", "High variance", "Memorizes noise")
    elif "training" in lowered and "test" in lowered:
        left, right = "Training set", "Test set"
        left_rows = ("Fit parameters", "Seen examples", "Model learns")
        right_rows = ("Evaluate once", "Unseen examples", "Model is tested")
    for index, (x, title, rows, color, fill) in enumerate(
        ((0.510, left, left_rows, BLUE, LIGHT_BLUE), (0.752, right, right_rows, AMBER, LIGHT_AMBER))
    ):
        _rect(b, "", segment_id, f"pcmp-card{index}", (x, 0.235, x + 0.198, 0.690), start=start, end=end, t0=0.02 + index * 0.08, t1=0.12 + index * 0.08, fill=fill, color=color, label=None, stroke=1.4)
        _rect(b, "", segment_id, f"pcmp-head{index}", (x + 0.006, 0.242, x + 0.192, 0.305), start=start, end=end, t0=0.08 + index * 0.08, t1=0.18 + index * 0.08, fill="#FFFFFF", color=color, label=title, stroke=1.2)
        for row_index, row in enumerate(rows):
            _rect(b, "", segment_id, f"pcmp-row{index}{row_index}", (x + 0.012, 0.345 + row_index * 0.095, x + 0.186, 0.405 + row_index * 0.095), start=start, end=end, t0=0.18 + index * 0.08 + row_index * 0.04, t1=0.30 + index * 0.08 + row_index * 0.04, fill="#FFFFFF", color=PANEL_BORDER, label=row, stroke=0.8)
    _rect(b, "", segment_id, "pcmp-vs", (0.713, 0.372, 0.748, 0.416), start=start, end=end, t0=0.36, t1=0.46, fill="#FFFFFF", color=SLATE, label="vs", stroke=1.0)
    _rect(b, "", segment_id, "pcmp-footer", (0.520, 0.715, 0.940, 0.770), start=start, end=end, t0=0.72, t1=0.84, fill=LIGHT_GREEN, color=GREEN, label="Choose by task, data, and error cost", stroke=1.0)


def _premium_confusion(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    language: str,
) -> None:
    _rect(b, "", segment_id, "pcf-title", (0.515, 0.225, 0.945, 0.275), start=start, end=end, t0=0.01, t1=0.08, fill="#FFFFFF", color=PANEL_BORDER, label=_msg(language, "Predicted class", "الفئة المتوقعة"), stroke=0.8)
    _rect(b, "", segment_id, "pcf-actual", (0.505, 0.300, 0.585, 0.610), start=start, end=end, t0=0.05, t1=0.12, fill="#FFFFFF", color=PANEL_BORDER, label=_msg(language, "Actual class", "الفئة الفعلية"), stroke=0.8)
    _rect(b, "", segment_id, "pcf-pred-pos", (0.600, 0.285, 0.755, 0.330), start=start, end=end, t0=0.08, t1=0.16, fill="#FFFFFF", color=SLATE, label=_msg(language, "Spam", "سبام"), stroke=0.8)
    _rect(b, "", segment_id, "pcf-pred-neg", (0.765, 0.285, 0.920, 0.330), start=start, end=end, t0=0.10, t1=0.18, fill="#FFFFFF", color=SLATE, label=_msg(language, "Normal", "عادي"), stroke=0.8)
    cells = (
        ("TP", 0.600, 0.345, "15", LIGHT_GREEN, GREEN, _msg(language, "caught spam", "سبام صحيح")),
        ("FP", 0.765, 0.345, "5", LIGHT_RED, RED, _msg(language, "false alarm", "إنذار خاطئ")),
        ("FN", 0.600, 0.485, "10", LIGHT_RED, RED, _msg(language, "missed spam", "سبام فائت")),
        ("TN", 0.765, 0.485, "70", LIGHT_GREEN, GREEN, _msg(language, "correct normal", "عادي صحيح")),
    )
    for index, (code, x, y, count, fill, color, desc) in enumerate(cells):
        _rect(
            b, "", segment_id, f"pcf-cell-{code}", (x, y, x + 0.145, y + 0.125),
            start=start, end=end, t0=0.14 + index * 0.06, t1=0.26 + index * 0.06,
            fill=fill, color=color,
            label=f"{count}  {code}\n{desc}", stroke=1.4,
        )
    _rect(b, "", segment_id, "pcf-focus", (0.594, 0.338, 0.752, 0.478), start=start, end=end, t0=0.48, t1=0.56, fill=None, color=AMBER, label=None, stroke=2.6)
    _rect(b, "", segment_id, "pcf-precision", (0.600, 0.650, 0.755, 0.705), start=start, end=end, t0=0.58, t1=0.70, fill=LIGHT_GREEN, color=GREEN, label=_msg(language, "Precision 0.75", "الدقة 0.75"), stroke=1.0)
    _rect(b, "", segment_id, "pcf-recall", (0.765, 0.650, 0.920, 0.705), start=start, end=end, t0=0.66, t1=0.78, fill=LIGHT_AMBER, color=AMBER, label=_msg(language, "Recall 0.60", "الاستدعاء 0.60"), stroke=1.0)
    _rect(b, "", segment_id, "pcf-footer", (0.515, 0.730, 0.945, 0.785), start=start, end=end, t0=0.78, t1=0.90, fill="#FFFFFF", color=PANEL_BORDER, label=_msg(language, "rows = actual  |  columns = predicted", "الصفوف = الفعلي  |  الأعمدة = المتوقع"), stroke=0.8)


def _premium_long_text(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    language: str,
) -> None:
    """One large, fully wrapped explanation card."""
    text = " ".join(excerpt.split())
    _rect(b, "", segment_id, "plt-title", (0.515, 0.225, 0.945, 0.275), start=start, end=end, t0=0.01, t1=0.08, fill="#FFFFFF", color=PANEL_BORDER, label=_msg(language, "FULL EXPLANATION", "الشرح الكامل"), stroke=0.8)
    _rect(b, "", segment_id, "plt-card", (0.515, 0.290, 0.945, 0.790), start=start, end=end, t0=0.06, t1=0.16, fill="#FFFFFF", color=BLUE, label=None, stroke=1.8)
    _rect(b, "", segment_id, "plt-bar", (0.515, 0.290, 0.528, 0.790), start=start, end=end, t0=0.10, t1=0.18, fill=BLUE, color=BLUE, label=None, stroke=0.5)
    _rect(b, "", segment_id, "plt-text", (0.540, 0.305, 0.930, 0.775), start=start, end=end, t0=0.16, t1=0.34, fill="#FFFFFF", color="#FFFFFF", label=text, stroke=0.5)
    _rect(b, "", segment_id, "plt-footer", (0.540, 0.748, 0.930, 0.780), start=start, end=end, t0=0.74, t1=0.88, fill=LIGHT_GREEN, color=GREEN, label=_msg(language, "Complete text, reflowed to the card", "النص كامل واتعاد تنسيقه على الكارت"), stroke=0.8)


_KIND_CONCEPTS: dict[str, str] = {
    "house": "Regression from property features to a price estimate",
    "network": "A neural network transforms features through weighted layers",
    "loss_curve": "Training and validation curves diagnose fit and generalization",
    "capacity": "Model capacity must match data size and complexity",
    "training_loop": "A training loop iterates forward pass, loss, gradient, and update",
    "confusion": "Actual and predicted classes form TP, FP, FN, and TN",
    "calibration": "Predicted confidence must match observed frequency",
    "metrics": "Evaluation metrics answer different error questions",
    "split": "Training, validation, and test sets prevent optimistic evaluation",
    "workflow": "A sequence of stages turns a problem into a deployable model",
    "deployment": "Deployment adds monitoring, drift detection, and retraining",
    "decision": "The task and feedback determine the learning paradigm",
    "spam": "Email features feed a classifier that produces a spam verdict",
    "spam_compare": "Spam and normal email produce different classifier outcomes",
    "dataset": "A dataset is rows of samples and columns of features plus labels",
    "clustering": "Clustering groups similar samples without labels",
    "recommend": "Recommendation ranks items from user and item signals",
    "code": "A short code demonstration makes the pipeline concrete",
    "summary": "The lesson closes by connecting the main evaluation ideas",
    "emphasis": "A common misconception must be corrected with evidence",
    "comparison": "Two concepts are separated by their inputs, outputs, and errors",
    "concept": "A core machine-learning concept and its evidence",
}

_KIND_RELATIONSHIPS: dict[str, tuple[str, ...]] = {
    "house": ("features describe the property", "the model maps features to price", "the estimate is not a guarantee"),
    "network": ("inputs enter the network", "hidden layers learn weighted patterns", "the output is a prediction"),
    "loss_curve": ("training loss should fall", "validation loss exposes overfitting", "the gap is the diagnostic"),
    "capacity": ("capacity controls what a model can represent", "too much capacity memorizes noise", "too little underfits"),
    "training_loop": ("a batch enters the forward pass", "loss measures error", "gradients update the weights"),
    "confusion": ("rows are actual classes", "columns are predicted classes", "precision uses TP and FP", "recall uses TP and FN"),
    "calibration": ("confidence is compared with observed frequency", "a calibrated model matches the diagonal", "ranking and calibration are different"),
    "metrics": ("each metric answers a different question", "report the data scope with the score", "metric choice follows error cost"),
    "split": ("training fits parameters", "validation guides choices", "test estimates final performance"),
    "workflow": ("problem definition precedes modeling", "data preparation precedes training", "evaluation precedes deployment"),
    "deployment": ("deployment introduces traffic and latency", "monitoring detects drift", "retraining is a controlled loop"),
    "decision": ("labels imply supervised learning", "no labels imply unsupervised learning", "rewards imply reinforcement learning"),
    "spam": ("sender, links, and wording are features", "a classifier scores the email", "the verdict is spam or not spam"),
    "spam_compare": ("spam features trigger one verdict", "normal features trigger another", "the error cost differs by direction"),
    "dataset": ("rows are samples", "columns are features", "the answer column is the label"),
    "clustering": ("samples are compared by distance", "groups share similar features", "clusters are structure, not ground truth"),
    "recommend": ("user history is an input", "item similarity is an input", "the output is a ranked recommendation"),
    "code": ("load the data", "fit the model", "predict and inspect the result"),
    "summary": ("evaluate with more than one number", "inspect subgroups", "calibrate and review errors"),
    "emphasis": ("a claim is too broad", "the evidence limits it", "the corrected rule is actionable"),
    "comparison": ("the first concept has a distinct output", "the second concept has a distinct output", "the error cost differs"),
    "concept": ("the idea is defined", "an example grounds it", "the takeaway is actionable"),
}


def _pro_data_collection(
    b: _Builder, segment_id: str, start: float, end: float,
    excerpt: str, terms: tuple[str, ...], *, language: str,
) -> None:
    rtl = language.startswith("ar")
    _rect(b, "", segment_id, "dc-title", (0.515, 0.225, 0.945, 0.268), start=start, end=end, t0=0.01, t1=0.06, fill="#FFFFFF", color=PANEL_BORDER, label=_msg(language, "DECISION → SOURCES → DATASET", "القرار ثم المصادر ثم Dataset"), stroke=0.8)
    decisions = (
        (_msg(language, "Predict?", "نتوقع إيه؟"), BLUE, LIGHT_BLUE),
        (_msg(language, "Who uses it?", "مين هيستخدمه؟"), AMBER, LIGHT_AMBER),
        (_msg(language, "Error budget?", "الأخطاء المقبولة؟"), GREEN, LIGHT_GREEN),
    )
    for i, (label, color, fill) in enumerate(decisions):
        # Read right-to-left: the first narration decision sits at the right.
        slot = 2 - i if rtl else i
        x = 0.520 + slot * 0.145
        _rect(b, "", segment_id, f"dc-decision{i}", (x, 0.268, x + 0.125, 0.333), start=start, end=end, t0=0.03 + i * 0.03, t1=0.10 + i * 0.03, fill=fill, color=color, label=label, stroke=0.8)
    sources = (
        (_msg(language, "Files", "ملفات"), BLUE, LIGHT_BLUE),
        (_msg(language, "Sensors", "حساسات"), AMBER, LIGHT_AMBER),
        (_msg(language, "Web / logs", "ويب / سجلات"), GREEN, LIGHT_GREEN),
    )
    for i, (label, color, fill) in enumerate(sources):
        x = 0.520 + (2 - i if rtl else i) * 0.145
        _rect(b, "", segment_id, f"dc-src{i}", (x, 0.340, x + 0.125, 0.410), start=start, end=end, t0=0.08 + i * 0.03, t1=0.16 + i * 0.03, fill=fill, color=color, label=label, stroke=1.0)
        _line(b, "", segment_id, f"dc-flow{i}", ((x + 0.062, 0.416), (0.700 + (i - 1) * 0.060, 0.448)), start=start, end=end, t0=0.16 + i * 0.03, t1=0.26 + i * 0.03, kind="draw_arrow", color=SLATE, stroke=1.2)
    _rect(b, "", segment_id, "dc-table", (0.520, 0.460, 0.935, 0.650), start=start, end=end, t0=0.34, t1=0.42, fill="#FFFFFF", color=SLATE, label=None, stroke=1.4)
    _rect(b, "", segment_id, "dc-head", (0.520, 0.460, 0.935, 0.492), start=start, end=end, t0=0.36, t1=0.43, fill=LIGHT_BLUE, color=SLATE, label=_msg(language, "Dataset rows", "صفوف الـ Dataset"), stroke=0.8)
    columns = (
        (_msg(language, "ID", "المعرف"), BLUE),
        (_msg(language, "Area", "المساحة"), AMBER),
        (_msg(language, "Age", "العمر"), GREEN),
        (_msg(language, "Label", "Label"), RED),
    )
    column_x = (0.530, 0.627, 0.724, 0.821)
    if rtl:
        column_x = tuple(reversed(column_x))
    for i, (label, color) in enumerate(columns):
        x = column_x[i]
        _rect(b, "", segment_id, f"dc-col{i}", (x, 0.497, x + 0.095, 0.528), start=start, end=end, t0=0.38 + i * 0.02, t1=0.44 + i * 0.02, fill="#FFFFFF", color=color, label=label, stroke=0.7)
    rows = (("101", "120", "5", "300k"), ("102", "80", "12", "A?"), ("103", "75", "7", "260k"))
    for row, values in enumerate(rows):
        y = 0.533 + row * 0.033
        for col, value in enumerate(values):
            x = column_x[col]
            bad = row == 1 and col == 3
            _rect(b, "", segment_id, f"dc-cell{col}{row}", (x, y, x + 0.095, y + 0.030), start=start, end=end, t0=0.44 + row * 0.04 + col * 0.01, t1=0.50 + row * 0.04 + col * 0.01, fill=LIGHT_RED if bad else "#FFFFFF", color=RED if bad else PANEL_BORDER, label=value, stroke=0.6 if bad else 0.5)
    _rect(b, "", segment_id, "dc-label-error", (0.520, 0.652, 0.710, 0.697), start=start, end=end, t0=0.70, t1=0.78, fill=LIGHT_RED, color=RED, label=_msg(language, "A? ambiguous label", "حالة غامضة: A"), stroke=0.7)
    _rect(b, "", segment_id, "dc-label-fix", (0.720, 0.652, 0.935, 0.697), start=start, end=end, t0=0.74, t1=0.82, fill=LIGHT_GREEN, color=GREEN, label=_msg(language, "record / correct", "سجّل / صحّح"), stroke=0.7)
    _rect(b, "", segment_id, "dc-note", (0.520, 0.730, 0.935, 0.780), start=start, end=end, t0=0.84, t1=0.92, fill=LIGHT_GREEN, color=GREEN, label=_msg(language, "one row = one collected record", "صف واحد = سجل واحد"), stroke=0.8)

def _pro_preprocessing(
    b: _Builder, segment_id: str, start: float, end: float,
    excerpt: str, terms: tuple[str, ...], *, language: str,
) -> None:
    if language.startswith("ar"):
        _pro_preprocessing_arabic(b, segment_id, start, end, excerpt, terms)
        return
    _rect(b, "", segment_id, "pp-raw-head", (0.515, 0.235, 0.710, 0.285), start=start, end=end, t0=0.01, t1=0.06, fill=LIGHT_RED, color=RED, label=_msg(language, "Raw: F1 · F2 · Label", "خام: F1 · F2 · Label"), stroke=1.0)
    _rect(b, "", segment_id, "pp-clean-head", (0.760, 0.235, 0.945, 0.285), start=start, end=end, t0=0.03, t1=0.08, fill=LIGHT_GREEN, color=GREEN, label=_msg(language, "Clean: F1 · F2 · Label", "نضيف: F1 · F2 · Label"), stroke=1.0)
    raw = (("12", "5", "A"), ("?", "8", "B"), ("7", "—", "A?"))
    clean = (("12", "5", "A"), ("6", "8", "B"), ("7", "4", "A"))
    for r in range(3):
        for c in range(3):
            y = 0.300 + r * 0.095
            x = 0.520 + c * 0.062
            bad = raw[r][c] in {"—", "?"} or (r == 2 and c == 2)
            _rect(b, "", segment_id, f"pp-r{r}{c}", (x, y, x + 0.055, y + 0.075), start=start, end=end, t0=0.06 + (r * 3 + c) * 0.025, t1=0.14 + (r * 3 + c) * 0.025, fill=LIGHT_RED if bad else "#FFFFFF", color=RED if bad else SLATE, label=raw[r][c], stroke=0.7)
            x2 = 0.765 + c * 0.060
            _rect(b, "", segment_id, f"pp-c{r}{c}", (x2, y, x2 + 0.053, y + 0.075), start=start, end=end, t0=0.30 + (r * 3 + c) * 0.025, t1=0.38 + (r * 3 + c) * 0.025, fill="#FFFFFF", color=GREEN, label=clean[r][c], stroke=0.7)
    _line(b, "", segment_id, "pp-arrow", ((0.716, 0.405), (0.754, 0.405)), start=start, end=end, t0=0.45, t1=0.55, kind="draw_arrow", color=SLATE, stroke=2.2)
    for i, (label, color, fill) in enumerate(((_msg(language, "Impute", "تعويض"), AMBER, LIGHT_AMBER), (_msg(language, "Fix labels", "صحح الـ Labels"), BLUE, LIGHT_BLUE), (_msg(language, "Site units", "وحدات المواقع"), GREEN, LIGHT_GREEN))):
        x = 0.545 + i * 0.140
        _rect(b, "", segment_id, f"pp-op{i}", (x, 0.650, x + 0.125, 0.705), start=start, end=end, t0=0.68 + i * 0.06, t1=0.80 + i * 0.06, fill=fill, color=color, label=label, stroke=0.9)
    _rect(b, "", segment_id, "pp-note", (0.545, 0.745, 0.935, 0.790), start=start, end=end, t0=0.86, t1=0.94, fill="#FFFFFF", color=PANEL_BORDER, label=_msg(language, "Missing feature imputed; label corrected; units aligned", "القيمة الناقصة اتعوضت؛ الـ Label الغلط اتصحح"), stroke=0.8)


def _pro_preprocessing_arabic(
    b: _Builder, segment_id: str, start: float, end: float,
    excerpt: str, terms: tuple[str, ...],
) -> None:
    """Arabic preprocessing: missing values, outliers, small data, provenance."""
    _rect(b, "", segment_id, "pp-title", (0.515, 0.222, 0.945, 0.272), start=start, end=end, t0=0.01, t1=0.06, fill="#FFFFFF", color=PANEL_BORDER, label="قبل التدريب: افحص البيانات", stroke=0.8)

    # 1) Missing values and outliers.
    _rect(b, "", segment_id, "pp-r0", (0.520, 0.285, 0.935, 0.405), start=start, end=end, t0=0.02, t1=0.08, fill="#FFFFFF", color=RED, label=None, stroke=1.4)
    _rect(b, "", segment_id, "pp-r0-title", (0.530, 0.290, 0.925, 0.335), start=start, end=end, t0=0.03, t1=0.08, fill=LIGHT_RED, color=RED, label="1  القيم الناقصة + Outliers", stroke=0.7)
    # RLM after the colon keeps "F1:" at the right and the question mark
    # between 12 and 7 when the mixed-script label is bidi-reordered.
    _rect(b, "", segment_id, "pp-missing", (0.535, 0.345, 0.660, 0.398), start=start, end=end, t0=0.05, t1=0.10, fill="#FFFFFF", color=RED, label="F1:\u200f 12 ؟ 7", stroke=0.8)
    _rect(b, "", segment_id, "pp-impute", (0.670, 0.345, 0.750, 0.398), start=start, end=end, t0=0.08, t1=0.13, fill=LIGHT_GREEN, color=GREEN, label="✓", stroke=0.7)
    _rect(b, "", segment_id, "pp-point-out", (0.760, 0.345, 0.925, 0.398), start=start, end=end, t0=0.11, t1=0.17, fill=LIGHT_RED, color=RED, label="Outlier 300k", stroke=0.7)

    # 2) Small data.
    _rect(b, "", segment_id, "pp-r1", (0.520, 0.415, 0.935, 0.535), start=start, end=end, t0=0.36, t1=0.42, fill="#FFFFFF", color=AMBER, label=None, stroke=1.4)
    _rect(b, "", segment_id, "pp-r1-title", (0.530, 0.420, 0.925, 0.465), start=start, end=end, t0=0.37, t1=0.43, fill=LIGHT_AMBER, color=AMBER, label="2  Data قليلة", stroke=0.7)
    _rect(b, "", segment_id, "pp-small", (0.535, 0.475, 0.715, 0.528), start=start, end=end, t0=0.40, t1=0.46, fill=LIGHT_AMBER, color=AMBER, label="3 عينات فقط", stroke=0.8)
    _circle(b, "", segment_id, "pp-small-dot", (0.548, 0.501), 0.006, start=start, end=end, t0=0.42, t1=0.46, color=BLUE, fill=LIGHT_BLUE, stroke=0.8)
    _circle(b, "", segment_id, "pp-small-ring", (0.548, 0.501), 0.014, start=start, end=end, t0=0.44, t1=0.48, color=RED, fill=None, stroke=1.4)
    _rect(b, "", segment_id, "pp-small-result", (0.725, 0.475, 0.925, 0.528), start=start, end=end, t0=0.43, t1=0.49, fill=LIGHT_RED, color=RED, label="نتيجة غير مستقرة", stroke=0.8)

    # 3) Provenance, read right-to-left: source -> collection -> dataset.
    _rect(b, "", segment_id, "pp-r2", (0.520, 0.545, 0.935, 0.665), start=start, end=end, t0=0.68, t1=0.74, fill="#FFFFFF", color=GREEN, label=None, stroke=1.4)
    _rect(b, "", segment_id, "pp-r2-title", (0.530, 0.550, 0.925, 0.595), start=start, end=end, t0=0.69, t1=0.75, fill=LIGHT_GREEN, color=GREEN, label="3  مصدر البيانات", stroke=0.7)
    _rect(b, "", segment_id, "pp-op0", (0.820, 0.605, 0.925, 0.658), start=start, end=end, t0=0.72, t1=0.78, fill=LIGHT_BLUE, color=BLUE, label="المصدر", stroke=0.8)
    _rect(b, "", segment_id, "pp-op1", (0.680, 0.605, 0.795, 0.658), start=start, end=end, t0=0.75, t1=0.81, fill=LIGHT_AMBER, color=AMBER, label="طريقة الجمع", stroke=0.8)
    _rect(b, "", segment_id, "pp-op2", (0.535, 0.605, 0.655, 0.658), start=start, end=end, t0=0.78, t1=0.84, fill=LIGHT_GREEN, color=GREEN, label="Dataset", stroke=0.8)
    _line(b, "", segment_id, "pp-op-arrow0", ((0.818, 0.631), (0.798, 0.631)), start=start, end=end, t0=0.80, t1=0.84, kind="draw_arrow", color=SLATE, stroke=1.4)
    _line(b, "", segment_id, "pp-op-arrow1", ((0.678, 0.631), (0.658, 0.631)), start=start, end=end, t0=0.82, t1=0.86, kind="draw_arrow", color=SLATE, stroke=1.4)

    _rect(b, "", segment_id, "pp-note", (0.520, 0.680, 0.935, 0.730), start=start, end=end, t0=0.86, t1=0.92, fill=LIGHT_RED, color=RED, label="نظّف القيم الناقصة والـ Outliers قبل التدريب", stroke=0.8)
    _rect(b, "", segment_id, "pp-footer", (0.520, 0.740, 0.935, 0.790), start=start, end=end, t0=0.90, t1=0.96, fill=LIGHT_GREEN, color=GREEN, label="افحص المصدر قبل أي Modeling", stroke=0.8)

def _copy_composition_actions(
    target: _Builder,
    source: _Builder,
    *,
    segment_id: str,
    offset: float,
    span: float,
) -> None:
    """Copy staged actions from a temporary builder and remap their beat times."""
    for action in source.actions:
        copied = action.model_copy(deep=True)
        copied.action_id = f"{action.action_id}-staged"
        target._order += 1
        copied.order = target._order
        copied.segment_id = segment_id
        copied.start_fraction = round(offset + span * action.start_fraction, 6)
        copied.end_fraction = round(offset + span * action.end_fraction, 6)
        target.actions.append(copied)


def _pro_classification(
    b: _Builder, segment_id: str, start: float, end: float,
    excerpt: str, terms: tuple[str, ...], *, language: str,
) -> None:
    if language == "en" and "price band" in excerpt.casefold():
        _pro_classification_english(b, segment_id, start, end, excerpt, terms)
        return
    if language.startswith("ar"):
        _pro_classification_arabic(b, segment_id, start, end, excerpt, terms)
        return
    _pro_classification_concept(b, segment_id, start, end, excerpt, terms, language=language)

def _pro_classification_english(
    b: _Builder, segment_id: str, start: float, end: float,
    excerpt: str, terms: tuple[str, ...],
) -> None:
    """English classification: examples -> label choice -> price band.

    The first sentence names spam, cat/dog, and disease risk. The second says
    the label defines the task. Only the third sentence introduces price bands.
    """
    _rect(b, "", segment_id, "cl-ex-title", (0.515, 0.225, 0.945, 0.268), start=start, end=end, t0=0.01, t1=0.06, fill="#FFFFFF", color=PANEL_BORDER, label="PREDICT A CATEGORY", stroke=0.8)
    _rect(b, "", segment_id, "cl-ex-spam", (0.520, 0.300, 0.655, 0.385), start=start, end=end, t0=0.06, t1=0.12, fill=LIGHT_RED, color=RED, label="SPAM\nNOT SPAM", stroke=1.0)
    _rect(b, "", segment_id, "cl-ex-animal", (0.668, 0.300, 0.803, 0.385), start=start, end=end, t0=0.15, t1=0.22, fill=LIGHT_AMBER, color=AMBER, label="CAT\nDOG", stroke=1.0)
    _rect(b, "", segment_id, "cl-ex-risk", (0.816, 0.300, 0.945, 0.385), start=start, end=end, t0=0.25, t1=0.31, fill=LIGHT_BLUE, color=BLUE, label="RISK\nLOW / HIGH", stroke=1.0)
    _rect(b, "", segment_id, "cl-task-head", (0.520, 0.420, 0.945, 0.455), start=start, end=end, t0=0.34, t1=0.42, fill="#FFFFFF", color=PANEL_BORDER, label="Same data, different label", stroke=0.7)
    _rect(b, "", segment_id, "cl-task-spam", (0.520, 0.465, 0.655, 0.550), start=start, end=end, t0=0.38, t1=0.48, fill="#FFFFFF", color=RED, label="Label = spam?\nspam filter", stroke=0.8)
    _rect(b, "", segment_id, "cl-task-animal", (0.668, 0.465, 0.803, 0.550), start=start, end=end, t0=0.42, t1=0.52, fill="#FFFFFF", color=AMBER, label="Label = cat/dog?\npet classifier", stroke=0.8)
    _rect(b, "", segment_id, "cl-task-risk", (0.816, 0.465, 0.945, 0.550), start=start, end=end, t0=0.46, t1=0.56, fill="#FFFFFF", color=BLUE, label="Label = risk?\ntriage", stroke=0.8)
    _cover_panel(b, segment_id=segment_id, start=start, end=end, t0=0.65, t1=0.67)
    temp = _Builder("price-stage", reveal_fraction=0.95)
    _pro_classification_price(temp, segment_id, 0.0, 1.0, excerpt, terms, language="en")
    event_span = max(1e-9, end - start)
    _copy_composition_actions(
        b,
        temp,
        segment_id=segment_id,
        offset=start + event_span * 0.66,
        span=event_span * 0.32,
    )


def _pro_classification_arabic(
    b: _Builder, segment_id: str, start: float, end: float,
    excerpt: str, terms: tuple[str, ...],
) -> None:
    """Arabic classification follows the approved Arabic narration.

    Sentence 1: a line misses noisy training points; the goal is new houses.
    Sentence 2: a classification model learns a boundary separating spam.
    Sentence 3: the boundary can be a line, curve, or high-dimensional surface.
    """
    _rect(b, "", segment_id, "cl-title", (0.515, 0.212, 0.945, 0.282), start=start, end=end, t0=0.01, t1=0.06, fill="#FFFFFF", color=PANEL_BORDER, label="التصنيف: من الخط إلى الحد", stroke=0.8)
    _line(b, "", segment_id, "cl-x-axis", ((0.555, 0.470), (0.720, 0.470)), start=start, end=end, t0=0.02, t1=0.07, color=SLATE, stroke=1.6)
    _line(b, "", segment_id, "cl-y-axis", ((0.555, 0.470), (0.555, 0.300)), start=start, end=end, t0=0.03, t1=0.08, color=SLATE, stroke=1.6)
    house_points = ((0.585,0.440),(0.605,0.415),(0.625,0.430),(0.645,0.385),(0.665,0.400),(0.685,0.365))
    for index, (x, y) in enumerate(house_points):
        _circle(b, "", segment_id, f"cl-a{index}", (x, y), 0.010, start=start, end=end, t0=0.05 + index * 0.02, t1=0.10 + index * 0.02, color=BLUE, fill=LIGHT_BLUE, stroke=1.2)
    _line(b, "", segment_id, "cl-line", ((0.570, 0.465), (0.710, 0.335)), start=start, end=end, t0=0.12, t1=0.22, color=GREEN, stroke=2.6)
    _circle(b, "", segment_id, "cl-noise", (0.635, 0.405), 0.012, start=start, end=end, t0=0.20, t1=0.26, color=RED, fill=None, stroke=1.8)
    _circle(b, "", segment_id, "cl-new", (0.700, 0.345), 0.014, start=start, end=end, t0=0.24, t1=0.30, color=GREEN, fill=LIGHT_GREEN, stroke=1.8)
    _rect(b, "", segment_id, "cl-new-label", (0.575, 0.298, 0.665, 0.338), start=start, end=end, t0=0.26, t1=0.32, fill="#FFFFFF", color=GREEN, label="بيت جديد", stroke=0.7)
    _rect(b, "", segment_id, "cl-copy0", (0.735, 0.300, 0.930, 0.345), start=start, end=end, t0=0.06, t1=0.14, fill=LIGHT_RED, color=RED, label="الخط مش هيمشي على كل نقطة", stroke=0.7)
    _rect(b, "", segment_id, "cl-copy1", (0.735, 0.352, 0.930, 0.397), start=start, end=end, t0=0.16, t1=0.24, fill=LIGHT_AMBER, color=AMBER, label="الداتا فيها Noise", stroke=0.7)
    _rect(b, "", segment_id, "cl-copy2", (0.735, 0.404, 0.930, 0.449), start=start, end=end, t0=0.26, t1=0.32, fill=LIGHT_GREEN, color=GREEN, label="الهدف: بيوت جديدة", stroke=0.7)
    _rect(b, "", segment_id, "cl-model-head", (0.520, 0.490, 0.930, 0.560), start=start, end=end, t0=0.36, t1=0.44, fill="#FFFFFF", color=PANEL_BORDER, label="الـ Classification Model بيتعلم Boundary", stroke=0.8)
    _rect(b, "", segment_id, "cl-b0", (0.520, 0.565, 0.720, 0.630), start=start, end=end, t0=0.42, t1=0.50, fill=LIGHT_BLUE, color=BLUE, label="إيميل عادي", stroke=0.9)
    _rect(b, "", segment_id, "cl-b1", (0.735, 0.565, 0.930, 0.630), start=start, end=end, t0=0.44, t1=0.52, fill=LIGHT_RED, color=RED, label="Spam", stroke=0.9)
    _line(b, "", segment_id, "cl-boundary", ((0.727, 0.558), (0.727, 0.637)), start=start, end=end, t0=0.48, t1=0.56, color=RED, stroke=2.6)
    shapes = (("خط", BLUE, LIGHT_BLUE), ("منحنى", AMBER, LIGHT_AMBER), ("سطح", GREEN, LIGHT_GREEN))
    boxes = ((0.790, 0.640, 0.930, 0.705), (0.655, 0.640, 0.780, 0.705), (0.520, 0.640, 0.645, 0.705))
    for index, ((label, color, fill), box) in enumerate(zip(shapes, boxes)):
        _rect(b, "", segment_id, f"cl-shape{index}", box, start=start, end=end, t0=0.68 + index * 0.04, t1=0.76 + index * 0.04, fill=fill, color=color, label=label, stroke=0.8)
    _rect(b, "", segment_id, "cl-note", (0.520, 0.715, 0.930, 0.775), start=start, end=end, t0=0.80, t1=0.88, fill="#FFFFFF", color=PANEL_BORDER, label="الحد ممكن يكون خط أو منحنى أو سطح", stroke=0.8)
    _rect(b, "", segment_id, "cl-footer", (0.520, 0.785, 0.930, 0.840), start=start, end=end, t0=0.88, t1=0.96, fill=LIGHT_BLUE, color=BLUE, label="فضاء الميزات عالي الأبعاد", stroke=0.8)


def _pro_classification_concept(
    b: _Builder, segment_id: str, start: float, end: float,
    excerpt: str, terms: tuple[str, ...], *, language: str,
) -> None:
    """Classification follows the approved narration.

    Sentence 1 names concrete categories. Sentence 2 shows a learned boundary
    separating spam from ordinary email. Sentence 3 shows that the boundary can
    be a line, a curve, or a surface.
    """
    rtl = language.startswith("ar")
    _rect(b, "", segment_id, "cl-title", (0.515, 0.220, 0.945, 0.270), start=start, end=end, t0=0.01, t1=0.06, fill="#FFFFFF", color=PANEL_BORDER, label=_msg(language, "CLASSIFICATION: PREDICT A CATEGORY", "التصنيف: توقع فئة"), stroke=0.8)
    items = (
        (_msg(language, "SPAM\nNOT SPAM", "Spam\nمش Spam"), RED, LIGHT_RED),
        (_msg(language, "CAT\nDOG", "قطة\nكلب"), AMBER, LIGHT_AMBER),
        (_msg(language, "RISK\nLOW / HIGH", "خطر\nمنخفض / عالي"), BLUE, LIGHT_BLUE),
    )
    positions = [(0.520, 0.655), (0.668, 0.803), (0.816, 0.945)]
    if rtl:
        positions = list(reversed(positions))
    for index, ((label, color, fill), (x0, x1)) in enumerate(zip(items, positions)):
        _rect(b, "", segment_id, f"cl-ex{index}", (x0, 0.282, x1, 0.382), start=start, end=end, t0=0.06 + index * 0.09, t1=0.14 + index * 0.09, fill=fill, color=color, label=label, stroke=1.0)
    _line(b, "", segment_id, "cl-x", ((0.555, 0.650), (0.930, 0.650)), start=start, end=end, t0=0.34, t1=0.39, color=SLATE, stroke=1.8)
    _line(b, "", segment_id, "cl-y", ((0.555, 0.650), (0.555, 0.400)), start=start, end=end, t0=0.35, t1=0.40, color=SLATE, stroke=1.8)
    class_a = ((0.600, 0.465), (0.640, 0.525), (0.680, 0.460), (0.620, 0.575), (0.700, 0.535))
    class_b = ((0.800, 0.520), (0.840, 0.570), (0.880, 0.490), (0.820, 0.610), (0.900, 0.590))
    for index, (x, y) in enumerate(class_a):
        _circle(b, "", segment_id, f"cl-a{index}", (x, y), 0.012, start=start, end=end, t0=0.36 + index * 0.025, t1=0.42 + index * 0.025, color=RED, fill=LIGHT_RED, stroke=1.4)
    for index, (x, y) in enumerate(class_b):
        suffix = "cl-new" if index == len(class_b) - 1 else f"cl-b{index}"
        _rect(b, "", segment_id, suffix, (x - 0.010, y - 0.010, x + 0.010, y + 0.010), start=start, end=end, t0=0.42 + index * 0.025, t1=0.48 + index * 0.025, fill=LIGHT_BLUE, color=BLUE, label=None, stroke=1.2)
    _line(b, "", segment_id, "cl-boundary", ((0.730, 0.405), (0.780, 0.650)), start=start, end=end, t0=0.44, t1=0.56, color=SLATE, stroke=2.6)
    _rect(b, "", segment_id, "cl-a-label", (0.565, 0.402, 0.675, 0.446), start=start, end=end, t0=0.50, t1=0.58, fill=LIGHT_RED, color=RED, label=_msg(language, "Spam", "Spam"), stroke=0.8)
    _rect(b, "", segment_id, "cl-b-label", (0.820, 0.402, 0.930, 0.446), start=start, end=end, t0=0.52, t1=0.60, fill=LIGHT_BLUE, color=BLUE, label=_msg(language, "Not spam", "مش Spam"), stroke=0.8)
    _rect(b, "", segment_id, "cl-note", (0.555, 0.730, 0.930, 0.780), start=start, end=end, t0=0.56, t1=0.64, fill="#FFFFFF", color=PANEL_BORDER, label=_msg(language, "The boundary separates spam from ordinary email.", "الحد بيفصل الـ Spam عن الإيميل العادي."), stroke=0.8)
    shapes = (
        (_msg(language, "Line", "خط"), BLUE, LIGHT_BLUE),
        (_msg(language, "Curve", "منحنى"), AMBER, LIGHT_AMBER),
        (_msg(language, "Surface", "سطح"), GREEN, LIGHT_GREEN),
    )
    boxes = ((0.520, 0.660, 0.645, 0.712), (0.660, 0.660, 0.785, 0.712), (0.800, 0.660, 0.930, 0.712))
    if rtl:
        boxes = tuple(reversed(boxes))
    for index, ((label, color, fill), box) in enumerate(zip(shapes, boxes)):
        _rect(b, "", segment_id, f"cl-shape{index}", box, start=start, end=end, t0=0.68 + index * 0.04, t1=0.76 + index * 0.04, fill=fill, color=color, label=label, stroke=0.8)

def _pro_classification_price(
    b: _Builder, segment_id: str, start: float, end: float,
    excerpt: str, terms: tuple[str, ...], *, language: str,
) -> None:
    """English price-band variant.

    The English narration ends by contrasting a continuous price with a
    low/medium/high band. A boundary diagram cannot show that distinction, so
    this composition uses one price axis, three bands, and the resulting
    category label.
    """
    _rect(b, "", segment_id, "cl-price-title", (0.515, 0.225, 0.945, 0.275), start=start, end=end, t0=0.015, t1=0.08, fill="#FFFFFF", color=PANEL_BORDER, label="PRICE → CATEGORY", stroke=0.8)
    _line(b, "", segment_id, "cl-price-axis", ((0.550, 0.470), (0.930, 0.470)), start=start, end=end, t0=0.06, t1=0.16, color=SLATE, stroke=1.8)
    bands = (
        ("cl-price-band0", 0.550, 0.664, "LOW\n$0-150k", LIGHT_GREEN, GREEN),
        ("cl-price-band1", 0.664, 0.778, "MEDIUM\n$150-300k", LIGHT_AMBER, AMBER),
        ("cl-price-band2", 0.778, 0.930, "HIGH\n$300k+", LIGHT_RED, RED),
    )
    for index, (suffix, left, right, label, fill, color) in enumerate(bands):
        _rect(b, "", segment_id, suffix, (left, 0.390, right, 0.455), start=start, end=end, t0=0.10 + index * 0.06, t1=0.22 + index * 0.06, fill=fill, color=color, label=label, stroke=1.0)
    for index, (x, label) in enumerate(((0.530, "$0"), (0.625, "$150k"), (0.745, "$300k"), (0.885, "$500k"))):
        _rect(b, "", segment_id, f"cl-price-tick{index}", (x, 0.478, x + 0.065, 0.512), start=start, end=end, t0=0.18 + index * 0.03, t1=0.28 + index * 0.03, fill="#FFFFFF", color=PANEL_BORDER, label=label, stroke=0.5)
    marker_x = 0.550 + (240.0 / 500.0) * (0.930 - 0.550)
    _line(b, "", segment_id, "cl-price-marker", ((marker_x, 0.455), (marker_x, 0.470)), start=start, end=end, t0=0.36, t1=0.46, kind="draw_line", color=AMBER, stroke=2.0)
    _circle(b, "", segment_id, "cl-price-dot", (marker_x, 0.470), 0.010, start=start, end=end, t0=0.34, t1=0.44, color=AMBER, fill=LIGHT_AMBER, stroke=2.0)
    _rect(b, "", segment_id, "cl-price-label", (0.690, 0.345, 0.785, 0.380), start=start, end=end, t0=0.40, t1=0.50, fill="#FFFFFF", color=AMBER, label="$240k", stroke=0.6)
    _rect(b, "", segment_id, "cl-reg-card", (0.545, 0.535, 0.725, 0.620), start=start, end=end, t0=0.52, t1=0.66, fill=LIGHT_BLUE, color=BLUE, label="Regression\n$240k", stroke=1.0)
    _line(b, "", segment_id, "cl-task-arrow", ((0.727, 0.577), (0.755, 0.577)), start=start, end=end, t0=0.62, t1=0.70, kind="draw_arrow", color=SLATE, stroke=1.6)
    _rect(b, "", segment_id, "cl-class-card", (0.760, 0.535, 0.935, 0.620), start=start, end=end, t0=0.64, t1=0.78, fill=LIGHT_AMBER, color=AMBER, label="Classification\nMEDIUM", stroke=1.0)
    _rect(b, "", segment_id, "cl-price-note", (0.545, 0.650, 0.935, 0.710), start=start, end=end, t0=0.78, t1=0.92, fill="#FFFFFF", color=PANEL_BORDER, label="Same price. The band creates the label.", stroke=0.8)


def _pro_regression(
    b: _Builder, segment_id: str, start: float, end: float,
    excerpt: str, terms: tuple[str, ...], *, language: str,
) -> None:
    """Linear regression: split, fit, residuals, and MAE."""
    _rect(b, "", segment_id, "rg-title", (0.515, 0.205, 0.945, 0.270), start=start, end=end, t0=0.01, t1=0.06, fill="#FFFFFF", color=PANEL_BORDER, label=_msg(language, "LINEAR REGRESSION: FIT, PREDICT, MEASURE", "الانحدار الخطي: لائم، توقع، قِس"), stroke=0.8)
    _line(b, "", segment_id, "rg-x", ((0.555, 0.625), (0.930, 0.625)), start=start, end=end, t0=0.02, t1=0.07, color=SLATE, stroke=1.8)
    _line(b, "", segment_id, "rg-y", ((0.555, 0.625), (0.555, 0.330)), start=start, end=end, t0=0.03, t1=0.08, color=SLATE, stroke=1.8)
    _rect(b, "", segment_id, "rg-y-axislabel", (0.505, 0.340, 0.558, 0.395), start=start, end=end, t0=0.05, t1=0.11, fill="#FFFFFF", color=PANEL_BORDER, label=_msg(language, "Price", "السعر"), stroke=0.7)
    _rect(b, "", segment_id, "rg-x-axislabel", (0.810, 0.570, 0.930, 0.620), start=start, end=end, t0=0.05, t1=0.11, fill="#FFFFFF", color=PANEL_BORDER, label=_msg(language, "Area", "المساحة"), stroke=0.7)
    _rect(b, "", segment_id, "rg-train-chip", (0.595, 0.276, 0.735, 0.322), start=start, end=end, t0=0.04, t1=0.10, fill=LIGHT_BLUE, color=BLUE, label=_msg(language, "Train 80%", "تدريب 80%"), stroke=0.7)
    _rect(b, "", segment_id, "rg-test-chip", (0.750, 0.276, 0.890, 0.322), start=start, end=end, t0=0.06, t1=0.12, fill=LIGHT_AMBER, color=AMBER, label=_msg(language, "Test 20%", "اختبار 20%"), stroke=0.7)
    train_points = ((0.600,0.565),(0.660,0.525),(0.710,0.490),(0.760,0.450),(0.810,0.410))
    test_points = ((0.865,0.380),(0.905,0.360))
    for i, (x,y) in enumerate(train_points):
        _circle(b, "", segment_id, f"rg-p{i}", (x,y), 0.010, start=start, end=end, t0=0.10 + i*0.03, t1=0.18 + i*0.03, color=BLUE, fill=LIGHT_BLUE, stroke=1.0)
    for i, (x,y) in enumerate(test_points):
        _circle(b, "", segment_id, f"rg-p{len(train_points)+i}", (x,y), 0.010, start=start, end=end, t0=0.26 + i*0.03, t1=0.34 + i*0.03, color=AMBER, fill=LIGHT_AMBER, stroke=1.2)
    _line(b, "", segment_id, "rg-fit", ((0.585,0.590),(0.920,0.340)), start=start, end=end, t0=0.34, t1=0.48, color=GREEN, stroke=2.8)
    fit_y = lambda x: 0.590 - (0.250 / 0.335) * (x - 0.585)
    for i, (x,y) in enumerate((train_points[1], train_points[3], test_points[0])):
        _line(b, "", segment_id, f"rg-res{i}", ((x,y),(x,fit_y(x))), start=start, end=end, t0=0.48 + i*0.04, t1=0.55 + i*0.04, color=RED, stroke=1.3)
    _circle(b, "", segment_id, "rg-new", (0.905, 0.3514), 0.014, start=start, end=end, t0=0.58, t1=0.66, color=GREEN, fill=LIGHT_GREEN, stroke=1.8)
    _rect(b, "", segment_id, "rg-newlabel", (0.790, 0.455, 0.900, 0.500), start=start, end=end, t0=0.60, t1=0.68, fill="#FFFFFF", color=GREEN, label=_msg(language, "prediction", "توقع"), stroke=0.7)
    _rect(b, "", segment_id, "rg-mae", (0.555, 0.690, 0.930, 0.740), start=start, end=end, t0=0.66, t1=0.76, fill=LIGHT_GREEN, color=GREEN, label=_msg(language, "MAE = average |actual - predicted|", "MAE = متوسط |الفرق بين الحقيقي والمتوقع|"), stroke=0.8)
    _rect(b, "", segment_id, "rg-mae-value", (0.555, 0.750, 0.930, 0.800), start=start, end=end, t0=0.74, t1=0.86, fill="#FFFFFF", color=PANEL_BORDER, label="(13k + 12k + 6k) / 3 = 10.3k", stroke=0.7)


def _pro_gradient_descent(
    b: _Builder, segment_id: str, start: float, end: float,
    excerpt: str, terms: tuple[str, ...], *, language: str,
) -> None:
    _line(b,"",segment_id,"gd-x",((0.540,0.650),(0.935,0.650)),start=start,end=end,t0=0.01,t1=0.07,color=SLATE,stroke=1.8)
    _line(b,"",segment_id,"gd-y",((0.540,0.650),(0.540,0.245)),start=start,end=end,t0=0.03,t1=0.09,color=SLATE,stroke=1.8)
    _rect(b,"",segment_id,"gd-xlabel",(0.810,0.655,0.930,0.705),start=start,end=end,t0=0.10,t1=0.18,fill="#FFFFFF",color=PANEL_BORDER,label=_msg(language,"Parameter","المعامل"),stroke=0.7)
    _rect(b,"",segment_id,"gd-ylabel",(0.500,0.250,0.558,0.295),start=start,end=end,t0=0.12,t1=0.20,fill="#FFFFFF",color=PANEL_BORDER,label=_msg(language,"Loss","الخسارة"),stroke=0.7)
    loss = ((0.55,0.34),(0.61,0.48),(0.67,0.57),(0.73,0.58),(0.78,0.52),(0.84,0.37),(0.93,0.31))
    _line(b,"",segment_id,"gd-curve",loss,start=start,end=end,t0=0.04,t1=0.18,color=BLUE,stroke=3.0)
    steps=((0.60,0.47),(0.66,0.56),(0.72,0.58),(0.76,0.555),(0.805,0.46))
    for i,(x,y) in enumerate(steps):
        _circle(b,"",segment_id,f"gd-step{i}",(x,y),0.010,start=start,end=end,t0=0.18+i*0.04,t1=0.25+i*0.04,color=AMBER,fill=LIGHT_AMBER,stroke=1.6)
        if i<len(steps)-1:
            _line(b,"",segment_id,f"gd-arr{i}",((x+0.010,y),(steps[i+1][0]-0.010,steps[i+1][1])),start=start,end=end,t0=0.24+i*0.04,t1=0.31+i*0.04,kind="draw_arrow",color=AMBER,stroke=1.4)
    # The third step is the true bottom of the loss valley. Ring that point,
    # not the later overshoot on the rising right-hand slope.
    _circle(b,"",segment_id,"gd-min",(0.720,0.580),0.024,start=start,end=end,t0=0.30,t1=0.38,color=GREEN,stroke=2.4)
    _rect(b,"",segment_id,"gd-min-label",(0.555,0.665,0.715,0.715),start=start,end=end,t0=0.34,t1=0.42,fill=LIGHT_GREEN,color=GREEN,label=_msg(language,"minimum","أقل خسارة"),stroke=0.8)
    _rect(b,"",segment_id,"gd-overshoot",(0.790,0.390,0.930,0.440),start=start,end=end,t0=0.70,t1=0.80,fill=LIGHT_RED,color=RED,label=_msg(language,"too-large step","خطوة كبيرة أوي"),stroke=0.7)
    _rect(b,"",segment_id,"gd-note",(0.540,0.735,0.935,0.790),start=start,end=end,t0=0.86,t1=0.95,fill=LIGHT_AMBER,color=AMBER,label=_msg(language,"Learning rate controls the step size.","معدل التعلم بيتحكم في حجم الخطوة."),stroke=0.8)


def _pro_training_loop(
    b: _Builder, segment_id: str, start: float, end: float,
    excerpt: str, terms: tuple[str, ...], *, language: str,
) -> None:
    rtl = language.startswith("ar")
    _rect(b, "", segment_id, "tl-title", (0.515, 0.225, 0.945, 0.270), start=start, end=end, t0=0.01, t1=0.06, fill="#FFFFFF", color=PANEL_BORDER, label=_msg(language, "ONE TRAINING STEP", "خطوة تدريب واحدة"), stroke=0.8)
    stages = (
        (_msg(language, "Batch", "دفعة"), BLUE, LIGHT_BLUE),
        (_msg(language, "Forward", "تمرير"), BLUE, LIGHT_BLUE),
        (_msg(language, "Loss", "خسارة"), AMBER, LIGHT_AMBER),
        (_msg(language, "Backward", "رجوع"), RED, LIGHT_RED),
        (_msg(language, "Update", "تحديث"), GREEN, LIGHT_GREEN),
    )
    xs = [0.520 + i * 0.086 for i in range(5)]
    if rtl:
        xs = list(reversed(xs))
    width = 0.074
    top, bottom = 0.330, 0.425
    for i, (label, color, fill) in enumerate(stages):
        x = xs[i]
        _rect(b, "", segment_id, f"tl-node{i}", (x, top, x + width, bottom), start=start, end=end, t0=0.04 + i * 0.05, t1=0.12 + i * 0.05, fill=fill, color=color, label=label, stroke=1.2)
        if i < 4:
            left = x + width if not rtl else x
            right = xs[i + 1] if not rtl else xs[i + 1] + width
            _line(b, "", segment_id, f"tl-arrow{i}", ((left + 0.004, (top + bottom) / 2), (right - 0.004, (top + bottom) / 2)), start=start, end=end, t0=0.30 + i * 0.05, t1=0.38 + i * 0.05, kind="draw_arrow", color=SLATE, stroke=1.8)
    batch_x = xs[0] + width / 2
    update_x = xs[4] + width / 2
    _line(b, "", segment_id, "tl-return-a", ((update_x, bottom + 0.004), (update_x, 0.495)), start=start, end=end, t0=0.68, t1=0.76, color=SLATE, stroke=1.4)
    _line(b, "", segment_id, "tl-return-b", ((update_x, 0.495), (batch_x, 0.495)), start=start, end=end, t0=0.74, t1=0.82, color=SLATE, stroke=1.4)
    _line(b, "", segment_id, "tl-return-c", ((batch_x, 0.495), (batch_x, bottom + 0.006)), start=start, end=end, t0=0.80, t1=0.88, kind="draw_arrow", color=GREEN, stroke=1.8)
    _rect(b, "", segment_id, "tl-center", (0.680, 0.505, 0.780, 0.550), start=start, end=end, t0=0.82, t1=0.90, fill="#FFFFFF", color=PANEL_BORDER, label=_msg(language, "repeat", "كرر"), stroke=0.8)
    _rect(b, "", segment_id, "tl-grad", (xs[3] - 0.008, 0.445, xs[3] + width + 0.008, 0.485), start=start, end=end, t0=0.64, t1=0.72, fill=LIGHT_GREEN, color=GREEN, label=_msg(language, "gradient", "Gradient"), stroke=0.7)
    _rect(b, "", segment_id, "tl-random", (batch_x - 0.058, 0.282, batch_x + 0.058, 0.322), start=start, end=end, t0=0.02, t1=0.08, fill="#FFFFFF", color=BLUE, label=_msg(language, "random weights", "Weights عشوائية"), stroke=0.7)
    _rect(b, "", segment_id, "tl-note", (0.540, 0.570, 0.935, 0.620), start=start, end=end, t0=0.88, t1=0.95, fill=LIGHT_GREEN, color=GREEN, label=_msg(language, "Every batch updates the same weights.", "كل دفعة بتحدّث نفس الأوزان."), stroke=0.8)

def _pro_inference(
    b: _Builder, segment_id: str, start: float, end: float,
    excerpt: str, terms: tuple[str, ...], *, language: str,
) -> None:
    _rect(b,"",segment_id,"inf-client",(0.515,0.300,0.630,0.420),start=start,end=end,t0=0.03,t1=0.12,fill=LIGHT_BLUE,color=BLUE,label=_msg(language,"Request","طلب"),stroke=1.2)
    _rect(b,"",segment_id,"inf-data",(0.515,0.470,0.630,0.590),start=start,end=end,t0=0.10,t1=0.20,fill="#FFFFFF",color=PANEL_BORDER,label=_msg(language,"Features","الميزات"),stroke=0.8)
    _rect(b,"",segment_id,"inf-api",(0.660,0.300,0.780,0.470),start=start,end=end,t0=0.18,t1=0.28,fill=LIGHT_AMBER,color=AMBER,label=_msg(language,"Service API","خدمة"),stroke=1.4)
    _rect(b,"",segment_id,"inf-model",(0.665,0.485,0.775,0.590),start=start,end=end,t0=0.26,t1=0.36,fill=LIGHT_GREEN,color=GREEN,label=_msg(language,"Trained model","موديل متدرّب"),stroke=1.4)
    _rect(b,"",segment_id,"inf-out",(0.810,0.360,0.935,0.500),start=start,end=end,t0=0.42,t1=0.54,fill=LIGHT_GREEN,color=GREEN,label=_msg(language,"Prediction","التوقع"),stroke=1.4)
    _line(b,"",segment_id,"inf-a",((0.633,0.360),(0.656,0.360)),start=start,end=end,t0=0.30,t1=0.38,kind="draw_arrow",color=SLATE,stroke=1.5)
    _line(b,"",segment_id,"inf-b",((0.783,0.390),(0.806,0.390)),start=start,end=end,t0=0.46,t1=0.54,kind="draw_arrow",color=GREEN,stroke=1.8)
    _line(b,"",segment_id,"inf-c",((0.720,0.477),(0.720,0.360)),start=start,end=end,t0=0.54,t1=0.62,kind="draw_arrow",color=AMBER,stroke=1.4)
    _rect(b,"",segment_id,"inf-latency",(0.650,0.620,0.790,0.670),start=start,end=end,t0=0.66,t1=0.76,fill=LIGHT_AMBER,color=AMBER,label=_msg(language,"latency","زمن الاستجابة"),stroke=0.8)
    _rect(b,"",segment_id,"inf-note",(0.515,0.710,0.935,0.780),start=start,end=end,t0=0.80,t1=0.92,fill="#FFFFFF",color=PANEL_BORDER,label=_msg(language,"One request enters; one prediction leaves.","طلب واحد يدخل، وتوقع واحد يخرج."),stroke=0.8)


def _pro_generalization(
    b: _Builder, segment_id: str, start: float, end: float,
    excerpt: str, terms: tuple[str, ...], *, language: str,
) -> None:
    _rect(b,"",segment_id,"gen-train",(0.515,0.270,0.665,0.500),start=start,end=end,t0=0.03,t1=0.12,fill=LIGHT_BLUE,color=BLUE,label=_msg(language,"Seen training examples","أمثلة التدريب"),stroke=1.2)
    _rect(b,"",segment_id,"gen-unseen",(0.795,0.270,0.945,0.500),start=start,end=end,t0=0.12,t1=0.22,fill=LIGHT_AMBER,color=AMBER,label=_msg(language,"Unseen test examples","أمثلة جديدة"),stroke=1.2)
    _rect(b,"",segment_id,"gen-model",(0.680,0.300,0.780,0.410),start=start,end=end,t0=0.28,t1=0.38,fill=LIGHT_GREEN,color=GREEN,label=_msg(language,"Model","موديل"),stroke=1.4)
    _line(b,"",segment_id,"gen-a",((0.668,0.330),(0.677,0.330)),start=start,end=end,t0=0.38,t1=0.44,kind="draw_arrow",color=BLUE,stroke=1.4)
    _line(b,"",segment_id,"gen-b",((0.783,0.330),(0.792,0.330)),start=start,end=end,t0=0.44,t1=0.50,kind="draw_arrow",color=GREEN,stroke=1.4)
    _rect(b,"",segment_id,"gen-bar-train",(0.540,0.580,0.730,0.620),start=start,end=end,t0=0.52,t1=0.64,fill=LIGHT_GREEN,color=GREEN,label=_msg(language,"train 0.95","تدريب 0.95"),stroke=0.8)
    _rect(b,"",segment_id,"gen-bar-test",(0.540,0.640,0.680,0.680),start=start,end=end,t0=0.60,t1=0.72,fill=LIGHT_RED,color=RED,label=_msg(language,"test 0.72","اختبار 0.72"),stroke=0.8)
    _rect(b,"",segment_id,"gen-gap",(0.740,0.600,0.935,0.680),start=start,end=end,t0=0.72,t1=0.84,fill=LIGHT_RED,color=RED,label=_msg(language,"generalization gap","فرق التعميم"),stroke=1.0)
    _rect(b,"",segment_id,"gen-note",(0.540,0.735,0.935,0.785),start=start,end=end,t0=0.84,t1=0.94,fill="#FFFFFF",color=PANEL_BORDER,label=_msg(language,"The test score is the honest estimate.","نتيجة الاختبار هي التقدير الصادق."),stroke=0.8)


def _pro_leakage(
    b: _Builder, segment_id: str, start: float, end: float,
    excerpt: str, terms: tuple[str, ...], *, language: str,
) -> None:
    rtl = language.startswith("ar")
    _rect(b,"",segment_id,"lk-title",(0.515,0.205,0.945,0.280),start=start,end=end,t0=0.01,t1=0.06,fill=LIGHT_RED,color=RED,label=_msg(language,"LEAKAGE: FUTURE INFORMATION ENTERS TRAINING","تسريب: بيانات المستقبل تدخل التدريب"),stroke=0.9)
    stages=(_msg(language,"Split","تقسيم"),_msg(language,"Preprocess","تجهيز"),_msg(language,"Train","تدريب"),_msg(language,"Evaluate","تقييم"))
    xs = [0.520 + i * 0.100 for i in range(4)]
    if rtl:
        xs = list(reversed(xs))
    for i,(x,label) in enumerate(zip(xs, stages)):
        _rect(b,"",segment_id,f"lk-stage{i}",(x,0.286,x+0.090,0.360),start=start,end=end,t0=0.05+i*0.05,t1=0.15+i*0.05,fill=LIGHT_BLUE,color=BLUE,label=label,stroke=0.9)
        if i < 3:
            if rtl:
                points = ((x - 0.004, 0.323), (xs[i+1] + 0.094, 0.323))
            else:
                points = ((x + 0.094, 0.323), (xs[i+1] - 0.004, 0.323))
            _line(b,"",segment_id,f"lk-stage-arrow{i}",points,start=start,end=end,t0=0.20+i*0.04,t1=0.27+i*0.04,kind="draw_arrow",color=SLATE,stroke=1.3)
    if rtl:
        _rect(b,"",segment_id,"lk-test",(0.745,0.535,0.925,0.615),start=start,end=end,t0=0.12,t1=0.22,fill=LIGHT_AMBER,color=AMBER,label=_msg(language,"Test / future data","بيانات الاختبار"),stroke=1.2)
        _line(b,"",segment_id,"lk-leak",((0.745,0.565),(0.790,0.345)),start=start,end=end,t0=0.18,t1=0.32,kind="draw_arrow",color=RED,stroke=2.6)
        _rect(b,"",segment_id,"lk-bad",(0.520,0.618,0.710,0.685),start=start,end=end,t0=0.24,t1=0.36,fill=LIGHT_RED,color=RED,label=_msg(language,"Preprocessing sees the test set","التجهيز شاف الاختبار"),stroke=1.2)
        ex_x0, ex_x1 = 0.520, 0.710
    else:
        _rect(b,"",segment_id,"lk-test",(0.520,0.535,0.700,0.615),start=start,end=end,t0=0.12,t1=0.22,fill=LIGHT_AMBER,color=AMBER,label=_msg(language,"Test / future data","بيانات الاختبار"),stroke=1.2)
        _line(b,"",segment_id,"lk-leak",((0.700,0.565),(0.660,0.345)),start=start,end=end,t0=0.18,t1=0.32,kind="draw_arrow",color=RED,stroke=2.6)
        _rect(b,"",segment_id,"lk-bad",(0.745,0.618,0.935,0.685),start=start,end=end,t0=0.24,t1=0.36,fill=LIGHT_RED,color=RED,label=_msg(language,"Preprocessing sees the test set","التجهيز شاف الاختبار"),stroke=1.2)
        ex_x0, ex_x1 = 0.745, 0.935
    _rect(b,"",segment_id,"lk-ex-title",(ex_x0,0.370,ex_x1,0.417),start=start,end=end,t0=0.34,t1=0.44,fill="#FFFFFF",color=PANEL_BORDER,label=_msg(language,"Leakage examples","أمثلة التسريب"),stroke=0.7)
    examples=(
        (_msg(language,"1  Scale before split","1  Scaling قبل التقسيم")),
        (_msg(language,"2  Later patient records","2  سجلات المريض اللاحقة")),
        (_msg(language,"3  ID correlated with label","3  Identifier مرتبط بالـ Label")),
    )
    for i,label in enumerate(examples):
        _rect(b,"",segment_id,f"lk-ex{i}",(ex_x0,0.425+i*0.060,ex_x1,0.482+i*0.060),start=start,end=end,t0=0.36+i*0.04,t1=0.46+i*0.04,fill=LIGHT_RED if i==2 else "#FFFFFF",color=RED if i==2 else PANEL_BORDER,label=label,stroke=0.7)
    _rect(b,"",segment_id,"lk-result",(0.520,0.690,0.935,0.755),start=start,end=end,t0=0.68,t1=0.78,fill=LIGHT_RED,color=RED,label=_msg(language,"near-perfect validation → collapse in production","نتيجة شبه مثالية ثم فشل في الإنتاج"),stroke=1.0)
    _rect(b,"",segment_id,"lk-fix",(0.520,0.765,0.935,0.830),start=start,end=end,t0=0.80,t1=0.88,fill=LIGHT_GREEN,color=GREEN,label=_msg(language,"Fit preprocessing inside each train fold only.","اتعلم التجهيز جوّه تدريب فقط."),stroke=0.8)

def _pro_precision_recall(
    b: _Builder, segment_id: str, start: float, end: float,
    excerpt: str, terms: tuple[str, ...], *, language: str,
) -> None:
    _rect(b,"",segment_id,"pr-title",(0.515,0.215,0.945,0.275),start=start,end=end,t0=0.01,t1=0.06,fill="#FFFFFF",color=PANEL_BORDER,label=_msg(language,"PRECISION, RECALL, AND ACCURACY","الدقة والاستدعاء والـ Accuracy"),stroke=0.8)
    _rect(b,"",segment_id,"pr-col-spam-axis",(0.590,0.280,0.710,0.342),start=start,end=end,t0=0.03,t1=0.10,fill="#FFFFFF",color=PANEL_BORDER,label=_msg(language,"Predicted spam","متوقع: سبام"),stroke=0.6)
    _rect(b,"",segment_id,"pr-col-normal-axis",(0.715,0.280,0.835,0.342),start=start,end=end,t0=0.04,t1=0.11,fill="#FFFFFF",color=PANEL_BORDER,label=_msg(language,"Predicted normal","متوقع: عادي"),stroke=0.6)
    _rect(b,"",segment_id,"pr-row-spam-axis",(0.515,0.348,0.585,0.418),start=start,end=end,t0=0.05,t1=0.12,fill="#FFFFFF",color=PANEL_BORDER,label=_msg(language,"Actual spam","فعلي: سبام"),stroke=0.6)
    _rect(b,"",segment_id,"pr-row-normal-axis",(0.515,0.423,0.585,0.493),start=start,end=end,t0=0.06,t1=0.13,fill="#FFFFFF",color=PANEL_BORDER,label=_msg(language,"Actual normal","فعلي: عادي"),stroke=0.6)
    cells=(("TP",0.590,0.348,"15",GREEN,LIGHT_GREEN),("FP",0.715,0.348,"5",RED,LIGHT_RED),("FN",0.590,0.423,"10",RED,LIGHT_RED),("TN",0.715,0.423,"70",GREEN,LIGHT_GREEN))
    for i,(code,x,y,count,color,fill) in enumerate(cells):
        _rect(b,"",segment_id,f"pr-{code}-cell",(x,y,x+0.120,y+0.070),start=start,end=end,t0=0.07+i*0.03,t1=0.14+i*0.03,fill=fill,color=color,label=f"{code} {count}",stroke=1.2)
    _rect(b,"",segment_id,"pr-precision-metric",(0.850,0.300,0.945,0.390),start=start,end=end,t0=0.16,t1=0.25,fill=LIGHT_GREEN,color=GREEN,label=_msg(language,"Precision 0.75\nTP / (TP + FP)","الدقة 0.75\nTP / (TP + FP)"),stroke=0.9)
    _rect(b,"",segment_id,"pr-recall-metric",(0.850,0.405,0.945,0.495),start=start,end=end,t0=0.38,t1=0.47,fill=LIGHT_AMBER,color=AMBER,label=_msg(language,"Recall 0.60\nTP / (TP + FN)","الاستدعاء 0.60\nTP / (TP + FN)"),stroke=0.9)
    _rect(b,"",segment_id,"pr-accuracy-metric",(0.850,0.510,0.945,0.600),start=start,end=end,t0=0.70,t1=0.82,fill=LIGHT_BLUE,color=BLUE,label=_msg(language,"Accuracy 0.85\n(TP + TN) / 100","الـ Accuracy 0.85\n(TP + TN) / 100"),stroke=0.9)
    _rect(b,"",segment_id,"pr-base",(0.515,0.505,0.835,0.580),start=start,end=end,t0=0.70,t1=0.82,fill="#FFFFFF",color=PANEL_BORDER,label=_msg(language,"Most emails are ordinary: 85 correct, 15 errors.","معظم الإيميلات عادية: 85 صح و15 غلط."),stroke=0.7)
    _rect(b,"",segment_id,"pr-highlight-p",(0.585,0.343,0.840,0.423),start=start,end=end,t0=0.20,t1=0.28,fill=None,color=AMBER,label=None,stroke=2.4)
    _rect(b,"",segment_id,"pr-highlight-r",(0.585,0.343,0.714,0.498),start=start,end=end,t0=0.42,t1=0.50,fill=None,color=AMBER,label=None,stroke=2.4)
    _rect(b,"",segment_id,"pr-note",(0.515,0.720,0.945,0.775),start=start,end=end,t0=0.72,t1=0.86,fill="#FFFFFF",color=PANEL_BORDER,label=_msg(language,"Precision asks about false alarms; recall asks about missed cases.","الدقة عن الإنذارات الكاذبة، والاستدعاء عن الحالات الفائتة."),stroke=0.8)

def _pro_clustering(
    b: _Builder, segment_id: str, start: float, end: float,
    excerpt: str, terms: tuple[str, ...], *, language: str,
) -> None:
    _line(b,"",segment_id,"cu-x",((0.550,0.650),(0.935,0.650)),start=start,end=end,t0=0.01,t1=0.07,color=SLATE,stroke=1.6)
    _line(b,"",segment_id,"cu-y",((0.550,0.650),(0.550,0.245)),start=start,end=end,t0=0.03,t1=0.09,color=SLATE,stroke=1.6)
    _rect(b,"",segment_id,"cu-xlabel",(0.735,0.655,0.930,0.715),start=start,end=end,t0=0.07,t1=0.13,fill="#FFFFFF",color=PANEL_BORDER,label=_msg(language,"Purchase frequency","تكرار الشراء"),stroke=0.6)
    _rect(b,"",segment_id,"cu-ylabel",(0.505,0.270,0.600,0.325),start=start,end=end,t0=0.07,t1=0.13,fill="#FFFFFF",color=PANEL_BORDER,label=_msg(language,"Avg spend","متوسط الإنفاق"),stroke=0.6)
    groups=(((0.62,0.32),(0.67,0.37),(0.64,0.42),(0.70,0.34)),((0.79,0.30),(0.84,0.36),(0.81,0.42),(0.87,0.33)),((0.69,0.53),(0.74,0.57),(0.71,0.61),(0.77,0.54)))
    colors=(BLUE,AMBER,GREEN)
    for gi,pts in enumerate(groups):
        for pi,(x,y) in enumerate(pts):
            _circle(b,"",segment_id,f"cu-p{gi}{pi}",(x,y),0.010,start=start,end=end,t0=0.08+gi*0.10+pi*0.03,t1=0.16+gi*0.10+pi*0.03,color=colors[gi],fill=colors[gi],stroke=0.8)
        cx=sum(p[0] for p in pts)/4; cy=sum(p[1] for p in pts)/4
        _circle(b,"",segment_id,f"cu-c{gi}",(cx,cy),0.024,start=start,end=end,t0=0.10+gi*0.03,t1=0.18+gi*0.03,color=colors[gi],fill=None,stroke=2.0)
        label_box = ((0.615,0.270,0.755,0.315),(0.765,0.250,0.905,0.295),(0.650,0.455,0.790,0.500))[gi]
        _rect(b,"",segment_id,f"cu-l{gi}",label_box,start=start,end=end,t0=0.22+gi*0.04,t1=0.32+gi*0.04,fill="#FFFFFF",color=colors[gi],label=_msg(language,f"Group {gi+1}",f"مجموعة {gi+1}"),stroke=0.8)
    _rect(b,"",segment_id,"cu-note",(0.550,0.745,0.935,0.800),start=start,end=end,t0=0.82,t1=0.92,fill=LIGHT_BLUE,color=BLUE,label=_msg(language,"No labels: group structure comes from similarity.","مفيش Labels: التجميع من التشابه."),stroke=0.8)


def _pro_deployment(
    b: _Builder, segment_id: str, start: float, end: float,
    excerpt: str, terms: tuple[str, ...], *, language: str,
) -> None:
    rtl = language.startswith("ar")
    if rtl:
        users_box = (0.800, 0.280, 0.935, 0.400)
        api_box = (0.660, 0.280, 0.760, 0.400)
        model_box = (0.515, 0.280, 0.620, 0.400)
        monitor_box = (0.760, 0.590, 0.935, 0.680)
        retrain_box = (0.515, 0.590, 0.690, 0.680)
    else:
        users_box = (0.515, 0.280, 0.620, 0.400)
        api_box = (0.660, 0.280, 0.760, 0.400)
        model_box = (0.800, 0.280, 0.935, 0.400)
        monitor_box = (0.515, 0.590, 0.730, 0.680)
        retrain_box = (0.760, 0.590, 0.935, 0.680)
    _rect(b,"",segment_id,"dp-users",users_box,start=start,end=end,t0=0.03,t1=0.12,fill=LIGHT_BLUE,color=BLUE,label=_msg(language,"Users / requests","مستخدمين"),stroke=1.0)
    _rect(b,"",segment_id,"dp-api",api_box,start=start,end=end,t0=0.10,t1=0.20,fill=LIGHT_AMBER,color=AMBER,label=_msg(language,"API","API"),stroke=1.2)
    _rect(b,"",segment_id,"dp-model",model_box,start=start,end=end,t0=0.18,t1=0.28,fill=LIGHT_GREEN,color=GREEN,label=_msg(language,"Model service","خدمة الموديل"),stroke=1.2)
    _rect(b,"",segment_id,"dp-pred",(0.660,0.460,0.810,0.550),start=start,end=end,t0=0.30,t1=0.42,fill=LIGHT_GREEN,color=GREEN,label=_msg(language,"Prediction","التوقع"),stroke=1.0)
    _rect(b,"",segment_id,"dp-monitor",monitor_box,start=start,end=end,t0=0.46,t1=0.58,fill=LIGHT_RED,color=RED,label=_msg(language,"Monitoring / drift","مراقبة / انحراف"),stroke=1.0)
    _rect(b,"",segment_id,"dp-retrain",retrain_box,start=start,end=end,t0=0.56,t1=0.68,fill=LIGHT_AMBER,color=AMBER,label=_msg(language,"Retrain","إعادة تدريب"),stroke=1.0)
    if rtl:
        serve = (((0.797,0.340),(0.763,0.340)), ((0.657,0.340),(0.623,0.340)))
        predict_arrow = ((0.568,0.405),(0.700,0.455))
        observe = ((0.735,0.550),(0.800,0.590))
        retrain_arrow = ((0.757,0.635),(0.693,0.635))
        redeploy = ((0.600,0.587),(0.600,0.405))
    else:
        serve = (((0.622,0.340),(0.657,0.340)), ((0.763,0.340),(0.797,0.340)))
        predict_arrow = ((0.865,0.405),(0.735,0.455))
        observe = ((0.690,0.550),(0.650,0.600))
        retrain_arrow = ((0.733,0.645),(0.757,0.645))
        redeploy = ((0.900,0.600),(0.900,0.405))
    _line(b,"",segment_id,"dp-a",serve[0],start=start,end=end,t0=0.30,t1=0.38,kind="draw_arrow",color=SLATE,stroke=1.5)
    _line(b,"",segment_id,"dp-b",serve[1],start=start,end=end,t0=0.38,t1=0.46,kind="draw_arrow",color=GREEN,stroke=1.5)
    _line(b,"",segment_id,"dp-c",predict_arrow,start=start,end=end,t0=0.48,t1=0.58,kind="draw_arrow",color=GREEN,stroke=1.4)
    _line(b,"",segment_id,"dp-feedback3",observe,start=start,end=end,t0=0.62,t1=0.70,kind="draw_arrow",color=RED,stroke=1.5)
    _line(b,"",segment_id,"dp-feedback1",retrain_arrow,start=start,end=end,t0=0.70,t1=0.76,kind="draw_arrow",color=RED,stroke=1.8)
    _line(b,"",segment_id,"dp-feedback2",redeploy,start=start,end=end,t0=0.76,t1=0.86,kind="draw_arrow",color=GREEN,stroke=1.8)
    if rtl:
        chips = (("dp-drift-chip",0.515,0.600,"انحراف",GREEN,LIGHT_GREEN),("dp-privacy-chip",0.605,0.695,"خصوصية",RED,LIGHT_RED),("dp-logs-chip",0.700,0.825,"سجلات وثقة",AMBER,LIGHT_AMBER),("dp-latency-chip",0.830,0.935,"زمن الاستجابة",BLUE,LIGHT_BLUE))
    else:
        chips = (("dp-latency-chip",0.515,0.620,"Latency",BLUE,LIGHT_BLUE),("dp-logs-chip",0.625,0.750,"Logs / confidence",AMBER,LIGHT_AMBER),("dp-privacy-chip",0.755,0.845,"Privacy",RED,LIGHT_RED),("dp-drift-chip",0.850,0.935,"Drift",GREEN,LIGHT_GREEN))
    for index, (suffix, x0, x1, label, color, fill) in enumerate(chips):
        _rect(b,"",segment_id,suffix,(x0,0.690,x1,0.755),start=start,end=end,t0=0.80+index*0.02,t1=0.88+index*0.02,fill=fill,color=color,label=label,stroke=0.6)
    _rect(b,"",segment_id,"dp-note",(0.515,0.765,0.935,0.820),start=start,end=end,t0=0.88,t1=0.96,fill="#FFFFFF",color=PANEL_BORDER,label=_msg(language,"Monitor predictions, detect drift, retrain, then redeploy.","راقب التوقعات، اكتشف الانحراف، أعد التدريب، ثم أعد النشر."),stroke=0.8)

def _pro_unsupported(
    b: _Builder, segment_id: str, start: float, end: float,
    excerpt: str, terms: tuple[str, ...], *, language: str,
) -> None:
    _rect(b,"",segment_id,"un-card",(0.515,0.255,0.945,0.690),start=start,end=end,t0=0.02,t1=0.12,fill="#FFFFFF",color=AMBER,label=None,stroke=2.0)
    _rect(b,"",segment_id,"un-chip",(0.535,0.275,0.790,0.330),start=start,end=end,t0=0.06,t1=0.16,fill=LIGHT_AMBER,color=AMBER,label=_msg(language,"VISUALIZATION NOT YET SUPPORTED","الرسم مش مدعوم لسه"),stroke=0.8)
    _rect(b,"",segment_id,"un-text",(0.545,0.360,0.915,0.610),start=start,end=end,t0=0.18,t1=0.34,fill="#FFFFFF",color="#FFFFFF",label=_short_complete_statement(excerpt,180),stroke=0.5)
    _rect(b,"",segment_id,"un-note",(0.535,0.640,0.925,0.690),start=start,end=end,t0=0.50,t1=0.64,fill=LIGHT_RED,color=RED,label=_msg(language,"Reported explicitly; no unrelated diagram shown.","اتبلغنا عنها؛ مفيش رسم غير مرتبط."),stroke=0.8)


def _professional_emphasis(
    b: _Builder,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    language: str,
) -> None:
    arabic = _is_arabic(language)
    _rect(b, "", segment_id, "pe-chip", (0.515, 0.225, 0.760, 0.278), start=start, end=end, t0=0.01, t1=0.08, fill=LIGHT_RED, color=RED, label=_msg(language, "COMMON MISCONCEPTION", "مفهوم خاطئ شائع"), stroke=1.0)
    _rect(b, "", segment_id, "pe-card", (0.515, 0.320, 0.945, 0.625), start=start, end=end, t0=0.06, t1=0.16, fill="#FFFFFF", color=RED, label=None, stroke=2.0)
    _rect(b, "", segment_id, "pe-bar", (0.515, 0.320, 0.527, 0.625), start=start, end=end, t0=0.10, t1=0.18, fill=RED, color=RED, label=None, stroke=0.5)
    _rect(b, "", segment_id, "pe-text", (0.540, 0.340, 0.928, 0.605), start=start, end=end, t0=0.16, t1=0.34, fill="#FFFFFF", color="#FFFFFF", label=_short_complete_statement(excerpt, 180), stroke=0.5)
    _warning_icon(b, segment_id, "pe-warning", (0.535, 0.545, 0.565, 0.585), start=start, end=end, t0=0.44, t1=0.54, color=RED)
    _rect(b, "", segment_id, "pe-check", (0.515, 0.680, 0.945, 0.745), start=start, end=end, t0=0.58, t1=0.72, fill=LIGHT_GREEN, color=GREEN, label=_msg(language, "Check the evidence before repeating the claim", "اختبر الدليل قبل ما تكرر الكلام"), stroke=1.0)


def _professionalize_actions(
    b: _Builder,
    start_index: int,
    start_fraction: float,
    end_fraction: float,
) -> None:
    """Apply motion primitives and distribute a composition across the beat."""
    span = max(1e-6, end_fraction - start_fraction)
    for action in b.actions[start_index:]:
        relative_start = (action.start_fraction - start_fraction) / span
        relative_end = (action.end_fraction - start_fraction) / span
        relative_start = max(0.0, min(1.0, relative_start))
        relative_end = max(relative_start, min(1.0, relative_end))
        action.start_fraction = round(
            start_fraction + span * (0.030 + relative_start * 0.72), 6
        )
        action.end_fraction = round(
            min(
                end_fraction,
                start_fraction + span * (0.030 + relative_end * 0.72),
            ),
            6,
        )
        if action.end_fraction < action.start_fraction:
            action.end_fraction = action.start_fraction
        action.easing = "ease_out"
        if action.action_type == "write_text" or action.action_type == "write_equation":
            continue
        if action.action_type == "draw_circle":
            action.motion = "scale_in"
            continue
        if action.action_type in {"draw_line", "draw_arrow", "draw_path", "erase"}:
            action.motion = "draw"
            continue
        if action.action_type == "draw_rectangle" and len(action.points) == 2:
            width = abs(action.points[1].x - action.points[0].x)
            height = abs(action.points[1].y - action.points[0].y)
            if height > width * 1.8:
                action.motion = "grow_up"
            elif width > height * 3.0:
                action.motion = "grow_right"
            elif width * height > 0.055:
                action.motion = "slide_up"
            elif width * height > 0.022:
                action.motion = "fade"
            else:
                action.motion = "scale_in"


def _professional_composition(
    b: _Builder,
    kind: str,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    language: str,
) -> None:
    if kind == "emphasis":
        _professional_emphasis(
            b, segment_id, start, end, excerpt, terms, language=language
        )
        return
    if kind == "data_collection":
        _pro_data_collection(b, segment_id, start, end, excerpt, terms, language=language)
        return
    if kind == "preprocessing":
        _pro_preprocessing(b, segment_id, start, end, excerpt, terms, language=language)
        return
    if kind == "feature_engineering":
        _pro_feature_engineering(b, segment_id, start, end, excerpt, terms, language=language)
        return
    if kind in {"regression", "linear_regression"}:
        _pro_regression(b, segment_id, start, end, excerpt, terms, language=language)
        return
    if kind == "classification":
        _pro_classification(b, segment_id, start, end, excerpt, terms, language=language)
        return
    if kind == "gradient_descent":
        _pro_gradient_descent(b, segment_id, start, end, excerpt, terms, language=language)
        return
    if kind == "training_loop":
        _pro_training_loop(b, segment_id, start, end, excerpt, terms, language=language)
        return
    if kind == "inference":
        _pro_inference(b, segment_id, start, end, excerpt, terms, language=language)
        return
    if kind == "generalization":
        _pro_generalization(b, segment_id, start, end, excerpt, terms, language=language)
        return
    if kind == "leakage":
        _pro_leakage(b, segment_id, start, end, excerpt, terms, language=language)
        return
    if kind == "precision_recall":
        _pro_precision_recall(b, segment_id, start, end, excerpt, terms, language=language)
        return
    if kind == "clustering":
        _pro_clustering(b, segment_id, start, end, excerpt, terms, language=language)
        return
    if kind == "deployment":
        _pro_deployment(b, segment_id, start, end, excerpt, terms, language=language)
        return
    if kind == "unsupported":
        _pro_unsupported(b, segment_id, start, end, excerpt, terms, language=language)
        return
    if kind == "confusion_matrix":
        _premium_confusion(b, segment_id, start, end, excerpt, terms, language=language)
        return
    if kind == "subgroup_gap":
        _subgroup_gap(b, segment_id, start, end, excerpt, terms, language=language)
        return
    if kind in {"spam", "dataset", "code", "recommend", "calibration", "workflow", "house", "network", "comparison", "loss_curve", "metrics"}:
        _premium_composition(b, kind, segment_id, start, end, excerpt, terms, language=language)
        return
    _premium_composition(
        b,
        kind,
        segment_id,
        start,
        end,
        excerpt,
        terms,
        language=language,
    )


def _premium_composition(
    b: _Builder,
    kind: str,
    segment_id: str,
    start: float,
    end: float,
    excerpt: str,
    terms: tuple[str, ...],
    *,
    language: str,
) -> None:
    lowered = excerpt.casefold()
    if kind == "network":
        _premium_network(b, segment_id, start, end, excerpt, terms, language=language)
    elif kind == "workflow":
        _premium_workflow(b, segment_id, start, end, excerpt, terms, language=language)
    elif kind == "deployment":
        _premium_workflow(b, segment_id, start, end, excerpt, terms, language=language, deployment=True)
    elif kind == "training_loop":
        _premium_workflow(b, segment_id, start, end, excerpt, terms, language=language)
    elif kind == "metrics":
        _premium_metrics(
            b, segment_id, start, end, excerpt, terms,
            mae_only=(
                ("mae" in lowered or "mean absolute error" in lowered)
                and not any(term in lowered for term in ("rmse", "root mean squared", "mean squared", "mse"))
            ),
            language=language,
        )
    elif kind == "loss_curve" or kind == "capacity":
        _premium_loss_curve(
            b, segment_id, start, end, excerpt, terms, language=language
        )
    elif kind in {"comparison", "spam_compare", "decision"}:
        _premium_comparison(b, segment_id, start, end, excerpt, terms)
    elif kind == "confusion":
        _premium_confusion(b, segment_id, start, end, excerpt, terms, language=language)
    elif kind == "concept":
        _premium_concept(b, segment_id, start, end, excerpt, terms, language=language)
    elif kind == "long_text":
        _premium_long_text(b, segment_id, start, end, excerpt, terms, language=language)
    elif kind == "spam":
        _spam(b, segment_id, start, end, excerpt, terms, language=language)
    elif kind == "house":
        _premium_house(
            b, segment_id, start, end, excerpt, terms, language=language,
            show_prediction=any(
                term in lowered
                for term in ("predict", "prediction", "estimate", "fit", "regression", "error")
            ),
        )
    elif kind == "code":
        _code(b, segment_id, start, end, excerpt, terms)
    elif kind == "dataset":
        _dataset(b, segment_id, start, end, excerpt, terms, language=language)
    elif kind == "calibration":
        _calibration(b, segment_id, start, end, excerpt, terms, language=language)
    elif kind == "split":
        _split(b, segment_id, start, end, excerpt, terms)
    elif kind == "clustering":
        _clustering(b, segment_id, start, end, excerpt, terms)
    elif kind == "recommend":
        _recommend(b, segment_id, start, end, excerpt, terms)
    elif kind == "summary":
        _summary(
            b, segment_id, start, end, excerpt, terms,
            labels=(
                ("مصفوفة الارتباك", "المجموعات", "المعايرة")
                if _is_arabic(language)
                else ("Confusion matrix", "Subgroups", "Calibration")
            ),
        )
    elif kind == "emphasis":
        _emphasis(b, segment_id, start, end, excerpt, terms)
    else:
        _concept(b, segment_id, start, end, excerpt, terms)


def _template_for(text: str, index: int) -> str:
    """Choose the visual that explains this spoken beat.

    Explicit procedural or technical language wins over illustrative nouns so
    that a sentence about a spam *workflow* becomes a workflow, while a
    sentence about a spam *example* becomes the email illustration.
    """
    lowered = f" {text.casefold()} "

    def has(*terms: str) -> bool:
        return any(_contains_term(text, term) for term in terms)
    if has(
        "python",
        "scikit",
        "sklearn",
        "dataframe",
        "train-test split",
        "fit(",
        "predict(",
        "kmeans",
        "بايثون",
    ):
        return "code"
    if has(
        "confusion matrix",
        "precision",
        "recall",
        "true positive",
        "false positive",
        "مصفوفة الارتباك",
    ):
        return "confusion"
    if has(
        "calibration",
        "reliability diagram",
        "calibration error",
        "المعايرة",
        "الكاليبريشن",
        "مخطط الموثوقية",
    ):
        return "calibration"
    if has(
        "training set",
        "validation set",
        "test set",
        "cross-validation",
        "cross validation",
        "fold",
        "split the rows",
        "نقسم البيانات",
        "قبل أي modeling",
        "قبل أي modelling",
        "التقسيم",
        "فولد",
    ):
        return "split"
    if has(
        "training curve",
        "validation loss",
        "learning rate",
        "loss surface",
        "منحنى التدريب",
        "معدل التعلم",
    ):
        return "loss_curve"
    if has(
        "capacity",
        "bias-variance",
        "bias variance",
        "memorize",
        "memorization",
        "too many parameters",
        "number of parameters",
        "السعة",
        "بيحفظ",
        "عدد الباراميترز",
        "generalization",
        "generalisation",
        "التعميم",
        "shortcut",
    ):
        return "capacity"
    if has(
        "gradient descent",
        "forward pass",
        "backprop",
        "backpropagation",
        "training loop",
        "optimizer",
        "optimiser",
        "mini-batch",
        "weight update",
        "update each weight",
        "التدريب loop",
        "الـ optimizer",
        "forward",
        "gradient",
        "بتعدل كل weight",
    ):
        return "training_loop"
    if has(
        "underfitting",
        "overfitting",
        "underfit",
        "overfit",
        "إفراط",
        "تقصير",
    ):
        return "loss_curve"
    if has(
        "deploy",
        "deployment",
        "production",
        "monitor",
        "drift",
        "retrain",
        "rollback",
        "latency",
        "dashboard",
        "النشر",
        "الإنتاج",
        "مراقبة",
        "drift",
    ):
        return "deployment"
    if has(
        "workflow",
        "pipeline",
        "preprocess",
        "خط الأنابيب",
        "سير العمل",
    ):
        return "workflow"
    if has(
        "paradigm",
        "choosing",
        "choose the",
        "choosing a paradigm",
        "feedback is available",
        "الاختيار",
        "الـ paradigm",
        "اختار",
        "اختيار الـ paradigm",
    ) and has("label", "labels", "supervised", "unsupervised", "reinforcement"):
        return "decision"
    if (
        has(
            "compare",
            "comparison",
            "versus",
            " vs ",
            "difference between",
            "traditional programming",
            "bias-variance",
            "مقارنة",
            "الفرق بين",
        )
        or (has("supervised") and has("unsupervised"))
        or (has("regression") and has("classification"))
        or (has("precision") and has("recall"))
    ):
        return "comparison"
    if has("spam", "سبام") and has(
        "not spam", "ordinary", "normal email", "ham", "مش سبام", "عادي"
    ):
        return "spam_compare"
    if has("spam", "سبام"):
        return "spam"
    if has(
        "house price",
        "house-price",
        "house's",
        "house",
        "sale price",
        "سعر البيت",
        "سعر بيت",
        "أسعار البيوت",
        "عقار",
        "مثال بيت",
    ):
        return "house"
    if has(
        "neural network",
        "neural networks",
        "شبكة عصبية",
        "طبقات",
        "activation function",
        "each unit multiplies",
        "weights",
        "bias",
        "neuron",
        "neurons",
        "طبقة",
        "أوزان",
    ):
        return "network"
    if has("clustering", "cluster", "تجميع"):
        return "clustering"
    if has("recommend", "recommender", "توصية"):
        return "recommend"
    if has(
        "misconception",
        "warning",
        "danger",
        "leakage",
        "leak",
        "shortcut",
        "مفاهيم خاطئة",
        "تحذير",
        "تسريب",
    ):
        return "emphasis"
    if has(
        "training is the process",
        "adjusting a model's parameters",
        "inference is using",
        "inference is the",
        "training adjusts",
        "training updates",
    ):
        return "workflow"
    if has(
        "accuracy",
        "metric",
        "mae",
        "rmse",
        "mse",
        "mean absolute error",
        "absolute error",
        "squared error",
        "دقة",
        "مقياس",
    ):
        return "metrics"
    if has(
        "dataset",
        "data set",
        "feature",
        "features",
        "sample",
        "table",
        "بيانات",
        "ميزات",
        "ميزة",
        "تسمية",
        "عينة",
        "جدول",
        "structured",
        "unstructured",
        "أنواع البيانات",
        "جداول",
    ):
        return "dataset"
    if has("summary", "recap", "in short", "خلاصة", "باختصار", "صورة كاملة"):
        return "summary"
    if has("loss", "gradient", "backprop", "epoch", "mini-batch", "batch", "خسارة", "انحدار"):
        return "loss_curve"
    if has("supervised", "unsupervised", "reinforcement", "مراقب", "غير مراقب") and has(
        "learning", "تعلم", "تعلّم"
    ):
        return "decision"
    return "concept"


def _diversify(kind: str, text: str, previous: str | None) -> str:
    """Avoid repeating the same diagram immediately when a close alternative exists."""
    if previous is None or kind != previous:
        return kind
    lowered = f" {text.casefold()} "
    if kind == "comparison":
        if "unsupervised" in lowered or "cluster" in lowered:
            return "clustering"
        if "label" in lowered:
            return "dataset"
        if "reward" in lowered or "agent" in lowered:
            return "workflow"
        return "decision"
    if kind == "workflow":
        if any(term in lowered for term in ("deploy", "production", "monitor", "drift", "retrain", "rollback", "النشر", "مراقبة")):
            return "deployment"
        if "python" in lowered or "scikit" in lowered:
            return "code"
        if "label" in lowered or "paradigm" in lowered:
            return "decision"
        if "split" in lowered or "test set" in lowered:
            return "split"
        if "reward" in lowered or "agent" in lowered:
            return "decision"
        return "concept"
    if kind == "training_loop":
        if "gradient" in lowered or "backprop" in lowered:
            return "training_loop"
        return "workflow"
    if kind in {"loss_curve", "chart", "capacity"}:
        if "capacity" in lowered or "memorize" in lowered or "parameters" in lowered:
            return "capacity"
        if "gradient" in lowered or "backprop" in lowered or "optimizer" in lowered:
            return "training_loop"
        if "accuracy" in lowered or "precision" in lowered or "metric" in lowered:
            return "metrics"
        return "concept"
    if kind == "dataset" and ("split" in lowered or "test" in lowered):
        return "split"
    return kind


_SENTENCE_RE = re.compile(r"(?<=[.!?؟])\s+|\n+")


def _first_sentence(text: str, limit: int = 220) -> str:
    parts = [part.strip() for part in _SENTENCE_RE.split(text) if part.strip()]
    if not parts:
        return text[:limit]
    return parts[0][:limit]


def _short_point(text: str, limit: int = 52) -> str:
    text = _first_sentence(text, limit=400)
    text = text.strip().rstrip(".")
    if len(text) <= limit:
        return text
    clipped = text[:limit].rsplit(" ", 1)[0].rstrip(",;:")
    # Use ASCII dots: some Arabic font fallbacks lack U+2026 and show tofu.
    return f"{clipped}..."


_FOCUS_LABELS: dict[str, tuple[str, str]] = {
    "spam": ("CLASSIFICATION", "تصنيف"),
    "spam_compare": ("COMPARISON", "مقارنة"),
    "house": ("REGRESSION", "انحدار"),
    "network": ("NEURAL NETWORK", "شبكة عصبية"),
    "loss_curve": ("DIAGNOSTICS", "تشخيص"),
    "capacity": ("MODEL CAPACITY", "سعة الموديل"),
    "training_loop": ("TRAINING LOOP", "حلقة التدريب"),
    "confusion": ("EVALUATION", "تقييم"),
    "calibration": ("CALIBRATION", "معايرة"),
    "clustering": ("CLUSTERING", "تجميع"),
    "recommend": ("RECOMMENDER", "توصية"),
    "code": ("CODE", "كود"),
    "workflow": ("WORKFLOW", "سير العمل"),
    "deployment": ("LIFECYCLE", "دورة الحياة"),
    "decision": ("DECISION", "قرار"),
    "split": ("DATA SPLIT", "تقسيم البيانات"),
    "metrics": ("METRICS", "مقاييس"),
    "chart": ("DIAGNOSTICS", "تشخيص"),
    "dataset": ("DATA", "بيانات"),
    "summary": ("SUMMARY", "خلاصة"),
    "emphasis": ("KEY POINT", "نقطة مهمة"),
    "comparison": ("COMPARISON", "مقارنة"),
    "concept": ("CONCEPT", "مفهوم"),
    "data_collection": ("DATA COLLECTION", "جمع البيانات"),
    "preprocessing": ("PREPROCESSING", "تجهيز البيانات"),
    "feature_engineering": ("FEATURE ENGINEERING", "هندسة الميزات"),
    "regression": ("REGRESSION", "انحدار"),
    "linear_regression": ("LINEAR REGRESSION", "انحدار خطي"),
    "classification": ("CLASSIFICATION", "تصنيف"),
    "gradient_descent": ("OPTIMIZATION", "تحسين"),
    "training_loop": ("TRAINING", "تدريب"),
    "inference": ("INFERENCE", "استنتاج"),
    "generalization": ("GENERALIZATION", "تعميم"),
    "leakage": ("LEAKAGE", "تسريب"),
    "precision_recall": ("METRICS", "مقاييس"),
    "confusion_matrix": ("CONFUSION MATRIX", "مصفوفة الارتباك"),
    "deployment": ("DEPLOYMENT", "نشر"),
    "dataset": ("DATA", "بيانات"),
    "unsupported": ("CONCEPT", "مفهوم"),
}


def _focus_statement(text: str) -> str:
    """Return a complete, readable focus sentence from a narration beat."""
    text = " ".join((text or "").split())
    if not text:
        return ""
    sentences = [part.strip() for part in _SENTENCE_RE.split(text) if part.strip()]
    if not sentences:
        return text
    first = sentences[0]
    if len(first) <= 240:
        return first.rstrip(".") + "."
    if len(first) <= 320:
        for separator in ("; ", ": ", ", "):
            if separator in first:
                clause = first.split(separator, 1)[0].strip()
                if 90 <= len(clause) <= 240:
                    return clause.rstrip(",;:") + "."
        return first.rstrip(".") + "."
    # A very long first sentence: use a complete leading clause when one is
    # available. This is editorial selection, not a display-time truncation.
    for separator in ("; ", ": ", " — ", " – ", ", "):
        if separator in first:
            clause = first.split(separator, 1)[0].strip()
            if len(clause) >= 80:
                return clause.rstrip(",;:") + "."
    return first


def _premium_focus_actions(
    b: _Builder,
    *,
    event_id: str,
    segment_id: str,
    text: str,
    kind: str,
    start: float,
    end: float,
    language: str,
    beat_number: int,
    terms: Sequence[str] = (),
    rapid_text: bool = False,
) -> list[str]:
    english_label, arabic_label = _FOCUS_LABELS.get(kind, ("CONCEPT", "مفهوم"))
    label = arabic_label if language == "ar-EG" else english_label
    if language != "ar-EG":
        label = label.upper()
    actions = _text_action(
        b,
        event_id=f"{event_id}-kicker",
        segment_id=segment_id,
        text=f"{label}  {beat_number:02d}",
        start=start,
        end=end,
        language=language,
        region=_PREM_HEAD,
        semantic_role="focus_kicker",
        t0=0.0,
        t1=0.04 if rapid_text else 0.08,
        instant=rapid_text,
    )
    statement = _focus_statement(text)
    if statement:
        actions.extend(
            _text_action(
                b,
                event_id=f"{event_id}-focus",
                segment_id=segment_id,
                text=statement,
                start=start,
                end=end,
                language=language,
                region=_PREM_BODY,
                semantic_role="focus_statement",
                t0=0.02,
                t1=0.11 if rapid_text else 0.30,
                instant=rapid_text,
            )
        )
    keyword_terms = {
        term.casefold() for group in _KEYWORDS.values() for term in group
    }
    sentences = [part.strip() for part in _SENTENCE_RE.split(text) if part.strip()]
    if len(statement) <= 110 and len(sentences) > 1:
        detail = _short_complete_statement(sentences[1], 130)
        if detail:
            actions.extend(
                _text_action(
                    b,
                    event_id=f"{event_id}-detail",
                    segment_id=segment_id,
                    text=detail,
                    start=start,
                    end=end,
                    language=language,
                    region=_PREM_DETAIL,
                    semantic_role="focus_detail",
                    t0=0.10,
                    t1=0.18 if rapid_text else 0.38,
                    instant=rapid_text,
                )
            )
    tags = [
        _compact_tag(term, 16)
        for term in terms
        if term.strip() and term.casefold() in keyword_terms
    ][:2]
    if not tags:
        tags = [_compact_tag(arabic_label if language == "ar-EG" else english_label, 18)]
    if tags:
        tag_label = "مصطلحات" if language == "ar-EG" else "KEY TERMS"
        actions.extend(
            _text_action(
                b,
                event_id=f"{event_id}-terms",
                segment_id=segment_id,
                text=f"{tag_label}: {' / '.join(tags)}",
                start=start,
                end=end,
                language=language,
                region=_PREM_FOOT,
                semantic_role="focus_support",
                t0=0.04,
                t1=0.10 if rapid_text else 0.20,
                instant=rapid_text,
            )
        )
    return actions


def _beat_chunks(text: str, duration: float) -> list[tuple[str, float, float]]:
    """Split one narration segment into visually distinct spoken beats.

    Timings are proportional to the spoken text length, which keeps each beat
    close to the moment it is narrated without requiring word-level timestamps.
    """
    sentences = [part.strip() for part in _SENTENCE_RE.split(text) if part.strip()]
    if not sentences:
        return [(text, 0.0, 1.0)]
    target = max(1, min(6, math.ceil(duration / 18.0)))
    target = min(target, len(sentences))
    chunk_size = max(1, math.ceil(len(sentences) / target))
    chunks = [
        sentences[index : index + chunk_size]
        for index in range(0, len(sentences), chunk_size)
    ]

    result: list[tuple[str, float, float]] = []
    total_chars = sum(max(1, len(sentence)) for sentence in sentences)
    cursor = 0.0
    for chunk in chunks:
        share = sum(max(1, len(sentence)) for sentence in chunk) / total_chars
        start = cursor
        cursor = min(1.0, cursor + share)
        result.append((" ".join(chunk), start, cursor))
    if result:
        last_text, last_start, _ = result[-1]
        result[-1] = (last_text, last_start, 1.0)
    return result


def build_story_visual(
    visual: VisualSpec,
    *,
    scene_id: str,
    title: str,
    segments: Sequence[tuple[str, str, float]],
    key_points: Sequence[str],
    total_seconds: float,
    language: str,
    premium: bool = False,
    professional: bool = False,
) -> VisualSpec:
    """Build a dense, timed visual story for one ML scene.

    Returns the original visual unchanged for non-ML or empty narration.
    ``premium`` enables the measured text layout and the editorial focus
    column. ``professional`` additionally enables concept-specific professional
    motion, beat-distributed reveals, and structured teaching semantics. Both
    remain opt-in; legacy behavior is the default.
    """
    use_premium = premium or professional
    narration = " ".join(text for _, text, _ in segments)
    if not segments or not _is_ml(f"{title} {narration}"):
        return visual
    if visual.source_figures:
        return visual

    total = max(1.0, float(total_seconds))
    weights = [max(0.1, float(duration) or len(text.split()) / 2.4) for _, text, duration in segments]
    if abs(sum(weights) - total) > 1e-6:
        factor = total / sum(weights)
        weights = [weight * factor for weight in weights]
    starts: list[float] = []
    cursor = 0.0
    for weight in weights:
        starts.append(cursor)
        cursor += weight

    builder = _Builder(scene_id)
    key_text_actions: list[str] = []
    if not use_premium:
        # Legacy stable key-idea text on the left. Premium mode replaces this
        # with a beat-synchronised focus column below.
        raw_points = [p.strip() for p in key_points if p.strip()][:3]
        if not raw_points:
            raw_points = [text.strip() for _, text, _ in segments[:3] if text.strip()]
        points = [_short_point(point) for point in raw_points if _short_point(point)]
        for index, point in enumerate(points):
            spacing = total * 0.70 / max(1, len(points))
            text_start = index * spacing
            text_end = min(total, text_start + min(8.0, total * 0.05))
            key_text_actions.extend(
                _text_action(
                    builder,
                    event_id=f"kp{index}",
                    segment_id=segments[min(index, len(segments) - 1)][0],
                    text=point,
                    start=text_start / total,
                    end=text_end / total,
                    language=language,
                )
            )

    first_event_recorded = False
    previous_kind: str | None = None
    for index, (segment_id, text, _duration) in enumerate(segments):
        seg_start = starts[index]
        seg_end = seg_start + weights[index]
        chunks = _beat_chunks(text, seg_end - seg_start)
        for beat, (beat_text, rel_start, rel_end) in enumerate(chunks):
            e_start = seg_start + (seg_end - seg_start) * rel_start
            e_end = seg_start + (seg_end - seg_start) * rel_end
            f_start, f_end = e_start / total, e_end / total
            focus = _first_sentence(beat_text)
            terms = _terms(focus)
            concept_definition = None
            if professional:
                concept_definition = classify_concept(beat_text) or FALLBACK
                kind = concept_definition.composition
            else:
                kind = _diversify(
                    _template_for(focus, index + beat), beat_text, previous_kind
                )
            previous_kind = kind
            if professional:
                builder.reveal_fraction = (
                    0.92
                    if kind in {"workflow", "deployment", "training_loop", "confusion", "network"}
                    else 0.84
                )
            elif premium:
                builder.reveal_fraction = (
                    0.52
                    if kind in {"network", "confusion", "calibration", "deployment", "workflow"}
                    else 0.38
                )
            else:
                builder.reveal_fraction = 0.60 if kind == "calibration" else 0.20
            _panel_fill(
                builder,
                event_id=f"bg{index}{beat}",
                segment_id=segment_id,
                start=f_start,
                end=f_end,
                instant=True,
                fill=_PREM_PANEL if use_premium else BACKGROUND,
                border=_PREM_PANEL_BORDER if use_premium else PANEL_BORDER,
            )
            focus_ids: list[str] = []
            if use_premium:
                focus_ids = _premium_focus_actions(
                    builder,
                    event_id=f"bg{index}{beat}",
                    segment_id=segment_id,
                    text=beat_text,
                    kind=kind,
                    start=f_start,
                    end=f_end,
                    language=language,
                    beat_number=beat + 1,
                    terms=terms,
                    rapid_text=professional,
                )
                builder.instant_remaining = 2
            else:
                builder.instant_remaining = 5
            before = len(builder.actions)
            if professional:
                _professional_composition(
                    builder,
                    kind,
                    segment_id,
                    f_start,
                    f_end,
                    beat_text,
                    terms,
                    language=language,
                )
                _professionalize_actions(builder, before, f_start, f_end)
            elif premium:
                _premium_composition(
                    builder,
                    kind,
                    segment_id,
                    f_start,
                    f_end,
                    beat_text,
                    terms,
                    language=language,
                )
            elif kind == "spam":
                _spam(
                    builder, segment_id, f_start, f_end, beat_text, terms,
                    normal=beat % 2 == 1, language=language,
                )
            elif kind == "spam_compare":
                _spam_compare(
                    builder, segment_id, f_start, f_end, beat_text, terms,
                    language=language,
                )
            elif kind == "house":
                lowered = beat_text.casefold()
                _house(
                    builder, segment_id, f_start, f_end, beat_text, terms,
                    language=language,
                    show_prediction=any(
                        term in lowered
                        for term in (
                            "predict",
                            "prediction",
                            "estimate",
                            "fit",
                            "regression",
                            "error",
                        )
                    ),
                )
            elif kind == "comparison":
                _comparison(builder, segment_id, f_start, f_end, beat_text, terms)
            elif kind == "network":
                _network(
                    builder, segment_id, f_start, f_end, beat_text, terms,
                    language=language,
                )
            elif kind == "loss_curve":
                _loss_curve(builder, segment_id, f_start, f_end, beat_text, terms)
            elif kind == "capacity":
                _capacity(builder, segment_id, f_start, f_end, beat_text, terms)
            elif kind == "training_loop":
                _training_loop(builder, segment_id, f_start, f_end, beat_text, terms)
            elif kind == "confusion":
                _confusion(
                    builder, segment_id, f_start, f_end, beat_text, terms,
                    language=language,
                )
            elif kind == "calibration":
                _calibration(
                    builder, segment_id, f_start, f_end, beat_text, terms,
                    language=language,
                )
            elif kind == "clustering":
                _clustering(builder, segment_id, f_start, f_end, beat_text, terms)
            elif kind == "recommend":
                _recommend(builder, segment_id, f_start, f_end, beat_text, terms)
            elif kind == "code":
                _code(builder, segment_id, f_start, f_end, beat_text, terms)
            elif kind == "workflow":
                _workflow(builder, segment_id, f_start, f_end, beat_text, terms)
            elif kind == "deployment":
                _deployment(
                    builder, segment_id, f_start, f_end, beat_text, terms,
                    language=language,
                )
            elif kind == "decision":
                _decision(builder, segment_id, f_start, f_end, beat_text, terms)
            elif kind == "split":
                _split(builder, segment_id, f_start, f_end, beat_text, terms)
            elif kind == "metrics":
                lowered = beat_text.casefold()
                _metrics(
                    builder, segment_id, f_start, f_end, beat_text, terms,
                    mae_only=(
                        ("mae" in lowered or "mean absolute error" in lowered)
                        and not any(
                            term in lowered
                            for term in (
                                "rmse",
                                "root mean squared",
                                "mean squared",
                                "mse",
                            )
                        )
                    ),
                )
            elif kind == "dataset":
                _dataset(
                    builder,
                    segment_id,
                    f_start,
                    f_end,
                    beat_text,
                    terms,
                    language=language,
                )
            elif kind == "summary":
                _summary(builder, segment_id, f_start, f_end, beat_text, terms)
            elif kind == "emphasis":
                _emphasis(builder, segment_id, f_start, f_end, beat_text, terms)
            else:
                _concept(builder, segment_id, f_start, f_end, beat_text, terms)
            type_map = {
                "spam": "illustration",
                "spam_compare": "comparison",
                "house": "illustration",
                "network": "illustration",
                "clustering": "illustration",
                "recommend": "illustration",
                "loss_curve": "chart",
                "capacity": "chart",
                "training_loop": "workflow",
                "confusion": "chart",
                "calibration": "chart",
                "metrics": "chart",
                "split": "chart",
                "comparison": "comparison",
                "workflow": "workflow",
                "deployment": "workflow",
                "decision": "workflow",
                "code": "code",
                "summary": "summary",
                "emphasis": "emphasis",
                "dataset": "concept",
                "concept": "concept",
                "data_collection": "workflow",
                "preprocessing": "workflow",
                "feature_engineering": "workflow",
                "regression": "chart",
                "linear_regression": "chart",
                "classification": "chart",
                "gradient_descent": "chart",
                "training_loop": "workflow",
                "inference": "workflow",
                "generalization": "chart",
                "leakage": "workflow",
                "precision_recall": "chart",
                "confusion_matrix": "chart",
                "unsupported": "concept",
            }
            action_ids = focus_ids + [
                action.action_id for action in builder.actions[before:]
            ]
            if not first_event_recorded and not premium:
                action_ids = key_text_actions + action_ids
                first_event_recorded = True
            builder.record_event(
                segment_id=segment_id,
                start_fraction=f_start,
                end_fraction=f_end,
                start_seconds=e_start,
                end_seconds=e_end,
                objective=f"{kind.replace('_', ' ')} visual: {focus[:120]}",
                visual_type=type_map.get(kind, "concept"),
                key_terms=terms,
                excerpt=beat_text,
                action_ids=action_ids,
                concept=(
                    concept_definition.label
                    if professional and concept_definition
                    else _KIND_CONCEPTS.get(kind) if use_premium else None
                ),
                concept_id=(
                    concept_definition.concept_id
                    if professional and concept_definition
                    else kind if use_premium else None
                ),
                composition_family=(
                    concept_definition.family
                    if professional and concept_definition
                    else None
                ),
                unsupported_concept=bool(professional and kind == "unsupported"),
                relationships=(
                    concept_definition.relationships
                    if professional and concept_definition
                    else _KIND_RELATIONSHIPS.get(kind, ()) if use_premium else ()
                ),
                expected_understanding=(
                    _focus_statement(beat_text) if use_premium else None
                ),
                visual_intent=(
                    concept_definition.purpose
                    if professional and concept_definition
                    else f"{kind.replace('_', ' ')} visual: {focus[:120]}"
                ),
                semantic_source="narration+design" if use_premium else "narration",
            )

    instructions = [
        f"Narration-driven storyboard ({STORYBOARD_VERSION})",
        *(f"{event.start_seconds:.1f}-{event.end_seconds:.1f}s: {event.visual_type}" for event in builder.events),
    ]
    updates: dict[str, Any] = {
        "instructions": instructions,
        "text_elements": [],
        "drawing_steps": [event.objective for event in builder.events],
        "drawing_actions": builder.actions,
        "story_events": builder.events,
        "highlight_cues": [],
    }
    if use_premium:
        updates["background_color"] = _PREM_BG
        updates["accent_color"] = _PREM_ACCENT
        updates["instructions"] = [
            (
                "Professional narration-linked storyboard"
                if professional
                else "Premium narration-linked storyboard"
            ),
            *instructions[1:],
        ]
    return visual.model_copy(update=updates)


COMPOSITION_CONCEPTS: dict[str, dict[str, str]] = {
    "spam": {
        "visual_type": "illustration",
        "en": "Spam classification",
        "ar": "تصنيف السبام",
        "narration": "The inbox shows a suspicious email, its features, the classifier, and the spam verdict.",
    },
    "spam_compare": {
        "visual_type": "comparison",
        "en": "Spam vs normal email",
        "ar": "سبام مقابل إيميل عادي",
        "narration": "Two messages produce different classifier outcomes: spam and not spam.",
    },
    "house_price": {
        "visual_type": "illustration",
        "en": "House price prediction",
        "ar": "توقع سعر البيت",
        "narration": "Property size, age, and rooms feed a regression model that estimates a price.",
    },
    "neural_network": {
        "visual_type": "illustration",
        "en": "Neural network forward pass",
        "ar": "التمرير الأمامي للشبكة العصبية",
        "narration": "Input features pass through hidden layers to produce an output prediction.",
    },
    "confusion_matrix": {
        "visual_type": "chart",
        "en": "Confusion matrix",
        "ar": "مصفوفة الارتباك",
        "narration": "Actual and predicted classes form four outcomes with counts and metrics.",
    },
    "lifecycle": {
        "visual_type": "workflow",
        "en": "Training and deployment lifecycle",
        "ar": "دورة التدريب والنشر",
        "narration": "Data moves through training, evaluation, deployment, monitoring, drift, and retraining.",
    },
}


def build_premium_composition_visual(
    kind: str,
    *,
    language: str = "en",
    excerpt: str,
    duration: float = 12.0,
    scene_id: str | None = None,
    professional: bool = False,
) -> VisualSpec:
    """Build one premium/professional composition for stills and pilots."""
    if duration <= 0:
        raise ValueError("duration must be positive")
    if not excerpt.strip():
        raise ValueError("excerpt must not be blank")
    builder = _Builder(
        scene_id or f"premium-{kind}",
        reveal_fraction=(
            0.92
            if professional and kind in {"network", "confusion", "workflow", "deployment", "calibration"}
            else 0.84
            if professional
            else 0.45
            if kind in {"network", "confusion", "workflow", "deployment", "calibration"}
            else 0.38
        ),
    )
    segment_id = "seg-1"
    _panel_fill(
        builder,
        event_id="premium-bg",
        segment_id=segment_id,
        start=0.0,
        end=1.0,
        instant=True,
        fill=_PREM_PANEL,
        border=_PREM_PANEL_BORDER,
    )
    terms = _terms(excerpt)
    focus_ids = _premium_focus_actions(
        builder,
        event_id="premium-bg",
        segment_id=segment_id,
        text=excerpt,
        kind=kind,
        start=0.0,
        end=1.0,
        language=language,
        beat_number=1,
        terms=terms,
        rapid_text=professional,
    )
    before = len(builder.actions)
    if professional:
        _professional_composition(
            builder, kind, segment_id, 0.0, 1.0, excerpt, terms, language=language
        )
        _professionalize_actions(builder, before, 0.0, 1.0)
    else:
        _premium_composition(
            builder,
            kind,
            segment_id,
            0.0,
            1.0,
            excerpt,
            terms,
            language=language,
        )
    action_ids = focus_ids + [
        action.action_id for action in builder.actions[before:]
    ]
    builder.record_event(
        segment_id=segment_id,
        start_fraction=0.0,
        end_fraction=1.0,
        start_seconds=0.0,
        end_seconds=float(duration),
        objective=f"{'Professional' if professional else 'Premium'} {kind} composition",
        visual_type={
            "network": "illustration",
            "spam": "illustration",
            "house": "illustration",
            "clustering": "illustration",
            "recommend": "illustration",
            "confusion": "chart",
            "metrics": "chart",
            "loss_curve": "chart",
            "capacity": "chart",
            "split": "chart",
            "calibration": "chart",
            "workflow": "workflow",
            "deployment": "workflow",
            "training_loop": "workflow",
            "code": "code",
            "comparison": "comparison",
            "spam_compare": "comparison",
            "dataset": "concept",
            "summary": "summary",
            "emphasis": "emphasis",
        }.get(kind, "concept"),
        key_terms=terms,
        excerpt=excerpt,
        action_ids=action_ids,
    )
    return VisualSpec(
        background_color=_PREM_BG,
        accent_color=_PREM_ACCENT,
        instructions=[f"Premium semantic composition ({kind})"],
        text_elements=[],
        drawing_steps=[builder.events[0].objective],
        drawing_actions=builder.actions,
        story_events=builder.events,
        highlight_cues=[],
    )


def build_composition_visual(
    concept: str,
    *,
    language: str = "en",
    duration: float = 12.0,
    caption: str | None = None,
    variant: str | None = None,
    reveal_fraction: float = 0.55,
    scene_id: str | None = None,
) -> VisualSpec:
    """Build one narrative composition for prototypes and focused lessons.

    This uses the same drawing actions as ``build_story_visual`` but selects a
    single semantic composition explicitly, so a prototype can request the
    spam inbox, property estimate, network, matrix, or lifecycle without
    depending on narration keyword ordering.
    """
    if concept not in COMPOSITION_CONCEPTS:
        raise ValueError(
            "Unknown visual composition: "
            f"{concept!r}; expected one of {sorted(COMPOSITION_CONCEPTS)}"
        )
    if duration <= 0:
        raise ValueError("duration must be positive")
    spec = COMPOSITION_CONCEPTS[concept]
    narration = spec["narration"]
    caption = caption or spec["ar" if language.startswith("ar") else "en"]
    builder = _Builder(
        scene_id or f"prototype-{concept}",
        reveal_fraction=reveal_fraction,
    )
    segment_id = "seg-1"
    caption_ids = _text_action(
        builder,
        event_id="caption",
        segment_id=segment_id,
        text=caption,
        start=0.0,
        end=min(1.0, 2.4 / duration),
        language=language,
    )
    _panel_fill(
        builder,
        event_id="composition-bg",
        segment_id=segment_id,
        start=0.0,
        end=1.0,
    )
    before = len(builder.actions)
    terms = _terms(narration)
    if concept == "spam":
        _spam(
            builder, segment_id, 0.0, 1.0, narration, terms,
            normal=variant == "normal", language=language,
        )
    elif concept == "spam_compare":
        _spam_compare(builder, segment_id, 0.0, 1.0, narration, terms, language=language)
    elif concept == "house_price":
        _house(builder, segment_id, 0.0, 1.0, narration, terms, language=language)
    elif concept == "neural_network":
        _network(builder, segment_id, 0.0, 1.0, narration, terms, language=language)
    elif concept == "confusion_matrix":
        _confusion(builder, segment_id, 0.0, 1.0, narration, terms, language=language)
    else:
        _deployment(builder, segment_id, 0.0, 1.0, narration, terms, language=language)
    action_ids = caption_ids + [
        action.action_id for action in builder.actions[before:]
    ]
    builder.record_event(
        segment_id=segment_id,
        start_fraction=0.0,
        end_fraction=1.0,
        start_seconds=0.0,
        end_seconds=float(duration),
        objective=f"{concept.replace('_', ' ')} composition",
        visual_type=spec["visual_type"],  # type: ignore[arg-type]
        key_terms=terms,
        excerpt=narration,
        action_ids=action_ids,
    )
    return VisualSpec(
        instructions=[
            f"Semantic composition ({concept})",
            f"{caption}",
        ],
        text_elements=[],
        drawing_steps=[builder.events[0].objective],
        drawing_actions=builder.actions,
        story_events=builder.events,
        highlight_cues=[],
    )


__all__ = [
    "COMPOSITION_CONCEPTS",
    "STORYBOARD_VERSION",
    "build_composition_visual",
    "build_premium_composition_visual",
    "build_story_visual",
]
