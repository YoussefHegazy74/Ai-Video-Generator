"""Attach reviewed source figures to runtime scenes without creating a new pipeline.

The deterministic renderer consumes the normal ``SceneSpec.visual`` contract, so
source figures are represented there with full provenance. Only explicit
render decisions are attached; probable/unmapped figures stay in the review
artifact. A scene can render at most one source figure, which keeps caption,
safe-area, and collision behavior testable.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Iterable, Mapping

from ..ingestion.figure_extractor import PdfFigure
from ..ingestion.figure_mapping import FigureAssociation
from ..ingestion.figure_usage import FigureUsageDecision
from .generation_contract import FigureBox, SceneSet, SourceFigureSpec

_ALLOWED_LAYOUTS = frozenset(
    {"full_width", "source_with_caption", "side_by_side", "highlight"}
)


class FigureAttachmentError(ValueError):
    """A render decision cannot be represented safely in the scene contract."""


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _scene_has_explanation(scene) -> bool:
    visual = scene.visual
    return bool(visual.drawing_actions or visual.text_elements)


def _effective_layout(
    decision: FigureUsageDecision,
    scene,
) -> str:
    if decision.layout != "auto":
        layout = decision.layout
    elif decision.usage == "source_with_explanation":
        layout = "side_by_side"
    elif _scene_has_explanation(scene):
        layout = "side_by_side"
    else:
        layout = "source_with_caption"
    if layout not in _ALLOWED_LAYOUTS:
        raise FigureAttachmentError(
            f"unsupported source-figure layout {layout!r}"
        )
    if layout == "highlight" and decision.highlight_box is None:
        raise FigureAttachmentError(
            "highlight layout requires a reliable highlight_box; refusing to "
            "fabricate a region"
        )
    return layout


def attach_source_figures(
    scene_set: SceneSet,
    *,
    figures: Iterable[PdfFigure],
    associations: Iterable[FigureAssociation],
    decisions: Iterable[FigureUsageDecision],
    figures_root: Path | str,
    source_pdf_sha256: str,
) -> SceneSet:
    """Attach only approved, grounded figures to their associated scenes.

    The source image bytes on disk are hashed against the extraction metadata
    before a reference is attached. The renderer repeats this verification when
    it loads the image.
    """
    root = Path(figures_root).expanduser().resolve()
    figure_by_id = {figure.figure_id: figure for figure in figures}
    association_by_id = {
        association.figure_id: association for association in associations
    }
    scene_by_id = {scene.scene_id: scene for scene in scene_set.scenes}
    attached: set[str] = set()

    if not source_pdf_sha256 or len(source_pdf_sha256) != 64:
        raise FigureAttachmentError("source_pdf_sha256 must be a SHA-256 digest")

    for decision in decisions:
        if not decision.renders_source:
            continue
        association = association_by_id.get(decision.figure_id)
        figure = figure_by_id.get(decision.figure_id)
        if association is None or figure is None:
            raise FigureAttachmentError(
                f"render decision references unknown figure {decision.figure_id!r}"
            )
        if association.status == "unmapped" and not decision.reviewed:
            raise FigureAttachmentError(
                f"unmapped figure {decision.figure_id!r} cannot be rendered"
            )

        scene_id = decision.scene_id
        if scene_id is None:
            scene_id = next(
                (item for item in association.scene_ids if item in scene_by_id),
                None,
            )
        if scene_id is None or scene_id not in scene_by_id:
            # No grounded scene: preserve the figure for review instead of
            # injecting it into an unrelated scene.
            continue
        scene = scene_by_id[scene_id]
        if scene.visual.source_figures:
            # Layout is intentionally single-figure; another approved figure in
            # the same scene remains available in the review artifact.
            continue
        if scene.scene_id in attached:
            continue

        artifact_key = f"figures/{figure.name}"
        path = (root / figure.name).resolve()
        try:
            path.relative_to(root)
        except ValueError as exc:
            raise FigureAttachmentError(
                f"figure path escapes the figures root: {figure.name!r}"
            ) from exc
        if not path.is_file():
            raise FigureAttachmentError(
                f"figure asset is missing for {figure.figure_id!r}"
            )
        if _sha256(path.read_bytes()) != figure.sha256:
            raise FigureAttachmentError(
                f"figure asset hash does not match extraction metadata for "
                f"{figure.figure_id!r}"
            )

        layout = _effective_layout(decision, scene)
        scene.visual.source_figures.append(
            SourceFigureSpec(
                figure_id=figure.figure_id,
                page_number=figure.page_number,
                source_pdf_sha256=source_pdf_sha256,
                figure_sha256=figure.sha256,
                artifact_key=artifact_key,
                mime_type=figure.mime_type,
                width=figure.width,
                height=figure.height,
                caption=association.caption,
                bounding_box=(
                    FigureBox(
                        x=figure.bounding_box[0],
                        y=figure.bounding_box[1],
                        width=figure.bounding_box[2],
                        height=figure.bounding_box[3],
                    )
                    if figure.bounding_box
                    else None
                ),
                extraction_method="pdf_embedded_image",
                source_origin=association.source_origin,
                visual_origin="extracted_image",
                ai_interpretation=False,
                association_confidence=association.status,
                association_source=(
                    association.section_title
                    or association.excerpt_source_id
                ),
                source_excerpt=association.source_excerpt,
                usage=(
                    "source_with_explanation"
                    if decision.usage == "source_with_explanation"
                    else "source_only"
                ),
                layout=layout,
                highlight_box=(
                    FigureBox(
                        x=decision.highlight_box[0],
                        y=decision.highlight_box[1],
                        width=decision.highlight_box[2],
                        height=decision.highlight_box[3],
                    )
                    if decision.highlight_box
                    else None
                ),
                reviewed=decision.reviewed,
                decision_reason=decision.reason,
            )
        )
        attached.add(scene.scene_id)
    return scene_set


def rendered_source_figures(scene_set: SceneSet) -> list[dict[str, object]]:
    """Return a compact provenance record for rendered figures."""
    records: list[dict[str, object]] = []
    for scene in scene_set.ordered_scenes:
        for figure in scene.visual.source_figures:
            records.append(
                {
                    "scene_id": scene.scene_id,
                    "figure_id": figure.figure_id,
                    "page_number": figure.page_number,
                    "figure_sha256": figure.figure_sha256,
                    "source_pdf_sha256": figure.source_pdf_sha256,
                    "caption": figure.caption,
                    "layout": figure.layout,
                    "association_confidence": figure.association_confidence,
                    "reviewed": figure.reviewed,
                    "decision_reason": figure.decision_reason,
                }
            )
    return records


def load_decisions(path: Path | str | None) -> tuple[FigureUsageDecision, ...]:
    if path is None:
        return ()
    payload = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
    raw = payload.get("decisions") if isinstance(payload, dict) else payload
    if not isinstance(raw, list):
        raise FigureAttachmentError("figure decisions file must contain a list")
    return tuple(FigureUsageDecision.from_dict(item) for item in raw)


__all__ = [
    "FigureAttachmentError",
    "attach_source_figures",
    "load_decisions",
    "rendered_source_figures",
]
