# Egyptian TTS Next-Generation Evaluation

**Date:** 2026-11-21  
**Branch:** `integration/full-team-integration`  
**HEAD:** `b99c481` (unchanged; no commits or pushes)  
**Benchmark:** `egyptian-tts-next-generation-v1`  
**Human listening:** **PENDING** — no production approval.

## 1. Executive summary

KemeTone is the first candidate that materially changes the technical picture:

- 82M parameters, **Apache-2.0**, CPU-capable.
- Egyptian G2P with explicit `ج→g`, `ق→ʔ`, `ث→t`, `ذ→z`, `ظ→zˤ` rules and
  learned-vocabulary exceptions.
- 24 kHz single female voice.
- Generated the same 65-word educational core script in **23.95 s** at CPU
  **RTF ≈ 0.46**.
- That is slower/calmer than NAMAA (19.54 s) and faster than Edge (35.0 s).
- It is **not** production-approved: it requires diacritized input, cannot
  handle Latin/digits, has one voice, and its G2P still shows questionable
  final-vowel and clitic behavior.

No candidate was accepted by a human listener. No production narrator was
changed.

## 2. Candidate matrix

| Candidate | Model / architecture | Real inference | Voice | License | Status |
|---|---|---|---|---|---|
| **KemeTone** | `Rabe3/kemetone`, Kokoro/StyleTTS2 82M | Local CPU; 317 MB weights | single female | **Apache-2.0** | **Full core sample generated** |
| **NAMAA** | `NAMAA-Space/NAMAA-Egyptian-TTS`, Chatterbox 0.5B | Hosted CPU duplicate | default female | **MIT** | Full core sample generated (baseline) |
| **Edge Salma** | `ar-EG-SalmaNeural` | Public Edge service | Salma | no documented commercial grant | Full core sample generated (baseline) |
| **VoiceTut** | `mohammedaly22/VoiceTut-TTS`, OmniVoice 0.6B | Hosted Space errors; local CPU very slow | Ahmed/Yasmin smoke | Apache-2.0 | **BLOCKED_RUNTIME** for full script |
| **Lahgtna Chatterbox** | `oddadmix/lahgtna-chatterbox-v1` | Hosted Space; short sample only | `eg` / default prompt | license to review | **BLOCKED_QUOTA** for full script |
| **Masri Higgs V3** | `momenrezk/masri-higgs-v3-egyptian-tts` | Hosted Space; short sample only | `noselleel` | license to review | **BLOCKED_QUOTA** for full script |
| **Habibi-TTS** | `SWivid/Habibi-TTS` | Hosted Space returned error/no audio | `EGY` | license to review | **BLOCKED_RUNTIME** |
| **SM-TTS-V1** | `SM-AI-MODELS / SM-TTS-V1`, voice `sherine` | No public endpoint/docs/credentials | sherine | unknown | **BLOCKED_CONFIGURATION** |
| **Hag Shalaby 0.2B** | F5-TTS / SILMA 0.2B | No hosted endpoint; local F5 not run | reference-conditioned | Apache-2.0 | **NOT RUN** |
| **EGTTS V0.1** | XTTS-v2 Egyptian fine-tune | Hosted CPU Space returned error; local XTTS not run | reference-conditioned | Coqui Public Model License | **BLOCKED_RUNTIME** |
| **Egyptian Qwen3-TTS 1.7B** | Qwen3-TTS 1.7B | No hosted endpoint; 4 GB GPU too small | egyptian_speaker | Apache-2.0 | **BLOCKED_RESOURCE** |
| **Egyptian Chatterbox fine-tune** | Chatterbox 0.5B | Demo `BUILD_ERROR` | single speaker | Apache-2.0 | **BLOCKED_HOSTED** |

### Exact model revisions

- KemeTone: `9d65fab8cd71bc31a248e53bd18fe94941753aa6` (2026-08-27).
- NAMAA: `bee585b6bc3a3180e257f57d5fd84fa14c31db83` (2026-03-04).
- VoiceTut: `b36bdf4416864d84f47ca77ce3decf34f6ab16cc` (2026-10-19).
- Hag Shalaby: `91ef27217bd8eed2e422d3982832ceed4063605b` (2026-10-03).
- EGTTS: `d3dfaac172564b33d2a2192102d52aa1e15fcfe6` (2025-03-13).
- Qwen3 Egyptian: `54e5e8ec75574aa8f139ecbd860f556cee9dd11f` (2026-03-10).
- Chatterbox fine-tune: `5c2176d2f05964b35b3646c342d74dd0eeef76e8`.

## 3. Fixed core benchmark

To keep the comparison fair, every full candidate reads the same **diacritized
Egyptian core script**:

