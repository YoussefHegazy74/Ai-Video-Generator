"""Regression tests for structured narration and Arabic terminology planning."""

from __future__ import annotations

import copy
import hashlib
from dataclasses import replace

import pytest

from ai_video_generator.agents.orchestration.runtime_adapter import SceneRuntimeAdapter
from ai_video_generator.agents.scene_planning.pacing import compact_script_to_budget
from ai_video_generator.agents.scene_planning.prompts import build_script_prompt
from ai_video_generator.integrations.narration_synthesizer import (
    AzureSpeechNarrator,
    SingleVoicePronunciationNarrator,
)
from ai_video_generator.integrations.terminology import (
    ARABIC_TERMINOLOGY_VERSION,
    apply_arabic_terminology,
    plan_segment_speech,
    protected_spans,
)
from ai_video_generator.models.scene import (
    NARRATION_MODEL_VERSION,
    DeliveryIntent,
    NarrationSegment,
    ScenePlanningInput,
    SceneScript,
)
from ai_video_generator.models.visual_plan import VisualPlan
from ai_video_generator.video.scene_timing import DurationLimits, build_scene_timeline
from ai_video_generator.video.scene_contract import ScenePackage
from ai_video_generator.whiteboard.plan import WhiteboardPlan

LIMITS = DurationLimits(minimum_seconds=5.0, maximum_seconds=120.0)


def test_legacy_narration_segment_loads_with_defaults():
    legacy = {
        "segment_id": "seg-1",
        "text": "خلينا نفهم الفكرة.",
        "estimated_duration_seconds": 4.0,
        "key_point_ids": ["kp-1"],
    }
    segment = NarrationSegment.from_dict(legacy)
    assert segment.speech_text is None
    assert segment.visual_text is None
    assert segment.delivery_intent is DeliveryIntent.EXPLAIN
    assert segment.pause_hints == ()
    assert segment.emphasis_hints == ()
    assert segment.pronunciation_hints == ()
    assert segment.spoken_text == segment.text
    assert segment.visible_text == segment.text


def test_structured_narration_segment_round_trips():
    payload = {
        "segment_id": "seg-1",
        "text": "الـ Neural Network بتتعلم من البيانات.",
        "speech_text": "الشبكة العصبية بتتعلم من البيانات.",
        "visual_text": "Neural Network",
        "estimated_duration_seconds": 6.0,
        "key_point_ids": ["kp-1"],
        "delivery_intent": "emphasize",
        "pause_hints": [
            {"after_text": "البيانات.", "duration_ms": 420, "kind": "sentence"}
        ],
        "emphasis_hints": ["بتتعلم"],
        "pronunciation_hints": [
            {"term": "Neural Network", "spoken": "الشبكة العصبية"}
        ],
    }
    segment = NarrationSegment.from_dict(payload)
    assert segment.delivery_intent is DeliveryIntent.EMPHASIZE
    assert segment.pause_hints[0].duration_ms == 420
    assert segment.pronunciation_hints[0].term == "Neural Network"
    assert NarrationSegment.from_dict(segment.to_dict()) == segment


def test_scene_script_accepts_legacy_and_current_schema(script_payload):
    legacy = copy.deepcopy(script_payload)
    legacy["schema_version"] = "1.0"
    assert SceneScript.from_dict(legacy).schema_version == "1.0"

    current = copy.deepcopy(script_payload)
    current.pop("schema_version")
    script = SceneScript.from_dict(current)
    assert script.schema_version == "1.1"
    assert script.spoken_narration == script.narration
    assert script.visible_narration == script.narration


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("عندنا Neural Network بتتعلم.", "عندنا الشبكة العصبية بتتعلم."),
        ("بنستخدم Machine Learning.", "بنستخدم تعلّم الآلة."),
        ("الـ Deep Learning مهم.", "التعلّم العميق مهم."),
        ("بنستخدم Gradient Descent.", "بنستخدم الانحدار التدريجي."),
        ("الـ Loss Function بتقيس الخطأ.", "دالة الخطأ بتقيس الخطأ."),
        ("Weights and Bias مهمين.", "الأوزان والانحياز مهمين."),
        ("الـ Convolution و Kernel.", "عملية الالتفاف و النواة."),
        ("الـ Embedding والـ Token.", "التمثيل المتجهي والتوكن."),
        ("الـ API بترجع JSON.", "واجهة برمجة التطبيقات بترجع جيسون."),
    ],
)
def test_arabic_terminology_policy(source, expected):
    spoken, replacements = apply_arabic_terminology(source)
    assert spoken == expected
    assert replacements
    assert all(item.arabic for item in replacements)


