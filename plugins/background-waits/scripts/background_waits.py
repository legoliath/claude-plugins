#!/usr/bin/env python3
"""PreToolUse hook (Bash): move foreground waits to the background instead of blocking the session.

Why: polling loops (`until ...; do sleep N; done`, `while ...; do sleep ...`) and long `sleep N`
run in the foreground freeze the agent: nothing else happens until they end. Measured over 30 days
of real use: 761 such commands, about 405 minutes of idle waiting. A first version refused them
(exit 2); each refusal cost a full turn to re-issue the command. This version CORRECTS instead: it
returns the same command with `run_in_background: true` (updatedInput, without a
permissionDecision, so permission rules and the auto-mode classifier still apply as usual) plus
one line of context telling the model that the end will arrive as a notification.

Left alone: commands already in the background, `while read ...` (text processing), loops without
sleep, short sleeps (under the threshold), and `sleep` quoted in a message or an echo. A Monitor
command also reaches PreToolUse as a Bash call; updatedInput has no effect on it, so it runs as is.

Never fails the tool call: any internal error lets the command through unchanged (exit 0).

Settings (plugin userConfig, read from the environment):
  CLAUDE_PLUGIN_OPTION_MIN_SLEEP_SECONDS   a plain sleep this long or longer counts as a wait (default 10)
"""
import json
import os
import re
import sys


def threshold():
    try:
        v = float(os.environ.get("CLAUDE_PLUGIN_OPTION_MIN_SLEEP_SECONDS", "") or 10)
        return v if v > 0 else 10
    except ValueError:
        return 10


LOOP = re.compile(r"(?:^|[;&|(\n{]|\bthen\b|\bdo\b)\s*(until|while)\b(?!\s+(?:IFS=\S*\s+)?read\b)"
                  r"(?P<body>.*?\bdo\b.*?\bsleep\s+[0-9$\"'{(])", re.S)
SLEEP = re.compile(r"(?:^|[;&|(\n{]|\bthen\b|\bdo\b|&&|\|\|)\s*sleep\s+(\d+(?:\.\d+)?)([smhd]?)\b")
UNIT = {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400}

CONTEXT = ("background-waits: {what} in the foreground, so the command was moved to the background "
           "(run_in_background). Its end will arrive as a notification: do not poll it, go on with other work.")


# A heredoc body is data when it goes to cat, tee, python...; it stays commands when it goes to a shell
# (bash, sh, zsh, ssh). Data bodies are removed before judging: writing a script that contains
# `sleep 30` to a file is not a wait.
HEREDOC = re.compile(r"<<-?[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1[^\n]*\n.*?\n[ \t]*\2[ \t]*(?=\n|$)", re.S)


def without_data(c):
    def strip(m):
        line = c[c.rfind("\n", 0, m.start()) + 1:m.start()]
        if re.search(r"(?:^|[\s|;&(/])(?:bash|sh|zsh|ssh)(?=\s|$)", line):
            return m.group(0)
        return "<<" + m.group(2)
    return HEREDOC.sub(strip, c)


def verdict(cmd):
    """What kind of wait the command is, or None."""
    cmd = without_data(cmd)
    if LOOP.search(cmd):
        return "until/while loop with sleep"
    limit = threshold()
    for n, u in SLEEP.findall(cmd):
        if float(n) * UNIT[u] >= limit:
            return "sleep %s%s" % (n, u)
    return None


def correct(tool_input):
    """(corrected input, reason) or (None, None)."""
    if tool_input.get("run_in_background"):
        return None, None
    what = verdict(tool_input.get("command") or "")
    if not what:
        return None, None
    return dict(tool_input, run_in_background=True), what


def main():
    try:
        d = json.load(sys.stdin)
        if d.get("tool_name") != "Bash":
            return 0
        new, what = correct(d.get("tool_input") or {})
        if not new:
            return 0
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "updatedInput": new,
                                                 "additionalContext": CONTEXT.format(what=what)}}))
    except Exception:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
