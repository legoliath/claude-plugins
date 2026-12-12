#!/usr/bin/env python3
"""Test bench for tm.py's "busy" detection.

Background: `tm.py list` once reported `"current_command": "zsh", "busy": false`
for a running `zsh watch-loop.sh`. tmux names the foreground after the leader of
its process group, and the leader of `zsh script.sh` is a `zsh`: a `run` on that
session would have typed into the script's stdin. Each case creates its own
session `tm-bench-<pid>-<n>`, puts it in a known state, reads `busy`, then kills
it; no other session is touched, and the bench sessions' logs are deleted at the
end.

    python3 tests/busy-bench.py                    # locally; exit 0 if all pass
    python3 tests/busy-bench.py --host my-server   # on another machine, over SSH (opt-in)
    python3 tests/busy-bench.py --case script      # only cases whose title contains "script"
"""
import argparse, functools, glob, os, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts"))
import tm  # noqa: E402

# Some hosts have no zsh. bash has the same flaw (the group leader of
# `bash script.sh` is a bash), which is what tm.py must detect.
ZSH = "zsh" if shutil.which("zsh") else "bash"

PREFIX = "tm-bench-%d" % os.getpid()
# A real script file, like the original incident; it deletes itself on start.
SCRIPT = ("f=$(mktemp) && printf '%s\\n' 'rm -f \"$0\"; while :; do sleep 1; done' > \"$f\""
          " && {shell} \"$f\"")


def probe(t, sid, expected, delay=5.0):
    """Re-read the pane until the expected state (the command takes a moment to
    start); a "busy" pane must still be busy half a second later."""
    end = time.time() + delay
    info = t.info(sid)
    while info["busy"] != expected and time.time() < end:
        time.sleep(0.1)
        info = t.info(sid)
    if expected and info["busy"]:
        time.sleep(0.5)
        info = t.info(sid)
    return info


def summary(info):
    return "current_command=%s | %s" % (info["current_command"], info.get("reason")
                                        or ("busy" if info["busy"] else "free"))


def launch(command):
    return lambda t, name, sid: tm.cmd_run(t, name, command)


def copy_mode(t, name, sid):
    t.ok(["copy-mode", "-t", sid])


# (title, setup or None, expected busy)
STATES = [
    ("fresh shell", None, False),
    ("direct command: sleep", launch("sleep 60"), True),
    ("zsh script (the original incident)", launch(SCRIPT.format(shell=ZSH)), True),
    ("bash script", launch(SCRIPT.format(shell="bash")), True),
    ("zsh -c 'loop'", launch(ZSH + " -c 'while :; do sleep 1; done'"), True),
    ("background job: sleep 60 &", launch("sleep 60 & true"), True),
    ("substitution at prompt: $(sleep 60)", launch("echo $(sleep 60)"), True),
    ("exec: shell replaced", launch("exec sleep 60"), True),
    ("nested interactive shell", launch(ZSH + (" -f" if ZSH == "zsh" else " --norc")), True),
    ("copy mode (scrollback)", copy_mode, True),
]


def case_state(t, name, setup, expected):
    info = tm.cmd_new(t, name)
    if setup:
        setup(t, name, info["id"])
        info = probe(t, info["id"], expected)
    return info["busy"] == expected, "got %-5s %s" % (info["busy"], summary(info))


def running_script(t, name):
    tm.cmd_new(t, name)
    sid = t.require(name)
    tm.cmd_run(t, name, SCRIPT.format(shell=ZSH))
    return sid, probe(t, sid, True)


def case_list(t, name):
    running_script(t, name)
    row = next((s for s in tm.cmd_list(t) if s["session"] == name), None)
    if not row:
        return False, "session missing from list"
    return row["busy"], "list: busy=%s %s" % (row["busy"], summary(row))


def case_refuse(t, name):
    running_script(t, name)
    try:
        tm.cmd_run(t, name, "echo must-not-be-sent")
    except tm.TmError as e:
        return True, "refused: " + str(e)[:110]
    return False, "run typed into the script's stdin"


def case_interrupt(t, name):
    _, before = running_script(t, name)
    after = tm.cmd_interrupt(t, name)
    return (before["busy"] and not after["busy"],
            "before C-c busy=%s, after busy=%s" % (before["busy"], after["busy"]))


def case_chain(t, name):
    tm.cmd_new(t, name)
    first = tm.cmd_wait(t, name, tm.cmd_run(t, name, "sleep 1")["id"], timeout=15)
    try:
        second = tm.cmd_run(t, name, "true")       # as soon as the prompt is back
    except tm.TmError as e:
        return False, "wrongly refused: " + str(e)[:110]
    end = tm.cmd_wait(t, name, second["id"], timeout=15)
    ok = first.get("code") == 0 and end.get("code") == 0
    return ok, "codes %s then %s, second run accepted" % (first.get("code"), end.get("code"))


SEQUENCES = [
    ("list sees the script (the measured symptom)", case_list),
    ("run refuses a busy session", case_refuse),
    ("interrupt frees the shell", case_interrupt),
    ("run, wait, run chained without refusal", case_chain),
]


def cleanup(t, names, host):
    for name in names:
        try:
            tm.cmd_kill(t, name)
        except tm.TmError:
            pass                    # already dead: a finished `exec sleep`, for example
    pattern = PREFIX + "-*.log"
    if host:
        subprocess.run(["ssh", "-o", "BatchMode=yes", host, "find ~/.tmux-logs -maxdepth 1 "
                        "-name '%s' -delete" % pattern], capture_output=True, timeout=30)
    else:
        for f in glob.glob(os.path.expanduser("~/.tmux-logs/" + pattern)):
            os.remove(f)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--host", help="SSH host alias to test remotely (default: local only)")
    ap.add_argument("--case", help="only cases whose title contains this text")
    a = ap.parse_args()
    t = tm.Tmux(a.host)
    cases = [(title, functools.partial(case_state, setup=s, expected=e))
             for title, s, e in STATES] + SEQUENCES
    cases = [c for c in cases if (a.case or "") in c[0]]
    names, failures = [], 0
    print("-- busy detection (%s) --" % (a.host or "local"))
    try:
        for i, (title, action) in enumerate(cases, 1):
            name = "%s-%d" % (PREFIX, i)
            names.append(name)
            start = time.time()
            try:
                ok, detail = action(t, name)
            except tm.TmError as e:
                ok, detail = False, "error: %s" % e
            failures += not ok
            print("%s %-44s %4.1f s  %s" % ("ok  " if ok else "FAIL", title,
                                             time.time() - start, detail), flush=True)
    finally:
        cleanup(t, names, a.host)
    print("\n%d cases, %d failure(s)" % (len(names), failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
