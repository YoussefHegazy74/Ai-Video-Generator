# Egyptian Arabic Pronunciation Quality — Engineering Report

**Date:** 2026-11-21  
**Branch:** `integration/full-team-integration`  
**HEAD:** `b99c481` (unchanged; no commits or pushes)  
**Benchmark:** `egyptian-pronunciation-v2`  
**Audit version:** `egyptian_pronunciation_audit_v1`  
**Lexicon:** `egyptian_lexicon_v1`  
**Speech layer:** `egyptian_speech_v2`

## 1. Confirmed human-reported issue

The operator reported that Egyptian Arabic pronunciation is still inaccurate and
specifically identified **`النهارده`** as pronounced incorrectly.

This is treated as a confirmed human report, not as something derived from
spelling.

Reference forms:

| Item | Value |
|---|---|
| Written | `النهارده` |
| Egyptian IPA | `/il.na.haːɾ.da/` |
| Narrow Cairo form | `[ɪnːɑˈhɑɾdɑ]` |
| Stress | second syllable `ˈhɑɾ` |
| Reference | https://en.wiktionary.org/wiki/النهارده |

The reference shows the article assimilating to `n` and the final word ending in
`-a`, not an MSA-style final `-h`. The previous pipeline sent the undiacritized
spelling directly to Edge, so the voice had no explicit guidance.

## 2. Reference-verified and suspected audit

### Reference-verified entries

| Word | Egyptian IPA | Reference |
|---|---|---|
| `دلوقتي` | `/dil.waʔ.ti/`, `[delˈwæʔti]` | Wiktionary |
| `إزاي` | `/iz.zaːj/`, `[ezˈzæːj]` | Wiktionary |
| `عشان` | `/ʕaˈʃaːn/` | Wiktionary |
| `الفكرة` | `/ˈfik.ra/`, `[ˈfɪk.rɐ]` | Wiktionary |

These are used as speech-only forms. They were not verified by a human listener
in this session.

### Suspected issues requiring listening

| Word / feature | Target | Risk |
|---|---|---|
| `بنستخدم` | `بِنِسْتَخْدِم` | Prefix vowels and stress may differ. |
| `هنشوف` | `هَنشُوف` | Egyptian future marker `han-`; verify. |
| `بيحصل` | `بِيحْصَل` | The y-prefix is often reduced; verify. |
| `محتاجين` | `مِحْتَاجِين` | Egyptian `ج` is `/g/`, not `/dʒ/`. |
| `الطريقة` | `الطَّرِيقَة` | Egyptian `ق` is usually `/ʔ/`, not `/q/`. |
| `تقريبًا` | `تَقْرِيبًا` | Same `ق` risk. |
| `بالتالي` | `بِتَّالِي` | Article assimilation; the Edge form keeps `بِالتَّالِي`. |
| `النتيجة` | `النَّتِيجَة` | Egyptian `ج` is `/g/`, not `/dʒ/`. |
| `كده`, `لسه`, `برضه`, `خلاص`, `أوي`, `شوية`, `يعني`, `ممكن`, `لازم`, `بكرة`, `امبارح` | Diacritized forms | Everyday vocabulary; not yet listened to. |

### Letter-to-sound risks

These are structural limitations of an MSA-trained voice, not words that a
dictionary entry can always fix:

| Letter | MSA | Egyptian | Examples |
|---|---|---|---|
| `ج` | `/dʒ/` | `/g/` | `النتيجة`, `محتاجين`, `حاجة` |
| `ق` | `/q/` | `/ʔ/` in Cairo | `الطريقة`, `تقريبًا`, `قوي` |
| `ث/ذ` | `/θ/`, `/ð/` | often `/t/`, `/d/`, `/s/`, `/z/` | `ثلاثة`, `ده` |
| final `ـه/ـة` | context-dependent | usually `-a` in these words | `النهارده`, `الفكرة` |

No claim is made that Edge is wrong in every context. These are hypotheses for
the listening review.

## 3. Pronunciation lexicon

Module: `src/ai_video_generator/integrations/egyptian_lexicon.py`.

Each entry contains:

