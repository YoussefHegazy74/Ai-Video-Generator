#!/usr/bin/env python
"""Install a local Tesseract bundle without sudo (Debian/Ubuntu).

Downloads tesseract-ocr and requested language packages with apt-get download,
extracts them under .tools/ocr, and prints environment variables for the app.

Example:
    python scripts/setup_local_ocr.py --languages eng,ara
    export PATH="$PWD/.tools/ocr/usr/bin:$PATH"
    export TESSDATA_PREFIX="$PWD/.tools/ocr/usr/share/tesseract-ocr/5/tessdata"
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ROOT = ROOT / ".tools" / "ocr"


def _args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", default=str(DEFAULT_ROOT))
    parser.add_argument("--languages", default="eng,ara")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _args(argv)
    if not shutil.which("apt-get") or not shutil.which("dpkg-deb"):
        print("apt-get and dpkg-deb are required", file=sys.stderr)
        return 2
    target = Path(args.target).expanduser().resolve()
    packages_dir = target / "packages"
    packages_dir.mkdir(parents=True, exist_ok=True)
    packages = ["tesseract-ocr"]
    for language in [item.strip() for item in args.languages.split(",") if item.strip()]:
        packages.append(f"tesseract-ocr-{language}")
    try:
        subprocess.run(
            ["apt-get", "download", *packages],
            cwd=packages_dir,
            check=True,
        )
        for package in sorted(packages_dir.glob("*.deb")):
            subprocess.run(
                ["dpkg-deb", "-x", str(package), str(target)],
                check=True,
            )
    except subprocess.CalledProcessError as exc:
        print(f"local OCR setup failed: {exc}", file=sys.stderr)
        return 1
    tessdata = next(target.glob("usr/share/tesseract-ocr/*/tessdata"), None)
    binary = target / "usr" / "bin" / "tesseract"
    if tessdata is None or not binary.is_file():
        print(
            "downloaded packages did not contain the expected binary/data",
            file=sys.stderr,
        )
        return 1
    print("Local OCR bundle installed.")
    print(f'export PATH="{target / "usr/bin"}:$PATH"')
    print(f'export TESSDATA_PREFIX="{tessdata}"')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
