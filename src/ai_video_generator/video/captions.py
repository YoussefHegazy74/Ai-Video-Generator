"""Sentence-timed SRT/VTT captions for the approved narration manifests."""

from __future__ import annotations

import re
import textwrap
from dataclasses import dataclass
from typing import Iterable


@dataclass(frozen=True, slots=True)
class CaptionCue:
    start: float
    end: float
    text: str


_SENTENCE_SPLIT = re.compile(r"(?<=[.!?؟])\s+|\n+")
_CLAUSE_SPLIT = re.compile(r"(?<=[،,;؛:])\s+")


def _clean(text: str) -> str:
    return " ".join(str(text or "").split())


def _boundary_near(text: str, target: float, low: float, high: float) -> int | None:
    candidates: list[int] = []
    punctuation = {match.end() for match in _CLAUSE_SPLIT.finditer(text)}
    for index, char in enumerate(text):
        if char != " " or not (low <= index <= high):
            continue
        # Do not strand the Arabic technical prefix at the end of a cue.
        if text[index + 1 :].startswith("الـ") or text[:index].endswith("الـ"):
            continue
        candidates.append(index)
    preferred = [position for position in punctuation if low <= position <= high]
    if preferred:
        return min(preferred, key=lambda value: abs(value - target))
    candidates.extend(position for position in punctuation if low <= position <= high)
    if not candidates:
        return None
    return min(candidates, key=lambda value: abs(value - target))


def _split_once(text: str, max_chars: int) -> tuple[str, str] | None:
    """Split near the midpoint so neither side becomes a tiny tail."""
    text = _clean(text)
    if len(text) <= 1:
        return None
    position = _boundary_near(
        text, len(text) / 2.0, 0.30 * len(text), 0.70 * len(text)
    )
    if position is None:
        return None
    left = text[:position].strip()
    right = text[position:].strip()
    if not left or not right or len(left) > max_chars or len(right) > max_chars:
        return None
    return left, right


