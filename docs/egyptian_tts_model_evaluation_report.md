# Egyptian TTS Model Evaluation — Dedicated Voice Models

**Date:** 2026-11-21  
**Branch:** `integration/full-team-integration`  
**HEAD:** `b99c481` (unchanged; no commits or pushes)  
**Benchmark:** `egyptian-tts-model-eval-v1`  
**Human listening:** **PENDING** — no winner is selected.

## 1. Executive summary

The previous Edge-based pipeline is not acceptable for Egyptian narration. This
mission stopped dictionary tuning and evaluated dedicated Egyptian TTS models.

What was actually verified:

- **NAMAA-Egyptian-TTS** has a working hosted Gradio API, generated a complete
  fixed-script sample (57.88 s) and a difficult-word sample (23.12 s), and is
  now integrated behind an optional provider adapter.
- **VoiceTut-TTS** has a working hosted API and produced one short smoke sample,
  but its public Space subsequently returned `event: error / data: null` for
  every full-script attempt. It is integrated but its full benchmark is
  **BLOCKED_RUNTIME**.
- **Egyptian Chatterbox fine-tune** has no usable hosted endpoint: its demo
  Space is `BUILD_ERROR`. It is **BLOCKED_HOSTED**.
- **Azure Salma** remains **BLOCKED_CONFIGURATION** (no credentials).
- The existing Edge safe-lexicon sample is preserved as the baseline.

No model is declared natural or production-ready without human listening.

## 2. Candidate comparison

| Candidate | Model / architecture | Egyptian support | Hosting verified | Voice options | License | Status |
|---|---|---|---|---|---|---|
| **NAMAA-Egyptian-TTS** | `NAMAA-Space/NAMAA-Egyptian-TTS`, Chatterbox multilingual 0.5B | Fine-tuned Egyptian; model card admits `ق` and number issues | Public Gradio Space; GPU Space hit quota errors; CPU duplicate ran successfully | Default female reference | **MIT** | Full-script sample generated |
| **VoiceTut-TTS** | `mohammedaly22/VoiceTut-TTS`, OmniVoice 0.6B | Egyptian-first + Arabic/English code-switching | Public GPU Space; one successful short call, then persistent null error events | 19 built-in male/female voices | **Apache-2.0** | Short smoke only; full **BLOCKED_RUNTIME** |
| **Egyptian Chatterbox fine-tune** | `AliAbdallah/egyptian-arabic-tts-chatterbox`, Chatterbox 0.5B | Single-speaker Egyptian fine-tune | Demo Space `BUILD_ERROR`; no other usable endpoint found | Single speaker | **Apache-2.0** | **BLOCKED_HOSTED** |
| **Edge Salma** | `ar-EG-SalmaNeural` | Native Egyptian voice, but MSA letter-to-sound leakage | Working public service | Salma | No documented commercial grant | Baseline only |
| **Azure Salma** | `ar-EG-SalmaNeural` | Native Egyptian | Adapter implemented; credentials absent | Salma | Commercial Azure terms | **BLOCKED_CONFIGURATION** |

### Exact model revisions

- NAMAA model: `bee585b6bc3a3180e257f57d5fd84fa14c31db83`
  (last modified 2026-03-04).
- NAMAA GPU Space: `omarelshehy/NAMAA-Egyptian-Voice`,
  revision `224ac11f27e97136523102e5f28d27dbcb30a34e`.
- NAMAA CPU Space used for the full sample:
  `kareemahmedhelmy/NAMAA-Egyptian-Voice`,
  revision `6015c581430e566ac964d6ed105e27f3fe8347c3`.
- VoiceTut model: `b36bdf4416864d84f47ca77ce3decf34f6ab16cc`
  (last modified 2026-10-19).
- VoiceTut Space: `mohammedaly22/VoiceTut-TTS`,
  revision `233eaca7713c3d88214471e709eccfac08329708`.
- Chatterbox fine-tune: `5c2176d2f05964b35b3646c342d74dd0eeef76e8`,
  demo Space revision `ff7663ac0a960f64668891ffe112160e07daadd4`,
  runtime `BUILD_ERROR`.

