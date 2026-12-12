#!/usr/bin/env python3
"""tm — persistent tmux sessions driven from Claude Code.

Why this script exists
----------------------
Claude Code's Bash tool has no memory from one call to the next: shell state
does not persist, and a background command can be started but not steered.
tmux gives named sessions that survive between calls: start a command, go do
something else, come back to read the pane, send a key if it is waiting. And
the user can run `tmux attach -t NAME` in their own terminal at any time to
watch or take over.

The decisions that matter (each one was measured, not assumed):

- **Target by id, never by name.** `tmux -t name` looks for an exact match
  first, then *by prefix*: `-t build` reaches `build-release`, and a command
  lands in the wrong session. The `=name` prefix fixes that for session
  commands but not for `send-keys`/`capture-pane` (those need `=name:`). So the
  name is resolved once to `#{session_id}` (`$2`, `$11`...) by exact string
  comparison, and only the id is used afterwards.
- **Refuse to type into a busy session.** `send-keys` types into whatever holds
  the foreground: if that is an `rsync`, the command lands in its stdin.
  `#{pane_current_command}` is not enough: it is the name of the *leader* of
  the foreground process group, and the leader of `zsh script.sh` is called
  `zsh`, so a running script looked like an idle shell. We therefore read the
  host's `ps` table: the pane is free only if its own shell (`#{pane_pid}`)
  holds the terminal foreground (`tpgid`), is still a shell, has no live child
  and the pane is not in a tmux mode (copy mode).
- **Always create on a shell.** A session created with a command dies with it,
  and so does its output.
- **End marker.** `cmd; echo "__TM_DONE_<id>_$?"` is what turns "I started it"
  into "it finished, exit code 0".
- **Log file** via `pipe-pane`, because a pane's history is finite (2000 lines
  by default) and disappears on `kill`.

Output is always JSON on stdout. Error -> `{"error": ...}` and exit code 1.

Note: runs on Python 3.9 (macOS system python), so no `str | None` annotations.
"""
import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import time
import uuid

__version__ = "1.0.0"

TMUX_LOCAL = "tmux"
# A non-interactive SSH shell on macOS usually lacks Homebrew in its PATH:
# remote calls look tmux up with `command -v`, then fall back to these paths.
TMUX_REMOTE_FALLBACKS = ("/opt/homebrew/bin/tmux", "/usr/local/bin/tmux")

VALID_NAME = re.compile(r"^[A-Za-z0-9_-]+$")
# `.` and `:` are tmux target separators. A name containing them is created
# as-is, then cannot be reached with `-t name` ("can't find window"). We refuse
# rather than repair.

# Names as returned by `short_name`: no path, no leading `-` of a login shell.
SHELLS = {"zsh", "bash", "sh", "fish", "dash", "ksh"}
# The whole host, one line per process, no header. `comm` and never `args`:
# the name only, since a command line may carry a secret.
PS_FORMAT = "pid=,ppid=,pgid=,tpgid=,stat=,comm="
FREE_READINGS = 2              # consecutive free readings before typing
READING_PAUSE = 0.15           # seconds between two readings
STARTUP_DELAY = 10             # seconds for a fresh shell to reach its prompt
WIDTH, HEIGHT = 250, 50        # at 80 columns an rsync progress line wraps
HISTORY = 50000                # tmux default is 2000
LOG_DIR = "$HOME/.tmux-logs"   # on the session's host
STATE_DIR = os.path.expanduser("~/.tmux-logs/.tm-state")  # on the caller's side
MARKER = "__TM_DONE_{ident}_"
DEFAULT_LINES = 200


class TmError(Exception):
    pass


