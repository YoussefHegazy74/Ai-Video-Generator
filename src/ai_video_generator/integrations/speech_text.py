"""Context-aware normalization of educational text for speech synthesis.

The normalizer is used only for the spoken audio. Displayed narration, captions,
and mathematical notation are unchanged. It converts common mathematical
notation into words that an English TTS voice can pronounce naturally.
"""

from __future__ import annotations

import re

SPEECH_TEXT_VERSION = "speech_text_v2"

_NUMBER_WORDS = {
    0: "zero",
    1: "one",
    2: "two",
    3: "three",
    4: "four",
    5: "five",
    6: "six",
    7: "seven",
    8: "eight",
    9: "nine",
    10: "ten",
    11: "eleven",
    12: "twelve",
    13: "thirteen",
    14: "fourteen",
    15: "fifteen",
    16: "sixteen",
    17: "seventeen",
    18: "eighteen",
    19: "nineteen",
    20: "twenty",
}
_ORDINAL_FRACTIONS = {
    2: "half",
    3: "third",
    4: "quarter",
    5: "fifth",
    6: "sixth",
    7: "seventh",
    8: "eighth",
    9: "ninth",
    10: "tenth",
}
_PLURAL_FRACTIONS = {
    2: "halves",
    3: "thirds",
    4: "quarters",
    5: "fifths",
    6: "sixths",
    7: "sevenths",
    8: "eighths",
    9: "ninths",
    10: "tenths",
}

_LATEX_FRACTION = re.compile(r"\\frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}")
_LATEX_SQRT = re.compile(r"\\sqrt\s*\{([^{}]*)\}")
_SQRT_CALL = re.compile(r"\bsqrt\s*\(\s*([0-9.]+)\s*\)", re.I)
_SQRT_SYMBOL = re.compile(r"√\s*([0-9.]+)")
_SUPERSCRIPT = re.compile(r"\^\s*\{?\s*([0-9]+)\s*\}?")
_UNICODE_SUPERSCRIPT = {"²": "^2", "³": "^3"}
_SIMPLE_FRACTION = re.compile(r"(?<![\w.])(\d{1,2})\s*/\s*(\d{1,2})(?![\w.])")
_COORDINATE_PAIR = re.compile(
    r"\(\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\)"
)
_UNIT_REPLACEMENTS = (
    (re.compile(r"\bkm\s*/\s*h\b", re.I), "kilometers per hour"),
    (re.compile(r"\bm\s*/\s*s\b", re.I), "meters per second"),
    (re.compile(r"\bmph\b", re.I), "miles per hour"),
    (re.compile(r"\bkg\b", re.I), "kilograms"),
    (re.compile(r"\bcm\b", re.I), "centimeters"),
    (re.compile(r"\bmm\b", re.I), "millimeters"),
    (re.compile(r"\bkm\b", re.I), "kilometers"),
)


def _number_word(value: int) -> str:
    if value in _NUMBER_WORDS:
        return _NUMBER_WORDS[value]
    if 20 < value < 100:
        tens, ones = divmod(value, 10)
        prefix = _NUMBER_WORDS[tens * 10]
        return prefix if ones == 0 else f"{prefix}-{_NUMBER_WORDS[ones]}"
    return str(value)


def _fraction_words(numerator: int, denominator: int) -> str:
    if denominator in _ORDINAL_FRACTIONS:
        if numerator == 1:
            return f"one {_ORDINAL_FRACTIONS[denominator]}"
        if denominator == 2:
            return f"{_number_word(numerator)} halves"
        if denominator == 4:
            return f"{_number_word(numerator)} quarters"
        if numerator == 2 and denominator == 3:
            return "two thirds"
        return f"{_number_word(numerator)} {_PLURAL_FRACTIONS[denominator]}"
    return f"{_number_word(numerator)} over {_number_word(denominator)}"


