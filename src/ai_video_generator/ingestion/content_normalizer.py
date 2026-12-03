"""Text cleaning helpers for document ingestion."""

from __future__ import annotations

import re
from typing import Iterable

_HEADER_RE = re.compile(r"^.*\|\s*Page\s+\d+\s*$", re.IGNORECASE)
_BULLET_RE = re.compile(r"^[\u2022\u25aa\u25cf\ufffd\u00b7]\s*")
_MULTISPACE_RE = re.compile(r"[ \t]+")
_MULTIBLANK_RE = re.compile(r"\n{3,}")


def clean_page_text(text: str) -> str:
    """Remove PDF headers, normalize bullets, and preserve paragraph breaks."""
    lines: list[str] = []
    for raw_line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = raw_line.rstrip()
        if _HEADER_RE.match(line.strip()):
            continue
        line = _BULLET_RE.sub("- ", line.strip())
        line = line.replace("\ufffd", '"')
        line = _MULTISPACE_RE.sub(" ", line)
        lines.append(line)
    cleaned = "\n".join(lines).strip()
    cleaned = _MULTIBLANK_RE.sub("\n\n", cleaned)
    return cleaned


def clean_paragraphs(text: str) -> list[str]:
    """Return non-empty cleaned paragraphs."""
    paragraphs = []
    for part in text.split("\n\n"):
        paragraph = " ".join(line.strip() for line in part.split("\n") if line.strip())
        paragraph = _MULTISPACE_RE.sub(" ", paragraph).strip()
        if paragraph:
            paragraphs.append(paragraph)
    return paragraphs


def normalize_for_speech(text: str) -> str:
    """Make spoken narration friendlier to TTS without changing meaning."""
    replacements: Iterable[tuple[str, str]] = (
        ("->", " to "),
        ("=>", " to "),
        ("*", " times "),
        ("/", " divided by "),
        ("^", " to the power of "),
        ("=", " equals "),
        ("+", " plus "),
        ("%", " percent "),
        ("_", " "),
        ("~", " approximately "),
        ("&", " and "),
    )
    result = text.replace("\ufffd", '"')
    for old, new in replacements:
        result = result.replace(old, new)
    return " ".join(result.split())


__all__ = ["clean_page_text", "clean_paragraphs", "normalize_for_speech"]