```text
النَّهَارْدَه هَنشْرَح فِكْرَة الكُسُور بِهُدُوء.
دِلْوَقْتِي إِحْنَا مِحْتَاجِين نِفْهَم إِنَّ الكَسْر جُزْء مِن كُلّ،
وَإِنَّ الكُلّ لَازِم يِتْقَسِم لِأَجْزَاء مُتَسَاوْيَة.
عَشَان كِدَه بِنِسْتَخْدِم البَسْط وَالمَقَام.
تَعَالَى نِجَرِّب مِثَال: عَنْدِنَا تِلَاتَة أَرْبَاع.
إِزَّاي نِتْأَكَّد؟ بِنِقَارِن الكَسْر بِالعَدَد العَشْرِي.
فِي الذَّكَاء الاِصْطِنَاعِي، الشَّبَكَة العَصَبِيَّة بِتِتْعَلَّم مِن البَيَانَات،
وَبِنِسْتَخْدِم الطَّرِيقَة عَشَان النَّتِيجَة تِبْقَى وَاضْحَة.
```

Core script SHA-256:
`011aa4555d860dbeaf4ab2a82b415232bec9189da8db26c68f96b4bf7d8a63a6`.

### Measurements

| Candidate | Duration | Wall time | RTF | Silence | Max pause | RMS | Peak |
|---|---:|---:|---:|---:|---:|---:|---:|
| Edge Salma | 35.00 s | 13.6 s | 0.389 | 29.0% | 1.12 s | −22.33 dBFS | −4.98 dBFS |
| NAMAA | 19.54 s | 207.2 s | 10.604 | 13.5% | 0.30 s | −17.88 dBFS | −0.0 dBFS |
| KemeTone | 23.95 s | 14.64 s | 0.611 | 1.0% | 0.24 s | −25.51 dBFS | −8.92 dBFS |

NAMAA is almost twice as fast as Edge on the same script and has a small
clipping ratio (`3.4e-5`, 0.0034%). KemeTone is closer to a teachable pace but
has almost no long pauses; its internal sentence rhythm must be judged by
listening.

### Sample paths and hashes

- `artifacts/audio_quality/egyptian-tts-next-generation-v1/edge-salma-core.wav`
  — SHA-256 `1eb3f2bd561cc06c2d6733a7f1d0f596abc69ed3583f121f3e54a98dee2ddf48`
- `.../namaa-core.wav` — SHA-256 `8f7106999bd7b61ccd9a1deaeb049edc3a0bb458a3cb35973834d7edc2981174`
- `.../kemetone-core.wav` — SHA-256
  `d3b83441f3f32d5e82c9672944fdf9f2234618d8a853e3dfd023156e6b1092b9`
- `.../diagnostics/kemetone-mixed-diagnostic.wav` — SHA-256
  `d477fe944adb47e4f8d7ec17f5d2d466f77b3b9fc1462c61f77ab7530a8bf59a`
- `.../diagnostics/voicetut-ahmed-smoke.wav` — SHA-256
  `ea0226503771aa389727a7e0c15c1bf6c0970d3be8846341aaae1d73b91d51d9`

## 4. KemeTone findings

### What works

- The Egyptian G2P applies dialect consonants:
  - `دِلْوَقْتِي` → `dˈilwaʔtˌiː`
  - `مِحْتَاجِين` → `mˈiħtaːɡˌiːn` (`ج` → /g/)
  - `الطَّرِيقَة` → `ʔatːarˈiːʔat` (`ق` → /ʔ/)
  - `عَشَان` → `ʕˈaʃaːn`
  - `بِنِسْتَخْدِم` → `binistˈaχdim`
- CPU inference is practical: corrected RTF ≈ 0.61 in this environment.
- The initial local load produced noise because the checkpoint uses
  `parametrizations.weight.original0/1` while the current Kokoro runtime expects
  `weight_g/weight_v`. Remapping those keys restored intelligible speech; the
  benchmark uses the corrected load.
- Apache-2.0 weights.
- Single-pass long chunks up to the 510-token context; our core sample used two
  chunks with a 250 ms join.

### What is not solved

- **Diacritics are required for Egyptian vowels.** Undiacritized input produced
  MSA-flavored phonemes (`ʔannhˈaːrdh`, `dlˈuːʔtiː`) and must not be used as the
  production input.
- The G2P still emits questionable forms:
  - `النَّهَارْدَه` → `ʔannnˈahaːrdˌah` (triple n and final h),
  - `إِزَّاي` → `ʔˈizzaːˌi` (final y not realized as /j/ unless written
    `إِزَّايْ`),
  - `الفِكْرَة` → `ʔalfikrˌat` (ta-marbuta as /t/).
  These need human listening and possibly model-side fixes, not blind phonetic
  respelling.
