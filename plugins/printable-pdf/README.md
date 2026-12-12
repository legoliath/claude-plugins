# printable-pdf

Print-ready PDFs from HTML. Claude writes an HTML page laid out for paper (white background,
serif body, page-break rules, greys that survive black-and-white printing) and renders it with
headless Chrome, so the real print CSS (`@page`, `break-inside`, `print-color-adjust`) applies.

## Install

```
/plugin marketplace add legoliath/claude-plugins
/plugin install printable-pdf@legoliath
```

What it adds:

- the `printable-pdf` skill, with a CSS skeleton and layout conventions in
  `skills/printable-pdf/references/layout.md`;
- the `html2pdf.py` script (called `html2pdf` in the skill), run by its path from the skill:
  `html2pdf doc.html doc.pdf [--format letter|a4|legal|a5] [--landscape] [--preview]`.
  It checks the page size, page count and extractable text, and `--preview` writes one PNG per
  page for a visual check.

Requirements: Chrome, Chromium, Edge or Brave (or `CHROME_PATH`), Python 3.9+.
Optional: `pypdf` (checks), `pypdfium2` or `pdftoppm` (previews).