- canonical written form;
- natural Egyptian spoken form;
- diacritized form;
- optional Edge-specific form;
- optional IPA;
- context and part of speech;
- confidence and evidence status;
- example sentence;
- reference and notes;
- spelling aliases.

Evidence statuses:

- `confirmed_human` — `النهارده` (operator report).
- `reference_verified` — Wiktionary-backed forms.
- `suspected` — plausible Egyptian forms not yet heard.
- `unverified` — never auto-applied.

The logged version is `egyptian_lexicon_v1` and is part of the narration cache
identity.

## 4. Speech normalization behavior

`egyptian_speech_v2` applies the lexicon only to provider input:

1. The visible/canonical text is read-only.
2. English narration is never touched.
3. Code fences, inline code, LaTeX, URLs, emails, identifiers, function calls,
   and simple equations are protected by the terminology layer's span mask.
4. Matching is whole-word and longest-first.
5. Arabic conjunction/preposition prefixes (`و`, `ف`, `ل`, `ب`, `ك`) are
   preserved while the stem is mapped: `وإزاي` → `وإِزَّاي`.
6. Safe mode applies only `confirmed_human` and `reference_verified` entries.
7. Extended mode additionally applies suspected entries for evaluation only.
8. The existing `خلينا نفهم` → `خَلّينا نِفهم` regression form remains.
9. Every replacement is recorded with canonical form, spoken form, status,
   confidence, and character span.
10. The lexicon version and speech-layer version are in cache identity, so old
    audio is not reused after a pronunciation change.

The default production strategy is now `lexicon` (safe). `single` remains the
untouched baseline, and `lexicon_extended` is an experimental comparison.

## 5. Provider capabilities

| Provider | Egyptian voice | Pronunciation control | Expressive style | Licensing | Status |
|---|---|---|---|---|---|
| Edge `ar-EG-SalmaNeural` / `ShakirNeural` | Native Egyptian neural voices | Text, rate, pitch, volume; **no SSML phoneme API** | No documented style API | No documented commercial grant | Experimental; benchmark generated |
| Azure `ar-EG-SalmaNeural` / `ShakirNeural` | Native Egyptian neural voices | SSML `<sub>`/`<phoneme>` implemented | Published language table lists no speaking-style support for these `ar-EG` voices | Azure commercial terms; $15/1M chars, 0.5M free/month | **BLOCKED_CONFIGURATION** |
| ElevenLabs | Arabic supported; Egyptian voices are community/clone-based, no documented `ar-EG` TTS locale | Voice settings and clones exist, not integrated here | Unverified for Egyptian Arabic | Commercial; no key/account changes | **NOT INTEGRATED / BLOCKED** |
| Google Cloud | `ar-XA` MSA only | — | — | Commercial | Rejected for Egyptian |
| Amazon Polly | Arabic, no verified Egyptian locale | — | — | Commercial | Not integrated |
| Piper `ar_JO-kareem` | Jordanian/MSA | Text-length scale | — | Voice-data license unclear | Fallback only |

References:

- Microsoft language support: https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support
- Microsoft SSML pronunciation: https://learn.microsoft.com/en-us/azure/ai-services/speech-service/speech-synthesis-markup-pronunciation
- ElevenLabs Arabic TTS: https://elevenlabs.io/text-to-speech/arabic

Edge cannot accept IPA/phoneme markup through the current adapter. The only
available lever is speech-only spelling and diacritics. Azure could accept
phoneme/alias markup, but the live service is blocked on credentials. This is
the central technical limitation: no amount of prompting makes Edge support a
phoneme alphabet it does not expose.

## 6. Fixed benchmark

Directory: `artifacts/audio_quality/egyptian-pronunciation-v2/`

- Canonical script SHA-256:
  `006c19d1a8ae096858912e95b10e3d8313b32ab9a3787e8379b17b33b57d1174`
- Difficult-word script SHA-256:
  `baec312935ca19a5cc7cec26eadb42a866f9cf5c04701cb5eb9b7bce9b0d9c58`
- Canonical script is identical for every candidate.
- Every candidate records exact `speech_text` and its SHA-256.
- Each candidate has a full-script WAV, a connected difficult-speech WAV, and
  eight isolated-word WAVs.
