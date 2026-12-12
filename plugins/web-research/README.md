# web-research

A disciplined workflow for multi-source web research: comparing products or options, surveying
a topic, preparing a decision.

## Install

```
/plugin marketplace add legoliath/claude-plugins
/plugin install web-research@legoliath
```

- Picks a level first: a single fact gets a direct search; a comparison gets parallel read-only
  subagents, one axis each; a broad topic gets a deep-research pass.
- Logs every page in `sources.jsonl` while reading (address, date read, author, type, short exact
  quote, read or snippet only, vendor flagged).
- Climbs a reading ladder when a page refuses (WebFetch, then a browser tool, then any other
  reader you have), and never solves CAPTCHAs, creates accounts or bypasses pay-per-crawl.
- Requires two independent sources for a major claim, three for a deciding figure, and shows
  disagreeing sources side by side with their dates.
- Runs `scripts/check_citations.py answer.md sources.jsonl` before answering: every link must be
  in the log and actually read, vendor sources must be flagged, figures need a link.

Works well with the `researcher` agent from the `helper-agents` plugin. Requires Python 3.9+.
