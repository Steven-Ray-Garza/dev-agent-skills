# dev-agent-skills

Three thin engineering agent skills (v0.2.0), one shared protocol file, and a
standard-library validator that checks them.

## Contents

| Path | Purpose |
| :--- | :--- |
| core-protocol.md | The 8 execution rules (K1 to K8) embedded in every skill |
| skills/zero-trust-pr-orchestrator | Gated multi-stage changes, blob SHA checks, blast-radius tiers |
| skills/frontend-postdeploy-qa | Layout shift, cache and wrapping triage for static pages |
| skills/gh-actions-deploy-hardening | Actions deploy triage, re-run safety, workflow contract check |
| scripts/validate_skills.py | Spec and house-rule validator (Python 3.10+, no dependencies) |

Each skill has a SKILL.md, references/evals.json and a scripts/ folder.

## Validate

```text
python scripts/validate_skills.py .
```

Use python3 on Linux and macOS. The validator prints every finding and exits
with the lowest failing code.

| Exit | Meaning |
| :--- | :--- |
| 0 | All checks passed (also for --help) |
| 2 | Usage error, missing path, or Python older than 3.10 |
| 20 | Spec or frontmatter violation |
| 21 | Byte hygiene: BOM, CR, non-ASCII |
| 22 | Budget or structure: 200 line house limit, nested or missing references, stray files |
| 23 | Table of contents missing, late, or not matching headings |
| 24 | Micro-kernel differs from core-protocol.md |
| 25 | references/evals.json missing or invalid |
| 26 | Host-specific leak |

## Rules

- The 200 line limit on SKILL.md is a house rule. The agent skills specification
  recommends staying under 500 lines.
- Repository text files are ASCII with LF endings. .gitattributes enforces LF so
  Windows checkouts do not add CR bytes.
- CI runs on Ubuntu and Windows with Python 3.10 and 3.12.

## Boundaries

- scripts/cls_probe.py needs Playwright and a Chromium build. Without it the
  script exits 2 and the result is UNVERIFIED, not a pass.
- actionlint is optional. workflow_contract.py is a line-based check, not a
  full YAML parser.
- The eval prompts are checked for structure only. No model has been run
  against them, so trigger boundaries are untested.
- Layout results quoted in the skills were measured in headless Chromium
  unless tagged measured[live].

## License

Apache License 2.0. See LICENSE.
