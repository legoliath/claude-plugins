#!/usr/bin/env python3
"""PreToolUse hook (Bash, Read): refuse the commands that would print a secret, and say the safe form.

Why: the leaks this guard was built from all came from the most convenient command, the one that
prints the whole object: a password-manager item listing (API key included), a grep over Home
Assistant's private `.storage` (backup encryption key included), a `cat` of a file of credentials.
Refusing with the safe form costs one short turn; a leaked secret costs far more. The companion
plugin secret-redactor (PostToolUse) is the second net: what passes here is redacted there.

Refused (Bash):
  - Bitwarden CLI: `bw export`; `bw list items` / `bw get item` unless piped to a jq filter that
    keeps no secret field; `bw get password|totp|notes|...` unless captured in $(...) or piped on;
  - macOS keychain: `security find-*-password ... -w` unless captured or piped on;
  - `echo` / `printf` of a variable named like a secret (TOKEN, KEY, SECRET, PASS, PSK), unless piped on;
  - `env`, `printenv` or `set` alone (they print every variable, tokens included);
  - cat/head/tail/less/grep... of a known secrets file (.env, .netrc, private SSH keys,
    .credentials.json, secrets.yaml, *.token, .zshenv) or of Home Assistant's .storage/.
Refused (Read): a known secrets file or a Home Assistant .storage/ file.

Heredoc bodies are data when they go to cat, tee or python (writing a script that MENTIONS a
command is not running it) and commands when they go to a shell or ssh.

Never breaks the work: any internal error lets the call through (exit 0).

Settings (plugin userConfig, read from the environment):
  CLAUDE_PLUGIN_OPTION_ACTION         deny (default) or ask: refuse outright, or ask the user
  CLAUDE_PLUGIN_OPTION_EXTRA_FILES    comma-separated regular expressions for more secret file paths
"""
import json
import os
import re
import sys

READERS = r"\b(?:cat|head|tail|less|more|tr|sed|awk|strings|od|xxd|base64|perl|python3?|node|bat)\b"
RAW_GREP = r"\b[ez]?grep\b(?![^|;&]*\s-[a-zA-Z]*[clq]\b)"     # grep -c, -l, -q print no value
SECRET_FILES = (r"(?:\.credentials\.json|/\.zshenv\b|secrets\.yaml|(?:^|[\s/'\"=])\.env\b(?!\.(?:example|sample|template|dist)\b)"
                r"|\.netrc\b|\bid_(?:ed25519|rsa|ecdsa)(?!\.pub)\b|\.token\b)")


def secret_files():
    extra = [x.strip() for x in os.environ.get("CLAUDE_PLUGIN_OPTION_EXTRA_FILES", "").split(",") if x.strip()]
    good = []
    for x in extra:
        try:
            re.compile(x)
            good.append("(?:%s)" % x)
        except re.error:
            pass
    return "(?:" + "|".join([SECRET_FILES] + good) + ")"


HEREDOC = re.compile(r"<<-?[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1[^\n]*\n.*?\n[ \t]*\2[ \t]*(?=\n|$)", re.S)


def without_data(c):
    def strip(m):
        line = c[c.rfind("\n", 0, m.start()) + 1:m.start()]
        # a shell in COMMAND position ("bash -s", "ssh host", "/bin/sh"), not a file extension ("> check.sh")
        if re.search(r"(?:^|[\s|;&(/])(?:bash|sh|zsh|ssh)(?=\s|$)", line):
            return m.group(0)
        return "<<" + m.group(2)
    return HEREDOC.sub(strip, c)


def piped_on(after):
    """Does the value go down a pipe to another command (not to a pager or a printer)?"""
    return re.match(r"[^;&\n]*?\|(?!\|)\s*(?!(?:cat|head|tail|less|more|tee|od|xxd)\b)\S", after) is not None


def captured(before):
    return before.count("$(") > before.count(")") or before.count("`") % 2 == 1


def segments(c):
    """The command cut into pipelines (split on ; && || and newlines)."""
    return [s for s in re.split(r";|&&|\|\||\n", c) if s.strip()]


