"""Deterministic local whiteboard renderer.

This is deliberately not an AI video model. It renders the authoritative scene
text with Pillow, synthesizes local narration, and muxes both with FFmpeg. That
makes text/code/equation rendering exact and testable while preserving the
whiteboard style and synchronized audio/video.
"""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Iterable, Iterator

from PIL import Image, ImageDraw, ImageOps

from ai_video_generator.core.constants import TextRenderMode
from ai_video_generator.core.exceptions import (
    MediaProbeError,
    MediaToolUnavailableError,
    ProviderCapabilityError,
    ProviderOutputError,
    ProviderTimeoutError,
    TtsUnavailableError,
)
from ai_video_generator.integrations.audiovisual_generation_provider import (
    DurationSelection,
    GeneratedClip,
    GenerationRequest,
    ProviderCapabilities,
)
from ai_video_generator.integrations.narration_synthesizer import (
    NarrationSynthesizer,
)
from ai_video_generator.integrations.speech_text import (
    SPEECH_TEXT_VERSION,
    normalize_for_speech,
)
from ai_video_generator.integrations.egyptian_lexicon import (
    EGYPTIAN_LEXICON_VERSION,
    LexiconMode,
    apply_egyptian_lexicon,
)
from ai_video_generator.integrations.terminology import (
    ARABIC_TERMINOLOGY_VERSION,
    plan_segment_speech,
)
from ai_video_generator.models.scene import NARRATION_MODEL_VERSION
from ai_video_generator.video.media_probe import FFmpegTools
from ai_video_generator.video.generation_contract import SceneSpec, SourceFigureSpec
from ai_video_generator.video.text_rendering import (
    contains_arabic,
    needs_dual_script,
    contrasting_text_color,
    draw_grid,
    draw_wrapped,
    load_font,
    load_premium_font,
    parse_color,
    shape_arabic,
    wrap_text,
)
from ai_video_generator.video.text_layout import TextLayout, fit_text_block
from ai_video_generator.utils.paths import resolve_within
from ai_video_generator.whiteboard.layout_contract import (
    RENDER_SAFE_BOTTOM,
    SAFE_BOTTOM,
)

_RENDERER_VERSION = "deterministic-whiteboard-8-premium"
# Finish progressive content before the final frames so formulas and diagrams
# remain readable for a short hold instead of completing at the last instant.
_CONTENT_COMPLETE_FRACTION = 0.88
_MAX_SUPERSAMPLE_WIDTH = 960
_STORY_BOUNDARY_FADE_SECONDS = 0.20
_STORY_FINAL_FADE_SECONDS = 0.45


def frame_progress(frame_index: int, fps: int, total_seconds: float) -> float:
    """Map a video frame to the authored audio timeline.

    The renderer deliberately appends a short video tail after the narration.
    Normalizing frame progress over that padded duration shifted every visual
    event later than its audio timestamp.  This helper keeps visual time equal
    to media time and clamps the tail to the final authored frame.
    """
    if total_seconds <= 0 or fps <= 0:
        return 0.0
    elapsed = max(0.0, float(frame_index)) / float(fps)
    return min(1.0, elapsed / float(total_seconds))


def story_fade_amount(
    current_seconds: float,
    total_seconds: float,
    boundaries: Iterable[float],
    *,
    boundary_fade_seconds: float = _STORY_BOUNDARY_FADE_SECONDS,
    final_fade_seconds: float = _STORY_FINAL_FADE_SECONDS,
) -> float:
    """Return the whiteboard blend for a pre-rolled concept transition.

    The boundary fade runs only *before* the next concept starts, while the
    previous sentence is already in its comprehension hold.  At the boundary
    the new panel is fully visible, so the new sentence's first word is never
    shown through a 92%-white frame.  The final fade is unchanged.
    """
    if total_seconds <= 0:
        return 0.0
    amount = 0.0
    for boundary in boundaries:
        remaining = float(boundary) - current_seconds
        if 0.0 < remaining < boundary_fade_seconds:
            amount = max(amount, 1.0 - remaining / boundary_fade_seconds)
    remaining_total = total_seconds - current_seconds
    if remaining_total < final_fade_seconds:
        amount = max(amount, 1.0 - max(0.0, remaining_total) / final_fade_seconds)
    return min(0.92, amount)
# Playback UI (progress bar and cursor) is no longer painted into scene frames.
# Only a small bottom clip guard remains so descenders and underlines stay inside
# the canvas while educational content can use the reclaimed band.
_BOTTOM_SAFE_FRACTION = 1.0 - RENDER_SAFE_BOTTOM


