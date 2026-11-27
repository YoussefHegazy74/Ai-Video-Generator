# Natural Narration Redesign — Engineering Report

**Date:** 2026-11-21  
**Branch:** `integration/full-team-integration`  
**HEAD:** `b99c481` (unchanged; no commits or pushes)  
**Scope:** spoken/visible narration separation, Egyptian terminology, conversational
scripting, delivery metadata, provider capabilities, fixed benchmark, and tests.

## 1. Architecture findings

The pipeline already separated planning from rendering, but not spoken narration
from visible narration:

- `ScriptAgent` produced `SceneScript` segments with one `text` field.
- `SceneRuntimeAdapter` flattened those segments into `SceneSpec.narration`.
- `DeterministicWhiteboardProvider.generate()` sent that same text to TTS after
  mathematical normalization.
- Whiteboard labels came from `WhiteboardPlan` and the visual plan, but the
  canonical English technical term was not stored separately from the spoken
  Arabic form.
- `SingleVoicePronunciationNarrator` could apply speech-only phonetic forms, but
  a known English term still reached the Arabic voice unchanged by default.
- Delivery intent, pause hints, emphasis hints, and pronunciation metadata did
  not exist in the contract, so providers had no structured signal to preserve.
- The evaluation page was reusable, but no benchmark exercised the new
  terminology speech plan.

The important distinction is now explicit:

1. **Canonical educational text** — `NarrationSegment.text` / `SceneSpec.narration`.
2. **Visible text** — `NarrationSegment.visual_text` / `SceneSpec.narration_segments[*].visual_text`.
3. **Spoken text** — `NarrationSegment.speech_text` / `SceneSpec.speech_narration`.
4. **Provider SSML or phonetic input** — built only inside the provider adapter.

## 2. Implemented data model

`NarrationSegment` (backward-compatible; all new fields optional) now supports:

| Field | Purpose |
|---|---|
| `segment_id` | Stable timing/anchoring identity (already existed). |
| `text` | Canonical educational wording. |
| `speech_text` | Optional reviewed provider input. |
| `visual_text` | Optional visible wording, e.g. the canonical English term. |
| `delivery_intent` | `explain`, `emphasize`, `question`, `reassure`, `example`, `contrast`, `conclude`. |
| `pause_hints` | Text-anchored `after_text`, `duration_ms`, `kind`. |
| `emphasis_hints` | Exact words or short phrases to emphasize. |
| `pronunciation_hints` | Provider-independent `term`, `spoken`, `ipa`, `language`. |
| `estimated_duration_seconds` | Existing planning estimate. |

`SceneSpec` now carries `speech_narration`, `narration_segments`, and
`narration_segments[*].terminology_source`. Legacy scenes and manifests load with
empty metadata and fall back to `narration`.

Schema versions:

- `SCENE_SCRIPT_SCHEMA_VERSION = "1.1"` for new scripts.
- `"1.0"` remains accepted for old jobs and provider responses.
- Provider JSON Schema accepts both versions and exposes the new optional
  fields.
- `NARRATION_MODEL_VERSION = "structured_narration_v1"`.
- `NARRATION_METADATA_VERSION = "delivery_metadata_v1"`.

Backward-compatibility rules:

- Old payloads with only `text` are valid.
- Old `SceneSpec` manifests have no speech metadata; the renderer derives a
  terminology plan deterministically at synthesis time.
- Audio cache keys now include the speech hash, segment metadata, narration
  model version, terminology version, speech-text version, and delivery
  metadata version.

## 3. Arabic terminology strategy

Module: `integrations/terminology.py` (`ARABIC_TERMINOLOGY_VERSION =
"arabic_terminology_v1"`).

The mechanism is a curated, versioned terminology glossary, not a general
translator:

- Complete-term matching, longest term first.
- English canonical -> Arabic spoken mapping, with plural forms.
- Only applies to `ar-EG`; English narration is never mapped.
- Skips fenced code, inline code, LaTeX, URLs, emails, identifiers, function
  calls, and simple equations such as `Learning Rate = 0.01`.
- Removes a redundant Arabic article before a mapped term:
  `الـ Neural Network` -> `الشبكة العصبية`; `والـ API` -> `وواجهة برمجة التطبيقات`.
- Records every replacement with term, Arabic form, and character span.
- An explicit `speech_text` always wins and is marked `source="explicit"`.
- Unknown English terms are left unchanged rather than guessed.

