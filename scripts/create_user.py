#!/usr/bin/env python
"""Create a local studio account without public registration."""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_video_generator.core.settings import load_settings  # noqa: E402
from ai_video_generator.services.auth import AuthError, AuthStore  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument("--config-dir", default=None)
    args = parser.parse_args(argv)
    settings = load_settings(config_dir=args.config_dir)
    password = getpass.getpass("Password (min 10 chars): ")
    confirm = getpass.getpass("Confirm password: ")
    if password != confirm:
        print("Passwords do not match.", file=sys.stderr)
        return 2
    try:
        user = AuthStore(settings.storage_root / "web" / "auth.db").register(
            args.email, password
        )
    except AuthError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"Created user {user.email} ({user.user_id})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
