#!/usr/bin/env python3
"""Bench for redact_secrets.py: PostToolUse JSON on stdin, check what comes back.

    python3 tests/bench.py      # exit 0 when every case passes

All secret values are generated at run time (random, fake): no real or realistic secret is stored here.
"""
import json
import os
import random
import statistics
import string
import subprocess
import sys
import time

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "redact_secrets.py")
rnd = random.Random(7)


def fake(n=32, alphabet=string.ascii_letters + string.digits):
    return "".join(rnd.choice(alphabet) for _ in range(n))


def bash(out):
    return {"stdout": out, "stderr": "", "interrupted": False, "isImage": False}


def read(text):
    lines = text.count("\n") + 1
    return {"type": "text", "file": {"filePath": "/project/notes.txt", "content": text,
                                     "numLines": lines, "startLine": 1, "totalLines": lines}}


S = {k: fake() for k in "abcdefghijklm"}
PK_BODY = "\n".join(fake(64) for _ in range(4))
PK = "PRIVATE " + "KEY-----"
# (name, tool, tool_response, secret that must disappear or None when nothing may change)
CASES = [
    ("env-style line", "Bash", bash("HOME=/home/user\nWIFI_PSK=" + S["a"] + "\n"), S["a"]),
    ("yaml key in a file", "Read", read("1\tdb_password: " + S["b"] + "\n2\tport: 5432"), S["b"]),
    ("password-manager JSON field", "Bash", bash('[{"name": "Router API key", "value": "' + S["c"] + '"}]'), S["c"]),
    ("JWT", "Bash", bash("eyJ" + fake(20) + "." + fake(40) + "." + S["d"]), S["d"]),
    ("bearer header", "Bash", bash("> Authorization: Bearer " + S["e"]), S["e"]),
    ("private key block", "Read", read("-----BEGIN RSA " + PK + "\n" + PK_BODY + "\n-----END RSA " + PK), PK_BODY[:30]),
    ("provider-style key", "Bash", bash("key is sk-" + "ant-" + S["f"]), S["f"]),
    ("git host token", "Bash", bash("using gh" + "p_" + fake(36)), None),  # checked below with its own value
    ("credentials in a URL", "Bash", bash("postgres://app:" + S["g"] + "@db.example.test:5432/app"), S["g"]),
    ("token in a query string", "Bash", bash("GET https://api.example.test/v1/items?limit=5&token=" + S["h"]), S["h"]),
    ("invitation link", "Bash", bash("Open https://login.example.test/invite/" + S["i"] + " to join"), S["i"]),
    ("password as positional argument", "Read", read('c = ApiClient("https://hub.example.test", "admin", "' + S["j"] + '")'), S["j"]),
    ("French key word", "Read", read("Routeur\nmot de passe : " + S["k"]), S["k"]),
    # --- must pass unchanged ---
    ("code that reads a password", "Read", read('1\tpassword = os.environ["PW"]\n2\ttoken: $TOKEN\n3\tmax_tokens: 1000'), None),
    ("prose after the key word", "Read", read("password: the six-digit code printed under the box"), None),
    ("placeholder values", "Read", read("api_key: <your key here>\ntoken: ********\nsecret: changeme"), None),
    ("account e-mail is not a secret", "Read", read("password_reset_email: someone@example.test"), None),
    ("ordinary listing", "Bash", bash("total 8\n-rw-r--r-- 1 user user 120 notes.txt\n"), None),
]


def run(tool, response, env=None):
    t = time.perf_counter()
    r = subprocess.run([sys.executable, "-S", HOOK], input=json.dumps(
        {"hook_event_name": "PostToolUse", "tool_name": tool, "tool_input": {}, "tool_response": response}),
        capture_output=True, text=True, env=env)
    return r, (time.perf_counter() - t) * 1000


def shape(a, b):
    if isinstance(a, dict):
        return isinstance(b, dict) and a.keys() == b.keys() and all(shape(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return isinstance(b, list) and len(a) == len(b) and all(shape(x, y) for x, y in zip(a, b))
    return type(a) is type(b)


def main():
    failures, times = 0, []
    gh = "gh" + "p_" + fake(36)
    CASES[7] = ("git host token", "Bash", bash("using " + gh), gh)
    for name, tool, response, secret in CASES:
        r, ms = run(tool, response)
        times.append(ms)
        out = json.loads(r.stdout)["hookSpecificOutput"] if r.stdout.strip() else None
        if secret is None:
            ok = out is None and r.returncode == 0
            detail = "unchanged" if ok else "changed: " + r.stdout[:200]
        else:
            new = out and out.get("updatedToolOutput")
            ok = bool(new) and shape(response, new) and secret not in json.dumps(new) and "[REDACTED]" in json.dumps(new)
            detail = "redacted, same shape" if ok else "secret still visible or shape changed"
        failures += not ok
        print("PASS" if ok else "FAIL", name, "-", detail)
    # the placeholder setting
    env = dict(os.environ, CLAUDE_PLUGIN_OPTION_PLACEHOLDER="<hidden>")
    r, _ = run("Bash", bash("API_KEY=" + S["m"]), env)
    ok = S["m"] not in r.stdout and "API_KEY=<hidden>" in r.stdout
    failures += not ok
    print("PASS" if ok else "FAIL", "placeholder setting")
    # malformed input never breaks the tool
    r = subprocess.run([sys.executable, "-S", HOOK], input="not json", capture_output=True, text=True)
    ok = r.returncode == 0 and not r.stdout
    failures += not ok
    print("PASS" if ok else "FAIL", "malformed input: exit 0, no output")
    print("\n%d case(s), %d failure(s); median %.0f ms per call (interpreter start included)"
          % (len(CASES) + 2, failures, statistics.median(times)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
