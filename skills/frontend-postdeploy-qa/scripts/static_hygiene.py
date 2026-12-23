#!/usr/bin/env python3
"""Static hygiene gates for a strict-CSP, zero-network static page. Python 3.8+, standard library only.

Usage:
  static_hygiene.py scan FILE [FILE...]
      Fails on: innerHTML, outerHTML, insertAdjacentHTML, document.write, inline
      script (a script tag without src), style tags, style attributes, setAttribute
      of style, .style. .style[ and .style = mutations, @import, and script, link
      or img elements that point at another origin.
  static_hygiene.py csp BASE_HTML NEW_HTML
      Fails unless each file has exactly one Content-Security-Policy meta tag and
      the two tags are byte-identical.
  static_hygiene.py text FILE [FILE...]
      Fails if any file has a non-ASCII byte or a CR byte.

Exit codes: 0 pass, 1 gate failed, 2 usage error or unreadable path.
"""
import re
import sys
from pathlib import Path

HAZARDS = [
    ("innerHTML", re.compile(r"innerHTML")),
    ("outerHTML", re.compile(r"outerHTML")),
    ("insertAdjacentHTML", re.compile(r"insertAdjacentHTML")),
    ("document.write", re.compile(r"document\.write")),
    ("style attribute", re.compile(r"\sstyle\s*=")),
    ("style tag", re.compile(r"<style\b", re.I)),
    ("setAttribute style", re.compile(r"setAttribute\(\s*[\x22\x27]style", re.I)),
    ("style mutation", re.compile(r"\.style\s*(?:\.|\[|=(?!=))")),
    ("@import", re.compile(r"@import")),
    ("external element", re.compile(r"<(?:script|link|img)\b[^>]*\b(?:src|href)\s*=\s*[\x22\x27]?(?:https?:)?//", re.I)),
    ("inline script", re.compile(r"<script\b(?![^>]*\bsrc\s*=)", re.I)),
]
CSP = re.compile(r"<meta\s+http-equiv\s*=\s*[\x22\x27]Content-Security-Policy[\x22\x27][^>]*>", re.I)


def read(name):
    p = Path(name)
    if not p.is_file():
        print("not a file: %s" % name)
        return None
    return p.read_bytes()


def scan(args):
    if not args:
        return usage()
    found = []
    for name in args:
        raw = read(name)
        if raw is None:
            return 2
        body = raw.decode("utf-8", errors="replace")
        for label, pat in HAZARDS:
            for m in pat.finditer(body):
                line = body.count("\n", 0, m.start()) + 1
                found.append("%s:%d: %s" % (name, line, label))
    for item in found:
        print(item)
    print("PASS" if not found else "FAIL (%d)" % len(found))
    return 1 if found else 0


def csp(args):
    if len(args) != 2:
        return usage()
    tags = []
    for name in args:
        raw = read(name)
        if raw is None:
            return 2
        tags.append(CSP.findall(raw.decode("utf-8", errors="replace")))
    ok = len(tags[0]) == 1 and tags[0] == tags[1]
    print("CSP meta unchanged: %s" % ok)
    return 0 if ok else 1


def text(args):
    if not args:
        return usage()
    bad = []
    for name in args:
        raw = read(name)
        if raw is None:
            return 2
        if not raw.isascii():
            bad.append("%s: non-ASCII byte" % name)
        if b"\r" in raw:
            bad.append("%s: CR byte" % name)
    for line in bad:
        print(line)
    print("PASS" if not bad else "FAIL")
    return 1 if bad else 0


def usage():
    print(__doc__)
    return 2


def main(argv):
    if argv[:1] in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    cmds = {"scan": scan, "csp": csp, "text": text}
    if not argv or argv[0] not in cmds:
        return usage()
    return cmds[argv[0]](argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