def test_english_narration_is_never_terminology_mapped():
    text = "The Neural Network uses Gradient Descent and a Learning Rate."
    plan = plan_segment_speech(text, language="en")
    assert plan.speech_text == text
    assert plan.replacements == ()
    assert plan.source == "verbatim"


def test_explicit_speech_text_wins_and_is_traceable():
    plan = plan_segment_speech(
        "الـ Neural Network بتتعلم.",
        language="ar-EG",
        explicit_speech_text="الشبكة العصبية بتتعلم.",
        explicit_visual_text="Neural Network",
    )
    assert plan.speech_text == "الشبكة العصبية بتتعلم."
    assert plan.visual_text == "Neural Network"
    assert plan.source == "explicit"


def test_code_math_and_identifiers_are_protected():
    source = (
        "اكتب model.fit(x_train, y_train) وبعدها Learning Rate = 0.01. "
        "المعادلة $Neural Network = f(x)$ والرابط https://api.example.com/JSON."
    )
    spoken, _ = apply_arabic_terminology(source)
    assert "model.fit(x_train, y_train)" in spoken
    assert "Learning Rate = 0.01" in spoken
    assert "$Neural Network = f(x)$" in spoken
    assert "https://api.example.com/JSON" in spoken
    spans = protected_spans(source)
    assert spans


def test_article_prefix_is_removed_for_mapped_terms():
    assert apply_arabic_terminology("الـ CNN")[0] == "الشبكة العصبية الالتفافية"
    assert apply_arabic_terminology("والـ API")[0] == "وواجهة برمجة التطبيقات"


def test_runtime_adapter_exposes_speech_visual_and_delivery(
    planning_input, script_payload, whiteboard_payload
):
    preferences = replace(planning_input.preferences, language="ar-EG")
    arabic_input = ScenePlanningInput(
        lesson_id=planning_input.lesson_id,
        scene=planning_input.scene,
        preferences=preferences,
        selected_pages=planning_input.selected_pages,
    )
    payload = copy.deepcopy(script_payload)
    payload["language"] = "ar-EG"
    payload["segments"][0].update(
        {
            "text": "عندنا Neural Network بتتعلم من البيانات.",
            "delivery_intent": "example",
        }
    )
    script = SceneScript.from_dict(payload)
    whiteboard = WhiteboardPlan.from_dict(copy.deepcopy(whiteboard_payload))
    package = ScenePackage(
        lesson_id=arabic_input.lesson_id,
        scene_id=script.scene_id,
        script=script,
        visual=VisualPlan.from_dict(
            {
                "scene_id": script.scene_id,
                "items": [
                    {
                        "visual_id": "vis-1",
                        "purpose": "explain_concept",
                        "kind": "diagram",
                        "description": "Show the network.",
                        "segment_ids": ["seg-1"],
                        "key_point_ids": ["kp-1"],
                        "source_ids": ["src-1"],
                    }
                ],
            }
        ),
        whiteboard=whiteboard,
        timeline=build_scene_timeline(
            script,
            LIMITS,
            target_duration_seconds=arabic_input.scene.target_duration_seconds,
        ),
        source_excerpts=arabic_input.scene.source_excerpts,
    )

    scene = SceneRuntimeAdapter().adapt_scene(
        package, arabic_input.scene, scene_index=0, language="ar-EG"
    )

    assert "Neural Network" in scene.narration
    assert "Neural Network" not in scene.spoken_narration
    assert "الشبكة العصبية" in scene.spoken_narration
    assert scene.speech_narration is not None
    assert scene.speech_narration_sha256 == hashlib.sha256(
        scene.spoken_narration.encode("utf-8")
    ).hexdigest()
    assert scene.narration_segments[0].delivery_intent == "example"
    assert scene.narration_segments[0].visual_text == (
        "عندنا Neural Network بتتعلم من البيانات."
    )
    assert scene.narration_segments[0].terminology_source == "terminology_map"
    assert scene.narration_segments[0].key_point_ids == ["kp-1"]


