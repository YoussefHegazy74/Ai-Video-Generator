"""Deterministic duration allocation for generated lesson plans.

Responsibility: normalize model-suggested scene durations to the requested total
while respecting per-scene practical limits.
Workflow: called after structural/source validation and before constructing
``SceneBrief`` values.
Inputs: raw positive scene weights, the requested total, and minimum/maximum
scene durations.
Outputs: a tuple of positive durations whose sum equals the requested total to
millisecond precision.
Interacts with: ``validation.build_lesson_plan`` and the planner agent.

The model's relative scene sizes are preserved as far as the limits allow. This
is numerical allocation, not content repair: no scene is added, removed, or
rewritten.
"""

from __future__ import annotations

import math

_EPSILON = 1e-9


class DurationAllocationError(ValueError):
    """Raised when the requested duration cannot be divided into the scenes."""


def normalize_scene_durations(
    raw_durations: list[float] | tuple[float, ...],
    *,
    total_seconds: float,
    min_seconds: float,
    max_seconds: float,
) -> tuple[float, ...]:
    """Allocate ``total_seconds`` proportionally across the supplied scenes.

    Raises:
        DurationAllocationError: no allocation can satisfy the scene limits.
    """
    if not raw_durations:
        raise DurationAllocationError("at least one scene duration is required")
    if not math.isfinite(total_seconds) or total_seconds <= 0:
        raise DurationAllocationError("total_seconds must be positive and finite")
    if not math.isfinite(min_seconds) or not math.isfinite(max_seconds):
        raise DurationAllocationError("duration limits must be finite")
    if min_seconds <= 0 or max_seconds < min_seconds:
        raise DurationAllocationError("duration limits are inconsistent")
    if not all(math.isfinite(value) and value > 0 for value in raw_durations):
        raise DurationAllocationError("every raw scene duration must be positive")

    count = len(raw_durations)
    if count * min_seconds > total_seconds + _EPSILON:
        raise DurationAllocationError(
            f"{count} scene(s) at a minimum of {min_seconds:.3f}s exceed the "
            f"requested total of {total_seconds:.3f}s"
        )
    if count * max_seconds < total_seconds - _EPSILON:
        raise DurationAllocationError(
            f"{count} scene(s) at a maximum of {max_seconds:.3f}s cannot reach the "
            f"requested total of {total_seconds:.3f}s"
        )

    weights = [float(value) for value in raw_durations]
    values: list[float | None] = [None] * count
    active = set(range(count))
    remaining = float(total_seconds)

    while active:
        active_weight = sum(weights[index] for index in active)
        if active_weight <= 0:
            active_weight = float(len(active))
            for index in active:
                weights[index] = 1.0
        proposed = {
            index: remaining * weights[index] / active_weight
            for index in active
        }
        clamped = [
            index
            for index, value in proposed.items()
            if value < min_seconds - _EPSILON or value > max_seconds + _EPSILON
        ]
        if not clamped:
            for index, value in proposed.items():
                values[index] = value
            break
        for index in clamped:
            fixed = min_seconds if proposed[index] < min_seconds else max_seconds
            values[index] = fixed
            remaining -= fixed
            active.remove(index)
        if remaining < -_EPSILON:
            raise DurationAllocationError(
                "requested total cannot satisfy the per-scene duration limits"
            )

    if any(value is None for value in values):
        raise DurationAllocationError("duration allocation did not complete")

    rounded = [round(float(value), 3) for value in values]
    difference = round(float(total_seconds) - sum(rounded), 3)
    if abs(difference) >= 0.001:
        if difference > 0:
            candidates = [
                index
                for index, value in enumerate(rounded)
                if value + difference <= max_seconds + _EPSILON
            ]
        else:
            candidates = [
                index
                for index, value in enumerate(rounded)
                if value + difference >= min_seconds - _EPSILON
            ]
        if not candidates:
            raise DurationAllocationError(
                "duration rounding could not respect the per-scene limits"
            )
        index = max(candidates, key=lambda item: rounded[item])
        rounded[index] = round(rounded[index] + difference, 3)

    if any(
        value < min_seconds - _EPSILON or value > max_seconds + _EPSILON
        for value in rounded
    ):
        raise DurationAllocationError(
            "allocated duration violates the per-scene duration limits"
        )
    return tuple(rounded)


__all__ = ["DurationAllocationError", "normalize_scene_durations"]
