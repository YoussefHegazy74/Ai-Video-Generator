"""Fixed same-voice Egyptian narration benchmark.

This benchmark deliberately excludes the Salma+Aria segmented strategy as a
recommended candidate. It compares same-voice baselines, speech-only phonetic
normalization, multilingual single-voice candidates, and blocked Azure
same-voice SSML strategies.
"""

from __future__ import annotations

import hashlib

NATURAL_EGYPTIAN_BENCHMARK_ID = "natural-egyptian-single-voice-v1"
NATURAL_EGYPTIAN_SCRIPT_ID = "natural-egyptian-single-voice-v1"

NATURAL_EGYPTIAN_SCRIPT = """
خلينا نفهم الفكرة بهدوء. عندنا Neural Network بتتعلم من البيانات، وكل طبقة
فيها Weights و Bias. لما البيانات تدخل، بتحصل Activation Function، وبعد كده
بنحسب Loss Function. عشان نحدّث الأوزان بنستخدم Gradient Descent و
Backpropagation، والـ Learning Rate بتحدد حجم الخطوة. لو الـ Learning Rate
كبيرة أوي التدريب ممكن يتقلب، ولو صغيرة أوي هياخد وقت طويل.

في الـ Machine Learning و Deep Learning، بنستخدم CNN مع Convolution و Kernel
و Feature Map، و LSTM مع السلاسل. الـ API بترجع JSON، والـ ML pipeline بتشتغل
على batches. الـ Embedding والـ Token والـ Transformer والـ Attention مهمين
في الموديلات الحديثة.

تعالى نجرب مثال: عندنا fraction اسمها ثلاثة أرباع، يعني numerator = 3
و denominator = 4. لو جمعنا 1/2 + 1/4 = 3/4، وده بيساوي 0.75. والـ ratio بين
3 و 4 هو 3:4، والـ percentage حوالي 75%. الـ denominator ما ينفعش يكون صفر.

طيب، هنشوف إزاي بنتأكد إن الموديل بيتعلم صح: بنقارن الـ Loss على بيانات جديدة،
ونتابع Overfitting و Underfitting. خلينا نفهم إن الـ Learning Rate المناسبة
بتخلي التدريب يتحسن خطوة بخطوة.
""".strip()

NATURAL_EGYPTIAN_DIFFICULT_PHRASE = (
    "خلينا نفهم الـ Neural Network و Machine Learning، والـ API والـ JSON."
)

NATURAL_EGYPTIAN_DIMENSIONS: tuple[tuple[str, str], ...] = (
    ("dialect", "Egyptian dialect authenticity"),
    ("conversational", "Natural conversational style"),
    ("vowels", "Correct Egyptian vowel pronunciation"),
    ("technical_english", "Correct English technical pronunciation"),
    ("transitions", "Natural Arabic-English transitions"),
    ("rhythm", "Rhythm and intonation"),
    ("voice_consistency", "Single voice consistency"),
    ("comfort", "Listening comfort"),
    ("overall", "Overall preference"),
)

