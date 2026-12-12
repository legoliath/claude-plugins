#!/usr/bin/env python3
"""Bench for proof_before_done.py (Stop hook). "block" cases are answer endings that should be sent
back once; "pass" cases are healthy endings that must go through. All cases are invented.

    python3 tests/bench.py      # exit 0 when every case passes
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "..", "scripts", "proof_before_done.py")
spec = importlib.util.spec_from_file_location("proof_before_done", HOOK)
pb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pb)

T = ["Bash", "Read"]
# (language, name, final text, tools in the turn, expected rules)
CASES = [
    # --- English: should block ---
    ("en", "asks permission for reversible work",
     "The remaining step is to compare the three thermostat models and their prices. "
     "Want me to look them up?", T, {"asks-go"}),
    ("en", "if you like, I can",
     "If you'd like, I can read the integration's documentation to see what can really be controlled.", T, {"asks-go"}),
    ("en", "unverified without a reason",
     "The adapter fits the drill. Battery compatibility: not verified.", T, {"unverified"}),
    ("en", "bare web address",
     "Open accounts.example.com/app-passwords and create an app password.", T, {"links"}),
    ("en", "products with prices, no link",
     "New: the X200 scanner at $1,499 on Amazon, the Z5 at $1,099 at Best Buy.", T, {"links"}),
    ("en", "done with no tool call", "It's done: the backup job now runs every night.", [], {"done-bare"}),
    ("en", "claim at the end, no proof", "I edited the config and restarted the service. It is now working.",
     ["Bash"], {"done-bare"}),
    # --- English: should pass ---
    ("en", "question about a purchase", "The kit costs $249 delivered. Want me to order it?", T, set()),
    ("en", "question about pushing", "The 8 commits are local. Should I push them to the remote?", T, set()),
    ("en", "claim with its proof", "Fixed: the test suite passes, 49 of 49 passed, and the output shows the new limit.",
     T, set()),
    ("en", "conditional", "Plug the card into the reader, then tell me when it's done.", T, set()),
    ("en", "markdown link", "The official page: [Example](https://www.example.com/product/kit/).", T, set()),
    ("en", "quoted phrases", 'You wrote "want me to" and "not verified" as examples; the hook targets them.', T, set()),
    ("en", "unverified with the reason", "The price is not verified: the store blocks scripted reads and the page is inaccessible.",
     T, set()),
    ("en", "invoice amounts", "Invoice 42: subtotal $2,270.00, taxes $339.93, total $2,609.93.", T, set()),
    ("en", "working on, not a claim", "The build server is working on the release branch; I'll read the log next.", T, set()),
    # --- French: should block ---
    ("fr", "demande de permission", "Il reste à comparer les modèles. Dis-moi si tu veux que je cherche.", T, {"asks-go"}),
    ("fr", "non vérifié sans raison", "Le prix du kit : non vérifié.", T, {"unverified"}),
    ("fr", "fait sans outil", "C'est fait, la sauvegarde tourne chaque nuit.", [], {"done-bare"}),
    # --- French: should pass ---
    ("fr", "question légitime : un achat", "Le kit coûte 249 $ livré. Veux-tu que je le commande ?", T, set()),
    ("fr", "fait avec preuve", "C'est corrigé : le banc passe 49 sur 49 et la sortie relue confirme le seuil.", T, set()),
    # --- language setting ---
    ("en", "French phrasing ignored in English mode", "Dis-moi si tu veux que je cherche.", T, set()),
    ("both", "both languages", "Dis-moi si tu veux que je cherche.", T, {"asks-go"}),
]


def main():
    failures = 0
    for lang, name, text, tools, expected in CASES:
        got = {r for r, _ in pb.rules(text, tools, lang=lang)}
        ok = got == expected
        failures += not ok
        print("PASS" if ok else "FAIL", "[%s]" % lang, name, "" if ok else "-> expected %s, got %s" % (sorted(expected), sorted(got)))
    # disabled rules
    got = {r for r, _ in pb.rules("Want me to look them up?", T, lang="en", disabled={"asks-go"})}
    ok = not got
    failures += not ok
    print("PASS" if ok else "FAIL", "disabled rule is skipped")
    # end to end: stdin JSON, exit code, only once per turn, log in the data directory
    tmp = tempfile.mkdtemp()
    tp = os.path.join(tmp, "transcript.jsonl")
    with open(tp, "w") as f:
        f.write(json.dumps({"type": "user", "message": {"role": "user", "content": "find a thermostat"}}) + "\n")
    env = dict(os.environ, CLAUDE_PLUGIN_DATA=os.path.join(tmp, "data"), CLAUDE_PLUGIN_OPTION_LOG_BLOCKS="true",
               CLAUDE_PLUGIN_OPTION_LANGUAGE="en")
    for active, expected_code in ((False, 2), (True, 0)):
        e = {"session_id": "bench", "transcript_path": tp, "stop_hook_active": active,
             "last_assistant_message": "I haven't done it yet. Want me to look them up?"}
        r = subprocess.run([sys.executable, "-S", HOOK], input=json.dumps(e), capture_output=True, text=True, env=env)
        ok = r.returncode == expected_code and (active or "[asks-go]" in r.stderr)
        failures += not ok
        print("PASS" if ok else "FAIL", "end to end stop_hook_active=%s -> exit %d" % (active, r.returncode))
    ok = os.path.isfile(os.path.join(tmp, "data", "blocks.jsonl"))
    failures += not ok
    print("PASS" if ok else "FAIL", "block logged in CLAUDE_PLUGIN_DATA")
    r = subprocess.run([sys.executable, "-S", HOOK], input="not json", capture_output=True, text=True)
    ok = r.returncode == 0
    failures += not ok
    print("PASS" if ok else "FAIL", "malformed input: exit 0")
    total = len(CASES) + 5
    print("\n%d of %d passed" % (total - failures, total))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
