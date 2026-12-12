#!/usr/bin/env python3
"""Bench for background_waits.py: PreToolUse JSON on stdin, expected correction, timing.

    python3 tests/bench.py      # exit 0 when every case passes
"""
import json
import os
import subprocess
import sys
import time

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "background_waits.py")
# (command, already in background, expected: 1 = moved to the background, 0 = left alone)
CASES = [
    ("until curl -s http://localhost:8080/health; do sleep 5; done", False, 1),
    ("while ! test -f build/done.flag; do sleep 2; done", False, 1),
    ("while true; do\n  check_status\n  sleep 30\ndone", False, 1),
    ("make && sleep 60 && make test", False, 1),
    ("sleep 2m", False, 1),
    ("until curl -s http://localhost:8080/health; do sleep 5; done", True, 0),
    ("while read line; do echo \"$line\"; done < list.txt", False, 0),
    ("while IFS= read -r line; do sleep 1; echo $line; done < list.txt", False, 0),
    ("for f in *.txt; do wc -l $f; done", False, 0),
    ("while [ $i -lt 3 ]; do i=$((i+1)); done", False, 0),
    ("sleep 3 && echo ok", False, 0),
    ("git commit -m 'replace sleep 30 with a monitor'", False, 0),
    ("ls -la", False, 0),
    ("cat > poll.sh <<'EOF'\nuntil test -f ready; do sleep 5; done\nEOF\nchmod +x poll.sh", False, 0),
    ("bash -s <<'EOF'\nsleep 45\nEOF", False, 1),
]


def run(cmd, bg, env=None):
    ti = {"command": cmd}
    if bg:
        ti["run_in_background"] = True
    r = subprocess.run([sys.executable, "-S", HOOK], input=json.dumps({"tool_name": "Bash", "tool_input": ti}),
                       capture_output=True, text=True, env=env)
    out = json.loads(r.stdout)["hookSpecificOutput"] if r.stdout.strip() else {}
    ui = out.get("updatedInput") or {}
    moved = bool(ui.get("run_in_background") and ui.get("command") == cmd
                 and "do not poll" in out.get("additionalContext", ""))
    return r.returncode, int(moved)


def main():
    failures = 0
    for cmd, bg, expected in CASES:
        code, got = run(cmd, bg)
        ok = got == expected and code == 0
        failures += not ok
        print("PASS" if ok else "FAIL", expected, got, repr(cmd[:60]), "(bg)" if bg else "")
    # the threshold setting
    env = dict(os.environ, CLAUDE_PLUGIN_OPTION_MIN_SLEEP_SECONDS="60")
    for cmd, expected in (("sleep 30", 0), ("sleep 90", 1)):
        code, got = run(cmd, False, env)
        ok = got == expected and code == 0
        failures += not ok
        print("PASS" if ok else "FAIL", "threshold 60 s:", cmd, "->", got)
    t = time.perf_counter()
    for _ in range(20):
        run(CASES[0][0], False)
    ms = (time.perf_counter() - t) / 20 * 1000
    print("\n%d case(s), %d failure(s); mean %.0f ms per call (interpreter start included)"
          % (len(CASES) + 2, failures, ms))
    return 1 if failures or ms >= 100 else 0


if __name__ == "__main__":
    sys.exit(main())