NATURAL_EGYPTIAN_CANDIDATES: tuple[dict[str, str], ...] = (
    {
        "name": "edge-salma-single",
        "label": "Edge Salma — canonical single voice",
        "provider": "edge-tts",
        "voice": "ar-EG-SalmaNeural",
        "language": "ar-EG",
        "strategy": "same_voice_canonical",
        "licensing": "Experimental; no documented commercial grant for Edge.",
    },
    {
        "name": "edge-shakir-single",
        "label": "Edge Shakir — canonical single voice",
        "provider": "edge-tts",
        "voice": "ar-EG-ShakirNeural",
        "language": "ar-EG",
        "strategy": "same_voice_canonical",
        "licensing": "Experimental; no documented commercial grant for Edge.",
    },
    {
        "name": "edge-salma-phonetic",
        "label": "Edge Salma — speech-only phonetic",
        "provider": "edge-tts",
        "voice": "ar-EG-SalmaNeural",
        "language": "ar-EG",
        "strategy": "same_voice_speech_only_phonetic",
        "licensing": "Experimental; no documented commercial grant for Edge.",
    },
    {
        "name": "edge-shakir-phonetic",
        "label": "Edge Shakir — speech-only phonetic",
        "provider": "edge-tts",
        "voice": "ar-EG-ShakirNeural",
        "language": "ar-EG",
        "strategy": "same_voice_speech_only_phonetic",
        "licensing": "Experimental; no documented commercial grant for Edge.",
    },
    {
        "name": "edge-ava-multilingual",
        "label": "Edge Ava — single multilingual voice",
        "provider": "edge-tts",
        "voice": "en-US-AvaMultilingualNeural",
        "language": "ar-EG (auto-detect)",
        "strategy": "same_voice_multilingual",
        "licensing": "Experimental; no documented commercial grant for Edge.",
    },
    {
        "name": "edge-emma-multilingual",
        "label": "Edge Emma — single multilingual voice",
        "provider": "edge-tts",
        "voice": "en-US-EmmaMultilingualNeural",
        "language": "ar-EG (auto-detect)",
        "strategy": "same_voice_multilingual",
        "licensing": "Experimental; no documented commercial grant for Edge.",
    },
    {
        "name": "azure-salma-phoneme",
        "label": "Azure Salma — same-voice IPA phonemes",
        "provider": "azure_speech",
        "voice": "ar-EG-SalmaNeural",
        "language": "ar-EG",
        "strategy": "same_voice_ipa_phoneme",
        "licensing": "Licensed Azure AI Speech; $15/1M neural characters, 0.5M free/month.",
    },
    {
        "name": "azure-shakir-phoneme",
        "label": "Azure Shakir — same-voice IPA phonemes",
        "provider": "azure_speech",
        "voice": "ar-EG-ShakirNeural",
        "language": "ar-EG",
        "strategy": "same_voice_ipa_phoneme",
        "licensing": "Licensed Azure AI Speech; $15/1M neural characters, 0.5M free/month.",
    },
    {
        "name": "azure-salma-alias",
        "label": "Azure Salma — same-voice sub/alias lexicon",
        "provider": "azure_speech",
        "voice": "ar-EG-SalmaNeural",
        "language": "ar-EG",
        "strategy": "same_voice_alias_lexicon",
        "licensing": "Licensed Azure AI Speech; $15/1M neural characters, 0.5M free/month.",
    },
)


def natural_egyptian_script_sha256() -> str:
    return hashlib.sha256(NATURAL_EGYPTIAN_SCRIPT.encode("utf-8")).hexdigest()


def validate_natural_egyptian_report(report: dict) -> list[str]:
    issues: list[str] = []
    if report.get("script") != NATURAL_EGYPTIAN_SCRIPT:
        issues.append("script does not match the fixed benchmark text")
    if report.get("script_sha256") != natural_egyptian_script_sha256():
        issues.append("script hash mismatch")
    expected = [item["name"] for item in NATURAL_EGYPTIAN_CANDIDATES]
    actual = [item.get("name") for item in report.get("candidates") or []]
    if actual != expected:
        issues.append(f"candidate order mismatch: {actual!r}")
    for item in report.get("candidates") or []:
        if item.get("status") == "generated":
            if not item.get("audio_file"):
                issues.append(f"{item.get('name')}: missing audio_file")
            if not item.get("difficult_audio_file"):
                issues.append(f"{item.get('name')}: missing difficult phrase")
            if item.get("script_sha256") != natural_egyptian_script_sha256():
                issues.append(f"{item.get('name')}: script hash mismatch")
        if item.get("status") == "BLOCKED" and not item.get("reason"):
            issues.append(f"{item.get('name')}: blocked without reason")
    if report.get("winner") is not None:
        issues.append("winner must be null before human review")
    return issues


__all__ = [
    "NATURAL_EGYPTIAN_BENCHMARK_ID",
    "NATURAL_EGYPTIAN_CANDIDATES",
    "NATURAL_EGYPTIAN_DIFFICULT_PHRASE",
    "NATURAL_EGYPTIAN_DIMENSIONS",
    "NATURAL_EGYPTIAN_SCRIPT",
    "NATURAL_EGYPTIAN_SCRIPT_ID",
    "natural_egyptian_script_sha256",
    "validate_natural_egyptian_report",
]
