"""Optional local OCR adapter for scanned PDF pages.

Responsibility: detect a local pdftoppm+tesseract pipeline and OCR one PDF page
without making OCR a mandatory dependency.
Workflow: explicitly invoked for pages reported as having no native text.
Inputs: PDF path, one-based page number, optional DPI/timeout.
Outputs: OCR text, backend metadata, or a clear ``OCRUnavailableError``.
Interacts with: ingestion diagnostics and operator tooling.

This module does not silently replace native extraction. Callers must preserve
page numbers and mark the text as OCR-derived.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path


class OCRError(ValueError):
    pass


class OCRUnavailableError(OCRError):
    pass


@dataclass(frozen=True, slots=True)
class OCRStatus:
    available: bool
    backend: str
    reason: str


@dataclass(frozen=True, slots=True)
class OCRResult:
    page_number: int
    text: str
    backend: str
    confidence: float | None
    source: str


def detect_ocr_backend() -> OCRStatus:
    pdftoppm = shutil.which("pdftoppm")
    tesseract = shutil.which("tesseract")
    missing = [
        name
        for name, path in (("pdftoppm", pdftoppm), ("tesseract", tesseract))
        if not path
    ]
    if missing:
        return OCRStatus(
            available=False,
            backend="tesseract",
            reason="missing local executable(s): " + ", ".join(missing),
        )
    return OCRStatus(
        available=True,
        backend="tesseract",
        reason="local pdftoppm + tesseract pipeline available",
    )


def ocr_pdf_page(
    pdf_path: Path | str,
    page_number: int,
    *,
    dpi: int = 200,
    timeout_seconds: float = 120.0,
) -> OCRResult:
    """OCR exactly one page; never inferred as native PDF text."""
    path = Path(pdf_path).expanduser().resolve()
    if not path.is_file():
        raise OCRError(f"PDF does not exist: {path}")
    if page_number < 1:
        raise OCRError("page_number must be one-based")
    if not 50 <= dpi <= 600:
        raise OCRError("dpi must be between 50 and 600")
    status = detect_ocr_backend()
    if not status.available:
        raise OCRUnavailableError(
            "OCR is unavailable: " + status.reason,
            )
    with tempfile.TemporaryDirectory(prefix="aivg-ocr-") as temp:
        root = Path(temp)
        prefix = root / "page"
        try:
            subprocess.run(
                [
                    shutil.which("pdftoppm") or "pdftoppm",
                    "-f",
                    str(page_number),
                    "-l",
                    str(page_number),
                    "-r",
                    str(dpi),
                    "-png",
                    "-singlefile",
                    str(path),
                    str(prefix),
                ],
                check=True,
                capture_output=True,
                timeout=timeout_seconds,
            )
            image_path = prefix.with_suffix(".png")
            if not image_path.is_file():
                raise OCRError("pdftoppm produced no page image")
            completed = subprocess.run(
                [
                    shutil.which("tesseract") or "tesseract",
                    str(image_path),
                    "stdout",
                    "--psm",
                    "6",
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            raise OCRError("OCR timed out") from exc
        except subprocess.CalledProcessError as exc:
            detail = (exc.stderr or b"")
            if isinstance(detail, bytes):
                detail = detail.decode("utf-8", errors="replace")
            raise OCRError(f"OCR command failed: {detail[:400]}") from exc
    text = "\n".join(
        line.rstrip() for line in completed.stdout.replace("\r\n", "\n").split("\n")
    ).strip()
    if not text:
        raise OCRError("OCR produced no text")
    return OCRResult(
        page_number=page_number,
        text=text,
        backend=status.backend,
        confidence=None,
        source="ocr",
    )


__all__ = [
    "OCRError",
    "OCRResult",
    "OCRStatus",
    "OCRUnavailableError",
    "detect_ocr_backend",
    "ocr_pdf_page",
]
