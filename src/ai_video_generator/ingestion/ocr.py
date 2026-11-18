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

import os
import re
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
    tesseract_path: str | None = None
    pdftoppm_path: str | None = None
    tessdata_prefix: str | None = None
    languages: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class OCRResult:
    page_number: int
    text: str
    backend: str
    confidence: float | None
    source: str


def _tessdata_prefix(tesseract_path: str | None) -> str | None:
    configured = os.environ.get("AIVG_OCR_TESSDATA_PREFIX") or os.environ.get(
        "TESSDATA_PREFIX"
    )
    if configured and Path(configured).is_dir():
        return str(Path(configured).resolve())
    if not tesseract_path:
        return None
    binary = Path(tesseract_path).resolve()
    candidates = [
        binary.parent.parent / "share" / "tesseract-ocr" / "5" / "tessdata",
        binary.parent.parent / "share" / "tessdata",
        Path("/usr/share/tesseract-ocr/5/tessdata"),
        Path("/usr/share/tesseract-ocr/4.00/tessdata"),
        Path("/usr/share/tessdata"),
    ]
    for candidate in candidates:
        if candidate.is_dir() and (candidate / "eng.traineddata").is_file():
            return str(candidate)
    return None


def detect_ocr_backend() -> OCRStatus:
    pdftoppm = shutil.which("pdftoppm")
    configured_tesseract = os.environ.get("AIVG_OCR_TESSERACT_PATH")
    tesseract = (
        configured_tesseract
        if configured_tesseract and Path(configured_tesseract).is_file()
        else shutil.which("tesseract")
    )
    missing = [
        name
        for name, path in (("pdftoppm", pdftoppm), ("tesseract", tesseract))
        if not path
    ]
    tessdata = _tessdata_prefix(tesseract)
    languages: tuple[str, ...] = ()
    if tessdata:
        languages = tuple(
            sorted(path.stem for path in Path(tessdata).glob("*.traineddata"))
        )
    if tessdata is None and "tesseract" not in missing:
        missing.append("eng.traineddata/TESSDATA_PREFIX")
    if missing:
        return OCRStatus(
            available=False,
            backend="tesseract",
            reason="missing local executable/data: " + ", ".join(missing),
            tesseract_path=tesseract,
            pdftoppm_path=pdftoppm,
            tessdata_prefix=tessdata,
            languages=languages,
        )
    return OCRStatus(
        available=True,
        backend="tesseract",
        reason="local pdftoppm + tesseract pipeline available",
        tesseract_path=tesseract,
        pdftoppm_path=pdftoppm,
        tessdata_prefix=tessdata,
        languages=languages,
    )


def ocr_pdf_page(
    pdf_path: Path | str,
    page_number: int,
    *,
    language: str = "eng",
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
    aliases = {"en": "eng", "ar": "ara"}
    language = aliases.get(language.lower(), language.lower())
    if not re.fullmatch(r"[a-z]{3}(\+[a-z]{3})*", language):
        raise OCRError("language must be a Tesseract language code such as eng or ara")
    status = detect_ocr_backend()
    if not status.available:
        raise OCRUnavailableError(
            "OCR is unavailable: " + status.reason,
            )
    requested = language.split("+")
    missing_languages = [
        code for code in requested if code not in status.languages
    ]
    if missing_languages:
        raise OCRUnavailableError(
            "OCR language data is unavailable: " + ", ".join(missing_languages)
        )
    environment = dict(os.environ)
    if status.tessdata_prefix:
        environment["TESSDATA_PREFIX"] = status.tessdata_prefix
    with tempfile.TemporaryDirectory(prefix="aivg-ocr-") as temp:
        root = Path(temp)
        prefix = root / "page"
        try:
            subprocess.run(
                [
                    status.pdftoppm_path or "pdftoppm",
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
                env=environment,
            )
            image_path = prefix.with_suffix(".png")
            if not image_path.is_file():
                raise OCRError("pdftoppm produced no page image")
            completed = subprocess.run(
                [
                    status.tesseract_path or "tesseract",
                    str(image_path),
                    "stdout",
                    "-l",
                    language,
                    "--psm",
                    "6",
                ],
                check=True,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                env=environment,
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
