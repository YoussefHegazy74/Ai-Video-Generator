# Final Voice Selection Report

**Date:** 2026-11-21
**Status:** **HUMAN EVALUATION PENDING — no production voice has been selected.**

> Superseded for the single-voice requirement by
> `docs/natural_egyptian_narration_report.md` and the
> `natural-egyptian-single-voice-v1` benchmark. This report remains the historical
> review record for the earlier candidate set, including the now-excluded
> Salma+Aria segmented strategy.
**Benchmark:** `human-eval-v1b-20261121`
**Fixed script:** `human-eval-v1`
**Script SHA-256:** computed and stored in `report.json`

## 1. Purpose

This is a controlled listening benchmark, not an automated voice decision. Every
candidate reads the same Egyptian Arabic educational script, including English
technical terms, acronyms, mathematics, numbers, and natural transitions.

No winner is selected by software. A human reviewer must listen, rate each
candidate, and record the decision.

## 2. Candidates

| # | Candidate | Provider | Voice(s) | Status |
|---|---|---|---|---|
| 1 | Edge Salma | edge-tts | `ar-EG-SalmaNeural` | Generated |
| 2 | Edge Shakir | edge-tts | `ar-EG-ShakirNeural` | Generated |
| 3 | Ava multilingual | edge-tts | `en-US-AvaMultilingualNeural` | Generated |
| 4 | Emma multilingual | edge-tts | `en-US-EmmaMultilingualNeural` | Generated |
| 5 | Salma + Aria segmented (historical) | edge-tts + pronunciation layer | `ar-EG-SalmaNeural` + `en-US-AriaNeural` | Excluded from new same-voice benchmark |
| 6 | Azure Salma SSML | Azure AI Speech | `ar-EG-SalmaNeural` + `en-US-AriaNeural` | **BLOCKED** |

Azure is blocked because `AZURE_SPEECH_KEY` and `AZURE_SPEECH_REGION` are not
configured. No Azure audio or metric is claimed.

## 3. Fixed script

The script is defined once in
`src/ai_video_generator/services/audio_evaluation.py::HUMAN_EVAL_SCRIPT`.
Every candidate receives exactly that string after the existing speech-text
normalizer. The script includes:

- natural Egyptian explanation;
- `Neural Network`, `Weights`, `Bias`, `Activation Function`, `Loss Function`,
  `Gradient Descent`, `Backpropagation`, `Learning Rate`;
- `CNN`, `LSTM`, `ML`, `API`, `JSON`;
- `fraction`, `numerator`, `denominator`, `ratio`, `percentage`;
- `1/2 + 1/4 = 3/4`, `0.75`, `3:4`, `75%`;
- questions and explanatory transitions.

The script is displayed beside every sample and embedded in the evaluation page.

## 4. Measured audio

The machine-readable report is
`artifacts/audio_quality/human-eval-v1b-20261121/report.json`.

Metrics include duration, sample rate, channels, RMS/peak, clipping, silence
ratio, maximum pause, latency, file size, SHA-256, and decode status.

Automated metrics cannot establish dialect authenticity or naturalness. Do not
rank the candidates from this table.

| Candidate | Duration | Silence | Max pause | RMS | Peak | Latency | Status |
|---|---:|---:|---:|---:|---:|---:|---|
| Edge Salma | 104.220 s | 25.9% | 1.16 s | −22.36 dB | −4.43 dB | 7.64 s | generated |
| Edge Shakir | 89.780 s | 26.1% | 1.16 s | −20.55 dB | −4.37 dB | 6.21 s | generated |
| Ava multilingual | 84.220 s | 22.9% | 0.56 s | −22.04 dB | −2.20 dB | 6.28 s | generated |
| Emma multilingual | 91.000 s | 18.8% | 0.62 s | −19.20 dB | −3.98 dB | 6.32 s | generated |
| Salma + Aria segmented | 113.350 s | 25.2% | 1.22 s | −20.15 dB | −1.33 dB | 42.74 s | generated |
| Azure Salma SSML | — | — | — | — | — | — | BLOCKED |

## 5. Human evaluation

Open the local page:

```bash
cd artifacts/audio_quality/human-eval-v1b-20261121
python -m http.server 8765
# open http://127.0.0.1:8765/
```

