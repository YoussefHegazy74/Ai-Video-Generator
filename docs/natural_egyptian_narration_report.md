# Natural Egyptian Narration and Same-Voice Pronunciation Report

**Date:** 2026-11-21
**Status:** **HUMAN LISTENING PENDING — no production voice has been approved.**
**Benchmark:** `artifacts/audio_quality/natural-egyptian-single-voice-v1/`

## 1. Root causes

The previous narration problems were not one problem:

| Area | Finding |
|---|---|
| A. Written script | Prompts allowed MSA/calque phrasing and repetitive connectors; the linter only caught a few MSA markers. |
| B. Egyptian vowels | Edge input was canonical written Arabic; no speech-only vowel normalization existed. |
| C. English terms | The Arabic voice received canonical English strings. Arabic voices often approximate or mispronounce them. |
| D. Prosody/rhythm | Direct MP3 chunk concatenation preserved 1.0–1.6 s chunk-edge silence; this was fixed earlier with PCM trimming and a 140 ms pause. |
| E. Voice capability | Edge exposes only Salma and Shakir for `ar-EG`; neither accepts SSML phonemes or language spans. |
| F. SSML/phonemes | Azure supports SSML, but `ar-EG-SalmaNeural`/`ShakirNeural` are non-multilingual; Microsoft documents that non-multilingual voices do not support `<lang xml:lang>`. |
| G. Segment processing | Salma+Aria segmented synthesis changed speaker identity inside a sentence. It is explicitly excluded from the recommended candidates. |

## 2. Script-generation changes

- `SCRIPT_PROMPT_VERSION` is now `1.4.15`.
- The prompt requires conversational Egyptian wording such as “خلينا نفهم”,
  “هنشوف”, “بنستخدم”, “بيحصل”, “إزاي”, “عشان”, “مش” where natural.
- It forbids mechanical repeated “بص/طيب/خلينا” openings, filler, MSA/calques
  (“يجب أن”, “سوف نقوم”, “يتم”, “من خلال”, “في هذه الحالة”), and over-friendly
  or jokey register.
- It preserves technical terms, equations, and source meaning.
- The naturalness validator now flags repeated Egyptian connector openings,
  extended MSA/calque markers, long sentences, excessive English switching,
  and textbook English filler.
- Compaction no longer cuts a sentence with an ellipsis. A planning-only check
  (`artifacts/pdf_runs/natural-eg-script-test2-20261121/`) produced complete
  Egyptian sentences such as “الرقم اللي فوق هو البسط، بيعد الأجزاء المختارة،
  واللي تحت هو المقام، بيقول عدد الأجزاء المتساوية.”

## 3. Egyptian pronunciation layer

New `integrations/egyptian_speech.py` with version `egyptian_speech_v1`.

- Speech-only mapping; visible narration and whiteboard text are unchanged.
- Mandatory regression: `خلينا نفهم` → `خَلّينا نِفهم` for the phonetic strategy.
- Additional forms: `خلينا نبدأ`, `هنشوف`, `بنستخدم`, `بيحصل`, `إزاي`,
  `عشان`, `مش`.
- The mapping is a versioned hypothesis. Diacritics may or may not change Edge
  output; this must be confirmed by human listening.

## 4. English technical pronunciation strategies

### 4.1 Same-voice Edge speech-only phonetic

`technical_terms_v1` now includes an `arabic_phonetic` field for the requested
terms. Example speech-only forms:

- Neural Network → `نيورال نيتوورك`
- Machine Learning → `ماشين ليرنينج`
- Deep Learning → `ديب ليرنينج`
- Gradient Descent → `جراديانت ديسينت`
- Backpropagation → `باك بروباجيشن`
- Activation Function → `أكتيفيشن فانكشن`
- Learning Rate → `ليرنينج ريت`
- CNN → `سي إن إن`
- LSTM → `إل إس تي إم`
- API → `إيه بي آي`
- JSON → `جيسون`

This keeps one Edge voice. It is **not** claimed to sound like native English;
it is a controlled, reviewable experiment. It may sound like Arabic-accented
English, which can be acceptable for an Egyptian instructor, but only listening
can decide.

### 4.2 Azure same-voice SSML

`AzureSpeechNarrator` now supports:

- `same_voice_strategy="single"`: one voice, canonical text.
- `same_voice_strategy="phonetic"`: one voice with `<sub alias="...">` for
  English terms.
- `same_voice_strategy="phoneme"`: one voice with `<phoneme alphabet="ipa">`.
- `same_voice_strategy="multi_voice"`: historical multi-voice fallback, not a
  recommended candidate.