Examples verified by tests:

| Canonical | Spoken Arabic |
|---|---|
| Neural Network | الشبكة العصبية |
| Machine Learning | تعلّم الآلة |
| Deep Learning | التعلّم العميق |
| Gradient Descent | الانحدار التدريجي |
| Loss Function | دالة الخطأ |
| Weights and Bias | الأوزان والانحياز |
| Convolution | عملية الالتفاف |
| Embedding | التمثيل المتجهي |
| Token | التوكن |
| API | واجهة برمجة التطبيقات |
| JSON | جيسون |

This is a product-reviewed mapping. It is not claimed to be complete; new terms
must be added with review and regression examples.

## 4. Script generation changes

`SCRIPT_PROMPT_VERSION = "1.5.1"`.

The Script Agent now receives:

- Curated `English canonical -> Arabic spoken` pairs found in the source.
- Instructions to speak the Arabic term and preserve the English term in
  `visual_text` on first use.
- Explicit protection for code, identifiers, equations, API names, and proper
  technical names.
- Instructions for `delivery_intent`, `pause_hints`, `emphasis_hints`, and
  `pronunciation_hints`.
- The existing natural Egyptian rules, MSA/calque prohibitions, sentence-length
  limits, and repeated-opening checks.

Validation now:

- Runs naturalness checks on `spoken_narration`, so an English canonical term
  does not create a false "excessive English" warning when the spoken form is
  Arabic.
- Warns when a pause hint, emphasis hint, or pronunciation term is not present
  in the segment.
- Preserves the existing word-budget and source-provenance checks.
- Compaction removes only complete trailing sentences and drops stale
  `speech_text`, `visual_text`, and hints that referred to removed sentences.

## 4.1 Egyptian pronunciation lexicon

The pronunciation follow-up adds `egyptian_lexicon_v1` and
`egyptian_speech_v2`. The default production strategy is now `lexicon` (safe):

- Safe mode applies only `confirmed_human` and `reference_verified` entries.
- `النهارده` is confirmed human-reported and maps to `إنَّهَارْدَة`.
- `دلوقتي`, `إزاي`, `عشان`, and `الفكرة` are reference-verified.
- Suspected entries for `الطريقة`, `النتيجة`, `محتاجين`, and others are
  available only in `lexicon_extended` for A/B listening.
- Code, LaTeX, URLs, identifiers, and equations remain protected.
- The visible text is never modified.

The new benchmark is
`artifacts/audio_quality/egyptian-pronunciation-v2/`. Full details and the
human-listening instructions are in
`docs/egyptian_pronunciation_quality_report.md`.

## 5. Provider capabilities and delivery intent

| Provider | Arabic Egyptian | Same voice | Expressive styles | Pronunciation control | Status |
|---|---|---|---|---|---|
| Edge `ar-EG-SalmaNeural` / `ShakirNeural` | Native Egyptian | Yes | No documented style API | Speech-only text substitution | Experimental; no documented commercial grant |
| Azure `ar-EG-SalmaNeural` / `ShakirNeural` | Native Egyptian | Yes | Microsoft's published language-support table lists no speaking-style support for these `ar-EG` neural voices | SSML `<sub>` / `<phoneme>` implemented | Licensed path; real audio **BLOCKED_CONFIGURATION** |
| Azure multilingual Ava/Emma | `ar-EG` via `xml:lang` | Yes | Not verified for Arabic | `<lang>` spans | Not default; no credentials |
| ElevenLabs | Arabic supported; Egyptian voices are community/clone-based, no documented `ar-EG` TTS locale | One selected voice | Voice settings/emotion controls exist, but Egyptian Arabic behavior is unverified | Pronunciation dictionaries/clones, not implemented here | **NOT INTEGRATED / BLOCKED_CONFIGURATION** |
| Google Cloud | `ar-XA` MSA, no Egyptian locale | Yes | No Egyptian style | — | Rejected for Egyptian |
| Amazon Polly | Arabic voices, no verified Egyptian locale | Yes | Limited | — | Not integrated |
| Piper `ar_JO-kareem` | Jordanian/MSA | Yes | No | — | Fallback only, not Egyptian |
| Kokoro | No Egyptian Arabic voice | Yes | No | — | English only |

Official references checked:

