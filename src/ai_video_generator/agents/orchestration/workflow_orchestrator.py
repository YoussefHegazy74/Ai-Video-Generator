"""LangGraph orchestration for the complete educational-video pipeline."""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import replace
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from ...ingestion.chunking import Chunk, chunk_document
from ...ingestion.document_loader import load_document
from ...ingestion.pdf_parser import ParsedDocument
from ...integrations.llm_provider import OpenCodeGoClient
from ...models.lesson_plan import LessonPlan, PersonalizationBrief
from ...models.scene import ScenePlanningInput
from ...models.scene_planning import ScenePlanningResult
from ...prompts import (
    MAX_CONTENT_REGIONS,
    MAX_PAGE_ACTIONS,
    MAX_SEGMENT_ACTIONS,
    MIN_SHAPE_ACTION_RATIO,
)
from ...rag.embeddings import EmbeddingService
from ...rag.vector_store import ChromaKnowledgeStore
from ...tts.edge_tts_provider import EdgeTTSService, SceneAudio
from ...video.render_payload import SceneArtifact, build_render_props
from ...video.remotion_renderer import RemotionRenderer
from ...video.scene_contract import ScenePackage
from ...video.scene_timing import DurationLimits
from ...video.validation import validate_mp4
from ...video.visual_qa import VisualQAError, run_visual_qa
from ..personalization.personalization_agent import PersonalizationAgent
from ..planning.adaptive_context import build_adaptive_planner_context
from ..planning.budget import PromptBudget
from ..planning.coverage import write_planner_coverage
from ..planning.planning_agent import PlanningAgent
from ..scene_packaging.scene_packager_agent import ScenePackager
from ..scene_packaging.scene_prompt_builder import ScenePromptBuilder
from ..scene_planning.errors import AgentOutputError, LLMProviderError, ScenePlanningError
from ..scripting.script_agent import ScriptAgent
from ..visual_design.visual_design_agent import VisualDesignAgent
from ..whiteboard.whiteboard_director_agent import WhiteboardDirectorAgent


class PipelineError(RuntimeError):
    """Raised when a required pipeline stage cannot complete."""


class PipelineState(TypedDict, total=False):
    pdf_path: str
    lesson_id: str
    lesson_dir: str
    video_path: str
    target_duration_seconds: float | None
    audience_level: str
    language: str
    teaching_style: str
    custom_guidance: str
    scene_count: int | None
    document: ParsedDocument
    chunks: list[Chunk]
    store: ChromaKnowledgeStore
    embeddings: EmbeddingService
    preferences: PersonalizationBrief
    lesson_plan: LessonPlan
    planner_coverage: dict[str, Any]
    scene_index: int
    scene_artifacts: list[SceneArtifact]
    previous_whiteboard: Any
    scene_prompt: Any
    video_path_result: str
    render_props_path: str
    validation: dict[str, Any]
    visual_qa: dict[str, Any]
    generation_mode: str
    title_seconds: float
    preview: dict[str, Any]


