---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/shared-skills"
asked: "2026-12-24"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-24-on-pull-request-167-spec-check-can-tell-84eeb6.md"
---
## Question
On pull request #167, spec-check can tell an author to remove a `Builds on:` line that is still needed. It says so when everything the named dependency changes is already in the specs. But that line may be the only one leading to another change the author needs. Example: `search` names `audit`, `audit` names `seats`, and `search` edits a requirement only `seats` adds. If `audit` adds nothing new, `check` says to remove its line, and removing it makes `check` fail because `seats` is no longer found. What should the check say?
Inquisitor: a person must decide this (required by bug-hunter).
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> Extend the advice
