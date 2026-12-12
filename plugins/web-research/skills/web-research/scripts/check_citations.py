#!/usr/bin/env python3
"""Check the citations of a research answer against its source log.

Usage: check_citations.py answer.md sources.jsonl
One line per problem; exit 1 if there are any, 2 if a file is unreadable, 0 otherwise.
Standard library only.
"""
import json
import re
import sys

URL = re.compile(r"https?://[^\s)\]>\"'`]+")
# a number followed by a unit, or preceded/followed by a currency symbol
FIGURE = re.compile(
    r"(?:[$€£]\s?\d[\d\s.,]*\d?|\d[\d\s.,]*\s?(?:\$|€|£|%|\$\s?(?:CA|US)|CAD|USD|EUR|GBP"
    r"|[kKMGT]?(?:B|GB|MB|TB|W|Wh|kWh|V|A|mAh|Hz|km|m|cm|mm|kg|g|lb|in|ft|h|min|s|ms)\b))"
)
VENDOR_FLAGGED = re.compile(
    r"vendor|retailer|seller|according to (the|its)\s*(manufacturer|vendor|seller|publisher|maker|brand)"
    r"|ranks (itself|themselves)|its own (benchmark|test)|self-promot", re.I)


def norm(u):
    u = u.rstrip(".,;:!?")
    return u[:-1] if u.endswith("/") else u


def read_log(path):
    log, problems = {}, []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                e = json.loads(line)
                log[norm(e["url"])] = e
            except (ValueError, KeyError):
                problems.append(f"{path}:{n}: invalid log line")
    return log, problems


def main(answer, sources):
    try:
        text = open(answer, encoding="utf-8").read()
        log, problems = read_log(sources)
    except OSError as e:
        print(f"unreadable: {e}")
        return 2

    paragraphs, start = [], 1
    for block in re.split(r"\n\s*\n", text):
        paragraphs.append((start, block))
        start += block.count("\n") + 2

    for line_no, para in paragraphs:
        urls = [norm(u) for u in URL.findall(para)]
        for u in urls:
            e = log.get(u)
            if e is None:
                problems.append(f"{answer}:{line_no}: cited address missing from the log: {u}")
            elif e.get("status") != "read":
                problems.append(f"{answer}:{line_no}: cited address never read (status {e.get('status')!r}): {u}")
            elif e.get("type") == "vendor" and not (e.get("flagged") and VENDOR_FLAGGED.search(para)):
                problems.append(f"{answer}:{line_no}: vendor source not flagged in the paragraph: {u}")
        if not urls and not para.lstrip().startswith(("#", "```")):
            for m in FIGURE.finditer(para):
                problems.append(f"{answer}:{line_no}: figure with no link in its paragraph: \"{m.group(0).strip()}\"")
                break

    for p in problems:
        print(p)
    if not problems:
        print("no problems")
    return 1 if problems else 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__.strip())
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2]))
