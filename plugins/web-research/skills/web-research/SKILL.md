---
name: web-research
description: >
  Multi-source web research: survey a topic, compare products or options, prepare a decision. Use it
  whenever the user says "research...", "look at what exists", "find me..." (a product, tool, rule,
  solution), "compare", "which one should I pick", "what do people use", "check whether this is
  true", or when an answer will have to cite several pages. Keeps sources in a log file, climbs a
  reading ladder when a page refuses, and checks citations before answering. NOT for a single fact
  (a price, a date, an address: just search for it directly).
---

# Web research: sources in a file, citations checked

The point is to make "I read it, here is the link" verifiable: every claim in the answer points
to a page that was actually opened, on a known date.

## 1. Level (before the first tool call)
- **One fact** (price, date, spec): WebSearch plus one read, no log. End of this skill.
- **Comparison, 2 to 6 options**: run `date +%F` first. Then 2 to 4 read-only research subagents
  in parallel (the `researcher` agent of the `helper-agents` plugin if installed, otherwise any
  read-only agent), one axis each (one option or one criterion). You keep the log.
- **Broad topic, heavy decision, more than 15 sources**: a deep-research workflow if you have one,
  then the check in section 5.

Subagents do not write files: ask them to end with one JSON line per page read (format in
section 2); their "blocked" comes back to you, and you climb the ladder of section 3.
Each subagent brief contains: the date, the axis, the list of sources or vendors to cover (they
skip half of them otherwise), "read the pages, not the snippets", the JSON format, and
"a retailer or vendor = `vendor`, `flagged: true`".

## 2. Log
One folder per research, somewhere durable (not a temp folder that gets wiped), for example
`./research/<YYYY-MM-DD>-<topic>/`: `sources.jsonl` (one line per page, written **while
reading**, not afterwards) and `answer.md`.
```json
{"url": "https://...", "read_on": "2026-01-15", "author": "Example Store", "type": "vendor",
 "quote": "<= 25 words, exact", "status": "read", "flagged": true}
```
- `type`: `primary` (manufacturer, law, study), `vendor` (sells or ranks itself), `blog`, `forum`.
- `status`: `read` (page opened) or `snippet` (search result only: a lead, never proof).
- Only open addresses seen in a search result or on a page you read, never guessed ones
  (a 404 usually means a guessed address).

## 3. A page refuses: the reading ladder, in this order
1. **WebFetch**. It returns a summary, not the text. For a price or a quote that carries the
   verdict, re-read the page with a browser tool's page-text reader before quoting it.
2. 403 / 429 / timeout / empty page: a **browser tool** if one is available (navigate, then read
   the page text, then close the tab).
3. Still refused: any other reader you have (a local scraper, a second browser). Skip what you
   do not have.
4. Otherwise: `status: "snippet"`, and the answer says "blocked after fallback: <site>".
- A site that answers **402** (pay-per-crawl) or forbids automated access: do not work around
  it; note it and move on to another source.
- Never solve a CAPTCHA, click "I am human", create an account or submit a form. A bot check on
  screen means: next rung, or stop. In a browser, read only: no click that sends, buys or accepts.

## 4. How many sources
- **Major claim**: **2** independent sources read (two pages from the same publisher, or a blog
  copying a press release, count as one).
- **Price, legal rule, figure that decides a purchase**: **3**, or show them side by side, dated,
  without averaging. Prices delivered to the user's country.
- **Vendor** that ranks itself first or praises its own product: fine for a fact about itself
  (price, spec), never alone for a ranking; say so ("according to the manufacturer") and
  `flagged: true`.
- Two sources that disagree: show both, with their dates. Do not average them.

## 5. Check before answering
1. Write `answer.md`. Every paragraph that cites a vendor needs a cue word ("according to the
   vendor / the manufacturer"), and every figure needs a link in its paragraph, the verdict
   included.
2. `python3 "${CLAUDE_SKILL_DIR}/scripts/check_citations.py" answer.md sources.jsonl`
3. Fix each reported line (read the page, add the link, flag the vendor, or drop the claim),
   then rerun. **Three rounds at most**; whatever is left goes under "not verified".
4. One critical pass: what would a sceptic challenge? A major gap gets a targeted search.

Two sample inputs show what the checker accepts and rejects:
`scripts/examples/answer-good.md`, `scripts/examples/answer-bad.md`, with
`scripts/examples/sources.jsonl`.

## 6. Shape of the answer
**Verdict first** (1 to 2 sentences); then the facts, each with a full `[title](url)`; vendors
flagged; at the end: **not verified** and why, blocked pages, and the path of the research
folder. Never end with "want me to check?": whatever could be read has been read.
