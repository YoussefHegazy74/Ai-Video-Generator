"""Fixed benchmark for structured bilingual narration.

The benchmark deliberately uses one identical canonical script for every
candidate. Candidates differ only in the provider input transformation:

- canonical: the English technical terms are read as written;
- terminology: the same canonical text with curated Arabic spoken terms;
- phonetic: terminology plus the Egyptian speech-only vowel/phonetic layer.

No candidate changes the visible script, the voice identity, or the source
wording. Human listening remains the only authority on naturalness.
"""

from __future__ import annotations

import hashlib

NARRATION_REDESIGN_BENCHMARK_ID = "natural-narration-redesign-v1"
NARRATION_REDESIGN_SCRIPT_ID = "natural-narration-redesign-v1"

NARRATION_REDESIGN_SCRIPT = """
خلينا نفهم الفكرة بهدوء. النهارده هنشرح Neural Network وإزاي بتتعلم من
البيانات. في البداية عندنا المدخلات، وكل طبقة فيها Weights و Bias. لما
البيانات تدخل، بتحصل Activation Function، وبعد كده بنحسب Loss Function عشان
نعرف إحنا بعيدين عن الإجابة قد إيه.

عشان نحدّث الأوزان بنستخدم Gradient Descent و Backpropagation، والـ Learning
Rate بتحدد حجم الخطوة. لو الـ Learning Rate كبيرة أوي، التدريب ممكن يتقلب
وما يوصلش لحل مستقر. ولو صغيرة أوي، هياخد وقت طويل من غير ما نستفيد. عشان
كده بنجرب قيمة متوسطة ونراقب الـ Loss.

في الـ Machine Learning و Deep Learning، بنستخدم CNN مع Convolution و Kernel
و Feature Map، و LSTM مع السلاسل الزمنية. الـ API بترجع JSON، ومسار الـ ML
بيشتغل على batches. الـ Embedding والـ Token والـ Transformer والـ Attention
بقوا أساس الموديلات الحديثة.

تعالى نجرب مثال بسيط. عندنا كسر اسمه ثلاثة أرباع، يعني البسط 3 والمقام 4.
لو جمعنا 1/2 + 1/4 = 3/4، وده بيساوي 0.75. والنسبة بين 3 و 4 هي 3:4،
والنسبة المئوية حوالي 75%. والمقام ما ينفعش يكون صفر.

طيب، إزاي نتأكد إن الموديل بيتعلم صح؟ بنقارن الـ Loss على بيانات جديدة،
ونتابع Overfitting و Underfitting. لو التدريب حلو والاختبار وحش، غالباً فيه
Overfitting. ولو الاتنين وحشين، يمكن يكون Underfitting أو البيانات نفسها
مش كفاية.

خلينا نفهم النتيجة الأخيرة: الـ Learning Rate المناسبة، مع بيانات نظيفة،
بتخلي التدريب يتحسن خطوة بخطوة. مش المطلوب نحفظ كلام، المطلوب نفهم ليه كل
خطوة بتأثر على اللي بعدها. كده نكون خلصنا الفكرة، وجاهزين نطبقها على مثال
جديد.
""".strip()

NARRATION_REDESIGN_DIFFICULT_PHRASE = (
    "خلينا نفهم، خلينا نبدأ، هنشوف، بنستخدم، بيحصل، إزاي، عشان، مش. "
    "الـ Neural Network والـ Machine Learning والـ API والـ JSON."
)

NARRATION_REDESIGN_DIMENSIONS: tuple[tuple[str, str], ...] = (
    ("dialect", "Egyptian dialect authenticity"),
    ("conversational", "Natural conversational teaching style"),
    ("terminology", "Arabic terminology accuracy and clarity"),
    ("vowels", "Correct Egyptian vowel pronunciation"),
    ("english_handling", "English term handling without mid-sentence switching"),
    ("delivery", "Expressive but professional delivery"),
    ("rhythm", "Rhythm, pauses, and intonation"),
    ("voice_consistency", "One consistent voice identity"),
    ("comfort", "Listening comfort for a long lesson"),
    ("overall", "Overall teaching suitability"),
)

