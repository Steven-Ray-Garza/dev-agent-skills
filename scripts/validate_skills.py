#!/usr/bin/env python3
"""Validate a skills repo against the agent skills spec and the house rules.

Usage: validate_skills.py [ROOT] [--skills-dir DIR] [--core FILE] [--json]
ROOT holds skills/ and core-protocol.md unless overridden. Python 3.10+, standard library only.

Exit codes (the lowest failing code wins when several categories fail):
  0   all checks passed (also for --help)
  2   usage error, missing path, or Python older than 3.10
  20  spec or frontmatter violation
  21  byte hygiene (BOM, CR, non-ASCII including em and en dashes)
  22  budget or structure (200 line house limit, nested or missing references, stray files)
  23  table of contents missing, late, or not matching the headings
  24  micro-kernel differs from core-protocol.md
  25  references/evals.json missing or invalid (needs positive, negative, failure_mode)
  26  host-specific leak (host environment variables, home directory paths)
"""
import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

if sys.version_info < (3, 10):
    print("python 3.10 or newer is required")
    sys.exit(2)

CODES = {"spec": 20, "bytes": 21, "budget": 22, "toc": 23, "kernel": 24, "evals": 25, "leak": 26}
ALLOWED_KEYS = {"name", "description", "license", "compatibility", "metadata"}
TEXT_EXT = {".md", ".json", ".py", ".txt", ".yml", ".yaml", ".toml"}
LINE_LIMIT = 200
SPEC_LINE_LIMIT = 500
LEAKS = [
    re.compile(r"\$\{?(?:CLAUDE|CODEX|GEMINI|CURSOR|COPILOT)_[A-Z0-9_]*\}?"),
    re.compile(r"~/\.(?:claude|codex|gemini|cursor)"),
    re.compile(r"/Users/[A-Za-z0-9._-]"),
    re.compile(r"/home/[a-z][A-Za-z0-9._-]*/"),
    re.compile(r"[A-Za-z]:\\Users\\"),
]
STOP = set("a an and are as at be by for from in into is it of on or that the this to use when with not".split())


class Findings:
    def __init__(self):
        self.items = {name: [] for name in CODES}

    def add(self, cat, where, msg):
        self.items[cat].append("%s: %s" % (where, msg))

    def exit_code(self):
        failing = [CODES[c] for c, v in self.items.items() if v]
        return min(failing) if failing else 0


def parse_frontmatter(text, f, where):
    if not text.startswith("---\n"):
        f.add("spec", where, "file must start with --- at byte 0")
        return None, text
    end = text.find("\n---\n", 3)
    if end < 0:
        f.add("spec", where, "frontmatter is not closed with ---")
        return None, text
    raw = text[4:end]
    body = text[end + 5:]
    if "<" in raw or ">" in raw:
        f.add("spec", where, "frontmatter contains < or >")
    data, key = {}, None
    for line in raw.split("\n"):
        if not line.strip():
            continue
        top = re.match(r"^([A-Za-z0-9_-]+):\s?(.*)$", line)
        child = re.match(r"^  ([A-Za-z0-9_.-]+):\s?(.*)$", line)
        if top and not line.startswith(" "):
            key = top.group(1)
            data[key] = top.group(2).strip()
            if key not in ALLOWED_KEYS:
                f.add("spec", where, "frontmatter key not allowed: %s" % key)
            val = data[key]
            if val and val[0] not in "\"'" and (": " in val or val.endswith(":")):
                f.add("spec", where, "unquoted colon in %s" % key)
        elif child and key == "metadata":
            val = child.group(2).strip()
            if not val:
                f.add("spec", where, "metadata must be flat string values")
            data.setdefault("metadata_keys", []).append(child.group(1))
        else:
            f.add("spec", where, "unsupported frontmatter line: %s" % line.strip()[:40])
    return data, body


def check_spec(skill, data, f, where):
    name = data.get("name", "")
    if not (1 <= len(name) <= 64) or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name):
        f.add("spec", where, "name must be 1-64 chars of a-z, 0-9 and single hyphens")
    if name != skill.name:
        f.add("spec", where, "name does not match directory %s" % skill.name)
    desc = data.get("description", "")
    if desc[:1] in "\"'":
        desc = desc.strip("\"'")
    if not desc:
        f.add("spec", where, "description is empty")
    if len(desc) > 1024:
        f.add("spec", where, "description is %d chars, limit 1024" % len(desc))
    comp = data.get("compatibility")
    if comp is not None and not (1 <= len(comp) <= 500):
        f.add("spec", where, "compatibility must be 1-500 chars")
    return desc