- The first benchmark at `egyptian-pronunciation-v1` is preserved as an earlier
  experiment; v2 uses the final safe/extended policy.

### Candidates and metrics

| Candidate | Strategy | Voice | Duration | Silence | Max pause | Status |
|---|---|---|---:|---:|---:|---|
| Edge Salma baseline | `single` | Salma | 114.02 s | 28.4% | 1.26 s | generated |
| Edge Salma safe lexicon | `lexicon` | Salma | 114.46 s | 28.4% | 1.24 s | generated |
| Edge Salma extended lexicon | `lexicon_extended` | Salma | 114.10 s | 28.4% | 1.28 s | generated |
| Edge Salma diacritized variant | `lexicon_diacritized` | Salma | 114.18 s | 28.4% | 1.24 s | generated |
| Edge Salma ta-marbuta variant | `lexicon_tamarbuta` | Salma | 114.24 s | 28.3% | 1.24 s | generated |
| Edge Shakir safe lexicon | `lexicon` | Shakir | 101.54 s | 30.3% | 1.24 s | generated |
| Azure Salma same-voice lexicon | `azure_same_voice_lexicon` | Salma | — | — | — | **BLOCKED** |

All generated WAVs decode and have non-zero audio. No clipping is reported.

### Exact WAV paths

Main samples:

- `artifacts/audio_quality/egyptian-pronunciation-v2/edge-salma-baseline.wav`
- `artifacts/audio_quality/egyptian-pronunciation-v2/edge-salma-lexicon-safe.wav`
- `artifacts/audio_quality/egyptian-pronunciation-v2/edge-salma-lexicon-extended.wav`
- `artifacts/audio_quality/egyptian-pronunciation-v2/edge-salma-lexicon-diacritized.wav`
- `artifacts/audio_quality/egyptian-pronunciation-v2/edge-salma-lexicon-tamarbuta.wav`
- `artifacts/audio_quality/egyptian-pronunciation-v2/edge-shakir-lexicon-safe.wav`

Connected difficult speech: the same names with `-difficult.wav`.

Isolated words: the same names with `-word-00.wav` through
`-word-07.wav` (the first is `النهارده`).

### Isolated `النهارده` evidence

| Candidate | Isolated duration | Energy peaks | SHA-256 prefix |
|---|---:|---:|---|
| Baseline `النهارده` | 0.99 s | 5 | `3701afba16d4` |
| Safe `إنَّهَارْدَة` | 0.71 s | 4 | `a38fa0099171` |
| Diacritized `النَّهَارْدَة` | 0.71 s | 4 | `dfe9a5d3b320` |
| Ta-marbuta `النهاردة` | 0.77 s | 5 | `a892bc1bbd30` |
| Shakir safe | 0.75 s | 4 | `b3bd4d6cacc5` |

The reference form `/il.na.haːɾ.da/` has four syllable nuclei. The safe and
diacritized forms produced four energy peaks; the baseline and ta-marbuta forms
produced five. This is supporting acoustic evidence only, not a human
correctness verdict.

A dynamic-time-warping comparison of log-band spectrograms gave:

- same-text repeat control: `0.170`
- baseline vs safe: `1.850`
- baseline vs diacritized: `1.686`
- safe vs ta-marbuta: `1.902`

The variants are acoustically distinct; Edge is not ignoring the forms. Which
one sounds correct remains a listening decision.

## 6.1 Real production-path sample

A short Arabic lesson was generated with the new default
(`pronunciation_strategy: lexicon`) to verify the renderer→narrator path:

- Job: `pronunciation-ar-sample-v2-20261121`
- Video: `artifacts/jobs/pronunciation-ar-sample-v2-20261121/final/final.mp4`
- Duration: 52.885 s, 640×360/12 fps (short integration sample, not a parity run).
- Scene manifest `scene-002` records:
  - `egyptian_lexicon_version = egyptian_lexicon_v1`
  - replacement `عشان` → `عَشَان` with status `reference_verified`
  - a provider speech hash different from the pre-lexicon speech hash