- Microsoft language support: https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support
- Microsoft SSML pronunciation: https://learn.microsoft.com/en-us/azure/ai-services/speech-service/speech-synthesis-markup-pronunciation
- ElevenLabs Arabic TTS: https://elevenlabs.io/text-to-speech/arabic

Delivery intent is preserved as metadata in `SceneSpec` and scene manifests.
No provider is credited with expressive-style support that was not verified.
The deterministic renderer records `"delivery_intent_support":
"metadata_only"`. Azure currently receives rate-only `<prosody>` for the calmer
pace; it does not receive an unverified emotional style.

## 6. Provider-independent pace

New module: `integrations/narration_pace.py` (`narration_pace_v1`).

- Default speech-rate factor `0.95` = 5% slower (duration increases ~5.26%).
- Independent `ar-EG` and `en` overrides.
- Edge/Azure: `rate="-5%"`; Kokoro: `speed=0.95`; Piper:
  `length_scale=1.052632`.
- Unsupported providers return no effective value; no FFmpeg time-stretching.
- Cache identity includes the exact factor and version.
- Settings: `narration_pace_factor`, `narration_pace_factor_ar`,
  `narration_pace_factor_en`; environment overrides
  `AIVG_TTS_NARRATION_PACE_FACTOR*`.

The configured baseline rate is composed with the pace factor rather than
silently discarded.

## 7. Benchmark dataset and audio

Benchmark ID: `natural-narration-redesign-v1`  
Canonical script SHA-256:
`5411a8b60d597834665646befa9aee0dd6cbd694711bf3fc1fee98a26b970c68`  
Directory: `artifacts/audio_quality/natural-narration-redesign-v1/`

The fixed script contains an introduction, technical explanation, long
sentences, questions/answers, transitions, a worked fraction example,
terminology, proper names, acronyms, and a conclusion. It includes the mandatory
Egyptian forms `خلينا نفهم`, `خلينا نبدأ`, `هنشوف`, `بنستخدم`, `بيحصل`, `إزاي`,
`عشان`, and `مش` in the dedicated difficult-phrase sample.

| Candidate | Transform | Voice | Duration | Status |
|---|---|---|---:|---|
| Edge Salma canonical | none | ar-EG-SalmaNeural | 157.49 s | generated |
| Edge Salma terminology | Arabic terminology | ar-EG-SalmaNeural | 164.75 s | generated |
| Edge Shakir terminology | Arabic terminology | ar-EG-ShakirNeural | 143.81 s | generated |
| Edge Salma terminology + phonetic | terminology + Egyptian speech layer | ar-EG-SalmaNeural | 164.14 s | generated |
| Azure Salma terminology + IPA | terminology + same-voice phoneme SSML | ar-EG-SalmaNeural | — | **BLOCKED** |

Every generated candidate has:

- The canonical visible script hash.
- Its exact speech text and SHA-256 in `report.json`.
- A main WAV and a dedicated difficult-phrase WAV.
- Duration, silence ratio, maximum pause, RMS, peak, clipping, and decode
  status.

The terminology candidates contain no remaining known glossary terms in the
spoken text. The canonical candidate is the control and still contains them.

The first benchmark attempt generated valid Edge audio but stopped on an Azure
strategy bug. The partial directory was preserved during debugging, the valid
WAVs were reused with `--resume`, and no audio was needlessly regenerated. The
final directory contains the complete report and evaluation page.

## 8. Human evaluation

Page: `artifacts/audio_quality/natural-narration-redesign-v1/index.html`  
Screenshot: `artifacts/audio_quality/natural-narration-redesign-v1/evaluation-page.png`

Serve locally:

```bash
cd artifacts/audio_quality/natural-narration-redesign-v1
python -m http.server 8766
# http://127.0.0.1:8766/
```

Browser smoke test:

- Title loaded correctly.
- 5 candidate cards.
- 8 playable audio elements (4 main + 4 difficult phrase).
- 5 rating forms.
- 1 BLOCKED Azure card with a reason.
- PENDING notice visible.
- Zero console errors or warnings.

**Human listening status: PENDING.** No winner is selected and no production
voice is approved. Automated metrics do not establish naturalness or correct
pronunciation.

## 8.1 End-to-end integration sample

A fresh chaptered Arabic 5-minute sample was generated with the new pipeline at
1280×720/24 fps:

