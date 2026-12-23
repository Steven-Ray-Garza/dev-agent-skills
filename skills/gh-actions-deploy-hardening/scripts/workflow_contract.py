#!/usr/bin/env python3
"""Stdlib-only contract check for one GitHub Actions workflow file.

Usage: workflow_contract.py WORKFLOW.yml
Exit codes: 0 pass, 1 contract violation, 2 usage error or unreadable file.
Checks: no tab indentation, no backslash before an expression opener, every
expression opener closed on its line (a stray closing pair, as in inline JSON, is fine), every needs entry names a real job, every
needs.JOB.outputs.NAME reference points at a declared job output of a job the
referencing job lists in needs, every steps.ID reference names a step id in
the same job. This is a line-based check, not a full YAML parser.
"""
import re
import sys


def jobs_of(lines):
    jobs, name = {}, None
    in_jobs = False
    for i, line in enumerate(lines):
        if re.match(r"^jobs:\s*$", line):
            in_jobs = True
            continue
        if in_jobs and re.match(r"^\S", line):
            in_jobs = False
        m = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line) if in_jobs else None
        if m:
            name = m.group(1)
            jobs[name] = {"start": i, "end": len(lines), "outputs": set(), "needs": set(), "ids": set()}
            names = list(jobs)
            if len(names) > 1:
                jobs[names[-2]]["end"] = i
    return jobs


def fill(lines, jobs):
    for info in jobs.values():
        block = lines[info["start"] + 1:info["end"]]
        mode = None
        for line in block:
            if re.match(r"^    outputs:\s*$", line):
                mode = "outputs"
                continue
            m = re.match(r"^    needs:\s*(.*)$", line)
            if m:
                mode = "needs" if not m.group(1).strip() else None
                for n in re.findall(r"[A-Za-z0-9_-]+", m.group(1)):
                    info["needs"].add(n)
                continue
            if mode == "outputs":
                m = re.match(r"^      ([A-Za-z0-9_-]+):", line)
                if m:
                    info["outputs"].add(m.group(1))
                    continue
            if mode == "needs":
                m = re.match(r"^    (?:  )?- ([A-Za-z0-9_-]+)", line)
                if m:
                    info["needs"].add(m.group(1))
                    continue
            if re.match(r"^    \S", line):
                mode = None
            m = re.match(r"^\s+(?:- )?id:\s*([A-Za-z0-9_-]+)\s*$", line)
            if m:
                info["ids"].add(m.group(1))


def check(text):
    errors = []
    lines = text.split("\n")
    jobs = jobs_of(lines)
    fill(lines, jobs)
    for i, line in enumerate(lines, 1):
        if re.match(r"^ *\t", line):
            errors.append("line %d: tab indentation" % i)
        if "\\${{" in line:
            errors.append("line %d: backslash before expression opener" % i)
        pos = 0
        while True:
            start = line.find("${{", pos)
            if start < 0:
                break
            end = line.find("}}", start + 3)
            if end < 0:
                errors.append("line %d: expression opened but never closed" % i)
                break
            pos = end + 2
    for name, info in jobs.items():
        for n in sorted(info["needs"]):
            if n not in jobs:
                errors.append("job %s: needs unknown job %s" % (name, n))
        for i in range(info["start"], info["end"]):
            for ref, out in re.findall(r"needs\.([A-Za-z0-9_-]+)\.outputs\.([A-Za-z0-9_-]+)", lines[i]):
                if ref not in info["needs"]:
                    errors.append("line %d: needs.%s used but not listed in needs" % (i + 1, ref))
                elif ref in jobs and out not in jobs[ref]["outputs"]:
                    errors.append("line %d: job %s declares no output %s" % (i + 1, ref, out))
            for sid in re.findall(r"steps\.([A-Za-z0-9_-]+)\.", lines[i]):
                if sid not in info["ids"]:
                    errors.append("line %d: unknown step id %s in job %s" % (i + 1, sid, name))
    if not jobs:
        errors.append("no jobs found")
    return errors


def main(argv):
    if len(argv) != 1:
        print("usage: workflow_contract.py WORKFLOW.yml")
        return 2
    try:
        with open(argv[0], encoding="utf-8") as handle:
            text = handle.read()
    except (OSError, UnicodeDecodeError) as exc:
        print("cannot read %s: %s" % (argv[0], exc))
        return 2
    errors = check(text)
    for e in errors:
        print(e)
    print("PASS" if not errors else "FAIL (%d)" % len(errors))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
