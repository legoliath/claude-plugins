#!/usr/bin/env python3
"""Render an HTML file to a printable PDF with headless Chrome, then check it.

Chrome is used rather than a Python PDF library because it applies the real
print CSS (@page, break-inside, print-color-adjust): the layout you write is
exactly the layout that comes out.

    python3 html2pdf.py document.html document.pdf
    python3 html2pdf.py doc.html doc.pdf --format a4 --landscape --preview
"""
import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

__version__ = "1.0.0"

# Checked first (macOS application bundles), then the PATH names below.
BROWSERS = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
]
PATH_NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
              "microsoft-edge", "brave-browser")

# width x height in PostScript points (1 pt = 1/72 in)
FORMATS = {
    "letter": (612.0, 792.0),
    "legal": (612.0, 1008.0),
    "a4": (595.28, 841.89),
    "a5": (419.53, 595.28),
}


def find_chrome():
    env = os.environ.get("CHROME_PATH")
    if env and os.path.isfile(env) and os.access(env, os.X_OK):
        return env
    for c in BROWSERS:
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    for name in PATH_NAMES:
        p = shutil.which(name)
        if p:
            return p
    sys.exit("No Chrome/Chromium found (set CHROME_PATH to point at one): cannot render the PDF.")


def _launch(chrome, html, pdf, wait_ms, mode, profile):
    cmd = [
        chrome,
        mode,                       # --headless=new, or --headless on older Chrome
        "--disable-gpu",
        "--no-sandbox",
        "--no-first-run",
        "--no-default-browser-check",
        f"--user-data-dir={profile}",
        # give remote fonts time to arrive before rendering
        f"--virtual-time-budget={wait_ms}",
        "--run-all-compositor-stages-before-draw",
        "--no-pdf-header-footer",
        f"--print-to-pdf={pdf}",
        html.resolve().as_uri(),
    ]
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def _wait_for_pdf(proc, pdf, limit_s):
    """Wait until the PDF is written AND stable, then stop Chrome.

    Headless Chrome does not always exit after --print-to-pdf: depending on the
    version it stays alive indefinitely while the file is already complete.
    Waiting for it to exit would block for nothing, so we watch the file
    instead and terminate the process ourselves once it stops growing.
    """
    start = time.monotonic()
    size = -1
    stable = 0
    while time.monotonic() - start < limit_s:
        if proc.poll() is not None and pdf.exists() and pdf.stat().st_size > 0:
            return True
        if pdf.exists():
            s = pdf.stat().st_size
            stable = stable + 1 if s == size and s > 0 else 0
            size = s
            if stable >= 3:            # ~0.9 s without change: the file is done
                break
        time.sleep(0.3)

    for stop in (proc.terminate, proc.kill):
        if proc.poll() is None:
            stop()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
    return pdf.exists() and pdf.stat().st_size > 0


def render(chrome, html, pdf, wait_ms):
    if pdf.exists():
        pdf.unlink()               # otherwise an old render looks like a new one
    limit = wait_ms / 1000 + 45
    err = ""

    for mode in ("--headless=new", "--headless"):
        with tempfile.TemporaryDirectory() as profile:
            proc = _launch(chrome, html, pdf, wait_ms, mode, profile)
            if _wait_for_pdf(proc, pdf, limit):
                return
            err = (proc.stderr.read() or b"").decode(errors="replace") if proc.stderr else ""

    sys.exit(f"Chrome produced no PDF.\n{err[-1500:]}")