- **Latin script, digits, and code-switched English are unsupported.** The
  mixed diagnostic produced:
  - dropped `Neural Network`, `API`, and `JSON`,
  - mangled `3/4 = 0.75`.
  It is therefore unsuitable for the current mixed Arabic/English scripts
  without a separate Arabic-only speech normalization and a number verbalizer.
- One female voice; no style prompts, cloning, or emotional range beyond
  conversational-neutral.
- The voice is modeled on a real person; disclosure and responsible-use rules
  apply.

KemeTone is the leading candidate for a **Arabic-only** educational narration
path, not yet for the full mixed-language product.

## 4.1 ASR verification (diagnostic only)

`faster-whisper small` (Arabic) was used only to check whether the audio
contains the intended speech, not to grade pronunciation.

- **Edge** was intelligible but contained many substitutions
  (`أنها أرضها` for `النهارده`, `عشين` for `عشان`, etc.).
- **NAMAA** was intelligible but had substitutions
  (`سنشرح` for `هنشرح`, `بلزء` for `جزء`, `المكان` for `المقام`).
- **KemeTone** after the key remap transcribed approximately:
  “النهارضة هنشرح فكرة الكسور بهدوء ... الكل لازم يتاسم لأجزاء متساوية ...
  بستخدام البسط والمقام ...”.
  This confirms intelligible connected speech, but ASR itself shows likely
  errors on `النهارده`, `يتقسم`, and `البسط`. Human listening is required.
- **KemeTone mixed** dropped `Neural Network`, `API`, and `JSON` and mangled
  `3/4 = 0.75`, confirming the documented Latin/digit limitation.

The ASR transcript is not authority: Egyptian dialect and TTS-specific names
cause recognition errors. It is used only to catch silence/noise/gross word loss.

## 5. Other candidates

### NAMAA

- Full core sample generated through the CPU duplicate of the public Space.
- 19.54 s, RTF ≈ 10.6 on CPU; too fast for teaching.
- Peak at 0.0 dBFS with 0.0034% clipping.
- Model card admits `ق` and number problems.
- MIT license; keep as baseline, not production.

### Lahgtna and Masri Higgs (short smoke only)

Both hosted Spaces generated a valid short sample for the first sentence, then
hit the anonymous ZeroGPU quota:

- Lahgtna `eg`: 4.08 s; ASR approximated “الآن سنشرح فكرة الكسور بهدوء...”
  (missed `النهارده` and `دلوقتي`), suggesting possible MSA/register leakage or
  ASR error.
- Masri Higgs `noselleel`, speed `متمهّل`: 4.72 s; ASR closely matched
  “النهاردة هنشرح فكرة الكسور بهدوء. دلوقتي احنا محتاجين نفهم.” This is the
  most promising short hosted sample, but it is only one sentence.
- Full scripts are **BLOCKED_QUOTA**; do not select from these smoke samples.

Short samples:
`artifacts/audio_quality/egyptian-tts-next-generation-v1/diagnostics/`
(`lahgtna-eg-smoke.wav`, `masri-higgs-smoke.wav`).

### Habibi-TTS

The hosted `chenxie95/Habibi-TTS` API returned `error/data:null` for both
Unified and Specialized Egyptian modes, with and without a reference audio
upload. No audio was produced. Status: **BLOCKED_RUNTIME**.

### VoiceTut

- Hosted Space produced one short smoke sample, then returned
  `event: error / data: null` for all full-script attempts.
- Local CPU loaded the model and produced both Ahmed and Yasmin smoke samples,
  but RTF ≈ 88–97; a full script would take hours.
- Full-script quality remains **unverified**.

### SM-TTS-V1 / `sherine`

- No public API documentation, endpoint, pricing, or credentials were found.
- The accessible `sm-ai.sa` site is a restaurant phone agent, not a documented
  TTS API.
- Required configuration: operator-provided base URL, request schema, API key,
  and voice ID `sherine`. Status: **BLOCKED_CONFIGURATION**. Do not treat a
  provider claim or demo as verified audio.

### Hag Shalaby 0.2B

- Apache-2.0 F5-TTS/SILMA fine-tune, reference-audio conditioned.
- No hosted endpoint found.
- Not run locally: another large checkpoint and reference-audio pipeline would
  be required; KemeTone already covered the CPU path in this pass.
- Status: **NOT RUN**.

### EGTTS V0.1

- XTTS-v2 Egyptian fine-tune, Coqui Public Model License (commercial terms need
  review).
- Hosted CPU Space returned `error/data:null`; local XTTS not run.
- Status: **BLOCKED_RUNTIME**.

### Egyptian Qwen3-TTS 1.7B

