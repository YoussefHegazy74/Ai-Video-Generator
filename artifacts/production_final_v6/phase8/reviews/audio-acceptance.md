# Phase 8 — Audio Acceptance Review (V6)

**Date:** 2026-11-27
**Scope:** read-only acceptance review of final V6 audio.
**Verdict:** **FAIL — final acceptance not granted.** No final V6 MP4 exists, so final-video audio is **UNVERIFIED**. The available source masters are **CONDITIONAL** as a guided-overview cut only.

**Method:** filesystem search, `ffprobe`, PCM/wave analysis, and cross-checks against the Phase 4–7 manifests, bundle, gate, and reports. No TTS, render, source edit, or listening was performed. No pronunciation, voice-identity, prosody, or perceptual verification is claimed.

---

## 1. Final MP4 availability — FAIL / UNVERIFIED

- `find artifacts/production_final_v6 -iname '*.mp4'` returns **zero files**.
- The planned output directories `english/`, `arabic/`, `subtitles/`, and `inspection/` do not exist.
- `audit/PHASE_7_PRERENDER_GATE.json` records `status: BLOCKED` and `render_performed: false`.
- The only recent MP4s are the **V5** finals dated 2026-11-27 01:12 (`artifacts/production_final_v5/...`). They are out of scope and must not be treated as V6 deliverables.

Because no final MP4 exists, none of the final-video audio checks could be run: container/AAC stream inspection, decode, channel layout, loudness/true peak in the mux, A/V duration alignment, packet gaps, dropout/click detection in the encode, or caption/audio sync. Final-video audio acceptance is therefore **UNVERIFIED**, not passed.

---

## 2. Ancillary source masters — measured snapshot

| Item | English | Arabic |
|---|---|---|
| Master | `phase5/english/english_phase5_master.wav` | `phase4/arabic/arabic_phase4_master.wav` |
| SHA-256 | `af52614b...c84f` | `68be31af...263a` |
| Format | 24 kHz mono, 16-bit PCM | 24 kHz mono, 16-bit PCM |
| Duration | **495.675 s** | **445.235 s** |
| Peak | **−1.500 dBFS** | **−1.536 dBFS** |
| RMS | **−22.181 dBFS** | **−20.001 dBFS** |
| Clipped samples | 0 | 0 |
| Sentences / beats / runs | 89 / 16 / 40 | 95 / 16 / 33 |
| Voice per manifest | Kokoro `af_heart` | Gemini TTS `ar-eg-training-8` |

Both hashes match the Phase 7 report and the bilingual bundle. The Arabic master is **445.235 s**, not the 450.335 s snapshot in the Phase 6 final addendum; the Phase 6 integration report (§383) reconciles that later boundary-only recut.

### 2.1 Checklist

| Check | English | Arabic |
|---|---|---|
| Duration | 495.675 s; captions end 495.375 s (0.3 s tail) | 445.235 s; captions end 444.835 s (0.4 s tail) |
| RMS / peak | −22.18 / −1.50 dBFS; level is **2.18 dB below** the −20.0 ±0.5 target | −20.00 / −1.54 dBFS; on target |
| Exact-zero runs | **4.386 % / 21.742 s total; longest 229.2 ms; 86 runs ≥50 ms** | Longest **1.79 ms**; no run ≥50 ms |
| Run joins | 24, **0.535–1.135 s, median 1.025 s** | 17, **0.530–0.870 s, median 0.740 s** |
| Beat joins | 15, median **0.725 s** | 15, median ≈**0.84 s** |
| Join hierarchy | **FAIL** — run 1.025 > beat 0.725 | **PASS** — run 0.74 < beat 0.84 |
| Section jumps | 6/6 ≥0.48 s | 5/6 ≥0.60 s; **overfitting→leakage 0.33 s** (below 0.40 policy; 1.4 s visual card is the claimed mitigation, unverified without a render) |
| Cut warnings | `[]` | `[]` |
| ASR coverage | **89/89 at ≥0.90**, mean matched fraction 0.995 | **92/95 only at ≥0.45**; **24/95 at ≥0.90**, mean 0.763 |
| Duplication | No duplicate sentence text; no repeated 50 ms speech block >2 s apart | No duplicate sentence text; no repeated 50 ms speech block >2 s apart |
| Sentence boundaries | Monotonic, no overlaps; 2/89 `alignment_complete:false` | Monotonic, no overlaps; **36/95 `alignment_complete:false`**; 0 `genuinely_absent`/`unresolved` |

