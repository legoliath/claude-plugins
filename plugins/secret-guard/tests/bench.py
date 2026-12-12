#!/usr/bin/env python3
"""Bench for secret_guard.py: PreToolUse JSON on stdin, expected decision. All cases are invented.

    python3 tests/bench.py      # exit 0 when every case passes
"""
import json
import os
import subprocess
import sys

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "secret_guard.py")
B, R = "Bash", "Read"
# (name, tool, tool_input, expected: "deny" or "pass")
CASES = [
    ("bw export", B, {"command": "bw export --format json"}, "deny"),
    ("bw list items, whole objects", B, {"command": "bw list items --search router"}, "deny"),
    ("bw list items | jq password", B, {"command": "bw list items | jq '.[].login.password'"}, "deny"),
    ("bw get item", B, {"command": "bw get item 3f2a"}, "deny"),
    ("bw get password printed", B, {"command": "bw get password \"Router API\""}, "deny"),
    ("bw get password | cat", B, {"command": "bw get password x | cat"}, "deny"),
    ("keychain -w printed", B, {"command": "security find-generic-password -s tasks-api -w"}, "deny"),
    ("echo of a token variable", B, {"command": "echo \"$GITHUB_TOKEN\""}, "deny"),
    ("env alone", B, {"command": "env"}, "deny"),
    ("printenv after cd", B, {"command": "cd /srv && printenv"}, "deny"),
    ("cat .env", B, {"command": "cat .env"}, "deny"),
    ("cat of a private SSH key", B, {"command": "cat ~/.ssh/id_ed25519"}, "deny"),
    ("grep in .netrc", B, {"command": "grep machine ~/.netrc"}, "deny"),
    ("cat of HA .storage over ssh", B, {"command": "ssh ha 'cat /config/.storage/core.config_entries'"}, "deny"),
    ("jq . on HA .storage", B, {"command": "ssh ha 'jq . /config/.storage/auth'"}, "deny"),
    ("heredoc sent to bash", B, {"command": "bash -s <<'EOF'\nbw list items --search router\nEOF"}, "deny"),
    ("Read of .credentials.json", R, {"file_path": "/home/user/.claude/.credentials.json"}, "deny"),
    ("Read of HA .storage", R, {"file_path": "/config/.storage/core.config_entries"}, "deny"),
    # --- must pass ---
    ("bw: names only", B, {"command": "bw list items --search router | jq -r '.[].name'"}, "pass"),
    ("bw: value captured", B, {"command": "K=$(bw get password \"Router API\") && curl -sk -H \"X-API-KEY: $K\" https://router.example.test/api"}, "pass"),
    ("bw: value piped to ssh", B, {"command": "bw get password \"Wi-Fi\" | ssh host 'read -r K; configure --psk \"$K\"'"}, "pass"),
    ("keychain captured", B, {"command": "K=$(security find-generic-password -s tasks-api -w); curl -H \"Authorization: Bearer $K\" https://api.example.test"}, "pass"),
    ("printf of a key into curl", B, {"command": "printf '%s' \"$API_KEY\" | curl -s --data-binary @- https://api.example.test"}, "pass"),
    ("env filtered", B, {"command": "env | grep PATH"}, "pass"),
    ("grep -c in a secrets file", B, {"command": "grep -c API_TOKEN ~/.zshenv"}, "pass"),
    ("cat .env.example", B, {"command": "cat .env.example"}, "pass"),
    ("cat of a public key", B, {"command": "cat ~/.ssh/id_ed25519.pub"}, "pass"),
    ("ls of HA .storage", B, {"command": "ssh ha 'ls -la /config/.storage/'"}, "pass"),
    ("jq one field of HA .storage", B, {"command": "ssh ha 'jq -r .data.config.schedule /config/.storage/backup'"}, "pass"),
    ("heredoc writing a file that mentions bw", B, {"command": "cat > notes.sh <<'EOF'\nprintf 'run bw list items --search x'\nEOF\nls"}, "pass"),
    ("heredoc python that mentions .storage", B, {"command": "python3 - <<'PY'\nprint('never cat /config/.storage/auth')\nPY"}, "pass"),
    ("ordinary command", B, {"command": "git status && ls -la"}, "pass"),
    ("Read of an ordinary file", R, {"file_path": "/project/README.md"}, "pass"),
]


def decide(tool, ti, env=None):
    r = subprocess.run([sys.executable, "-S", HOOK], input=json.dumps({"tool_name": tool, "tool_input": ti}),
                       capture_output=True, text=True, env=env)
    if r.returncode != 0:
        return "error"
    if not r.stdout.strip():
        return "pass"
    return json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"]


def main():
    failures = 0
    for name, tool, ti, expected in CASES:
        got = decide(tool, ti)
        ok = got == expected
        failures += not ok
        print("PASS" if ok else "FAIL", name, "" if ok else "-> expected %s, got %s" % (expected, got))
    env = dict(os.environ, CLAUDE_PLUGIN_OPTION_ACTION="ask")
    ok = decide(B, {"command": "env"}, env) == "ask"
    failures += not ok
    print("PASS" if ok else "FAIL", "action setting: ask")
    env = dict(os.environ, CLAUDE_PLUGIN_OPTION_EXTRA_FILES=r"vault\.json,(")  # second pattern is invalid: ignored
    ok = decide(B, {"command": "cat config/vault.json"}, env) == "deny" and decide(B, {"command": "cat config/app.json"}, env) == "pass"
    failures += not ok
    print("PASS" if ok else "FAIL", "extra_files setting (invalid pattern ignored)")
    total = len(CASES) + 2
    print("\n%d of %d passed" % (total - failures, total))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
