"""Source-figure contract, policy, layout, and real MP4 rendering tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from PIL import Image
from pydantic import ValidationError

from ai_video_generator.core.exceptions import ProviderOutputError
from ai_video_generator.integrations.audiovisual_generation_provider import (
    GenerationRequest,
)
from ai_video_generator.integrations.deterministic_whiteboard_provider import (
    DeterministicWhiteboardProvider,
)
from ai_video_generator.ingestion.figure_extractor import PdfFigure
from ai_video_generator.ingestion.figure_mapping import FigureAssociation
from ai_video_generator.ingestion.figure_usage import (
    FigureDecisionError,
    FigureUsageDecision,
    build_figure_decisions,
)
from ai_video_generator.video.figure_integration import attach_source_figures
from ai_video_generator.video.generation_contract import (
    DrawingActionSpec,
    DrawingPoint,
    FigureBox,
    SceneSet,
    SceneSpec,
    SourceFigureSpec,
    TextElement,
    VisualSpec,
)
from ai_video_generator.whiteboard.layout_contract import RENDER_SAFE_BOTTOM
from tests.helpers import FakeNarrator

SOURCE_PDF_SHA = "a" * 64


def _figure_file(root: Path, *, size=(320, 520)) -> tuple[Path, str]:
    figures = root / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    path = figures / "fig-p1-1.png"
    image = Image.new("RGB", size, (214, 92, 48))
    from PIL import ImageDraw

    draw = ImageDraw.Draw(image)
    draw.ellipse(
        (size[0] // 4, size[1] // 4, 3 * size[0] // 4, 3 * size[1] // 4),
        fill=(247, 241, 227),
    )
    image.save(path)
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def _source_figure(root: Path, *, layout: str = "side_by_side") -> SourceFigureSpec:
    path, digest = _figure_file(root)
    return SourceFigureSpec(
        figure_id="fig-p1-1",
        page_number=1,
        source_pdf_sha256=SOURCE_PDF_SHA,
        figure_sha256=digest,
        artifact_key=f"figures/{path.name}",
        mime_type="image/png",
        width=320,
        height=520,
        caption="A fraction circle split into equal parts.",
        extraction_method="pdf_embedded_image",
        association_confidence="confirmed",
        association_source="What Is a Fraction?",
        source_excerpt="A fraction is part of a whole with equal parts.",
        usage="source_with_explanation",
        layout=layout,
        highlight_box=(
            FigureBox(x=0.2, y=0.2, width=0.3, height=0.3)
            if layout == "highlight"
            else None
        ),
        reviewed=True,
        decision_reason="Confirmed figure and matching lesson section.",
    )


def _scene(root: Path, *, layout: str = "side_by_side") -> SceneSpec:
    return SceneSpec(
        scene_id="figure-scene",
        scene_index=0,
        title="Parts of a Whole",
        learning_objective="Explain the source diagram.",
        narration="The source figure shows a circle split into equal parts.",
        visual=VisualSpec(
            background_color="#F8FAFC",
            accent_color="#2563EB",
            instructions=["Show the source figure and explain it."],
            text_elements=[TextElement(text="Equal parts make a whole", kind="body")],
            drawing_actions=[
                DrawingActionSpec(
                    action_id="act-1",
                    action_type="write_text",
                    order=1,
                    text="Equal parts",
                    start_fraction=0.0,
                    end_fraction=1.0,
                )
            ],
            source_figures=[_source_figure(root, layout=layout)],
            show_scene_title=True,
        ),
        target_duration_seconds=2.0,
    )


def _provider() -> DeterministicWhiteboardProvider:
    return DeterministicWhiteboardProvider(None, None, width=640, height=360, fps=12)


def test_side_by_side_layout_preserves_aspect_ratio_and_caption(tmp_path):
    provider = _provider()
    provider.source_root = tmp_path
    scene = _scene(tmp_path, layout="side_by_side")

    frame = provider._render_frame(scene, 1.0)
    record = provider._figure_layouts[scene.scene_id][0]

    image_rect = record["image_rect"]
    caption_rect = record["caption_rect"]
    assert all(0 <= value <= 1 for value in image_rect)
    assert image_rect[2] <= 1 and image_rect[3] <= RENDER_SAFE_BOTTOM + 1e-6
    assert caption_rect[1] >= image_rect[3] - 1e-6
    assert caption_rect[3] <= RENDER_SAFE_BOTTOM + 1e-6
    source_ratio = record["source_width"] / record["source_height"]
    rendered_ratio = record["rendered_width"] / record["rendered_height"]
    assert abs(source_ratio - rendered_ratio) < 0.01
    # The solid source color is visible inside the fitted image; the
    # explanation pane remains drawn on the left.
    left = int(image_rect[0] * 640)
    top = int(image_rect[1] * 360)
    assert frame.getpixel((min(630, left + 8), min(340, top + 8)))[0] > 150
    assert "Equal parts make a whole" in provider._rendered_texts(scene)
    assert scene.expected_visible_texts == provider._rendered_texts(scene)


def test_full_width_and_highlight_are_safe_and_explicit(tmp_path):
    provider = _provider()
    provider.source_root = tmp_path
    scene = _scene(tmp_path, layout="highlight")
    frame = provider._render_frame(scene, 1.0)
    record = provider._figure_layouts[scene.scene_id][0]
    assert record["layout"] == "highlight"
    highlight = record["highlight_rect"]
    assert highlight is not None
    assert highlight[0] >= record["image_rect"][0]
    assert highlight[1] >= record["image_rect"][1]
    assert highlight[2] <= record["image_rect"][2]
    assert highlight[3] <= record["image_rect"][3]
    assert frame.size == (640, 360)

    full = _scene(tmp_path, layout="source_with_caption")
    # A source-only layout intentionally suppresses generated body text to avoid
    # collisions; the caption remains visible and checked.
    full.visual.text_elements = []
    full.visual.drawing_actions = []
    provider._render_frame(full, 1.0)
    assert provider._figure_layouts[full.scene_id][0]["caption_rect"] is not None


def test_invalid_figure_hash_and_missing_asset_fail_closed(tmp_path):
    provider = _provider()
    provider.source_root = tmp_path
    scene = _scene(tmp_path)
    scene.visual.source_figures[0].figure_sha256 = "b" * 64
    with pytest.raises(ProviderOutputError, match="hash"):
        provider._source_figure_image(scene.visual.source_figures[0])

    scene = _scene(tmp_path)
    (tmp_path / "figures" / "fig-p1-1.png").unlink()
    with pytest.raises(ProviderOutputError, match="missing"):
        provider._source_figure_image(scene.visual.source_figures[0])


def test_source_figure_contract_rejects_uncertain_and_unfabricated_highlights(
    tmp_path,
):
    path, digest = _figure_file(tmp_path)
    with pytest.raises(ValidationError, match="explicit review"):
        SourceFigureSpec(
            figure_id="fig-p1-1",
            page_number=1,
            source_pdf_sha256=SOURCE_PDF_SHA,
            figure_sha256=digest,
            artifact_key=f"figures/{path.name}",
            mime_type="image/png",
            association_confidence="probable",
            usage="source_only",
            layout="source_with_caption",
            reviewed=False,
        )
    with pytest.raises(ValidationError, match="highlight layout"):
        SourceFigureSpec(
            figure_id="fig-p1-1",
            page_number=1,
            source_pdf_sha256=SOURCE_PDF_SHA,
            figure_sha256=digest,
            artifact_key=f"figures/{path.name}",
            mime_type="image/png",
            association_confidence="confirmed",
            usage="source_only",
            layout="highlight",
            reviewed=True,
        )


def test_figure_decisions_are_conservative_and_reviewable():
    confirmed = FigureAssociation(
        figure_id="fig-1",
        page_number=1,
        status="confirmed",
        caption="Figure 1",
        section_title="Intro",
        excerpt_source_id="src-1",
        scene_ids=("scene-001",),
        evidence=("caption",),
        recommended_use="display_source_figure",
    )
    probable = FigureAssociation(
        figure_id="fig-2",
        page_number=1,
        status="probable",
        caption=None,
        section_title="Intro",
        excerpt_source_id="src-1",
        scene_ids=("scene-001",),
        evidence=("proximity",),
        recommended_use="explain_with_generated_diagram",
    )
    unmapped = FigureAssociation(
        figure_id="fig-3",
        page_number=2,
        status="unmapped",
        caption=None,
        section_title=None,
        excerpt_source_id=None,
        scene_ids=(),
        evidence=(),
        recommended_use="ignore",
    )
    defaults = {
        item.figure_id: item
        for item in build_figure_decisions([confirmed, probable, unmapped])
    }
    assert defaults["fig-1"].usage == "display_source_figure"
    assert defaults["fig-2"].usage == "preserve_for_review"
    assert defaults["fig-3"].usage == "ignore"

    with pytest.raises(FigureDecisionError, match="explicit review"):
        build_figure_decisions(
            [probable],
            overrides=[
                FigureUsageDecision(
                    figure_id="fig-2",
                    usage="display_source_figure",
                    reviewed=False,
                    reason="Try it",
                )
            ],
        )
    approved = build_figure_decisions(
        [probable],
        overrides=[
            FigureUsageDecision(
                figure_id="fig-2",
                usage="display_source_figure",
                reviewed=True,
                reason="User confirmed the figure belongs here.",
            )
        ],
    )[0]
    assert approved.usage == "display_source_figure"


def test_attachment_keeps_provenance_and_requires_grounded_scene(tmp_path):
    path, digest = _figure_file(tmp_path)
    data = path.read_bytes()
    pdf_figure = PdfFigure(
        figure_id="fig-p1-1",
        page_number=1,
        figure_index=1,
        name=path.name,
        mime_type="image/png",
        data=data,
        sha256=digest,
        width=320,
        height=520,
    )
    scene = SceneSpec(
        scene_id="scene-001",
        scene_index=0,
        title="Figure scene",
        learning_objective="Use the source figure.",
        narration="The figure shows equal parts.",
        visual=VisualSpec(instructions=["Show the source figure."]),
        target_duration_seconds=10.0,
    )
    scene_set = SceneSet(scenes=[scene])
    association = FigureAssociation(
        figure_id="fig-p1-1",
        page_number=1,
        status="confirmed",
        caption="A circle in equal parts",
        section_title="Fractions",
        excerpt_source_id="src-p1",
        scene_ids=("scene-001",),
        evidence=("caption",),
        recommended_use="display_source_figure",
        source_excerpt="A fraction is part of a whole.",
        figure_sha256=digest,
    )
    decision = FigureUsageDecision(
        figure_id="fig-p1-1",
        usage="display_source_figure",
        layout="auto",
        reviewed=False,
        reason="confirmed",
    )
    attach_source_figures(
        scene_set,
        figures=[pdf_figure],
        associations=[association],
        decisions=[decision],
        figures_root=tmp_path / "figures",
        source_pdf_sha256=SOURCE_PDF_SHA,
    )
    attached = scene_set.scenes[0].visual.source_figures[0]
    assert attached.figure_id == "fig-p1-1"
    assert attached.page_number == 1
    assert attached.source_pdf_sha256 == SOURCE_PDF_SHA
    assert attached.figure_sha256 == digest
    assert attached.caption == "A circle in equal parts"
    assert attached.association_source == "Fractions"
    assert attached.generated_whiteboard_diagram is False
    assert attached.ai_interpretation is False


def test_real_mp4_contains_the_rendered_source_figure(tmp_path, media_tools):
    provider = DeterministicWhiteboardProvider(
        media_tools,
        FakeNarrator(duration_seconds=1.2),
        width=320,
        height=180,
        fps=10,
    )
    scene = _scene(tmp_path)
    # Use a compact scene suitable for the 320x180 test renderer.
    scene.visual.source_figures = [_source_figure(tmp_path)]
    request = GenerationRequest(
        job_id="figure-job",
        scene=scene,
        requested_duration_seconds=2.0,
        selected_duration_seconds=2.0,
        scene_count=1,
        output_dir=tmp_path / "out",
        source_root=tmp_path,
        timeout_seconds=120.0,
        idempotency_key="figure-job-scene-1",
    )
    clip = provider.generate(request)
    assert clip.video_path.is_file()
    info = media_tools.probe(clip.video_path)
    assert info.duration_seconds > 1.0
    manifest = json.loads(clip.manifest_path.read_text(encoding="utf-8"))
    assert manifest["source_figure_renders"][0]["figure_id"] == "fig-p1-1"
    assert manifest["source_figure_renders"][0]["figure_sha256"] == (
        scene.visual.source_figures[0].figure_sha256
    )
    assert "A fraction circle split into equal parts." in manifest["rendered_texts"]

    frame_path = tmp_path / "frame.png"
    media_tools.extract_frame(clip.video_path, 0.8, frame_path)
    with Image.open(frame_path) as frame:
        rgb = frame.convert("RGB")
        pixels = (
            rgb.get_flattened_data()
            if hasattr(rgb, "get_flattened_data")
            else rgb.getdata()
        )
        orange = sum(
            1
            for pixel in pixels
            if pixel[0] > 150 and 40 < pixel[1] < 140 and pixel[2] < 100
        )
    assert orange > 1000