class Tmux:
    """Minimal wrapper: a list of arguments, never a local shell."""

    def __init__(self, host=None):
        self.host = host

    def _cmd(self, args, program=None):
        if self.host:
            # Remotely there is always a shell (ssh's), so every argument is
            # quoted to reach tmux (or `ps`) intact.
            ssh = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", self.host]
            if program:
                return ssh + [program] + [shlex.quote(a) for a in args]
            lookup = "command -v tmux 2>/dev/null"
            for path in TMUX_REMOTE_FALLBACKS:
                lookup += " || { [ -x %s ] && echo %s; }" % (path, path)
            script = 'exec "$(%s || echo tmux)" "$@"' % lookup
            return ssh + ["sh", "-c", shlex.quote(script), "tmux"] + [shlex.quote(a) for a in args]
        return [program or TMUX_LOCAL] + list(args)

    def run(self, args, timeout=None, program=None):
        if timeout is None:
            timeout = 30 if self.host else 10
        try:
            p = subprocess.run(self._cmd(args, program), capture_output=True, text=True,
                               timeout=timeout)
        except FileNotFoundError:
            raise TmError(f"{program} not found" if program
                          else "tmux not found; install it (apt install tmux, brew install tmux)")
        except subprocess.TimeoutExpired:
            raise TmError(f"{program or 'tmux'} did not answer within {timeout} s")
        return p.returncode, p.stdout, p.stderr

    def ok(self, args, timeout=None):
        rc, out, err = self.run(args, timeout)
        if rc != 0:
            raise TmError((err or out).strip() or f"tmux returned {rc}")
        return out

    # -- resolution ---------------------------------------------------------

    def server_running(self):
        rc, _, _ = self.run(["list-sessions"])
        return rc == 0

    def id_of(self, name):
        """Id `$N` of the session named exactly `name`, or None."""
        rc, out, _ = self.run(["list-sessions", "-F", "#{session_id}",
                               "-f", "#{==:#{session_name},%s}" % name])
        if rc != 0:
            return None                       # no server means no session
        lines = [l for l in out.splitlines() if l.strip()]
        return lines[0] if lines else None

    def require(self, name):
        sid = self.id_of(name)
        if not sid:
            raise TmError(f"session '{name}' not found")
        return sid

    def processes(self):
        """`ps` table of the session's host (see `read_ps`), or None if unreadable."""
        try:
            rc, out, _ = self.run(["-A", "-o", PS_FORMAT], program="ps")
        except TmError:
            return None
        return read_ps(out) if rc == 0 else None

    def info(self, sid):
        out = self.ok(["display-message", "-p", "-t", sid,
                       "#{session_name}\t#{pane_current_command}\t#{pane_pid}\t"
                       "#{session_attached}\t#{session_created}\t"
                       "#{pane_width}x#{pane_height}\t#{pane_dead}\t#{pane_in_mode}"])
        name, cmd, pid, att, created, size, dead, mode = out.rstrip("\n").split("\t")
        return {
            "session": name, "id": sid, "current_command": cmd, "pid": int(pid),
            **assess(self.processes(), int(pid), mode == "1"),
            "attached": att != "0", "created": int(created), "size": size,
            "pane_dead": dead == "1", "in_mode": mode == "1",
        }

    def capture(self, sid):
        out = self.ok(["capture-pane", "-p", "-J", "-S", "-", "-t", sid])
        # rstrip: with -J the first line of a 250-column pane comes back padded
        # with spaces
        lines = [l.rstrip() for l in out.split("\n")]
        while lines and not lines[-1]:
            lines.pop()
        return lines


def validate_name(name):
    if not VALID_NAME.match(name or ""):
        raise TmError(f"invalid name '{name}': letters, digits, `_` and `-` only "
                      "(`.` and `:` are tmux target separators)")


def state_key(host, name):
    return os.path.join(STATE_DIR, f"{host or 'local'}--{name}")


# ---------------------------------------------------------------------------
# busy or free
# ---------------------------------------------------------------------------

def short_name(comm):
    """`/opt/homebrew/bin/rsync` -> `rsync`, `-zsh` (login shell) -> `zsh`."""
    return os.path.basename(comm.strip()).lstrip("-")