def check_bash(c):
    """(why, safe form) or None."""
    files = secret_files()
    if re.search(r"\bbw\s+export\b", c):
        return ("`bw export` writes the whole vault in clear text",
                "read only the value you need: K=$(bw get password \"<exact name>\")")
    for m in re.finditer(r"\bbw\s+(?:list\s+items|get\s+item)\b", c):
        jq = re.search(r"\|\s*jq\b([^|;&]*)", c[m.end():])
        if (not jq or re.search(r"password|login|notes|fields|totp|uris|secret", jq.group(1))
                or re.fullmatch(r"\s*(?:-\w+\s+)*['\"]?\.['\"]?\s*", jq.group(1))):
            return ("`bw list items` or `bw get item` prints the whole object, password included",
                    "find a name: bw list items --search <word> | jq -r '.[].name' ; "
                    "read a value: K=$(bw get password \"<exact name>\") then inject it")
    for m in re.finditer(r"\bbw\s+get\s+(?:password|totp|notes|username|uri)\b", c):
        if not (captured(c[:m.start()]) or piped_on(c[m.end():])):
            return ("`bw get password` prints the value",
                    "K=$(bw get password \"<exact name>\") then inject it, or pipe it: ... | ssh host 'read -r K; ...'")
    for s in segments(c):
        if ".storage/" in s:
            jq = re.search(r"\bjq\b([^|]*)", s)
            raw_jq = jq and (re.search(r"password|token|key|secret|psk", jq.group(1), re.I)
                             or re.fullmatch(r"\s*(?:-\w+\s+)*['\"]?\.['\"]?\s*\S*['\"]?\s*", jq.group(1)))
            if (re.search(READERS + r"[^|]*\.storage/", s) or re.search(RAW_GREP + r"[^|]*\.storage/", s)
                    or re.search(r"\.storage/[^|]*\|\s*(?:" + READERS[2:-2] + r"|[ez]?grep)\b", s) or raw_jq):
                return ("raw read of a Home Assistant .storage file: they hold passwords, tokens and the "
                        "backup encryption key",
                        "extract one field: jq -r '.data.config.schedule' /config/.storage/backup, "
                        "or drop the keys before printing: jq 'del(..|.password?, .token?, .key?)'")
        if re.search(r"\b(?:cat|head|tail|less|more|strings|bat)\b[^|]*?" + files, s) \
                or re.search(RAW_GREP + r"[^|]*?" + files, s):
            return ("raw read of a secrets file",
                    "check presence without the value: grep -c NAME file, or sed 's/=.*/=<hidden>/' file")
    for m in re.finditer(r"\bsecurity\s+find-(?:generic|internet)-password\b[^|;&]*\s-w\b", c):
        if not (captured(c[:m.start()]) or piped_on(c[m.end():])):
            return ("`security ... -w` prints the password",
                    "K=$(security find-generic-password -s <service> -w) then inject it")
    for m in re.finditer(r"\b(?:echo|printf)\b[^|;&]*\$\{?\w*(?:TOKEN|KEY|SECRET|PASS|PSK)\w*\}?", c, re.I):
        if not piped_on(c[m.end():]):
            return "printing a variable that holds a secret", "inject it into the target command without printing it"
    if re.search(r"(?:^|[;&]\s*)(?:env|printenv|set)\s*(?:$|[;&])", c):
        return ("`env` or `printenv` prints every variable, tokens included",
                "filter: env | grep -v -i -E 'token|key|secret|pass'")
    return None


def check(tool, ti):
    if tool == "Bash":
        return check_bash(without_data(ti.get("command", "")))
    if tool == "Read":
        path = ti.get("file_path", "")
        if re.search(r"/\.storage/", path) or re.search(secret_files(), path):
            return ("reading a secrets file with Read",
                    "read the structure without the values: jq 'del(..|.password?, .token?, .key?)' file, or grep -c")
    return None


def main():
    try:
        e = json.load(sys.stdin)
    except ValueError:
        return
    r = check(e.get("tool_name", ""), e.get("tool_input") or {})
    if not r:
        return
    action = os.environ.get("CLAUDE_PLUGIN_OPTION_ACTION", "").strip().lower()
    action = action if action in ("deny", "ask") else "deny"
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse", "permissionDecision": action,
        "permissionDecisionReason": "secret-guard: %s. Safe form: %s." % r}}))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
