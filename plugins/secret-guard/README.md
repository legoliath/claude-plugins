# secret-guard

A `PreToolUse` hook on `Bash` and `Read` that refuses calls which would print a secret, and tells
Claude the safe form in the same message, so the next attempt is the right one.

## Install

```
/plugin marketplace add legoliath/claude-plugins
/plugin install secret-guard@legoliath
```

Refused:

| Call | Safe form given |
|---|---|
| `bw export`, `bw list items` / `bw get item` (whole objects), `bw get password` printed | `K=$(bw get password "<name>")` then inject it; `jq -r '.[].name'` to find names |
| `security find-generic-password ... -w` printed (macOS keychain) | capture it in `$(...)` |
| `echo` / `printf` of `$...TOKEN`, `KEY`, `SECRET`, `PASS`, `PSK` | inject it without printing |
| `env`, `printenv`, `set` alone | `env \| grep -v -i -E 'token\|key\|secret\|pass'` |
| `cat`, `head`, `less`, `grep`... of `.env`, `.netrc`, private SSH keys, `.credentials.json`, `secrets.yaml`, `*.token`, `.zshenv` | `grep -c NAME file` |
| Raw reads of Home Assistant `/config/.storage/` (passwords, tokens, backup key) | `jq` on one field |
| `Read` of the same files | `jq 'del(..\|.password?, .token?, .key?)'` |

Allowed: values captured in `$(...)` or piped on to another command, `jq` filters that keep no
secret field, `grep -c/-l/-q`, public keys, `.env.example`, and heredoc bodies written to a file
(writing a script that mentions a command is not running it).

Settings:

| Option | Default | Meaning |
|---|---|---|
| `action` | `deny` | `deny` refuses; `ask` asks you instead |
| `extra_files` | empty | Comma-separated regular expressions for more secret file paths |

Pair it with [secret-redactor](../secret-redactor), which redacts what still gets through.

Requirements: Python 3.9+ as `python3`. Test: `python3 tests/bench.py`.
