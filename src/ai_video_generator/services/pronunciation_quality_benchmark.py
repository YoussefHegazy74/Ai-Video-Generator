"""Fixed Egyptian pronunciation-quality benchmark.

Every candidate reads the same canonical script. Only the speech-only
normalization and voice differ. The benchmark records the exact provider input,
the lexicon replacements, and a dedicated isolated-word/context sample.
"""

from __future__ import annotations

import hashlib

PRONUNCIATION_BENCHMARK_ID = "egyptian-pronunciation-v2"
PRONUNCIATION_SCRIPT_ID = "egyptian-pronunciation-v2"
PRONUNCIATION_AUDIT_VERSION = "egyptian_pronunciation_audit_v1"

# Voices trained primarily on MSA may map these letters differently from
# Egyptian Arabic. These are risks to verify by listening, not claims that the
# Edge voice is wrong in every context.
MSA_LETTER_RISKS = (
    {
        "letter": "ج",
        "msa": "/dʒ/",
        "egyptian": "/g/",
        "examples": ["النتيجة", "محتاجين", "حاجة"],
        "status": "suspected",
    },
    {
        "letter": "ق",
        "msa": "/q/",
        "egyptian": "/ʔ/ (Cairo)",
        "examples": ["الطريقة", "تقريبًا", "قوي"],
        "status": "suspected",
    },
    {
        "letter": "ث/ذ",
        "msa": "/θ/ /ð/",
        "egyptian": "/t/ /d/ or /s/ /z/ depending on word",
        "examples": ["ثلاثة", "ده"],
        "status": "suspected",
    },
    {
        "letter": "final ـه/ـة",
        "msa": "context-dependent /h/ or /a/",
        "egyptian": "usually /a/ in these words",
        "examples": ["النهارده", "الفكرة"],
        "status": "suspected",
    },
)

PRONUNCIATION_SCRIPT = """
النهارده هنشرح فكرة الكسور بهدوء. دلوقتي إحنا محتاجين نفهم إن الكسر جزء من
كل، وإن الكل لازم يتقسم لأجزاء متساوية. عشان كده بنستخدم البسط والمقام:
البسط بيعد الأجزاء اللي اخترناها، والمقام بيقول الكل متقسم لكام جزء.

تعالى نجرب مثال: عندنا ثلاثة أرباع. يعني الكل متقسم لأربع أجزاء متساوية،
وإحنا واخدين تلاتة. إزاي نتأكد إن ده صح؟ بنقارن الكسر بالعدد العشري، وهنشوف
إن ثلاثة أرباع بتساوي 0.75 تقريبًا.

طيب، إزاي بنستخدم الطريقة دي في مسألة جديدة؟ بنحوّل الكسر لمقام مشترك،
وبعد كده بنجمع أو نطرح. النتيجة بتكون واضحة، وبالتالي بنقدر نتأكد إن الحل
منطقي.

في الذكاء الاصطناعي، الفكرة شبه كده: الشبكة العصبية بتتعلم من البيانات،
وبنستخدم معدل التعلم عشان نحدد حجم الخطوة. لو معدل التعلم كبير أوي، التدريب
ممكن يتقلب. ولو صغير أوي، هياخد وقت طويل. عشان كده بنراقب دالة الخطأ،
وهنشوف إزاي بتتغير مع كل خطوة.

محتاجين كمان نعرف إن دالة الخطأ مش هدف في حد ذاتها؛ هي مقياس بيساعدنا نعرف
إحنا قريبين من الإجابة قد إيه. بالتالي، لما الخطأ يقل، ده مش معناه إن النموذج
فهم كل حاجة، لكنه مؤشر إن التدريب ماشي في الاتجاه الصح.
""".strip()

PRONUNCIATION_DIFFICULT_WORDS = (
    "النهارده",
    "دلوقتي",
    "إزاي",
    "عشان",
    "بنستخدم",
    "هنشوف",
    "بيحصل",
    "محتاجين",
    "الفكرة",
    "الطريقة",
    "تقريبًا",
    "بالتالي",
    "النتيجة",
    "الذكاء الاصطناعي",
    "الشبكة العصبية",
    "معدل التعلم",
    "دالة الخطأ",
    "الانحدار التدريجي",
)

PRONUNCIATION_DIFFICULT_SCRIPT = (
    "كلمات لوحدها: "
    + ". ".join(PRONUNCIATION_DIFFICULT_WORDS)
    + ".\n\n"
    "جمل كاملة: النهارده هنشرح. دلوقتي نبدأ. إزاي نعرف؟ عشان نفهم. "
    "بنستخدم الكسر. هنشوف النتيجة. بيحصل إيه؟ محتاجين توضيح. الفكرة واضحة. "
    "الطريقة بسيطة. تقريبًا كده. بالتالي النتيجة. النتيجة النهائية."
)

PRONUNCIATION_DIMENSIONS: tuple[tuple[str, str], ...] = (
    ("dialect", "Egyptian dialect authenticity"),
    ("vowels", "Vowel accuracy (including النهارده / دلوقتي)"),
    ("consonants", "Consonant accuracy (ج، ق، ح، ع، ض، ط)"),
    ("stress", "Syllable stress and word rhythm"),
    ("naturalness", "Natural conversational delivery"),
    ("technical_terms", "Arabic technical-term pronunciation"),
    ("expressiveness", "Expressive but professional intonation"),
    ("pacing", "Teaching pace and pause quality"),
    ("consistency", "One consistent voice identity"),
    ("overall", "Overall teaching suitability"),
)