## 3. Hosting and inference findings

### NAMAA

- Model card: https://huggingface.co/NAMAA-Space/NAMAA-Egyptian-TTS
- Space: https://huggingface.co/spaces/omarelshehy/NAMAA-Egyptian-Voice
- The Space `generate_tts_audio` endpoint accepts text, an optional reference
  audio path, exaggeration, temperature, seed, and CFG weight.
- The public app truncates input to **300 characters**, so the adapter chunks by
  sentence at 280 characters and concatenates 24 kHz PCM with a 140 ms pause.
- The GPU Space worked for a short probe, then returned `event: error /
  data: null` under anonymous use. A CPU duplicate
  (`kareemahmedhelmy/NAMAA-Egyptian-Voice`) generated the full sample.
- CPU performance: 57.88 s of audio in 463.94 s wall (RTF ≈ 8.0); the
  difficult sample took 182.86 s for 23.12 s audio (RTF ≈ 7.9). This is an
  evaluation fallback, not a production strategy.
- The model card itself warns that `ق` may be missed and numbers may be wrong.
  This must be checked by listening.

### VoiceTut

- Model card: https://huggingface.co/Aliabdo/VoiceTut-TTS
- Space: https://huggingface.co/spaces/mohammedaly22/VoiceTut-TTS
- `/synthesize` accepts `text`, `language` (`arz`), `voice_mode`, `speaker`,
  optional reference audio/text, `num_step`, `guidance`, `speed`, `normalize`.
- 19 voices: Ahmed, Ali, Hassan, Karim, Mahmoud, Mohammed, Mostafa, Ramy,
  Shaker, Tareq, Yehia, Youssef, Hadeer, Hanan, Mariam, Rana, Sarah, Yasmin,
  Yara.
- One successful short call produced 4.88 s audio and reported:
  total 3.331 s, generation 1.693 s, RTF 0.683, TTFA 3.331 s, VRAM 2.2 GB on
  the hosted Space.
- Subsequent calls to the main Space and two duplicates returned
  `event: error / data: null`; the cause could not be determined without Space
  logs or a token. Full-script generation is therefore **BLOCKED_RUNTIME**.
- The model card reports Egyptian WER 0.40 and UTMOS 3.47; these are claims, not
  listening evidence here.

### Chatterbox fine-tune

- Model card: https://huggingface.co/AliAbdallah/egyptian-arabic-tts-chatterbox
- Demo: https://huggingface.co/spaces/AliAbdallah/egyptian-arabic-tts-demo
- Space runtime is `BUILD_ERROR` (pip/build failure). No alternate hosted
  endpoint was found.
- Local inference would require installing the Chatterbox package and its
  weights; it was not attempted because the hosted demo is broken and the laptop
  has a 4 GB Quadro M1200, making CPU inference impractically slow.
- NAMAA is a different Chatterbox fine-tune and was evaluated instead; this does
  not validate the AliAbdallah checkpoint.

## 4. Fixed benchmark

Directory: `artifacts/audio_quality/egyptian-tts-model-eval-v1/`

- Canonical script SHA-256:
  `006c19d1a8ae096858912e95b10e3d8313b32ab9a3787e8379b17b33b57d1174`
- Difficult script SHA-256:
  `baec312935ca19a5cc7cec26eadb42a866f9cf5c04701cb5eb9b7bce9b0d9c58`
- Same script for every candidate.
- Every generated candidate has a full-script WAV and a connected
  difficult-word WAV.

| Candidate | Duration | Silence | Max pause | RMS | Peak | Status |
|---|---:|---:|---:|---:|---:|---|
| Edge Salma safe lexicon | 114.46 s | 28.4% | 1.24 s | −22.36 dBFS | −4.45 dBFS | generated |
| NAMAA default female | 57.88 s | 14.7% | 0.38 s | −18.20 dBFS | −0.0 dBFS | generated |
| VoiceTut Ahmed | — | — | — | — | — | **BLOCKED_RUNTIME** |
| VoiceTut Yasmin | — | — | — | — | — | **BLOCKED_RUNTIME** |
| Chatterbox fine-tune | — | — | — | — | — | **BLOCKED_HOSTED** |
| Azure Salma | — | — | — | — | — | **BLOCKED_CONFIGURATION** |

