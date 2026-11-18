"""Tests for conservative figure-to-lesson association."""

from __future__ import annotations

from ai_video_generator.ingestion.figure_extractor import PdfFigure
from ai_video_generator.ingestion.figure_mapping import associate_figures
from ai_video_generator.models.lesson_plan import LessonPlan
from ai_video_generator.models.source import PageRange, SourceExcerpt, SourceReference


def _figure(page: int, index: int = 1) -> PdfFigure:
    return PdfFigure(
        figure_id=f"fig-p{page}-{index}",
        page_number=page,
        figure_index=index,
        name=f"fig-p{page}-{index}.png",
        mime_type="image/png",
        data=b"image",
        sha256="a" * 64,
    )


def _excerpt(page: int, section: str) -> SourceExcerpt:
    return SourceExcerpt(
        source_id=f"src-p{page}",
        reference=SourceReference(
            document_id="doc",
            page_number=page,
            section_title=section,
        ),
        text="body text",
    )


def _plan(excerpt: SourceExcerpt) -> LessonPlan:
    from ai_video_generator.models.lesson_plan import PersonalizationBrief, SceneBrief

    return LessonPlan(
        lesson_id="lesson-doc",
        title="Figure mapping",
        selected_pages=(PageRange(1, 4),),
        preferences=PersonalizationBrief(
            audience_level="beginner", language="en", teaching_style="clear"
        ),
        scenes=(
            SceneBrief(
                scene_id="scene-001",
                sequence=1,
                title="Figure page",
                objective="Explain the figure.",
                topics=("figure",),
                target_duration_seconds=10,
                source_excerpts=(excerpt,),
            ),
        ),
    )


def test_caption_and_page_grounding_is_confirmed():
    excerpt = _excerpt(1, "Fractions")
    associations = associate_figures(
        [_figure(1)],
        page_texts={1: "Fractions\nFigure 1: Two equal parts."},
        excerpts=[excerpt],
        lesson_plan=_plan(excerpt),
    )
    association = associations[0]
    assert association.status == "confirmed"
    assert association.caption == "Figure 1: Two equal parts."
    assert association.section_title == "Fractions"
    assert association.excerpt_source_id == "src-p1"
    assert association.scene_ids == ("scene-001",)
    assert association.recommended_use == "display_source_figure"


def test_section_proximity_is_only_probable():
    excerpt = _excerpt(2, "Adding Fractions")
    associations = associate_figures(
        [_figure(2)],
        page_texts={2: "Adding Fractions\nSome prose without a caption."},
        excerpts=[excerpt],
        lesson_plan=_plan(excerpt),
    )
    assert associations[0].status == "probable"
    assert associations[0].recommended_use == "explain_with_generated_diagram"


def test_page_without_text_or_section_is_unmapped():
    associations = associate_figures(
        [_figure(3)],
        page_texts={3: ""},
        excerpts=[],
    )
    assert associations[0].status == "unmapped"
    assert associations[0].recommended_use == "ignore"
    assert associations[0].scene_ids == ()


def test_explicit_reference_without_caption_is_probable():
    excerpt = _excerpt(4, "Geometry")
    associations = associate_figures(
        [_figure(4)],
        page_texts={4: "Geometry\nSee Figure 1 for the construction."},
        excerpts=[excerpt],
    )
    assert associations[0].status == "probable"
    assert any("explicit text reference" in item for item in associations[0].evidence)