PRONUNCIATION_CANDIDATES: tuple[dict[str, str], ...] = (
    {
        "name": "edge-salma-baseline",
        "label": "Edge Salma — untouched baseline",
        "provider": "edge-tts",
        "voice": "ar-EG-SalmaNeural",
        "language": "ar-EG",
        "strategy": "single",
        "licensing": "Experimental; no documented commercial grant for Edge.",
    },
    {
        "name": "edge-salma-lexicon-safe",
        "label": "Edge Salma — safe Egyptian lexicon",
        "provider": "edge-tts",
        "voice": "ar-EG-SalmaNeural",
        "language": "ar-EG",
        "strategy": "lexicon",
        "licensing": "Experimental; no documented commercial grant for Edge.",
    },
    {
        "name": "edge-salma-lexicon-extended",
        "label": "Edge Salma — extended Egyptian lexicon",
        "provider": "edge-tts",
        "voice": "ar-EG-SalmaNeural",
        "language": "ar-EG",
        "strategy": "lexicon_extended",
        "licensing": "Experimental; no documented commercial grant for Edge.",
    },
    {
        "name": "edge-salma-lexicon-diacritized",
        "label": "Edge Salma — lexicon with layered diacritics",
        "provider": "edge-tts",
        "voice": "ar-EG-SalmaNeural",
        "language": "ar-EG",
        "strategy": "lexicon_diacritized",
        "licensing": "Experimental; no documented commercial grant for Edge.",
    },
    {
        "name": "edge-salma-lexicon-tamarbuta",
        "label": "Edge Salma — lexicon with النهاردة spelling",
        "provider": "edge-tts",
        "voice": "ar-EG-SalmaNeural",
        "language": "ar-EG",
        "strategy": "lexicon_tamarbuta",
        "licensing": "Experimental; no documented commercial grant for Edge.",
    },
    {
        "name": "edge-shakir-lexicon-safe",
        "label": "Edge Shakir — safe Egyptian lexicon",
        "provider": "edge-tts",
        "voice": "ar-EG-ShakirNeural",
        "language": "ar-EG",
        "strategy": "lexicon",
        "licensing": "Experimental; no documented commercial grant for Edge.",
    },
    {
        "name": "azure-salma-lexicon",
        "label": "Azure Salma — same voice, IPA/alias lexicon",
        "provider": "azure_speech",
        "voice": "ar-EG-SalmaNeural",
        "language": "ar-EG",
        "strategy": "azure_same_voice_lexicon",
        "licensing": "Licensed Azure AI Speech; $15/1M neural characters, 0.5M free/month.",
    },
)


def pronunciation_script_sha256() -> str:
    return hashlib.sha256(PRONUNCIATION_SCRIPT.encode("utf-8")).hexdigest()


def pronunciation_difficult_sha256() -> str:
    return hashlib.sha256(PRONUNCIATION_DIFFICULT_SCRIPT.encode("utf-8")).hexdigest()


def validate_pronunciation_report(report: dict) -> list[str]:
    issues: list[str] = []
    if report.get("script") != PRONUNCIATION_SCRIPT:
        issues.append("script does not match the fixed benchmark text")
    if report.get("script_sha256") != pronunciation_script_sha256():
        issues.append("script hash mismatch")
    expected = [item["name"] for item in PRONUNCIATION_CANDIDATES]
    actual = [item.get("name") for item in report.get("candidates") or []]
    if actual != expected:
        issues.append(f"candidate order mismatch: {actual!r}")
    for item in report.get("candidates") or []:
        if item.get("status") == "generated":
            if not item.get("audio_file"):
                issues.append(f"{item.get('name')}: missing audio_file")
            if not item.get("difficult_audio_file"):
                issues.append(f"{item.get('name')}: missing difficult audio")
            if item.get("script_sha256") != pronunciation_script_sha256():
                issues.append(f"{item.get('name')}: script hash mismatch")
            if item.get("visible_sha256") != pronunciation_script_sha256():
                issues.append(f"{item.get('name')}: visible text changed")
            if not item.get("speech_text_sha256"):
                issues.append(f"{item.get('name')}: missing speech hash")
        if item.get("status") == "BLOCKED" and not item.get("reason"):
            issues.append(f"{item.get('name')}: blocked without reason")
    if report.get("winner") is not None:
        issues.append("winner must be null before human review")
    return issues


__all__ = [
    "MSA_LETTER_RISKS",
    "PRONUNCIATION_AUDIT_VERSION",
    "PRONUNCIATION_BENCHMARK_ID",
    "PRONUNCIATION_CANDIDATES",
    "PRONUNCIATION_DIFFICULT_SCRIPT",
    "PRONUNCIATION_DIFFICULT_WORDS",
    "PRONUNCIATION_DIMENSIONS",
    "PRONUNCIATION_SCRIPT",
    "PRONUNCIATION_SCRIPT_ID",
    "pronunciation_difficult_sha256",
    "pronunciation_script_sha256",
    "validate_pronunciation_report",
]
