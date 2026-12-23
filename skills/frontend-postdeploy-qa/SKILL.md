---
name: frontend-postdeploy-qa
description: Diagnoses and verifies layout, caching and responsive-wrapping problems found after a static front-end deploy. Use when a live page looks broken right after a release, DevTools or Lighthouse reports a layout shift, long tokens clip or wrap badly at a given viewport width, or a strict Content Security Policy and zero-network rules must stay intact while fixing CSS. Not for Actions workflow failures, backend latency or visual redesign.
metadata:
  version: "0.2.0"
  status: "active"
---

# frontend-postdeploy-qa

## Table of Contents

- Execution micro-kernel
- Triage order
- Cache-split forensics
- CLS measurement and calibration
- Defensive wrapping
- Static hygiene
- Verification gate
- Worked example and tags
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

1. Reproduce on the reporter's surface and record it: browser and version, viewport width, cache state, throttling, and the exact page URL.
2. Rule out caching before touching code (next section).
3. Measure the problem. Capture shifted nodes or clipped elements before proposing a cause. A first guess is tagged inferred and is revised when the measurement disagrees.
4. Fix with the smallest CSS change first. Every changed line must trace to a measurement (K7). Revert any change that a measurement refutes.
5. Verify headless, then ask for the same trace on the reporter's surface. Headless alone stays measured[sandbox].

## Cache-split forensics

A mixed-version page looks like a bug but is not one: new HTML paired with cached older CSS or JS.

1. Reload with the cache bypassed (DevTools Disable cache, or a private window). If the page is correct, suspect a cache split and stop editing code.
2. Compare cache-control, age and last-modified or etag for the HTML, CSS and JS responses. Different versions or an unexpired max-age confirm it.
3. Tag the finding measured[live] only with those headers in hand. Otherwise it is inferred.
4. The fix is waiting out the cache lifetime, or versioned asset names where the repo's policy allows. It is never a CSS patch for a stale file.

## CLS measurement and calibration

- Record layout-shift entries with hadRecentInput false, and list the source nodes. scripts/cls_probe.py does this at several widths.
- Typical causes: containers that are empty or one line tall at first paint and filled by script; late fonts; images without dimensions; banners injected above content.
- Force the hydration gap. Delay the main script, about 400 ms in the probe, so the page paints before hydration. A fast local load hides the shift.
- Reserve space from measured heights. Measure the rendered height of the initial state per width tier and set min-height at or slightly above it. Too little leaves a residual shift; too much leaves a blank gap.
- Fix the text-width dependent parts first. The wrap point of a row of buttons depends on font width, so reserve rows for the widest plausible font, not the one in the sandbox.
- Desktop font margin: headless fonts can be narrower than desktop system fonts. Scale wrap breakpoints by a safety factor near 1.2, tag it inferred, and confirm with a desktop trace at each tier width.
- Place a media-query override after the base rule it overrides. A later base rule silently cancels it, so check the computed value at each tier.

## Defensive wrapping

Apply in order and stop when the measured fit holds:

1. Give the column room: breakpoint and column ratios, so common values fit unbroken.
2. Short headers: white-space nowrap.
3. Table cells: overflow-wrap break-word, which breaks only when a word cannot fit.
4. Last resort for unbroken tokens: min-width 0 on the grid or flex child plus overflow-wrap anywhere, so nothing clips past the container border.
5. In ASCII-only repos, never use zero-width spaces or other non-ASCII tricks.

Test every state that changes content, such as each preset or the longest status string, at widths just above and below each breakpoint. Pass means scrollWidth does not exceed clientWidth for the container and the page has no horizontal scroll.

## Static hygiene

The repo's own audit is the authority. For a strict CSP and zero-network page, also keep:

- The Content Security Policy meta string byte-identical to base.
- No inline script or style, no style attributes, no style assignments from script, no innerHTML, outerHTML, insertAdjacentHTML or document.write.
- No external origin for script, link or image elements, and no CSS @import.
- ASCII only, if the repo's policy says so. Apply G4 below only then.

## Verification gate

Every command passes on exit 0 and fails on any other exit code; exit 2 is a usage error, never a pass. Run them from this skill's directory with python3 (use python on Windows). G2 to G4 need Python 3.8 or newer and only the standard library. Paste raw output and the exit code for each.

| Id | Check | Applies when |
| :--- | :--- | :--- |
| G1 | Repo audit and test commands | Always |
| G2 | Hazard scan of HTML, JS and CSS files: inline script and style tags, style attributes and style mutations, innerHTML family, document.write, @import, other-origin elements | Static pages with a strict CSP |
| G3 | CSP meta string unchanged against base | Static pages with a pinned CSP |
| G4 | ASCII and LF endings | Only for repos whose policy requires them. Otherwise n/a with the policy cited |
| G5 | Delayed-script CLS at each tier width | Any layout-shift fix |

```text
G2  python3 scripts/static_hygiene.py scan FILES
G3  python3 scripts/static_hygiene.py csp BASE_HTML NEW_HTML
G4  python3 scripts/static_hygiene.py text FILES
G5  python3 scripts/cls_probe.py DIR_OR_URL --widths 1135,1241,1280,1440 --delay-ms 400 --max-cls 0.01
```

G5 exits 1 when any width is over the limit. It exits 2 for a bad target or when Playwright is missing; report a missing Playwright as UNVERIFIED (tool unavailable) under K5 and name the fallback. G5 results are measured[sandbox]. A fix is complete only after the reporter's desktop trace passes at the same widths (K4).

## Worked example and tags

One static simulator, as recorded:

- First-load CLS before and after the fix, headless Chromium, 8 viewport sizes with the script delayed: 0.055 to 0.65 before, 0 after. measured[sandbox]
- 3-column layout at 1280 px and wider, CLS and single-line matrix fit. measured[sandbox]
- Lighthouse 13.5.0 in an incognito Chromium 158 window: CLS 0, performance 100, no console errors, in the single-column layout only (1240 px or narrower). measured[live]
- Desktop Chrome wrapped five scenario buttons to 2 rows at 1135 px where headless Chromium showed 1 row. reported by the user; it set the font margin above.
- Not covered live: the 3-column CLS at 1280 px and wider. unverified until a desktop trace exists.

## Boundaries and evals

- Out of scope: Actions or deploy pipeline failures, backend latency, accessibility audits, and visual redesign.
- Repo constants such as breakpoints, selectors and file lists belong in the repo's contributor file.
- Line limits: 200 lines is a house rule for SKILL.md. The agent skills spec recommends under 500.
- Trigger and boundary cases are in references/evals.json.
