#!/usr/bin/env python
"""Inspect a text-based PDF and produce page-level source provenance.

Examples:
    python scripts/inspect_pdf.py examples/mini_lesson.pdf
    python scripts/inspect_pdf.py examples/mini_lesson.pdf --pages 1-2 --json
    python scripts/inspect_pdf.py examples/mini_lesson.pdf --pages 2 --excerpts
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

from ai_video_generator.ingestion.page_extractor import (  # noqa: E402
    PageSelectionError,
    parse_page_ranges,
)
from ai_video_generator.ingestion.pdf_parser import PdfParseError  # noqa: E402
from ai_video_generator.services.document_service import (  # noqa: E402
    ingest_pdf_document,
)


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", help="Path to a text-based PDF")
    parser.add_argument(
        "--pages",
        default=None,
        help="Page selection such as 1-3,5 (default: all pages)",
    )
    parser.add_argument(
        "--excerpts",
        action="store_true",
        help="Include planning-compatible SourceExcerpt JSON",
    )
    parser.add_argument(
        "--max-chars-per-page",
        type=int,
        default=4000,
        help="Maximum characters retained per excerpt (default: 4000)",
    )
    parser.add_argument(
        "--document-id",
        default=None,
        help="Stable document ID for excerpts (default: PDF filename stem)",
    )
    parser.add_argument("--json", action="store_true", help="Print JSON")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    try:
        path = Path(args.pdf).expanduser()
        ranges = None
        if args.pages:
            # Parse the expression twice: page_count validation happens after
            # opening the document in the service.
            ranges = parse_page_ranges(args.pages)
        result = ingest_pdf_document(
            path,
            ranges,
            document_id=args.document_id,
            max_chars_per_page=args.max_chars_per_page,
        )
        payload = {
            "status": "ok",
            "path": result.document.path,
            "page_count": result.document.page_count,
            "metadata": result.document.metadata,
            "warnings": list(result.document.warnings),
            "selected_pages": [
                {
                    "page_number": page.page_number,
                    "char_count": len(page.text),
                    "text": page.text,
                }
                for page in result.selected_pages
            ],
        }
        if args.excerpts:
            payload["excerpts"] = [excerpt.to_dict() for excerpt in result.excerpts]
        if args.json:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            print(f"PDF: {payload['path']}")
            print(f"Pages: {payload['page_count']} total, {len(payload['selected_pages'])} selected")
            for warning in payload["warnings"]:
                print(f"WARNING: {warning}")
            for page in payload["selected_pages"]:
                preview = " ".join(page["text"].split())[:120]
                print(f"  p{page['page_number']} ({page['char_count']} chars): {preview}")
            if args.excerpts:
                print(f"Excerpts: {len(payload['excerpts'])}")
        return 0
    except (PdfParseError, PageSelectionError, OSError, ValueError) as exc:
        print(
            json.dumps(
                {
                    "status": "error",
                    "error": f"{type(exc).__name__}: {exc}",
                    "details": getattr(exc, "details", {}),
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