class DeterministicWhiteboardProvider:
    capabilities = ProviderCapabilities(
        provider_id="deterministic_whiteboard",
        display_name="Deterministic Whiteboard Renderer (local)",
        generates_synchronized_audio=True,
        supports_duration_control=True,
        supported_durations_seconds=None,
        min_duration_seconds=1.0,
        # Long-form lessons may use multi-minute scenes; the renderer streams
        # frames, so the previous 120 s ceiling was an unnecessary restriction.
        max_duration_seconds=660.0,
        supports_separate_audio=False,
        supports_idempotency_key=True,
        supports_cancellation=False,
        output_container="mp4",
        text_render_mode=TextRenderMode.DETERMINISTIC,
        requires_credentials=False,
        is_local=True,
        notes=[
            "Not an AI generator. Renders authoritative text deterministically.",
            "Narration is synthesized locally; audio duration determines measured "
            "clip duration.",
            "Supports progressive whiteboard reveals without playback footer UI.",
        ],
    )

    def __init__(
        self,
        media_tools: FFmpegTools,
        narrator: NarrationSynthesizer,
        *,
        width: int = 1280,
        height: int = 720,
        fps: int = 24,
        preset: str = "veryfast",
        crf: int = 20,
        premium_visuals: bool = False,
    ) -> None:
        if width < 160 or height < 90:
            raise ValueError("Whiteboard dimensions are too small")
        if fps < 1:
            raise ValueError("fps must be positive")
        if not 0 <= crf <= 51:
            raise ValueError("crf must be between 0 and 51")
        self.media_tools = media_tools
        self.narrator = narrator
        self.source_root: Path | None = None
        self._figure_images: dict[str, Image.Image] = {}
        self._figure_layouts: dict[str, list[dict[str, object]]] = {}
        self._figure_lock = threading.Lock()
        self.width = width
        self.height = height
        self.fps = fps
        self.preset = preset
        self.crf = crf
        self.premium_visuals = bool(premium_visuals)
        self.story_action_culling = True
        self.capture_text_audit = False
        self._text_audit: list[dict[str, object]] = []
        self._label_audit: list[dict[str, object]] = []

    @property
    def cache_identity(self) -> dict:
        """Return every provider setting that changes rendered media bytes."""
        selected = getattr(self.narrator, "selected_name", None)
        return {
            "provider": self.capabilities.provider_id,
            "renderer": _RENDERER_VERSION,
            "width": self.width,
            "height": self.height,
            "fps": self.fps,
            "preset": self.preset,
            "crf": self.crf,
            "premium_visuals": self.premium_visuals,
            "narrator": self.narrator.name,
            "narrator_selected": selected,
            "narrator_rate": getattr(self.narrator, "rate", None),
            "narrator_identity": getattr(self.narrator, "cache_identity", None),
            "speech_text_version": SPEECH_TEXT_VERSION,
            "narration_model_version": NARRATION_MODEL_VERSION,
            "arabic_terminology_version": ARABIC_TERMINOLOGY_VERSION,
        }

    def check_ready(self) -> None:
        self.media_tools.ensure_available()
        if not self.narrator.available():
            raise ProviderCapabilityError(
                "No narration synthesizer is available for the selected "
                "language. The deterministic whiteboard provider cannot "
                "generate narration audio.",
                provider=self.capabilities.provider_id,
            )
        if self.narrator.name == "auto_local" and getattr(
            self.narrator, "selected_name", "missing"
        ) is None:
            raise ProviderCapabilityError(
                "No local narration synthesizer is available. Install Windows "
                "System.Speech support or use an FFmpeg build with flite.",
                provider=self.capabilities.provider_id,
            )

    def resolve_duration(self, requested_seconds: float) -> DurationSelection:
        if requested_seconds <= 0:
            raise ProviderCapabilityError(
                "Requested duration must be positive",
                provider=self.capabilities.provider_id,
            )
        minimum = self.capabilities.min_duration_seconds or 1.0
        maximum = self.capabilities.max_duration_seconds or 120.0
        if not minimum <= requested_seconds <= maximum:
            raise ProviderCapabilityError(
                f"Requested duration {requested_seconds:.2f}s is outside the local "
                f"renderer's supported range {minimum:.2f}-{maximum:.2f}s",
                provider=self.capabilities.provider_id,
                details={
                    "requested_seconds": requested_seconds,
                    "min_seconds": minimum,
                    "max_seconds": maximum,
                },
            )
        return DurationSelection(
            requested_seconds=requested_seconds,
            selected_seconds=requested_seconds,
            duration_control=True,
            note=(
                "The local renderer uses the measured narration WAV duration plus a "
                "short audio tail as the final clip duration; the target guides "
                "narration pacing but is not copied into metadata as actual duration."
            ),
        )

    def generate(self, request: GenerationRequest) -> GeneratedClip:
        self.check_ready()
        deadline = time.monotonic() + request.timeout_seconds
        scene = request.scene
        self.source_root = (
            Path(request.source_root).expanduser().resolve()
            if request.source_root is not None
            else None
        )
        output_dir = Path(request.output_dir).resolve()
        output_dir.mkdir(parents=True, exist_ok=True)
        narration_path = output_dir / "narration.wav"
        silent_path = output_dir / "silent-video.mp4"
        output_path = output_dir / f"{scene.scene_id}.mp4"
        manifest_path = output_dir / f"{scene.scene_id}.manifest.json"

        remaining = max(1.0, deadline - time.monotonic())
        language = getattr(scene, "language", "en")
        if getattr(scene, "speech_narration", None):
            provider_text = scene.speech_narration
        else:
            # Legacy scene manifests predate structured narration. Resolve the
            # speech-only terminology form deterministically instead of sending
            # English technical terms to an Arabic voice.
            provider_text = plan_segment_speech(
                scene.narration,
                language=language,
                preserve_english_terms=bool(
                    getattr(self.narrator, "preserve_english_terms", False)
                ),
            ).speech_text
        narrator_strategy = getattr(self.narrator, "strategy", "single")
        lexicon_replacements = []
        lexicon_version = None
        if language == "ar-EG" and narrator_strategy in {
            "lexicon",
            "lexicon_extended",
        }:
            lexicon_mode = (
                LexiconMode.EXTENDED
                if narrator_strategy == "lexicon_extended"
                else LexiconMode.SAFE
            )
            applied = apply_egyptian_lexicon(
                provider_text, mode=lexicon_mode
            )
            provider_text = applied.text
            lexicon_version = applied.version
            lexicon_replacements = [
                {
                    "canonical": item.canonical,
                    "spoken": item.spoken,
                    "status": item.status.value,
                    "confidence": item.confidence,
                }
                for item in applied.replacements
            ]
        try:
            self.narrator.synthesize(
                normalize_for_speech(provider_text, language=language),
                narration_path,
                timeout_seconds=remaining,
            )
        except TtsUnavailableError as exc:
            raise ProviderCapabilityError(
                "Local narration synthesis failed; refusing to generate a scene "
                "with missing narration.",
                provider=self.capabilities.provider_id,
                details=exc.details,
                cause=exc,
            ) from exc

        try:
            narration_info = self.media_tools.probe(narration_path)
        except MediaProbeError as exc:
            raise ProviderOutputError(
                "Narration audio could not be measured after synthesis.",
                provider=self.capabilities.provider_id,
                retryable=True,
                details=exc.details,
                cause=exc,
            ) from exc
        audio_duration = narration_info.duration_seconds
        if audio_duration <= 0:
            raise ProviderOutputError(
                "Narration audio has no measurable duration.",
                provider=self.capabilities.provider_id,
                retryable=True,
            )
        video_duration = audio_duration + 0.25
        maximum = self.capabilities.max_duration_seconds or 120.0
        if video_duration > maximum:
            raise ProviderCapabilityError(
                f"Narration is {audio_duration:.2f}s long, exceeding the local "
                f"renderer maximum of {maximum:.2f}s.",
                provider=self.capabilities.provider_id,
                details={"audio_duration_seconds": audio_duration},
            )

        frame_count = max(1, math.ceil(video_duration * self.fps))
        self._encode_frames(
            self._frames(scene, frame_count, video_duration),
            silent_path,
            deadline=deadline,
            request_timeout=request.timeout_seconds,
        )
        self._mux_audio(
            silent_path,
            narration_path,
            output_path,
            video_duration,
            deadline,
            request.timeout_seconds,
        )

        rendered_texts = self._rendered_texts(scene)
        manifest = {
            "schema_version": "1.0",
            "renderer": _RENDERER_VERSION,
            "scene_id": scene.scene_id,
            "scene_index": scene.scene_index,
            "rendered_texts": rendered_texts,
            "source_figure_renders": self._figure_layouts.get(scene.scene_id, []),
            "background_color": scene.visual.background_color,
            "accent_color": scene.visual.accent_color,
            "whiteboard_style": scene.visual.whiteboard_style,
            "width": self.width,
            "height": self.height,
            "fps": self.fps,
            "frame_count": frame_count,
            "narration_sha256": scene.narration_sha256,
            "speech_narration_sha256": scene.speech_narration_sha256,
            "narration_model_version": NARRATION_MODEL_VERSION,
            "arabic_terminology_version": ARABIC_TERMINOLOGY_VERSION,
            "egyptian_lexicon_version": lexicon_version,
            "egyptian_lexicon_replacements": lexicon_replacements,
            "provider_speech_text_sha256": hashlib.sha256(
                provider_text.encode("utf-8")
            ).hexdigest(),
            "narration_segments": [
                segment.model_dump(mode="json")
                for segment in scene.narration_segments
            ],
            "delivery_intent_support": "metadata_only",
            "narrator": self.narrator.name,
            "audio_duration_seconds": audio_duration,
            "video_duration_seconds": video_duration,
            "target_duration_seconds": scene.target_duration_seconds,
            "predicted_duration_seconds": scene.target_duration_seconds,
            "measured_duration_seconds": audio_duration,
            "progressive_reveal": True,
            "presenter_visible": False,
        }
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )

        warnings: list[str] = []
        unsafe_text_regions = sorted(
            {
                action.region.region_id
                for action in scene.visual.drawing_actions
                if action.region is not None
                and action.text
                and action.region.y + action.region.height > SAFE_BOTTOM + 1e-6
            }
        )
        if unsafe_text_regions:
            warnings.append(
                "Text region(s) enter the reserved bottom band: "
                + ", ".join(unsafe_text_regions)
                + ". The renderer lifts this text above the assembly overlay and "
                "it may overlap diagram geometry; add a layout_contract and keep "
                "content above y=0.84."
            )
        if abs(audio_duration - scene.target_duration_seconds) > 1.5:
            warnings.append(
                f"Narration audio is {audio_duration:.2f}s; target was "
                f"{scene.target_duration_seconds:.2f}s. Measured duration is "
                "recorded, not the target."
            )

        return GeneratedClip(
            video_path=output_path,
            manifest_path=manifest_path,
            provider=self.capabilities.provider_id,
            model=_RENDERER_VERSION,
            request_id=f"local-{uuid.uuid4().hex}",
            text_render_mode=TextRenderMode.DETERMINISTIC,
            renderer=_RENDERER_VERSION,
            narration_sha256=scene.narration_sha256,
            provider_metadata={
                "renderer": _RENDERER_VERSION,
                "narrator": self.narrator.name,
                "whiteboard_style": scene.visual.whiteboard_style,
                "background_color": scene.visual.background_color,
                "accent_color": scene.visual.accent_color,
                "audio_duration_seconds": audio_duration,
                "speech_narration_sha256": scene.speech_narration_sha256,
                "narration_model_version": NARRATION_MODEL_VERSION,
                "arabic_terminology_version": ARABIC_TERMINOLOGY_VERSION,
                "egyptian_lexicon_version": lexicon_version,
                "provider_speech_text_sha256": hashlib.sha256(
                    provider_text.encode("utf-8")
                ).hexdigest(),
                "delivery_intent_support": "metadata_only",
                "frame_count": frame_count,
                "progressive_reveal": True,
                "presenter_visible": False,
            },
            warnings=warnings,
        )

    # -------------------------------------------------------------- rendering

    def audit_scene_text(self, scene: SceneSpec) -> list[dict[str, object]]:
        """Render sampled beats and return deterministic text-layout records.

        The records come from the same drawing path as the video. Premium mode
        raises instead of truncating, so an audit cannot report a clipped block
        as a success.
        """
        previous = self.capture_text_audit
        records: list[dict[str, object]] = []
        self.capture_text_audit = True
        try:
            if scene.visual.story_events:
                points = sorted(
                    {
                        round(
                            min(
                                0.999,
                                max(
                                    0.001,
                                    event.end_fraction - 0.002,
                                ),
                            ),
                            6,
                        )
                        for event in scene.visual.story_events
                    }
                )
            else:
                points = [1.0]
            seen: set[tuple[str, str]] = set()
            for progress in points:
                self._text_audit = []
                self._label_audit = []
                self._render_frame(scene, progress)
                for record in [*self._text_audit, *self._label_audit]:
                    key = (
                        str(record.get("action_id") or ""),
                        str(record.get("text") or record.get("label") or ""),
                    )
                    if key in seen:
                        continue
                    seen.add(key)
                    item = dict(record)
                    item["sample_progress"] = progress
                    item["scene_id"] = scene.scene_id
                    records.append(item)
        finally:
            self.capture_text_audit = previous
            self._text_audit = []
            self._label_audit = []
        return records

    @staticmethod
    def _rendered_texts(scene: SceneSpec) -> list[str]:
        texts: list[str] = []
        if scene.visual.show_scene_title:
            texts.append(scene.title)
        if not any(
            figure.layout != "side_by_side"
            for figure in scene.visual.source_figures
        ):
            texts.extend(element.text for element in scene.visual.text_elements)
        texts.extend(
            figure.caption
            for figure in scene.visual.source_figures
            if figure.caption
        )
        return texts

    def _source_figure_image(self, figure: SourceFigureSpec) -> Image.Image:
        cached = self._figure_images.get(figure.figure_sha256)
        if cached is not None:
            return cached
        if self.source_root is None:
            raise ProviderOutputError(
                "Scene references a source figure but no source root was supplied",
                provider=self.capabilities.provider_id,
                details={"figure_id": figure.figure_id},
            )
        try:
            path = resolve_within(self.source_root, figure.artifact_key)
        except Exception as exc:
            raise ProviderOutputError(
                "Source figure path is unsafe or missing",
                provider=self.capabilities.provider_id,
                details={"figure_id": figure.figure_id},
                cause=exc,
            ) from exc
        if not path.is_file():
            raise ProviderOutputError(
                "Source figure asset is missing",
                provider=self.capabilities.provider_id,
                details={
                    "figure_id": figure.figure_id,
                    "artifact_key": figure.artifact_key,
                },
            )
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != figure.figure_sha256:
            raise ProviderOutputError(
                "Source figure asset hash does not match the scene contract",
                provider=self.capabilities.provider_id,
                details={
                    "figure_id": figure.figure_id,
                    "expected_sha256": figure.figure_sha256,
                    "observed_sha256": digest,
                },
            )
        try:
            with Image.open(path) as opened:
                # Bound decode memory for very large textbook figures while
                # preserving the aspect ratio. The LANCZOS resize below still
                # produces a high-quality display copy.
                max_decode = (max(320, self.width * 2), max(180, self.height * 2))
                if hasattr(opened, "draft"):
                    opened.draft("RGB", max_decode)
                rendered = ImageOps.exif_transpose(opened)
                if rendered.width > max_decode[0] or rendered.height > max_decode[1]:
                    rendered.thumbnail(max_decode, Image.LANCZOS)
                rendered = rendered.convert("RGB")
        except Exception as exc:
            raise ProviderOutputError(
                "Source figure image could not be decoded",
                provider=self.capabilities.provider_id,
                details={"figure_id": figure.figure_id},
                cause=exc,
            ) from exc
        with self._figure_lock:
            self._figure_images[figure.figure_sha256] = rendered
        return rendered

    @staticmethod
    def _fit_image(
        source: Image.Image, max_width: int, max_height: int
    ) -> tuple[int, int]:
        if source.width <= 0 or source.height <= 0:
            raise ProviderOutputError("Source figure has invalid pixel dimensions")
        ratio = min(max_width / source.width, max_height / source.height)
        ratio = max(ratio, 0.000001)
        width = max(1, int(round(source.width * ratio)))
        height = max(1, int(round(source.height * ratio)))
        return width, height

    def _draw_source_figure(
        self,
        image: Image.Image,
        draw: ImageDraw.ImageDraw,
        figure: SourceFigureSpec,
        *,
        box: tuple[int, int, int, int],
        render_width: int,
        render_height: int,
        scale: float,
        accent: tuple[int, int, int],
        text_color: tuple[int, int, int],
        body_font,
    ) -> dict[str, object]:
        """Draw one figure inside a reserved pane, preserving aspect ratio."""
        left, top, right, bottom = box
        if right <= left or bottom <= top:
            raise ProviderOutputError("Source figure pane has no usable area")
        source_image = self._source_figure_image(figure)
        pad = max(8, int(12 * scale))
        caption_text = (figure.caption or "").strip()
        caption_arabic = contains_arabic(caption_text)
        caption_mixed = caption_arabic and needs_dual_script(caption_text)
        caption_font = load_font(
            max(11, int(22 * scale)),
            "regular",
            arabic=caption_arabic,
            mixed=caption_mixed,
        )
        caption_lines: list[str] = []
        caption_line_height = max(14, int(28 * scale))
        caption_height = 0
        if caption_text:
            max_caption_width = max(40, right - left - 2 * pad)
            caption_font, caption_lines, caption_line_height = self._fit_text(
                draw,
                caption_text,
                base_size=max(11, int(22 * scale)),
                weight="regular",
                max_width=max_caption_width,
                max_height=max(24, int(78 * scale)),
                scale=scale,
                arabic=caption_arabic,
                mixed=caption_mixed,
            )
            caption_height = (
                len(caption_lines) * caption_line_height + max(10, int(16 * scale))
            )
        image_area_width = max(20, right - left - 2 * pad)
        image_area_height = max(20, bottom - top - 2 * pad - caption_height)
        image_width, image_height = self._fit_image(
            source_image, image_area_width, image_area_height
        )
        card_width = image_width + 2 * pad
        card_height = image_height + 2 * pad + caption_height
        card_left = left + max(0, (right - left - card_width) // 2)
        card_top = top + max(0, (bottom - top - card_height) // 2)
        card_right = card_left + card_width
        card_bottom = card_top + card_height

        shadow_offset = max(2, int(4 * scale))
        draw.rounded_rectangle(
            [
                (card_left + shadow_offset, card_top + shadow_offset),
                (card_right + shadow_offset, card_bottom + shadow_offset),
            ],
            radius=max(6, int(14 * scale)),
            fill=(0, 0, 0, 24),
        )
        draw.rounded_rectangle(
            [(card_left, card_top), (card_right, card_bottom)],
            radius=max(6, int(14 * scale)),
            fill=(255, 255, 255, 255),
            outline=tuple(int(c * 0.72 + 255 * 0.28) for c in accent),
            width=max(1, int(2 * scale)),
        )
        image_left = card_left + pad
        image_top = card_top + pad
        image_right = image_left + image_width
        image_bottom = image_top + image_height
        resized = source_image.resize(
            (image_width, image_height), Image.LANCZOS
        )
        image.paste(resized, (image_left, image_top))

        highlight_rect = None
        if figure.highlight_box is not None:
            box_spec = figure.highlight_box
            highlight_rect = (
                image_left + int(box_spec.x * image_width),
                image_top + int(box_spec.y * image_height),
                image_left + int((box_spec.x + box_spec.width) * image_width),
                image_top + int((box_spec.y + box_spec.height) * image_height),
            )
            overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
            overlay_draw = ImageDraw.Draw(overlay)
            overlay_draw.rectangle(
                highlight_rect, fill=(245, 158, 11, 45)
            )
            overlay_draw.rectangle(
                highlight_rect,
                outline=(194, 65, 12, 255),
                width=max(2, int(4 * scale)),
            )
            image.alpha_composite(overlay)

        caption_rect = None
        if caption_lines:
            caption_top = image_bottom + max(4, int(8 * scale))
            caption_left = card_left + pad
            caption_right = card_right - pad
            caption_rect = (
                caption_left,
                caption_top,
                caption_right,
                min(card_bottom - pad, caption_top + len(caption_lines) * caption_line_height),
            )
            text_y = caption_top
            for line in caption_lines:
                visible = shape_arabic(line) if caption_arabic else line
                text_width = draw.textlength(
                    visible,
                    font=caption_font,
                    direction="rtl" if caption_arabic else None,
                )
                draw.text(
                    (caption_left + max(0, (caption_right - caption_left - text_width) / 2), text_y),
                    visible,
                    font=caption_font,
                    fill=text_color,
                    direction="rtl" if caption_arabic else None,
                    language="ar" if caption_arabic else None,
                )
                text_y += caption_line_height

        def norm(rect: tuple[int, int, int, int] | None) -> list[float] | None:
            if rect is None:
                return None
            return [
                round(rect[0] / render_width, 6),
                round(rect[1] / render_height, 6),
                round(rect[2] / render_width, 6),
                round(rect[3] / render_height, 6),
            ]

        return {
            "figure_id": figure.figure_id,
            "figure_sha256": figure.figure_sha256,
            "page_number": figure.page_number,
            "layout": figure.layout,
            "caption": figure.caption,
            "image_rect": norm((image_left, image_top, image_right, image_bottom)),
            "card_rect": norm((card_left, card_top, card_right, card_bottom)),
            "caption_rect": norm(caption_rect),
            "highlight_rect": norm(highlight_rect),
            "source_width": source_image.width,
            "source_height": source_image.height,
            "rendered_width": image_width,
            "rendered_height": image_height,
        }

    @staticmethod
    def _explanation_pane_scene(
        scene: SceneSpec,
        *,
        pane: tuple[int, int, int, int],
        render_width: int,
        render_height: int,
    ) -> SceneSpec:
        clone = scene.model_copy(deep=True)
        clone.visual.source_figures = []
        left, top, right, bottom = pane
        pane_width = max(1, right - left)
        pane_height = max(1, bottom - top)

        def point_x(value: float) -> float:
            return max(0.0, min(1.0, (left + value * pane_width) / render_width))

        def point_y(value: float) -> float:
            return max(0.0, min(1.0, (top + value * pane_height) / render_height))

        for action in clone.visual.drawing_actions:
            for point in action.points:
                point.x = point_x(point.x)
                point.y = point_y(point.y)
            if action.region is not None:
                region = action.region
                old_x, old_y = region.x, region.y
                old_w, old_h = region.width, region.height
                region.x = point_x(old_x)
                region.y = point_y(old_y)
                region.width = max(0.000001, old_w * pane_width / render_width)
                region.height = max(0.000001, old_h * pane_height / render_height)
                if region.x + region.width > 1.0:
                    region.width = max(0.000001, 1.0 - region.x)
                if region.y + region.height > 1.0:
                    region.height = max(0.000001, 1.0 - region.y)
        return clone

    def _figure_rects(
        self,
        scene: SceneSpec,
        *,
        render_width: int,
        render_height: int,
        top: int,
        safe_bottom: int,
        margin: int,
        scale: float,
    ) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int] | None]:
        figure = scene.visual.source_figures[0]
        gap = max(16, int(34 * scale))
        if figure.layout == "side_by_side":
            body_width = render_width - 2 * margin
            explanation_width = int(body_width * 0.52)
            pane = (
                margin,
                top,
                margin + explanation_width,
                safe_bottom,
            )
            figure_box = (
                pane[2] + gap,
                top,
                render_width - margin,
                safe_bottom,
            )
            return figure_box, pane
        return (margin, top, render_width - margin, safe_bottom), None

    def _frames(
        self, scene: SceneSpec, frame_count: int, duration: float
    ) -> Iterator[bytes]:
        # The scene actions are authored against the lesson timeline.  Use the
        # real media clock (frame time / timeline duration) instead of
        # normalizing over the video's padded duration, which made every visual
        # event run late by up to the 0.25 s renderer tail.
        total = float(scene.target_duration_seconds or duration or 0.0)
        for frame_index in range(frame_count):
            progress = frame_progress(frame_index, self.fps, total)
            image = self._render_frame(scene, progress)
            yield image.tobytes()

    def _render_frame(self, scene: SceneSpec, progress: float) -> Image.Image:
        # Storyboard scenes use the full scene timeline so every narration beat
        # gets its own reveal window. Legacy scenes finish their content early.
        content_progress = (
            progress
            if scene.visual.story_events
            else min(1.0, progress / _CONTENT_COMPLETE_FRACTION)
        )
        # Supersample small outputs for geometry/text anti-aliasing. Large
        # outputs render natively to keep frame time and memory reasonable.
        supersample = 2 if self.width <= _MAX_SUPERSAMPLE_WIDTH else 1
        render_width = self.width * supersample
        render_height = self.height * supersample
        scale = render_width / 1280
        background = parse_color(scene.visual.background_color)
        accent = parse_color(scene.visual.accent_color, "#2563EB")
        text_color = contrasting_text_color(scene.visual.background_color)
        if self.premium_visuals:
            grid_color = tuple(
                int(channel * 0.975 + 247 * 0.025) for channel in background
            )
        else:
            grid_color = tuple(
                int(channel * 0.92 + 255 * 0.08) for channel in background
            )
        image = Image.new(
            "RGBA", (render_width, render_height), background + (255,)
        )
        draw = ImageDraw.Draw(image)
        draw_grid(
            draw,
            (render_width, render_height),
            color=grid_color,
            spacing=max(24, int(48 * scale)),
        )

        if self.premium_visuals:
            title_size = max(22, int(48 * scale))
            body_size = max(16, int(34 * scale))
            code_size = max(14, int(27 * scale))
            label_size = max(13, int(24 * scale))
        else:
            title_size = max(20, int(44 * scale))
            body_size = max(14, int(30 * scale))
            code_size = max(13, int(25 * scale))
            label_size = max(11, int(20 * scale))
        scene_arabic = contains_arabic(
            " ".join(
                [
                    scene.title,
                    scene.narration,
                    *[action.text or "" for action in scene.visual.drawing_actions],
                    *[element.text for element in scene.visual.text_elements],
                ]
            )
        )
        title_arabic = contains_arabic(scene.title)
        title_mixed = title_arabic and needs_dual_script(scene.title)
        font_loader = load_premium_font if self.premium_visuals else load_font
        title_font = font_loader(
            title_size,
            "bold",
            arabic=title_arabic,
            mixed=title_mixed,
        )
        body_font = font_loader(body_size, "regular", arabic=scene_arabic)
        code_font = font_loader(code_size, "mono")
        label_font = font_loader(label_size, "regular", arabic=scene_arabic)

        margin = int(72 * scale)
        title_y = int(28 * scale)
        y = title_y
        if scene.visual.show_scene_title:
            # Reserve a title band that cannot overlap renderable geometry. Text
            # slots are clamped to the final title bottom below; geometry points
            # are absolute, so the title must fit above the topmost geometry.
            geometry_tops = [
                int(point.y * render_height)
                for action in scene.visual.drawing_actions
                if not scene.visual.source_figures
                and action.action_type
                not in {"write_text", "write_equation"}
                for point in action.points
            ]
            content_tops = [
                int(action.region.y * render_height)
                for action in scene.visual.drawing_actions
                if not scene.visual.source_figures
                and action.region is not None
            ]
            title_band_bottom = (
                min(geometry_tops)
                if geometry_tops
                else (
                    min(content_tops)
                    if content_tops
                    else int(0.2 * render_height)
                )
            )
            title_band_bottom = max(
                title_y + int(28 * scale), title_band_bottom
            )
            title_font, title_lines, title_line_height = self._fit_text(
                draw,
                scene.title,
                base_size=title_size,
                weight="bold",
                max_width=render_width - 2 * margin - int(26 * scale),
                max_height=max(
                    int(24 * scale),
                    title_band_bottom - title_y - int(4 * scale),
                ),
                scale=scale,
                arabic=title_arabic,
                mixed=title_mixed,
            )
            title_height = title_line_height * len(title_lines)
            bar_width = max(5, int((10 if self.premium_visuals else 8) * scale))
            draw.rounded_rectangle(
                [
                    (margin, title_y + int(4 * scale)),
                    (
                        margin + bar_width,
                        title_y + max(int(24 * scale), title_height),
                    ),
                ],
                radius=max(2, int(3 * scale)),
                fill=accent,
            )
            text_y = title_y
            title_right = render_width - margin
            for line in title_lines:
                draw_x = margin + int(26 * scale)
                if title_arabic:
                    width = int(
                        draw.textlength(
                            line, font=title_font, direction="rtl"
                        )
                    )
                    draw_x = max(margin, title_right - width)
                draw.text(
                    (draw_x, text_y),
                    shape_arabic(line),
                    font=title_font,
                    fill=text_color,
                    direction="rtl" if title_arabic else None,
                    language="ar" if title_arabic else None,
                )
                text_y += title_line_height
            title_bottom = text_y
            divider_y = title_bottom + int(10 * scale)
            if content_tops:
                # Keep the rule above absolute geometry, but do not stretch it
                # down to a low content region just because that region exists.
                divider_y = min(
                    divider_y, int(content_tops[0]) - int(6 * scale)
                )
            divider_y = max(divider_y, title_bottom + int(2 * scale))
            draw.line(
                [(margin, divider_y), (render_width - margin, divider_y)],
                fill=accent,
                width=max(1, int((2 if self.premium_visuals else 3) * scale)),
            )
            y = divider_y + int(20 * scale)
        else:
            y = int(70 * scale)

        body_width = render_width - 2 * margin
        safe_bottom = render_height - max(
            int(6 * scale), int(_BOTTOM_SAFE_FRACTION * render_height)
        )
        bboxes: dict[str, tuple[float, float, float, float]] = {}
        if scene.visual.source_figures:
            figure = scene.visual.source_figures[0]
            figure_box, pane = self._figure_rects(
                scene,
                render_width=render_width,
                render_height=render_height,
                top=y,
                safe_bottom=safe_bottom,
                margin=margin,
                scale=scale,
            )
            render_record = self._draw_source_figure(
                image,
                draw,
                figure,
                box=figure_box,
                render_width=render_width,
                render_height=render_height,
                scale=scale,
                accent=accent,
                text_color=text_color,
                body_font=body_font,
            )
            with self._figure_lock:
                self._figure_layouts[scene.scene_id] = [render_record]
            draw = ImageDraw.Draw(image)
            if pane is not None:
                pane_scene = self._explanation_pane_scene(
                    scene,
                    pane=pane,
                    render_width=render_width,
                    render_height=render_height,
                )
                pane_width = pane[2] - pane[0]
                y, bboxes = self._draw_actions(
                    draw,
                    pane_scene,
                    content_progress,
                    render_width=render_width,
                    render_height=render_height,
                    scale=scale,
                    margin=pane[0],
                    start_y=pane[1],
                    body_width=pane_width,
                    text_color=text_color,
                    accent=accent,
                    background=background,
                    body_font=body_font,
                    code_font=code_font,
                    label_font=label_font,
                    body_size=body_size,
                    code_size=code_size,
                    safe_bottom=pane[3],
                    min_x=pane[0],
                    max_x=pane[2],
                )
                y = self._draw_supplementary_text(
                    draw,
                    pane_scene,
                    content_progress,
                    render_width=render_width,
                    render_height=render_height,
                    scale=scale,
                    margin=pane[0],
                    start_y=y,
                    body_width=pane_width,
                    text_color=text_color,
                    accent=accent,
                    background=background,
                    body_font=body_font,
                    code_font=code_font,
                    body_size=body_size,
                    code_size=code_size,
                    safe_bottom=pane[3],
                    right_bound=pane[2],
                )
                if pane_scene.visual.highlight_cues:
                    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
                    overlay_draw = ImageDraw.Draw(overlay)
                    self._draw_highlights(
                        overlay_draw,
                        pane_scene.visual.highlight_cues,
                        content_progress,
                        bboxes=bboxes,
                        actions={
                            action.action_id: action
                            for action in pane_scene.visual.drawing_actions
                        },
                        scale=scale,
                        accent=accent,
                        text_color=text_color,
                        render_width=render_width,
                        render_height=render_height,
                        margin=pane[0],
                    )
                    image.alpha_composite(overlay)
                    draw = ImageDraw.Draw(image)
        elif scene.visual.drawing_actions:
            y, bboxes = self._draw_actions(
                draw,
                scene,
                content_progress,
                render_width=render_width,
                render_height=render_height,
                scale=scale,
                margin=margin,
                start_y=y,
                body_width=body_width,
                text_color=text_color,
                accent=accent,
                background=background,
                body_font=body_font,
                code_font=code_font,
                label_font=label_font,
                body_size=body_size,
                code_size=code_size,
                safe_bottom=safe_bottom,
            )
            y = self._draw_supplementary_text(
                draw,
                scene,
                content_progress,
                render_width=render_width,
                render_height=render_height,
                scale=scale,
                margin=margin,
                start_y=y,
                body_width=body_width,
                text_color=text_color,
                accent=accent,
                background=background,
                body_font=body_font,
                code_font=code_font,
                body_size=body_size,
                code_size=code_size,
                safe_bottom=safe_bottom,
            )
            if scene.visual.highlight_cues:
                overlay = Image.new(
                    "RGBA", image.size, (0, 0, 0, 0)
                )
                overlay_draw = ImageDraw.Draw(overlay)
                self._draw_highlights(
                    overlay_draw,
                    scene.visual.highlight_cues,
                    content_progress,
                    bboxes=bboxes,
                    actions={
                        action.action_id: action
                        for action in scene.visual.drawing_actions
                    },
                    scale=scale,
                    accent=accent,
                    text_color=text_color,
                    render_width=render_width,
                    render_height=render_height,
                    margin=margin,
                )
                image = Image.alpha_composite(image, overlay)
                draw = ImageDraw.Draw(image)
        else:
            y = self._draw_legacy_text(
                draw,
                scene,
                content_progress,
                render_width=render_width,
                render_height=render_height,
                scale=scale,
                margin=margin,
                start_y=y,
                body_width=body_width,
                text_color=text_color,
                accent=accent,
                background=background,
                grid_color=grid_color,
                body_font=body_font,
                code_font=code_font,
                body_size=body_size,
                code_size=code_size,
                safe_bottom=safe_bottom,
            )

        image = self._apply_story_fade(image, scene, progress, background)

        if supersample > 1:
            return image.convert("RGB").resize(
                (self.width, self.height), Image.LANCZOS
            )
        return image.convert("RGB")

    def _apply_story_fade(
        self,
        image: Image.Image,
        scene: SceneSpec,
        progress: float,
        background: tuple[int, ...],
    ) -> Image.Image:
        """Fade whole frames through the board color at concept boundaries.

        The lesson is one continuous scene. A short whiteboard-color dip keeps
        concept changes from reading as hard slide cuts without introducing an
        overlapping crossfade or trimming any spoken audio.
        """
        total = float(scene.target_duration_seconds or 0.0)
        if total <= 0 or not scene.visual.story_events:
            return image
        current = max(0.0, min(1.0, progress)) * total
        boundaries = [
            (
                float(event.start_seconds)
                if event.start_seconds is not None
                else float(event.start_fraction) * total
            )
            for event in scene.visual.story_events[1:]
        ]
        amount = story_fade_amount(current, total, boundaries)
        if amount <= 0:
            return image
        amount = min(0.92, amount)
        color = tuple(background[:3]) + (255,)
        layer = Image.new("RGBA", image.size, color)
        return Image.blend(image, layer, amount)

    def _draw_legacy_text(
        self,
        draw: ImageDraw.ImageDraw,
        scene: SceneSpec,
        progress: float,
        *,
        render_width: int,
        render_height: int,
        scale: float,
        margin: int,
        start_y: int,
        body_width: int,
        text_color: tuple[int, int, int],
        accent: tuple[int, int, int],
        background: tuple[int, int, int],
        grid_color: tuple[int, int, int],
        body_font,
        code_font,
        body_size: int,
        code_size: int,
        safe_bottom: int,
    ) -> int:
        y = start_y
        elements = scene.visual.text_elements
        reveal_count = (
            0
            if not elements
            else min(len(elements), 1 + int(progress * len(elements)))
        )
        active_index = reveal_count - 1 if reveal_count else -1

        if not elements:
            self._draw_abstract_diagram(
                draw,
                scene,
                (margin, y, render_width - margin, safe_bottom),
                accent,
            )
        for index, element in enumerate(elements[:reveal_count]):
            if y >= safe_bottom:
                break
            is_active = index == active_index
            if element.kind in {"code", "equation"}:
                box_top = y
                lines = wrap_text(
                    draw, element.text, code_font, body_width - int(36 * scale)
                )
                line_height = code_size + max(4, int(8 * scale))
                available_lines = max(
                    0,
                    int(
                        (safe_bottom - box_top - int(24 * scale))
                        // max(1, line_height)
                    ),
                )
                if available_lines <= 0:
                    break
                if len(lines) > available_lines:
                    lines = lines[:available_lines]
                    lines[-1] = lines[-1].rstrip() + "…"
                box_height = max(
                    int(52 * scale), line_height * len(lines) + int(24 * scale)
                )
                draw.rounded_rectangle(
                    [(margin, box_top), (render_width - margin, box_top + box_height)],
                    radius=max(6, int(10 * scale)),
                    fill=(15, 23, 42) if text_color[0] < 128 else (241, 245, 249),
                    outline=accent if is_active else grid_color,
                    width=max(1, int(2 * scale)),
                )
                code_color = (
                    (226, 232, 240)
                    if text_color[0] < 128
                    else (15, 23, 42)
                )
                code_y = box_top + int(12 * scale)
                for line in lines:
                    draw.text(
                        (margin + int(18 * scale), code_y),
                        line,
                        font=code_font,
                        fill=code_color,
                    )
                    code_y += line_height
                y = box_top + box_height + int(18 * scale)
            else:
                bullet_radius = max(4, int(7 * scale))
                element_arabic = contains_arabic(
                    element.text
                ) and getattr(element, "direction", "auto") != "ltr"
                element_mixed = element_arabic and needs_dual_script(element.text)
                element_font = load_font(
                    body_size,
                    "regular",
                    arabic=element_arabic,
                    mixed=element_mixed,
                )
                line_spacing = max(4, int(7 * scale))
                ascent, descent = element_font.getmetrics()
                body_line_height = max(1, ascent + descent + line_spacing)
                available_lines = max(
                    0, int((safe_bottom - y) // body_line_height)
                )
                if available_lines <= 0:
                    break
                if is_active:
                    draw.rounded_rectangle(
                        [
                            (margin - int(12 * scale), y - int(8 * scale)),
                            (
                                render_width - margin + int(8 * scale),
                                y + int(52 * scale),
                            ),
                        ],
                        radius=max(4, int(8 * scale)),
                        fill=tuple(
                            int(background[channel] * 0.90 + accent[channel] * 0.10)
                            for channel in range(3)
                        ),
                    )
                draw.ellipse(
                    [
                        (margin, y + int(10 * scale)),
                        (
                            margin + bullet_radius * 2,
                            y + int(10 * scale) + bullet_radius * 2,
                        ),
                    ],
                    fill=accent,
                )
                text_bottom = draw_wrapped(
                    draw,
                    element.text,
                    (margin + int(30 * scale), y),
                    element_font,
                    body_width - int(30 * scale),
                    text_color,
                    line_spacing=line_spacing,
                    max_lines=min(3, available_lines),
                    rtl=element_arabic,
                )
                if is_active or element.emphasis:
                    draw.line(
                        [
                            (
                                margin + int(30 * scale),
                                text_bottom + int(2 * scale),
                            ),
                            (
                                render_width - margin - int(30 * scale),
                                text_bottom + int(2 * scale),
                            ),
                        ],
                        fill=accent,
                        width=max(1, int(2 * scale)),
                    )
                y = text_bottom + int(22 * scale)
        return y

    @staticmethod
    def _ease(progress: float, easing: str) -> float:
        value = max(0.0, min(1.0, float(progress)))
        if easing == "ease_out":
            return 1.0 - (1.0 - value) ** 3
        if easing == "ease_in_out":
            return value * value * (3.0 - 2.0 * value)
        return value

    @staticmethod
    def _blend_color(
        color: tuple[int, int, int],
        background: tuple[int, int, int],
        alpha: float,
    ) -> tuple[int, int, int]:
        amount = max(0.0, min(1.0, float(alpha)))
        return tuple(
            int(round(background[index] + (color[index] - background[index]) * amount))
            for index in range(3)
        )

    @staticmethod
    def _window_progress(progress: float, start: float, end: float) -> float:
        if end <= start:
            return 1.0 if progress >= start else 0.0
        return max(0.0, min(1.0, (progress - start) / (end - start)))

    @staticmethod
    def _scaled_points(
        action, render_width: int, render_height: int
    ) -> list[tuple[float, float]]:
        return [
            (
                max(0.0, min(float(render_width), point.x * render_width)),
                max(0.0, min(float(render_height), point.y * render_height)),
            )
            for point in action.points
        ]

    @staticmethod
    def _partial_polyline(
        points: list[tuple[float, float]], progress: float
    ) -> list[tuple[float, float]]:
        if not points:
            return []
        if progress >= 1.0 or len(points) == 1:
            return list(points)
        lengths = []
        total = 0.0
        for start, end in zip(points, points[1:]):
            length = math.dist(start, end)
            lengths.append(length)
            total += length
        if total <= 0:
            return [points[0]]
        target = total * max(0.0, progress)
        result = [points[0]]
        consumed = 0.0
        for index, length in enumerate(lengths):
            if consumed + length <= target:
                result.append(points[index + 1])
                consumed += length
                continue
            if length > 0:
                fraction = (target - consumed) / length
                start, end = points[index], points[index + 1]
                result.append(
                    (
                        start[0] + (end[0] - start[0]) * fraction,
                        start[1] + (end[1] - start[1]) * fraction,
                    )
                )
            break
        return result

    def _fit_text(
        self,
        draw: ImageDraw.ImageDraw,
        text: str,
        *,
        base_size: int,
        weight: str,
        max_width: int,
        max_height: int,
        scale: float,
        arabic: bool = False,
        mixed: bool = False,
        context: str = "text",
    ):
        """Return font, complete wrapped lines, and line height.

        Premium mode never truncates text. It reduces the size within a
        readable range and raises a structured error if the complete block
        cannot fit, so a planner/layout defect cannot silently reach a video.
        """
        if self.premium_visuals:
            layout = fit_text_block(
                draw,
                text,
                base_size=base_size,
                weight=weight,
                max_width=max_width,
                max_height=max_height,
                scale=scale,
                arabic=arabic,
                mixed=mixed,
                premium=True,
                min_size=max(11, int(base_size * 0.62)),
                line_spacing=max(4, int(7 * scale)),
            )
            if not layout.fits:
                raise ProviderOutputError(
                    "Premium text block does not fit its region",
                    provider=self.capabilities.provider_id,
                    details={
                        "context": context,
                        "text": (text or "")[:240],
                        "font_size": layout.font_size,
                        "lines": len(layout.lines),
                        "required_height": layout.height,
                        "available_height": max_height,
                        "required_width": round(layout.max_line_width, 1),
                        "available_width": max_width,
                        "reason": layout.reason,
                    },
                )
            return layout.font, list(layout.lines), layout.line_height

        chosen = None
        for factor in (1.0, 0.9, 0.8, 0.7, 0.6):
            size = max(10, int(base_size * factor))
            font = load_font(size, weight, arabic=arabic, mixed=mixed)
            lines = wrap_text(
                draw,
                text,
                font,
                max(20, max_width),
                direction="rtl" if arabic else None,
            )
            line_height = size + max(4, int(8 * scale))
            max_lines = max(1, int(max_height // max(1, line_height)))
            if chosen is None:
                chosen = (font, lines, line_height, max_lines)
            if len(lines) <= max_lines:
                chosen = (font, lines, line_height, max_lines)
                break
            chosen = (font, lines, line_height, max_lines)
        font, lines, line_height, max_lines = chosen
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            if lines:
                lines[-1] = lines[-1].rstrip() + "…"
        return font, lines, line_height

    def _draw_action_text(
        self,
        draw: ImageDraw.ImageDraw,
        action,
        local: float,
        *,
        render_width: int,
        render_height: int,
        scale: float,
        margin: int,
        start_y: int,
        body_width: int,
        text_color: tuple[int, int, int],
        accent: tuple[int, int, int],
        background: tuple[int, int, int],
        body_font,
        code_font,
        body_size: int,
        code_size: int,
        slot: tuple[int, int] | None = None,
        safe_bottom: int | None = None,
    ) -> tuple[tuple[float, float, float, float], int]:
        is_equation = action.action_type in {"write_equation"}
        declared_direction = getattr(action, "direction", "auto")
        arabic = not is_equation and (
            declared_direction == "rtl"
            or (
                declared_direction == "auto"
                and contains_arabic(action.text or "")
            )
        )
        right_aligned = arabic and getattr(action, "alignment", "auto") in {
            "auto",
            "right",
        }
        # An RTL-declared line can be pure Latin (e.g. "Forward Pass"). Do not
        # force an Arabic-only face for that line; use the dual-script face so
        # Latin glyphs cannot turn into tofu boxes.
        mixed = arabic and (
            needs_dual_script(action.text or "")
            or not contains_arabic(action.text or "")
        )
        role = (getattr(action, "semantic_role", None) or "").strip()
        if self.premium_visuals and role == "focus_support":
            # Small supporting tags use the dual-script sans face so Noto
            # Arabic's generous vertical metrics do not force an oversized
            # footer band.
            mixed = True
        is_focus_kicker = role == "focus_kicker"
        is_focus_statement = role == "focus_statement"
        is_focus_support = role == "focus_support"
        is_focus_detail = role == "focus_detail"
        is_metric_value = role == "metric_value"
        base_size = code_size if is_equation else body_size
        weight = "mono" if is_equation else "regular"
        if self.premium_visuals and not is_equation:
            if is_focus_kicker:
                base_size = max(13, int(19 * scale))
                weight = "bold"
            elif is_focus_statement:
                base_size = max(16, int(body_size * 1.10))
            elif is_focus_support:
                base_size = max(15, int(21 * scale))
            elif is_focus_detail:
                base_size = max(16, int(body_size * 0.74))
            elif is_metric_value:
                base_size = max(28, int(body_size * 1.85))
                weight = "bold"
        pad = max(4, int(10 * scale))

        if action.region is not None:
            region = action.region
            left = int(region.x * render_width) + pad
            top = int(region.y * render_height) + pad
            right = int((region.x + region.width) * render_width) - pad
            bottom = int((region.y + region.height) * render_height) - pad
            if safe_bottom is not None:
                bottom = min(bottom, safe_bottom)
            indent = int((14 if is_equation else 30) * scale)
            if self.premium_visuals and is_focus_kicker:
                indent = 0
            elif self.premium_visuals and is_focus_statement:
                indent = int(14 * scale)
            if slot is not None:
                y, slot_bottom = slot
                max_width = max(20, right - left - indent)
                max_height = max(20, slot_bottom - y)
            else:
                y = top
                max_width = max(20, right - left - indent)
                max_height = max(20, bottom - y)
        else:
            left = margin
            top = start_y
            y = start_y
            indent = int((14 if is_equation else 30) * scale)
            if self.premium_visuals and is_focus_kicker:
                indent = 0
            elif self.premium_visuals and is_focus_statement:
                indent = int(14 * scale)
            max_width = max(20, body_width - indent)
            bottom_limit = (
                safe_bottom
                if safe_bottom is not None
                else render_height - int(120 * scale)
            )
            max_height = max(20, bottom_limit - y)
            right = left + body_width

        if safe_bottom is not None and y >= safe_bottom:
            # A region that starts inside the clip guard cannot render a full
            # line without crossing the canvas edge; omit it rather than clip.
            return (left, y, right, y), y

        font, lines, line_height = self._fit_text(
            draw,
            action.text or "",
            base_size=base_size,
            weight=weight,
            max_width=max_width,
            max_height=max_height,
            scale=scale,
            arabic=arabic,
            mixed=mixed,
        )
        text_height = line_height * len(lines)
        total_chars = max(1, sum(len(line) for line in lines))
        budget = int(math.ceil(total_chars * max(0.0, min(1.0, local))))

        if is_equation:
            box_bottom = y + text_height + 2 * pad
            draw.rounded_rectangle(
                [(left, y), (right, box_bottom)],
                radius=max(6, int(10 * scale)),
                fill=(15, 23, 42),
                outline=accent,
                width=max(1, int(2 * scale)),
            )
            text_color_used = (226, 232, 240)
            text_x = left + int(14 * scale)
            bbox = (left, y, right, box_bottom)
        else:
            bullet_radius = max(4, int(8 * scale))
            text_x = left
            text_width = max(
                [
                    draw.textlength(
                        shape_arabic(line) if arabic else line,
                        font=font,
                        direction="rtl" if arabic else None,
                    )
                    for line in lines
                ]
                or [0]
            )
            if self.premium_visuals and is_focus_kicker:
                text_x = right - int(text_width) if right_aligned else left
                if right_aligned:
                    bbox = (max(left, text_x - 2), y, right, y + text_height + 2 * pad)
                else:
                    bbox = (left, y, min(right, left + int(text_width) + 2), y + text_height + 2 * pad)
                draw.line(
                    [
                        (bbox[0], y - int(4 * scale)),
                        (bbox[2], y - int(4 * scale)),
                    ],
                    fill=accent,
                    width=max(2, int(2 * scale)),
                )
                text_color_used = accent
            elif self.premium_visuals and is_metric_value:
                text_x = left
                bbox = (left, y, min(right, left + int(text_width)), y + text_height)
                text_color_used = accent
            elif self.premium_visuals and is_focus_detail:
                if right_aligned:
                    text_x = right - int(text_width)
                    bbox = (max(left, text_x - 2), y, right, y + text_height)
                else:
                    text_x = left
                    bbox = (left, y, min(right, left + int(text_width) + 2), y + text_height)
                text_color_used = (71, 85, 105)
            elif self.premium_visuals and is_focus_support:
                if right_aligned:
                    text_x = right - int(text_width)
                    bbox = (max(left, text_x - 2), y, right, y + text_height)
                else:
                    text_x = left
                    bbox = (left, y, min(right, left + int(text_width) + 2), y + text_height)
                text_color_used = (71, 85, 105)
            elif self.premium_visuals and is_focus_statement:
                gutter = int(14 * scale)
                if right_aligned:
                    text_right = right - gutter
                    bbox = (
                        max(left, text_right - int(text_width)),
                        y,
                        right,
                        y + text_height,
                    )
                    bar_x = right - int(3 * scale)
                else:
                    text_x = left + gutter
                    bbox = (
                        left,
                        y,
                        min(right, text_x + int(text_width)),
                        y + text_height,
                    )
                    bar_x = left
                draw.rounded_rectangle(
                    [
                        (bar_x, y + int(3 * scale)),
                        (bar_x + max(2, int(4 * scale)), y + max(8, text_height - int(3 * scale))),
                    ],
                    radius=max(1, int(2 * scale)),
                    fill=accent,
                )
                text_color_used = text_color
            else:
                text_x = left + int(30 * scale)
                if right_aligned:
                    text_right = right - int(30 * scale)
                    bbox = (
                        max(left, text_right - int(text_width) - 4),
                        y,
                        text_right,
                        y + text_height,
                    )
                else:
                    bbox = (
                        left,
                        y,
                        min(right, text_x + int(text_width) + 4),
                        y + text_height,
                    )
                if local < 1.0 and not self.premium_visuals:
                    draw.rounded_rectangle(
                        [
                            (left - int(6 * scale), y - int(4 * scale)),
                            (bbox[2] + int(6 * scale), bbox[3] + int(6 * scale)),
                        ],
                        radius=max(4, int(8 * scale)),
                        fill=tuple(
                            int(background[channel] * 0.90 + accent[channel] * 0.10)
                            for channel in range(3)
                        ),
                    )
                bullet_x = right - bullet_radius * 2 if right_aligned else left
                draw.ellipse(
                    [
                        (bullet_x, y + int(10 * scale)),
                        (
                            bullet_x + bullet_radius * 2,
                            y + int(10 * scale) + bullet_radius * 2,
                        ),
                    ],
                    fill=accent,
                )
                text_color_used = text_color

        remaining = budget
        text_y = y + (pad if is_equation else 0)
        if is_equation:
            text_y = y + pad
        for line in lines:
            if not arabic:
                if is_metric_value:
                    # Numeric values are revealed as a whole so the viewer
                    # never sees a misleading partial number such as "2.".
                    visible = line if local >= 0.18 else ""
                elif remaining <= 0:
                    break
                else:
                    visible = line[:remaining]
                    remaining -= len(visible)
            else:
                # Character slicing breaks Arabic joining. Reveal whole shaped
                # lines once the action has started.
                visible = line if local >= 0.15 else ""
            if visible:
                draw_x = text_x
                if right_aligned:
                    width = int(
                        draw.textlength(
                            visible, font=font, direction="rtl"
                        )
                    )
                    if self.premium_visuals and is_focus_statement:
                        draw_x = max(left, right - int(14 * scale) - width)
                    elif self.premium_visuals and is_focus_kicker:
                        draw_x = max(left, right - width)
                    elif self.premium_visuals and is_focus_support:
                        draw_x = max(left, right - width)
                    elif self.premium_visuals and is_focus_detail:
                        draw_x = max(left, right - width)
                    else:
                        draw_x = max(left, right - int(30 * scale) - width)
                draw.text(
                    (draw_x, text_y),
                    shape_arabic(visible),
                    font=font,
                    fill=text_color_used,
                    direction="rtl" if arabic else None,
                    language="ar" if arabic else None,
                )
            text_y += line_height

        if not is_equation and (local >= 1.0 and action.emphasis):
            draw.line(
                [
                    (text_x, y + text_height + int(2 * scale)),
                    (bbox[2], y + text_height + int(2 * scale)),
                ],
                fill=accent,
                width=max(1, int(2 * scale)),
            )

        if self.premium_visuals and self.capture_text_audit:
            self._text_audit.append(
                {
                    "action_id": action.action_id,
                    "semantic_role": role or None,
                    "text": action.text or "",
                    "region_id": action.region.region_id if action.region else None,
                    "font_size": getattr(font, "size", None),
                    "line_count": len(lines),
                    "line_height": line_height,
                    "bbox": [round(float(value), 2) for value in bbox],
                    "max_width": max_width,
                    "max_height": max_height,
                    "arabic": arabic,
                    "shaped": arabic,
                    "fits": True,
                }
            )
        next_y = (
            slot[1]
            if slot is not None
            else y + text_height + max(int(16 * scale), 2 * pad)
        )
        return bbox, next_y

    def _circle_point_transform(
        self,
        action,
        actions,
        *,
        render_width: int,
        render_height: int,
    ):
        """Map dependent geometry from a normalized circle box to its screen circle.

        A normalized square becomes a non-square pixel box on a 16:9 canvas. The
        renderer intentionally draws such circles as screen circles, so diameter
        and radius endpoints must use the same anisotropic mapping or they will
        extend outside the visible circle. Only actions whose points all lie in
        the circle's normalized bounding box are transformed.
        """
        if action.action_type == "draw_circle" or not action.points:
            return None
        action_region = (
            action.region.region_id if action.region is not None else None
        )
        for circle in actions:
            if circle.action_type != "draw_circle" or len(circle.points) != 2:
                continue
            circle_region = (
                circle.region.region_id if circle.region is not None else None
            )
            if action_region != circle_region:
                continue
            x0, y0 = circle.points[0].x, circle.points[0].y
            x1, y1 = circle.points[1].x, circle.points[1].y
            if abs(abs(x1 - x0) - abs(y1 - y0)) > 1e-6:
                continue
            left, right = sorted((x0, x1))
            top, bottom = sorted((y0, y1))
            if not all(
                left - 1e-6 <= point.x <= right + 1e-6
                and top - 1e-6 <= point.y <= bottom + 1e-6
                for point in action.points
            ):
                continue
            box_left = left * render_width
            box_right = right * render_width
            box_top = top * render_height
            box_bottom = bottom * render_height
            box_width = box_right - box_left
            box_height = box_bottom - box_top
            if box_width <= 0 or box_height <= 0:
                continue
            center_x = (box_left + box_right) / 2.0
            center_y = (box_top + box_bottom) / 2.0
            radius = min(box_width, box_height) / 2.0
            scale_x = radius / (box_width / 2.0)
            scale_y = radius / (box_height / 2.0)
            return lambda x, y: (
                center_x + (x - center_x) * scale_x,
                center_y + (y - center_y) * scale_y,
            )
        return None

    def _draw_geometry_action(
        self,
        draw: ImageDraw.ImageDraw,
        action,
        local: float,
        *,
        render_width: int,
        render_height: int,
        scale: float,
        accent: tuple[int, int, int],
        background: tuple[int, int, int],
        y_offset: float = 0.0,
        point_transform=None,
    ) -> tuple[float, float, float, float] | None:
        points = self._scaled_points(action, render_width, render_height)
        if point_transform is not None:
            points = [point_transform(x, y) for x, y in points]
        if y_offset:
            points = [
                (x, max(0.0, min(float(render_height), y + y_offset)))
                for x, y in points
            ]
        if not points:
            return None
        motion = getattr(action, "motion", "draw")
        easing = getattr(action, "easing", "linear")
        eased = self._ease(local, easing)
        color = parse_color(action.color, "#2563EB") if action.color else accent
        fill = (
            parse_color(getattr(action, "fill", None), "#F8FAFC")
            if getattr(action, "fill", None)
            else None
        )
        stroke = max(1, int((action.stroke_width or 3.0) * scale))
        reveal = eased

        # Professional entrance primitives are opaque-color fades and geometric
        # transforms on the same primitive geometry. They never create a second
        # rendering system.
        if motion == "slide_up" and local > 0:
            distance = max(6, int(22 * scale))
            points = [(x, y - (1.0 - eased) * distance) for x, y in points]
            reveal = 1.0
        elif motion == "grow_up" and action.action_type == "draw_rectangle" and local > 0:
            x0, y0 = points[0]
            x1, y1 = points[1]
            low, high = min(y0, y1), max(y0, y1)
            new_low = high - (high - low) * eased
            points = [
                (x0, new_low if y0 <= y1 else high),
                (x1, high if y0 <= y1 else new_low),
            ]
            reveal = 1.0
        elif motion == "grow_right" and action.action_type == "draw_rectangle" and local > 0:
            x0, y0 = points[0]
            x1, y1 = points[1]
            low, high = min(x0, x1), max(x0, x1)
            new_high = low + (high - low) * eased
            points = [
                (low if x0 <= x1 else new_high, y0),
                (new_high if x0 <= x1 else low, y1),
            ]
            reveal = 1.0
        elif motion == "none":
            reveal = 1.0
        elif motion == "fade":
            reveal = 1.0
            # Keep a legible minimum presence so a card never vanishes into the
            # page at the start of a beat.
            fade_alpha = 0.55 + 0.45 * eased
            color = self._blend_color(color, background, fade_alpha)
            if fill is not None:
                fill = self._blend_color(fill, background, fade_alpha)

        x_values = [point[0] for point in points]
        y_values = [point[1] for point in points]
        bbox = (
            min(x_values) - stroke,
            min(y_values) - stroke,
            max(x_values) + stroke,
            max(y_values) + stroke,
        )

        if action.action_type == "draw_line":
            start, end = points[0], points[1]
            drawn_end = (
                start[0] + (end[0] - start[0]) * reveal,
                start[1] + (end[1] - start[1]) * reveal,
            )
            draw.line([start, drawn_end], fill=color, width=stroke)
        elif action.action_type == "draw_arrow":
            start, end = points[0], points[1]
            drawn_end = (
                start[0] + (end[0] - start[0]) * reveal,
                start[1] + (end[1] - start[1]) * reveal,
            )
            draw.line([start, drawn_end], fill=color, width=stroke)
            if reveal > 0.55:
                angle = math.atan2(end[1] - start[1], end[0] - start[0])
                size = max(8, int(16 * scale))
                left = (
                    drawn_end[0] - size * math.cos(angle - math.pi / 6),
                    drawn_end[1] - size * math.sin(angle - math.pi / 6),
                )
                right = (
                    drawn_end[0] - size * math.cos(angle + math.pi / 6),
                    drawn_end[1] - size * math.sin(angle + math.pi / 6),
                )
                draw.polygon([drawn_end, left, right], fill=color)
        elif action.action_type == "draw_rectangle":
            x0, y0 = points[0]
            x1, y1 = points[1]
            box = (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))
            radius = max(
                3,
                min(
                    int(18 * scale),
                    int(min(box[2] - box[0], box[3] - box[1]) * 0.10),
                ),
            )
            if fill is not None:
                if self.premium_visuals:
                    draw.rounded_rectangle(box, radius=radius, fill=fill)
                else:
                    draw.rectangle(box, fill=fill)
            full = reveal >= 1.0
            if self.premium_visuals and full:
                draw.rounded_rectangle(
                    box, radius=radius, outline=color, width=stroke
                )
            elif full:
                draw.rectangle(box, outline=color, width=stroke)
            else:
                path = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
                drawn = self._partial_polyline(path, reveal)
                if len(drawn) >= 2:
                    draw.line(drawn, fill=color, width=stroke, joint="curve")
        elif action.action_type == "draw_circle":
            x0, y0 = points[0]
            x1, y1 = points[1]
            center_x = (x0 + x1) / 2.0
            center_y = (y0 + y1) / 2.0
            if abs(x1 - x0) < 1 or abs(y1 - y0) < 1:
                center_x, center_y = x0, y0
                radius = max(
                    math.dist((x0, y0), (x1, y1)),
                    max(2.0, 6.0 * scale),
                )
                box = (
                    center_x - radius,
                    center_y - radius,
                    center_x + radius,
                    center_y + radius,
                )
            else:
                box = (
                    min(x0, x1),
                    min(y0, y1),
                    max(x0, x1),
                    max(y0, y1),
                )
                normalized_square = abs(
                    abs(action.points[0].x - action.points[1].x)
                    - abs(action.points[0].y - action.points[1].y)
                ) <= 1e-6
                if normalized_square:
                    center_x = (box[0] + box[2]) / 2.0
                    center_y = (box[1] + box[3]) / 2.0
                    radius = min(box[2] - box[0], box[3] - box[1]) / 2.0
                    box = (
                        center_x - radius,
                        center_y - radius,
                        center_x + radius,
                        center_y + radius,
                    )
            if motion == "scale_in" and local > 0:
                factor = 0.86 + 0.14 * eased
                center_x = (box[0] + box[2]) / 2.0
                center_y = (box[1] + box[3]) / 2.0
                half_w = (box[2] - box[0]) * factor / 2.0
                half_h = (box[3] - box[1]) * factor / 2.0
                box = (
                    center_x - half_w,
                    center_y - half_h,
                    center_x + half_w,
                    center_y + half_h,
                )
                reveal = 1.0
            if reveal >= 1.0:
                if fill is not None:
                    draw.ellipse(box, fill=fill)
                draw.ellipse(box, outline=color, width=stroke)
            else:
                draw.arc(
                    box,
                    start=-90,
                    end=-90 + 360 * reveal,
                    fill=color,
                    width=stroke,
                )
            bbox = (
                box[0] - stroke,
                box[1] - stroke,
                box[2] + stroke,
                box[3] + stroke,
            )
        elif action.action_type in {"draw_path", "erase"}:
            drawn = self._partial_polyline(points, reveal)
            if len(drawn) >= 2:
                erase = action.action_type == "erase"
                draw.line(
                    drawn,
                    fill=background if erase else color,
                    width=max(stroke, int(6 * scale)) if erase else stroke,
                    joint="curve",
                )
        else:
            raise ValueError(
                f"Unsupported drawing action type: {action.action_type!r}"
            )
        return bbox

    def _draw_actions(
        self,
        draw: ImageDraw.ImageDraw,
        scene: SceneSpec,
        progress: float,
        *,
        render_width: int,
        render_height: int,
        scale: float,
        margin: int,
        start_y: int,
        body_width: int,
        text_color: tuple[int, int, int],
        accent: tuple[int, int, int],
        background: tuple[int, int, int],
        body_font,
        code_font,
        label_font,
        body_size: int,
        code_size: int,
        safe_bottom: int,
        min_x: int | None = None,
        max_x: int | None = None,
    ) -> tuple[int, dict[str, tuple[float, float, float, float]]]:
        bboxes: dict[str, tuple[float, float, float, float]] = {}
        label_obstacles: list[tuple[float, float, float, float]] = []
        actions = sorted(
            scene.visual.drawing_actions, key=lambda item: item.order
        )
        if scene.visual.story_events and self.story_action_culling:
            # Each story beat starts with a full-panel background fill. Older
            # geometry is therefore invisible, but drawing it every frame would
            # make long lessons needlessly expensive. Keep only the active
            # beat's actions plus the persistent left-hand key text.
            active_background = None
            for action in actions:
                if (
                    action.action_id.endswith("-bg")
                    and action.region is not None
                    and action.region.region_id == "story-visual-bg"
                    and action.start_fraction <= progress + 1e-9
                ):
                    active_background = action
            if active_background is not None:
                beat_cover = active_background.semantic_role == "beat_cover"
                retention_start = active_background.start_fraction
                if beat_cover:
                    event = next(
                        (
                            item
                            for item in scene.visual.story_events
                            if item.segment_id == active_background.segment_id
                            and item.start_fraction <= progress + 1e-9
                            and progress <= item.end_fraction + 1e-9
                        ),
                        None,
                    )
                    if event is not None:
                        retention_start = event.start_fraction
                actions = [
                    action
                    for action in actions
                    if action.order >= active_background.order
                    or (
                        not beat_cover
                        and action.action_type == "write_text"
                        and action.region is not None
                        and action.region.region_id == "story-text"
                    )
                    or (
                        beat_cover
                        and action.action_type == "write_text"
                        and action.region is not None
                        and action.region.x + action.region.width <= 0.5 + 1e-6
                        and action.start_fraction >= retention_start - 1e-6
                    )
                ]
        # Actions scheduled in a future beat must not compete for text slots in
        # the current beat, and actions whose explicit lifetime has ended must
        # not stack into the slot of the sentence currently being spoken.
        # ``end_fraction <= start_fraction`` is the long-standing marker for a
        # persistent overlay (rail, ticks, kicker, case card); keep those.
        actions = [
            action
            for action in actions
            if action.start_fraction <= progress + 1e-9
            and (
                not getattr(action, "expires", False)
                or action.end_fraction <= action.start_fraction + 1e-9
                or progress <= action.end_fraction + 1e-9
            )
        ]
        text_groups: dict[str, list] = {}
        for action in actions:
            if action.action_type in {"write_text", "write_equation"}:
                key = (
                    action.region.region_id
                    if action.region is not None
                    else "__default__"
                )
                text_groups.setdefault(key, []).append(action)
        slots: dict[str, tuple[int, int]] = {}
        for key, group in text_groups.items():
            if key == "__default__":
                top = start_y
                bottom = safe_bottom
                left = margin
                right = margin + body_width
            else:
                region = group[0].region
                # Explicit regions own their vertical placement.  Clamping the
                # top to ``start_y`` pushed title/kicker regions that sit above
                # the body into a 20 px slot and made premium text unrenderable.
                top = int(region.y * render_height) + max(4, int(8 * scale))
                bottom = min(
                    safe_bottom,
                    int((region.y + region.height) * render_height)
                    - max(4, int(8 * scale)),
                )
                left = int(region.x * render_width) + max(
                    4, int(10 * scale)
                )
                right = int((region.x + region.width) * render_width) - max(
                    4, int(10 * scale)
                )
            available_height = max(20, bottom - top)
            required_by_action: dict[str, int] = {}
            for action in group:
                is_equation = action.action_type == "write_equation"
                base = code_size if is_equation else body_size
                indent = int((14 if is_equation else 30) * scale)
                _, lines, line_height = self._fit_text(
                    draw,
                    action.text or "",
                    base_size=base,
                    weight="mono" if is_equation else "regular",
                    max_width=max(20, right - left - indent)
                    if key != "__default__"
                    else max(20, body_width - indent),
                    max_height=available_height,
                    scale=scale,
                    arabic=(
                        action.action_type != "write_equation"
                        and contains_arabic(action.text or "")
                    ),
                    mixed=(
                        action.action_type != "write_equation"
                        and contains_arabic(action.text or "")
                        and (
                            needs_dual_script(action.text or "")
                            or getattr(action, "semantic_role", None)
                            == "focus_support"
                        )
                    ),
                )
                padding = 2 * max(4, int(10 * scale)) if is_equation else 0
                required_by_action[action.action_id] = (
                    len(lines) * line_height + padding
                    + max(6, int(10 * scale))
                )
            total_required = sum(required_by_action.values())
            if total_required <= available_height:
                cursor = top
                for action in group:
                    height = required_by_action[action.action_id]
                    slots[action.action_id] = (cursor, cursor + height)
                    cursor += height
            else:
                # Keep a deterministic order while giving taller blocks a
                # proportional share of the region instead of equal slices that
                # force one action's text into the next action's slot.
                total_weight = max(1, total_required)
                cursor = top
                for index, action in enumerate(group):
                    if index == len(group) - 1:
                        slot_bottom = bottom
                    else:
                        share = max(
                            1,
                            int(
                                round(
                                    available_height
                                    * required_by_action[action.action_id]
                                    / total_weight
                                )
                            ),
                        )
                        slot_bottom = min(bottom, cursor + share)
                    slots[action.action_id] = (cursor, slot_bottom)
                    cursor = slot_bottom

        # Geometry in the same region must start below any preceding text (for
        # example an equation above a fraction bar model). Shift the whole
        # geometry group by one common offset so relationships are preserved.
        region_text_bottom: dict[str, int] = {}
        for key, group in text_groups.items():
            if key == "__default__":
                continue
            region = group[0].region
            if region is None:
                continue
            right = int((region.x + region.width) * render_width) - max(
                4, int(10 * scale)
            )
            left = int(region.x * render_width) + max(4, int(10 * scale))
            text_bottom = 0
            for action in group:
                slot = slots.get(action.action_id)
                if slot is None:
                    continue
                slot_top, slot_bottom = slot
                base = (
                    code_size
                    if action.action_type == "write_equation"
                    else body_size
                )
                _, lines, line_height = self._fit_text(
                    draw,
                    action.text or "",
                    base_size=base,
                    weight=(
                        "mono" if action.action_type == "write_equation" else "regular"
                    ),
                    max_width=max(20, right - left),
                    max_height=max(20, slot_bottom - slot_top),
                    scale=scale,
                    arabic=(
                        action.action_type != "write_equation"
                        and contains_arabic(action.text or "")
                    ),
                    mixed=(
                        action.action_type != "write_equation"
                        and contains_arabic(action.text or "")
                        and (
                            needs_dual_script(action.text or "")
                            or getattr(action, "semantic_role", None)
                            == "focus_support"
                        )
                    ),
                )
                padding = (
                    2 * max(4, int(10 * scale))
                    if action.action_type == "write_equation"
                    else 0
                )
                text_bottom = max(
                    text_bottom,
                    slot_top + line_height * len(lines) + padding,
                )
            region_text_bottom[key] = text_bottom

        geometry_offsets: dict[str, int] = {}
        for key, bottom in region_text_bottom.items():
            geometry = [
                action
                for action in actions
                if action.region is not None
                and action.region.region_id == key
                and action.action_type not in {"write_text", "write_equation"}
                and action.points
            ]
            if not geometry:
                continue
            min_y = min(
                point.y * render_height
                for action in geometry
                for point in action.points
            )
            max_y = max(
                point.y * render_height
                for action in geometry
                for point in action.points
            )
            gap = max(4, int(8 * scale))
            if min_y >= bottom + gap:
                continue
            offset = int(math.ceil(bottom + gap - min_y))
            if max_y + offset > safe_bottom:
                offset = max(0, int(safe_bottom - max_y))
            if offset:
                geometry_offsets[key] = offset

        flow_y = start_y
        for action in actions:
            local = self._window_progress(
                progress, action.start_fraction, action.end_fraction
            )
            if local <= 0:
                continue
            if action.action_type in {"write_text", "write_equation"}:
                bbox, flow_y = self._draw_action_text(
                    draw,
                    action,
                    local,
                    render_width=render_width,
                    render_height=render_height,
                    scale=scale,
                    margin=margin,
                    start_y=flow_y,
                    body_width=body_width,
                    text_color=text_color,
                    accent=accent,
                    background=background,
                    body_font=body_font,
                    code_font=code_font,
                    body_size=body_size,
                    code_size=code_size,
                    slot=slots.get(action.action_id),
                    safe_bottom=safe_bottom,
                )
            else:
                bbox = self._draw_geometry_action(
                    draw,
                    action,
                    local,
                    render_width=render_width,
                    render_height=render_height,
                    scale=scale,
                    accent=accent,
                    background=background,
                    y_offset=(
                        geometry_offsets.get(action.region.region_id, 0)
                        if action.region is not None
                        else 0
                    ),
                    point_transform=self._circle_point_transform(
                        action,
                        actions,
                        render_width=render_width,
                        render_height=render_height,
                    ),
                )
                if bbox is not None:
                    flow_y = max(flow_y, int(bbox[3]) + int(10 * scale))
            if bbox is not None:
                bboxes[action.action_id] = bbox
                label_obstacles.append(bbox)
                if (
                    action.label
                    and local
                    >= (0.06 if self.premium_visuals else 1.0)
                    and action.action_type
                    not in {"write_text", "write_equation"}
                ):
                    label_min_x = min_x
                    label_max_x = max_x
                    label_min_y = start_y
                    label_max_y = safe_bottom
                    if action.region is not None:
                        label_min_x = int(
                            action.region.x * render_width
                        ) + max(4, int(8 * scale))
                        label_max_x = int(
                            (action.region.x + action.region.width)
                            * render_width
                        ) - max(4, int(8 * scale))
                        label_min_y = max(
                            start_y,
                            int(action.region.y * render_height)
                            + max(4, int(8 * scale)),
                        )
                        label_max_y = min(
                            safe_bottom,
                            int(
                                (action.region.y + action.region.height)
                                * render_height
                            )
                            - max(4, int(8 * scale)),
                        )
                    label_rect = self._draw_label(
                        draw,
                        action.label,
                        bbox,
                        label_font,
                        render_width=render_width,
                        render_height=render_height,
                        scale=scale,
                        margin=margin,
                        accent=accent,
                        background=background,
                        text_color=text_color,
                        min_y=label_min_y,
                        max_y=label_max_y,
                        obstacles=[
                            item for item in label_obstacles if item != bbox
                        ],
                        preferred_position=action.label_position,
                        min_x=label_min_x,
                        max_x=label_max_x,
                    )
                    if label_rect is not None:
                        label_obstacles.append(label_rect)
                        if self.premium_visuals and self.capture_text_audit:
                            self._label_audit.append(
                                {
                                    "kind": "label",
                                    "action_id": action.action_id,
                                    "label": action.label,
                                    "bbox": [round(float(value), 2) for value in label_rect],
                                    "font_size": self._last_label_font_size,
                                    "fits": True,
                                    "region_id": (
                                        action.region.region_id
                                        if action.region is not None
                                        else None
                                    ),
                                }
                            )
                    else:
                        if self.premium_visuals and self.capture_text_audit:
                            self._label_audit.append(
                                {
                                    "kind": "label",
                                    "action_id": action.action_id,
                                    "label": action.label,
                                    "bbox": None,
                                    "fits": False,
                                    "region_id": (
                                        action.region.region_id
                                        if action.region is not None
                                        else None
                                    ),
                                    "reason": "label could not be placed in region",
                                }
                            )
                    if label_rect is None and action.label_required:
                        raise ProviderOutputError(
                            f"Required diagram label {action.label!r} could not "
                            f"be placed inside region "
                            f"'{action.region.region_id if action.region else '?'}'",
                            provider=self.capabilities.provider_id,
                            details={
                                "action_id": action.action_id,
                                "label": action.label,
                                "region_id": (
                                    action.region.region_id
                                    if action.region is not None
                                    else None
                                ),
                            },
                        )
        return flow_y, bboxes

    def _draw_label(
        self,
        draw: ImageDraw.ImageDraw,
        label: str,
        bbox: tuple[float, float, float, float],
        font,
        *,
        render_width: int,
        render_height: int,
        scale: float,
        margin: int,
        accent: tuple[int, int, int],
        background: tuple[int, int, int],
        text_color: tuple[int, int, int],
        min_y: int | None = None,
        max_y: int | None = None,
        min_x: int | None = None,
        max_x: int | None = None,
        obstacles: list[tuple[float, float, float, float]] | None = None,
        preferred_position: str | None = None,
    ) -> tuple[int, int, int, int] | None:
        self._last_label_font_size = None
        x_floor = margin if min_x is None else max(margin, min_x)
        x_ceiling = (
            render_width - margin if max_x is None else min(render_width - margin, max_x)
        )
        label_arabic = contains_arabic(label)
        font_loader = load_premium_font if self.premium_visuals else load_font
        font = font_loader(
            getattr(font, "size", 20),
            "regular",
            arabic=label_arabic,
            mixed=label_arabic and needs_dual_script(label),
        )
        available_width = max(40, x_ceiling - x_floor)
        inside = preferred_position == "inside"
        pad = max(2, int(3 * scale)) if inside else max(3, int(6 * scale))
        if inside:
            available_width = max(
                40, int(bbox[2] - bbox[0]) - 2 * pad
            )
            available_height = max(20, int(bbox[3] - bbox[1]) - 2 * pad)
            lines = [label]
            line_height = font.size + max(3, int(5 * scale))
            factors = (
                (1.0, 0.92, 0.84, 0.76, 0.68, 0.60)
                if self.premium_visuals
                else (1.0, 0.9, 0.8, 0.7, 0.6, 0.5)
            )
            min_size = max(11, int(13 * scale)) if self.premium_visuals else 9
            for factor in factors:
                fitted = font_loader(
                    max(min_size, int(getattr(font, "size", 20) * factor)),
                    "regular",
                    arabic=label_arabic,
                    mixed=label_arabic and needs_dual_script(label),
                )
                candidate_lines = wrap_text(
                    draw,
                    label,
                    fitted,
                    max(40, min(int(360 * scale), available_width)),
                    direction="rtl" if label_arabic else None,
                )
                candidate_height = (
                    fitted.size + max(3, int(5 * scale))
                ) * len(candidate_lines)
                lines = candidate_lines
                font = fitted
                line_height = fitted.size + max(3, int(5 * scale))
                if candidate_height <= available_height:
                    break
            if line_height * len(lines) > available_height:
                return None
            total_height = line_height * len(lines)
            self._last_label_font_size = getattr(font, "size", None)
            block_top = bbox[1] + (bbox[3] - bbox[1] - total_height) / 2
            for index, line in enumerate(lines):
                visible = shape_arabic(line) if label_arabic else line
                ink = draw.textbbox(
                    (0, 0),
                    visible,
                    font=font,
                    direction="rtl" if label_arabic else None,
                    language="ar" if label_arabic else None,
                )
                ink_height = ink[3] - ink[1]
                line_y = int(
                    block_top
                    + index * line_height
                    + (line_height - ink_height) / 2
                    - ink[1]
                )
                width = int(
                    draw.textlength(
                        visible,
                        font=font,
                        direction="rtl" if label_arabic else None,
                    )
                )
                draw_x = int(
                    bbox[0] + (bbox[2] - bbox[0] - width) / 2
                )
                draw.text(
                    (draw_x, line_y),
                    visible,
                    font=font,
                    fill=text_color,
                    direction="rtl" if label_arabic else None,
                    language="ar" if label_arabic else None,
                )
            return (int(bbox[0]), int(bbox[1]), int(bbox[2]), int(bbox[3]))
        else:
            available_height = 10_000
        lines = wrap_text(
            draw,
            label,
            font,
            max(40, min(int(360 * scale), available_width)),
            direction="rtl" if label_arabic else None,
        )
        line_height = font.size + max(3, int(5 * scale))
        text_width = max(
            [
                draw.textlength(
                    shape_arabic(line) if label_arabic else line,
                    font=font,
                    direction="rtl" if label_arabic else None,
                )
                for line in lines
            ]
            or [0]
        )
        label_width = int(text_width) + 2 * pad
        label_height = line_height * len(lines) + 2 * pad
        floor = margin if min_y is None else max(margin, min_y)
        ceiling = (
            render_height - margin
            if max_y is None
            else min(render_height - margin, max_y)
        )
        if label_width > available_width or (
            inside and label_height > available_height
        ):
            return None

        candidate_positions = {
            "above": (int(bbox[0]), int(bbox[1]) - label_height - pad),
            "below": (int(bbox[0]), int(bbox[3]) + pad),
            "right": (
                int(bbox[2]) + pad,
                int((bbox[1] + bbox[3] - label_height) / 2),
            ),
            "left": (
                int(bbox[0]) - label_width - pad,
                int((bbox[1] + bbox[3] - label_height) / 2),
            ),
            # Diagonal slots keep point labels clear of both axes when the
            # anchor sits on an axis or at the origin.
            "above_right": (
                int(bbox[2]) + pad,
                int(bbox[1]) - label_height - pad,
            ),
            "above_left": (
                int(bbox[0]) - label_width - pad,
                int(bbox[1]) - label_height - pad,
            ),
            "below_right": (
                int(bbox[2]) + pad,
                int(bbox[3]) + pad,
            ),
            "below_left": (
                int(bbox[0]) - label_width - pad,
                int(bbox[3]) + pad,
            ),
            "inside": (
                int(bbox[0] + (bbox[2] - bbox[0] - label_width) / 2),
                int(bbox[1] + (bbox[3] - bbox[1] - label_height) / 2),
            ),
        }
        preferred = candidate_positions.pop(
            preferred_position or "", candidate_positions["above"]
        )
        candidates = [preferred, *candidate_positions.values()]
        occupied = (
            []
            if inside
            else [
                item
                for item in (obstacles or ())
                if not (inside and tuple(item) == tuple(bbox))
            ]
        )
        for raw_x, raw_y in candidates:
            x = max(x_floor, min(raw_x, x_ceiling - label_width))
            y = max(raw_y, floor)
            rect = (x, y, x + label_width, y + label_height)
            if y + label_height > ceiling:
                continue
            if any(
                rect[0] < other[2]
                and rect[2] > other[0]
                and rect[1] < other[3]
                and rect[3] > other[1]
                for other in occupied
            ):
                continue
            if self.premium_visuals:
                label_fill = (255, 255, 255)
            else:
                label_fill = tuple(
                    int(background[channel] * 0.92 + accent[channel] * 0.08)
                    for channel in range(3)
                )
            self._last_label_font_size = getattr(font, "size", None)
            draw.rounded_rectangle(
                [(x, y), (x + label_width, y + label_height)],
                radius=max(2, int(6 * scale)),
                fill=label_fill,
                outline=accent,
                width=max(1, int(2 * scale)),
            )
            for index, line in enumerate(lines):
                visible = shape_arabic(line) if label_arabic else line
                draw_x = x + pad
                if label_arabic:
                    width = int(
                        draw.textlength(
                            visible, font=font, direction="rtl"
                        )
                    )
                    draw_x = max(x + pad, x + label_width - pad - width)
                draw.text(
                    (draw_x, y + pad + index * line_height),
                    visible,
                    font=font,
                    fill=text_color,
                    direction="rtl" if label_arabic else None,
                    language="ar" if label_arabic else None,
                )
            return rect
        return None

    def _draw_highlights(
        self,
        draw: ImageDraw.ImageDraw,
        cues,
        progress: float,
        *,
        bboxes: dict[str, tuple[float, float, float, float]],
        actions: dict,
        scale: float,
        accent: tuple[int, int, int],
        text_color: tuple[int, int, int],
        render_width: int,
        render_height: int,
        margin: int,
    ) -> None:
        for cue in cues:
            if progress < cue.start_fraction or progress > cue.end_fraction:
                continue
            bbox = bboxes.get(cue.target_action_id)
            if bbox is None:
                continue
            color = parse_color(cue.color, "#2563EB") if cue.color else accent
            width = max(2, int(3 * scale))
            pad = int(8 * scale)
            enter = min(1.0, max(0.0, (progress - cue.start_fraction) / 0.12))
            exit_value = (
                min(1.0, max(0.0, (cue.end_fraction - progress) / 0.12))
                if cue.end_fraction < 0.999
                else 1.0
            )
            alpha = min(enter, exit_value)
            if cue.style == "marker":
                action = actions.get(cue.target_action_id)
                if action is not None and action.action_type == "draw_circle":
                    draw.ellipse(
                        [
                            (bbox[0] - pad, bbox[1] - pad),
                            (bbox[2] + pad, bbox[3] + pad),
                        ],
                        fill=color + (int(55 * alpha),),
                    )
                elif (
                    action is not None
                    and len(action.points) >= 3
                    and action.points[0].x == action.points[-1].x
                    and action.points[0].y == action.points[-1].y
                ):
                    polygon = [
                        (point.x * render_width, point.y * render_height)
                        for point in action.points
                    ]
                    draw.polygon(polygon, fill=color + (int(70 * alpha),))
                else:
                    draw.rounded_rectangle(
                        [
                            (bbox[0] - pad, bbox[1] - pad),
                            (bbox[2] + pad, bbox[3] + pad),
                        ],
                        radius=max(3, int(6 * scale)),
                        fill=color + (int(55 * alpha),),
                    )
            elif cue.style == "underline":
                y = min(render_height - margin, bbox[3] + pad)
                draw.line(
                    [(bbox[0], y), (bbox[2], y)],
                    fill=color + (int(255 * alpha),),
                    width=width,
                )
            elif cue.style == "circle":
                draw.ellipse(
                    [
                        (bbox[0] - pad, bbox[1] - pad),
                        (bbox[2] + pad, bbox[3] + pad),
                    ],
                    outline=color + (int(255 * alpha),),
                    width=width,
                )
            elif cue.style == "box":
                draw.rounded_rectangle(
                    [
                        (bbox[0] - pad, bbox[1] - pad),
                        (bbox[2] + pad, bbox[3] + pad),
                    ],
                    radius=max(4, int(8 * scale)),
                    outline=color + (int(255 * alpha),),
                    width=width,
                )
            else:
                raise ValueError(f"Unsupported highlight style: {cue.style!r}")

    def _draw_supplementary_text(
        self,
        draw: ImageDraw.ImageDraw,
        scene: SceneSpec,
        progress: float,
        *,
        render_width: int,
        render_height: int,
        scale: float,
        margin: int,
        start_y: int,
        body_width: int,
        text_color: tuple[int, int, int],
        accent: tuple[int, int, int],
        background: tuple[int, int, int],
        body_font,
        code_font,
        body_size: int,
        code_size: int,
        safe_bottom: int,
        right_bound: int | None = None,
    ) -> int:
        right_limit = right_bound if right_bound is not None else render_width - margin
        action_texts = {
            action.text
            for action in scene.visual.drawing_actions
            if action.text
        }
        supplemental = [
            element
            for element in scene.visual.text_elements
            if element.text not in action_texts
            and not (
                scene.visual.show_scene_title
                and element.text.strip().casefold() == scene.title.strip().casefold()
            )
        ]
        if not supplemental:
            return start_y
        y = start_y
        for index, element in enumerate(supplemental):
            window = 1.0 / max(1, len(supplemental))
            local = max(
                0.0, min(1.0, (progress - index * window) / window)
            )
            if local <= 0:
                continue
            is_equation = element.kind in {"code", "equation"}
            base_size = code_size if is_equation else body_size
            element_arabic = (
                not is_equation
                and contains_arabic(element.text)
                and getattr(element, "direction", "auto") != "ltr"
            )
            element_mixed = element_arabic and needs_dual_script(element.text)
            indent = int((16 if is_equation else 30) * scale)
            font, lines, line_height = self._fit_text(
                draw,
                element.text,
                base_size=base_size,
                weight="mono" if is_equation else "regular",
                max_width=max(20, body_width - indent),
                max_height=max(20, safe_bottom - y),
                scale=scale,
                arabic=element_arabic,
                mixed=element_mixed,
            )
            block_height = line_height * len(lines) + (
                int(12 * scale) if is_equation else 0
            )
            if y + block_height > safe_bottom:
                break
            total = max(1, sum(len(line) for line in lines))
            budget = int(math.ceil(total * local))
            if is_equation:
                draw.rounded_rectangle(
                    [(margin, y), (right_limit, y + line_height * len(lines) + int(12 * scale))],
                    radius=max(4, int(8 * scale)),
                    fill=(15, 23, 42),
                    outline=accent,
                    width=max(1, int(2 * scale)),
                )
                fill = (226, 232, 240)
                text_y = y + int(6 * scale)
            else:
                bullet_x = margin
                if element_arabic:
                    bullet_x = right_limit - int(14 * scale)
                draw.ellipse(
                    [
                        (bullet_x, y + int(10 * scale)),
                        (bullet_x + int(10 * scale), y + int(20 * scale)),
                    ],
                    fill=accent,
                )
                fill = text_color
                text_y = y
            if element_arabic:
                # Character slicing breaks Arabic joining. Reveal each whole
                # shaped line once the element's window has started.
                if local >= 0.15:
                    for line in lines:
                        visible = shape_arabic(line)
                        width = int(
                            draw.textlength(visible, font=font, direction="rtl")
                        )
                        draw_x = max(
                            margin,
                            right_limit - int(30 * scale) - width,
                        )
                        draw.text(
                            (draw_x, text_y),
                            visible,
                            font=font,
                            fill=fill,
                            direction="rtl",
                            language="ar",
                        )
                        text_y += line_height
            else:
                for line in lines:
                    if budget <= 0:
                        break
                    visible = line[:budget]
                    budget -= len(visible)
                    draw.text(
                        (margin + int(30 * scale), text_y),
                        visible,
                        font=font,
                        fill=fill,
                    )
                    text_y += line_height
            y += line_height * len(lines) + int(16 * scale)
        return y

    def _draw_abstract_diagram(
        self,
        draw: ImageDraw.ImageDraw,
        scene: SceneSpec,
        bounds: tuple[int, int, int, int],
        accent: tuple[int, int, int],
    ) -> None:
        left, top, right, bottom = bounds
        steps = max(1, min(5, len(scene.visual.drawing_steps) or 3))
        width = (right - left) // steps
        for index in range(steps):
            x0 = left + index * width + 8
            x1 = left + (index + 1) * width - 8
            draw.rounded_rectangle(
                [(x0, top + 24), (x1, min(bottom, top + 160))],
                radius=10,
                outline=accent,
                width=2,
            )
            if index < steps - 1:
                draw.line(
                    [(x1 + 2, top + 90), (x1 + width - 16, top + 90)],
                    fill=accent,
                    width=2,
                )

    # -------------------------------------------------------------- encoding

    def _encode_frames(
        self,
        frames: Iterator[bytes],
        output_path: Path,
        *,
        deadline: float,
        request_timeout: float,
    ) -> None:
        command = [
            self.media_tools.ffmpeg_path,
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostdin",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{self.width}x{self.height}",
            "-r",
            str(self.fps),
            "-i",
            "pipe:0",
            "-an",
            "-c:v",
            "libx264",
            "-preset",
            self.preset,
            "-crf",
            str(self.crf),
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            "-y",
            str(output_path),
        ]
        stderr_lines: list[str] = []
        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except FileNotFoundError as exc:
            raise ProviderCapabilityError(
                "FFmpeg executable was not found for whiteboard rendering",
                provider=self.capabilities.provider_id,
                cause=exc,
            ) from exc

        def drain() -> None:
            if process.stderr is None:
                return
            for raw_line in process.stderr:
                line = raw_line.decode("utf-8", errors="replace").rstrip()
                stderr_lines.append(line)
                if len(stderr_lines) > 200:
                    del stderr_lines[:50]

        reader = threading.Thread(target=drain, daemon=True)
        reader.start()
        try:
            assert process.stdin is not None
            for frame in frames:
                if time.monotonic() > deadline:
                    raise ProviderTimeoutError(
                        f"Whiteboard rendering exceeded the {request_timeout:.1f}s timeout",
                        provider=self.capabilities.provider_id,
                    )
                process.stdin.write(frame)
            process.stdin.close()
            remaining = max(1.0, deadline - time.monotonic())
            return_code = process.wait(timeout=remaining)
        except (BrokenPipeError, OSError) as exc:
            raise ProviderOutputError(
                "FFmpeg frame pipe failed during whiteboard rendering",
                provider=self.capabilities.provider_id,
                retryable=True,
                details={"stderr_tail": stderr_lines[-8:]},
                cause=exc,
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise ProviderTimeoutError(
                f"Whiteboard encoding exceeded the {request_timeout:.1f}s timeout",
                provider=self.capabilities.provider_id,
            ) from exc
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
            reader.join(timeout=2)
        if return_code != 0:
            raise ProviderOutputError(
                "FFmpeg failed while encoding whiteboard frames",
                provider=self.capabilities.provider_id,
                retryable=True,
                details={"stderr_tail": stderr_lines[-8:]},
            )

    def _mux_audio(
        self,
        silent_video: Path,
        narration: Path,
        output_path: Path,
        duration: float,
        deadline: float,
        request_timeout: float,
    ) -> None:
        timeout = max(1.0, deadline - time.monotonic())
        command = [
            self.media_tools.ffmpeg_path,
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostdin",
            "-i",
            str(silent_video),
            "-i",
            str(narration),
            "-filter_complex",
            "[1:a]apad=pad_dur=0.25,aresample=48000[a]",
            "-map",
            "0:v:0",
            "-map",
            "[a]",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-t",
            f"{duration:.3f}",
            "-movflags",
            "+faststart",
            "-y",
            str(output_path),
        ]
        try:
            result = self.media_tools.run(
                command,
                timeout_seconds=timeout,
                check=False,
            )
        except MediaToolUnavailableError as exc:
            raise ProviderCapabilityError(
                "FFmpeg executable was not found while muxing narration audio",
                provider=self.capabilities.provider_id,
                cause=exc,
            ) from exc
        except MediaProbeError as exc:
            raise ProviderOutputError(
                "Audio muxing failed or timed out",
                provider=self.capabilities.provider_id,
                retryable=True,
                details={"request_timeout_seconds": request_timeout},
                cause=exc,
            ) from exc
        if result.returncode != 0:
            raise ProviderOutputError(
                "FFmpeg failed while muxing narration audio",
                provider=self.capabilities.provider_id,
                retryable=True,
                details={
                    "exit_code": result.returncode,
                    "stderr_tail": (result.stderr or "").strip().splitlines()[-8:],
                },
            )
        if not output_path.is_file() or output_path.stat().st_size <= 0:
            raise ProviderOutputError(
                "Whiteboard renderer did not produce an output video",
                provider=self.capabilities.provider_id,
                retryable=True,
            )
