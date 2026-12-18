"""Core conversion: Notes tall-scan PDF/PNG → multi-page letter-ish PDF.

Apple Notes PaperKit handwriting often AirDrops as a ~100–200px-wide strip.
A proper **Share → Print → Save as PDF** (or the multi-MB Notes Quartz export)
embeds a tall high-res raster (typically ~1280–1536 px wide and tens of
thousands tall). This module:

1. Pulls that tall image out with ``pdfimages`` (preferred) or Pillow
2. Detects ink, trims margins, inverts dark canvases to black-on-white
3. Slices into ~1800px-tall pages with a small overlap
4. Writes a multi-page PDF at 150 DPI
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

DEFAULT_PAGE_H = 1800
DEFAULT_OVERLAP = 80
DEFAULT_MIN_LAST = 400
DEFAULT_RESOLUTION = 150.0
DEFAULT_JPEG_QUALITY = 85


def _extract_via_pdfimages(pdf: Path, work: Path) -> Image.Image:
    if shutil.which("pdfimages") is None:
        raise RuntimeError(
            "pdfimages not found. Install poppler "
            "(macOS: brew install poppler; Linux: apt install poppler-utils)."
        )
    dest = work / "im"
    subprocess.run(
        ["pdfimages", "-png", str(pdf), str(dest)],
        check=True,
        capture_output=True,
    )
    pngs = sorted(work.glob("im*.png"), key=lambda p: p.stat().st_size, reverse=True)
    if not pngs:
        raise RuntimeError(f"pdfimages found no images in {pdf}")

    best: tuple[int, Image.Image] | None = None
    for p in pngs:
        im = Image.open(p)
        if im.size[1] < 500:
            continue
        gray = im.convert("L")
        a = np.asarray(gray)
        # skip near-empty masks
        if (a < 240).mean() < 0.001 and (a > 15).mean() < 0.001:
            continue
        score = im.size[0] * im.size[1]
        if best is None or score > best[0]:
            best = (score, gray)
    if best is None:
        return Image.open(pngs[0]).convert("L")
    return best[1]


def _extract_via_pillow_streams(pdf: Path) -> Image.Image | None:
    """Best-effort: decode FlateDecode image XObjects without pdfimages."""
    import io
    import zlib

    data = pdf.read_bytes()
    pos = 0
    best: tuple[int, Image.Image] | None = None
    while True:
        m = re.search(rb"stream\r?\n", data[pos:])
        if not m:
            break
        start = pos + m.end()
        endm = re.search(rb"\r?\nendstream", data[start:])
        if not endm:
            break
        payload = data[start : start + endm.start()]
        dict_start = data.rfind(b"<<", max(0, pos - 3000), pos + m.start())
        hdr = data[dict_start : pos + m.start()] if dict_start != -1 else b""
        w = re.search(rb"/Width\s+(\d+)", hdr)
        h = re.search(rb"/Height\s+(\d+)", hdr)
        cs = re.search(rb"/ColorSpace\s*/(\w+)", hdr)
        filt = re.search(rb"/Filter\s*/(\w+)", hdr)
        pos = start + endm.end()
        if not (w and h and int(h.group(1)) > 2000):
            continue
        try:
            if filt and filt.group(1) == b"DCTDecode":
                img = Image.open(io.BytesIO(payload)).convert("L")
            elif filt and filt.group(1) == b"FlateDecode":
                raw = zlib.decompress(payload)
                W, H = int(w.group(1)), int(h.group(1))
                if cs and b"RGB" in cs.group(1) and len(raw) >= W * H * 3:
                    img = Image.frombytes("RGB", (W, H), raw[: W * H * 3]).convert("L")
                elif len(raw) >= W * H:
                    img = Image.frombytes("L", (W, H), raw[: W * H])
                else:
                    continue
            else:
                continue
            # Prefer color/content over soft-mask gray when sizes match:
            # soft masks are often DeviceGray; score RGB higher via width.
            score = img.size[0] * img.size[1]
            if best is None or score > best[0]:
                best = (score, img)
        except Exception:
            continue
    return best[1] if best else None


def load_tall_image(source: Path) -> Image.Image:
    """Load a tall handwriting raster from a Notes PDF or PNG."""
    source = Path(source)
    if not source.is_file():
        raise FileNotFoundError(source)

    suffix = source.suffix.lower()
    if suffix in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp"}:
        return Image.open(source).convert("L")

    if suffix != ".pdf":
        raise ValueError(f"unsupported input type: {suffix}")

    with tempfile.TemporaryDirectory(prefix="notes-tall-pdf-") as td:
        work = Path(td)
        try:
            return _extract_via_pdfimages(source, work)
        except (RuntimeError, subprocess.CalledProcessError):
            img = _extract_via_pillow_streams(source)
            if img is not None:
                return img
            raise


def prepare_canvas(img: Image.Image, pad: int = 40) -> Image.Image:
    """Crop to ink and force black ink on white paper."""
    a = np.asarray(img.convert("L"))
    if a.mean() < 128:
        ink = a > 20
        canvas = 255 - a
    else:
        ink = a < 235
        canvas = a.copy()

    rows = ink.any(axis=1)
    cols = ink.any(axis=0)
    if not rows.any() or not cols.any():
        raise RuntimeError("no ink detected in image")

    ridx = np.where(rows)[0]
    cidx = np.where(cols)[0]
    r0 = max(0, int(ridx[0] - pad))
    r1 = min(a.shape[0], int(ridx[-1] + pad))
    c0 = max(0, int(cidx[0] - pad))
    c1 = min(a.shape[1], int(cidx[-1] + pad))
    return Image.fromarray(canvas[r0:r1, c0:c1])


def slice_pages(
    crop: Image.Image,
    *,
    page_h: int = DEFAULT_PAGE_H,
    overlap: int = DEFAULT_OVERLAP,
    min_last: int = DEFAULT_MIN_LAST,
) -> list[Image.Image]:
    """Slice a tall crop into overlapping page images."""
    H, W = crop.size[1], crop.size[0]
    ys: list[list[int]] = []
    y = 0
    while y < H:
        y1 = min(H, y + page_h)
        ys.append([y, y1])
        if y1 >= H:
            break
        y = y1 - overlap

    if len(ys) >= 2 and (ys[-1][1] - ys[-1][0]) < min_last:
        ys[-2][1] = ys[-1][1]
        ys.pop()

    return [crop.crop((0, y0, W, y1)).convert("RGB") for y0, y1 in ys]


def tall_image_to_multipage_pdf(
    img: Image.Image,
    out: Path,
    *,
    page_h: int = DEFAULT_PAGE_H,
    overlap: int = DEFAULT_OVERLAP,
    min_last: int = DEFAULT_MIN_LAST,
    resolution: float = DEFAULT_RESOLUTION,
    quality: int = DEFAULT_JPEG_QUALITY,
) -> int:
    """Convert a tall PIL image to a multi-page PDF. Returns page count."""
    out = Path(out)
    crop = prepare_canvas(img)
    pages = slice_pages(crop, page_h=page_h, overlap=overlap, min_last=min_last)
    if not pages:
        raise RuntimeError("no pages produced")

    out.parent.mkdir(parents=True, exist_ok=True)
    pages[0].save(
        out,
        save_all=True,
        append_images=pages[1:],
        resolution=resolution,
        quality=quality,
    )
    return len(pages)


def convert_notes_pdf(
    source: Path,
    out: Path,
    **kwargs,
) -> int:
    """Load a Notes tall-scan PDF/PNG and write a readable multi-page PDF."""
    img = load_tall_image(Path(source))
    return tall_image_to_multipage_pdf(img, Path(out), **kwargs)


def diagnose(source: Path) -> dict:
    """Return size / quality hints for a Notes export."""
    source = Path(source)
    img = load_tall_image(source)
    w, h = img.size
    a = np.asarray(img)
    hint = "ok"
    if w < 400:
        hint = (
            "too narrow — this looks like an AirDrop/FallbackImage strip. "
            "Re-export from Notes with Share → Print → Save as PDF "
            "(expect ~1–4 MB and width ≥ ~1000 px)."
        )
    elif h < 2000:
        hint = "short image — may already be a single page"
    return {
        "path": str(source),
        "width": w,
        "height": h,
        "mean": float(a.mean()),
        "hint": hint,
    }