Notes:

- The English level cannot be raised to −20 dBFS by simple gain without clipping: peak headroom is only 0.68 dB. Meeting the target would require limiting/compression, which changes the source treatment and needs an explicit decision.
- The English exact-zero runs are digital-silence pauses, not cut speech. Five 50–70 ms near-zero runs fall inside sentence spans at comma/stop contexts. No listening verification exists, so the perceptual effect of the hard-zero pauses remains open.
- The Arabic ASR file (`asr_coverage.json`, 07:26) predates the current master (09:49). Sentence text and order are unchanged (95/95), but **ASR was not re-run on the current 445.235 s cut**. The “92/95 strong” figure uses a ≥0.45 cutoff, while English “89/89” uses ≥0.90; the labels are not comparable. This is an unresolved QA-reporting defect already flagged as AUD-05 in the Phase 6 audio review.
- No exact speech duplication was detected. The only exact repeated 50 ms block is a 0.3 s English room-tone segment at −58 dBFS RMS (218.63 s / 317.50 s), not speech. The prior Arabic opening-tail ghost is not detectable in the current master by block hashing, but no fresh ASR confirms it.

---

## 3. Missing spoken definitions / bridges — confirmed absent

Phrase checks against the full manifest sentence lists returned no match for any of the following required lines:

| ID | Required content | Status |
|---|---|---|
| EN-N2 | Clustering-without-labels → neural-network bridge | **ABSENT** |
| EN-N3 | Score cutoff / precision–recall trade-off | **ABSENT** (no occurrence of “cutoff” or “threshold”) |
| EN-N6 | Generalization → deployment closing return (P1) | **ABSENT** |
| AR-N3 | Clustering → neural-network bridge | **ABSENT** |
| AR-N4 | Precision question definition | **ABSENT** (formula exists; required question definition does not) |
| AR-N5 | Recall question definition | **ABSENT** (formula exists; required question definition does not) |
| AR-N5b | Threshold/cutoff gloss | **ABSENT** |
| AR-N6 | Precision/recall-at-cutoff → ranking → calibration bridge | **ABSENT** as a spoken line; the calibration block covers parts of the idea |
| AR-N7 | “Still a model in a notebook” → deployment bridge | **ABSENT**; deployment concerns are covered, the required contrast is not |

The eight core blockers are EN-N2, EN-N3, AR-N3, AR-N4, AR-N5, AR-N5b, AR-N6, and AR-N7. EN-N6 is an additional P1 closing return. Concepts are partially represented elsewhere, but the specified spoken definitions/bridges are not in the current masters.

---

## 4. Explicit UNVERIFIED items

- Final MP4 audio stream, AAC codec/bitrate, sample rate, channel layout, loudness metadata, true peak, decode integrity, packet gaps, and A/V sync.
- Any listening-based judgment: pronunciation, voice identity, prosody, join smoothness, room-tone naturalness, code-switch pronunciation, numerals, or the perceptual effect of the English 229 ms digital-zero pauses.
- Fresh ASR on the current Arabic 445.235 s master.
- Human adjudication of the Arabic review rows: 36 incomplete alignment rows, 4 low-confidence rows, and the numbers/code-switch terms.
- The claimed 1.4 s Arabic overfitting→leakage visual mitigation and all frame-level checks.
- That a future render actually uses the pinned masters and captions; no render manifest exists.

ASR and waveform metrics are not pronunciation verification. No claim of listening or perceptual acceptance is made.

---

## 5. Recommendation

| Level | Recommendation |
|---|---|
| **Final V6 delivery** | **FAIL.** No MP4 exists; required spoken content is missing; final-video audio is unverified. |
| **Ancillary source masters** | **CONDITIONAL**, guided-overview cut only. No speech-cut/duplicate P0 was found, and the Arabic run-join hierarchy now passes, but the English level/join hierarchy, English digital-zero policy, Arabic ASR provenance, and Arabic overfitting→leakage jump remain open. |

Do not mark the V6 audio accepted. The Phase 7 gate correctly blocked the render.

**Minimum next actions:** record the eight core missing lines with the approved voices; rebuild and re-pin both masters and all downstream manifests; re-run ASR and continuity QA on the final Arabic cut; resolve the English level and run-join hierarchy and decide the digital-zero policy; then render and run the full post-render audio audit (decode, AAC/loudness/true-peak, A/V sync, packet gaps, caption sync).
