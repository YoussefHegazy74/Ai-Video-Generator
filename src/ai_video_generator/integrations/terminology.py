"""Deterministic Arabic terminology planning for spoken narration.

Responsibility: turn an Arabic educational sentence that contains English
technical terms into a spoken Arabic form while preserving the canonical and
visible wording. This module never edits whiteboard text, code, identifiers,
URLs, or mathematical spans.

The glossary is curated and versioned. A replacement is only attempted for a
complete technical term outside a protected span, longest term first. Every
replacement is recorded so a reviewer can trace the exact speech-only change.
Arabic terminology remains a reviewed product decision; this mapping is not a
general-purpose translator.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

ARABIC_TERMINOLOGY_VERSION = "arabic_terminology_v1"


@dataclass(frozen=True, slots=True)
class ArabicTerm:
    """One curated English-to-Arabic spoken terminology mapping."""

    english: str
    arabic: str
    aliases: tuple[str, ...] = ()
    plural_arabic: str | None = None
    context: str = "technical"
    note: str = ""


_TERMS: tuple[ArabicTerm, ...] = (
    ArabicTerm("Neural Network", "الشبكة العصبية", plural_arabic="الشبكات العصبية", context="ml"),
    ArabicTerm("Machine Learning", "تعلّم الآلة", context="ml"),
    ArabicTerm("Deep Learning", "التعلّم العميق", context="ml"),
    ArabicTerm("Gradient Descent", "الانحدار التدريجي", context="ml"),
    ArabicTerm("Loss Function", "دالة الخطأ", context="ml"),
    ArabicTerm("Activation Function", "دالة التنشيط", context="ml"),
    ArabicTerm("Learning Rate", "معدل التعلّم", context="ml"),
    ArabicTerm("Backpropagation", "الانتشار العكسي", context="ml"),
    ArabicTerm("Weights and Bias", "الأوزان والانحياز", context="ml"),
    ArabicTerm("Weights", "الأوزان", context="ml"),
    ArabicTerm("Bias", "الانحياز", context="ml"),
    ArabicTerm("Convolution", "عملية الالتفاف", context="ml"),
    ArabicTerm("Kernel", "النواة", context="ml"),
    ArabicTerm("Feature Map", "خريطة الخصائص", context="ml"),
    ArabicTerm("Embedding", "التمثيل المتجهي", context="ml"),
    ArabicTerm("Attention Mechanism", "آلية الانتباه", context="ml"),
    ArabicTerm("Attention", "الانتباه", context="ml"),
    ArabicTerm("Transformer", "المحوّل", context="ml"),
    ArabicTerm("Token", "التوكن", plural_arabic="التوكنات", context="ml"),
    ArabicTerm("Tensor", "التينسور", plural_arabic="التينسورات", context="ml"),
    ArabicTerm("Matrix", "المصفوفة", aliases=("Matrices",), plural_arabic="المصفوفات", context="ml"),
    ArabicTerm("Vector", "المتجه", plural_arabic="المتجهات", context="ml"),
    ArabicTerm("Epoch", "الحقبة التدريبية", context="ml"),
    ArabicTerm("Batch Size", "حجم الدفعة", context="ml"),
    ArabicTerm("Overfitting", "الإفراط في التعلّم", context="ml"),
    ArabicTerm("Underfitting", "التقصير في التعلّم", context="ml"),
    ArabicTerm("ReLU", "ريلو", context="ml"),
    ArabicTerm("CNN", "الشبكة العصبية الالتفافية", context="ml"),
    ArabicTerm("RNN", "الشبكة العصبية المتكررة", context="ml"),
    ArabicTerm("LSTM", "الذاكرة قصيرة المدى الطويلة", context="ml"),
    ArabicTerm("SGD", "النزول التدرجي العشوائي", context="ml"),
    ArabicTerm("MSE", "متوسط مربع الخطأ", context="ml"),
    ArabicTerm("JSON", "جيسون", context="software"),
    ArabicTerm("API", "واجهة برمجة التطبيقات", context="software"),
    ArabicTerm("GPU", "المعالج الرسومي", context="hardware"),
    ArabicTerm("CPU", "المعالج", context="hardware"),
    ArabicTerm("ML", "تعلّم الآلة", context="ml"),
    ArabicTerm("AI", "الذكاء الاصطناعي", context="ml"),
    ArabicTerm("Model", "النموذج", plural_arabic="النماذج", context="ml"),
    ArabicTerm("Batch", "الدفعة", plural_arabic="الدفعات", context="ml"),
    ArabicTerm("Dataset", "مجموعة البيانات", context="ml"),
    ArabicTerm("Training", "التدريب", context="ml"),
    ArabicTerm("Fraction", "الكسر", plural_arabic="الكسور", context="math"),
    ArabicTerm("Numerator", "البسط", context="math"),
    ArabicTerm("Denominator", "المقام", context="math"),
    ArabicTerm("Equivalent Fractions", "الكسور المتكافئة", context="math"),
    ArabicTerm("Decimal", "العدد العشري", context="math"),
    ArabicTerm("Place Value", "القيمة المكانية", context="math"),
    ArabicTerm("Percent", "النسبة المئوية", context="math"),
    ArabicTerm("Percentage", "النسبة المئوية", context="math"),
    ArabicTerm("Ratio", "النسبة", context="math"),
    ArabicTerm("Proportion", "التناسب", context="math"),
    ArabicTerm("Unit Rate", "معدل الوحدة", context="math"),
    ArabicTerm("Variable", "المتغير", plural_arabic="المتغيرات", context="math"),
    ArabicTerm("Expression", "التعبير الرياضي", context="math"),
    ArabicTerm("Equation", "المعادلة", plural_arabic="المعادلات", context="math"),
    ArabicTerm("Coordinate Plane", "المستوى الإحداثي", context="math"),
    ArabicTerm("Ordered Pair", "الزوج المرتب", context="math"),
    ArabicTerm("Origin", "نقطة الأصل", context="math"),
    ArabicTerm("Distance", "المسافة", context="math"),
    ArabicTerm("Rectangle", "المستطيل", context="math"),
    ArabicTerm("Parallelogram", "متوازي الأضلاع", context="math"),
    ArabicTerm("Triangle", "المثلث", context="math"),
    ArabicTerm("Area", "المساحة", context="math"),
    ArabicTerm("Perimeter", "المحيط", context="math"),
    ArabicTerm("Square Units", "الوحدات المربعة", context="math"),
    ArabicTerm("Circle", "الدائرة", context="math"),
    ArabicTerm("Radius", "نصف القطر", context="math"),
    ArabicTerm("Diameter", "القطر", context="math"),
    ArabicTerm("Circumference", "محيط الدائرة", context="math"),
    ArabicTerm("Pi", "باي", context="math"),
    ArabicTerm("Speed", "السرعة", context="math"),
    ArabicTerm("Rate", "المعدل", context="math"),
    ArabicTerm("Time", "الزمن", context="math"),
)


@dataclass(frozen=True, slots=True)
class TerminologyReplacement:
    """One traceable speech-only replacement."""

    term: str
    arabic: str
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class SpeechPlan:
    """The resolved wording for one segment or scene.

    ``canonical_text`` is the source of truth. ``visual_text`` is what should
    stay visible. ``speech_text`` is what the provider hears.
    """

    canonical_text: str
    visual_text: str
    speech_text: str
    language: str
    terminology_version: str
    source: str
    replacements: tuple[TerminologyReplacement, ...] = ()


def _alias_rows() -> list[tuple[str, ArabicTerm, str]]:
    rows: list[tuple[str, ArabicTerm, str]] = []
    for entry in _TERMS:
        rows.append((entry.english, entry, entry.arabic))
        for alias in entry.aliases:
            rows.append((alias, entry, entry.arabic))
        if entry.plural_arabic:
            rows.append((f"{entry.english}s", entry, entry.plural_arabic))
    rows.sort(key=lambda item: len(item[0]), reverse=True)
    return rows


_ROWS = _alias_rows()
_LOOKUP = {alias.casefold(): (entry, arabic) for alias, entry, arabic in _ROWS}
_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_])("
    + "|".join(re.escape(alias) for alias, _, _ in _ROWS)
    + r")(?![A-Za-z0-9_])",
    re.IGNORECASE,
)

# Spans that must never be rewritten: code fences, inline code, LaTeX, URLs,
# emails, and identifier-like tokens.
_PROTECTED_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"```.*?```", re.DOTALL),
    re.compile(r"`[^`\n]+`"),
    re.compile(r"\$\$.*?\$\$", re.DOTALL),
    re.compile(r"\$[^$\n]+\$"),
    re.compile(r"\\\(.*?\\\)", re.DOTALL),
    re.compile(r"\\\[.*?\\\]", re.DOTALL),
    re.compile(r"https?://[^\s]+", re.IGNORECASE),
    re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b"),
    re.compile(r"\b[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+\b"),
    re.compile(r"\b[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+\b"),
    re.compile(r"\b[A-Za-z]+\([^)]*\)"),
    # A simple equation with a named left side, such as
    # ``Learning Rate = 0.01``. The spoken form must not rewrite this into
    # Arabic words while leaving the visible math unchanged.
    re.compile(r"\b[A-Za-z][A-Za-z0-9_ ]{0,60}=\s*[-+0-9.()/^ ]+"),
)


def protected_spans(text: str) -> tuple[tuple[int, int], ...]:
    """Return half-open character spans that terminology mapping must skip."""
    spans: list[tuple[int, int]] = []
    for pattern in _PROTECTED_PATTERNS:
        spans.extend((match.start(), match.end()) for match in pattern.finditer(text))
    if not spans:
        return ()
    spans.sort()
    merged: list[tuple[int, int]] = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return tuple(merged)


def _masked(text: str, spans: Iterable[tuple[int, int]]) -> str:
    if not spans:
        return text
    chars = list(text)
    for start, end in spans:
        for index in range(max(0, start), min(len(chars), end)):
            chars[index] = "\x00"
    return "".join(chars)


_ARTICLE_PREFIX = re.compile(
    r"(?P<lead>(?:^|\s))(?P<conj>و)?(?:الـ|ال)\s*$"
)


def _replace_with_article(
    before: str, arabic: str
) -> str:
    """Remove a redundant Arabic article glued to an English term.

    Egyptian narration commonly writes ``الـ Neural Network``. After mapping,
    that must become ``الشبكة العصبية``, not ``الـ الشبكة العصبية``. A
    conjunction is preserved: ``والـ Neural Network`` becomes
    ``والشبكة العصبية``.
    """
    match = _ARTICLE_PREFIX.search(before)
    if match is None:
        return before + arabic
    lead = match.group("lead")
    conjunction = match.group("conj") or ""
    return before[: match.start()] + lead + conjunction + arabic


def apply_arabic_terminology(
    text: str,
) -> tuple[str, tuple[TerminologyReplacement, ...]]:
    """Replace complete English technical terms outside protected spans."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if not text:
        return text, ()
    spans = protected_spans(text)
    masked = _masked(text, spans)
    replacements: list[TerminologyReplacement] = []
    for match in _PATTERN.finditer(masked):
        found = _LOOKUP.get(match.group(1).casefold())
        if found is None:
            continue
        arabic = found[1]
        replacements.append(
            TerminologyReplacement(
                term=match.group(1),
                arabic=arabic,
                start=match.start(),
                end=match.end(),
            )
        )
    if not replacements:
        return text, ()
    result = text
    for replacement in reversed(replacements):
        result = (
            _replace_with_article(result[: replacement.start], replacement.arabic)
            + result[replacement.end :]
        )
    return result, tuple(replacements)


