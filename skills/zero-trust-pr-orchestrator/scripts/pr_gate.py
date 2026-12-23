#!/usr/bin/env python3
"""Pass or fail gates for a gated pull request. Python 3.8+, standard library only.

Usage:
  pr_gate.py fileset WORKDIR BASE_SNAPSHOT [PLANNED_PATHS...]
      Fails unless the paths that differ between the two folders (added, removed
      or changed) are exactly PLANNED_PATHS. Extra files, scratch scripts and
      cache directories fail it. A .git directory is ignored.
  pr_gate.py text FILE [FILE...]
      Fails if any file has a non-ASCII byte or a CR byte.
  pr_gate.py sha FILE EXPECTED_SHA
      Fails unless the git blob SHA of FILE equals EXPECTED_SHA.

Exit codes: 0 pass, 1 gate failed, 2 usage error or unreadable path.
"""
import hashlib
import json
import re
import sys
from pathlib import Path


def tree(root):
    out = {}
    for p in root.rglob("*"):
        if p.is_file() and ".git" not in p.relative_to(root).parts:
            out[p.relative_to(root).as_posix()] = p
    return out


def norm(path):
    path = path.replace("\\", "/")
    return path[2:] if path.startswith("./") else path


def fileset(args):
    if len(args) < 2:
        return usage()
    work, base = Path(args[0]), Path(args[1])
    if not work.is_dir() or not base.is_dir():
        print("both WORKDIR and BASE_SNAPSHOT must be directories")
        return 2
    planned = {norm(a) for a in args[2:]}
    a, b = tree(work), tree(base)
    changed = {x for x in a.keys() & b.keys() if a[x].read_bytes() != b[x].read_bytes()}
    differ = (a.keys() ^ b.keys()) | changed
    unexpected = sorted(differ - planned)
    unchanged_planned = sorted(planned - differ)
    print(json.dumps({"unexpected": unexpected, "planned_but_unchanged": unchanged_planned}))
    return 1 if unexpected or unchanged_planned else 0


def text(args):
    if not args:
        return usage()
    bad = []
    for name in args:
        p = Path(name)
        if not p.is_file():
            print("not a file: %s" % name)
            return 2
        raw = p.read_bytes()
        if not raw.isascii():
            bad.append("%s: non-ASCII byte" % name)
        if b"\r" in raw:
            bad.append("%s: CR byte" % name)
    for line in bad:
        print(line)
    print("PASS" if not bad else "FAIL")
    return 1 if bad else 0


def sha(args):
    if len(args) != 2 or not re.fullmatch(r"[0-9a-fA-F]{40}", args[1]):
        return usage()
    p = Path(args[0])
    if not p.is_file():
        print("not a file: %s" % args[0])
        return 2
    raw = p.read_bytes()
    got = hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest()
    print("%s %d bytes %s" % (got, len(raw), "match" if got == args[1].lower() else "MISMATCH"))
    return 0 if got == args[1].lower() else 1


def usage():
    print(__doc__)
    return 2


def main(argv):
    if argv[:1] in (["-h"], ["--help"]):
        print(__doc__)
        return 0
    cmds = {"fileset": fileset, "text": text, "sha": sha}
    if not argv or argv[0] not in cmds:
        return usage()
    return cmds[argv[0]](argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