def read_ps(output):
    """pid -> {ppid, pgid, tpgid, stat, name}, from `ps -o PS_FORMAT` output.

    `tpgid` is the foreground process group of the process's terminal: it is
    the group that receives what `send-keys` types.
    """
    table = {}
    for line in output.splitlines():
        fields = line.split(None, 5)
        if len(fields) < 5:
            continue
        try:
            pid, ppid, pgid, tpgid = (int(c) for c in fields[:4])
        except ValueError:
            continue
        table[pid] = {"ppid": ppid, "pgid": pgid, "tpgid": tpgid, "stat": fields[4],
                      "name": short_name(fields[5]) if len(fields) > 5 else ""}
    return table


def assess(table, pid, in_mode=False):
    """Busy state of the pane whose shell is `pid` (`#{pane_pid}`).

    Free only if that shell itself holds the terminal foreground, is still a
    shell (not replaced by an `exec`), has no live child (background job,
    `$(...)` substitution in progress) and the pane is not in a tmux mode: in
    copy mode, keys would go to the mode, not to the shell. An unreadable table
    counts as busy: when in doubt, do not type.
    """
    if table is None:
        return {"busy": True, "foreground": [],
                "reason": "process table unreadable (ps): busy state unknown"}
    shell = table.get(pid)
    if shell is None:
        return {"busy": True, "foreground": [],
                "reason": f"pane process {pid} not found"}
    group = shell["tpgid"]
    fg = sorted(p for p, x in table.items() if x["pgid"] == group)
    children = sorted(p for p, x in table.items()
                      if x["ppid"] == pid and "Z" not in x["stat"])   # a zombie reads nothing

    def describe(pids):
        names = ", ".join(f"{table[p]['name']} ({p})" for p in pids[:5])
        return (names + (" ..." if len(pids) > 5 else "")) or "no process"

    if group != pid:
        reason = (f"the terminal foreground is group {group}: {describe(fg)}"
                  f", not the pane's shell ({pid})")
    elif shell["name"] not in SHELLS:
        reason = f"the pane no longer runs a shell but `{shell['name']}`"
    elif children:
        reason = f"the pane's shell has child processes: {describe(children)}"
    elif in_mode:
        reason = "pane is in a tmux mode (copy, scrollback): keys would go to the mode"
    else:
        reason = None
    return {"busy": reason is not None, "reason": reason,
            "foreground": [{"pid": p, "name": table[p]["name"]} for p in fg[:8]]}


def wait_free(t, info, delay=0.0):
    """`ps` readings until FREE_READINGS consecutive free ones, or, if still
    busy after `delay` seconds, that busy reading. `info` counts as the first
    reading.

    A single reading does not prove the shell is waiting: a loop typed at the
    prompt hands the foreground back to it for a few milliseconds between two
    commands, and a fresh shell runs its profile before the first prompt.
    """
    start, streak, state = time.time(), 0, info
    while True:
        if state["busy"]:
            streak = 0
            if time.time() - start >= delay:
                return state
        else:
            streak += 1
            if streak >= FREE_READINGS:
                return state
        time.sleep(READING_PAUSE)
        state = assess(t.processes(), info["pid"], info["in_mode"])


# ---------------------------------------------------------------------------
# verbs
# ---------------------------------------------------------------------------

def cmd_new(t, name, cwd=None):
    validate_name(name)
    if t.id_of(name):
        raise TmError(f"session '{name}' already exists")

    # history-limit only applies to windows created afterwards. With no server
    # running, start one with a throwaway session, set the option, then create
    # the real one: same path locally and remotely, no config file needed.
    throwaway = None
    if not t.server_running():
        throwaway = f"tm-boot-{os.getpid()}"
        t.ok(["new-session", "-d", "-s", throwaway])
    t.ok(["set-option", "-g", "history-limit", str(HISTORY)])

    args = ["new-session", "-d", "-s", name, "-x", str(WIDTH), "-y", str(HEIGHT)]
    if cwd:
        args += ["-c", cwd]
    t.ok(args)
    if throwaway:
        # By id, as everywhere: `-t =name` over SSH once left the throwaway
        # session alive.
        sid_throwaway = t.id_of(throwaway)
        if sid_throwaway:
            t.ok(["kill-session", "-t", sid_throwaway])

    sid = t.require(name)
    log = f"{LOG_DIR}/{name}.log"
    t.ok(["pipe-pane", "-o", "-t", sid, f"mkdir -p {LOG_DIR}; cat >> {log}"])
    info = t.info(sid)
    # Return at the prompt, not during startup: otherwise the next `run` sees
    # the profile's children and refuses.
    info.update(wait_free(t, info, STARTUP_DELAY))
    info["log"] = log
    info["attach"] = f"tmux attach -t {name}"
    return info


