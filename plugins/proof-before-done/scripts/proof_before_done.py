#!/usr/bin/env python3
"""Stop hook: re-read the last answer before it leaves, and send it back once if it overclaims.

Why: in an audit of ten days of real sessions, about half of the answers the user had to push
back on could be read in the final answer itself: "done" with no proof, "not verified" when it
was verifiable, "want me to...?" instead of doing what was asked, a web address that isn't a link.
Rules written in the instructions stopped making a difference; a deterministic Stop hook that reads
`last_assistant_message` does. No model is involved: a trial with a small model as reviewer gave
33 false blocks out of 41.

Rules (judged on Claude's own words: text outside quotations, inline code, code blocks and `>` lines):
  unverified   "not verified / unconfirmed / I haven't checked" without saying why it can't be;
  asks-go      the answer ends by asking permission to do the work ("want me to", "shall I",
               "if you like, I can"), except for a purchase, a send, a deletion, an account, a push;
  done-bare    the answer announces a result ("it's done", "fixed", "all set", "is now ready")
               with no tool call in the turn, or without naming its proof;
  links        a web address without https:// or a markdown link, or products with prices and no link.

One block per turn: when Claude resumes because of a Stop hook, `stop_hook_active` is true and the
answer goes through. Any internal error lets the answer through (exit 0).

Settings (plugin userConfig, read from the environment):
  CLAUDE_PLUGIN_OPTION_LANGUAGE        en, fr or both: which phrasings to look for (default en)
  CLAUDE_PLUGIN_OPTION_DISABLED_RULES  comma-separated rule names to switch off (default none)
  CLAUDE_PLUGIN_OPTION_LOG_BLOCKS      true to append each block to blocks.jsonl in the plugin's
                                       data directory, for a weekly review (default false)
"""
import json
import os
import re
import sys
import time


def option(key, default=""):
    return (os.environ.get("CLAUDE_PLUGIN_OPTION_" + key) or default).strip()


# --- cleaning: only judge what Claude says itself ----------------------------------------------
_CODE_BLOCK = re.compile(r"```.*?```", re.S)
_CODE = re.compile(r"`[^`\n]*`")
_GUILLEMETS = re.compile(r"«[^»]{0,400}»")
_QUOTE = re.compile(r'"[^"\n]{0,300}"|“[^”\n]{0,300}”')
_QUOTED_LINE = re.compile(r"^\s*>.*$", re.M)
_MD_LINK = re.compile(r"\[[^\]]*\]\([^)]*\)")


def clean(text):
    t = _CODE_BLOCK.sub(" ", text)
    t = _QUOTED_LINE.sub(" ", t)
    t = _GUILLEMETS.sub(" ", t)
    t = _QUOTE.sub(" ", t)
    t = _CODE.sub(" ", t)
    return t


