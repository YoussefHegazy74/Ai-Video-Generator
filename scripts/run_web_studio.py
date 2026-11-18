#!/usr/bin/env python
"""Run the local web studio API and frontend."""

from __future__ import annotations

import argparse
import ipaddress
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument(
        "--allow-nonlocal",
        action="store_true",
        help="Allow a non-loopback bind only with an explicit auth mode",
    )
    parser.add_argument(
        "--auth-mode",
        choices=["accounts", "proxy", "token"],
        default=None,
        help="accounts = local users; proxy = trusted header; token = bearer token",
    )
    return parser.parse_args(argv)


def _is_loopback(host: str) -> bool:
    if host in {"localhost", ""}:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _deployment_guard(args: argparse.Namespace) -> str | None:
    if _is_loopback(args.host):
        return None
    mode = args.auth_mode or os.environ.get("AIVG_WEB_AUTH_MODE")
    if not args.allow_nonlocal:
        return "non-local binding requires --allow-nonlocal and an auth mode"
    if mode not in {"accounts", "proxy", "token"}:
        return "non-local binding requires --auth-mode accounts, proxy, or token"
    if mode == "token" and not os.environ.get("AIVG_WEB_API_TOKEN"):
        return "token auth mode requires AIVG_WEB_API_TOKEN"
    return None


def main(argv: list[str] | None = None) -> int:
    args = _args(argv)
    guard_error = _deployment_guard(args)
    if guard_error:
        print(f"refusing unsafe deployment: {guard_error}", file=sys.stderr)
        return 2
    if args.auth_mode:
        os.environ["AIVG_WEB_AUTH_MODE"] = args.auth_mode
    try:
        import uvicorn
    except ImportError:
        print(
            "FastAPI/uvicorn are not installed. Run "
            "python -m pip install -e '.[web]'.",
            file=sys.stderr,
        )
        return 2
    uvicorn.run(
        "ai_video_generator.api.app:app",
        host=args.host,
        port=args.port,
        reload=False,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
