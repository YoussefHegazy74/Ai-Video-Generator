# Final Bilingual TTS Evaluation — Arabic Egyptian vs English

**Date:** 2026-11-21  
**Branch:** `integration/full-team-integration`  
**HEAD:** `b99c481` (unchanged; no commits or pushes)  
**Arabic page:** `artifacts/audio_quality/egyptian-tts-next-generation-v1/index.html`  
**English verification:** `artifacts/audio_quality/english-path-v1/`

## 1. Decision summary

- **English mode: PASS.** Kokoro produced English-only speech; Whisper
  transcribed the sample exactly with English probability 1.0. No Arabic
  provider was invoked.
- **Arabic mode: NO PRODUCTION APPROVAL.** KemeTone is the first candidate with
  a complete, intelligible Egyptian core sample, but human listening is PENDING
  and the model needs diacritized input and Arabic-only/number normalization.
- **Best short hosted sample:** Masri Higgs V3 (`noselleel`, slower pace) matched
  the short script closely in ASR; full-script generation is BLOCKED_QUOTA.
- **No production narrator, dictionary, renderer, or English provider was
  changed.** No 30-minute video was generated.

## 2. Arabic candidate results

| Candidate | Audio generated | Full script | Result | Reason |
|---|---|---|---|---|
| **KemeTone** | Yes, 23.95 s | Yes | **PASS_TECHNICAL / HUMAN_PENDING** | Egyptian G2P, Apache-2.0, CPU RTF ≈ 0.61; ASR approximate; vowel/final-form risks |
| **Masri Higgs V3** | Yes, 4.72 s short | No | **SHORT_PASS / FULL_BLOCKED** | ASR matched short script; ZeroGPU quota blocked full script |
| **Lahgtna Chatterbox** | Yes, 4.08 s short | No | **SHORT_WEAK / FULL_BLOCKED** | ASR read “الآن”/“دلوقتي” poorly; quota blocked full script |
| **NAMAA** | Yes, 19.54 s | Yes | **FAIL_FOR_TEACHING** | Too fast (RTF 10.6 on CPU), peak 0.0 dBFS with clipping, ASR substitutions |
| **Edge Salma** | Yes, 35.0 s | Yes | **FAIL_FOR_PRONUNCIATION** | ASR substitutions; MSA letter-to-sound leakage; licensing unresolved |
| **VoiceTut** | Short smoke | No | **FULL_BLOCKED** | Hosted Space error; local CPU RTF ≈ 88–97 |
| **Habibi-TTS** | No | No | **BLOCKED_RUNTIME** | Hosted API returned error/no audio, with and without reference |
| **SM-TTS-V1 / sherine** | No | No | **BLOCKED_CONFIGURATION** | No public endpoint/docs/credentials |
| **Hag Shalaby 0.2B** | No | No | **NOT_RUN** | No hosted endpoint; local F5 not run |
| **EGTTS V0.1** | No | No | **BLOCKED_RUNTIME** | Hosted Space error; local XTTS not run |
| **Egyptian Qwen3-TTS 1.7B** | No | No | **BLOCKED_RESOURCE** | No hosted endpoint; 4 GB GPU |
| **Chatterbox fine-tune** | No | No | **BLOCKED_HOSTED** | Demo BUILD_ERROR |

`PASS_TECHNICAL` means: valid audio, contains connected speech, ASR recognizes
substantial content, and the model is technically usable. It does **not** mean
pronunciation or naturalness is accepted.

## 3. Fixed Arabic benchmark

Core script SHA-256:
`011aa4555d860dbeaf4ab2a82b415232bec9189da8db26c68f96b4bf7d8a63a6`

| Candidate | Duration | Wall | RTF | Silence | Max pause | RMS | Peak |
|---|---:|---:|---:|---:|---:|---:|---:|
| Edge Salma | 35.00 s | 13.6 s | 0.389 | 29.0% | 1.12 s | −22.33 dBFS | −4.98 dBFS |
| NAMAA | 19.54 s | 207.2 s | 10.604 | 13.5% | 0.30 s | −17.88 dBFS | 0.0 dBFS |
| KemeTone | 23.95 s | 14.64 s | 0.611 | 1.0% | 0.24 s | −25.51 dBFS | −8.92 dBFS |

Paths:

- `artifacts/audio_quality/egyptian-tts-next-generation-v1/edge-salma-core.wav`
  — SHA-256 `1eb3f2bd561cc06c2d6733a7f1d0f596abc69ed3583f121f3e54a98dee2ddf48`
- `.../namaa-core.wav` — SHA-256
  `8f7106999bd7b61ccd9a1deaeb049edc3a0bb458a3cb35973834d7edc2981174`
- `.../kemetone-core.wav` — SHA-256
  `d3b83441f3f32d5e82c9672944fdf9f2234618d8a853e3dfd023156e6b1092b9`

### KemeTone root cause found during verification

The first KemeTone generation produced a valid WAV with the correct duration but
noise-like audio. The checkpoint stores weight-normalization tensors as
`parametrizations.weight.original0/1`, while the current Kokoro runtime expects
`weight_g/weight_v`. Without remapping, most decoder weights were left
unloaded, producing noise. Remapping those keys restored intelligible speech.

This is an evaluation-only workaround; any production KemeTone adapter must
either remap the checkpoint or pin a compatible runtime.

### ASR diagnostics (supporting, not authority)

`faster-whisper small`, Arabic:

- Edge: intelligible but substitutions (`أنها أرضها` for `النهارده`, `عشين`
  for `عشان`).
