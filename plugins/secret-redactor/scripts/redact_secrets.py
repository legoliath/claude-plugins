#!/usr/bin/env python3
"""PostToolUse hook (Bash, Read): redact secrets from a tool's output BEFORE the model reads it.

Why: a written rule such as "never print a secret" is not enough. Leaks come from the most
convenient command, the one that prints the whole object: a password-manager item dump, a grep over
an app's private storage, a `cat` of a note that says "Password: ...". This hook rewrites the
output instead of trusting the model to look away.

Mechanism: `hookSpecificOutput.updatedToolOutput` replaces the output sent to the model, provided
it has THE SAME SHAPE as the tool's output; otherwise Claude Code rejects it and keeps the original.
So the same object is returned and only its strings change. Nothing is returned when nothing was
redacted: hooks run in parallel on the original output, and an identical rewrite could overwrite
another hook's redaction.

Never blocks. Any internal error lets the output through unchanged (exit 0).

Settings (plugin userConfig, read from the environment):
  CLAUDE_PLUGIN_OPTION_PLACEHOLDER   text that replaces a secret (default: [REDACTED])
"""
import json
import os
import re
import sys

M = os.environ.get("CLAUDE_PLUGIN_OPTION_PLACEHOLDER", "").strip() or "[REDACTED]"
# Key words that announce a secret value (English, plus a few French ones: harmless elsewhere).
KEYS = (r"password|passwd|passphrase|psk|secret|api[_-]?key|apikey|x-api-key|token|private[_-]?key|"
        r"encryption[_-]?key|bw_session|totp|mot de passe|mdp|cl[ée] (?:wifi|wpa|api|du r[ée]seau|de chiffrement)")
# Values that are not secrets: templates, variables, code, values already redacted.
NOT_SECRET = re.compile(r"^[\"']?(?:\*+|x{3,}|\.{3}|…|" + re.escape(M) + r"|«masqué»|<[^>]*>|null|none|true|false|"
                        r"required|optional|redacted|masked?|changeme)[\"']?$|[$%(){}\[\]<>`=]", re.I)
# Measured on 78 real files (notes, configuration, docs): the only false redactions were prose
# ("password = a 6-digit code", "= the CalDAV token"), a quotation, and an account e-mail address.
# A secret is a block without spaces, not a sentence and not an e-mail address.
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
KEY_VALUE = re.compile(r"((?:^|(?<=[\s,;{(\[|]))[*_`\"']{0,2}(?:[\w.-]*[_.-])?(?:%s)[*_`\"']{0,2}\s*(?:[:=]|=>)\s*)"
                       r"([\"']?)([^\s\"',;}][^\n\"',;}]{3,})" % KEYS, re.I | re.M)
# JSON fields of password-manager items: {"name": "API key", "value": "..."}
NAMED_FIELD = re.compile(r'("name"\s*:\s*"[^"]*(?:api|key|token|secret|pass|psk)[^"]*"\s*,\s*"value"\s*:\s*")'
                         r'((?:[^"\\]|\\.){4,})(")', re.I)
_PK = "PRIVATE KEY-----"
MR = M.replace("\\", "\\\\")  # the placeholder as a re.sub replacement
FORMATS = [
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"), MR),            # JWT
    (re.compile(r"(?i)(\bbearer\s+)[A-Za-z0-9._~+/=-]{12,}"), r"\g<1>" + MR),
    (re.compile(r"-----BEGIN ([A-Z ]*)" + _PK + r"[\s\S]*?-----END \1" + _PK),
     "-----BEGIN " + _PK + " " + MR + " -----END " + _PK),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), MR),                                                     # AWS access key id
    (re.compile(r"\b(?:sk-ant-[A-Za-z0-9_-]{16,}|sk-[A-Za-z0-9]{32,}|gh[pousr]_[A-Za-z0-9]{30,}"
                r"|xox[abprs]-[A-Za-z0-9-]{10,}|glpat-[A-Za-z0-9_-]{16,})"), MR),
    (re.compile(r"(\b[a-z][a-z0-9+.-]*://[^\s:/@]+:)([^\s@/]{3,})(@)"), r"\g<1>" + MR + r"\g<3>"),  # scheme://user:pw@host
    (re.compile(r"(?i)([?&](?:token|access_token|api_key|apikey|password|sig|signature|auth)=)[^&\s\"'#]{6,}"), r"\g<1>" + MR),
    # Invitation and password-reset links, printed for instance by an error message.
    (re.compile(r"(?i)(https?://\S*?/(?:invite|invitation|uinv|reset|reset-password|password|passwordreset|join|magic"
                r"|verify|activate|confirm|onboard)/)([A-Za-z0-9_-]{12,})"), r"\g<1>" + MR),
    (re.compile(r"(?i)([?&](?:code|key|invite|invite_code|reset_token|otp|k)=)[A-Za-z0-9_-]{16,}"), r"\g<1>" + MR),
    # Passwords passed as positional arguments in code read back from a file or a transcript.
    (re.compile(r"(['\"][^'\"\n]{0,60}/[Pp]ass(?:word|wd)?['\"]\s*,\s*['\"])([^'\"\n]{4,})(['\"])"), r"\g<1>" + MR + r"\g<3>"),
    (re.compile(r"(\b\w*Client\(\s*['\"][^'\"\n]+['\"]\s*,\s*['\"][^'\"\n]+['\"]\s*,\s*['\"])([^'\"\n]{4,})(['\"])"),
     r"\g<1>" + MR + r"\g<3>"),
]


def redact(t):
    """(redacted text, number of values replaced)."""
    n = 0

    def kv(m):
        nonlocal n
        value = m.group(3).rstrip()
        if (NOT_SECRET.search(value) or NOT_SECRET.search(m.group(2) + value)
                or value.count(" ") >= 2 or value.startswith(("«", M)) or EMAIL.fullmatch(value)):
            return m.group(0)      # prose, quotation or account identifier: not a secret
        n += 1
        return m.group(1) + m.group(2) + M + m.group(3)[len(value):]
    t = KEY_VALUE.sub(kv, t)
    t, k = NAMED_FIELD.subn(r"\g<1>" + MR + r"\g<3>", t); n += k
    for pattern, repl in FORMATS:
        t, k = pattern.subn(repl, t)
        n += k
    return t, n


def walk(o):
    if isinstance(o, str):
        return redact(o)
    if isinstance(o, list):
        total, out = 0, []
        for x in o:
            y, k = walk(x); out.append(y); total += k
        return out, total
    if isinstance(o, dict):
        total, out = 0, {}
        for key, v in o.items():
            y, k = walk(v); out[key] = y; total += k
        return out, total
    return o, 0


def main():
    try:
        e = json.load(sys.stdin)
    except ValueError:
        return
    response = e.get("tool_response")
    if response is None:
        return
    new, n = walk(response)
    if not n:
        return
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PostToolUse",
        "updatedToolOutput": new,
        "additionalContext": "Output filtered by secret-redactor: %d secret value(s) replaced by %s. "
                             "To use one, inject it into the command without printing it." % (n, M)}},
        ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