class WorkflowOrchestrator:
    """Build and execute the LangGraph state machine."""

    def __init__(
        self,
        settings,
        llm: OpenCodeGoClient,
        tts: EdgeTTSService,
        renderer: RemotionRenderer,
    ) -> None:
        self._settings = settings
        self._llm = llm
        self._tts = tts
        self._renderer = renderer
        self._personalization = PersonalizationAgent()
        self._planning = PlanningAgent(llm)
        self._packager = ScenePackager()
        self._prompt_builder = ScenePromptBuilder()
        self.graph = self._build_graph()

    def _build_graph(self):
        graph = StateGraph(PipelineState)
        graph.add_node("ingest", self._ingest)
        graph.add_node("personalize", self._personalize)
        graph.add_node("plan", self._plan)
        graph.add_node("scene", self._scene)
        graph.add_node("tts", self._tts_scene)
        graph.add_node("render", self._render)
        graph.add_node("validate", self._validate)
        graph.add_node("qa", self._visual_qa)
        graph.add_edge(START, "ingest")
        graph.add_edge("ingest", "personalize")
        graph.add_edge("personalize", "plan")
        graph.add_edge("plan", "scene")
        graph.add_edge("scene", "tts")
        graph.add_conditional_edges(
            "tts",
            self._route_after_tts,
            {"scene": "scene", "render": "render"},
        )
        graph.add_edge("render", "validate")
        graph.add_edge("validate", "qa")
        graph.add_edge("qa", END)
        return graph.compile()

    def run(
        self,
        *,
        pdf_path: Path,
        lesson_id: str,
        lesson_dir: Path,
        video_path: Path,
        target_duration_seconds: float | None,
        audience_level: str,
        language: str,
        teaching_style: str,
        scene_count: int | None,
        custom_guidance: str = "",
    ) -> PipelineState:
        usage = self._llm.check_usage_limits()
        print(
            "[usage] OpenCode Go guard passed: "
            f"weekly={usage.get('weekly', {}).get('percent', 0)}% "
            f"monthly={usage.get('monthly', {}).get('percent', 0)}% "
            f"rolling={usage.get('rolling', {}).get('percent', 0)}%",
            flush=True,
        )
        lesson_dir.mkdir(parents=True, exist_ok=True)
        initial: PipelineState = {
            "pdf_path": str(pdf_path),
            "lesson_id": lesson_id,
            "lesson_dir": str(lesson_dir),
            "video_path": str(video_path),
            "target_duration_seconds": target_duration_seconds,
            "audience_level": audience_level,
            "language": language,
            "teaching_style": teaching_style,
            "custom_guidance": custom_guidance,
            "scene_count": scene_count,
        }
        final = self.graph.invoke(initial, config={"recursion_limit": 100})
        return final

    def run_preview(
        self,
        *,
        pdf_path: Path,
        lesson_id: str,
        lesson_dir: Path,
        video_path: Path,
        target_duration_seconds: float | None,
        audience_level: str,
        language: str,
        teaching_style: str,
        custom_guidance: str = "",
    ) -> PipelineState:
        """Generate one representative concept with the real renderer."""
        usage = self._llm.check_usage_limits()
        print(
            "[preview] OpenCode Go guard passed: "
            f"weekly={usage.get('weekly', {}).get('percent', 0)}% "
            f"monthly={usage.get('monthly', {}).get('percent', 0)}% "
            f"rolling={usage.get('rolling', {}).get('percent', 0)}%",
            flush=True,
        )
        lesson_dir.mkdir(parents=True, exist_ok=True)
        document = load_document(str(pdf_path))
        chunks = chunk_document(document)
        if not chunks:
            raise PipelineError("Document ingestion produced no chunks")
        preferences = self._personalization.personalize(
            audience_level=audience_level,
            language=language,
            teaching_style=teaching_style,
            custom_guidance=custom_guidance,
        )
        cached_plan, source_plan = self._load_cached_plan(pdf_path, language)
        reused_cached_plan = cached_plan is not None
        if cached_plan is None:
            print("[preview] No cached lesson plan; planning once", flush=True)
            fallback: PipelineState = {
                "pdf_path": str(pdf_path),
                "lesson_id": lesson_id,
                "lesson_dir": str(lesson_dir),
                "video_path": str(video_path),
                "target_duration_seconds": None,
                "audience_level": audience_level,
                "language": language,
                "teaching_style": teaching_style,
                "custom_guidance": custom_guidance,
                "scene_count": None,
            }
            fallback.update(self._ingest(fallback))
            fallback.update(self._personalize(fallback))
            fallback.update(self._plan(fallback))
            cached_plan = fallback["lesson_plan"]
            self._save_cached_plan(pdf_path, cached_plan, language)
        else:
            print(
                f"[preview] Reusing cached lesson plan: {source_plan}",
                flush=True,
            )

        preview_scene = self._select_preview_scene(cached_plan)
        preview_seconds = float(target_duration_seconds or 60.0)
        title_seconds = 3.0
        # Measured narration typically runs shorter than the planning target.
        # Give the scene enough headroom to land near 60 seconds after TTS.
        scene_target = max(
            45.0, min(70.0, preview_seconds + 2.0)
        )
        preview_scene = replace(
            preview_scene,
            sequence=1,
            target_duration_seconds=scene_target,
        )
        preview_plan = LessonPlan(
            lesson_id=lesson_id,
            title=f"{preview_scene.title} — Preview",
            selected_pages=cached_plan.selected_pages,
            preferences=preferences,
            scenes=(preview_scene,),
        )
        (lesson_dir / "chunks.json").write_text(
            json.dumps(
                [chunk.to_dict() for chunk in chunks],
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        (lesson_dir / "document.json").write_text(
            json.dumps(
                document.to_metadata(), indent=2, ensure_ascii=False
            ),
            encoding="utf-8",
        )
        (lesson_dir / "lesson_plan.json").write_text(
            json.dumps(
                preview_plan.to_dict(), indent=2, ensure_ascii=False
            ),
            encoding="utf-8",
        )
        print(
            f"[preview] Selected {preview_scene.scene_id}: "
            f"{preview_scene.title} ({scene_target:.0f}s scene target)",
            flush=True,
        )

        state: PipelineState = {
            "pdf_path": str(pdf_path),
            "lesson_id": lesson_id,
            "lesson_dir": str(lesson_dir),
            "video_path": str(video_path),
            "target_duration_seconds": scene_target,
            "audience_level": audience_level,
            "language": language,
            "teaching_style": teaching_style,
            "custom_guidance": custom_guidance,
            "scene_count": 1,
            "document": document,
            "chunks": chunks,
            "preferences": preferences,
            "lesson_plan": preview_plan,
            "scene_index": 0,
            "scene_artifacts": [],
            "previous_whiteboard": None,
            "generation_mode": "preview",
            "title_seconds": title_seconds,
            "preview": {
                "source_plan": source_plan,
                "reused_lesson_plan": reused_cached_plan,
                "selected_scene_id": preview_scene.scene_id,
                "selected_scene_title": preview_scene.title,
                "target_seconds": preview_seconds,
                "scene_target_seconds": scene_target,
                "scope": "one representative concept",
            },
        }
        state.update(self._scene(state))
        state.update(self._tts_scene(state))
        state.update(self._render(state))
        state.update(self._validate(state))
        state.update(self._visual_qa(state))
        return state

    @staticmethod
    def _input_sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()

    @staticmethod
    def _language_slug(language: str) -> str:
        return "ar" if language.lower().startswith("ar") else "en"

    def _load_cached_plan(
        self, pdf_path: Path, language: str
    ) -> tuple[LessonPlan | None, str | None]:
        """Find a plan for the same input and language.

        Plans are language-specific. Reusing an English plan for Arabic (or
        vice versa) would silently defeat the student's language selection.
        """
        digest = self._input_sha256(pdf_path)
        language_slug = self._language_slug(language)
        cache_dir = Path(self._settings.project_root) / "data" / "cache" / "lesson_plans"
        cache_paths = [cache_dir / f"{digest}_{language_slug}.json"]
        if language_slug == "en":
            # Preserve the legacy English-only cache name.
            cache_paths.append(cache_dir / f"{digest}.json")
        for cache_path in cache_paths:
            if not cache_path.is_file():
                continue
            cached = LessonPlan.from_dict(
                json.loads(cache_path.read_text(encoding="utf-8"))
            )
            if (
                len(cached.scenes) >= 3
                and self._language_slug(cached.preferences.language)
                == language_slug
            ):
                return cached, str(cache_path)
        generated_dir = Path(self._settings.project_root) / "data" / "generated"
        metadata_paths = sorted(
            generated_dir.glob("*/run_metadata.json"),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
        for metadata_path in metadata_paths:
            try:
                metadata = json.loads(
                    metadata_path.read_text(encoding="utf-8")
                )
            except (OSError, json.JSONDecodeError):
                continue
            if metadata.get("mode") == "preview":
                continue
            if metadata.get("input", {}).get("sha256") != digest:
                continue
            metadata_language = str(
                metadata.get("language")
                or (metadata.get("lesson") or {}).get("language")
                or ""
            )
            if self._language_slug(metadata_language) != language_slug:
                continue
            plan_path = metadata_path.parent / "lesson_plan.json"
            if plan_path.is_file():
                cached = LessonPlan.from_dict(
                    json.loads(plan_path.read_text(encoding="utf-8"))
                )
                if (
                    len(cached.scenes) >= 3
                    and self._language_slug(cached.preferences.language)
                    == language_slug
                ):
                    return cached, str(plan_path)
        return None, None

    def _save_cached_plan(
        self, pdf_path: Path, plan: LessonPlan, language: str
    ) -> None:
        if len(plan.scenes) < 3:
            return
        digest = self._input_sha256(pdf_path)
        language_slug = self._language_slug(language)
        cache_dir = Path(self._settings.project_root) / "data" / "cache" / "lesson_plans"
        cache_dir.mkdir(parents=True, exist_ok=True)
        name = f"{digest}.json" if language_slug == "en" else f"{digest}_{language_slug}.json"
        (cache_dir / name).write_text(
            json.dumps(plan.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    @staticmethod
    def _select_preview_scene(plan: LessonPlan):
        """Prefer a rich, mid-lesson concept that exposes layout quality."""
        keywords = (
            "contour",
            "gradient",
            "curve",
            "axis",
            "neuron",
            "network",
            "attention",
            "transformer",
            "convolution",
            "feature map",
            "grid",
            "matrix",
            "loss",
            "training",
            "layer",
        )
        best = plan.scenes[0]
        best_score = float("-inf")
        for scene in plan.scenes:
            text = " ".join(
                (
                    scene.title,
                    scene.main_concept or "",
                    scene.visual_focus or "",
                    " ".join(scene.topics),
                )
            ).lower()
            score = sum(3.0 for keyword in keywords if keyword in text)
            if 45.0 <= scene.target_duration_seconds <= 75.0:
                score += 3.0
            if scene.sequence == 1:
                score -= 4.0
            if scene.sequence == len(plan.scenes):
                score -= 3.0
            if scene.visual_focus:
                score += 1.0
            if score > best_score:
                best = scene
                best_score = score
        return best

    # ------------------------------------------------------------------
    # Graph nodes
    # ------------------------------------------------------------------
    def _ingest(self, state: PipelineState) -> dict[str, Any]:
        print("[1/6] Ingesting and chunking PDF", flush=True)
        document = load_document(state["pdf_path"])
        chunks = chunk_document(document)
        if not chunks:
            raise PipelineError("Document ingestion produced no chunks")
        print(
            f"      pages={document.page_count} chunks={len(chunks)} "
            f"chars={document.total_chars}",
            flush=True,
        )
        embeddings = EmbeddingService(self._llm)
        print("[1/6] Embedding chunks through OpenCode Go", flush=True)
        vectors = embeddings.embed_texts([chunk.text for chunk in chunks])
        store = ChromaKnowledgeStore(
            self._settings.chroma_dir, document_id=document.document_id
        )
        store.reset()
        store.add_chunks(chunks, vectors)
        print(f"      vector_store_count={store.count()}", flush=True)
        lesson_dir = Path(state["lesson_dir"])
        (lesson_dir / "chunks.json").write_text(
            json.dumps([chunk.to_dict() for chunk in chunks], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        (lesson_dir / "document.json").write_text(
            json.dumps(document.to_metadata(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return {
            "document": document,
            "chunks": chunks,
            "embeddings": embeddings,
            "store": store,
        }

    def _personalize(self, state: PipelineState) -> dict[str, Any]:
        print("[2/6] Personalizing lesson", flush=True)
        preferences = self._personalization.personalize(
            audience_level=state["audience_level"],
            language=state["language"],
            teaching_style=state["teaching_style"],
            custom_guidance=state.get("custom_guidance", ""),
        )
        return {"preferences": preferences}

    def _plan(self, state: PipelineState) -> dict[str, Any]:
        print("[3/6] Planning lesson from full document context", flush=True)
        document = state["document"]
        chunks = state["chunks"]
        budget = PromptBudget.from_settings(self._settings)
        lesson_dir = Path(state["lesson_dir"])
        planner_context = build_adaptive_planner_context(
            document,
            chunks,
            self._llm,
            budget=budget,
            lesson_dir=lesson_dir,
        )
        print(
            "      planner_context="
            f"mode={planner_context.mode}, "
            f"{planner_context.stats.get('processed_chunks', 0)}/"
            f"{planner_context.stats.get('candidate_chunks', 0)} chunks, "
            f"{planner_context.stats.get('selected_chars', 0)} chars, "
            f"sections={planner_context.stats.get('section_count', 0)}, "
            f"analysis_batches={planner_context.stats.get('analysis_batches', 0)}, "
            f"estimated_tokens={planner_context.stats.get('prompt_estimated_tokens', 0)}",
            flush=True,
        )

        def call_planning() -> LessonPlan:
            candidate = self._planning.generate(
                lesson_id=state["lesson_id"],
                document=document,
                chunks=chunks,
                preferences=state["preferences"],
                target_duration_seconds=state.get("target_duration_seconds"),
                scene_count=state.get("scene_count"),
                retrieved_chunk_ids=planner_context.selected_ids,
                context_chunks=(
                    None
                    if planner_context.mode == "hierarchical"
                    else planner_context.chunks
                ),
                document_outline=planner_context.outline,
                document_analysis=planner_context.analysis,
                prompt_budget=budget,
            )
            self._validate_plan_quality(candidate)
            return candidate

        lesson_plan = self._with_retries("PlanningAgent", call_planning)
        coverage = write_planner_coverage(lesson_plan, planner_context, lesson_dir)
        (lesson_dir / "lesson_plan.json").write_text(
            json.dumps(lesson_plan.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        if coverage["status"] == "processing_failed":
            raise PipelineError(
                "Planner coverage check found unprocessed source chunks: "
                + ", ".join(coverage["unprocessed_chunk_ids"][:20])
            )
        if coverage["uncovered_sections"]:
            print(
                "      planner_coverage=partial; uncovered sections: "
                + ", ".join(
                    item["section"]
                    for item in coverage["uncovered_sections"][:12]
                ),
                flush=True,
            )
        elif coverage.get("intentionally_excluded_sections"):
            print(
                "      planner_coverage=complete_with_exclusions; excluded: "
                + ", ".join(
                    item["section"]
                    for item in coverage["intentionally_excluded_sections"][:12]
                ),
                flush=True,
            )
        else:
            print(
                "      planner_coverage=complete; all analyzed sections represented",
                flush=True,
            )
        print(
            f"      lesson='{lesson_plan.title}' scenes={len(lesson_plan.scenes)} "
            f"target={lesson_plan.total_target_duration_seconds:.0f}s",
            flush=True,
        )
        return {
            "lesson_plan": lesson_plan,
            "planner_coverage": coverage,
            "scene_index": 0,
            "scene_artifacts": [],
            "previous_whiteboard": None,
        }

    def _scene(self, state: PipelineState) -> dict[str, Any]:
        lesson_plan = state["lesson_plan"]
        index = int(state["scene_index"])
        scene = lesson_plan.scenes[index]
        print(
            f"[4/6] Scene {index + 1}/{len(lesson_plan.scenes)}: {scene.title}",
            flush=True,
        )
        planning_input = ScenePlanningInput(
            lesson_id=lesson_plan.lesson_id,
            scene=scene,
            preferences=lesson_plan.preferences,
            selected_pages=lesson_plan.selected_pages,
        )
        def generate_script():
            candidate = ScriptAgent(self._llm).generate(planning_input)
            max_words = max(80, round(scene.target_duration_seconds * 2.8))
            if candidate.word_count > max_words:
                raise AgentOutputError(
                    "script_agent",
                    f"narration is {candidate.word_count} words for a "
                    f"{scene.target_duration_seconds:.0f}s scene; hard budget is "
                    f"{max_words} words",
                )
            return candidate

        script = self._with_retries(
            f"ScriptAgent[{scene.scene_id}]",
            generate_script,
        )
        print(
            f"      script segments={len(script.segments)} "
            f"estimated={script.estimated_duration_seconds:.1f}s",
            flush=True,
        )
        def generate_visual():
            candidate = VisualDesignAgent(self._llm).generate_for_scene(
                planning_input, script
            )
            self._validate_visual_quality(candidate, script, scene)
            return candidate

        visual = self._with_retries(
            f"VisualDesignAgent[{scene.scene_id}]",
            generate_visual,
        )
        print(f"      visual items={len(visual.plan.items)}", flush=True)

        def generate_whiteboard():
            candidate = WhiteboardDirectorAgent(self._llm).generate_for_scene(
                planning_input,
                script,
                previous_plan=state.get("previous_whiteboard"),
                visual_plan=visual.plan,
            )
            self._validate_whiteboard_quality(candidate, script, scene)
            return candidate

        whiteboard = self._with_retries(
            f"WhiteboardDirectorAgent[{scene.scene_id}]",
            generate_whiteboard,
        )
        print(
            f"      whiteboard regions={len(whiteboard.layout.regions)} "
            f"actions={len(whiteboard.drawing.actions)}",
            flush=True,
        )

        planning_result = ScenePlanningResult(
            lesson_id=lesson_plan.lesson_id,
            scene=scene,
            script=script,
            whiteboard=whiteboard,
        )
        package: ScenePackage = self._packager.package(
            planning_result,
            visual,
            DurationLimits(minimum_seconds=20.0, maximum_seconds=300.0),
        )
        prompt = self._prompt_builder.build(package)
        artifact = SceneArtifact(
            sequence=scene.sequence,
            scene=scene,
            planning_result=planning_result,
            visual_result=visual,
            package=package,
            audio=None,
        )
        artifacts = list(state.get("scene_artifacts", []))
        artifacts.append(artifact)
        return {
            "scene_artifacts": artifacts,
            "previous_whiteboard": whiteboard,
            "scene_prompt": prompt,
        }

    def _tts_scene(self, state: PipelineState) -> dict[str, Any]:
        index = int(state["scene_index"])
        artifacts = list(state["scene_artifacts"])
        artifact = artifacts[index]
        print(
            f"[5/6] Synthesizing narration for {artifact.package.scene_id}",
            flush=True,
        )
        audio = self._tts.synthesize_scene(
            artifact.package, Path(state["lesson_dir"])
        )
        artifact.audio = audio
        self._save_scene_artifact(artifact, Path(state["lesson_dir"]))
        print(
            f"      audio segments={len(audio.segments)} "
            f"duration={audio.total_duration_seconds:.1f}s "
            f"provider={audio.provider}",
            flush=True,
        )
        return {
            "scene_artifacts": artifacts,
            "scene_index": index + 1,
        }

    @staticmethod
    def _save_scene_artifact(
        artifact: SceneArtifact, lesson_dir: Path
    ) -> None:
        """Persist one completed scene so a failed run can resume without redoing it."""
        checkpoint_dir = lesson_dir / "scene_artifacts"
        checkpoint_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "sequence": artifact.sequence,
            "planning_result": artifact.planning_result.to_dict(),
            "visual_result": artifact.visual_result.to_dict(),
            "package": artifact.package.to_dict(),
            "audio": artifact.audio.to_dict() if artifact.audio else None,
        }
        path = checkpoint_dir / f"{artifact.package.scene_id}.json"
        path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    def _route_after_tts(self, state: PipelineState) -> str:
        lesson_plan = state["lesson_plan"]
        if int(state["scene_index"]) < len(lesson_plan.scenes):
            return "scene"
        return "render"

    def _render(self, state: PipelineState) -> dict[str, Any]:
        print("[6/6] Building Remotion props and rendering MP4", flush=True)
        lesson_dir = Path(state["lesson_dir"])
        props = build_render_props(
            lesson_plan=state["lesson_plan"],
            artifacts=state["scene_artifacts"],
            width=self._settings.video_width,
            height=self._settings.video_height,
            fps=self._settings.video_fps,
            language=state["language"],
            source_title=state["document"].title,
            title_seconds=float(state.get("title_seconds", 4.0)),
            segment_gap_seconds=0.18,
            scene_tail_seconds=0.8,
            generation_mode=str(state.get("generation_mode", "full")),
        )
        props_path = lesson_dir / "render_props.json"
        props_path.write_text(
            json.dumps(props, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(
            f"      planned_video_duration={props['durationSeconds']:.1f}s "
            f"frames={props['totalDurationInFrames']}",
            flush=True,
        )
        video_path = Path(state["video_path"])
        self._renderer.render(
            props_path=props_path,
            public_dir=lesson_dir,
            output_path=video_path,
            log_path=lesson_dir / "render.log",
        )
        return {
            "video_path_result": str(video_path),
            "render_props_path": str(props_path),
        }

    def _validate(self, state: PipelineState) -> dict[str, Any]:
        print("[validate] Checking final MP4", flush=True)
        video_path = Path(state["video_path_result"])
        report = validate_mp4(
            video_path,
            ffmpeg_exe=self._settings.ffmpeg_exe,
            expected_width=self._settings.video_width,
            expected_height=self._settings.video_height,
            expected_fps=self._settings.video_fps,
            minimum_duration_seconds=30.0,
        )
        lesson_dir = Path(state["lesson_dir"])
        (lesson_dir / "validation.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        if not report["valid"]:
            raise PipelineError(
                "Final MP4 validation failed: "
                + json.dumps(report.get("checks", {}), ensure_ascii=False)
            )
        print(
            f"      valid MP4: duration={report.get('duration_seconds')}s "
            f"resolution={report.get('width')}x{report.get('height')} "
            f"fps={report.get('fps')} audio={report.get('audio_codec')}",
            flush=True,
        )
        return {"validation": report}

    def _visual_qa(self, state: PipelineState) -> dict[str, Any]:
        print("[qa] Running post-render visual quality review", flush=True)
        props_path = Path(state["render_props_path"])
        props = json.loads(props_path.read_text(encoding="utf-8"))
        try:
            report = run_visual_qa(
                video=Path(state["video_path_result"]),
                props=props,
                validation=state["validation"],
                ffmpeg_exe=self._settings.ffmpeg_exe,
                output_dir=Path(state["lesson_dir"]),
                project_root=self._settings.project_root,
            )
        except VisualQAError as exc:
            raise PipelineError(f"Post-render visual QA failed: {exc}") from exc
        print(
            f"      visual QA passed: frames={len(report['frames_inspected'])} "
            f"issues={len(report['issues'])}",
            flush=True,
        )
        return {"visual_qa": report}

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _validate_plan_quality(lesson_plan: LessonPlan) -> None:
        if not 3 <= len(lesson_plan.scenes) <= 18:
            raise AgentOutputError(
                "planning_agent",
                f"lesson has {len(lesson_plan.scenes)} scenes; policy 3.0.0 "
                "requires 3-18 content-driven pages",
            )
        for scene in lesson_plan.scenes:
            if not scene.main_concept:
                raise AgentOutputError(
                    "planning_agent",
                    f"scene {scene.scene_id} has no main_concept; policy 3.0.0 "
                    "requires one main concept per page",
                )
            if not scene.visual_focus:
                raise AgentOutputError(
                    "planning_agent",
                    f"scene {scene.scene_id} has no visual_focus; policy 3.0.0 "
                    "requires one dominant educational illustration",
                )
            if len(scene.topics) > 6:
                raise AgentOutputError(
                    "planning_agent",
                    f"scene {scene.scene_id} has {len(scene.topics)} topics; "
                    "one-main-concept pages may have at most 6 supporting topics",
                )

    @staticmethod
    def _validate_visual_quality(visual, script, scene) -> None:
        if not visual.plan.items:
            raise AgentOutputError(
                "visual_design_agent",
                f"scene {scene.scene_id} has no dominant visual item",
            )

        segment_ids = {segment.segment_id for segment in script.segments}
        covered: set[str] = set()
        for card in visual.plan.explanations:
            unknown = set(card.segment_ids) - segment_ids
            if unknown:
                raise AgentOutputError(
                    "visual_design_agent",
                    f"explanation card '{card.explanation_id}' references "
                    f"unknown segment_id(s): {sorted(unknown)}",
                )
            overlap = covered & set(card.segment_ids)
            if overlap:
                raise AgentOutputError(
                    "visual_design_agent",
                    f"explanation card '{card.explanation_id}' overlaps another "
                    f"card for segment_id(s): {sorted(overlap)}",
                )
            covered.update(card.segment_ids)
            if len(card.how_it_works) < 2:
                raise AgentOutputError(
                    "visual_design_agent",
                    f"explanation card '{card.explanation_id}' needs at least 2 "
                    "how-it-works steps",
                )
            if not card.key_terms:
                raise AgentOutputError(
                    "visual_design_agent",
                    f"explanation card '{card.explanation_id}' needs at least 1 "
                    "key term",
                )
            if not card.why_it_matters:
                raise AgentOutputError(
                    "visual_design_agent",
                    f"explanation card '{card.explanation_id}' needs a "
                    "why_it_matters explanation",
                )

        missing = sorted(segment_ids - covered)
        if missing:
            raise AgentOutputError(
                "visual_design_agent",
                f"scene {scene.scene_id} has narration segments without a Key "
                f"Idea explanation card: {missing}",
            )

    @staticmethod
    def _validate_whiteboard_quality(whiteboard, script, scene) -> None:
        content_regions = [
            region
            for region in whiteboard.layout.regions
            if region.kind.value != "title"
        ]
        if not content_regions:
            raise AgentOutputError(
                "whiteboard_director_agent",
                f"scene {scene.scene_id} has no content region for its main "
                "diagram",
            )
        if len(content_regions) > MAX_CONTENT_REGIONS:
            raise AgentOutputError(
                "whiteboard_director_agent",
                f"scene {scene.scene_id} has {len(content_regions)} content "
                f"regions; policy 3.0.0 allows at most {MAX_CONTENT_REGIONS} "
                "(one dominant diagram plus up to two narrow strips)",
            )

        areas = [region.width * region.height for region in content_regions]
        dominant = max(areas)
        total_area = sum(areas)
        dominant_share = dominant / total_area if total_area else 0.0
        dominant_region = content_regions[areas.index(dominant)]
        if (
            dominant_share < 0.50
            or dominant_region.width < 0.50
            or dominant_region.height < 0.38
        ):
            raise AgentOutputError(
                "whiteboard_director_agent",
                f"scene {scene.scene_id} lacks a dominant illustration: "
                f"largest region covers {dominant_share:.0%} of content area "
                f"({dominant_region.width:.2f}x{dominant_region.height:.2f}); "
                "policy 3.0.0 requires one main diagram",
            )

        # A 2x2 grid is the specific layout this policy forbids. The region-count
        # limit already prevents it, but this check documents the failure mode.
        if len(content_regions) >= 4:
            left = [region for region in content_regions if region.x < 0.5]
            right = [region for region in content_regions if region.x >= 0.5]
            top = [region for region in content_regions if region.y < 0.5]
            bottom = [region for region in content_regions if region.y >= 0.5]
            if len(left) >= 2 and len(right) >= 2 and len(top) >= 2 and len(bottom) >= 2:
                raise AgentOutputError(
                    "whiteboard_director_agent",
                    f"scene {scene.scene_id} uses a 2x2 independent-card grid; "
                    "policy 3.0.0 requires one dominant illustration",
                )

        actions = list(whiteboard.drawing.actions)
        segment_count = len(script.segments)
        minimum_actions = 12 if segment_count >= 4 else 6
        if len(actions) < minimum_actions:
            raise AgentOutputError(
                "whiteboard_director_agent",
                f"scene {scene.scene_id} has only {len(actions)} drawing "
                f"actions; a substantive explanation needs at least "
                f"{minimum_actions}",
            )
        if len(actions) > MAX_PAGE_ACTIONS:
            raise AgentOutputError(
                "whiteboard_director_agent",
                f"scene {scene.scene_id} has {len(actions)} drawing actions; "
                f"the readability limit is {MAX_PAGE_ACTIONS}",
            )

        shapes = [
            action
            for action in actions
            if action.action_type.value.startswith("draw_")
        ]
        if actions and len(shapes) / len(actions) < MIN_SHAPE_ACTION_RATIO:
            raise AgentOutputError(
                "whiteboard_director_agent",
                f"scene {scene.scene_id} has only {len(shapes)} drawing actions "
                f"out of {len(actions)}; at least "
                f"{MIN_SHAPE_ACTION_RATIO:.0%} must be drawings",
            )

        shape_types = {action.action_type.value for action in shapes}
        rich_types = {
            "draw_curve",
            "draw_axis",
            "draw_grid",
            "draw_polygon",
            "draw_dot",
        }
        if segment_count >= 4:
            if len(shape_types) < 3:
                raise AgentOutputError(
                    "whiteboard_director_agent",
                    f"scene {scene.scene_id} uses only {sorted(shape_types)}; "
                    "a substantive diagram needs at least 3 distinct drawing "
                    "primitive types",
                )
            if not shape_types & rich_types:
                raise AgentOutputError(
                    "whiteboard_director_agent",
                    f"scene {scene.scene_id} uses no rich primitive from "
                    f"{sorted(rich_types)}; the diagram is too generic for "
                    "policy 3.0.0",
                )

        anchored_labels = [
            action
            for action in actions
            if action.action_type.value == "write_label"
        ]
        unanchored_text = [
            action
            for action in actions
            if action.action_type.value == "write_text"
        ]
        minimum_labels = 2 if segment_count >= 4 else 1
        if len(anchored_labels) < minimum_labels:
            raise AgentOutputError(
                "whiteboard_director_agent",
                f"scene {scene.scene_id} has {len(anchored_labels)} anchored "
                f"component labels; at least {minimum_labels} are required for a "
                "readable technical diagram",
            )
        if len(unanchored_text) > 4:
            raise AgentOutputError(
                "whiteboard_director_agent",
                f"scene {scene.scene_id} has {len(unanchored_text)} unanchored "
                "text labels; keep at most 4 in the bottom strip and anchor the "
                "rest with write_label",
            )

        per_segment: dict[str, int] = {}
        for action in actions:
            per_segment[action.segment_id] = per_segment.get(action.segment_id, 0) + 1
        missing = [
            segment.segment_id
            for segment in script.segments
            if per_segment.get(segment.segment_id, 0) == 0
        ]
        if missing:
            raise AgentOutputError(
                "whiteboard_director_agent",
                f"scene {scene.scene_id} has narration segments without visual "
                f"actions: {missing}",
            )
        overloaded = {
            segment_id: count
            for segment_id, count in per_segment.items()
            if count > MAX_SEGMENT_ACTIONS
        }
        if overloaded:
            raise AgentOutputError(
                "whiteboard_director_agent",
                f"scene {scene.scene_id} exceeds {MAX_SEGMENT_ACTIONS} actions "
                f"per segment: {overloaded}",
            )

    def _with_retries(self, label: str, fn, *, attempts: int = 2):
        """Retry retryable agent output errors only.

        Provider transport/status failures are already retried by the
        OpenCodeGoClient with a bounded policy. Retrying an exhausted provider
        failure here would multiply attempts (for example 3 client attempts x
        2 agent attempts = 6 nearly ten-minute HTTP calls). Non-retryable
        provider errors and invalid inputs fail immediately.
        """
        last_output_error: AgentOutputError | None = None
        for attempt in range(1, attempts + 1):
            try:
                return fn()
            except AgentOutputError as exc:
                last_output_error = exc
                print(
                    f"      {label} attempt {attempt}/{attempts} failed "
                    f"(output_validation): {str(exc)[:500]}",
                    flush=True,
                )
                if attempt < attempts:
                    time.sleep(1.5 * attempt)
            except ScenePlanningError as exc:
                # LLMProviderError and AgentInputError are not retried here.
                raise PipelineError(f"{label} failed: {str(exc)[:900]}") from exc
        raise PipelineError(
            f"{label} failed after {attempts} output-validation attempts: "
            f"{last_output_error}"
        )


__all__ = ["PipelineState", "WorkflowOrchestrator"]