def check(pdf, expected, landscape):
    """Check format, page count and extractable text. Returns the page count."""
    try:
        from pypdf import PdfReader
    except ImportError:
        print("  ! pypdf missing: checks skipped (pip install pypdf)", file=sys.stderr)
        return -1

    reader = PdfReader(str(pdf))
    n = len(reader.pages)
    if n == 0:
        sys.exit("The PDF has no pages.")

    exp_w, exp_h = (expected[1], expected[0]) if landscape else expected
    p0 = reader.pages[0].mediabox
    w, h = float(p0.width), float(p0.height)
    if abs(w - exp_w) > 3 or abs(h - exp_h) > 3:
        print(
            f"  ! unexpected format: {w:.0f}x{h:.0f} pt "
            f"instead of {exp_w:.0f}x{exp_h:.0f}. "
            "Check the @page rule in the CSS.",
            file=sys.stderr,
        )
    else:
        print(f"  format   {w/72:.2f} x {h/72:.2f} in  (as expected)")

    text = "".join((reader.pages[i].extract_text() or "") for i in range(min(n, 3)))
    if len(text.strip()) < 40:
        print(
            "  ! almost no extractable text: blank page, "
            "or content rendered only as images?",
            file=sys.stderr,
        )
    else:
        print(f"  text     {len(text.strip())} characters on the first pages")
    return n


def previews(pdf, pages):
    """Write one PNG per page, to check the layout visually.

    Three engines in order of preference. pypdfium2 and pdftoppm render every
    page; sips, built into macOS, only does the first one. That is little, but
    often enough to spot a missing font or an overflow without installing
    anything just to take a look.
    """
    try:
        import pypdfium2 as pdfium
    except ImportError:
        pass
    else:
        doc = pdfium.PdfDocument(str(pdf))
        for i in range(len(doc)):
            path = pdf.with_name(f"{pdf.stem}-p{i+1}.png")
            doc[i].render(scale=110 / 72).to_pil().save(path)
            print(f"  preview  {path.name}")
        return

    if shutil.which("pdftoppm"):
        subprocess.run(
            ["pdftoppm", "-png", "-r", "110", str(pdf), str(pdf.with_suffix(""))],
            check=False,
        )
        for p in sorted(pdf.parent.glob(f"{pdf.stem}-*.png")):
            print(f"  preview  {p.name}")
        return

    if shutil.which("sips"):
        path = pdf.with_name(f"{pdf.stem}-p1.png")
        r = subprocess.run(
            ["sips", "-s", "format", "png", str(pdf), "--out", str(path)],
            capture_output=True, check=False,
        )
        if path.exists():
            print(f"  preview  {path.name}  (page 1 only: sips)")
            if pages > 1:
                print("           for every page: pip install pypdfium2")
            return
        print(f"  ! sips failed: {r.stderr.decode(errors='replace')[-200:]}",
              file=sys.stderr)

    print("  ! no preview engine: pip install pypdfium2", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description="HTML -> printable PDF")
    # optional so that `--version` alone works; checked right after
    ap.add_argument("html", type=Path, nargs="?")
    ap.add_argument("pdf", type=Path, nargs="?")
    ap.add_argument("--format", default="letter", choices=sorted(FORMATS),
                    help="expected paper size, must match the CSS @page size (default letter)")
    ap.add_argument("--landscape", action="store_true")
    ap.add_argument("--wait", type=int, default=8000,
                    help="ms allowed for fonts to load (default 8000)")
    ap.add_argument("--preview", action="store_true",
                    help="also write one PNG per page for a visual check")
    ap.add_argument("--version", action="store_true", help="print the version and exit")
    a = ap.parse_args()

    if a.version:
        print(f"html2pdf {__version__}")
        return

    if a.html is None or a.pdf is None:
        ap.error("an HTML input file and a PDF output file are required")
    if not a.html.is_file():
        sys.exit(f"Not found: {a.html}")
    a.pdf.parent.mkdir(parents=True, exist_ok=True)

    chrome = find_chrome()
    print(f"  engine   {Path(chrome).name}")
    render(chrome, a.html, a.pdf, a.wait)

    pages = check(a.pdf, FORMATS[a.format], a.landscape)
    kb = a.pdf.stat().st_size / 1024
    print(f"  result   {a.pdf}  ({pages} page(s), {kb:.0f} KB)")

    if a.preview and pages != 0:
        previews(a.pdf, pages)


if __name__ == "__main__":
    main()
