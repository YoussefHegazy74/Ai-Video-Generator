#!/usr/bin/env python
"""Extract embedded PDF figures with page provenance.

Example:
    python scripts/extract_pdf_figures.py examples/mini_lesson.pdf --pages 1-2 \
      --output-dir artifacts/figures/mini
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_video_generator.ingestion.figure_extractor import (  # noqa: E402
    FigureExtractionError,
    extract_page_figures,
    save_figures,
)
from ai_video_generator.ingestion.page_extractor import parse_page_ranges  # noqa: E402


def _args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf")
    parser.add_argument("--pages", default=None, help="Page ranges such as 1-2,4")
    parser.add_argument("--output-dir", default=None)
    parser.add_argument("--json", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _args(argv)
    try:
        if args.pages:
            ranges = parse_page_ranges(args.pages)
            pages = [
                page
                for item in ranges
                for page in range(item.start_page, item.end_page + 1)
            ]
        else:
            pages = [1]
        figures = extract_page_figures(args.pdf, pages)
        payload = {
            "status": "ok",
            "count": len(figures),
            "figures": [figure.metadata() for figure in figures],
        }
        if args.output_dir:
            manifest = save_figures(figures, args.output_dir)
            payload["manifest"] = str(manifest)
        if args.json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print(f"Figures: {len(figures)}")
            for figure in figures:
                print(
                    f"  {figure.figure_id} page={figure.page_number} "
                    f"{figure.mime_type} {figure.size_bytes} bytes"
                )
        return 0
    except (FigureExtractionError, ValueError, OSError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