def cmd_run(t, name, command, cwd=None, force=False):
    validate_name(name)
    if not (command or "").strip():
        raise TmError("empty command")
    sid = t.id_of(name)
    if not sid:
        cmd_new(t, name, cwd)
        sid = t.require(name)
    info = t.info(sid)
    if info["pane_dead"]:
        raise TmError(f"the pane of '{name}' is dead: `tm kill {name}` then recreate it")
    if not force:
        info.update(wait_free(t, info))
        if info["busy"]:
            raise TmError(f"'{name}' is busy: {info['reason']}. The command would be typed "
                          "into whatever holds the terminal. Use `tm wait`/`tm interrupt` "
                          "first, or --force if you know what you are doing")

    ident = uuid.uuid4().hex[:8]
    line = f'{command}; echo "{MARKER.format(ident=ident)}$?"'
    # -l: literal, otherwise a lone word that is a key name (Up, Space...)
    # would be interpreted. Enter is sent separately, it must be interpreted.
    t.ok(["send-keys", "-t", sid, "-l", line])
    t.ok(["send-keys", "-t", sid, "Enter"])
    return {"session": name, "id": ident, "sent": command,
            "wait": f"tm wait {name} {ident}"}


def cmd_wait(t, name, ident, timeout=300, lines=DEFAULT_LINES):
    sid = t.require(name)
    pattern = re.compile(r"^" + re.escape(MARKER.format(ident=ident)) + r"(\d+)\s*$")
    start = time.time()
    pause = 0.5
    while True:
        capture = t.capture(sid)
        for i in range(len(capture) - 1, -1, -1):
            m = pattern.match(capture[i])
            if m:
                output = capture[:i]
                while output and not output[0]:
                    output.pop(0)
                return {"session": name, "id": ident, "done": True,
                        "code": int(m.group(1)), "duration_s": round(time.time() - start, 1),
                        "output": output[-lines:],
                        "omitted": max(0, len(output) - lines)}
        if time.time() - start > timeout:
            return {"session": name, "id": ident, "done": False,
                    "timeout_s": timeout, "output": capture[-lines:],
                    "hint": f"tm capture {name} to follow, tm interrupt {name} to stop"}
        time.sleep(pause)
        pause = min(pause * 1.5, 3.0)


def cmd_send(t, name, keys, enter=True, literal=False):
    sid = t.require(name)
    args = ["send-keys", "-t", sid]
    if literal:
        args.append("-l")
    t.ok(args + [keys])
    if enter:
        t.ok(["send-keys", "-t", sid, "Enter"])
    return {"session": name, "sent": keys, "enter": enter, "literal": literal}


def cmd_interrupt(t, name):
    sid = t.require(name)
    t.ok(["send-keys", "-t", sid, "C-c"])
    info = t.info(sid)
    # Give the shell time to reap the process and take the terminal back;
    # whatever ignores C-c stays "busy" with its reason.
    info.update(wait_free(t, info, 2.0))
    return info


def cmd_capture(t, name, lines=DEFAULT_LINES, since=False):
    sid = t.require(name)
    capture = t.capture(sid)
    total = len(capture)
    key = state_key(t.host, name)
    start = 0
    if since:
        try:
            with open(key) as f:
                start = int(f.read().strip() or 0)
        except (OSError, ValueError):
            start = 0
        if start > total:            # history truncated or session recreated
            start = 0
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(key, "w") as f:
        f.write(str(total))
    window = capture[start:]
    return {"session": name, "total": total, "since": start,
            "lines": window[-lines:], "omitted": max(0, len(window) - lines)}


