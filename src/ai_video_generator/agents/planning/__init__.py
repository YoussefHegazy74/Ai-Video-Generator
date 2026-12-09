"""Lesson planning agent package."""

from .adaptive_context import build_adaptive_planner_context
from .budget import PromptBudget, estimate_tokens
from .context import (
    MAX_PLANNER_CONTEXT_CHARS,
    MAX_PLANNER_CONTEXT_CHUNKS,
    PlannerContext,
    RetrievalQuery,
    SectionUnit,
    build_planner_context,
    generate_retrieval_queries,
)
from .coverage import build_planner_coverage, write_planner_coverage
from .document_analysis import (
    DocumentAnalysis,
    DocumentUnderstandingError,
    analyze_document,
)
from .planning_agent import (
    ContentProfile,
    MAX_LESSON_SCENES,
    PLANNING_OUTPUT_SCHEMA,
    PLANNING_PROMPT_VERSION,
    PlanningAgent,
    estimate_content_profile,
    planning_system_prompt,
)

__all__ = [
    "ContentProfile",
    "DocumentAnalysis",
    "DocumentUnderstandingError",
    "MAX_LESSON_SCENES",
    "MAX_PLANNER_CONTEXT_CHARS",
    "MAX_PLANNER_CONTEXT_CHUNKS",
    "PLANNING_OUTPUT_SCHEMA",
    "PLANNING_PROMPT_VERSION",
    "PlannerContext",
    "PlanningAgent",
    "PromptBudget",
    "RetrievalQuery",
    "SectionUnit",
    "analyze_document",
    "build_adaptive_planner_context",
    "build_planner_context",
    "build_planner_coverage",
    "estimate_content_profile",
    "estimate_tokens",
    "generate_retrieval_queries",
    "planning_system_prompt",
    "write_planner_coverage",
]