def relevant_arabic_terms(
    text: str, *, limit: int = 12
) -> tuple[tuple[str, str], ...]:
    """Return curated (English, Arabic) pairs present in the source text."""
    if not text:
        return ()
    masked = _masked(text, protected_spans(text))
    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for match in _PATTERN.finditer(masked):
        entry, arabic = _LOOKUP.get(match.group(1).casefold(), (None, ""))
        if entry is None or entry.english in seen:
            continue
        seen.add(entry.english)
        found.append((entry.english, arabic))
        if len(found) >= limit:
            break
    return tuple(found)


def plan_segment_speech(
    text: str,
    *,
    language: str = "ar-EG",
    explicit_speech_text: str | None = None,
    explicit_visual_text: str | None = None,
    preserve_english_terms: bool = False,
) -> SpeechPlan:
    """Resolve canonical, visible, and spoken wording for one segment.

    English narration is never terminology-mapped. An explicit
    ``speech_text`` always wins and is recorded as the source, so a human or
    model-authored spoken form remains authoritative and reviewable.

    ``preserve_english_terms`` keeps the canonical Arabic/English mixed script
    verbatim for providers such as Gemini that pronounce standard English
    technical terms correctly. It never removes Arabic explanation around a
    term; it only declines the deterministic English-to-Arabic mapping.
    """
    from ..core.languages import normalize_language

    if not isinstance(text, str):
        raise TypeError("text must be a string")
    canonical = text
    visual = explicit_visual_text or canonical
    resolved_language = normalize_language(language)
    if resolved_language != "ar-EG":
        return SpeechPlan(
            canonical_text=canonical,
            visual_text=visual,
            speech_text=explicit_speech_text or canonical,
            language=resolved_language,
            terminology_version=ARABIC_TERMINOLOGY_VERSION,
            source="explicit" if explicit_speech_text else "verbatim",
        )
    if explicit_speech_text:
        return SpeechPlan(
            canonical_text=canonical,
            visual_text=visual,
            speech_text=explicit_speech_text,
            language=resolved_language,
            terminology_version=ARABIC_TERMINOLOGY_VERSION,
            source="explicit",
        )
    if preserve_english_terms:
        return SpeechPlan(
            canonical_text=canonical,
            visual_text=visual,
            speech_text=canonical,
            language=resolved_language,
            terminology_version=ARABIC_TERMINOLOGY_VERSION,
            source="preserve_english_terms",
        )
    spoken, replacements = apply_arabic_terminology(canonical)
    return SpeechPlan(
        canonical_text=canonical,
        visual_text=visual,
        speech_text=spoken,
        language=resolved_language,
        terminology_version=ARABIC_TERMINOLOGY_VERSION,
        source="terminology_map" if replacements else "verbatim",
        replacements=replacements,
    )


def plan_scene_speech(
    segments: Iterable[object],
    *,
    language: str = "ar-EG",
    preserve_english_terms: bool = False,
) -> tuple[SpeechPlan, ...]:
    """Resolve plans for objects exposing ``text``/``speech_text``/``visual_text``."""
    plans: list[SpeechPlan] = []
    for segment in segments:
        plans.append(
            plan_segment_speech(
                getattr(segment, "text"),
                language=language,
                explicit_speech_text=getattr(segment, "speech_text", None),
                explicit_visual_text=getattr(segment, "visual_text", None),
                preserve_english_terms=preserve_english_terms,
            )
        )
    return tuple(plans)


def join_speech(plans: Iterable[SpeechPlan]) -> str:
    return " ".join(plan.speech_text for plan in plans).strip()


__all__ = [
    "ARABIC_TERMINOLOGY_VERSION",
    "ArabicTerm",
    "SpeechPlan",
    "TerminologyReplacement",
    "apply_arabic_terminology",
    "join_speech",
    "plan_scene_speech",
    "plan_segment_speech",
    "protected_spans",
    "relevant_arabic_terms",
]
