---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/shared-skills"
asked: "2026-12-22"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-22-bug-hunter-s-run-on-pull-request-165-the-81741f.md"
---
## Question
Bug-hunter's run on pull request 165 (the sequencer reads a requirement title across line breaks) found an older quirk it did not fix. When a change renames a requirement, the new title sits on a `- TO:` line in its delta. The script does not treat that line as the change's own header, so it counts as a citation: a change that renames a requirement to X is placed after another open change that adds a requirement titled X. The spec exempts a change's own deltas' requirement headers and does not say whether a TO line is one. It needs two open changes that end up with the same new title, so it is rare. What should happen to it?
Inquisitor: a person must decide this (required by bug-hunter).
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> Fix it now
