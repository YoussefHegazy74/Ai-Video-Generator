"""Versioned Egyptian Arabic pronunciation lexicon.

The lexicon is speech-only. It never changes visible whiteboard text or the
canonical narration. Entries carry an evidence status because a spelling variant
is not proof that a neural voice will pronounce it correctly.

Applying a lexicon entry is deliberately conservative:

- match complete words only, longest first;
- skip code, LaTeX, URLs, identifiers, and equations;
- never apply high-risk entries unless the caller asks for extended mode;
- record every replacement for audit and cache invalidation.

The ``diacritized`` provider form is a hypothesis for Edge TTS. It is not
claimed to be correct until a human listens to the generated audio.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Iterable

from .terminology import protected_spans

EGYPTIAN_LEXICON_VERSION = "egyptian_lexicon_v1"


class LexiconStatus(str, Enum):
    """Evidence level for one pronunciation entry."""

    CONFIRMED_HUMAN = "confirmed_human"
    REFERENCE_VERIFIED = "reference_verified"
    SUSPECTED = "suspected"
    UNVERIFIED = "unverified"


class LexiconMode(str, Enum):
    """How many entries may be applied to a speech string."""

    SAFE = "safe"
    EXTENDED = "extended"


@dataclass(frozen=True, slots=True)
class EgyptianPronunciation:
    """One reviewed Egyptian pronunciation candidate."""

    canonical: str
    egyptian_spoken: str
    diacritized: str
    ipa: str | None
    status: LexiconStatus
    confidence: float
    auto_apply: bool
    context: str = "general"
    part_of_speech: str | None = None
    example: str = ""
    edge_form: str | None = None
    notes: str = ""
    reference: str = ""
    aliases: tuple[str, ...] = ()

    def provider_form(self, provider: str = "edge_tts") -> str:
        if provider == "edge_tts" and self.edge_form:
            return self.edge_form
        return self.diacritized


def _entry(
    canonical: str,
    egyptian_spoken: str,
    diacritized: str,
    *,
    ipa: str | None = None,
    status: LexiconStatus = LexiconStatus.SUSPECTED,
    confidence: float = 0.5,
    auto_apply: bool = False,
    context: str = "general",
    part_of_speech: str | None = None,
    example: str = "",
    edge_form: str | None = None,
    notes: str = "",
    reference: str = "",
    aliases: tuple[str, ...] = (),
) -> EgyptianPronunciation:
    return EgyptianPronunciation(
        canonical=canonical,
        egyptian_spoken=egyptian_spoken,
        diacritized=diacritized,
        ipa=ipa,
        status=status,
        confidence=confidence,
        auto_apply=auto_apply,
        context=context,
        part_of_speech=part_of_speech,
        example=example,
        edge_form=edge_form,
        notes=notes,
        reference=reference,
        aliases=aliases,
    )


_WIKTIONARY = "Wiktionary Egyptian Arabic entry"

_ENTRIES: tuple[EgyptianPronunciation, ...] = (
    _entry(
        "النهارده",
        "إنهاردة",
        "النَّهَارْدَة",
        ipa="ɪn.nɑː.ˈhɑɾ.dæ",
        status=LexiconStatus.CONFIRMED_HUMAN,
        confidence=0.95,
        auto_apply=True,
        context="time adverb",
        part_of_speech="adverb",
        example="النهارده هنشرح فكرة جديدة.",
        edge_form="إنَّهَارْدَة",
        notes=(
            "Human-reported error. Egyptian stress is on 'har'; the article "
            "assimilates to n. The edge form forces the initial in- shape."
        ),
        reference="https://en.wiktionary.org/wiki/النهارده",
        aliases=("النهاردة", "النهار ده"),
    ),
    _entry(
        "دلوقتي",
        "دِلْوَقْتِي",
        "دِلْوَقْتِي",
        ipa="del.ˈwæʔ.ti",
        status=LexiconStatus.REFERENCE_VERIFIED,
        confidence=0.9,
        auto_apply=True,
        context="time adverb",
        part_of_speech="adverb",
        example="دلوقتي هنبدأ بالخطوة الأولى.",
        notes="Final -i is part of the word; stress is on waʔ.",
        reference="https://en.wiktionary.org/wiki/دلوقتي",
        aliases=("دلوقتى",),
    ),
    _entry(
        "إزاي",
        "إِزَّاي",
        "إِزَّاي",
        ipa="ez.ˈzæːj",
        status=LexiconStatus.REFERENCE_VERIFIED,
        confidence=0.9,
        auto_apply=True,
        context="question",
        part_of_speech="adverb",
        example="إزاي نعرف إن الإجابة صح؟",
        notes="Cairo form; geminated z.",
        reference="https://en.wiktionary.org/wiki/ازاي",
        aliases=("ازاي", "إزاي"),
    ),
    _entry(
        "عشان",
        "عَشَان",
        "عَشَان",
        ipa="ʕa.ˈʃaːn",
        status=LexiconStatus.REFERENCE_VERIFIED,
        confidence=0.9,
        auto_apply=True,
        context="connector",
        part_of_speech="conjunction",
        example="بنقسم عشان نقارن.",
        notes="Long final a; stress on shan.",
        reference="https://en.wiktionary.org/wiki/عشان",
        aliases=("علشان",),
    ),
    _entry(
        "بنستخدم",
        "بِنِسْتَخْدِم",
        "بِنِسْتَخْدِم",
        ipa="bi.nis.ˈtax.dim",
        status=LexiconStatus.SUSPECTED,
        confidence=0.7,
        auto_apply=False,
        context="present verb, 1pl",
        part_of_speech="verb",
        example="بنستخدم الكسر عشان نمثل الجزء.",
        notes="Egyptian bi- prefix plus n- stem; verify vowel quality by listening.",
    ),
    _entry(
        "هنشوف",
        "هَنشُوف",
        "هَنشُوف",
        ipa="han.ˈʃuːf",
        status=LexiconStatus.SUSPECTED,
        confidence=0.75,
        auto_apply=False,
        context="future verb, 1pl",
        part_of_speech="verb",
        example="هنشوف مثال بسيط.",
        notes="Egyptian future marker han-.",
    ),
    _entry(
        "بيحصل",
        "بِيحْصَل",
        "بِيحْصَل",
        ipa="biːħ.ˈsˤal",
        status=LexiconStatus.SUSPECTED,
        confidence=0.65,
        auto_apply=False,
        context="present verb, 3sm",
        part_of_speech="verb",
        example="لما البيانات تدخل بيحصل حساب.",
        notes="The y prefix is often reduced; verify the initial syllable.",
    ),
    _entry(
        "الفكرة",
        "الفِكْرَة",
        "الفِكْرَة",
        ipa="ˈfɪk.rɐ",
        status=LexiconStatus.REFERENCE_VERIFIED,
        confidence=0.85,
        auto_apply=True,
        context="noun",
        part_of_speech="noun",
        example="الفكرة بسيطة.",
        notes="Stress on fik; final -a is short.",
        reference="https://en.wiktionary.org/wiki/فكرة",
    ),
    _entry(
        "الطريقة",
        "الطَّرِيقَة",
        "الطَّرِيقَة",
        ipa="tˤa.ˈriː.ʔa",
        status=LexiconStatus.SUSPECTED,
        confidence=0.55,
        auto_apply=False,
        context="noun",
        part_of_speech="noun",
        example="الطريقة دي بتساعدنا نحسب.",
        notes=(
            "Egyptian pronounces ق as a glottal stop; an MSA voice may use /q/. "
            "Diacritics alone may not fix this."
        ),
        reference="https://en.wiktionary.org/wiki/طريقة",
    ),
    _entry(
        "تقريبًا",
        "تَقْرِيبًا",
        "تَقْرِيبًا",
        ipa="taʔ.ˈriː.ban",
        status=LexiconStatus.SUSPECTED,
        confidence=0.6,
        auto_apply=False,
        context="approximation",
        part_of_speech="adverb",
        example="الناتج تقريبًا ثلاثة أرباع.",
        notes="Egyptian ق is usually a glottal stop; verify with listening.",
    ),
    _entry(
        "بالتالي",
        "بِتَّالِي",
        "بِالتَّالِي",
        ipa="bit.ˈtæː.li",
        status=LexiconStatus.SUSPECTED,
        confidence=0.55,
        auto_apply=False,
        context="connector",
        part_of_speech="adverb",
        example="بالتالي النتيجة تكون واضحة.",
        notes="Egyptian often assimilates the article: bit-tāli.",
    ),
    _entry(
        "النتيجة",
        "النَّتِيجَة",
        "النَّتِيجَة",
        ipa="en.ne.ˈtiː.ga",
        status=LexiconStatus.SUSPECTED,
        confidence=0.55,
        auto_apply=False,
        context="noun",
        part_of_speech="noun",
        example="النتيجة طلعت صح.",
        notes=(
            "Egyptian ج is /g/; an MSA voice may say /dʒ/. Diacritics do not "
            "change the letter-to-sound mapping."
        ),
        reference="https://en.wiktionary.org/wiki/نتيجة",
    ),
    _entry(
        "محتاجين",
        "مِحْتَاجِين",
        "مِحْتَاجِين",
        ipa="miħ.taː.ˈgiːn",
        status=LexiconStatus.SUSPECTED,
        confidence=0.6,
        auto_apply=False,
        context="adjective, plural",
        part_of_speech="adjective",
        example="إحنا محتاجين نراجع الخطوة.",
        notes="Egyptian ج is /g/; listed as suspected pending listening.",
    ),
    _entry(
        "كده",
        "كِدَه",
        "كِدَه",
        ipa="ˈke.dæ",
        status=LexiconStatus.SUSPECTED,
        confidence=0.7,
        auto_apply=False,
        context="demonstrative",
        part_of_speech="adverb",
        example="كده الفكرة تبقى واضحة.",
        notes="Short e in the first syllable.",
        aliases=("كدة",),
    ),
    _entry(
        "لسه",
        "لِسَّه",
        "لِسَّه",
        ipa="ˈlis.sæ",
        status=LexiconStatus.SUSPECTED,
        confidence=0.7,
        auto_apply=False,
        context="time adverb",
        part_of_speech="adverb",
        example="لسه هنشوف مثال تاني.",
        aliases=("لسة",),
    ),
    _entry(
        "برضه",
        "بَرْضَه",
        "بَرْضَه",
        ipa="ˈbær.dˤæ",
        status=LexiconStatus.SUSPECTED,
        confidence=0.65,
        auto_apply=False,
        context="adverb",
        part_of_speech="adverb",
        example="برضه محتاجين نتأكد.",
        aliases=("برضة",),
    ),
    _entry(
        "خلاص",
        "خَلَاص",
        "خَلَاص",
        ipa="χa.ˈlɑːsˤ",
        status=LexiconStatus.SUSPECTED,
        confidence=0.7,
        auto_apply=False,
        context="discourse marker",
        part_of_speech="adverb",
        example="خلاص فهمنا الفكرة.",
    ),
    _entry(
        "أوي",
        "أَوِي",
        "أَوِي",
        ipa="ˈʔæ.wi",
        status=LexiconStatus.SUSPECTED,
        confidence=0.75,
        auto_apply=False,
        context="intensifier",
        part_of_speech="adverb",
        example="المثال ده بسيط أوي.",
    ),
    _entry(
        "شوية",
        "شُوَيَّة",
        "شُوَيَّة",
        ipa="ʃu.ˈwæj.jæ",
        status=LexiconStatus.SUSPECTED,
        confidence=0.65,
        auto_apply=False,
        context="quantity",
        part_of_speech="noun",
        example="نستنى شوية قبل ما نحسب.",
        aliases=("شويه",),
    ),
    _entry(
        "يعني",
        "يَعْنِي",
        "يَعْنِي",
        ipa="ˈjæʕ.ni",
        status=LexiconStatus.SUSPECTED,
        confidence=0.75,
        auto_apply=False,
        context="discourse marker",
        part_of_speech="verb",
        example="يعني الفكرة وصلت.",
    ),
    _entry(
        "ممكن",
        "مُمْكِن",
        "مُمْكِن",
        ipa="ˈmom.ken",
        status=LexiconStatus.SUSPECTED,
        confidence=0.65,
        auto_apply=False,
        context="modal",
        part_of_speech="adjective",
        example="ممكن نبدأ بالمثال.",
    ),
    _entry(
        "لازم",
        "لَازِم",
        "لَازِم",
        ipa="ˈlæː.zem",
        status=LexiconStatus.SUSPECTED,
        confidence=0.7,
        auto_apply=False,
        context="modal",
        part_of_speech="adjective",
        example="لازم نتأكد من المقام.",
    ),
    _entry(
        "بكرة",
        "بُكْرَة",
        "بُكْرَة",
        ipa="ˈbok.ræ",
        status=LexiconStatus.SUSPECTED,
        confidence=0.65,
        auto_apply=False,
        context="time adverb",
        part_of_speech="adverb",
        example="هنكمل بكرة.",
    ),
    _entry(
        "امبارح",
        "إِمْبَارِح",
        "إِمْبَارِح",
        ipa="im.ˈbæː.riħ",
        status=LexiconStatus.SUSPECTED,
        confidence=0.6,
        auto_apply=False,
        context="time adverb",
        part_of_speech="adverb",
        example="شرحنا ده امبارح.",
    ),
)


LEXICON: dict[str, EgyptianPronunciation] = {}
_ALIAS_ROWS: list[tuple[str, EgyptianPronunciation]] = []
for _entry_value in _ENTRIES:
    LEXICON[_entry_value.canonical.casefold()] = _entry_value
    _ALIAS_ROWS.append((_entry_value.canonical, _entry_value))
    for _alias in _entry_value.aliases:
        LEXICON[_alias.casefold()] = _entry_value
        _ALIAS_ROWS.append((_alias, _entry_value))
_ALIAS_ROWS.sort(key=lambda item: len(item[0]), reverse=True)
_ROWS = tuple(entry for _, entry in _ALIAS_ROWS)
_PATTERN = re.compile(
    r"(?<![\u0600-\u06FFA-Za-z0-9_])((?:[وفلبك])?(?:"
    + "|".join(re.escape(alias) for alias, _ in _ALIAS_ROWS)
    + r"))(?![\u0600-\u06FFA-Za-z0-9_])"
)


@dataclass(frozen=True, slots=True)
class LexiconReplacement:
    canonical: str
    spoken: str
    status: LexiconStatus
    confidence: float
    start: int
    end: int


@dataclass(frozen=True, slots=True)
class LexiconApplication:
    text: str
    replacements: tuple[LexiconReplacement, ...]
    version: str
    mode: LexiconMode
    provider: str


def _masked(text: str, spans: Iterable[tuple[int, int]]) -> str:
    chars = list(text)
    for start, end in spans:
        for index in range(max(0, start), min(len(chars), end)):
            chars[index] = "\x00"
    return "".join(chars)


def apply_egyptian_lexicon(
    text: str,
    *,
    mode: LexiconMode | str = LexiconMode.SAFE,
    provider: str = "edge_tts",
) -> LexiconApplication:
    """Apply reviewed Egyptian pronunciation forms to speech-only text."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    resolved_mode = LexiconMode(mode)
    if not text:
        return LexiconApplication(
            text=text,
            replacements=(),
            version=EGYPTIAN_LEXICON_VERSION,
            mode=resolved_mode,
            provider=provider,
        )
    masked = _masked(text, protected_spans(text))
    replacements: list[LexiconReplacement] = []
    for match in _PATTERN.finditer(masked):
        matched = match.group(1)
        entry = LEXICON.get(matched.casefold())
        prefix = ""
        if entry is None:
            # Arabic conjunctions/prepositions attach to the following word:
            # وإزاي، والفكرة، للنتيجة. Preserve the prefix and map the stem.
            for width in (1, 2):
                if len(matched) > width:
                    candidate = LEXICON.get(matched[width:].casefold())
                    if candidate is not None:
                        prefix = matched[:width]
                        entry = candidate
                        break
        if entry is None:
            continue
        if resolved_mode is LexiconMode.SAFE and not entry.auto_apply:
            continue
        if entry.status is LexiconStatus.UNVERIFIED:
            continue
        replacements.append(
            LexiconReplacement(
                canonical=entry.canonical,
                spoken=prefix + entry.provider_form(provider),
                status=entry.status,
                confidence=entry.confidence,
                start=match.start(),
                end=match.end(),
            )
        )
    if not replacements:
        return LexiconApplication(
            text=text,
            replacements=(),
            version=EGYPTIAN_LEXICON_VERSION,
            mode=resolved_mode,
            provider=provider,
        )
    result = text
    for replacement in reversed(replacements):
        result = (
            result[: replacement.start]
            + replacement.spoken
            + result[replacement.end :]
        )
    return LexiconApplication(
        text=result,
        replacements=tuple(replacements),
        version=EGYPTIAN_LEXICON_VERSION,
        mode=resolved_mode,
        provider=provider,
    )


def lexicon_entries() -> tuple[EgyptianPronunciation, ...]:
    return _ENTRIES


__all__ = [
    "EGYPTIAN_LEXICON_VERSION",
    "LEXICON",
    "EgyptianPronunciation",
    "LexiconApplication",
    "LexiconMode",
    "LexiconReplacement",
    "LexiconStatus",
    "apply_egyptian_lexicon",
    "lexicon_entries",
]