NARRATION_REDESIGN_CANDIDATES: tuple[dict[str, str], ...] = (
    {
        "name": "edge-salma-canonical",
        "label": "Edge Salma — canonical baseline",
        "provider": "edge-tts",
        "voice": "ar-EG-SalmaNeural",
        "language": "ar-EG",
        "strategy": "canonical_same_voice",
        "licensing": "Experimental; no documented commercial grant for Edge.",
    },
    {
        "name": "edge-salma-terminology",
        "label": "Edge Salma — Arabic terminology speech plan",
        "provider": "edge-tts",
        "voice": "ar-EG-SalmaNeural",
        "language": "ar-EG",
        "strategy": "terminology_same_voice",
        "licensing": "Experimental; no documented commercial grant for Edge.",
    },
    {
        "name": "edge-shakir-terminology",
        "label": "Edge Shakir — Arabic terminology speech plan",
        "provider": "edge-tts",
        "voice": "ar-EG-ShakirNeural",
        "language": "ar-EG",
        "strategy": "terminology_same_voice",
        "licensing": "Experimental; no documented commercial grant for Edge.",
    },
    {
        "name": "edge-salma-terminology-phonetic",
        "label": "Edge Salma — terminology + Egyptian speech layer",
        "provider": "edge-tts",
        "voice": "ar-EG-SalmaNeural",
        "language": "ar-EG",
        "strategy": "terminology_plus_egyptian_phonetic",
        "licensing": "Experimental; no documented commercial grant for Edge.",
    },
    {
        "name": "azure-salma-terminology-phoneme",
        "label": "Azure Salma — same-voice terminology + IPA phonemes",
        "provider": "azure_speech",
        "voice": "ar-EG-SalmaNeural",
        "language": "ar-EG",
        "strategy": "azure_same_voice_phoneme",
        "licensing": "Licensed Azure AI Speech; $15/1M neural characters, 0.5M free/month.",
    },
)


def narration_redesign_script_sha256() -> str:
    return hashlib.sha256(NARRATION_REDESIGN_SCRIPT.encode("utf-8")).hexdigest()


def validate_narration_redesign_report(report: dict) -> list[str]:
    issues: list[str] = []
    if report.get("script") != NARRATION_REDESIGN_SCRIPT:
        issues.append("script does not match the fixed benchmark text")
    if report.get("script_sha256") != narration_redesign_script_sha256():
        issues.append("script hash mismatch")
    expected = [item["name"] for item in NARRATION_REDESIGN_CANDIDATES]
    actual = [item.get("name") for item in report.get("candidates") or []]
    if actual != expected:
        issues.append(f"candidate order mismatch: {actual!r}")
    for item in report.get("candidates") or []:
        if item.get("status") == "generated":
            if not item.get("audio_file"):
                issues.append(f"{item.get('name')}: missing audio_file")
            if not item.get("difficult_audio_file"):
                issues.append(f"{item.get('name')}: missing difficult phrase")
            if item.get("script_sha256") != narration_redesign_script_sha256():
                issues.append(f"{item.get('name')}: script hash mismatch")
            if item.get("visible_sha256") != narration_redesign_script_sha256():
                issues.append(f"{item.get('name')}: visible text changed")
            if not item.get("speech_text_sha256"):
                issues.append(f"{item.get('name')}: missing speech hash")
        if item.get("status") == "BLOCKED" and not item.get("reason"):
            issues.append(f"{item.get('name')}: blocked without reason")
    if report.get("winner") is not None:
        issues.append("winner must be null before human review")
    return issues


__all__ = [
    "NARRATION_REDESIGN_BENCHMARK_ID",
    "NARRATION_REDESIGN_CANDIDATES",
    "NARRATION_REDESIGN_DIFFICULT_PHRASE",
    "NARRATION_REDESIGN_DIMENSIONS",
    "NARRATION_REDESIGN_SCRIPT",
    "NARRATION_REDESIGN_SCRIPT_ID",
    "narration_redesign_script_sha256",
    "validate_narration_redesign_report",
]