# --- phrasings, by language ----------------------------------------------------------------------
# Each entry: one regex alternative per language. "both" joins them.
P = {
    "unverified": {
        "en": r"\b(not (yet )?verified|unverified|not (yet )?confirmed|unconfirmed|i (haven't|have not|didn't|did not) "
              r"(checked|verified|looked|confirmed|tested)|without (checking|verifying)|(?<!easy )(?<!quick )to be (verified|confirmed)\b(?! before))",
        "fr": r"\b(non[ -]v[ée]rifi[ée]e?s?|pas (encore )?v[ée]rifi[ée]e?s?|non confirm[ée]e?s?|pas (pu )?confirm[ée]e?s?"
              r"|je n'ai pas (cherch[ée]|v[ée]rifi[ée]|lu|regard[ée])|sans avoir v[ée]rifi[ée]"
              r"|(?<!mod[èe]les )(?<!points )(?<!rapide )(?<!facile )à v[ée]rifier(?! avant| \(\d| ?:))",
    },
    "impossible": {
        "en": r"\b(impossible|unreachable|inaccessible|refused|blocked|no source|not found|not published|paywall"
              r"|requires? (your|a) (login|account|access)|only you can|is (offline|not reachable|down)"
              r"|i (can't|cannot|can no longer)|can(not|'t) be (read|seen|measured|settled)|still running|no (response|answer)"
              r"|(is|are) not available|no longer available|design (call|judgment)|my reasoning)\b",
        "fr": r"\b(impossible|hors d'atteinte|inaccessible|refus[ée]e?|bloqu[ée]e?|aucune source|introuvable"
              r"|ne (le )?publie pas|pas publi[ée]|exige (ton|sa|une) |demande (ton|un) (accès|compte|geste)"
              r"|seule? toi (peu[tx]|voi[st])|n'est pas (en ligne|joignable|allum[ée]))"
              r"|\b(je ne peux (pas|plus)|ne peut se (trancher|lire|voir)|tourne encore|sans r[ée]ponse"
              r"|plus de [^.]{0,40}disponible|n['’]est pas disponible|ne se (lit|voit|mesure) que|mon raisonnement"
              r"|jugement de conception)",
    },
    "ask": {
        "en": r"\b(want me to|do you want me to|shall i|should i|would you like me to|let me know if you('d)? (want|like)"
              r"|if you('d)? (like|want|prefer),? i (can|could|will|'ll)|say the word|just say go|ready when you are)\b"
              r"|\b(want|shall) (me|i) (to )?(go ahead|proceed|continue|start)\b",
        "fr": r"\b(veux|voulez|souhaites|souhaitez|aimerais|aimeriez)[- ](tu|vous) (que je|qu'on|que l'on)\b"
              r"|\bsi tu (le )?veux,? (je|j'|on)\b|\bsi tu préfères,? (je|j')"
              r"|\bdis[- ]moi si (tu veux|je|ça te)|\bdis[- ]moi (et|quand) je\b"
              r"|\b(je|j')\s?(lance|commence|m'y mets|continue|procède|m'en occupe|fais|applique|installe|corrige)\s*\?"
              r"|\bon (y va|lance|continue|fait [çc]a)\s*\?|\b(ton|le|un) go\b[^.\n]{0,60}\?",
    },
    "users_call": {  # a question is legitimate when the act belongs to the user
        "en": r"\b(buy|purchase|order|checkout|pay|payment|send|e-?mail|draft|publish|post|delete|remove|erase|wipe"
              r"|irreversible|your account|your accounts|password|credit card|revoke|spend|push|deploy|merge|release"
              r"|install|download|restart|reboot|print|uninstall|production|what would you like me to do|on your side"
              r"|your phone|in person)\b",
        "fr": r"\b(achat|acheter|commander|commande|payer|paiement|envoyer|envoi|courriel|brouillon|publier"
              r"|supprimer|suppression|effacer|irr[ée]versible|ton compte|tes comptes|mot de passe|carte de cr[ée]dit"
              r"|r[ée]voquer|d[ée]penser|github|pousser|push|installer|t[ée]l[ée]charger"
              r"|red[ée]marr|imprimer|d[ée]sinstall\w*|filtre|mettre? en place|que veux-tu que je fasse|coupure|ta main"
              r"|ton t[ée]l[ée]phone|de ton c[ôo]t[ée]|sur place)\b",
    },
    "done": {
        "en": r"(?<!be )(?<!been )\b((it's|it is|that's|that is|everything is|all) )?(done|fixed|all set|works now)\b"
              r"|\b(is|are) (now )?(ready|installed|fixed|resolved|deployed|working|operational|live)\b(?! (on|for|with|to)\b)"
              r"|\b(has|have) been (fixed|resolved|installed|deployed)\b|\bsuccessfully (installed|deployed|fixed|migrated|updated)\b",
        "fr": r"\bc'est (fait|r[ée]gl[ée]|corrig[ée]|r[ée]par[ée]|en place)\b"
              r"|\btout est (fait|pr[êe]t|en place|r[ée]gl[ée]|corrig[ée]|normal)\b"
              r"|\b(est|sont) (maintenant |d[ée]sormais )?(pr[êe]te?s?|install[ée]e?s?|corrig[ée]e?s?|r[ée]gl[ée]e?s?"
              r"|r[ée]par[ée]e?s?|op[ée]rationnel(le)?s?)\b"
              r"|\b(est|sont) (maintenant|d[ée]sormais) (actif|active|actifs)\b"
              r"|\bbrouillon (est )?pr[êe]t|\b(avance|tourne|se passe) normalement"
              r"|\b(impression|pi[èe]ce|installation|copie|migration|mise à jour) (est )?r[ée]ussie?\b",
    },
    "condition": {  # "tell me when it's done" is not a claim
        "en": r"\b(when|once|if|after|until|as soon as|so that|let me know|tell me|before|can be|could be|will be|should be|to be)\b[^.!?\n]{0,90}$",
        "fr": r"\b(quand|d[èe]s qu(e|['’])|si|lorsque|une fois|[ée]cris-moi|dis-moi|vous me dites|tu me dis|avant que"
              r"|jusqu'à ce que|pour que)\b[^.!?\n]{0,90}$",
    },
    "proof": {
        "en": r"\b(proof|measured|re-?read|checked|verified|confirmed|tested|the output|output shows|log shows|returns? (200|ok)"
              r"|exit (code|status) 0|checksum|sha-?256|counted|screenshot|tests? pass(ed|es)?|bench passes"
              r"|\d+ (of|out of|/) ?\d+ (tests? )?(pass|passed|ok))\b|✅",
        "fr": r"\b(preuve|mesur[ée]|relu|contr[ôo]l[ée]|v[ée]rifi[ée] (par|sur|dans|à|au)|v[ée]rifi[ée]e?s?\b(?! ?\?)"
              r"|la sortie|r[ée]pond (200|ok)|code (de sortie )?0|empreinte|compt[ée]|recompt"
              r"|sur la (photo|cam[ée]ra|capture)|capture d'[ée]cran|lu (dans|sur)|passe(nt)? (le|au) banc"
              r"|\d+ sur \d+)",
    },
    "shopping": {
        "en": r"\b(amazon|best ?buy|costco|walmart|newegg|ebay|target|home depot|in stock|price|on sale|discount|for sale|used|refurbished)\b",
        "fr": r"\b(amazon|best ?buy|costco|walmart|newegg|ebay|kijiji|marketplace|en stock|prix|rabais|soldes|vendu|à vendre|usag[ée]e?s?)\b",
    },
    "not_shopping": {  # amounts that are not products: invoices, statements, transfers
        "en": r"\b(invoices?|statements?|bank transfer|balance due|subtotal|tax(es)?|electricity rate|actual cost|credit of)\b",
        "fr": r"\b(factures?|relev[ée]s? (de |bancaire|visa)|virement|reste d[uû]|tarifs? d['’][ée]lectricit|co[uû]t r[ée]el|cr[ée]dit de)",
    },
}

