---
name: zero-trust-pr-orchestrator
description: Coordinates gated, multi-stage code changes shipped through a connector, subagent or CLI worker, with read-only inspection first, local verification second and approved remote writes last. Use when batching file pushes, comparing remote blob SHAs to local files, protecting frozen paths, opening or merging pull requests, or recovering a stalled agent. Not for domain code review, layout debugging or workflow YAML design.
metadata:
  version: "0.2.0"
  status: "active"
---

# zero-trust-pr-orchestrator

## Table of Contents

- Execution micro-kernel
- Blast-radius tiers
- Three stages
- Hash and truncation rules
- Circuit breaker and checkpoint envelope
- Verification gate
- Evidence bundle
- After merge
- Boundaries and evals

## Execution micro-kernel

K1 Tags: label each claim measured[surface], inferred or unverified. measured needs raw output from this session and names its surface, such as live or sandbox.
K2 Fresh: a check counts only if it ran after the last write to every file it covers. An edit after a check means re-run the check.
K3 Blind spots: every report ends with a Blind spots line naming what was not tested and why. An empty line fails the report.
K4 Same surface: a fix is verified only where the bug was seen. Elsewhere it stays unverified, however green the local checks are.
K5 Tool honesty: a missing tool is UNVERIFIED (tool unavailable), never a pass. Name the narrower fallback that actually ran.
K6 Breaker: after 3 failed attempts on one hypothesis, stop, audit the workspace, write the envelope, and switch hypothesis.
K7 Evidence only: ship no code or rule that traces to no evidence. If evidence refutes the hypothesis behind a change, revert the change.
K8 Handoff: give a clean reviewer the diff, hashes, exit codes and blind spots. Do not ask the author session to approve its own work.

## Blast-radius tiers

- T0 read-only: list, read, diff, check status. No gate. Read instead of guessing.
- T1 reversible local edit: work in an isolated copy. Keep scratch scripts and measurement output outside the repo tree.
- T2 reversible remote write: create a branch, push a commit, open a pull request. Needs a passed verification gate and an approval gate showing full content and expected blob SHAs.
- T3 stateful or irreversible: merge, deploy, re-run a workflow, change secrets or permissions, delete a branch. Before acting, write down a rollback command and why a retry cannot compound state. A workflow re-run is T3 because earlier attempts leave artifacts behind.

Each T2 or T3 action gets its own approval. One approval never covers a different target or different content.

## Three stages

### Stage 1: read-only spec

1. Read the live head SHA of the base branch and record it.
2. List protected paths (frozen) and mutable paths. Plan the file-to-commit batches.
3. Inspect what will change. Tag each hypothesis inferred. If a number or behavior can be measured, measure it first and revise the hypothesis before proposing a fix.
4. Output is a spec only. No edits, branches or pushes.

Batching: keep each push within what the connector carries without truncation. Split by dependency before sending, not after a failure.

Throughput check, one line: blocking first step = X; independent streams = Y; shared mutable state = Z; smallest safe split = W. Write n/a plus a reason for any item that does not apply.

### Stage 2: local verification

1. Apply edits in the isolated workspace.
2. Run the repo's own audit and test commands, as named in its contributor file. Paste raw output and exit codes.
3. Prove protected paths unchanged by script: compare bytes or hashes against a snapshot of base.
4. Run the verification gate below, including the file-set check.
5. Report bytes and blob SHA per changed file, a diff summary, and blind spots.

### Stage 3: gated remote writes

1. One approval gate per write. It shows the target (repo, branch, base SHA), the message, the full file contents and the expected SHAs.
2. After approval, send byte-identical content. A change to target or content needs a new gate.
3. After the write, fetch the remote blob SHA of every file and compare it to the expected value by script. On a mismatch, stop. Do not retry or overwrite without a new gate.
4. Confirm the branch or pull request changed exactly the planned files and no others.
5. Opening the pull request is its own gate. Merging is a separate T3 gate.

## Hash and truncation rules