- Scene `scene-001` has no replacement and its hashes match.

This proves the lexicon is applied in the real generation path, not only in the
benchmark script. Human listening is still required.

The earlier `pronunciation-ar-sample-v1-20261121` is preserved; it was generated
before the provider manifest trace was added.

## 7. Human evaluation page

Path: `artifacts/audio_quality/egyptian-pronunciation-v2/index.html`  
Screenshot: `artifacts/audio_quality/egyptian-pronunciation-v2/evaluation-page.png`

```bash
cd artifacts/audio_quality/egyptian-pronunciation-v2
python -m http.server 8767
# open http://127.0.0.1:8767/
```

Page features:

- 7 candidate cards.
- 60 playable audio elements: full script, connected difficult speech, and 8
  isolated words per generated candidate.
- Exact canonical script and exact spoken form for each word.
- 10 rating dimensions including vowels, consonants, stress, naturalness,
  technical terms, and overall suitability.
- **Words pronounced incorrectly** field for exact word reporting.
- Comments, unacceptable flag, local save, and JSON export.
- No automatic winner.

Browser smoke test: 7 cards, 60 audio players, 48 isolated-word blocks, 7
mispronounced-word fields, 1 BLOCKED Azure card, zero console errors.

**Human listening status: PENDING.** No winner is selected.

## 8. Tests

Full suite: **869 passed, 3 dependency-deprecation warnings**.

`compileall`, benchmark `eval.js` syntax, and `git diff --check` pass.

New tests:

- `tests/unit/test_egyptian_lexicon.py` — 11 tests: reported word, evidence
  statuses, safe/extended split, prefixes, word boundaries, protected spans,
  English preservation, visible-text immutability, wrapper integration, cache
  version.
- `tests/unit/test_pronunciation_quality_benchmark.py` — fixed hashes, candidate
  order, audit words, report validation.
- Updated `tests/unit/test_audio_evaluation.py` for isolated-word rendering and
  the incorrect-word field.
- Updated factory/version tests for `egyptian_speech_v2` and the default
  `lexicon` strategy.

## 9. Status separation

### Implemented and tested

- Versioned Egyptian lexicon.
- Safe default with confirmed/reference-verified entries only.
- Extended evaluation mode for suspected entries.
- Whole-word, prefix-aware, protected-span normalization.
- Isolated-word and connected-speech benchmark.
- Exact speech-text hashes and cache identity.
- Human page with incorrect-word reporting.
- Prompt version `1.5.1` with stronger MSA-avoidance guidance.

### Implemented but not live-verified

- Azure same-voice phoneme/alias synthesis (credentials missing).
- Whether Edge's `إنَّهَارْدَة` or `النَّهَارْدَة` is the better rendering of
  `النهارده`.
- Whether extended suspected entries improve or harm each word.
- Whether `ج` and `ق` can be corrected by Edge text forms at all.

### Requires human listening

- Egyptian authenticity.
- Vowel and stress correctness for every target word.
- Technical-term pronunciation.
- Conversational intonation and question delivery.
- Selection between safe, extended, diacritic, and ta-marbuta candidates.
- Whether the 5% slower pace remains natural.

### Blocked

- Azure real audio: `AZURE_SPEECH_KEY` / `AZURE_SPEECH_REGION` absent.
- ElevenLabs: no key, not integrated, no account changes.
- Edge commercial licensing: unresolved.

## 10. Recommended listening order

1. Isolated `النهارده` in baseline, safe, diacritized, and ta-marbuta.
2. The connected difficult-word sample for the same candidates.
3. The full script, safe vs baseline.
4. The full script, safe vs extended; report any word that gets worse.
5. Shakir safe, to decide whether voice identity alone is better.
6. Only then consider a production default beyond the current safe lexicon.

## 11. Remaining blockers

- No human has rated the new page.
- No real Azure sample exists.
- Edge may still use MSA letter-to-sound rules for `ج` and `ق` regardless of
  diacritics. If listening confirms that, the next step is a licensed provider
  with true Egyptian phoneme control, not more spelling variants.
- The visual renderer and 30-minute videos were not regenerated; this mission
  is audio-only.
