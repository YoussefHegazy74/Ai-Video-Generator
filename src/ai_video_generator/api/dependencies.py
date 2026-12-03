"""FastAPI dependency wiring for the Student AI Assistant."""

from __future__ import annotations

import re

from fastapi import Header, HTTPException, Request

from ..assistant.errors import InvalidStudentIdError
from ..assistant.service import AssistantServices

_OWNER_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def get_services(request: Request) -> AssistantServices:
    services = getattr(request.app.state, "assistant_services", None)
    if services is None:
        raise HTTPException(
            status_code=503,
            detail={"code": "assistant_unavailable", "detail": "Assistant services are not ready."},
        )
    return services


def get_owner_id(
    x_student_id: str | None = Header(default=None, alias="X-Student-Id"),
) -> str:
    """Return a lightweight session owner key.

    This is not authentication. It prevents accidental conversation mixing when
    a frontend supplies a stable local student/session identifier.
    """
    owner = (x_student_id or "local").strip()
    if not _OWNER_RE.fullmatch(owner):
        raise InvalidStudentIdError(
            "X-Student-Id must contain 1-64 safe identifier characters."
        )
    return owner


__all__ = ["get_owner_id", "get_services"]
