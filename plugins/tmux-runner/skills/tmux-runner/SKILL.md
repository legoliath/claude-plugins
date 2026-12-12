---
name: tmux-runner
description: >
  Run long commands in persistent tmux sessions, locally or on another machine over SSH. Use it
  whenever a command will take a while (transfer, rsync, ffmpeg, a build, a watcher, a script that
  runs for minutes), when its output must be read later, when it needs a key sent to it or must be
  interrupted, or when the user says "let it run", "in the background but so I can watch". Not for
  short commands.
---

# tmux-runner: persistent sessions

## Why

The Bash tool forgets everything between two calls and cannot talk to a background command.
tmux keeps a named session alive: start a command, go do something else, come back to read,
send a key if it is waiting, interrupt it if it goes wrong. And the session is shared with
the user, which is what sets it apart from a plain background process.

## The user can always watch or take over

```bash
tmux attach -t NAME
```

In their own terminal they see exactly what you see, live, and can type themselves.
`Ctrl-b d` detaches without stopping anything. `tm list` reports `"attached": true` when they
are on it: then avoid sending keys without telling them.

## The verbs

Everything goes through one script. Below, `tm` is short for `python3 "${CLAUDE_SKILL_DIR}/scripts/tm.py"`:
type that full form in each Bash call (a shell alias would not survive between calls).
Output is always JSON. Outside Claude Code (cron, another shell), call the script directly:
`python3 ${CLAUDE_SKILL_DIR}/scripts/tm.py`.

```bash
tm run transfer "rsync -a --info=progress2 /src/ /dst/" --cwd /src
tm wait transfer <id> --timeout 3600   # until the end marker -> exit code
tm capture transfer --since            # what appeared since my last read
tm send transfer y                     # answer a prompt (Enter added)
tm interrupt transfer                  # C-c alone, no Enter
tm list                                # sessions: busy? attached?
tm kill transfer                       # the session; the log stays
tm --host my-server run check "..."    # same thing on another machine (SSH alias)
```

`run` creates the session if it does not exist and returns an `id`: pass it to `wait`. The
command is sent followed by `; echo "__TM_DONE_<id>_$?"`, which lets `wait` return the real
exit code rather than "nothing is happening any more".

`--host` takes any SSH host alias that logs in without a password prompt (`BatchMode=yes`).
There is no default remote host: without `--host`, everything is local.

## The typical flow

1. `run` with a meaningful name (`backup-photos`, `verify-disk`) and an explicit `--cwd`.
2. Do not stay blocked: a short `wait --timeout` for a command of a few minutes, otherwise
   come back later with `capture --since`.
3. Check the `code` returned by `wait` before announcing success.
4. `kill` only once everything is read. The log `~/.tmux-logs/NAME.log` survives anyway, on
   the session's host.

## What the script refuses, and why

- **Typing into a busy session.** The command would land in the stdin of whatever is running:
  an `rsync` in the middle of a transfer, a watcher script. `run` refuses; `--force` only when
  you know what you are doing. **Free** means, read twice in a row 150 ms apart: the pane's
  shell itself holds the terminal foreground, it is still a shell, it has no child
  (background job, `$(...)`) and the pane is not in copy mode. The refusal and `list` say why
  (`reason`) and what holds the terminal (`foreground`).
- **A name containing `.` or `:`.** tmux treats them as target separators: the session gets
  created, then cannot be reached by its name.
- **A name that already exists**, for `new`. `run` reuses it, `new` never overwrites it.

## Known pitfalls (measured)

- `current_command` (`pane_current_command`) is the name of the **leader** of the foreground
  group: a running `zsh script.sh` or `bash script.sh` shows up as `zsh`/`bash`, like an idle
  shell. Never judge "free" from that name; read `busy`.
- A nested shell (`zsh`, `ssh`, `sudo -s`) counts as busy, even at its prompt: nothing tells it
  apart from a script. Use `--force` if that is really where you want to type.
- `tmux -t name` matches **by prefix** after the exact match: the script never targets by name,
  it resolves to a `$id`. Do not bypass it with manual `tmux -t` calls in an automated flow.
- In a **zsh** terminal, an unquoted `=name` triggers `=command` expansion.
- A lone word passed to `send` that is a key name (`Up`, `Space`, `Enter`) gets interpreted.
  To send it as text: `--literal`.
- On macOS over non-interactive SSH, Homebrew is often not on `PATH`: the script looks tmux up
  with `command -v`, then falls back to `/opt/homebrew/bin/tmux` and `/usr/local/bin/tmux`.

## Notify at the end of a long command

To get a notification even if the Claude session is closed, chain it in the tmux command
itself: `tm run job 'long-command; notify-send "job done (exit $?)"'` (or any notifier you
have: `osascript`, a webhook, `ntfy`).

## Changing the busy detection

Any change to the "busy" detection must pass the bench first, exit code 0 required (each case
creates and kills its own session, nothing else is touched):

```bash
python3 "${CLAUDE_SKILL_DIR}/tests/busy-bench.py"                  # local
python3 "${CLAUDE_SKILL_DIR}/tests/busy-bench.py" --host my-server # optional, remote
```
