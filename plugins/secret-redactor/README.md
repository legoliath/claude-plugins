# secret-redactor

A `PostToolUse` hook on `Bash` and `Read` that replaces secret values in the tool's output before
Claude reads it. A rule such as "never print a secret" is not enough: leaks come from the
convenient command that prints the whole object. This hook rewrites the output instead.

## Install

```
/plugin marketplace add legoliath/claude-plugins
/plugin install secret-redactor@legoliath
```

What it redacts:

- `key: value` and `key=value` pairs whose key names a secret (password, passphrase, psk, secret,
  api_key, token, private_key, encryption_key, totp, and a few French words), when the value looks
  like a secret: one block without spaces, not a template, a variable, code or an e-mail address;
- `"name": "... key ...", "value": "..."` fields of password-manager JSON;
- JWTs, `Bearer` tokens, PEM private-key blocks, AWS access key ids, common provider key formats
  (`sk-...`, GitHub, Slack, GitLab tokens);
- `scheme://user:password@host`, `?token=`/`?password=`-style query strings, invitation and
  password-reset links.

How: `hookSpecificOutput.updatedToolOutput` with the same shape as the tool's output (Claude Code
rejects any other shape). Nothing is returned when nothing was redacted, so it never overwrites
another hook. It never blocks, and any internal error leaves the output unchanged.

Setting (`/config` or the plugin's configuration dialog):

| Option | Default | Meaning |
|---|---|---|
| `placeholder` | `[REDACTED]` | Text that replaces each secret value |

Limits: pattern-based. It catches the common shapes, not every secret; a password on a line of its
own with no key word stays visible. Pair it with [secret-guard](../secret-guard), which refuses the
commands that print secrets in the first place.

Requirements: Python 3.9+ as `python3`. Test: `python3 tests/bench.py`.
