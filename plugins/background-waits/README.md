# background-waits

A `PreToolUse` hook on `Bash` that moves foreground waits to the background. Polling loops
(`until curl ...; do sleep 5; done`, `while ...; do sleep ...; done`) and long `sleep N` freeze the
session: nothing else happens until they end. Measured over 30 days of real use: 761 such commands,
about 405 minutes of idle waiting.

## Install

```
/plugin marketplace add legoliath/claude-plugins
/plugin install background-waits@legoliath
```

The hook does not refuse the command (a refusal costs a full turn to re-issue it). It returns the
same command with `run_in_background: true` and tells Claude, in one line of context, that the end
will arrive as a notification and that it should go on with other work. It sets no permission
decision, so your permission rules and auto mode apply exactly as before.

Left alone: commands already in the background, `while read ...` text processing, loops without
`sleep`, short sleeps, `sleep` quoted in a message, and heredoc bodies written to a file. The hook
is registered with `"if": "Bash(*sleep*)"`, so it only starts for commands that mention `sleep`.

Setting:

| Option | Default | Meaning |
|---|---|---|
| `min_sleep_seconds` | `10` | A plain `sleep` this long or longer is moved to the background. Loops with `sleep` always are. |

Requirements: Python 3.9+ as `python3`. Test: `python3 tests/bench.py`.
