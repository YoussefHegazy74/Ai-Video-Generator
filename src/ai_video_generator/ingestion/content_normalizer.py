"""Conservative text normalization for extracted source content."""

from __future__ import annotations

import re

_WHITESPACE = re.compile(r"[ \t\f\v]+")


def normalize_source_text(text: str) -> str:
    """Normalize spacing while preserving line structure and symbols.

    Equations, code, and punctuation are not rewritten. Only trailing spaces and
    repeated intra-line runs of horizontal whitespace are collapsed.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    lines = [
        _WHITESPACE.sub(" ", line).strip()
        for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    ]
    normalized: list[str] = []
    blank = False
    for line in lines:
        if line:
            normalized.append(line)
            blank = False
        elif not blank:
            normalized.append("")
            blank = True
    return "\n".join(normalized).strip()


__all__ = ["normalize_source_text"]
