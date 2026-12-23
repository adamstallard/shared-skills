---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/shared-skills"
asked: "2026-12-23"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-23-pull-request-166-the-sequencer-reports-t-8c50b8.md"
---
## Question
Pull request 166 (the sequencer reports two changes that modify one requirement) stops the report when any direct edge joins the two pull requests. The consistency read on its implementation points out that only one kind of edge tells the second author to carry the first change's text: a `Builds on:` line. A citation, a `Depends on` line, a stacked base branch or a shared-code edge also joins the two directly and silences the report, although spec-check (pull request 167) still asks for a `Builds on:` line between them, so the sequencer would say nothing about a pair that still needs one. Which edges should stop the report?
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> Only a Builds on line