MESSAGES = {
    "unverified": "Your answer leaves a point 'not verified' without saying why it can't be. Verify it now "
                  "(official page, API, command), or say in one line what puts it out of reach.",
    "asks-go": "Your answer ends by asking permission ('%s'). If it is part of the user's request and "
               "reversible, do it now. Keep the question only for a purchase, a send, a deletion, a push or "
               "an action on the user's accounts.",
    "done-no-tool": "You announce a result without a single tool call in this turn. Measure it now, or "
                    "withdraw the claim.",
    "done-no-proof": "You announce a result without naming its proof. Add one line with the measurement "
                     "that proves it (output read, file re-read, test run); if you don't have it, get it now "
                     "or withdraw the claim.",
    "bare-domain": "Web address that isn't clickable (%s). Write it as a full markdown link [text](https://...).",
    "prices-no-link": "You quote products with prices and no link. Each product offered gets its link "
                      "[store](https://...).",
}

_PRICE = re.compile(r"(\d[\d  ,.]*\s?\$|\$\s?\d|\d[\d,.]*\s?(€|£|USD|CAD|EUR)\b|[€£]\s?\d)")
_HTTP = re.compile(r"https?://")
_BARE_DOMAIN = re.compile(
    r"(?<![/@\w.:-])((?:[a-z0-9-]+\.)+(?:com|ca|net|org|io|ai|dev|app|fr|co|us|uk|de|tv)"
    r"(?:/[^\s)»\]*,;]*)?)(?![\w-])", re.I)
_NOT_DOMAINS = re.compile(r"^(e\.g|i\.e|etc|ex|p\.ex|vs|n\.b|m\.d)$", re.I)


def patterns(lang):
    langs = ("en", "fr") if lang == "both" else ((lang,) if lang in ("en", "fr") else ("en",))
    return {k: re.compile("|".join("(?:%s)" % v[x] for x in langs), re.I) for k, v in P.items()}


