# Phase 6 Bilingual Integration Bundle

- Schema: `6.0-bilingual-integration`
- Readiness: **conditional_pass** (no render)

## Languages

| Language | Sentences | Beats | Runs | Duration | RMS | ASR strong |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| en | 89 | 16 | 40 | 495.675s | -22.18 dBFS | 89/89 |
| ar-EG | 95 | 16 | 33 | 445.235s | -20.0 dBFS | 92/95 |

## Shared section contract

| Section | Beats |
| --- | --- |
| frame | opening |
| data | dataset, data_collection, data_preprocessing |
| model | linear_regression, classification, clustering, neural_network |
| train | training, gradient_descent, overfitting |
| evaluate | leakage, precision_recall, calibration |
| deploy | deployment |
| closing | closing |

## Visual QA

| Language | Professional | Pacing | Diversity | Semantic |
| --- | --- | --- | --- | --- |
| en | True | True | True | True |
| ar-EG | True | True | True | True |

## Renderer text fit

| Language | Scene records | Midpoint samples | Per-action checks | Result |
| --- | ---: | ---: | ---: | --- |
| en | 240 | 129 | 190 | pass |
| ar-EG | 232 | 123 | 181 | pass |

## Captions

| Language | Cues | Last end | Tail | Result |
| --- | ---: | ---: | ---: | --- |
| en | 121 | 495.375s | 0.3s | PASS |
| ar-EG | 130 | 444.835s | 0.4s | PASS |

## Validation

- Core bilingual continuity contract: **passed**.

## Blockers

- English: runtime 495.7s exceeds the 8:00 planning cap
- English: master RMS -22.18 dBFS is outside the -20.0 +/-0.5 dBFS target
- Both: renderer still uses a whole-frame fade and no carry ghost/skeleton; frame inspection pending.
- English: linear-regression panel is still chart-first; table-first re-authoring remains render-phase.
- Both: no final V6 render exists; frame-level pixel and bidi inspection pending. Text-fit and captions are validated.
- English: run-join median 1.025 s is longer than beat-join median 0.725 s.
- Arabic: overfitting→leakage section jump is 0.340 s; the visual section card is the mitigation.
- English: spoken threshold (EN-N3) and clustering→neural (EN-N2) remain visual-only fallbacks.
- Arabic: spoken precision/recall/calibration/threshold and clustering bridges remain new-audio dependencies.