- NAMAA: intelligible but substitutions (`سنشرح` for `هنشرح`, `بلزء` for
  `جزء`, `المكان` for `المقام`).
- KemeTone corrected: approximately
  “النهارضة هنشرح فكرة الكسور بهدوء ... الكل لازم يتاسم لأجزاء متساوية ...
  بنستخدم البسط والمقام ...”.
  This confirms connected speech, but likely errors on `النهارده`, `يتقسم`, and
  `البسط` remain.
- KemeTone mixed-script diagnostic dropped `Neural Network`, `API`, and `JSON`
  and mangled `3/4 = 0.75`.

ASR is used only to catch silence, noise, and gross word loss. It is not a
pronunciation judge.

## 4. English path verification

- Provider: Kokoro `af_heart` via the existing English-only `AutoNarrator`.
- Sample: `artifacts/audio_quality/english-path-v1/english-narration.wav`
- Duration: 7.491 s, 24 kHz mono.
- SHA-256: `da2740edeafa25a08474df3360391aa6cacf7452073e9c8c2f1bc967eb5d1507`
- ASR: English language probability 1.0; transcript exactly matches the input:
  “Today, we will learn how fractions represent equal parts of a whole. A
  fraction has a numerator and a denominator.”
- The Arabic provider was not invoked. The factory selects Kokoro/Piper for
  `en` and the Arabic branch only for `ar-EG`.

## 5. Human evaluation page

```bash
cd artifacts/audio_quality/egyptian-tts-next-generation-v1
python -m http.server 8769
# main:  http://127.0.0.1:8769/
# smoke: http://127.0.0.1:8769/diagnostics/
```

Main page:

- Three full core-script candidates: Edge, NAMAA, KemeTone.
- 12 candidate cards total; 9 explicit BLOCKED cards.
- 3 audio players, 10 rating dimensions, incorrect-word field, comments.
- No automatic winner.
- Browser smoke test: 12 cards, 3 audio players, 12 forms, zero console errors.

Short hosted smoke page:

- Lahgtna Egyptian short sample.
- Masri Higgs short sample.
- VoiceTut Ahmed short sample.
- Clearly labeled **NOT the fixed full-script benchmark**.

## 6. What remains unverified

- No human has approved any Arabic voice.
- KemeTone’s `النهارده`, final vowels, and `البسط/يتقسم` pronunciation.
- Full-script Masri Higgs and Lahgtna (ZeroGPU quota).
- VoiceTut full script.
- Habibi-TTS, SM-TTS-V1, Hag Shalaby, EGTTS, Qwen3, Chatterbox.
- KemeTone’s production integration: it requires diacritized scripts and cannot
  read Latin/digits; the current script pipeline is not fully diacritized.
- KemeTone’s expressive range is conversational-neutral, with one voice.

## 7. Recommendation

1. **Listen to KemeTone first.** It is the only new full-script candidate with
   Egyptian G2P, Apache-2.0 licensing, and practical CPU inference.
2. **Listen to Masri Higgs short sample next.** Its ASR matched the short script
   most closely; retry full script when ZeroGPU quota resets or with a token.
3. **Do not approve NAMAA or Edge.** Both have demonstrated pronunciation/pace
   problems; NAMAA also clips.
4. **Do not use KemeTone in production yet.** The production path must first
   produce diacritized Egyptian text, verbalize numbers, and handle English
   terms without code-switching.
5. **Keep English mode unchanged.** It passed the English-only check.

## 8. Reproducible commands

English:

```bash
PYTHONPATH=src .venv/bin/python - <<'PY'
from pathlib import Path
from ai_video_generator.core.settings import load_settings
from ai_video_generator.integrations.provider_factory import build_narrator
s = load_settings(config_dir=Path('config'), project_root=Path.cwd())
n = build_narrator(s, 'en')
n.synthesize(
    'Today we will learn how fractions represent equal parts of a whole.',
    Path('/tmp/english.wav'), timeout_seconds=300,
)
PY
```

KemeTone (separate evaluation env; not a production dependency):

```bash
cd /var/tmp/kemetone-repo
HF_HOME=/var/tmp/hf-cache PYTHONPATH=/var/tmp/kemetone-repo \
  /var/tmp/keme-venv/bin/python example.py \
  "النَّهَارْدَه هَنشْرَح فِكْرَة الكُسُور بِهُدُوء." \
  /tmp/opencode/next-gen/kemetone.wav
```

The current KemeTone runtime needs the weight-norm key remap described above.

Assemble the comparison page:

```bash
PYTHONPATH=src:scripts .venv/bin/python \
  scripts/run_egyptian_tts_next_generation_benchmark.py
```

## 9. Tests and safety

- Full suite: **877 passed**, 3 dependency warnings.
- `compileall`, both benchmark JS files, and `git diff --check` pass.
- No production narrator default change.
- No dictionary or phonetic-spelling change.
- No renderer, synchronization, or English provider change.
- No 30-minute video.
- No commits, pushes, resets, cleans, rebases, or branch switches.
- No credentials in reports or HTML.

## 10. Changed files and artifacts

Key new files:

- `docs/final_bilingual_tts_evaluation.md`
- `docs/egyptian_tts_next_generation_evaluation.md`
- `artifacts/audio_quality/egyptian-tts-next-generation-v1/`
- `artifacts/audio_quality/english-path-v1/`
- `scripts/run_egyptian_tts_next_generation_benchmark.py`

The Arabic page and samples are evaluation artifacts, not a production
integration.
