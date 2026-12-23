---
name: gh-actions-deploy-hardening
description: Diagnoses and hardens GitHub Actions deploy workflows, especially Pages style build and deploy pipelines that fail on re-run or find duplicate artifacts. Use when a workflow run fails after merge, a re-run behaves differently from the first run, action inputs or outputs look mismatched, or a workflow edit must be checked before it can burn a live run. Not for page layout bugs, application test failures or repository permission audits.
metadata:
  version: "0.2.0"
  status: "active"
---

# gh-actions-deploy-hardening

## Table of Contents

- Execution micro-kernel
- Triage order
- Idempotency check before any re-run
- Action contract lookup
- Build and deploy split
- Verification gate
- Origin evidence and tags
- Fallbacks declared before merge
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

## Triage order

1. Read the failing step's raw log and copy the exact error string. Do not paraphrase it.
2. If the cause is unclear, get debug output (lines starting with ##[debug]), which show request and response payloads. That needs a new or re-run workflow run, so it is a T3 action with the check below.
3. Form one hypothesis, tag it inferred, and check it against the action's contract (see Action contract lookup).
4. Make the smallest workflow change that traces to the log (K7). Do not add speculative steps.
5. Run the verification gate before pushing, so syntax and scope errors never burn a live run.

## Idempotency check before any re-run

Re-run all jobs, Re-run failed jobs and a fresh workflow_dispatch are all T3. Before any of them, write down:

1. Which steps create state under a fixed name: artifact, cache key, release, tag, deployment.
2. What earlier attempts left behind. A re-run keeps the artifacts of earlier attempts.
3. Whether the environment restricts branches or needs approval, so a branch run cannot deploy.
4. The rollback or redeploy command if the run makes things worse.

If an answer to 1 is "a fixed name" and the workflow re-uploads it, a re-run will collide. Fix the workflow first. Do not click Re-run to see what happens.

## Action contract lookup

- Open action.yml at the exact pinned tag, never the default branch. List inputs, defaults, outputs and deprecations.
- Never assume paired actions share input names. measured[live]: upload-pages-artifact@v5 accepted the input name, while deploy-pages@v5 accepted artifact_name.
- If action.yml cannot be fetched, tag the input names unverified and prove them on a real run.
- Check the runtime line of each action for the Node major, and read the run log for deprecation warnings before claiming they are gone.

## Build and deploy split

A deploy job that builds and uploads under a fixed name collides on re-run. Split it and scope the name to the attempt:

```yaml
jobs:
  build:
    runs-on: ubuntu-latest
    outputs:
      artifact: ${{ steps.name.outputs.artifact }}
    steps:
      - id: name
        run: echo "artifact=github-pages-${{ github.run_id }}-${{ github.run_attempt }}" >> "$GITHUB_OUTPUT"
      - uses: actions/upload-pages-artifact@v5
        with:
          name: ${{ steps.name.outputs.artifact }}
          path: docs
  deploy:
    needs: build
    runs-on: ubuntu-latest
    steps:
      - uses: actions/deploy-pages@v5
        with:
          artifact_name: ${{ needs.build.outputs.artifact }}
```

Checkout, configure-pages, permissions, the environment block and concurrency are omitted here for length; keep them from the original workflow.

## Verification gate

Every command passes on exit 0 and fails on any other exit code. Paste raw output and the exit code for each.

| Id | Check | Applies when |
| :--- | :--- | :--- |
| G1 | Repo audit and test commands | Always |
| G2 | scripts/workflow_contract.py on each changed workflow | Always |
| G3 | actionlint on each changed workflow | Optional. If missing, tag UNVERIFIED (tool unavailable) under K5 |
| G4 | A run on the real trigger path | Needed to call a workflow fix verified |

```text
G2  python3 scripts/workflow_contract.py .github/workflows/FILE.yml
G3  actionlint .github/workflows/FILE.yml
```

G2 uses only the standard library. It fails on tab indentation, a backslash before an expression opener, an expression opener that is never closed, a needs entry that names no job, a needs.JOB.outputs.NAME reference with no matching declared output, and a steps.ID reference with no step id. It is a line-based check, not a full YAML parser. Exit 2 means a usage error and is never a pass.

G4 is the same-surface rule (K4). A workflow that triggers only on a push to the default branch or on manual dispatch does not run on a pull request, so a green pull request proves nothing about it. Tag it unverified until a post-merge run.

## Origin evidence and tags

From one Pages incident, as recorded:

- Re-run of a single-job workflow failed in deploy-pages with "Multiple artifacts named github-pages were unexpectedly found for this workflow run. Artifact count is 2." measured[live]
- A fresh manual dispatch of the same workflow succeeded. measured[live]
- Split build and deploy with an attempt-scoped artifact name, run 50874577585 attempt 3, a Re-run all jobs: build output the name, deploy found 1 artifact and succeeded. measured[live]
- No Node 20 deprecation warning in either job log. measured[live]
- Pull request runs did not execute the Pages workflow. measured[live]
- Re-run failed jobs only: not triggerable on a passing run. unverified, including whether a later attempt reuses the earlier build output.

## Fallbacks declared before merge

For any path that cannot run before merge, write the fallback into the pull request body first:

- If a custom artifact name is rejected, revert to the default name with the two-job split and redeploy by manual dispatch.
- If a new action major misbehaves, pin the previous major and record the reason.
- Name the person or step that runs the post-merge sequence: push run, manual dispatch, Re-run all jobs.

## Boundaries and evals

- Out of scope: front-end layout, application tests, and permission or secret audits.
- Repo constants such as workflow file names and environment names belong in the repo's contributor file.
- Line limits: 200 lines is a house rule for SKILL.md. The agent skills spec recommends under 500.
- Trigger and boundary cases are in references/evals.json.
