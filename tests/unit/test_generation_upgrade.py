"""Tests for persistent generation policy, dynamic scope, and counter removal."""

from __future__ import annotations

from pathlib import Path

from ai_video_generator.agents.planning import (
    PLANNING_OUTPUT_SCHEMA,
    estimate_content_profile,
)
from ai_video_generator.agents.planning.planning_agent import PLANNING_SYSTEM_PROMPT
from ai_video_generator.agents.scene_planning.prompts import (
    SCRIPT_SYSTEM_PROMPT,
    WHITEBOARD_SYSTEM_PROMPT,
)
from ai_video_generator.agents.visual_design.prompts import VISUAL_SYSTEM_PROMPT
from ai_video_generator.ingestion.chunking import Chunk
from ai_video_generator.ingestion.pdf_parser import (
    ParsedDocument,
    ParsedPage,
    ParsedSection,
)
from ai_video_generator.prompts import (
    ANNOTATION_LAYOUT_POLICY,
    CORE_VIDEO_POLICY,
    DRAWING_POLICY,
    KEY_TAKEAWAY_POLICY,
    PREVIEW_POLICY,
    PROJECT_POLICY_VERSION,
    find_counter_patterns,
)
from ai_video_generator.video.visual_qa import _source_counter_hits

ROOT = Path(__file__).resolve().parents[2]


def _synthetic_document(word_count: int, section_count: int) -> ParsedDocument:
    text = " ".join(["deep", "learning", "representation"] * (word_count // 3 + 1))
    document = ParsedDocument(
        document_id="synthetic",
        title="Synthetic",
        source_path=ROOT / "data" / "uploads" / "synthetic.pdf",
        pages=[ParsedPage(1, text, "Section 1")],
    )
    document.sections = [
        ParsedSection(f"Section {index + 1}", 1, 1)
        for index in range(section_count)
    ]
    return document


def _chunk(document: ParsedDocument) -> Chunk:
    return Chunk(
        chunk_id="chunk-001",
        document_id=document.document_id,
        page_number=1,
        section_title="Section 1",
        text=document.full_text,
        char_count=len(document.full_text),
        token_estimate=len(document.full_text.split()),
        ordinal=1,
    )


def test_dynamic_content_profile_scales_with_document_size():
    short_doc = _synthetic_document(450, 2)
    long_doc = _synthetic_document(12_000, 14)
    short_profile = estimate_content_profile(short_doc, [_chunk(short_doc)])
    long_profile = estimate_content_profile(long_doc, [_chunk(long_doc)])
    assert short_profile.recommended_scene_count < long_profile.recommended_scene_count
    assert short_profile.recommended_max_seconds < long_profile.recommended_max_seconds
    assert 3 <= short_profile.recommended_scene_count <= 18


def test_planning_schema_is_dynamic():
    scenes = PLANNING_OUTPUT_SCHEMA["properties"]["scenes"]
    assert scenes["minItems"] == 3
    assert scenes["maxItems"] == 18
    assert "main_concept" in scenes["items"]["required"]
    assert "visual_focus" in scenes["items"]["required"]
    target = scenes["items"]["properties"]["target_duration_seconds"]
    assert target["minimum"] == 20
    assert target["maximum"] == 180


def test_persistent_policy_is_used_by_all_agent_prompts():
    assert PROJECT_POLICY_VERSION == "4.0.0"
    assert "PROJECT-WIDE GENERATION POLICY" in SCRIPT_SYSTEM_PROMPT
    assert "PROJECT-WIDE GENERATION POLICY" in WHITEBOARD_SYSTEM_PROMPT
    assert "PROJECT-WIDE GENERATION POLICY" in VISUAL_SYSTEM_PROMPT
    assert "PROJECT-WIDE GENERATION POLICY" in PLANNING_SYSTEM_PROMPT
    assert "WHITEBOARD DRAWING POLICY" in WHITEBOARD_SYSTEM_PROMPT
    assert "NARRATION / TEXT / DRAWING SYNCHRONIZATION POLICY" in WHITEBOARD_SYSTEM_PROMPT
    assert "CONTENT-DRIVEN DURATION POLICY" in PLANNING_SYSTEM_PROMPT
    assert "ONE-MAIN-CONCEPT PAGE COMPOSITION POLICY" in WHITEBOARD_SYSTEM_PROMPT
    assert "ONE-MAIN-CONCEPT PAGE COMPOSITION POLICY" in PLANNING_SYSTEM_PROMPT
    assert "SEMANTIC VISUAL AND EXPLANATION PLANNING POLICY" in VISUAL_SYSTEM_PROMPT
    assert "Never render scene counters" in SCRIPT_SYSTEM_PROMPT
    assert "ONE MAIN CONCEPT PER PAGE" in CORE_VIDEO_POLICY
    assert "2x2" in CORE_VIDEO_POLICY
    assert "Key Idea panel" in CORE_VIDEO_POLICY
    assert "write_label" in DRAWING_POLICY
    assert "draw_curve" in DRAWING_POLICY
    assert "draw_grid" in DRAWING_POLICY
    assert "ANNOTATION / DRAWING-VISIBILITY POLICY" in WHITEBOARD_SYSTEM_PROMPT
    assert "ANNOTATION / DRAWING-VISIBILITY POLICY" in VISUAL_SYSTEM_PROMPT
    assert "KEY TAKEAWAY READABILITY POLICY" in VISUAL_SYSTEM_PROMPT
    assert "transparent text" in ANNOTATION_LAYOUT_POLICY
    assert "18-22 px" in KEY_TAKEAWAY_POLICY
    assert "60 seconds" in PREVIEW_POLICY


def test_counter_detection_and_renderer_source_are_clean():
    matches = find_counter_patterns("Scene 1 / 08 and SCENE-001")
    assert "SCENE-001" in matches
    assert any("Scene 1 / 08" in match for match in matches)
    assert find_counter_patterns("Whiteboard lesson and key idea") == []
    assert _source_counter_hits(ROOT) == []
