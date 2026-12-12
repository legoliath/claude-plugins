# proof-before-done

A `Stop` hook that re-reads Claude's final answer and sends it back once when it overclaims. It is
deterministic (regular expressions, no model): a trial with a small model as reviewer gave 33 false
blocks out of 41.

## Install

```
/plugin marketplace add legoliath/claude-plugins
/plugin install proof-before-done@legoliath
```

Rules, judged on Claude's own words (quotations, inline code, code blocks and `>` lines are ignored):

| Rule | Fires when the answer... |
|---|---|
| `done-bare` | announces a result ("it's done", "fixed", "all set", "is now ready") with no tool call in the turn, or near its end without naming any proof (test run, output read, file re-read, count) |
| `unverified` | leaves something "not verified" or "unconfirmed" without saying why it can't be checked |
| `asks-go` | ends by asking permission for reversible work ("want me to...?", "shall I...?", "if you like, I can..."); a question about a purchase, a send, a deletion, a push, an install or your accounts is fine |
| `links` | gives a web address that isn't a link, or quotes products with prices and no link at all |

Claude gets the reason on stderr (exit code 2), fixes the answer, and finishes. It blocks at most
once per turn: when Claude resumes because of a Stop hook, `stop_hook_active` is true and the answer
goes through.

Settings:

| Option | Default | Meaning |
|---|---|---|
| `language` | `en` | Phrasings to look for: `en`, `fr` or `both` |
| `disabled_rules` | empty | Comma-separated rules to switch off, e.g. `links,asks-go` |
| `log_blocks` | `false` | Append each block (rules, last 200 characters) to `blocks.jsonl` in the plugin's data directory, to see how often each rule fires |

Limits: phrasing-based, so it misses claims worded otherwise and can misfire on unusual wording; the
one-block-per-turn rule bounds the cost of a misfire to one extra pass.

Requirements: Python 3.9+ as `python3`. Test: `python3 tests/bench.py`.