Azure Salma/Shakir are non-multilingual. Microsoft documents that
non-multilingual voices do not support `<lang xml:lang>`, so same-voice
language-span switching is not claimed. Phoneme/alias support must be tested
with real Azure credentials.

**Azure benchmark: BLOCKED.** Set `AZURE_SPEECH_KEY` and
`AZURE_SPEECH_REGION` to run it. No Azure audio or metrics are fabricated.

### 4.3 Single-voice multilingual Edge

Ava and Emma multilingual voices are included as same-voice candidates. Their
primary locale is `en-US`; Arabic may be MSA/English-accented rather than native
Egyptian. They are experiments, not approved defaults.

### 4.4 Other single-voice providers

- Azure multilingual Ava/Emma support `ar-EG` via SSML, but their primary
  locale is `en-US`; Arabic may carry a non-Egyptian accent. Real samples are
  BLOCKED on credentials.
- Google Cloud and Amazon Polly expose Arabic, but not a verified natural
  Egyptian locale; rejected as default.
- OpenAI and ElevenLabs do not expose a verified Egyptian Arabic locale; rejected.
- Piper `ar_JO-kareem` is Jordanian/MSA; rejected as an Egyptian substitute.

### 4.5 Rejected as default

- Salma + Aria segmented: speaker identity changes inside a sentence.
- Blind Arabic transliteration without review: rejected as unproven.
- Jordanian/MSA Piper: not Egyptian.

### 4.6 Structured narration and reviewed terminology

The 2026-11-21 redesign adds a speech-only terminology plan
(`arabic_terminology_v1`). Known English technical terms are replaced with
reviewed Arabic terms before synthesis, while the canonical and visible text
stay unchanged. The mapping is protected against rewriting code, LaTeX, URLs,
identifiers, function calls, and simple equations.

Examples:

- `Neural Network` -> `الشبكة العصبية`
- `Gradient Descent` -> `الانحدار التدريجي`
- `Loss Function` -> `دالة الخطأ`
- `Weights and Bias` -> `الأوزان والانحياز`
- `Embedding` -> `التمثيل المتجهي`
- `API` -> `واجهة برمجة التطبيقات`

`NarrationSegment` also carries `delivery_intent`, `pause_hints`,
`emphasis_hints`, and `pronunciation_hints`. Providers that cannot express a
delivery style preserve the metadata instead of simulating emotion. See
`docs/natural_narration_redesign_report.md`.

New fixed benchmark: `natural-narration-redesign-v1`, script SHA-256
`5411a8b60d597834665646befa9aee0dd6cbd694711bf3fc1fee98a26b970c68`.
Four Edge same-voice samples were generated; the Azure same-voice phoneme
candidate remains BLOCKED on credentials. Human listening is PENDING.

## 5. Integration

- New `SingleVoicePronunciationNarrator` wraps the existing narrator and applies
  speech-only normalization without changing speaker identity.
- Default setting changed from `segmented` to `single` so the product no longer
  switches voices by default.
- `phonetic` is opt-in for Edge experiments.
- `phoneme` is rejected for Edge with a clear error and reserved for Azure.
- Provider/model/voice/strategy/glossary/`egyptian_speech_v1` are all in cache
  identity.
- Chapter retry/resume behavior is unchanged.

## 6. Controlled benchmark

Fixed script ID: `natural-egyptian-single-voice-v1`  
Script SHA-256: `905d324e3028b22e064f657f0aff1ff602f8a8a62ad285c43e1e06935c27bbe7`  
Exact regression phrase: `خلينا نفهم`  
Fixed script contains conversational Egyptian, English terms, CNN/LSTM/API/
JSON, equations, numbers, and questions.

Candidates:

1. Edge Salma canonical single voice.
2. Edge Shakir canonical single voice.
3. Edge Salma speech-only phonetic.
4. Edge Shakir speech-only phonetic.
5. Edge Ava multilingual single voice.
6. Edge Emma multilingual single voice.
7. Azure Salma same-voice phoneme — BLOCKED.
8. Azure Shakir same-voice phoneme — BLOCKED.
9. Azure Salma same-voice alias — BLOCKED.

Salma+Aria segmented is intentionally excluded.

### Measured audio

`report.json` records duration, latency, silence, pause, RMS, peak, clipping,
decode, file size, SHA-256, and strategy.

