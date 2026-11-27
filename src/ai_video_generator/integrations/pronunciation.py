"""Deterministic mixed-language pronunciation planning.

The displayed narration is never changed. This module decides how the spoken
form is split between an Egyptian Arabic voice and an English voice, and records
the technical glossary used for a job.

The glossary is intentionally small and versioned. Terms are matched as whole
words so identifiers such as ``x_transformer`` are not rewritten.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Iterable, Sequence

TECHNICAL_GLOSSARY_VERSION = "technical_terms_v1"
SEGMENTATION_VERSION = "mixed_script_segments_v1"

# Spoken forms deliberately keep canonical English spelling. The English voice
# is responsible for pronunciation; IPA is metadata for licensed SSML providers
# and for human review. Do not use Arabic transliteration as the primary
# strategy.
@dataclass(frozen=True, slots=True)
class PronunciationEntry:
    term: str
    spoken_form: str
    ipa: str | None = None
    language: str = "en"
    strategy: str = "english_voice"
    aliases: tuple[str, ...] = ()
    context: str = "technical"
    arabic_phonetic: str | None = None


_RAW_GLOSSARY: tuple[PronunciationEntry, ...] = (
    PronunciationEntry("Neural Network", "Neural Network", "ˈnʊrəl ˈnɛtwɜːrk"),
    PronunciationEntry("Machine Learning", "Machine Learning", "məˈʃiːn ˈlɜːrnɪŋ"),
    PronunciationEntry("Deep Learning", "Deep Learning", "diːp ˈlɜːrnɪŋ"),
    PronunciationEntry("Gradient Descent", "Gradient Descent", "ˈɡreɪdiənt dɪˈsɛnt"),
    PronunciationEntry("Backpropagation", "Backpropagation", "ˌbækprɒpəˈɡeɪʃən"),
    PronunciationEntry("Convolution", "Convolution", "ˌkɒnvəˈluːʃən"),
    PronunciationEntry("Kernel", "Kernel", "ˈkɜːrnəl"),
    PronunciationEntry("Feature Map", "Feature Map", "ˈfiːtʃər mæp"),
    PronunciationEntry("Activation Function", "Activation Function", "ˌæktɪˈveɪʃən ˈfʌŋkʃən"),
    PronunciationEntry("Loss Function", "Loss Function", "lɔːs ˈfʌŋkʃən"),
    PronunciationEntry("Learning Rate", "Learning Rate", "ˈlɜːrnɪŋ reɪt"),
    PronunciationEntry("Tensor", "Tensor", "ˈtɛnsər"),
    PronunciationEntry("Matrix", "Matrix", "ˈmeɪtrɪks", aliases=("Matrices",)),
    PronunciationEntry("Vector", "Vector", "ˈvɛktər"),
    PronunciationEntry("Embedding", "Embedding", "ɪmˈbɛdɪŋ"),
    PronunciationEntry("Transformer", "Transformer", "trænsˈfɔːrmər"),
    PronunciationEntry("Attention Mechanism", "Attention Mechanism", "əˈtɛnʃən ˈmɛkəˌnɪzəm"),
    PronunciationEntry("Attention", "Attention", "əˈtɛnʃən"),
    PronunciationEntry("Token", "Token", "ˈtoʊkən"),
    PronunciationEntry("Epoch", "Epoch", "ˈiːpɒk"),
    PronunciationEntry("Batch Size", "Batch Size", "bætʃ saɪz"),
    PronunciationEntry("Overfitting", "Overfitting", "ˌoʊvərˈfɪtɪŋ"),
    PronunciationEntry("Underfitting", "Underfitting", "ˌʌndərˈfɪtɪŋ"),
    PronunciationEntry("ReLU", "ReLU", "ˈriːluː"),
    PronunciationEntry("CNN", "C N N", strategy="spell_out"),
    PronunciationEntry("RNN", "R N N", strategy="spell_out"),
    PronunciationEntry("LSTM", "L S T M", strategy="spell_out"),
    PronunciationEntry("SGD", "S G D", strategy="spell_out"),
    PronunciationEntry("MSE", "M S E", strategy="spell_out"),
    PronunciationEntry("JSON", "JSON", "ˈdʒeɪsən"),
    PronunciationEntry("API", "A P I", strategy="spell_out"),
    PronunciationEntry("GPU", "G P U", strategy="spell_out"),
    PronunciationEntry("CPU", "C P U", strategy="spell_out"),
    PronunciationEntry("ML", "M L", strategy="spell_out"),
    PronunciationEntry("Weights", "Weights", "weɪts"),
    PronunciationEntry("Bias", "Bias", "ˈbaɪəs"),
    PronunciationEntry("Model", "Model", "ˈmɒdəl"),
    PronunciationEntry("Batch", "Batch", "bætʃ"),
    PronunciationEntry("Fraction", "Fraction", "ˈfrækʃən"),
    PronunciationEntry("Numerator", "Numerator", "ˈnjuːməreɪtər"),
    PronunciationEntry("Denominator", "Denominator", "dɪˈnɒmɪneɪtər"),
    PronunciationEntry("Equivalent Fractions", "Equivalent Fractions", "ɪˈkwɪvələnt ˈfrækʃənz"),
    PronunciationEntry("Decimal", "Decimal", "ˈdɛsɪməl"),
    PronunciationEntry("Place Value", "Place Value", "pleɪs ˈvæljuː"),
    PronunciationEntry("Percent", "Percent", "pərˈsɛnt"),
    PronunciationEntry("Percentage", "Percentage", "pərˈsɛntɪdʒ"),
    PronunciationEntry("Ratio", "Ratio", "ˈreɪʃioʊ"),
    PronunciationEntry("Proportion", "Proportion", "prəˈpɔːrʃən"),
    PronunciationEntry("Unit Rate", "Unit Rate", "ˈjuːnɪt reɪt"),
    PronunciationEntry("Variable", "Variable", "ˈvɛriəbəl"),
    PronunciationEntry("Expression", "Expression", "ɪkˈsprɛʃən"),
    PronunciationEntry("Equation", "Equation", "ɪˈkweɪʒən"),
    PronunciationEntry("Coordinate Plane", "Coordinate Plane", "koʊˈɔːrdɪnət pleɪn"),
    PronunciationEntry("Ordered Pair", "Ordered Pair", "ˈɔːrdərd pɛr"),
    PronunciationEntry("Origin", "Origin", "ˈɔːrɪdʒɪn"),
    PronunciationEntry("Distance", "Distance", "ˈdɪstəns"),
    PronunciationEntry("Rectangle", "Rectangle", "ˈrɛktæŋɡəl"),
    PronunciationEntry("Parallelogram", "Parallelogram", "ˌpærəˈlɛləɡræm"),
    PronunciationEntry("Triangle", "Triangle", "ˈtraɪæŋɡəl"),
    PronunciationEntry("Area", "Area", "ˈɛriə"),
    PronunciationEntry("Perimeter", "Perimeter", "pəˈrɪmɪtər"),
    PronunciationEntry("Square Units", "Square Units", "skwɛr ˈjuːnɪts"),
    PronunciationEntry("Circle", "Circle", "ˈsɜːrkəl"),
    PronunciationEntry("Radius", "Radius", "ˈreɪdiəs"),
    PronunciationEntry("Diameter", "Diameter", "daɪˈæmɪtər"),
    PronunciationEntry("Circumference", "Circumference", "sərˈkʌmfərəns"),
    PronunciationEntry("Pi", "Pi", "paɪ"),
    PronunciationEntry("Speed", "Speed", "spiːd"),
    PronunciationEntry("Rate", "Rate", "reɪt"),
    PronunciationEntry("Time", "Time", "taɪm"),
    PronunciationEntry("AI", "A I", strategy="spell_out"),
)

_ARABIC_PHONETIC = {
    "Neural Network": "نيورال نيتوورك",
    "Machine Learning": "ماشين ليرنينج",
    "Deep Learning": "ديب ليرنينج",
    "Weights": "ويتس",
    "Bias": "باياس",
    "Activation Function": "أكتيفيشن فانكشن",
    "Loss Function": "لوس فانكشن",
    "Gradient Descent": "جراديانت ديسينت",
    "Backpropagation": "باك بروباجيشن",
    "Learning Rate": "ليرنينج ريت",
    "Convolution": "كونفولوشن",
    "Kernel": "كيرنل",
    "Feature Map": "فيتشر ماب",
    "Tensor": "تينسور",
    "Matrix": "ميتركس",
    "Vector": "فيكتور",
    "Embedding": "إمبيدينج",
    "Token": "توكن",
    "Transformer": "ترانسفورمر",
    "Attention Mechanism": "أتينشن ميكانيزم",
    "Attention": "أتينشن",
    "Epoch": "إيبوك",
    "Batch Size": "باتش سايز",
    "Overfitting": "أوفرفيتينج",
    "Underfitting": "أندرفيتينج",
    "ReLU": "ريلو",
    "CNN": "سي إن إن",
    "RNN": "آر إن إن",
    "LSTM": "إل إس تي إم",
    "SGD": "إس جي دي",
    "MSE": "إم إس إي",
    "API": "إيه بي آي",
    "GPU": "جي بي يو",
    "CPU": "سي بي يو",
    "ML": "إم إل",
    "AI": "إيه آي",
    "JSON": "جيسون",
    "Fraction": "فراكشن",
    "Numerator": "نيوميريتور",
    "Denominator": "دينومينيتور",
    "Equivalent Fractions": "إكويفالنت فراكشنز",
    "Decimal": "ديسيمال",
    "Place Value": "بليس فاليو",
    "Percent": "بيرسنت",
    "Percentage": "بيرسنتيج",
    "Ratio": "ريشيو",
    "Proportion": "بروبورشن",
    "Unit Rate": "يونيت ريت",
    "Variable": "فاريابل",
    "Expression": "إكسبريشن",
    "Equation": "إيكويجن",
    "Coordinate Plane": "كوأوردينيت بلين",
    "Ordered Pair": "أوردرد بير",
    "Origin": "أوريجن",
    "Distance": "ديستانس",
    "Rectangle": "ريكتانجل",
    "Parallelogram": "باراليلوجرام",
    "Triangle": "تراينجل",
    "Area": "إيريا",
    "Perimeter": "بيريميتور",
    "Square Units": "سكوير يونيتس",
    "Circle": "سيركل",
    "Radius": "ريديوس",
    "Diameter": "داياميتور",
    "Circumference": "سيركومفيرنس",
    "Pi": "باي",
    "Speed": "سبيد",
    "Rate": "ريت",
    "Time": "تايم",
}
_RAW_GLOSSARY = tuple(
    replace(entry, arabic_phonetic=_ARABIC_PHONETIC.get(entry.term))
    for entry in _RAW_GLOSSARY
)

TECHNICAL_GLOSSARY: dict[str, PronunciationEntry] = {
    entry.term.casefold(): entry for entry in _RAW_GLOSSARY
}


def _aliases() -> list[tuple[str, PronunciationEntry]]:
    values: list[tuple[str, PronunciationEntry]] = []
    for entry in _RAW_GLOSSARY:
        values.append((entry.term, entry))
        for alias in entry.aliases:
            values.append((alias, entry))
    return sorted(values, key=lambda item: len(item[0]), reverse=True)


_ALIASES = _aliases()
_TERM_PATTERN = re.compile(
    r"(?<![A-Za-z0-9_])("
    + "|".join(
        re.escape(alias) + (r"s?" if entry.strategy != "spell_out" else "")
        for alias, entry in _ALIASES
    )
    + r")(?![A-Za-z0-9_])",
    re.IGNORECASE,
)


@dataclass(frozen=True, slots=True)
class SpeechSegment:
    text: str
    language: str
    strategy: str
    term: str | None = None


def _normalize_term(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip()).casefold()


def glossary_entry(term: str) -> PronunciationEntry | None:
    key = _normalize_term(term)
    entry = TECHNICAL_GLOSSARY.get(key)
    if entry is None and key.endswith("s"):
        entry = TECHNICAL_GLOSSARY.get(key[:-1])
    return entry


def glossary_entries_in(text: str) -> tuple[PronunciationEntry, ...]:
    """Return glossary entries that occur in ``text``, in first-use order."""
    if not isinstance(text, str) or not text.strip():
        return ()
    seen: set[str] = set()
    result: list[PronunciationEntry] = []
    for match in _TERM_PATTERN.finditer(text):
        entry = glossary_entry(match.group(1))
        if entry is None:
            continue
        key = entry.term.casefold()
        if key in seen:
            continue
        seen.add(key)
        result.append(entry)
    return tuple(result)


def build_speech_segments(
    text: str,
    *,
    language: str = "ar-EG",
    glossary_version: str = TECHNICAL_GLOSSARY_VERSION,
) -> tuple[SpeechSegment, ...]:
    """Split narration into Arabic and English synthesis segments.

    Arabic receives the Egyptian voice; recognized technical terms receive the
    English voice. The original text and punctuation remain the display source.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if glossary_version != TECHNICAL_GLOSSARY_VERSION:
        raise ValueError(f"unsupported pronunciation glossary: {glossary_version!r}")
    if language != "ar-EG":
        return (SpeechSegment(text=text, language="en", strategy="english_voice"),)

    matches = list(_TERM_PATTERN.finditer(text))
    if not matches:
        return (SpeechSegment(text=text, language="ar-EG", strategy="arabic_voice"),)

    segments: list[SpeechSegment] = []

    def add(value: str, lang: str, strategy: str, term: str | None = None) -> None:
        value = value.strip()
        if not value:
            return
        if (
            segments
            and segments[-1].language == lang
            and segments[-1].strategy == strategy
            and term is None
            and segments[-1].term is None
        ):
            previous = segments[-1]
            segments[-1] = SpeechSegment(
                text=f"{previous.text} {value}",
                language=lang,
                strategy=strategy,
            )
            return
        segments.append(
            SpeechSegment(text=value, language=lang, strategy=strategy, term=term)
        )

    cursor = 0
    for match in matches:
        add(text[cursor : match.start()], "ar-EG", "arabic_voice")
        entry = glossary_entry(match.group(1))
        if entry is None:
            add(match.group(0), "ar-EG", "arabic_voice")
        else:
            add(entry.spoken_form, "en", entry.strategy, entry.term)
        cursor = match.end()
    add(text[cursor:], "ar-EG", "arabic_voice")
    return tuple(segments)


def glossary_manifest(entries: Iterable[PronunciationEntry]) -> list[dict[str, str]]:
    return [
        {
            "term": entry.term,
            "spoken_form": entry.spoken_form,
            "language": entry.language,
            "strategy": entry.strategy,
            "ipa": entry.ipa or "",
            "arabic_phonetic": entry.arabic_phonetic or "",
            "context": entry.context,
            "display": entry.term,
        }
        for entry in entries
    ]


def glossary_summary(texts: Sequence[str]) -> dict[str, object]:
    entries: list[PronunciationEntry] = []
    seen: set[str] = set()
    for text in texts:
        for entry in glossary_entries_in(text):
            key = entry.term.casefold()
            if key not in seen:
                seen.add(key)
                entries.append(entry)
    return {
        "version": TECHNICAL_GLOSSARY_VERSION,
        "terms": glossary_manifest(entries),
    }


__all__ = [
    "PronunciationEntry",
    "SEGMENTATION_VERSION",
    "SpeechSegment",
    "TECHNICAL_GLOSSARY",
    "TECHNICAL_GLOSSARY_VERSION",
    "build_speech_segments",
    "glossary_entries_in",
    "glossary_entry",
    "glossary_manifest",
    "glossary_summary",
]