- A git blob SHA is sha1 over the text "blob <size>", a NUL byte, then the file bytes. Compute it with git hash-object or the G4 command below.
- Never compare hashes by eye. Compare in a script and print the boolean. An eyeballed match is tagged unverified.
- Never reconstruct a file from truncated output. If the output shows a truncation marker or an omitted middle, re-read it in numbered chunks with a hash per chunk, or write it to a file and hash that.
- Content retyped into a tool argument is a copy. When you can paste the exact string into the sandbox, hash it before sending. Otherwise the remote SHA check after the push is the only proof, and a mismatch stops the batch.
- Immutability of a directory is proved by the changed-file list of the diff, plus equal tree SHAs where the connector shows them.

## Circuit breaker and checkpoint envelope

A strike is a failed attempt on the same hypothesis: the same fix idea, the same tool and the same error class. At strike 3, stop and:

1. Audit the workspace with G2 below. No stray scripts, no cache directories, and a diff equal to the planned changes.
2. Write the envelope below. Overwrite it in place. Keep it in the reply or in a scratch file outside the repo.
3. Choose a new hypothesis, or hand the case to the user.

```text
base:        <branch> @ <head sha>
verified:    <path> <bytes> <sha>   (one line per verified file)
eliminated:  <hypothesis> - <evidence that refuted it>
strikes:     <0-3> on <active hypothesis>
```

After a cutoff or context reset, resume from the envelope and re-read the live head SHA before acting.

## Verification gate

Every command below passes on exit 0 and fails on any other exit code; exit 2 is a usage error, never a pass. Run them from this skill's directory with python3 (use python on Windows). They need Python 3.8 or newer and only the standard library. Paste raw output and the exit code for each. A summary without raw output is not evidence.

| Id | Check | Applies when |
| :--- | :--- | :--- |
| G1 | Repo audit and test commands | Always |
| G2 | File set and changed paths equal the plan, with zero extra or untracked files and no cache directories | Always |
| G3 | Text files are ASCII with LF endings | Only for repos whose policy requires ASCII and LF. Otherwise write n/a and cite the policy |
| G4 | Local blob SHA equals the expected SHA | Every file you push or verify |

```text
G2  python3 scripts/pr_gate.py fileset WORKDIR BASE_SNAPSHOT PLANNED_PATHS
    In a git clone, git status --porcelain must also list exactly the planned paths.
G3  python3 scripts/pr_gate.py text FILES
G4  python3 scripts/pr_gate.py sha FILE EXPECTED_SHA
```

G2 compares the working folder with a snapshot of base. Any extra, missing or changed path outside PLANNED_PATHS fails it, which includes stray scripts and cache directories, and so does a planned path that did not change. If a command cannot run, tag the check UNVERIFIED under K5 and name the fallback.

## Evidence bundle

Hand this to a fresh reviewer session:

- Diff summary and changed-file list.
- Per file: bytes, local blob SHA, remote blob SHA, equal or not.
- Raw exit codes from the verification gate.
- Every claim tagged under K1.
- Blind spots, and the fallback declared for each unverified path.

## After merge

- Verify on the live surface and tag the result measured[live]. Anything that can only run after merge is declared unverified before the merge, with its fallback and rollback written down.
- Recurring friction goes into code. If a mistake shows up twice, do not add a bullet here. Propose a 5 to 10 line check for the repo's audit script or CI. Ask first whether code can enforce the rule. If it can, ship code and not prose.
- Edit this skill as a single-variable experiment. Add a failing eval case, apply the smallest patch, and revert it if the file passes 200 lines or any eval regresses.

## Boundaries and evals

- Out of scope: domain code review (use the repo's own auditors), bottleneck diagnosis, layout measurement, and workflow YAML design.
- Repo constants such as file counts, protected path names and commit SHAs belong in the repo's contributor file, not here.
- Line limits: 200 lines is a house rule for SKILL.md. The agent skills spec recommends staying under 500. They are different numbers.
- Trigger and boundary cases are in references/evals.json: one positive, one near-miss negative, one failure-mode trap.
