# helper-agents

Two subagents that run on a mid-tier model (`sonnet`), so delegated work costs less than the
main session:

## Install

```
/plugin marketplace add legoliath/claude-plugins
/plugin install helper-agents@legoliath
```

- **researcher**: read-only (no Write, Edit or Bash). Reads web pages, docs, changelogs and
  files, and reports facts with the address and date of every source, marks what it could not
  read as "not verified", shows disagreeing sources side by side, and falls back to a browser
  tool when a page refuses, without ever solving CAPTCHAs or filling in forms.
- **executor**: carries out a precise, already-decided task (edit files, run commands, count,
  test), stops when an essential detail is missing, never works around a refused command, and
  backs "done" with measured output.

Use them by name, for example "use the researcher agent to read the changelogs of X and Y".