NAMAA has a small clipping ratio of `3e-6` (0.0003%) at a 0.0 dBFS peak. It is
not a large defect, but loudness normalization should be reviewed before
production.

### Full-script WAV paths

- `artifacts/audio_quality/egyptian-tts-model-eval-v1/edge-salma-safe-lexicon.wav`
- `artifacts/audio_quality/egyptian-tts-model-eval-v1/namaa-space-default.wav`
- `artifacts/audio_quality/egyptian-tts-model-eval-v1/namaa-space-default-difficult.wav`
- `artifacts/audio_quality/egyptian-tts-model-eval-v1/edge-salma-safe-lexicon-difficult.wav`

Hashes:

- Edge baseline:
  `b6ef16685b8183d2e60cde2db5b1edc983aeeceb8e5baac82469a83d816d348c`
- NAMAA full:
  `429ba281e2f8afd344f2d7e17d6d66baf4835bc31b38ec5bfa96d1ddce79e786`
- NAMAA difficult:
  `c8e8fd857d56c5867398205950e6028f5268bf19f30c7a6fe8645bf38ed352ed`

### Short smoke samples (not benchmark candidates)

`artifacts/audio_quality/egyptian-tts-model-eval-v1/diagnostics/`

- `namaa_short_smoke.wav` — 3.80 s, SHA-256
  `33aebedf0689b1d71c447f070f0d3ece62a73368c7e92e146678feeac43daeb7`
- `voicetut_ahmed_short_smoke.wav` — 4.88 s, SHA-256
  `ea0226503771aa389727a7e0c15c1bf6c0970d3be8846341aaae1d73b91d51d9`
- `namaa_cpu_chunk.wav` — 17.32 s, SHA-256
  `29a774711ac0f91096b2494baa182d3827c87903f9170d08f34f955404de52a7`
- `voicetut_ahmed_local_cpu.wav` — 5.12 s, SHA-256
  `5a688a34eab15336493f60c4b95702c5030e10a9154cb70215bf3ecee84cd1e9`
- `voicetut_yasmin_local_cpu.wav` — 3.92 s, SHA-256
  `718dba39a266b41ce27e7a9d3efd9935d0cf33c9bb6673ffaed4b87373e07477`

These are short connected sentences, not the fixed full script. They are useful
for a first listen but cannot select a production model.

## 5. Human evaluation instructions

Main full-script page:

```bash
cd artifacts/audio_quality/egyptian-tts-model-eval-v1
python -m http.server 8768
# http://127.0.0.1:8768/
```

Smoke-only page:

```bash
# same server
# http://127.0.0.1:8768/diagnostics/
```

Main page:

- Edge baseline and NAMAA full script, side by side.
- 12 playable audio elements (Edge main, Edge difficult, 8 Edge isolated words,
  NAMAA main, NAMAA difficult).
- 6 candidate cards; VoiceTut, Chatterbox, and Azure are explicit blocked cards.
- 9 rating dimensions.
- **Words pronounced incorrectly** field per candidate.
- No automatic winner.
- Browser smoke test: 6 cards, 12 audio players, 8 isolated-word blocks, zero
  console errors.

Listen especially for:

1. `النهارده` in both full and difficult samples.
2. `دلوقتي`, `إزاي`, `عشان`, `محتاجين`, `الطريقة`, `النتيجة`.
3. `ج` as /g/ and `ق` as /ʔ/.
4. Sentence endings and question intonation.
5. NAMAA's much faster pace (57.88 s vs 114.46 s for the same script).
6. Loudness and peak clipping.

## 6. Integration status

Implemented:

- `src/ai_video_generator/integrations/hosted_egyptian_tts.py`
  - dependency-free Gradio 5 call client;
  - bounded retries/timeouts;
  - NAMAA chunking at 280 chars;
  - VoiceTut parameter mapping;
  - 24 kHz mono PCM assembly with controlled pauses;
  - optional `HF_TOKEN` support;
  - no Edge fallback.
