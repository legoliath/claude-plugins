---
name: printable-pdf
description: >
  Make a PDF meant for paper (Letter by default, white background, ink-saving) by rendering HTML in
  headless Chrome. Use it whenever the user asks for a PDF, a "printable" document or something
  "to print", a sheet, a guide or a cheat sheet for the printer, or to turn a page just produced
  into a PDF. Not for reading, merging or filling in an existing PDF.
---

# Printable PDF

## Why this skill exists

A PDF made for the screen and a PDF made for paper are not the same object. On paper, a dark
background wastes ink and makes text less sharp, bright colors do not survive black and white,
and a block split in two by a page break becomes unreadable. This skill encodes those
constraints once, so that every document comes out of the printer ready to use.

Rendering goes through headless Chrome rather than a Python PDF library: that keeps a real CSS
layout (typography, tables, hierarchy) instead of rebuilding it element by element.

## The flow

1. Write an HTML file laid out for paper (see the conventions below).
2. Run the converter on it. Below, `html2pdf` is short for
   `python3 "${CLAUDE_SKILL_DIR}/scripts/html2pdf.py"`: type that full form in each Bash call.
3. The script renders the PDF with Chrome and checks it with pypdf: page count, actual
   dimensions, extractable text. It refuses an empty PDF and flags a wrong format.
4. Hand the file to the user (attach it where the client allows, otherwise give its path).

```bash
html2pdf document.html document.pdf
```

Useful options: `--format a4` (letter, legal, a4, a5), `--landscape`, `--wait 8000` (ms for
fonts), `--preview`. Margins are set by the CSS `@page` rule, not by an option.
If Chrome is installed somewhere unusual, set `CHROME_PATH`.

## Layout conventions

These rules are in `references/layout.md`, with a complete CSS skeleton to copy. Read that file
before writing the HTML: it saves reinventing the settings every time.

The essentials:

- **White background, black text.** No dark theme, no large color fills. Paper is already
  white; any background ink is waste.
- **One appearance.** Unlike a web page, a printed document has no light/dark theme to handle.
  Declare colors directly, without tokens or `prefers-color-scheme`.
- **Readable in black and white.** Many prints are monochrome. If a chart or table tells
  categories apart by color, double the information: clearly stepped greys, a pattern, or
  simply the value written next to it.
- **Serif for body text.** On paper a serif reads better than a sans-serif over long passages.
  Keep sans-serif for headings and monospace for data.
- **Control page breaks.** A heading orphaned at the bottom of a page, a table cut in two or a
  procedure step split across pages breaks reading. `break-inside: avoid` and
  `break-after: avoid` fix that; the CSS skeleton already applies them in the right places.
- **Physical units.** On paper `pt` and `in` mean something, `px` does not. Size text in
  points (10.5 pt body is a good start) and margins in inches or millimetres.

## Watch out for

**Remote fonts.** Chrome has to download them at render time. The script allows a delay for
that, but always declare a real fallback stack (`Georgia, serif`): if the network is missing,
the document stays correct instead of falling back to an arbitrary system font.

**Grey fills do not print by default.** Chrome drops backgrounds when printing unless the CSS
explicitly asks for `print-color-adjust: exact`. Without it, chart bars and table headers come
out white.

**Check before delivering.** The script checks the format and the presence of text, but it does
not see the layout. When the document has several pages or contains tables, turn it into images
and look at them: a table cut in the wrong place cannot be detected any other way.

```bash
html2pdf doc.html doc.pdf --preview
```

That writes one PNG per page next to the PDF, to read with the image-reading tool
(pypdfium2 or pdftoppm render every page; macOS `sips` only the first).

## Requirements

Chrome, Chromium, Edge or Brave; Python 3.9+. Optional: `pypdf` for the checks,
`pypdfium2` or `pdftoppm` for previews.