| Candidate | Duration | Silence | Max pause | RMS | Peak | Latency | Status |
|---|---:|---:|---:|---:|---:|---:|---|
| Edge Salma canonical | 102.74 s | 25.5% | 1.16 s | −22.24 dB | −4.15 dB | 18.40 s | generated |
| Edge Shakir canonical | 87.26 s | 25.0% | 1.10 s | −20.57 dB | −4.11 dB | 40.07 s | generated |
| Edge Salma phonetic | 105.44 s | 25.6% | 1.12 s | −22.25 dB | −3.99 dB | 16.44 s | generated |
| Edge Shakir phonetic | 88.32 s | 24.3% | 1.10 s | −20.53 dB | −4.38 dB | 41.64 s | generated |
| Edge Ava multilingual | 83.76 s | 22.9% | 0.62 s | −22.19 dB | −1.88 dB | 42.36 s | generated |
| Edge Emma multilingual | 90.68 s | 18.7% | 0.58 s | −18.98 dB | −4.06 dB | 40.92 s | generated |
| Azure Salma phoneme | — | — | — | — | — | — | BLOCKED |
| Azure Shakir phoneme | — | — | — | — | — | — | BLOCKED |
| Azure Salma alias | — | — | — | — | — | — | BLOCKED |

## 7. Human evaluation

Open:

```bash
cd artifacts/audio_quality/natural-egyptian-single-voice-v1
python -m http.server 8765
# http://127.0.0.1:8765/
```

Page screenshot:
`artifacts/audio_quality/natural-egyptian-single-voice-v1/evaluation-page.png`.

The reused evaluation page provides the fixed script, main sample and a
dedicated difficult-phrase sample for every generated candidate, plus ratings for:

- Egyptian dialect authenticity;
- natural conversational style;
- correct Egyptian vowel pronunciation;
- English technical pronunciation;
- natural Arabic-English transitions;
- rhythm and intonation;
- single voice consistency;
- listening comfort;
- overall preference.

It includes comments, an unacceptable flag, and JSON export. It does not select
a winner.

**Human rating table: all cells PENDING.**

Browser smoke test: the page loaded with 12 playable audio elements (main and
difficult phrase), 9 rating forms, 3 blocked Azure cards, the `vowels` and
`voice_consistency` fields, zero console errors, and the explicit no-winner
text. This verifies the interface, not voice quality.

## 8. Licensing and cost

| Candidate | Licensing | Cost |
|---|---|---|
| Edge Salma/Shakir/Ava/Emma | No documented commercial grant for Edge | $0 API charge; commercial use unresolved |
| Azure Salma/Shakir | Azure AI Speech terms, commercial use supported | $15 per 1M neural characters; 0.5M free/month |
| Salma+Aria segmented | Edge caveat | Excluded from recommendation |

## 9. Long-form integration evidence

Fresh 30-minute videos use the current single-voice default for Arabic and the
existing Kokoro path for English:

- Arabic `longform-ar-30min-v2-20261121`: 1803.271 s, 30 chapters / 90 scenes,
  silence 25.7%, max pause 1.24 s, full decode clean.
- English `longform-en-30min-v5-20261121`: 1804.273 s, 30 chapters / 89 scenes,
  silence 23.4%, max pause 0.78 s, full decode clean.

These verify duration, chapter continuity, and single-voice Arabic output. They
do not replace human listening for pronunciation quality.

## 10. Tests

- Fixed script hash and exact regression phrase.
- Candidate order and no-Salma+Aria rule.
- Same-voice wrapper transforms only provider input.
- Azure same-voice SSML emits one `<voice>` and `<sub>`/`<phoneme>`.
- `خلينا نفهم` speech-only form.
- Neural Network/Machine Learning/Deep Learning/Backpropagation/Activation
  Function/Learning Rate/CNN/LSTM/API/JSON glossary coverage.
- Visible text preservation.
- Cache identity includes strategy/version.
- Structured narration contract and 1.0/1.1 compatibility.
- Arabic terminology examples, protected spans, and article handling.
- Delivery metadata and compaction cleanup.
- Narration-pace mappings and cache identity.
- Full pytest results are in the final integration response; compileall, JS
  syntax, `git diff --check`, and generated WAV decodes pass.

## 11. Limitations

- Human listening has not been performed; no pronunciation or naturalness
  claim is final.
- Azure same-voice phoneme/alias behavior is unverified without credentials.
- Non-multilingual Azure voices do not support `<lang>` spans.
- The phonetic Edge strategy is Arabic-accented by design and may be less clear
  than a licensed single-voice model.
- Ava/Emma may not sound native Egyptian.
- No production voice is selected.

## 12. Production recommendation

**None yet.** The only evidence-based production constraints are:

1. Do not use Salma+Aria segmented as the default.
2. Keep one voice identity per video.
3. Do not approve Edge for commercial use without resolving licensing.
4. Run the evaluation page and record human ratings before selecting a voice.
5. If Azure is licensed, test same-voice phoneme/alias on Salma and Shakir first.
