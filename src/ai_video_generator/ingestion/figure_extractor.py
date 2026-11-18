"""Optional extraction of embedded PDF figures with page provenance."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .document_loader import load_pdf_document
from .pdf_parser import PdfParseError


class FigureExtractionError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class PdfFigure:
    figure_id: str
    page_number: int
    figure_index: int
    name: str
    mime_type: str
    data: bytes
    sha256: str
    width: int | None = None
    height: int | None = None
    # Normalized (x, y, width, height) on the source page when a reliable
    # extractor can supply it. Never synthesized from guessed geometry.
    bounding_box: tuple[float, float, float, float] | None = None

    @property
    def size_bytes(self) -> int:
        return len(self.data)

    def metadata(self) -> dict[str, Any]:
        return {
            "figure_id": self.figure_id,
            "page_number": self.page_number,
            "figure_index": self.figure_index,
            "name": self.name,
            "mime_type": self.mime_type,
            "sha256": self.sha256,
            "size_bytes": self.size_bytes,
            "width": self.width,
            "height": self.height,
            "bounding_box": list(self.bounding_box) if self.bounding_box else None,
            "source": "pdf_embedded_figure",
        }


def _image_type(data: bytes, fallback_name: str) -> tuple[str, str]:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png", "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg", "image/jpeg"
    if data.startswith(b"GIF8"):
        return ".gif", "image/gif"
    suffix = re.sub(r"[^A-Za-z0-9.]+", "", Path(fallback_name).suffix.lower())
    if suffix in {".png", ".jpg", ".jpeg", ".gif"}:
        return suffix, "image/jpeg" if suffix in {".jpg", ".jpeg"} else f"image/{suffix[1:]}"
    raise FigureExtractionError("unsupported embedded figure image format")


def extract_page_figures(
    pdf_path: Path | str, page_numbers: list[int] | tuple[int, ...]
) -> tuple[PdfFigure, ...]:
    path = Path(pdf_path).expanduser().resolve()
    if not path.is_file():
        raise FigureExtractionError(f"PDF does not exist: {path}")
    document = load_pdf_document(path)
    requested = sorted(set(int(page) for page in page_numbers))
    if not requested:
        raise FigureExtractionError("page_numbers must not be empty")
    for page in requested:
        if page < 1 or page > document.page_count:
            raise FigureExtractionError(
                f"page {page} is outside the PDF page count {document.page_count}"
            )
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - declared dependency
        raise FigureExtractionError("pypdf is required for figure extraction") from exc
    try:
        reader = PdfReader(str(path))
        figures: list[PdfFigure] = []
        for page_number in requested:
            page = reader.pages[page_number - 1]
            for index, image in enumerate(page.images, start=1):
                data = image.data
                if not data:
                    continue
                suffix, mime = _image_type(data, image.name)
                figure_id = f"fig-p{page_number}-{index}"
                width = height = None
                try:
                    width, height = image.image.size
                except Exception:
                    pass
                figures.append(
                    PdfFigure(
                        figure_id=figure_id,
                        page_number=page_number,
                        figure_index=index,
                        name=f"{figure_id}{suffix}",
                        mime_type=mime,
                        data=data,
                        sha256=hashlib.sha256(data).hexdigest(),
                        width=width,
                        height=height,
                    )
                )
    except PdfParseError:
        raise
    except Exception as exc:
        raise FigureExtractionError("PDF figure extraction failed") from exc
    return tuple(figures)


def save_figures(
    figures: tuple[PdfFigure, ...] | list[PdfFigure], output_dir: Path | str
) -> Path:
    root = Path(output_dir).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    metadata = []
    for figure in figures:
        if not isinstance(figure, PdfFigure):
            raise FigureExtractionError("figures must contain PdfFigure values")
        path = root / figure.name
        path.write_bytes(figure.data)
        metadata.append({**figure.metadata(), "path": figure.name})
    manifest = root / "figures.json"
    manifest.write_text(
        json.dumps(
            {"schema_version": "1.0", "figures": metadata},
            indent=2,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    return manifest


__all__ = [
    "FigureExtractionError",
    "PdfFigure",
    "extract_page_figures",
    "save_figures",
]
