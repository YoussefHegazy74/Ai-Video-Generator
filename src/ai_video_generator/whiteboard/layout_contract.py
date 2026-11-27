"""Shared whiteboard safe-area and layout contract.

Responsibility: define the normalized canvas regions that planning, semantic
validation, the runtime adapter, and the deterministic renderer all agree on.
Workflow: referenced by the Whiteboard Director prompt, strict layout validation,
and the renderer's bottom-safe calculations.
Inputs: normalized coordinates only; no canvas resolution is assumed.
Outputs: layout constants and an opt-in ``LayoutContract`` marker carried by new
whiteboard plans.
Interacts with: ``whiteboard.board_layout``, ``whiteboard.plan``, scene
validation, and ``integrations.deterministic_whiteboard_provider``.

Legacy plans may omit ``LayoutContract`` and keep their previous rendering
behavior. Plans that include it are validated strictly against this contract.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from ..models.base import ContractError, ContractModel, require_keys, require_text

LAYOUT_CONTRACT_VERSION = "1.1"
LEGACY_LAYOUT_CONTRACT_VERSION = "1.0"
QUALITY_POLICY_VERSION = "1.1"
SUPPORTED_LAYOUT_CONTRACT_VERSIONS = frozenset(
    {LEGACY_LAYOUT_CONTRACT_VERSION, LAYOUT_CONTRACT_VERSION}
)

# Some assembly configurations still draw a footer/progress overlay over the
# bottom of the frame. Planning and validation keep this conservative band so
# legacy and assembled plans remain valid, but the deterministic scene renderer
# itself no longer draws playback UI and may use the full canvas except for a
# small clipping guard. Keep descenders, underlines, and equation-box outlines
# inside the frame without reserving a visible footer strip.
RESERVED_BOTTOM_FRACTION = 0.16
RENDER_BOTTOM_CLIP_GUARD_FRACTION = 0.025
RENDER_SAFE_BOTTOM = 1.0 - RENDER_BOTTOM_CLIP_GUARD_FRACTION  # 0.975
SAFE_MARGIN_X = 0.03
SAFE_TOP = 0.02
SAFE_BOTTOM = 1.0 - RESERVED_BOTTOM_FRACTION  # 0.84
SAFE_LEFT = SAFE_MARGIN_X
SAFE_RIGHT = 1.0 - SAFE_MARGIN_X
TITLE_BAND_TOP = 0.0
TITLE_BAND_BOTTOM = 0.15
CAPTION_BAND_TOP = 0.72
CAPTION_BAND_BOTTOM = SAFE_BOTTOM

LAYOUT_CONTRACT_PROMPT = (
    "Use the shared safe area: x in [0.03, 0.97], y in [0.02, 0.84]. "
    "The bottom 16% of the canvas is reserved for the assembly overlay. "
    "Keep title regions in y [0, 0.15], and place captions/summaries in the "
    "safe caption band y [0.72, 0.84]. Never place content or diagram regions "
    "below y=0.84."
)


@dataclass(frozen=True, slots=True)
class LayoutContract(ContractModel):
    """Opt-in marker for safe-area and semantic quality policies."""

    version: str = LAYOUT_CONTRACT_VERSION

    def __post_init__(self) -> None:
        version = require_text(
            self.version, "layout_contract.version", max_length=32
        )
        if version not in SUPPORTED_LAYOUT_CONTRACT_VERSIONS:
            raise ContractError(
                "layout_contract.version must be one of: "
                + ", ".join(sorted(SUPPORTED_LAYOUT_CONTRACT_VERSIONS))
            )
        object.__setattr__(self, "version", version)

    @property
    def quality_policy_active(self) -> bool:
        """Whether construction/label/highlight quality rules are blocking."""
        return self.version == QUALITY_POLICY_VERSION

    @classmethod
    def from_dict(cls, data: Any) -> "LayoutContract":
        mapping = require_keys(
            data,
            allowed={"version"},
            required=set(),
            field="layout_contract",
        )
        return cls(
            version=require_text(
                mapping.get("version", LAYOUT_CONTRACT_VERSION),
                "layout_contract.version",
                max_length=32,
            )
        )


__all__ = [
    "CAPTION_BAND_BOTTOM",
    "CAPTION_BAND_TOP",
    "LAYOUT_CONTRACT_PROMPT",
    "LAYOUT_CONTRACT_VERSION",
    "LEGACY_LAYOUT_CONTRACT_VERSION",
    "QUALITY_POLICY_VERSION",
    "RENDER_BOTTOM_CLIP_GUARD_FRACTION",
    "RENDER_SAFE_BOTTOM",
    "LayoutContract",
    "RESERVED_BOTTOM_FRACTION",
    "SAFE_BOTTOM",
    "SAFE_LEFT",
    "SAFE_MARGIN_X",
    "SAFE_RIGHT",
    "SAFE_TOP",
    "SUPPORTED_LAYOUT_CONTRACT_VERSIONS",
    "TITLE_BAND_BOTTOM",
    "TITLE_BAND_TOP",
]