def text_files(root):
    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix in TEXT_EXT:
            yield p


def check_bytes(p, f, rel):
    raw = p.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        f.add("bytes", rel, "BOM present")
    if b"\r" in raw:
        f.add("bytes", rel, "CR character present, use LF only")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        f.add("bytes", rel, "not valid UTF-8")
        return None
    bad = [c for c in text if ord(c) > 127]
    if bad:
        f.add("bytes", rel, "non-ASCII %s (%d total)" % (unicodedata.name(bad[0], "U+%04X" % ord(bad[0])), len(bad)))
    return text


def toc_of(text):
    lines = text.split("\n")
    idx = next((i for i, l in enumerate(lines) if l.strip() == "## Table of Contents"), None)
    entries = []
    if idx is not None:
        for l in lines[idx + 1:]:
            if l.startswith("- "):
                entries.append(l[2:].strip())
            elif l.strip() == "" and not entries:
                continue
            else:
                break
    return idx, entries


def check_toc(text, f, rel, strict_match):
    idx, entries = toc_of(text)
    if idx is None:
        f.add("toc", rel, "missing ## Table of Contents")
        return
    if idx + 1 > 30:
        f.add("toc", rel, "table of contents starts after line 30")
    if strict_match:
        heads = [l[3:].strip() for l in text.split("\n") if l.startswith("## ") and l.strip() != "## Table of Contents"]
        if entries != heads:
            f.add("toc", rel, "entries do not match ## headings in order")


def kernel_lines(text):
    return [l for l in text.split("\n") if re.match(r"K[1-8] ", l)]


def check_evals(skill, f, rel):
    p = skill / "references" / "evals.json"
    if not p.is_file():
        f.add("evals", rel, "references/evals.json is missing")
        return
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as exc:
        f.add("evals", rel, "evals.json is not valid JSON: %s" % exc)
        return
    cases = doc.get("cases") if isinstance(doc, dict) else None
    if not isinstance(cases, list) or len(cases) < 3:
        f.add("evals", rel, "evals.json needs a cases list with at least 3 cases")
        return
    if doc.get("skill") != skill.name:
        f.add("evals", rel, "evals.json skill field does not match directory")
    seen, types = set(), set()
    for c in cases:
        cid = c.get("id") if isinstance(c, dict) else None
        if not isinstance(cid, str) or not cid or cid in seen:
            f.add("evals", rel, "case id missing or duplicated")
            continue
        seen.add(cid)
        t = c.get("type")
        types.add(t)
        if t not in ("positive", "negative", "failure_mode"):
            f.add("evals", rel, "%s: bad type" % cid)
            continue
        if not isinstance(c.get("prompt"), str) or not c["prompt"].strip():
            f.add("evals", rel, "%s: prompt missing" % cid)
        if not isinstance(c.get("must_trigger"), bool) or c["must_trigger"] != (t != "negative"):
            f.add("evals", rel, "%s: must_trigger is wrong for type %s" % (cid, t))
        if t == "negative" and not c.get("reason"):
            f.add("evals", rel, "%s: negative case needs a reason" % cid)
        if t != "negative":
            mi = c.get("must_include")
            if not isinstance(mi, list) or not mi or not all(isinstance(x, str) and x for x in mi):
                f.add("evals", rel, "%s: must_include needs strings" % cid)
    for need in ("positive", "negative", "failure_mode"):
        if need not in types:
            f.add("evals", rel, "no %s case" % need)


