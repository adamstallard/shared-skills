---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/shared-skills"
asked: "2026-12-23"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-23-on-pull-request-167-spec-check-decides-w-2dd218.md"
---
## Question
On pull request 167, spec-check decides whether a branch already has a merged dependency's result partly by looking for that change's requirement names in the specs. That test has produced most of the bugs and three open mechanism findings. An agent measured a simpler rule: look only at where the branch holds a change of that name. Archived: the result is held. Open under openspec/changes: apply the pull request's copy, as for an open dependency. Neither: an error says which branch to merge. Run on all 57 merged changes of igor and shared-skills, today's rule gives 9 errors on main itself that merging cannot clear, and twice says a change is already in the tree when it is not; the simpler rule gives neither, and no pair got a worse answer. It removes 87 lines of code and adds 16, removes one requirement, and makes the accepted wrong answer in the decision record right. What it does worse: when a merged change was edited on main after its merge, it uses the pull request's older text without saying so, where today's rule stops with an error; and a change directory deleted without archiving gives an error that only deleting the line clears. Should pull request 167 adopt the simpler rule?
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> Adopt the simpler rule. Also make the two cases it does worse easy to recover from, in the messages themselves.
