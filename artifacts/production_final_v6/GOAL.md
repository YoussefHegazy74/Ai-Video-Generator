# Persistent V6 Objective — Bilingual Sentence Integrity and Narration Continuity

## Objective

Repair the confirmed V5 defects in English and Egyptian Arabic:

- every expected sentence must be delivered completely and naturally;
- no accidental interruption, missing word, premature scene transition, or unnatural fragmentation;
- preserve natural pauses between complete thoughts;
- preserve the approved voices `af_heart` and `ar-eg-training-8`;
- do not regenerate complete narration, change providers/models, call paid APIs, or modify V5 outputs.

## Phase 2 scope

- Diagnose the exact source-audio sentence boundaries.
- Rebuild the V3/V6 narration clips with verified sentence ranges.
- Fix audio trimming, padding, concatenation, and fade behavior.
- Fix timeline/scene-transition/A-V synchronization logic where it can truncate or interrupt a sentence.
- Add regression tests for complete sentence ranges, ordering, duplication, overlap, omission, audio edges, and A/V sync.
- Verify the actual repaired audio with ASR/waveform inspection.
- Do **not** render final V6 videos.

## Baseline and preservation

- Repository: `/mnt/data/AI-Video-Generation`
- Branch: `integration/full-team-integration`
- HEAD: `b99c4812ff0145d60cefba0456914246194715d7`
- V5 baseline: `artifacts/production_final_v5/`
- V6 output: `artifacts/production_final_v6/`
- Phase 1 audit: `artifacts/production_final_v6/PHASE_1_ROOT_CAUSE_AUDIT.md`

## Current status

Phase 1 audit complete; V5 is not accepted.

Phase 2 audio/source repair complete:
- `artifacts/production_final_v6/PHASE_2_AUDIO_CONTINUITY_REPAIR.md`
- 84/84 verified source sentence spans; V6 audio masters built; 1,035 tests pass.
- No final V6 video has been rendered.
- Phase 3 render inspection and the remaining pedagogical-bridge/narration decisions are still open.
