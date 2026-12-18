"""CLI for notes-tall-pdf."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .convert import convert_notes_pdf, diagnose


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="notes-tall-pdf",
        description=(
            "Convert Apple Notes tall-scan PDF exports into readable multi-page PDFs. "
            "Use a Print → Save as PDF export (multi-MB), not the thin AirDrop strip."
        ),
    )
    p.add_argument("input", type=Path, help="Notes PDF or tall PNG")
    p.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Output PDF path (default: <input>_pages.pdf)",
    )
    p.add_argument(
        "--page-height",
        type=int,
        default=1800,
        help="Slice height in pixels (default: 1800)",
    )
    p.add_argument(
        "--overlap",
        type=int,
        default=80,
        help="Vertical overlap between pages in pixels (default: 80)",
    )
    p.add_argument(
        "--diagnose",
        action="store_true",
        help="Print image size / quality hint and exit",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    src = args.input.expanduser().resolve()
    if not src.is_file():
        print(f"error: input not found: {src}", file=sys.stderr)
        return 1

    if args.diagnose:
        info = diagnose(src)
        print(
            f"{info['path']}\n"
            f"  size: {info['width']}×{info['height']}\n"
            f"  mean: {info['mean']:.1f}\n"
            f"  hint: {info['hint']}"
        )
        return 0 if info["hint"] == "ok" or info["hint"].startswith("short") else 2

    out = args.output
    if out is None:
        out = src.with_name(f"{src.stem}_pages.pdf")
    else:
        out = out.expanduser().resolve()

    try:
        n = convert_notes_pdf(
            src,
            out,
            page_h=args.page_height,
            overlap=args.overlap,
        )
    except Exception as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    print(f"wrote {out} ({n} pages)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
