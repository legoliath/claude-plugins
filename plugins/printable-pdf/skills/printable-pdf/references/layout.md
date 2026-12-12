# Layout conventions for print

Skeleton and reasoning. Copy the CSS, adapt the palette and fonts to the subject: a printed
document deserves as much care as a web page, only the constraint changes.

## The CSS skeleton

```css
@page {
  size: Letter;            /* or A4: must match the script's --format */
  margin: 0.7in 0.75in;
}

/* Chrome drops backgrounds when printing without this line: the greys of
   tables and charts would come out white. */
*, *::before, *::after { print-color-adjust: exact; -webkit-print-color-adjust: exact; }

html { font-size: 10.5pt; }
body {
  margin: 0;
  background: #fff;
  color: #111;
  font-family: "IBM Plex Serif", Georgia, "Times New Roman", serif;
  line-height: 1.5;
}

h1, h2, h3 {
  font-family: "IBM Plex Sans", Helvetica, Arial, sans-serif;
  font-weight: 600;
  break-after: avoid;      /* never a heading alone at the bottom of a page */
  text-wrap: balance;
}
h1 { font-size: 21pt; line-height: 1.15; margin: 0 0 6pt; }
h2 { font-size: 13pt; margin: 20pt 0 6pt; }
h3 { font-size: 11pt; margin: 12pt 0 3pt; }

p { margin: 0 0 7pt; orphans: 2; widows: 2; }

code, .data {
  font-family: "IBM Plex Mono", "SF Mono", Menlo, monospace;
  font-size: 0.88em;
}

/* None of these should be cut in two by a page break. */
table, figure, blockquote, li, .callout { break-inside: avoid; }

table { border-collapse: collapse; width: 100%; }
th, td { padding: 4pt 6pt; text-align: left; border-bottom: 0.5pt solid #bbb; }
thead th {
  font-family: "IBM Plex Sans", Helvetica, sans-serif;
  font-size: 8pt; font-weight: 600; letter-spacing: .06em;
  text-transform: uppercase; color: #555;
}
thead { display: table-header-group; }   /* the header repeats if the table overflows */
td.num { text-align: right; font-variant-numeric: tabular-nums; }

.page-break { break-before: page; }
```

## Why these choices

**Serif for the body.** On screen, sans-serif wins; on paper, serifs guide the eye along the
line and tire less over long text. Keeping sans-serif for headings also creates a clear
contrast between structure and content.

**10.5 pt with 1.5 line height.** Below 10 pt a document reads poorly once lying on a table.
Above 11.5 pt it swells into needless pages.

**`orphans` and `widows` at 2.** Prevents a single line of a paragraph from being stranded at
the top or bottom of a page. It is the detail that separates a clean printed document from
one that merely "came out of a printer".

**`display: table-header-group`.** If a table overflows onto the next page, its header repeats
by itself. Without it, the second half becomes a grid of numbers with no labels.

## Color: readable in monochrome

Many prints go out in black and white. A category told apart only by hue then disappears.
Two simple rules:

- Pick **clearly stepped greys** rather than colors of similar lightness. A scale that holds:
  `#e2e2e2` -> `#b0b0b0` -> `#6e6e6e` -> `#1a1a1a`.
- Always **double the information**: the value written next to the bar, a label in the legend,
  a pattern. Color becomes a comfort, not the only carrier of meaning.

A single accent color, kept for headings or a rule line, is perfectly justifiable: it costs
little ink and structures the page. What to avoid is large fills.

## Paper size

| Format | Inches | Points | Where |
|---|---|---|---|
| Letter | 8.5 x 11 | 612 x 792 | North America (**default**) |
| A4 | 8.27 x 11.7 | 595 x 842 | most of the world |
| Legal | 8.5 x 14 | 612 x 1008 | legal documents |
| A5 | 5.83 x 8.27 | 420 x 595 | booklets |

The `@page { size: }` value and the script's `--format` option must agree: the script compares
the real dimensions of the produced PDF and reports any mismatch.

## What deserves to exist on paper and not on screen

A printed document is often used **during** a task, away from the computer. That opens up forms
the screen does not justify:

- a **checklist to tick** for a procedure to follow on site;
- **note areas** left blank next to a table of readings;
- a **one-page summary** up front, so the essentials fit on the first sheet;
- a **date of issue** in the footer, because a printed sheet outlives its source and six
  months later nobody knows when it was made.

Asking what the moment will look like when the person holds the sheet in hand is worth more
than reusing the web page as it is.