The page provides playback, the fixed script, candidate metadata, and a rating
form with:

- Egyptian dialect authenticity;
- naturalness;
- pronunciation clarity;
- English technical-term pronunciation;
- rhythm and intonation;
- sentence transitions;
- listening comfort;
- overall preference;
- an `unacceptable` checkbox and free-text comments.

Ratings are saved in browser local storage and exported as JSON. The page does
not select a winner. A file `human-audio-eval-<date>.json` is the human review
record.

### Human rating table

| Candidate | Dialect | Naturalness | Clarity | Technical English | Rhythm | Transitions | Comfort | Overall | Unacceptable? |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Edge Salma | — | — | — | — | — | — | — | — | — |
| Edge Shakir | — | — | — | — | — | — | — | — | — |
| Ava multilingual | — | — | — | — | — | — | — | — | — |
| Emma multilingual | — | — | — | — | — | — | — | — | — |
| Salma + Aria segmented | — | — | — | — | — | — | — | — | — |
| Azure Salma SSML | BLOCKED | BLOCKED | BLOCKED | BLOCKED | BLOCKED | BLOCKED | BLOCKED | BLOCKED | BLOCKED |

**No cells are filled. Human listening has not been performed.**

## 6. Licensing and cost

| Candidate | Licensing | Cost |
|---|---|---|
| Edge Salma/Shakir/Ava/Emma | No documented commercial license grant for the Edge Read Aloud service | $0 API charge; commercial use unresolved |
| Salma + Aria segmented | Same Edge caveat | $0 API charge; commercial use unresolved |
| Azure Salma SSML | Azure AI Speech terms; commercial use supported | $15 per 1M neural characters; 0.5M free/month (checked 2026-11-20) |

Azure is the only candidate with a documented commercial path. The Edge
candidates must not be treated as production-cleared.

## 7. Operational reliability

- Edge chunk-edge silence is trimmed and a 140 ms sentence pause is inserted.
- The segmented strategy synthesizes language segments in parallel with
  per-segment timeouts and one retry; a chapter-5 timeout was fixed this way.
- Edge remains a hosted service with transient `NoAudioReceived`/timeout risk;
  no silent fallback to another voice is implemented.
- Azure uses bounded retries, quota fail-fast, and no credential logging.
- The benchmark refuses to overwrite an existing directory.
- Every sample is decoded to 24 kHz mono PCM WAV and checked for a non-empty
  stream.

## 8. Decision

**No production configuration is recommended until human evaluation is
recorded.**

Conditional paths after listening:

- If a single-voice Egyptian result is preferred and Azure is licensed, use
  Azure `ar-EG-SalmaNeural` (or `ShakirNeural`) with SSML for English terms.
- The new same-voice benchmark in `docs/natural_egyptian_narration_report.md`
  supersedes the segmented comparison. Do not use Salma+Aria as the default.
- If no candidate is acceptable, do not ship an Arabic voice; report the blocker.

## 9. Artifacts

- Benchmark page: `artifacts/audio_quality/human-eval-v1b-20261121/index.html`
- Page screenshot: `artifacts/audio_quality/human-eval-v1b-20261121/evaluation-page.png`
- Report: `artifacts/audio_quality/human-eval-v1b-20261121/report.json`
- Samples:
  - `artifacts/audio_quality/human-eval-v1b-20261121/edge-salma.wav`
  - `artifacts/audio_quality/human-eval-v1b-20261121/edge-shakir.wav`
  - `artifacts/audio_quality/human-eval-v1b-20261121/edge-ava-multilingual.wav`
  - `artifacts/audio_quality/human-eval-v1b-20261121/edge-emma-multilingual.wav`
  - `artifacts/audio_quality/human-eval-v1b-20261121/salma-aria-segmented.wav`
  - Azure: **no file — BLOCKED**
- Generator: `scripts/run_human_voice_evaluation.py`
- Page module: `src/ai_video_generator/services/audio_evaluation.py`
- Tests: `tests/unit/test_audio_evaluation.py`
- Validation: `719 passed`, compileall pass, JS syntax pass, `git diff --check`
  pass, all candidate WAVs decoded with FFmpeg, browser UI loaded with five
  playable audio elements and zero console errors.

Historical benchmarks under `benchmark-v1` and `benchmark-v2` are preserved.
