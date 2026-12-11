"""Renders AI-Risk-Radar.pptx to per-slide PNGs for visual QA (LibreOffice + PyMuPDF)."""

import pathlib
import subprocess
import sys

import pymupdf

HERE = pathlib.Path(__file__).parent
SOFFICE = r"C:\Program Files\LibreOffice\program\soffice.com"


def main() -> None:
    """Convert the deck to PDF, then write render/slide-NN.png at 110 dpi."""
    deck = HERE / "AI-Risk-Radar.pptx"
    out = HERE / "render"
    out.mkdir(exist_ok=True)
    for old in out.glob("*"):
        old.unlink()
    subprocess.run([SOFFICE, "--headless", "--convert-to", "pdf", "--outdir", str(out), str(deck)], check=True, timeout=300)
    pdf = pymupdf.open(out / "AI-Risk-Radar.pdf")
    pages = [int(p) for p in sys.argv[1:]] or range(1, pdf.page_count + 1)
    for n in pages:
        pdf[n - 1].get_pixmap(dpi=110).save(out / f"slide-{n:02d}.png")
    print(f"rendered {len(list(pages))} of {pdf.page_count} slides to {out}")


if __name__ == "__main__":
    main()
