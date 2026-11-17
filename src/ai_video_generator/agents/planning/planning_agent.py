"""Compatibility import for the implemented lesson planner.

The original placeholder module name is retained for callers that imported it;
new code should import from ``agents.planning`` or ``lesson_planner_agent``.
"""

from .lesson_planner_agent import LessonPlannerAgent

__all__ = ["LessonPlannerAgent"]