def rules(text, tools, lang=None, disabled=()):
    """List of (rule, reason) the answer triggers. `tools` = names of the tools called in the turn,
    in order, or None when the transcript can't be read."""
    R = patterns(lang or option("LANGUAGE", "en").lower())
    tidy = clean(text)
    no_links = _MD_LINK.sub(" ", tidy)
    tidy_f = re.sub(r"https?://\S+", " ", tidy).replace("*", "")
    end = tidy.strip()[-600:]
    out = []

    if R["unverified"].search(tidy) and not R["impossible"].search(tidy):
        out.append(("unverified", MESSAGES["unverified"]))

    m = R["ask"].search(end)
    if m and not R["users_call"].search(end):
        out.append(("asks-go", MESSAGES["asks-go"] % m.group(0).strip()))

    claims = [m for m in R["done"].finditer(tidy_f)
              if not R["condition"].search(tidy_f[max(0, m.start() - 120):m.start()])
              and not re.match(r"\s*\?", tidy_f[m.end():m.end() + 4])]
    at_end = [m for m in claims if m.start() >= len(tidy_f) - 500]
    if claims and (at_end or (tools is not None and len(tools) == 0)):
        if tools is not None and len(tools) == 0:
            out.append(("done-bare", MESSAGES["done-no-tool"]))
        elif not R["proof"].search(tidy_f):
            out.append(("done-bare", MESSAGES["done-no-proof"]))

    no_url = re.sub(r"https?://\S+", " ", no_links)
    domains = [d for d in _BARE_DOMAIN.findall(no_url)
               if not _NOT_DOMAINS.match(d) and ("/" in d.rstrip("/") or d.count(".") >= 2)]
    if domains:
        out.append(("links", MESSAGES["bare-domain"] % domains[0]))
    if (len(_PRICE.findall(tidy)) >= 2 and R["shopping"].search(tidy)
            and not _HTTP.search(text) and not R["not_shopping"].search(tidy)):
        out.append(("links", MESSAGES["prices-no-link"]))
    return [(r, x) for r, x in out if r not in disabled]


# --- reading the turn from the transcript --------------------------------------------------------
_MACHINE = re.compile(r"^\s*<(task-notification|agent-message|bash-|local-command|command-name|system-reminder)")


def _real_user_message(o):
    if o.get("type") != "user" or o.get("isMeta"):
        return False
    c = (o.get("message") or {}).get("content")
    if isinstance(c, str):
        return not _MACHINE.match(c)
    if isinstance(c, list):
        if any(isinstance(b, dict) and b.get("type") == "tool_result" for b in c):
            return False
        txt = " ".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text")
        return bool(txt.strip()) and not _MACHINE.match(txt)
    return False


def tools_in_turn(path):
    """Names of the tools called since the user's last real message. None when unreadable."""
    if not path or not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()[-3000:]
    except OSError:
        return None
    names = []
    for line in reversed(lines):
        try:
            o = json.loads(line)
        except ValueError:
            continue
        if _real_user_message(o):
            break
        if o.get("type") == "assistant":
            for b in (o.get("message") or {}).get("content") or []:
                if isinstance(b, dict) and b.get("type") == "tool_use":
                    names.append(b.get("name", ""))
    return list(reversed(names))


def main():
    try:
        e = json.load(sys.stdin)
    except ValueError:
        return 0
    if e.get("stop_hook_active"):
        return 0
    text = e.get("last_assistant_message") or ""
    if not text.strip():
        return 0
    disabled = {x.strip() for x in option("DISABLED_RULES").split(",") if x.strip()}
    found = rules(text, tools_in_turn(e.get("transcript_path")), disabled=disabled)
    if not found:
        return 0
    data = os.environ.get("CLAUDE_PLUGIN_DATA")
    if data and option("LOG_BLOCKS", "false").lower() in ("true", "1", "yes"):
        try:
            os.makedirs(data, exist_ok=True)
            with open(os.path.join(data, "blocks.jsonl"), "a", encoding="utf-8") as j:
                j.write(json.dumps({"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "session": e.get("session_id"),
                                    "rules": [r for r, _ in found], "end": text.strip()[-200:]},
                                   ensure_ascii=False) + "\n")
        except OSError:
            pass
    reasons = " ".join("[%s] %s" % (r, x) for r, x in found)
    sys.stderr.write("[proof-before-done] Before sending your answer: " + reasons +
                     " Fix it, then finish; this check blocks only once per turn.\n")
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        sys.exit(0)
