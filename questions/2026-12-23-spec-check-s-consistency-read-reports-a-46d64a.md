---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/shared-skills"
asked: "2026-12-23"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-23-spec-check-s-consistency-read-reports-a-46d64a.md"
---
## Question
spec-check's consistency read reports a mechanism: a group of rules that keeps drawing findings and could be simplified. A person may decide to keep one as it is. Today spec-check's SKILL.md says a kept mechanism is recorded only when evidence supports keeping it (a failure, a measurement or an outside fact), as a Constraint entry in the decision record, and never on a person's answer alone. Its README says the opposite: that a person keeping a mechanism leaves an entry that tells reads to skip it. On igor pull request 82 you kept two mechanisms by picker, with reasons and no measurement. Following SKILL.md, nothing in the repository records that, so every later read reports both again and the commit trailer keeps counting them open. How should a mechanism that a person kept without evidence be handled?
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> Record it in .spec-check-kept
