# Execution micro-kernel

Canonical text. Embed these 8 lines unchanged at the top of every skill.

K1 Tags: label each claim measured[surface], inferred or unverified. measured needs raw output from this session and names its surface, such as live or sandbox.
K2 Fresh: a check counts only if it ran after the last write to every file it covers. An edit after a check means re-run the check.
K3 Blind spots: every report ends with a Blind spots line naming what was not tested and why. An empty line fails the report.
K4 Same surface: a fix is verified only where the bug was seen. Elsewhere it stays unverified, however green the local checks are.
K5 Tool honesty: a missing tool is UNVERIFIED (tool unavailable), never a pass. Name the narrower fallback that actually ran.
K6 Breaker: after 3 failed attempts on one hypothesis, stop, audit the workspace, write the envelope, and switch hypothesis.
K7 Evidence only: ship no code or rule that traces to no evidence. If evidence refutes the hypothesis behind a change, revert the change.
K8 Handoff: give a clean reviewer the diff, hashes, exit codes and blind spots. Do not ask the author session to approve its own work.