- Apache-2.0, 1.7B BF16, single `egyptian_speaker`.
- No hosted endpoint; 4 GB Quadro M1200 is below a practical BF16 budget.
- Status: **BLOCKED_RESOURCE**.

### Egyptian Chatterbox fine-tune

- Public demo `BUILD_ERROR`; no alternate endpoint found.
- Status: **BLOCKED_HOSTED**.

### Discovered commercial options (not benchmarked)

- **MenaVoice** documents Egyptian dialect steering, 5,000-character requests,
  and $25 per 1M characters, but requires an API key and was not tested.
- **FasihTTS** documents Egyptian Cairo voices and a REST API, but requires an
  API key/allowance and was not tested.
- These are commercial APIs, not open-weight models; they are recorded as
  future options, not verified candidates.

## 6. Human evaluation

Main page:

```bash
cd artifacts/audio_quality/egyptian-tts-next-generation-v1
python -m http.server 8769
# http://127.0.0.1:8769/
# smoke samples: http://127.0.0.1:8769/diagnostics/
```

Page contents:

- Three full core-script candidates: Edge, NAMAA, KemeTone.
- Six blocked cards with explicit reasons.
- 3 playable audio elements (one core sample per generated candidate).
- 12 candidate cards: 3 full, 9 blocked with explicit reasons.
- 10 rating dimensions.
- **Words pronounced incorrectly** and comments fields.
- No automatic winner.
- Browser smoke test: 9 cards, 3 audio players, 9 forms, zero console errors.

Listen first for:

1. `النهارده` — correct stress and final vowel.
2. `دلوقتي`, `إزاي`, `عشان`, `محتاجين`, `الطريقة`, `النتيجة`.
3. `ج` as /g/ and `ق` as /ʔ/ in connected speech.
4. Consonant clarity at sentence boundaries.
5. KemeTone’s short internal pauses and overall teaching pace.
6. NAMAA’s fast pace and clipping.
7. The mixed-script diagnostic: KemeTone drops English terms and numbers.

Do not select a production voice from this page without listening.

## 7. Integration boundary

This mission did **not**:

- change the default narrator,
- change the production pipeline,
- modify the pronunciation dictionary,
- modify English TTS,
- modify the renderer or synchronization,
- generate a 30-minute video,
- add a silent Edge fallback.

KemeTone is an evaluation candidate only. Its required diacritized input and
lack of Latin/digit support are real integration blockers that must be solved in
a separate production-hardening mission.

## 8. Reproducible commands

KemeTone requires the `espeak-ng` system library (`libespeak-ng.so`) and a
separate CPU environment; it is not a production dependency. Example:

```bash
cd /var/tmp/kemetone-repo
HF_HOME=/var/tmp/hf-cache PYTHONPATH=/var/tmp/kemetone-repo \
  /var/tmp/opencode-tts-venv/bin/python example.py \
  "النَّهَارْدَه هَنشْرَح فِكْرَة الكُسُور بِهُدُوء." \
  /tmp/opencode/next-gen/kemetone.wav
```

Edge core:

```bash
PYTHONPATH=src .venv/bin/python - <<'PY'
from pathlib import Path
from ai_video_generator.integrations.narration_synthesizer import EdgeTTSNarrator
text = Path('/tmp/opencode/next-gen/core.txt').read_text(encoding='utf-8')
EdgeTTSNarrator(voice='ar-EG-SalmaNeural', language='ar-EG', rate='-5%').synthesize(
    text, Path('/tmp/opencode/next-gen/edge_core.wav'), timeout_seconds=300
)
PY
```

Assemble the page:

```bash
PYTHONPATH=src:scripts .venv/bin/python \
  scripts/run_egyptian_tts_next_generation_benchmark.py
```

## 9. Tests and safety

- Full suite before this evaluation: **877 passed**, 3 dependency warnings.
- `compileall`, benchmark JS, and `git diff --check` pass.
- No model was added to the production dependency graph.
- No credentials were written to reports or HTML.
- Historical benchmarks and videos were preserved.
- No commits, pushes, resets, cleans, rebases, or branch switches.

## 10. Recommendation

1. **Listen to KemeTone first.** It is the only new candidate with Egyptian G2P,
   CPU feasibility, Apache-2.0 licensing, and a complete core sample.
2. **Then NAMAA** as the current baseline, specifically to confirm whether its
   fast pace and clipping are disqualifying.
3. **Retry VoiceTut full-script** only when the hosted Space is stable or a
   short remote GPU run is available. Do not judge it from smoke samples.
4. **Request SM-TTS-V1 documentation/credentials** if the operator wants that
   official API evaluated; it is not accessible now.
5. **Do not production-approve any candidate.** KemeTone still needs
   diacritized script generation and Arabic-only/number normalization before it
   can serve the current mixed-language product.
