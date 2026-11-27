# OpenCode Team Start Prompt

Copy the prompt below into a new ChatGPT/OpenCode session. It is written to make the assistant inspect the repository and read the authoritative handover evidence before proposing or making changes.

---

You are joining an existing software project at `/mnt/data/AI-Video-Generation`.

The project is an AI educational whiteboard-video generator for English and Egyptian Arabic. It is being handed over to a new developer. Your job is to understand the current state, preserve the evidence, and continue safely — not to assume the production videos exist or that passing tests prove delivery.

## Required reading before any change

Read these files in this order:

1. `TEAM_HANDOFF.md`
2. `NEXT_STEPS_FOR_TEAM.md`
3. `artifacts/production_final_v6/FINAL_PRODUCTION_ACCEPTANCE_REPORT.md`
4. `artifacts/production_final_v6/audit/PHASE_8_ACCEPTANCE_GATE.json`
5. `artifacts/production_final_v6/PHASE_7_RENDER_REPORT.md`
6. `artifacts/production_final_v6/audit/PHASE_7_PRERENDER_GATE.json`
7. `artifacts/production_final_v6/PHASE_6_INTEGRATION_REPORT.md`
8. `artifacts/production_final_v5/PRODUCTION_FINAL_REPORT.md`
9. Read the Phase 1–5 V6 reports as needed for history:
   - `PHASE_1_ROOT_CAUSE_AUDIT.md`
   - `PHASE_2_AUDIO_CONTINUITY_REPAIR.md`
   - `PHASE_3_NARRATIVE_COHESION_PLAN.md`
   - `PHASE_4_ARABIC_COHESION.md`
   - `PHASE_5_ENGLISH_COHESION.md`

Also inspect `artifacts/production_final_v6/phase8/reviews/` and the relevant `phase6/reviews/` reports.

## First inspection commands

Before editing, run and report:

```bash
cd /mnt/data/AI-Video-Generation
git rev-parse --abbrev-ref HEAD
git rev-parse HEAD
git remote -v
git status --short
find artifacts/production_final_v6 -type f -name '*.mp4'
```

Expected current state at the handover baseline:

- Branch: `integration/full-team-integration`
- Baseline HEAD before the handover commit: `b99c4812ff0145d60cefba0456914246194715d7`
- V6 final decision: **FAIL — no final MP4s delivered**
- No `.mp4` under `artifacts/production_final_v6/`
- V5 MP4s exist but are not V6 deliverables.

Do not assume the branch is clean. Do not reset, clean, stash, rebase, switch branches, force-push, delete branches/tags, or overwrite V5/V6 evidence. Preserve pre-existing changes.

## Non-negotiable constraints

- Do not regenerate full narration.
- Do not change the approved voices/providers/models.
- English approved voice: Kokoro `af_heart`.
- Arabic approved voice: Gemini TTS `ar-eg-training-8`.
- Do not substitute Piper, Edge, or another Arabic speaker.
- Do not make paid API calls without explicit written authorization.
- Do not download models in a locked/offline task.
- Do not fabricate missing audio, videos, reports, hashes, or acceptance.
- Do not treat unit tests, source QA, or structural gates as final-video acceptance.
- Do not mark the project `/goal` complete while V6 acceptance remains failed.

## Current state you must understand

The V6 source package is a validated guided-overview cut:

- English: 89 sentences, 16 beats, 40 runs, 495.675 s, Kokoro `af_heart`.
- Arabic: 95 sentences, 16 beats, 33 runs, 445.235 s, Gemini `ar-eg-training-8`.
- Source masters have 0 cut warnings; Arabic joins are 0.52–0.86 s.
- Captions: 121 English / 130 Arabic cues, absolute timing.
- Full unit suite: 1032 passed; Phase 6 integration tests: 19 passed.

But final acceptance failed because:

- No final V6 MP4s exist.
- Eight core spoken definitions are missing: `EN-N2`, `EN-N3`, `AR-N3`, `AR-N4`, `AR-N5`, `AR-N5b`, `AR-N6`, `AR-N7`; `EN-N6` is P1.
- Arabic missing lines require the approved hosted Gemini voice; no local matching voice exists.
- Visual blockers remain: linear-regression tables, whole-frame fade/carry/skeleton, classification leakage, Arabic s1, old-object staging, English closing recap.
- Audio/delivery conditions remain: English level/runtime/join hierarchy, Arabic 0.340 s section jump, ASR threshold/provenance.

English missing lines are locally producible with Kokoro. Arabic is blocked without explicit authorization for the approved voice.

## What to do next

Do not start by rendering. First:

1. Confirm the repository and output state.
2. Confirm whether any final MP4 exists.
3. Read the exact missing spoken lines in `PHASE_7_RENDER_REPORT.md` §3.
4. Follow `NEXT_STEPS_FOR_TEAM.md` in order.
5. If the team has not explicitly chosen a guided-overview downgrade, assume the intended product is the definition-complete lesson.
6. If a required line cannot be produced with the approved voice under the current authorization, stop and write a blocker report. Do not substitute a different voice.

## If you are asked to continue implementation

Work in small, verified steps:

- Inspect the relevant source and tests.
- Make a focused change.
- Run the relevant tests.
- Rebuild only the affected source artifacts.
- Re-run audio/visual/caption/bundle gates.
- Preserve V5 and all prior evidence.
- Never use `git add .`; review each file for secrets, size, and relevance.
- Never commit `.env`, `.venv`, `models/` weights, caches, or generated media.

## Expected deliverables for the next production pass

If the team authorizes the missing audio:

- New approved-voice lines inserted into the plans/builders.
- Rebuilt English/Arabic masters and downstream artifacts.
- Closed visual/audio conditions.
- Four final MP4s: English clean/captioned, Arabic clean/captioned.
- Final SRT/VTT.
- Render manifest, technical audit, and inspection frames.
- A fresh final acceptance report based on the actual MP4s.

Until then, keep the project status **FAIL / blocked** and `/goal` open.

When you have read the required files and inspected the repository, reply with:

1. The actual branch/HEAD and worktree state.
2. Whether any final V6 MP4 exists.
3. A concise summary of the blockers.
4. The smallest safe next action, with the exact files you would inspect or change.