- Settings:
  - `narrator: namaa_space | voicetut_space`;
  - Space IDs, VoiceTut speaker/language/steps/guidance/speed;
  - `hosted_egyptian_tts_timeout_seconds`.
- Provider factory selects the hosted adapter for `ar-EG`.
- Cache identity includes Space, model, endpoint, voice, chunking, generation
  parameters, and adapter version.
- Existing Edge and English providers are unchanged.

The hosted providers are **optional**. The production default remains the
single-voice Edge/lexicon path until a human accepts a dedicated model.

## 7. Hardware and performance

| Path | Result |
|---|---|
| NAMAA GPU Space | Short probe succeeded; later anonymous calls returned null error events. Exact GPU latency not captured. |
| NAMAA CPU duplicate | RTF ≈ 8.0; full script 463.94 s wall for 57.88 s audio. Not production. |
| VoiceTut GPU Space | One call: RTF 0.683, TTFA 3.331 s, VRAM 2.2 GB. Later calls failed. |
| VoiceTut local CPU | Ahmed 449.3 s wall for 5.12 s audio (RTF ≈ 87.8); Yasmin 382.0 s for 3.92 s (RTF ≈ 97.4). Not production. |
| Chatterbox fine-tune | Not run; demo BUILD_ERROR, no local PyTorch/GPU environment. |
| Edge baseline | Existing CPU/cloud baseline; 114.46 s audio. |

NAMAA was kept hosted; no NAMAA weights were downloaded. The VoiceTut model
was downloaded to a temporary `/var/tmp/hf-cache` (about 3.1 GB) solely for the
CPU smoke tests; the application does not require it. No paid resources were
created.

## 8. Licensing

- NAMAA model: **MIT**.
- VoiceTut model: **Apache-2.0**.
- Chatterbox fine-tune: **Apache-2.0**.
- Edge: no documented commercial grant; experimental only.
- Azure: commercial terms; credentials absent.
- Hugging Face Spaces are public demos without a production SLA. Using a public
  Space for production requires the Space owner's deployment/terms review; do
  not treat a public demo URL as a commercial API.

## 9. Recommendation

**No production model is selected yet.** The evidence supports this order for
human listening:

1. **NAMAA** — the only dedicated model with a complete full-script sample.
   MIT license, natural Egyptian focus, but fast pace and model-card `ق`/number
   caveats.
2. **VoiceTut** — architecturally the most complete (19 voices, code-switching,
   Apache-2.0, good hosted RTF) and the short smoke sample exists, but the full
   benchmark is blocked by runtime errors. Retry when the Space is stable or
   with a token; do not select it from a 4.88 s sample.
3. **Chatterbox fine-tune** — blocked; revisit only if a hosted endpoint is
   restored or a GPU environment is available.
4. **Edge** — keep as fallback/baseline, not the production answer.
5. **Azure** — licensed path, but unverified without credentials.

The next decision must come from listening to the full-script NAMAA sample and
the VoiceTut smoke sample, not from model cards or WER/UTMOS claims.

## 10. Remaining blockers

- Human listening for NAMAA and VoiceTut: **PENDING**.
- VoiceTut full-script Space: **BLOCKED_RUNTIME** (null error event); local
  CPU full-script generation would take hours (RTF ≈ 88–97).
- Chatterbox fine-tune: **BLOCKED_HOSTED** (demo build error).
- Azure: **BLOCKED_CONFIGURATION**.
- NAMAA GPU Space anonymous quota: unstable; CPU fallback is too slow for
  production.
- Public Space hosting terms / production SLA not established.
- No 30-minute video was regenerated.

## 11. Tests

- Full suite: **876 passed, 3 dependency-deprecation warnings**.
- `compileall`, both benchmark `eval.js` files, and `git diff --check` pass.
- New tests:
  - fixed benchmark script/candidate order;
  - no-fallback behavior;
  - Gradio SSE complete/error parsing;
  - NAMAA chunking with Arabic question marks;
  - VoiceTut cache identity and parameters;
  - provider factory selection for both hosted adapters.
