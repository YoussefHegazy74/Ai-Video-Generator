"""Integrated source-figure rendering through validation and assembly."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from ai_video_generator.core.settings import load_settings
from ai_video_generator.integrations.deterministic_whiteboard_provider import (
    DeterministicWhiteboardProvider,
)
from ai_video_generator.services.pipeline_factory import build_runtime_pipeline
from ai_video_generator.video.educational_quality import (
    evaluate_educational_quality,
)
from ai_video_generator.video.generation_contract import (
    DrawingActionSpec,
    FigureBox,
    SceneSet,
    SceneSpec,
    SourceFigureSpec,
    TextElement,
    VisualSpec,
)
from tests.helpers import FakeNarrator, require_ffmpeg

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_integrated_figure_scene_validates_and_assembles(tmp_path, media_tools, validation_policy):
    require_ffmpeg(media_tools)
    settings = load_settings(config_dir=REPO_ROOT / "config", project_root=REPO_ROOT)
    settings = settings.model_copy(
        update={
            "storage": settings.storage.model_copy(
                update={
                    "root": tmp_path / "artifacts",
                    "temp_root": tmp_path / "work",
                    "registry_path": tmp_path / "artifacts" / "registry.json",
                }
            ),
            "generation": settings.generation.model_copy(
                update={"max_attempts": 1, "max_validation_attempts": 1}
            ),
            "validation": validation_policy,
            "assembly": settings.assembly.model_copy(
                update={
                    "include_intro": False,
                    "include_outro": False,
                    "width": 320,
                    "height": 180,
                    "fps": 10,
                    "show_progress": False,
                }
            ),
        }
    )
    job_dir = settings.storage_root / "jobs" / "figured-job"
    figures_dir = job_dir / "figures"
    figures_dir.mkdir(parents=True)
    image = Image.new("RGB", (280, 360), (214, 92, 48))
    draw = ImageDraw.Draw(image)
    draw.ellipse((50, 80, 230, 260), fill=(247, 241, 227))
    image_path = figures_dir / "fig-p1-1.png"
    image.save(image_path)
    digest = hashlib.sha256(image_path.read_bytes()).hexdigest()
    source_pdf_sha = "a" * 64

    scene = SceneSpec(
        scene_id="figure-scene",
        scene_index=0,
        title="Parts of a Whole",
        learning_objective="Explain the source diagram.",
        narration="The source figure shows a circle split into equal parts.",
        visual=VisualSpec(
            instructions=["Show the source figure and explain it."],
            text_elements=[TextElement(text="Equal parts make a whole", kind="body")],
            drawing_actions=[
                DrawingActionSpec(
                    action_id="act-1",
                    action_type="write_text",
                    order=1,
                    text="Equal parts",
                )
            ],
            source_figures=[
                SourceFigureSpec(
                    figure_id="fig-p1-1",
                    page_number=1,
                    source_pdf_sha256=source_pdf_sha,
                    figure_sha256=digest,
                    artifact_key="figures/fig-p1-1.png",
                    mime_type="image/png",
                    width=280,
                    height=360,
                    caption="A fraction circle split into equal parts.",
                    extraction_method="pdf_embedded_image",
                    association_confidence="confirmed",
                    association_source="Fractions",
                    source_excerpt="A fraction is part of a whole.",
                    usage="source_with_explanation",
                    layout="side_by_side",
                    highlight_box=FigureBox(x=0.2, y=0.2, width=0.3, height=0.3),
                    reviewed=True,
                    decision_reason="Confirmed source figure.",
                )
            ],
        ),
        target_duration_seconds=1.0,
    )
    scene_set = SceneSet(
        project_id="figured-lesson",
        course_title="Fractions",
        expected_style="clean_whiteboard",
        scenes=[scene],
    )
    provider = DeterministicWhiteboardProvider(
        media_tools,
        FakeNarrator(duration_seconds=1.2),
        width=320,
        height=180,
        fps=10,
    )
    components = build_runtime_pipeline(
        settings,
        provider=provider,
        sleep=lambda _: None,
        scene_cache_enabled=False,
        source_root=job_dir,
    )
    job = components.orchestrator.run(scene_set, job_id="figured-job")

    assert job.status.value == "completed", job.failures
    persisted = components.storage.read_json("jobs/figured-job/scene_set.json")
    persisted_scene = persisted["scenes"][0]
    check_ids = {check["check_id"] for check in persisted_scene["validation"]["checks"]}
    assert {
        "figure.contract",
        "figure.asset",
        "figure.layout_bounds",
        "figure.caption_layout",
        "figure.aspect_ratio",
        "figure.highlight",
    } <= check_ids
    assert persisted_scene["validation"]["blocking_failure_count"] == 0
    assert persisted_scene["visual"]["source_figures"][0]["figure_sha256"] == digest
    assert persisted_scene["visual"]["source_figures"][0]["source_pdf_sha256"] == (
        source_pdf_sha
    )

    final_path = components.storage.absolute_path(job.final_video_key)
    info = media_tools.probe(final_path)
    assert info.video is not None and info.audio is not None
    frame_path = tmp_path / "final-frame.png"
    media_tools.extract_frame(final_path, 0.7, frame_path)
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
            if pixel[0] > 150 and 40 < pixel[1] < 145 and pixel[2] < 105
        )
    assert orange > 100

    # Figure dimensions remain separate quality checks and survive into the
    # persisted review/quality artifacts, not just the scene JSON.
    (figures_dir / "figure_associations.json").write_text(
        json.dumps(
            {
                "schema_version": "1.1",
                "lesson_id": "figured-lesson",
                "source_pdf_sha256": source_pdf_sha,
                "associations": [
                    {
                        "figure_id": "fig-p1-1",
                        "page_number": 1,
                        "status": "confirmed",
                        "figure_sha256": digest,
                        "caption": "A fraction circle split into equal parts.",
                        "section_title": "Fractions",
                        "scene_ids": ["figure-scene"],
                        "evidence": ["caption"],
                        "recommended_use": "display_source_figure",
                    }
                ],
            }
        )
    )
    (figures_dir / "figure_decisions.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "lesson_id": "figured-lesson",
                "source_pdf_sha256": source_pdf_sha,
                "decisions": [
                    {
                        "figure_id": "fig-p1-1",
                        "usage": "source_with_explanation",
                        "layout": "side_by_side",
                        "reviewed": True,
                        "reason": "Confirmed source figure.",
                    }
                ],
            }
        )
    )
    checks, coverage = evaluate_educational_quality(
        workflow_dir=job_dir, job_dir=job_dir
    )
    names = {check.name for check in checks}
    assert {
        "figure.provenance",
        "figure.association",
        "figure.usage_justification",
        "figure.rendering_integrity",
        "figure.narration_relevance",
        "figure.caption_layout",
    } <= names
    assert coverage["figures_rendered"] == 1
    assert coverage["figure_rendering_integrity"] == "pass"
    assert coverage["figure_caption_layout"] == "pass"
