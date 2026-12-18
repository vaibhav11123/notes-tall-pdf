"""Synthetic tall-image → multipage PDF smoke tests."""

from pathlib import Path

import numpy as np
from PIL import Image

from notes_tall_pdf.convert import (
    prepare_canvas,
    slice_pages,
    tall_image_to_multipage_pdf,
)


def _make_tall_note(width: int = 1286, height: int = 5000) -> Image.Image:
    """White canvas with dark horizontal 'ink' bands."""
    a = np.full((height, width), 255, dtype=np.uint8)
    for y in range(80, height - 80, 120):
        a[y : y + 18, 60 : width - 60] = 20
    return Image.fromarray(a, mode="L")


def test_prepare_and_slice():
    img = _make_tall_note()
    crop = prepare_canvas(img)
    pages = slice_pages(crop, page_h=1800, overlap=80, min_last=400)
    assert len(pages) >= 2
    assert pages[0].size[0] <= img.size[0]
    assert pages[0].size[1] <= 1800


def test_write_pdf(tmp_path: Path):
    img = _make_tall_note(height=4000)
    out = tmp_path / "out.pdf"
    n = tall_image_to_multipage_pdf(img, out, page_h=1800)
    assert n >= 2
    assert out.is_file()
    assert out.stat().st_size > 1000
