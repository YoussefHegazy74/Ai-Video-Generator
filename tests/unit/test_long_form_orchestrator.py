"""Tests for resumable long-form chapter orchestration and assembly."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_video_generator.core.settings import load_settings
from ai_video_generator.long_form.models import LongFormChapter, LongFormLessonPlan
from ai_video_generator.long_form.orchestrator import (
    ChapterRunResult,
    LongFormError,
    LongFormOrchestrator,
    LongFormQuotaExhausted,
)
from ai_video_generator.video.media_probe import FFmpegTools

from tests.helpers import create_test_clip


def _settings(tmp_path: Path):
    settings = load_settings()
    return settings.model_copy(
        update={
            "storage": settings.storage.model_copy(
                update={"root": tmp_path / "artifacts"}
            )
        }
    )


def _plan(requested: float = 2.0, *, source_sha: str = "a" * 64) -> LongFormLessonPlan:
    chapters = [
        LongFormChapter(
            chapter_id="ch01",
            sequence=1,
            title="First chapter",
            page_start=1,
            page_end=1,
            source_pages=[1],
            source_excerpt_ids=["src-p1"],
            learning_objectives=["Explain the first idea."],
            concepts=["first"],
            target_duration_seconds=1.0,
            expected_scene_count=1,
        ),
        LongFormChapter(
            chapter_id="ch02",
            sequence=2,
            title="Second chapter",
            page_start=2,
            page_end=2,
            source_pages=[2],
            source_excerpt_ids=["src-p2"],
            learning_objectives=["Explain the second idea."],
            concepts=["second"],
            target_duration_seconds=1.0,
            expected_scene_count=1,
            dependencies=["ch01"],
        ),
    ]
    return LongFormLessonPlan(
        lesson_id="lesson-long",
        title="Long lesson",
        document_id="doc",
        source_sha256=source_sha,
        requested_duration_seconds=requested,
        chapters=chapters,
    )


def _runner(
    tools: FFmpegTools,
    calls: list[str],
    *,
    fail_on: str | None = None,
    quota_on: str | None = None,
):
    def run(plan, chapter, *, output_dir, job_id, cancellation_check):
        calls.append(chapter.chapter_id)
        if quota_on == chapter.chapter_id:
            raise RuntimeError("monthly quota exhausted")
        if fail_on == chapter.chapter_id:
            raise RuntimeError("temporary chapter failure")
        path = create_test_clip(
            output_dir / "source.mp4",
            tools,
            duration=1.0,
            width=160,
            height=90,
            fps=10,
        )
        return ChapterRunResult(status="completed", final_video=path)

    return run


def test_run_assembles_chapters_and_reports_duration(tmp_path):
    tools = FFmpegTools()
    calls: list[str] = []
    orchestrator = LongFormOrchestrator(
        _plan(),
        _settings(tmp_path),
        tmp_path / "workflow",
        job_id="job-long-001",
        chapter_runner=_runner(tools, calls),
        ffmpeg_tools=tools,
    )

    state = orchestrator.run()

    assert state["status"] == "completed"
    assert calls == ["ch01", "ch02"]
    final = Path(state["final_video"])
    assert final.is_file()
    assert state["measured_duration_seconds"] == pytest.approx(2.0, abs=0.25)
    report = orchestrator.output_dir / "quality_report.json"
    assert report.is_file()
    assert (orchestrator.output_dir / "long_form_manifest.json").is_file()
    import json

    quality = json.loads(report.read_text(encoding="utf-8"))
    checks = {item["check_id"]: item["status"] for item in quality["checks"]}
    assert checks["media.decode"] == "pass"
    assert checks["audio.levels"] in {"pass", "warning"}
    assert quality["actual_audio_duration_seconds"] is not None
    assert quality["chapter_count"] == 2
    assert quality["scene_count"] is None or quality["scene_count"] >= 0
    assert quality["duration_pass"] is True
    assert quality["transition_seconds"] is not None


def test_resume_reuses_completed_chapters(tmp_path):
    tools = FFmpegTools()
    calls: list[str] = []
    settings = _settings(tmp_path)
    plan = _plan()
    output = tmp_path / "workflow"

    first = LongFormOrchestrator(
        plan,
        settings,
        output,
        job_id="job-long-002",
        chapter_runner=_runner(tools, calls),
        ffmpeg_tools=tools,
    )
    first.run()
    assert calls == ["ch01", "ch02"]

    second = LongFormOrchestrator(
        plan,
        settings,
        output,
        job_id="job-long-002",
        chapter_runner=_runner(tools, calls),
        ffmpeg_tools=tools,
    )
    state = second.run()

    assert state["status"] == "completed"
    assert calls == ["ch01", "ch02"]


def test_failure_preserves_earlier_chapters_and_resumes_later(tmp_path):
    tools = FFmpegTools()
    calls: list[str] = []
    settings = _settings(tmp_path)
    plan = _plan()
    output = tmp_path / "workflow"

    failing = LongFormOrchestrator(
        plan,
        settings,
        output,
        job_id="job-long-003",
        chapter_runner=_runner(tools, calls, fail_on="ch02"),
        ffmpeg_tools=tools,
    )
    with pytest.raises(LongFormError, match="ch02"):
        failing.run()
    assert calls == ["ch01", "ch02"]
    saved = failing.state.chapters["ch01"]
    assert saved["status"] == "completed"

    calls.clear()
    resumed = LongFormOrchestrator(
        plan,
        settings,
        output,
        job_id="job-long-003",
        chapter_runner=_runner(tools, calls),
        ffmpeg_tools=tools,
    )
    state = resumed.run()

    assert state["status"] == "completed"
    assert calls == ["ch02"]
    assert resumed.state.chapters["ch01"]["status"] == "completed"


def test_quota_exhaustion_stops_with_completed_chapters(tmp_path):
    tools = FFmpegTools()
    calls: list[str] = []
    orchestrator = LongFormOrchestrator(
        _plan(),
        _settings(tmp_path),
        tmp_path / "workflow",
        job_id="job-long-004",
        chapter_runner=_runner(tools, calls, quota_on="ch02"),
        ffmpeg_tools=tools,
    )

    with pytest.raises(LongFormQuotaExhausted):
        orchestrator.run()
    assert orchestrator.state.chapters["ch01"]["status"] == "completed"
    assert orchestrator.state.chapters["ch02"]["status"] == "failed"


def test_cancellation_before_first_chapter_writes_cancelled_state(tmp_path):
    tools = FFmpegTools()
    calls: list[str] = []
    orchestrator = LongFormOrchestrator(
        _plan(),
        _settings(tmp_path),
        tmp_path / "workflow",
        job_id="job-long-005",
        chapter_runner=_runner(tools, calls),
        cancellation_check=lambda: True,
        ffmpeg_tools=tools,
    )

    state = orchestrator.run()

    assert state["status"] == "cancelled"
    assert calls == []


def test_changed_plan_invalidates_completed_chapters(tmp_path):
    tools = FFmpegTools()
    calls: list[str] = []
    settings = _settings(tmp_path)
    output = tmp_path / "workflow"
    first_plan = _plan(source_sha="a" * 64)

    first = LongFormOrchestrator(
        first_plan,
        settings,
        output,
        job_id="job-long-006",
        chapter_runner=_runner(tools, calls),
        ffmpeg_tools=tools,
    )
    first.run()
    calls.clear()

    changed = _plan(source_sha="b" * 64)
    resumed = LongFormOrchestrator(
        changed,
        settings,
        output,
        job_id="job-long-006",
        chapter_runner=_runner(tools, calls),
        ffmpeg_tools=tools,
    )
    state = resumed.run()

    assert state["status"] == "completed"
    assert calls == ["ch01", "ch02"]


def test_long_form_persists_pronunciation_glossary(tmp_path):
    tools = FFmpegTools()
    plan = _plan()
    plan.terminology = ["fraction", "gradient descent"]
    orchestrator = LongFormOrchestrator(
        plan,
        _settings(tmp_path),
        tmp_path / "workflow",
        job_id="job-long-glossary",
        chapter_runner=_runner(tools, []),
        ffmpeg_tools=tools,
    )
    orchestrator.run()
    import json

    path = orchestrator.output_dir / "pronunciation_glossary.json"
    assert path.is_file()
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["version"] == "technical_terms_v1"
    terms = {item["term"] for item in payload["terms"]}
    assert "Fraction" in terms
    assert "Gradient Descent" in terms