def cmd_list(t):
    rc, out, _ = t.run(["list-sessions", "-F",
                        "#{session_id}\t#{session_name}\t#{session_created}\t"
                        "#{session_attached}\t#{pane_current_command}\t#{pane_pid}\t"
                        "#{pane_in_mode}"])
    if rc != 0:
        return []
    table = t.processes()                 # a single `ps` for all sessions
    sessions = []
    for l in out.splitlines():
        if not l.strip():
            continue
        sid, name, created, att, cmd, pid, mode = l.split("\t")
        sessions.append({"session": name, "id": sid, "created": int(created),
                         "attached": att != "0", "current_command": cmd,
                         "pid": int(pid), **assess(table, int(pid), mode == "1")})
    return sessions


def cmd_kill(t, name):
    sid = t.require(name)
    t.ok(["kill-session", "-t", sid])
    try:
        os.remove(state_key(t.host, name))
    except OSError:
        pass
    return {"session": name, "killed": True,
            "log": f"{LOG_DIR}/{name}.log (kept)"}


# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(prog="tm", description=__doc__.split("\n")[0])
    ap.add_argument("--host", help="SSH host alias: drive tmux on that machine instead of locally")
    ap.add_argument("--version", action="store_true")
    sub = ap.add_subparsers(dest="verb")

    p = sub.add_parser("new", help="create a session on a shell")
    p.add_argument("name"); p.add_argument("--cwd")
    p = sub.add_parser("run", help="send a command (creates the session if missing)")
    p.add_argument("name"); p.add_argument("command"); p.add_argument("--cwd")
    p.add_argument("--force", action="store_true", help="even if the session is busy")
    p = sub.add_parser("wait", help="wait for a `run` to finish")
    p.add_argument("name"); p.add_argument("id")
    p.add_argument("--timeout", type=float, default=300)
    p.add_argument("--lines", type=int, default=DEFAULT_LINES)
    p = sub.add_parser("send", help="send keys")
    p.add_argument("name"); p.add_argument("keys")
    p.add_argument("--no-enter", action="store_true")
    p.add_argument("--literal", action="store_true", help="-l: do not interpret key names")
    p = sub.add_parser("interrupt", help="C-c, without Enter")
    p.add_argument("name")
    p = sub.add_parser("capture", help="read the pane")
    p.add_argument("name"); p.add_argument("--lines", type=int, default=DEFAULT_LINES)
    p.add_argument("--since", action="store_true", help="only what appeared since the last capture")
    sub.add_parser("list", help="sessions, as JSON")
    p = sub.add_parser("kill", help="kill a session (the log is kept)")
    p.add_argument("name")

    a = ap.parse_args()
    if a.version:
        print(f"tm {__version__}")
        return
    if not a.verb:
        ap.print_help(); sys.exit(2)

    t = Tmux(a.host)
    try:
        if a.verb == "new":
            r = cmd_new(t, a.name, a.cwd)
        elif a.verb == "run":
            r = cmd_run(t, a.name, a.command, a.cwd, a.force)
        elif a.verb == "wait":
            r = cmd_wait(t, a.name, a.id, a.timeout, a.lines)
        elif a.verb == "send":
            r = cmd_send(t, a.name, a.keys, not a.no_enter, a.literal)
        elif a.verb == "interrupt":
            r = cmd_interrupt(t, a.name)
        elif a.verb == "capture":
            r = cmd_capture(t, a.name, a.lines, a.since)
        elif a.verb == "list":
            r = cmd_list(t)
        elif a.verb == "kill":
            r = cmd_kill(t, a.name)
    except TmError as e:
        print(json.dumps({"error": str(e)}, ensure_ascii=False))
        sys.exit(1)
    print(json.dumps(r, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
