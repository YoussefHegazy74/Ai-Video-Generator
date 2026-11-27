"""Adapter from planning scene packages to the runtime generation contract.

Responsibility: translate the provider-neutral :class:`ScenePackage` produced by
the Scene Packager into the :class:`SceneSpec`/:class:`SceneSet` structures used
by generation, validation, and assembly.
Workflow: the final handoff after script, whiteboard, visual, and timing planning;
before scene generation.
Inputs: one :class:`ScenePackage` plus its :class:`SceneBrief`, or all packages
for one lesson, and explicit runtime presentation options.
Outputs: a validated ``SceneSpec`` or ``SceneSet`` ready for the workflow
orchestrator.
Interacts with: ``video.scene_contract`` (planning package),
``video.generation_contract`` (runtime scene), ``models.lesson_plan``,
``models.visual_plan``, and ``whiteboard.plan``.

This adapter is deterministic and performs no media, provider, or network work.
It never rewrites narration or drops source provenance. The runtime narration is
the script's ordered segment text, and every source excerpt becomes a runtime
source reference. Text shown on the whiteboard is derived from the whiteboard
write actions and the visual plan's required exact text; the adapter does not
invent teaching content.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

from ...integrations.terminology import plan_scene_speech
from ...integrations.visual_storytelling import build_story_visual
from ...models.lesson_plan import LessonPlan, SceneBrief
from ...video.generation_contract import (
    DrawingActionSpec,
    DrawingPoint,
    DrawingRegion,
    HighlightSpec,
    NarrationPauseHintSpec,
    NarrationPronunciationHintSpec,
    NarrationSegmentSpec,
    SceneSet,
    SceneSpec,
    SourceReference,
    TextElement,
    VisualSpec,
)
from ...video.scene_contract import ScenePackage
from ...video.text_rendering import contains_arabic
from ...whiteboard.drawing_instructions import DrawingActionType

RUNTIME_ADAPTER_VERSION = "1.2"

MAX_RUNTIME_TARGET_SECONDS = 600.0
MIN_RUNTIME_TARGET_SECONDS = 0.1

_RUNTIME_SCENE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_HEX_COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

_TEXT_KINDS = {
    DrawingActionType.WRITE_TEXT: "body",
    DrawingActionType.WRITE_EQUATION: "equation",
}


class RuntimeAdapterError(Exception):
    """Raised when a planning artifact cannot be represented at runtime."""

    def __init__(self, message: str, *, details: Sequence[str] = ()) -> None:
        super().__init__(message)
        self.details = tuple(details)


@dataclass(frozen=True, slots=True)
class RuntimeSceneOptions:
    """Explicit runtime presentation settings applied to every adapted scene.

    The whiteboard style is a runtime/presentation property; teaching style is a
    separate pedagogical preference owned by planning.
    """

    whiteboard_style: str = "clean_whiteboard"
    background_color: str = "#F8FAFC"
    accent_color: str = "#2563EB"
    show_scene_title: bool = True
    # Gemini pronounces standard English technical terms naturally. Preserve
    # the canonical mixed script instead of applying the deterministic
    # English-to-Arabic terminology map. Defaults off for existing providers.
    preserve_english_terms: bool = False
    visual_storytelling: bool = False
    professional_visuals: bool = False

    def __post_init__(self) -> None:
        if not self.whiteboard_style.strip():
            raise RuntimeAdapterError("whiteboard_style must not be blank")
        for name, value in (
            ("background_color", self.background_color),
            ("accent_color", self.accent_color),
        ):
            if not _HEX_COLOR_RE.fullmatch(value):
                raise RuntimeAdapterError(f"{name} must use #RRGGBB format")


def _require_runtime_scene_id(scene_id: str, field: str) -> None:
    if not _RUNTIME_SCENE_ID_RE.fullmatch(scene_id):
        raise RuntimeAdapterError(
            f"{field} {scene_id!r} is not a runtime-safe scene identifier; "
            "runtime IDs are 1-64 characters of letters, digits, dot, "
            "underscore, or hyphen and must start with a letter or digit",
            details=["scene_id", scene_id],
        )


def _drawing_step(action) -> str:
    payload = action.text or action.label or action.action_type.value
    return f"{action.order}. {action.action_type.value}: {payload}"


def _words(value: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", value.casefold()))


def _text_metadata(
    text: str,
    kind: str,
    *,
    language: str = "auto",
    direction: str = "auto",
    alignment: str = "auto",
    semantic_role: str | None = None,
) -> dict[str, str]:
    """Classify direction/language for one board text element.

    Explicit planning metadata wins; otherwise infer from the text and kind.
    """
    if kind in {"equation", "code"}:
        inferred_language = "math" if kind == "equation" else "code"
        inferred_direction = "ltr"
        inferred_alignment = "left"
    else:
        arabic = contains_arabic(text)
        latin = bool(re.search(r"[A-Za-z]", text))
        if arabic and latin:
            inferred_language, inferred_direction = "mixed", "rtl"
        elif arabic:
            inferred_language, inferred_direction = "ar-EG", "rtl"
        else:
            inferred_language, inferred_direction = "en", "ltr"
        inferred_alignment = (
            "right" if inferred_direction == "rtl" else "left"
        )

    resolved_language = (
        language if language and language != "auto" else inferred_language
    )
    if direction and direction != "auto":
        resolved_direction = direction
    elif resolved_language in {"ar-EG", "mixed"}:
        resolved_direction = "rtl"
    elif resolved_language in {"en", "math", "code"}:
        resolved_direction = "ltr"
    else:
        resolved_direction = inferred_direction
    resolved_alignment = (
        alignment
        if alignment and alignment != "auto"
        else ("right" if resolved_direction == "rtl" else "left")
    )
    return {
        "language": resolved_language,
        "direction": resolved_direction,
        "alignment": resolved_alignment,
        "semantic_role": semantic_role or kind,
    }


def _is_redundant_exact_text(text: str, narration: str) -> bool:
    """Skip long visual-plan prose that merely repeats spoken narration."""
    if "=" in text:
        return False
    tokens = _words(text)
    if len(tokens) < 12:
        return False
    spoken = _words(narration)
    if not tokens:
        return True
    return len(tokens & spoken) / len(tokens) >= 0.8


class SceneRuntimeAdapter:
    """Deterministic planning-to-runtime adapter for one lesson."""

    __slots__ = ()

    def _narration_specs(
        self,
        package: ScenePackage,
        language: str,
        *,
        preserve_english_terms: bool = False,
    ) -> tuple[list[NarrationSegmentSpec], str]:
        """Resolve canonical, visible, and spoken narration for one scene.

        The canonical script remains the source of truth. Terminology planning
        only changes the provider input and is recorded per segment with its
        provenance, so a reviewer can distinguish explicit speech text from a
        deterministic glossary mapping.
        """
        plans = plan_scene_speech(
            package.script.segments,
            language=language,
            preserve_english_terms=preserve_english_terms,
        )
        specs: list[NarrationSegmentSpec] = []
        for segment, plan in zip(package.script.segments, plans):
            specs.append(
                NarrationSegmentSpec(
                    segment_id=segment.segment_id,
                    text=segment.text,
                    speech_text=plan.speech_text,
                    visual_text=plan.visual_text,
                    delivery_intent=segment.delivery_intent.value,
                    pause_hints=[
                        NarrationPauseHintSpec(
                            after_text=hint.after_text,
                            duration_ms=hint.duration_ms,
                            kind=hint.kind.value,
                        )
                        for hint in segment.pause_hints
                    ],
                    emphasis_hints=list(segment.emphasis_hints),
                    pronunciation_hints=[
                        NarrationPronunciationHintSpec(
                            term=hint.term,
                            spoken=hint.spoken,
                            ipa=hint.ipa,
                            language=hint.language,
                        )
                        for hint in segment.pronunciation_hints
                    ],
                    key_point_ids=list(segment.key_point_ids),
                    estimated_duration_seconds=segment.estimated_duration_seconds,
                    terminology_source=plan.source,
                )
            )
        return specs, " ".join(plan.speech_text for plan in plans).strip()

    def adapt_scene(
        self,
        package: ScenePackage,
        brief: SceneBrief,
        *,
        scene_index: int,
        options: RuntimeSceneOptions | None = None,
        language: str = "en",
    ) -> SceneSpec:
        """Translate one validated package into a runtime ``SceneSpec``.

        Raises:
            RuntimeAdapterError: identities disagree, the scene ID is not
                runtime-safe, or the planned duration is outside the runtime
                contract bounds.
        """
        if not isinstance(package, ScenePackage):
            raise RuntimeAdapterError("package must be a ScenePackage")
        if not isinstance(brief, SceneBrief):
            raise RuntimeAdapterError("brief must be a SceneBrief")
        if isinstance(scene_index, bool) or not isinstance(scene_index, int):
            raise RuntimeAdapterError("scene_index must be an integer")
        if scene_index < 0:
            raise RuntimeAdapterError("scene_index must not be negative")
        options = options or RuntimeSceneOptions()

        if package.scene_id != brief.scene_id:
            raise RuntimeAdapterError(
                "package.scene_id must match brief.scene_id"
            )
        _require_runtime_scene_id(package.scene_id, "package.scene_id")

        duration = package.timeline.total_duration_seconds
        if not MIN_RUNTIME_TARGET_SECONDS <= duration <= MAX_RUNTIME_TARGET_SECONDS:
            raise RuntimeAdapterError(
                "planned duration is outside the runtime contract bounds: "
                f"{duration:.3f}s not in "
                f"[{MIN_RUNTIME_TARGET_SECONDS}, {MAX_RUNTIME_TARGET_SECONDS}]",
                details=["target_duration_seconds", str(duration)],
            )

        narration_segments, speech_narration = self._narration_specs(
            package,
            language,
            preserve_english_terms=options.preserve_english_terms,
        )
        visual = self._visual_spec(package, brief, options)
        timeline_durations = {
            entry.segment_id: entry.end_seconds - entry.start_seconds
            for entry in package.timeline.segments
        }
        visual_segments = [
            (
                segment.segment_id,
                segment.text,
                timeline_durations.get(
                    segment.segment_id,
                    segment.estimated_duration_seconds or 0.0,
                ),
            )
            for segment in package.script.segments
        ]
        if options.visual_storytelling:
            visual = build_story_visual(
                visual,
                scene_id=package.scene_id,
                title=brief.title,
                segments=visual_segments,
                key_points=[point.text for point in package.script.key_points],
                total_seconds=duration,
                language=language,
                premium=options.professional_visuals,
                professional=options.professional_visuals,
            )
        return SceneSpec(
            scene_id=package.scene_id,
            scene_index=scene_index,
            title=brief.title,
            learning_objective=brief.objective,
            section_title=self._section_title(package, brief, language),
            source_references=self._source_references(package),
            narration=package.script.narration,
            speech_narration=speech_narration or package.script.narration,
            narration_segments=narration_segments,
            language=language,
            visual=visual,
            target_duration_seconds=duration,
        )

    def adapt_lesson(
        self,
        packages: Sequence[ScenePackage],
        lesson_plan: LessonPlan,
        *,
        options: RuntimeSceneOptions | None = None,
        language: str = "en",
    ) -> SceneSet:
        """Translate every planned scene of one lesson into an ordered scene set.

        Lesson scenes are ordered by their planning ``sequence``. Runtime scene
        indices are assigned from that order and are always contiguous from 0.

        Raises:
            RuntimeAdapterError: a lesson scene has no package, a package does
                not belong to the lesson, or a scene cannot be adapted.
        """
        if not isinstance(lesson_plan, LessonPlan):
            raise RuntimeAdapterError("lesson_plan must be a LessonPlan")
        options = options or RuntimeSceneOptions()

        ordered_packages: dict[str, ScenePackage] = {}
        for package in packages:
            if not isinstance(package, ScenePackage):
                raise RuntimeAdapterError(
                    "packages must contain ScenePackage objects"
                )
            if package.scene_id in ordered_packages:
                raise RuntimeAdapterError(
                    f"duplicate package for scene {package.scene_id!r}"
                )
            ordered_packages[package.scene_id] = package

        lesson_scene_ids = [scene.scene_id for scene in lesson_plan.scenes]
        missing = [sid for sid in lesson_scene_ids if sid not in ordered_packages]
        if missing:
            raise RuntimeAdapterError(
                "no scene package was produced for lesson scene(s): "
                + ", ".join(sorted(missing)),
                details=missing,
            )
        extra = sorted(set(ordered_packages) - set(lesson_scene_ids))
        if extra:
            raise RuntimeAdapterError(
                "scene package(s) do not belong to the lesson: "
                + ", ".join(extra),
                details=extra,
            )

        scenes = [
            self.adapt_scene(
                ordered_packages[brief.scene_id],
                brief,
                scene_index=index,
                options=options,
                language=language,
            )
            for index, brief in enumerate(lesson_plan.scenes)
        ]
        return SceneSet(
            project_id=lesson_plan.lesson_id,
            course_title=lesson_plan.title,
            expected_style=options.whiteboard_style,
            scenes=scenes,
        )

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _section_title(
        package: ScenePackage, brief: SceneBrief, language: str = "en"
    ) -> str | None:
        """Return the first source section label unless it repeats the title.

        Planning does not define a dedicated scene-section field. The first
        excerpt's section is the only stable signal; later excerpts may come
        from other sections and must not be mislabeled as this scene's section.
        """
        if not package.source_excerpts:
            return None
        section = package.source_excerpts[0].reference.section_title
        if not section:
            return None
        if language == "ar-EG" and not re.search(r"[\u0600-\u06FF]", section):
            # Do not print an English source heading in an Arabic video footer.
            return None
        if section.strip().casefold() == brief.title.strip().casefold():
            return None
        return section

    @staticmethod
    def _drawing_windows(package: ScenePackage) -> dict[str, tuple[float, float]]:
        """Derive deterministic reveal fractions from the planning timeline.

        Actions are ordered inside their anchored narration segment. An explicit
        ``duration_seconds`` or handwriting reveal duration is honored; otherwise
        the segment is divided equally among its actions. No absolute audio
        timestamps are invented.
        """
        total = max(float(package.timeline.total_duration_seconds), 1e-6)
        segment_windows = {
            entry.segment_id: (entry.start_seconds, entry.end_seconds)
            for entry in package.timeline.segments
        }
        cue_by_action = {
            cue.action_id: cue for cue in package.whiteboard.handwriting.cues
        }
        groups: dict[str, list] = {}
        for action in package.whiteboard.drawing.actions:
            groups.setdefault(action.segment_id, []).append(action)

        windows: dict[str, tuple[float, float]] = {}
        for segment_id, actions in groups.items():
            segment_start, segment_end = segment_windows.get(
                segment_id, (0.0, total)
            )
            share = max(0.1, (segment_end - segment_start) / max(1, len(actions)))
            cursor = segment_start
            for action in actions:
                cue = cue_by_action.get(action.action_id)
                duration = action.duration_seconds
                if duration is None and cue is not None:
                    duration = cue.reveal_duration_seconds
                if duration is None:
                    duration = share
                start = min(cursor, segment_end)
                end = min(segment_end, start + max(0.1, float(duration)))
                if end <= start:
                    end = min(total, start + 0.1)
                windows[action.action_id] = (
                    max(0.0, min(1.0, start / total)),
                    max(0.0, min(1.0, end / total)),
                )
                cursor = end
        return windows

    @staticmethod
    def _source_references(package: ScenePackage) -> list[SourceReference]:
        references: list[SourceReference] = []
        for excerpt in package.source_excerpts:
            fallback = excerpt.reference.anchor or excerpt.reference.section_title
            references.append(
                SourceReference(
                    document_id=excerpt.reference.document_id,
                    page_numbers=[excerpt.reference.page_number],
                    reference=fallback,
                    excerpt=excerpt.text,
                )
            )
        return references

    def _visual_spec(
        self,
        package: ScenePackage,
        brief: SceneBrief,
        options: RuntimeSceneOptions,
    ) -> VisualSpec:
        whiteboard = package.whiteboard
        highlighted_actions = {
            cue.target_action_id for cue in whiteboard.highlights.cues
        }

        text_elements: list[TextElement] = []
        seen_texts: set[str] = set()
        title_key = brief.title.strip().casefold()

        def add_text(
            text: str,
            kind: str,
            *,
            emphasis: bool = False,
            language: str = "auto",
            direction: str = "auto",
            alignment: str = "auto",
            semantic_role: str | None = None,
        ) -> None:
            if text in seen_texts:
                return
            # The scene title is rendered separately by the runtime contract; a
            # whiteboard plan that repeats it as body text would duplicate it.
            if options.show_scene_title and text.strip().casefold() == title_key:
                return
            seen_texts.add(text)
            metadata = _text_metadata(
                text,
                kind,
                language=language,
                direction=direction,
                alignment=alignment,
                semantic_role=semantic_role,
            )
            text_elements.append(
                TextElement(
                    text=text,
                    kind=kind,
                    emphasis=emphasis,
                    **metadata,
                )
            )

        for action in whiteboard.drawing.actions:
            kind = _TEXT_KINDS.get(action.action_type)
            if kind is None or not action.text:
                continue
            add_text(
                action.text,
                kind,
                emphasis=action.action_id in highlighted_actions
                or bool(action.label and "emphasis" in action.label.lower()),
                language=getattr(action, "language", "auto"),
                direction=getattr(action, "direction", "auto"),
                alignment=getattr(action, "alignment", "auto"),
                semantic_role=getattr(action, "semantic_role", None),
            )

        existing_text = [
            element.text for element in text_elements
        ]
        for item in package.visual.items:
            for exact_text in item.exact_text:
                if _is_redundant_exact_text(exact_text, package.script.narration):
                    continue
                # A visual plan often repeats an equation's operands or a
                # diagram label as short exact_text. Rendering those as body
                # bullets duplicates the board and produces orphaned "3/4"
                # and "×2" lines. Keep standalone labels such as "1/2" when
                # they are the only visible form; skip text already contained
                # in an equation and skip operation annotations beside one.
                candidate = exact_text.strip()
                if any(candidate in text for text in existing_text):
                    continue
                if (
                    any("=" in text for text in existing_text)
                    and re.fullmatch(r"[×÷+\-*/]\s*\d+(?:[./]\d+)?", candidate)
                ):
                    continue
                add_text(candidate, "body")
                existing_text.append(candidate)

        instructions = [
            item.description for item in package.visual.items
        ] + list(whiteboard.presentation_notes)
        instructions = list(dict.fromkeys(
            value.strip() for value in instructions if value.strip()
        ))
        if not instructions:
            instructions = [
                f"Teach {brief.title} on a clean whiteboard using the "
                "authoritative narration."
            ]

        drawing_steps = [
            _drawing_step(action) for action in whiteboard.drawing.actions
        ]

        regions = {
            region.region_id: DrawingRegion(
                region_id=region.region_id,
                kind=region.kind.value,
                x=region.x,
                y=region.y,
                width=region.width,
                height=region.height,
                label=region.label,
            )
            for region in whiteboard.layout.regions
        }
        cues_by_action = {
            cue.action_id: cue for cue in whiteboard.handwriting.cues
        }
        label_hints: dict[str, tuple[str, int, bool]] = {}
        for diagram in whiteboard.diagrams:
            objects = {item.object_id: item for item in diagram.objects}
            for declaration in diagram.labels:
                target = objects.get(declaration.target_object_id)
                if target is None:
                    continue
                for action_id in target.action_ids:
                    current = label_hints.get(action_id)
                    if current is None or declaration.priority >= current[1]:
                        label_hints[action_id] = (
                            declaration.position.value,
                            declaration.priority,
                            declaration.required,
                        )
        windows = self._drawing_windows(package)
        def is_title_text(action) -> bool:
            return bool(
                options.show_scene_title
                and action.text
                and action.text.strip().casefold() == title_key
            )

        drawing_actions = [
            DrawingActionSpec(
                action_id=action.action_id,
                action_type=action.action_type.value,
                order=action.order,
                points=[
                    DrawingPoint(x=point.x, y=point.y)
                    for point in action.points
                ],
                text=action.text,
                label=action.label,
                label_position=(
                    label_hints[action.action_id][0]
                    if action.action_id in label_hints
                    else None
                ),
                label_required=(
                    label_hints[action.action_id][2]
                    if action.action_id in label_hints
                    else False
                ),
                color=action.color,
                stroke_width=action.stroke_width,
                duration_seconds=action.duration_seconds,
                segment_id=action.segment_id,
                region_id=action.region_id,
                region=regions.get(action.region_id),
                start_fraction=windows[action.action_id][0],
                end_fraction=windows[action.action_id][1],
                handwriting_mode=(
                    cues_by_action[action.action_id].mode.value
                    if action.action_id in cues_by_action
                    else None
                ),
                emphasis=action.action_id in highlighted_actions,
            )
            for action in whiteboard.drawing.actions
            if not is_title_text(action)
        ]

        for spec, action in zip(
            drawing_actions,
            [
                item
                for item in whiteboard.drawing.actions
                if not is_title_text(item)
            ],
        ):
            kind = (
                "equation"
                if action.action_type.value == "write_equation"
                else "body"
            )
            metadata = _text_metadata(
                action.text or action.label or "",
                kind,
                language=getattr(action, "language", "auto"),
                direction=getattr(action, "direction", "auto"),
                alignment=getattr(action, "alignment", "auto"),
                semantic_role=getattr(action, "semantic_role", None),
            )
            for key, value in metadata.items():
                setattr(spec, key, value)

        total = max(float(package.timeline.total_duration_seconds), 1e-6)
        segment_windows = {
            entry.segment_id: (entry.start_seconds, entry.end_seconds)
            for entry in package.timeline.segments
        }
        highlight_cues: list[HighlightSpec] = []
        for cue in whiteboard.highlights.cues:
            target_window = windows.get(cue.target_action_id)
            segment_start, segment_end = segment_windows.get(
                cue.segment_id, (0.0, total)
            )
            start_seconds = (
                target_window[1] * total
                if target_window is not None
                else segment_start
            )
            duration = cue.duration_seconds or max(
                0.1, segment_end - start_seconds
            )
            end_seconds = min(total, start_seconds + duration)
            if end_seconds <= start_seconds:
                end_seconds = min(total, start_seconds + 0.1)
            highlight_cues.append(
                HighlightSpec(
                    highlight_id=cue.highlight_id,
                    target_action_id=cue.target_action_id,
                    style=cue.style.value,
                    color=cue.color,
                    start_fraction=max(0.0, min(1.0, start_seconds / total)),
                    end_fraction=max(0.0, min(1.0, end_seconds / total)),
                )
            )

        return VisualSpec(
            whiteboard_style=options.whiteboard_style,
            background_color=options.background_color,
            accent_color=options.accent_color,
            instructions=instructions,
            text_elements=text_elements,
            drawing_steps=drawing_steps,
            drawing_actions=drawing_actions,
            highlight_cues=highlight_cues,
            show_scene_title=options.show_scene_title,
        )


__all__ = [
    "MAX_RUNTIME_TARGET_SECONDS",
    "MIN_RUNTIME_TARGET_SECONDS",
    "RUNTIME_ADAPTER_VERSION",
    "RuntimeAdapterError",
    "RuntimeSceneOptions",
    "SceneRuntimeAdapter",
]