def test_runtime_adapter_skips_duplicate_math_exact_text(
    planning_input, script_payload, whiteboard_payload
):
    script = SceneScript.from_dict(copy.deepcopy(script_payload))
    whiteboard = WhiteboardPlan.from_dict(copy.deepcopy(whiteboard_payload))
    package = ScenePackage(
        lesson_id=planning_input.lesson_id,
        scene_id=script.scene_id,
        script=script,
        visual=VisualPlan.from_dict(
            {
                "scene_id": script.scene_id,
                "items": [
                    {
                        "visual_id": "vis-1",
                        "purpose": "explain_concept",
                        "kind": "diagram",
                        "description": "Show equal parts.",
                        "segment_ids": ["seg-1"],
                        "key_point_ids": ["kp-1"],
                        "source_ids": ["src-1"],
                        "exact_text": [
                            "1/2 = 2/4",
                            "1/2",
                            "2/4",
                            "×2",
                            "Keep this label",
                        ],
                    }
                ],
            }
        ),
        whiteboard=whiteboard,
        timeline=build_scene_timeline(
            script,
            LIMITS,
            target_duration_seconds=planning_input.scene.target_duration_seconds,
        ),
        source_excerpts=planning_input.scene.source_excerpts,
    )

    scene = SceneRuntimeAdapter().adapt_scene(
        package, planning_input.scene, scene_index=0
    )
    texts = [element.text for element in scene.visual.text_elements]
    assert "1/2 = 2/4" in texts
    assert "1/2" not in texts
    assert "2/4" not in texts
    assert "×2" not in texts
    assert "Keep this label" in texts


def test_compaction_drops_stale_speech_text_and_hints(script_payload):
    payload = copy.deepcopy(script_payload)
    payload["segments"][0].update(
        {
            "speech_text": "A neural network is like a football team.",
            "visual_text": "A neural network is like a football team.",
            "pause_hints": [
                {"after_text": "This sentence is removed.", "duration_ms": 200}
            ],
            "emphasis_hints": ["This sentence is removed."],
            "pronunciation_hints": [{"term": "This sentence is removed."}],
        }
    )
    payload["segments"][0]["text"] = (
        "A neural network is like a football team. "
        "This sentence is removed."
    )
    script = SceneScript.from_dict(payload)
    compacted = compact_script_to_budget(script, max_words=script.word_count - 2)
    first = compacted.segments[0]
    assert "This sentence is removed." not in first.text
    assert first.speech_text is None
    assert first.visual_text is None
    assert first.pause_hints == ()
    assert first.emphasis_hints == ()
    assert first.pronunciation_hints == ()


