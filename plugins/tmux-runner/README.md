# tmux-runner

Run long commands in persistent, named tmux sessions from Claude Code, locally or on another
machine over SSH. Claude starts a command, goes on with other work, then comes back to read the
new output, wait for the real exit code, send a key or interrupt it. You can watch or take over
at any time with `tmux attach -t NAME`.

## Install

```
/plugin marketplace add legoliath/claude-plugins
/plugin install tmux-runner@legoliath
```

What it adds:

- the `tmux-runner` skill (`skills/tmux-runner/SKILL.md`), which tells Claude when and how to use it;
- the `tm.py` script (called `tm` in the skill), run by its path from the skill: `run`, `wait`, `capture --since`, `send`,
  `interrupt`, `list`, `kill`, all with JSON output, plus `--host <ssh-alias>` for a remote machine.

Safety: `tm run` refuses to type into a session whose terminal is held by something else (a
running script, a background job, a nested shell, copy mode), detected from the host's process
table rather than tmux's command name, which is wrong for `bash script.sh`.

Requirements: tmux, Python 3.9+, and for `--host`, an SSH alias that logs in without a prompt.

Test the busy detection locally: `python3 skills/tmux-runner/tests/busy-bench.py`.