def split_speech_chunks(text: str, *, max_chars: int = 350) -> list[str]:
    """Split normalized narration into sentence-aware synthesis chunks.

    Chunks never split a sentence unless a single sentence exceeds ``max_chars``;
    in that case it is split at the nearest word boundary.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    cleaned = " ".join(text.split())
    if not cleaned:
        return []
    sentences = re.split(r"(?<=[.!?؟])\s+", cleaned)
    chunks: list[str] = []
    current = ""
    for sentence in sentences:
        if not sentence:
            continue
        if current and len(current) + 1 + len(sentence) > max_chars:
            chunks.append(current)
            current = sentence
        elif not current:
            current = sentence
        else:
            current = f"{current} {sentence}"
        while len(current) > max_chars:
            split_at = current.rfind(" ", 0, max_chars)
            if split_at <= 0:
                split_at = max_chars
            chunks.append(current[:split_at].strip())
            current = current[split_at:].strip()
    if current:
        chunks.append(current)
    return [chunk for chunk in chunks if chunk]


_ARABIC_FRACTIONS = {
    (1, 2): "نصف",
    (1, 3): "تُلت",
    (2, 3): "تُلتين",
    (1, 4): "ربع",
    (3, 4): "ثلاثة أرباع",
    (1, 5): "خُمس",
    (2, 5): "خُمسين",
    (3, 5): "ثلاثة أخماس",
    (4, 5): "أربعة أخماس",
}


def _arabic_fraction(numerator: int, denominator: int) -> str:
    return _ARABIC_FRACTIONS.get(
        (numerator, denominator),
        f"{numerator} على {denominator}",
    )


def _normalize_arabic(text: str) -> str:
    value = " ".join(text.replace("\u00a0", " ").split())

    def latex_fraction(match: re.Match[str]) -> str:
        numerator = match.group(1).strip()
        denominator = match.group(2).strip()
        if numerator.isdigit() and denominator.isdigit():
            return _arabic_fraction(int(numerator), int(denominator))
        return f"{numerator} على {denominator}"

    for _ in range(3):
        updated = _LATEX_FRACTION.sub(latex_fraction, value)
        if updated == value:
            break
        value = updated
    value = _LATEX_SQRT.sub(r"الجذر التربيعي لـ \1", value)
    value = _SQRT_CALL.sub(r"الجذر التربيعي لـ \1", value)
    value = _SQRT_SYMBOL.sub(r"الجذر التربيعي لـ \1", value)
    value = re.sub(r"\^\s*\{?\s*2\s*\}?", " تربيع", value)
    value = re.sub(r"\^\s*\{?\s*3\s*\}?", " تكعيب", value)
    value = _SUPERSCRIPT.sub(
        lambda m: f" أس {m.group(1)}", value
    )
    value = value.replace("²", " تربيع").replace("³", " تكعيب")
    value = _SIMPLE_FRACTION.sub(
        lambda m: _arabic_fraction(int(m.group(1)), int(m.group(2))),
        value,
    )
    value = _COORDINATE_PAIR.sub(
        lambda m: f"{m.group(1)} فاصلة {m.group(2)}", value
    )
    value = value.replace(r"\pi", " باي ").replace("π", " باي ")
    value = value.replace("×", " في ").replace("*", " في ")
    value = value.replace("÷", " على ")
    value = value.replace("+", " زائد ").replace("=", " يساوي ")
    value = value.replace("%", " في المية ")
    value = re.sub(r"\s+-\s+", " ناقص ", value)
    value = value.replace("كم/س", "كيلومتر في الساعة").replace(
        "م/ث", "متر في الثانية"
    )
    value = value.replace("\\", " ").replace("{", " ").replace("}", " ")
    value = value.replace("(", " ").replace(")", " ")
    return re.sub(r"\s+", " ", value).strip()


def normalize_for_speech(text: str, *, language: str = "en") -> str:
    """Convert common mathematical notation into spoken words.

    English uses the measured ``en`` normalizer. ``ar-EG`` uses Egyptian Arabic
    spoken forms for fractions, roots, powers, coordinates, and operators while
    leaving variable names and equations in standard notation.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    from ..core.languages import normalize_language

    if normalize_language(language) == "ar-EG":
        return _normalize_arabic(text)
    value = " ".join(text.replace("\u00a0", " ").split())

    def latex_fraction(match: re.Match[str]) -> str:
        numerator = match.group(1).strip()
        denominator = match.group(2).strip()
        if numerator.isdigit() and denominator.isdigit():
            return _fraction_words(int(numerator), int(denominator))
        return f"{numerator} over {denominator}"

    for _ in range(3):
        updated = _LATEX_FRACTION.sub(latex_fraction, value)
        if updated == value:
            break
        value = updated
    value = _LATEX_SQRT.sub(r"the square root of \1", value)
    value = _SQRT_CALL.sub(r"the square root of \1", value)
    value = _SQRT_SYMBOL.sub(r"the square root of \1", value)
    for superscript, replacement in _UNICODE_SUPERSCRIPT.items():
        value = value.replace(superscript, replacement)

    def superscript_words(match: re.Match[str]) -> str:
        exponent = int(match.group(1))
        if exponent == 2:
            return " squared"
        if exponent == 3:
            return " cubed"
        return f" to the power of {_number_word(exponent)}"

    value = _SUPERSCRIPT.sub(superscript_words, value)
    value = _SIMPLE_FRACTION.sub(
        lambda match: _fraction_words(
            int(match.group(1)), int(match.group(2))
        ),
        value,
    )
    value = _COORDINATE_PAIR.sub(
        lambda match: (
            f"{match.group(1)} comma {match.group(2)}"
        ),
        value,
    )
    for pattern, replacement in _UNIT_REPLACEMENTS:
        value = pattern.sub(replacement, value)
    value = value.replace("\\pi", " pi ").replace("π", " pi ")
    value = value.replace("×", " times ").replace("*", " times ")
    value = value.replace("÷", " divided by ")
    value = value.replace("+", " plus ").replace("=", " equals ")
    value = value.replace("%", " percent ")
    value = re.sub(r"\s+-\s+", " minus ", value)
    value = value.replace("\\", " ").replace("{", " ").replace("}", " ")
    value = value.replace("(", " ").replace(")", " ")
    value = re.sub(r"\s+", " ", value).strip()
    return value


__all__ = [
    "SPEECH_TEXT_VERSION",
    "normalize_for_speech",
    "split_speech_chunks",
]