def test_scene_cache_key_changes_with_speech_and_delivery_metadata():
    from ai_video_generator.services.scene_generation_service import (
        SceneGenerationService,
    )
    from ai_video_generator.video.generation_contract import SceneSpec, VisualSpec

    class _Provider:
        cache_identity = {"provider": "test", "renderer": "test"}

    service = SceneGenerationService(
        _Provider(), storage=object(), media_tools=object()
    )

    def make(speech: str, intent: str = "explain") -> SceneSpec:
        return SceneSpec(
            scene_id="scene-001",
            scene_index=0,
            title="Fractions",
            learning_objective="Understand a fraction.",
            narration="الـ Neural Network بتتعلم.",
            speech_narration=speech,
            narration_segments=[
                {
                    "segment_id": "seg-1",
                    "text": "الـ Neural Network بتتعلم.",
                    "speech_text": speech,
                    "visual_text": "Neural Network",
                    "delivery_intent": intent,
                    "estimated_duration_seconds": 4.0,
                }
            ],
            language="ar-EG",
            visual=VisualSpec(instructions=["Show the concept."]),
            target_duration_seconds=10.0,
        )

    first = service._scene_cache_key(make("الشبكة العصبية بتتعلم."), 10.0)
    second = service._scene_cache_key(
        make("الشبكة العصبية بتتعلم.", intent="emphasize"), 10.0
    )
    third = service._scene_cache_key(make("الشبكة العصبية بتفهم."), 10.0)
    assert first != second
    assert first != third


def test_output_schema_accepts_structured_metadata(script_payload):
    jsonschema = pytest.importorskip("jsonschema")
    from ai_video_generator.agents.scene_planning.schemas import (
        SCENE_SCRIPT_OUTPUT_SCHEMA,
    )

    payload = copy.deepcopy(script_payload)
    payload["segments"][0].update(
        {
            "speech_text": "A neural network is like a football team.",
            "visual_text": "Neural Network",
            "delivery_intent": "example",
            "pause_hints": [
                {"after_text": "team.", "duration_ms": 300, "kind": "sentence"}
            ],
            "emphasis_hints": ["football team"],
            "pronunciation_hints": [{"term": "Neural Network"}],
        }
    )
    jsonschema.validate(payload, SCENE_SCRIPT_OUTPUT_SCHEMA)


def test_script_prompt_includes_structured_narration_guidance(
    planning_input, script_payload
):
    prompt = build_script_prompt(planning_input)
    assert "1.5.1" in prompt.user_prompt
    assert "speech_text" in prompt.system_prompt
    assert "visual_text" in prompt.system_prompt
    assert "delivery_intent" in prompt.system_prompt
    assert "pause_hints" in prompt.system_prompt
    assert "pronunciation_hints" in prompt.system_prompt
    assert "English canonical -> Arabic spoken" in prompt.user_prompt
    assert "Neural Network -> الشبكة العصبية" in prompt.user_prompt


def test_narrator_cache_identity_includes_narration_versions():
    class _Base:
        name = "base"

        def available(self):
            return True

        def synthesize(self, text, output_path, *, timeout_seconds=60.0):
            raise AssertionError("not called")

        @property
        def cache_identity(self):
            return {"narrator": "base"}

    identity = SingleVoicePronunciationNarrator(_Base()).cache_identity
    versions = identity["narration_versions"]
    assert versions["narration_model"] == NARRATION_MODEL_VERSION
    assert versions["arabic_terminology"] == ARABIC_TERMINOLOGY_VERSION
    assert versions["egyptian_lexicon"] == "egyptian_lexicon_v1"
    assert versions["speech_text"]


def test_azure_missing_credentials_are_blocked_without_network(monkeypatch, tmp_path):
    from ai_video_generator.core.exceptions import TtsUnavailableError

    monkeypatch.delenv("AZURE_SPEECH_KEY", raising=False)
    monkeypatch.delenv("AZURE_SPEECH_REGION", raising=False)
    narrator = AzureSpeechNarrator(language="ar-EG")
    assert narrator.available() is False
    with pytest.raises(TtsUnavailableError, match="credentials are missing"):
        narrator.synthesize("نص", tmp_path / "out.wav", timeout_seconds=5)


def test_azure_ssml_uses_same_voice_pace_and_pronunciation_metadata():
    narrator = AzureSpeechNarrator(
        language="ar-EG",
        same_voice_strategy="phoneme",
        pace_factor=0.95,
    )
    ssml = narrator._ssml("عندنا Neural Network")
    assert ssml.count("<voice ") == 1
    assert '<prosody rate="-5%">' in ssml
    assert "<phoneme" in ssml
    assert narrator.cache_identity["pace_factor"] == 0.95