def check_structure(skill, text, f, rel):
    lines = text.count("\n") + (0 if text.endswith("\n") else 1)
    if lines >= LINE_LIMIT:
        f.add("budget", rel, "SKILL.md has %d lines, house limit is under %d" % (lines, LINE_LIMIT))
    if lines > SPEC_LINE_LIMIT:
        f.add("budget", rel, "SKILL.md exceeds the spec recommendation of %d lines" % SPEC_LINE_LIMIT)
    refs = skill / "references"
    if refs.is_dir():
        for p in refs.rglob("*"):
            if p.is_dir():
                f.add("budget", str(p.relative_to(skill.parent)), "nested directory under references/")
    for p in skill.rglob("*"):
        if "__pycache__" in p.parts or p.suffix == ".pyc" or p.name == ".DS_Store":
            f.add("budget", str(p.relative_to(skill.parent)), "stray file or cache directory")
    if re.search(r"(?:references|scripts|assets)\\", text):
        f.add("budget", rel, "backslash in a file reference, use forward slashes")
    for d, name in set(re.findall(r"\b(references|scripts|assets)/([A-Za-z0-9_-]+\.[A-Za-z0-9]+)", text)):
        if not (skill / d / name).is_file():
            f.add("budget", rel, "referenced file does not exist: %s/%s" % (d, name))
    for p in (refs.glob("*.md") if refs.is_dir() else []):
        body = p.read_text(encoding="utf-8", errors="ignore")
        if body.count("\n") > 100:
            check_toc(body, f, str(p.relative_to(skill.parent)), False)


def words(desc):
    return {w for w in re.findall(r"[a-z]+", desc.lower()) if w not in STOP and len(w) > 3}


def main(argv):
    ap = argparse.ArgumentParser(description="Validate skills against spec and house rules")
    ap.add_argument("root", nargs="?", default=".")
    ap.add_argument("--skills-dir")
    ap.add_argument("--core")
    ap.add_argument("--json", action="store_true")
    try:
        a = ap.parse_args(argv)
    except SystemExit as exc:
        return 0 if exc.code == 0 else 2
    root = Path(a.root)
    sdir = Path(a.skills_dir) if a.skills_dir else root / "skills"
    core = Path(a.core) if a.core else root / "core-protocol.md"
    if not sdir.is_dir() or not core.is_file():
        print("usage error: need a skills directory and core-protocol.md")
        return 2
    skills = sorted(p for p in sdir.iterdir() if p.is_dir() and (p / "SKILL.md").is_file())
    if not skills:
        print("usage error: no skill directories with SKILL.md found")
        return 2
    f = Findings()
    core_text = check_bytes(core, f, core.name) or ""
    core_k = kernel_lines(core_text)
    if len(core_k) != 8:
        f.add("kernel", core.name, "core-protocol.md must hold exactly 8 K lines, found %d" % len(core_k))
    report, descs = [], {}
    for skill in skills:
        rel = "%s/SKILL.md" % skill.name
        for p in text_files(skill):
            check_bytes(p, f, str(p.relative_to(sdir)))
            for pat in LEAKS:
                m = pat.search(p.read_text(encoding="utf-8", errors="ignore"))
                if m:
                    f.add("leak", str(p.relative_to(sdir)), "host-specific text %r" % m.group(0))
        text = (skill / "SKILL.md").read_text(encoding="utf-8", errors="ignore")
        data, body = parse_frontmatter(text, f, rel)
        desc = ""
        if data is not None:
            desc = check_spec(skill, data, f, rel)
        check_structure(skill, text, f, rel)
        check_toc(text, f, rel, True)
        if kernel_lines(text) != core_k:
            f.add("kernel", rel, "K1-K8 lines differ from core-protocol.md")
        check_evals(skill, f, "%s/references/evals.json" % skill.name)
        descs[skill.name] = desc
        report.append({"skill": skill.name, "lines": text.count("\n"), "description_chars": len(desc), "approx_tokens": len(desc) // 4})
    warns = []
    for r in report:
        if r["description_chars"] > 600:
            warns.append("%s: description over 600 chars" % r["skill"])
    names = list(descs)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            x, y = words(descs[names[i]]), words(descs[names[j]])
            if x and y and len(x & y) / len(x | y) > 0.35:
                warns.append("lexical overlap %s / %s (heuristic only; run the eval prompts)" % (names[i], names[j]))
    code = f.exit_code()
    total = sum(r["description_chars"] for r in report)
    if a.json:
        print(json.dumps({"exit": code, "findings": f.items, "portfolio": report, "description_chars_total": total, "warnings": warns}, indent=2))
    else:
        for cat, items in f.items.items():
            for item in items:
                print("%d %s %s" % (CODES[cat], cat, item))
        print("portfolio (report only): %d skills, %d description chars, about %d tokens always loaded" % (len(report), total, total // 4))
        for r in report:
            print("  %s: %d lines, %d description chars" % (r["skill"], r["lines"], r["description_chars"]))
        for w in warns:
            print("warn " + w)
        print("PASS" if code == 0 else "FAIL exit %d" % code)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