- Job: `visual-polish-ar-5min-v1-20261121`
- Video: `artifacts/jobs/visual-polish-ar-5min-v1-20261121/final/final.mp4`
- Duration: 309.536 s for a 300 s request (+9.536 s; duration pass).
- 5 chapters / 15 scenes; all scenes report narrator
  `single_voice_pronunciation`.
- Audio: 25.5% silence, 1.28 s maximum pause, −19.25 dBFS RMS, −1.51 dBFS peak.
- Full FFmpeg decode clean; visual verifier pass; no footer/progress overlay.
- Narration manifests record `structured_narration_v1`,
  `arabic_terminology_v1`, and `delivery_intent_support=metadata_only`.

A matching English 5-minute sample was also generated:

- Job: `visual-polish-en-5min-v1-20261121`
- Video: `artifacts/jobs/visual-polish-en-5min-v1-20261121/final/final.mp4`
- Duration: 293.837 s for a 300 s request (−6.163 s; duration pass).
- 5 chapters / 15 scenes; 23.8% silence, 0.72 s maximum pause, −18.19 dBFS RMS.
- Full decode and visual verifier pass.

This proves integration and single-voice continuity. It does not prove Egyptian
naturalness or English pronunciation; those remain PENDING human listening.

## 9. Tests

New or updated tests:

- Legacy segment defaults and `SceneScript` 1.0/1.1 compatibility.
- Structured segment round-trip.
- Arabic terminology examples, article handling, and protected code/math.
- English narration unchanged.
- Explicit speech-text precedence.
- Runtime adapter speech/visual/delivery propagation.
- Compaction metadata cleanup.
- Prompt and JSON-schema fields.
- Narrator cache-version identity.
- Azure same-voice pace and phoneme SSML.
- Pacing policy and provider mappings.

Commands:

```bash
PYTHONPATH=src .venv/bin/python -m pytest -q tests/unit/test_narration_redesign.py
PYTHONPATH=src .venv/bin/python -m pytest -q tests/unit/test_narration_pace.py
PYTHONPATH=src .venv/bin/python -m pytest -q
```

Final integrated suite: **854 passed, 3 dependency-deprecation warnings**.
`compileall`, JavaScript syntax checks, and `git diff --check` pass.

## 10. Status separation

### Implemented and tested

- Structured narration contract.
- Arabic terminology planner with protected spans.
- Prompt/schema/validation changes.
- Speech-only cache-version propagation.
- Delivery metadata preservation.
- Provider-independent pace.
- Azure same-voice SSML with pace, alias, and IPA branches (unit-tested).
- Fixed benchmark and evaluation page.

### Implemented but not live-tested

- Azure same-voice SSML against the live Azure service.
- Azure speaking-style behavior for Arabic (not assumed).
- ElevenLabs Egyptian voice behavior (not integrated).
- Delivery-intent-driven prosody beyond rate (not simulated).

### Blocked by credentials

- Real Azure audio and phoneme/alias validation:
  `AZURE_SPEECH_KEY` and `AZURE_SPEECH_REGION` are absent.
- ElevenLabs: no API key, no account changes made, not integrated.

### Requires human listening

- Egyptian dialect authenticity.
- English technical pronunciation.
- `خلينا نفهم` vowel quality.
- Mid-sentence transitions and long-lesson comfort.
- Final production voice selection.

### Not implemented

- Automatic provider-side emotion/style mapping for Arabic.
- A trained Egyptian acoustic model.
- ASR-based pronunciation scoring as an authority.
- Commercial licensing approval for Edge.

## 11. Current limitations

- The terminology glossary is curated and finite. New terms require review.
- Explicit `speech_text` from an LLM is trusted only after structural checks; it
  is not semantically verified against the source.
- English technical pronunciation still depends on the chosen voice and remains
  unverified without listening.
- The 5% pace change is applied at the provider; script word-budget constants
  remain at the previous measured rate, so final duration is rebalanced from
  measured audio rather than predicted exactly.
- No human reviewer has completed the rating page.

## 12. Recommended next step

1. A human reviewer listens to the four generated candidates, starting with
   Salma terminology and Salma terminology + phonetic, and records the mandatory
   `خلينا نفهم` judgement.
2. Configure Azure Speech credentials and run the same fixed script for the
   same-voice phoneme/alias candidates.
3. Only then choose a production voice. Until then, keep the single-voice
   default and keep Edge labeled experimental.
