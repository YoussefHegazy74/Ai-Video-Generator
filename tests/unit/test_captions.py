"""Caption timing and syntax tests."""

from __future__ import annotations

from ai_video_generator.video.captions import (
    build_caption_cues,
    to_srt,
    to_vtt,
    validate_cues,
)


def _concepts(text: str, duration: float = 8.0, language: str = "en") -> list[dict]:
    return [
        {
            "concept_id": "test",
            "hold_seconds": 3.0,
            "sentences": [
                {"sentence": text, "duration_seconds": duration},
            ],
        }
    ]


def test_short_sentence_becomes_one_bounded_cue():
    cues = build_caption_cues(
        _concepts("A label is the answer we want to predict.", duration=5.0),
        language="en",
    )
    assert len(cues) == 1
    assert cues[0].start == 0.0
    assert cues[0].end == 5.0
    assert "\n" not in cues[0].text
    assert validate_cues(cues, duration=8.0) == []


def test_long_sentence_splits_at_clauses_and_stays_ordered():
    text = (
        "Calibration asks whether predicted probabilities match observed "
        "frequencies, and a model that says 0.9 should be correct about "
        "90 percent of the time among examples where it says 0.9."
    )
    cues = build_caption_cues(_concepts(text, duration=9.0), language="en")
    assert len(cues) >= 2
    assert cues[0].start == 0.0
    assert cues[-1].end == 9.0
    assert all(cue.end > cue.start for cue in cues)
    assert validate_cues(cues, duration=12.0) == []


def test_arabic_cues_are_utf8_and_line_bounded():
    text = (
        "الـ Calibration سؤال مختلف عن الـ Ranking، والـ Model اللي بيقول "
        "0.9 لازم يكون صح حوالي 90% من المرات."
    )
    cues = build_caption_cues(_concepts(text, duration=8.0), language="ar-EG")
    assert cues
    assert "Calibration" in cues[0].text
    assert all(len(line) <= 46 for cue in cues for line in cue.text.splitlines())
    assert validate_cues(cues, duration=11.0) == []


def test_srt_and_vtt_are_valid_containers():
    cues = build_caption_cues(
        _concepts("Classification predicts a category.", duration=5.0),
        language="en",
    )
    srt = to_srt(cues)
    vtt = to_vtt(cues)
    assert srt.startswith("1\n00:00:00,000 --> 00:00:05,000")
    assert "Classification predicts a category." in srt
    assert vtt.startswith("WEBVTT")
    assert "00:00:00.000 --> 00:00:05.000" in vtt


def test_cue_validation_rejects_overlap_and_empty_text():
    from ai_video_generator.video.captions import CaptionCue

    errors = validate_cues(
        [CaptionCue(0.0, 2.0, "one"), CaptionCue(1.5, 3.0, "")],
        duration=5.0,
    )
    assert any("overlaps" in error for error in errors)
    assert any("empty" in error for error in errors)
