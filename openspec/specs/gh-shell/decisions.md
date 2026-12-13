# gh-shell: constraints, rejected alternatives and rationale

## Constraints

- **Constraint: The mechanism that recognises a hand-back by a list of command forms stays. gh-shell's requirements *A hand-back is a call that puts a pull request before a reviewer*, *A hand-back names its pull request by number or names none* and *A hand-back names its repository by its URL, -R, GH_REPO or its MCP owner*, and spec-check's *spec-check's workflow takes back a hand-back with an unread change*, hold the list. Each capability holding one of these requirements records this entry. Keeping the mechanism costs the consistency read's findings of these kinds: a command form or exception with no scenario (such as `gh pr new`, `--dry-run`, `--undo`, `--add-reviewer` and the MCP calls); how a hand-back names its pull request; and which workflow events make the workflow undo a hand-back.**
  Because: only a call recognised by its form can be blocked before it runs, and a check that reads a hand-back's effect from GitHub after the call comes after the reviewer has been notified.
  Evidence: GitHub notifies a person or team when a review is requested from them, https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/proposing-changes-to-your-work-with-pull-requests/requesting-a-pull-request-review; marking a draft pull request ready for review requests reviews from any code owners, https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/proposing-changes-to-your-work-with-pull-requests/about-pull-requests
  Holds while: no read finds a new kind of finding in it, the mechanism.
  Paths: openspec/specs/gh-shell/spec.md, openspec/specs/spec-check/spec.md

## Rationale

- **Rationale: A judged command holds one gh call, which is a hand-back.**
  Three wider designs kept missing shell forms and misreading which pull request was handed back: one read the pull request from the branch checked out where gh would run, one judged every command that might hand back, and one judged every command except those holding a program that may hide gh. Judging only the forms gh-shell's requirements list skips any other form instead of misreading it. Where the repository has spec-check's workflow, that workflow still fails the check on a hand-back the hook skipped.
  Evidence: shared-skills pull request #55: bug-hunter found 76 bugs over seven runs and four designs of the hand-back check, 12 of them in the design that ships, which judges only commands on fixed lists, whose last run ended clean in its second iteration, https://github.com/adamstallard/shared-skills/pull/55

- **Rationale: Beside a hand-back that names none by number stand only cd, true, sleep and git push, add or commit.**
  A hand-back that names no pull request by number is known only from what gh prints, which may be nothing, as when gh fails, and the hook would then take another command's printed pull request for the hand-back's. So only commands that never print one may stand beside it: `git push`, but not `git log`.
  Evidence: spec-check's hook took a pull request URL that `git log` printed beside `gh pr create` for the hand-back's pull request; its regression test is in `FoundByBugHunterHandbackRun6Tests`, [test_spec_check.py](../../../.agents/skills/spec-check/scripts/test_spec_check.py), added by [f4efdc7a](https://github.com/adamstallard/shared-skills/commit/f4efdc7a4ceab27b8b9a92dc9719498677c1a48d)