def _split_text(text: str, max_chars: int) -> list[str]:
    """Split into balanced cues, not a greedy long-long-short sequence."""
    text = _clean(text)
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]
    count = max(2, (len(text) + max_chars - 1) // max_chars)
    boundaries: list[int] = [0]
    for index in range(1, count):
        target = len(text) * index / count
        window = max(1, int(0.15 * len(text)))
        position = _boundary_near(
            text,
            target,
            max(boundaries[-1] + 1, int(target) - window),
            min(len(text) - 1, int(target) + window),
        )
        if position is None or position <= boundaries[-1]:
            position = int(round(target))
        boundaries.append(position)
    boundaries.append(len(text))
    chunks = [
        text[boundaries[index] : boundaries[index + 1]].strip()
        for index in range(len(boundaries) - 1)
    ]
    chunks = [chunk for chunk in chunks if chunk]
    if any(len(chunk) > max_chars for chunk in chunks):
        # Fallback for a pathological long token: word chunks.
        chunks = []
        current = ""
        for word in text.split():
            candidate = f"{current} {word}".strip()
            if current and len(candidate) > max_chars:
                chunks.append(current)
                current = word
            else:
                current = candidate
        if current:
            chunks.append(current)
    return chunks

def _wrap(text: str, width: int) -> str:
    # Try the preferred width first, then widen up to the validator's 46-char
    # ceiling so a balanced two-line cue is not forced into a third line.
    lines: list[str] = []
    for candidate in range(width, 49):
        lines = textwrap.wrap(
            text,
            width=candidate,
            break_long_words=False,
            break_on_hyphens=False,
        )
        if len(lines) <= 2:
            return "\n".join(lines)
    # Keep every wrapped line.  Truncating to two lines silently dropped
    # spoken words when a chunk wrapped to three; the validator is the correct
    # place to reject an unreadable cue.
    return "\n".join(lines)


def build_caption_cues(
    concepts: Iterable[dict],
    *,
    language: str,
    sentence_gap_seconds: float = 0.0,
    max_chars_per_line: int | None = None,
) -> list[CaptionCue]:
    """Build cues from the approved concept/sentence timeline.

    Each sentence is split only at punctuation or word boundaries. Time is
    allocated by character share inside the source sentence, so cues remain
    aligned with the approved speech and never overlap.
    """
    width = max_chars_per_line or (38 if language.startswith("ar") else 42)
    max_chars = max(width, width * 2 - 6)
    cues: list[CaptionCue] = []
    cursor = 0.0
    for concept in concepts:
        for sentence in concept.get("sentences") or []:
            text = _clean(sentence.get("sentence") or sentence.get("text") or "")
            if language.startswith("ar"):
                text = text.replace("الـ ", "الـ\u00a0")
            absolute = (
                sentence.get("master_start_seconds") is not None
                and sentence.get("master_end_seconds") is not None
            )
            if absolute:
                base_start = float(sentence["master_start_seconds"])
                base_end = float(sentence["master_end_seconds"])
            else:
                base_start = cursor
                base_end = cursor + float(sentence.get("duration_seconds") or 0.0)
            duration = max(0.0, base_end - base_start)
            if not text or duration <= 0:
                if not absolute:
                    cursor = base_end
                continue
            chunks = _split_text(text, max_chars)
            if len(chunks) == 1 and duration > 6.5:
                split = _split_once(text, max_chars)
                if split is not None:
                    chunks = list(split)
            total_chars = max(1, sum(len(chunk) for chunk in chunks))
            local = base_start
            for index, chunk in enumerate(chunks):
                share = len(chunk) / total_chars
                if index == len(chunks) - 1:
                    end = base_end
                else:
                    end = local + duration * share
                # Keep every cue visible long enough to read, but never let it
                # run into the next sentence.
                if end - local < 0.9:
                    end = min(base_end, local + 0.9)
                cues.append(
                    CaptionCue(
                        start=round(local, 3),
                        end=round(max(local + 0.05, end), 3),
                        text=_wrap(chunk, width),
                    )
                )
                local = end
            if absolute:
                cursor = base_end
            else:
                cursor = base_end + max(0.0, sentence_gap_seconds)
        if not concept.get("sentences"):
            cursor += float(concept.get("hold_seconds") or 0.0)
    return cues


def _srt_time(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def _vtt_time(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"


def to_srt(cues: Iterable[CaptionCue]) -> str:
    blocks = []
    for index, cue in enumerate(cues, start=1):
        blocks.append(
            f"{index}\n{_srt_time(cue.start)} --> {_srt_time(cue.end)}\n{cue.text}\n"
        )
    return "\n".join(blocks)


def to_vtt(cues: Iterable[CaptionCue]) -> str:
    blocks = ["WEBVTT", ""]
    for cue in cues:
        blocks.append(f"{_vtt_time(cue.start)} --> {_vtt_time(cue.end)}")
        blocks.append(cue.text)
        blocks.append("")
    return "\n".join(blocks)


def validate_cues(cues: Iterable[CaptionCue], *, duration: float | None = None) -> list[str]:
    errors: list[str] = []
    previous_end = -1.0
    for index, cue in enumerate(cues, start=1):
        if not cue.text.strip():
            errors.append(f"cue {index}: empty text")
        if cue.start < 0:
            errors.append(f"cue {index}: negative start")
        if cue.end <= cue.start:
            errors.append(f"cue {index}: end must be after start")
        if cue.start < previous_end - 0.001:
            errors.append(f"cue {index}: overlaps previous cue")
        if duration is not None and cue.end > duration + 0.2:
            errors.append(f"cue {index}: ends after video duration")
        lines = cue.text.splitlines()
        if len(lines) > 2:
            errors.append(f"cue {index}: more than two lines")
        for line in lines:
            if len(line) > 48:
                errors.append(f"cue {index}: line too long ({len(line)} chars)")
        previous_end = max(previous_end, cue.end)
    return errors
