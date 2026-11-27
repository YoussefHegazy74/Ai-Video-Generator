"""Spoken-style narration warnings."""

from __future__ import annotations

from ai_video_generator.agents.scene_planning.naturalness import (
    narration_naturalness_issues,
)


def test_clean_egyptian_narration_has_no_warnings():
    text = (
        "خلينا نفهم الفكرة واحدة واحدة. عندنا متغير اسمه x، وده بيمثل القيمة "
        "اللي لسه مش عارفينها. بعد كده بنعوض في المعادلة."
    )
    assert narration_naturalness_issues(text, "ar-EG") == []


def test_formal_msa_markers_are_flagged():
    codes = {
        code
        for code, _ in narration_naturalness_issues(
            "يجب أن نفهم المفهوم، ويمكننا بعد ذلك حل المثال.", "ar-EG"
        )
    }
    assert "script.msa_register" in codes


def test_repeated_openings_are_flagged():
    text = "عشان كده بنقسم. عشان كده بنضرب. عشان كده بنجمع."
    codes = {
        code for code, _ in narration_naturalness_issues(text, "ar-EG")
    }
    assert "script.repeated_opening" in codes


def test_long_sentence_is_flagged():
    text = " ".join(["كلمة"] * 45) + "."
    codes = {
        code for code, _ in narration_naturalness_issues(text, "ar-EG")
    }
    assert "script.long_sentence" in codes


def test_english_robotic_phrasing_is_flagged():
    codes = {
        code
        for code, _ in narration_naturalness_issues(
            "In this lesson, we will learn. Furthermore, it is important to note.",
            "en",
        )
    }
    assert "script.robotic_phrasing" in codes


def test_repeated_خلينا_openings_are_flagged_even_twice():
    codes = {
        code
        for code, _ in narration_naturalness_issues(
            "خلينا نفهم الفكرة. خلينا نشوف المثال.", "ar-EG"
        )
    }
    assert "script.repeated_opening" in codes


def test_extended_msa_and_calque_markers_are_flagged():
    codes = {
        code
        for code, _ in narration_naturalness_issues(
            "سوف نقوم بشرح المفهوم، ويتم استخدام المثال في هذه الحالة.",
            "ar-EG",
        )
    }
    assert "script.msa_register" in codes
