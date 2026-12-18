# notes-tall-pdf

Turn **Apple Notes** handwriting exports into readable multi-page PDFs.

Notes PaperKit handwriting often leaves the app looking fine, but AirDrop / Share-as-PDF dumps a useless ~100–200px-wide strip (`FallbackImage`). A proper **Print → Save as PDF** embeds a tall high-res scan (~1280–1536×30k px). This tool slices that scan into letter-height pages.

## How it works

```
Notes (Print → Save as PDF)
        │
        ▼
  tall raster inside PDF   ←── pdfimages extracts this
  (e.g. 1536 × 31476)
        │
        ▼
  crop to ink, black-on-white
        │
        ▼
  slice ~1800px pages (+ overlap)
        │
        ▼
  multi-page PDF @ 150 DPI
```

Same pipeline used to rebuild scaling-book Chapter 2–4 solution PDFs from Notes exports.

## Requirements

- Python 3.10+
- [Poppler](https://poppler.freedesktop.org/) (`pdfimages`) — strongly recommended  
  - macOS: `brew install poppler`  
  - Debian/Ubuntu: `sudo apt install poppler-utils`

## Install

```bash
cd notes-tall-pdf
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Usage

```bash
# Check whether an export is usable
notes-tall-pdf ~/Downloads/"New Note.pdf" --diagnose

# Convert
notes-tall-pdf ~/Downloads/"New Note.pdf" -o chapter02_solutions.pdf
```

Good exports are typically **1–4 MB** with embedded image width **≥ ~1000 px**.  
Bad AirDrop strips are **~50–150 KB** and **~100–220 px** wide — re-export; do not upsample.

### Getting a good Notes export (macOS / iPad)

1. Open the handwritten note in **Notes**
2. Share → **Print** → **Save as PDF** (not Share → PDF / AirDrop image)
3. Drop the multi‑MB PDF into Downloads and run `notes-tall-pdf`

## Library API

```python
from notes_tall_pdf import convert_notes_pdf

n = convert_notes_pdf("New Note.pdf", "readable.pdf")
print(n, "pages")
```

## License

MIT
