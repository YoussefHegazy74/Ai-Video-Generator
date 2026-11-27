#!/usr/bin/env python
"""One-request live smoke test for the configured structured-output LLM.

This command:
  1. loads the application settings,
  2. constructs the configured LLM adapter,
  3. sends one minimal JSON-schema request,
  4. validates the returned JSON object,
  5. prints a concise result.

It does not run a lesson, call the video pipeline, or write artifacts. It is
never part of the automated test suite. A real request requires the selected
provider's credential (``OPENCODE_API_KEY`` by default); this may incur
provider charges.

Usage:
    export OPENCODE_API_KEY=...
    python scripts/llm_smoke_test.py
    python scripts/llm_smoke_test.py --provider opencode_go --json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Mapping

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_video_generator.agents.scene_planning.errors import (  # noqa: E402
    ScenePlanningError,
)
from ai_video_generator.agents.scene_planning.llm import (  # noqa: E402
    LLMRequest,
    parse_json_object,
)
from ai_video_generator.core.exceptions import AppError  # noqa: E402
from ai_video_generator.core.logging import configure_logging, get_logger  # noqa: E402
from ai_video_generator.core.settings import load_settings  # noqa: E402
from ai_video_generator.integrations.provider_factory import (  # noqa: E402
    build_llm_client,
)

logger = get_logger(__name__)

SMOKE_SCHEMA = {
    "type": "object",
    "properties": {
        "status": {"type": "string", "enum": ["ok"]},
        "message": {"type": "string"},
    },
    "required": ["status", "message"],
}
SMOKE_SYSTEM_PROMPT = (
    "You are a connectivity health check. Reply only with the requested JSON "
    "object."
)
SMOKE_USER_PROMPT = (
    'Return JSON with "status" set to "ok" and "message" set to one short '
    "sentence confirming structured output works."
)


def _details_dict(details: object) -> dict[str, str]:
    """Normalize provider/configuration details for safe JSON output."""
    if isinstance(details, Mapping):
        return {str(key): str(value) for key, value in details.items()}
    result: dict[str, str] = {}
    for item in details or ():
        if isinstance(item, str) and "=" in item:
            key, value = item.split("=", 1)
            result[key] = value
        else:
            result.setdefault("detail", str(item))
    return result


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config-dir",
        default=None,
        help="Configuration directory (default: <repo>/config)",
    )
    parser.add_argument(
        "--provider",
        choices=["opencode_go", "groq", "gemini", "ollama"],
        default=None,
        help="Override the configured LLM provider for this request",
    )
    parser.add_argument(
        "--model",
        default=None,
        help="Override the selected provider's model for this smoke request",
    )
    parser.add_argument(
        "--json", action="store_true", help="Print a single JSON object"
    )
    parser.add_argument(
        "--plain-logs", action="store_true", help="Disable JSON logs"
    )
    parser.add_argument(
        "--show-request",
        action="store_true",
        help=(
            "Print safe request diagnostics (model, parameter names, schema "
            "size); never prints prompts or credentials"
        ),
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        settings = load_settings(config_dir=args.config_dir)
        configure_logging(settings.log_level, json_logs=not args.plain_logs)
        if args.provider:
            settings = settings.model_copy(
                update={
                    "llm": settings.llm.model_copy(
                        update={"provider": args.provider}
                    )
                }
            )
        if args.model:
            field = (
                "opencode_model"
                if settings.llm.provider == "opencode_go"
                else "groq_model"
                if settings.llm.provider == "groq"
                else "ollama_model"
                if settings.llm.provider == "ollama"
                else "model"
            )
            settings = settings.model_copy(
                update={
                    "llm": settings.llm.model_copy(
                        update={field: args.model}
                    )
                }
            )
        request = LLMRequest(
            system_prompt=SMOKE_SYSTEM_PROMPT,
            user_prompt=SMOKE_USER_PROMPT,
            response_schema_name="LLMSmokeResult",
            response_schema=SMOKE_SCHEMA,
            temperature=0.0,
            metadata={"agent": "llm_smoke_test"},
        )
        client = build_llm_client(settings)
        if args.show_request:
            describe = getattr(client, "describe_request", None)
            if describe is not None:
                print(
                    json.dumps(
                        describe(request),
                        indent=None if args.json else 2,
                        ensure_ascii=False,
                    )
                )
        started = time.monotonic()
        response = client.generate(request)
        payload = parse_json_object(response.content)
        if payload.get("status") != "ok" or not payload.get("message"):
            raise ValueError(
                "provider returned JSON that does not satisfy the smoke-test "
                "expectations"
            )
        result = {
            "status": "ok",
            "provider": response.provider,
            "model": response.model,
            "latency_ms": int((time.monotonic() - started) * 1000),
            "message": payload["message"],
            "usage": response.usage,
        }
        if args.json:
            print(json.dumps(result, ensure_ascii=False))
        else:
            print(
                f"LLM smoke test passed: provider={result['provider']} "
                f"model={result['model']} latency={result['latency_ms']}ms"
            )
            print(f"model message: {result['message']}")
        return 0
    except AppError as exc:
        details = _details_dict(exc.details)
        result = {
            "status": "error",
            "error_code": exc.code,
            "error_category": details.get("error_category"),
            "message": exc.message,
            "details": details,
        }
        print(
            json.dumps(result, indent=2, ensure_ascii=False, default=str)
            if not args.json
            else json.dumps(result, ensure_ascii=False, default=str)
        )
        logger.error(
            "LLM smoke test failed",
            extra={"error_code": exc.code, "error_details": exc.details},
        )
        return 1
    except (ScenePlanningError, ValueError, OSError) as exc:
        details = _details_dict(getattr(exc, "details", ()))
        result = {
            "status": "error",
            "error_type": type(exc).__name__,
            "error_category": details.get("error_category"),
            "message": str(exc),
            "details": details,
        }
        print(json.dumps(result, ensure_ascii=False, default=str))
        logger.error(
            "LLM smoke test failed",
            extra={"error_type": type(exc).__name__},
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
