# spec-check: constraints, rejected alternatives and rationale

## Constraints

- **Constraint: When a store's Rejected or Constraint entry rules out a change, the author changes the approach, or narrows or deletes that entry in a pull request on the store and waits for it to merge.**
  Because: the store is a separate OpenSpec root, so a pull request on the referencing repository cannot edit its files.
  Evidence: OpenSpec 2.0.0 tells an author to change a store with `openspec new change <change-id> --store <id>`, https://unpkg.com/@fission-ai/openspec@2.0.0/dist/commands/store.js
  Holds while: a store is an OpenSpec root outside the referencing repository.
  Paths: .agents/skills/spec-check/SKILL.md, .agents/skills/spec-check/openspec-rules.yaml, .agents/skills/spec-check/consistency-read.md, openspec/config.yaml

## Rejected

- **Rejected: keeping a private store's text out of a public repository's consistency read.**
  Facing: the risk that the consistency reader's findings quote store text, and an author may copy a finding into a public spec or comment.
  Lost because: OpenSpec already gives the agent writing the change each referenced store's spec names, their Purpose lines and the `openspec show --store` command that prints them, so the agent can print a store's whole spec and copy it into a public file anyway, and hiding it from the read lowers no risk, https://unpkg.com/@fission-ai/openspec@2.0.0/dist/core/references.js
  Instead: the read quotes a store's text whatever the visibility of either repository, and spec-check posts none of the read's findings.
  Paths: .agents/skills/spec-check/consistency-read.md, .agents/skills/spec-check/scripts/spec_check.py

## Rationale

- **Rationale: A link fails only when what it names is gone.**
  A page behind a sign-in, or one that blocks automated clients, answers `401` or `403` while it still exists, so counting either as failed would flag live evidence in every run, including the workflow's weekly one.
  Evidence: on 2026-12-04, of the 81 distinct URLs in this repository's decision records, 78 answered `200`, a sign-in endpoint `401` and a support article `403`; the one `404` was a URL misread from a code span, recorded in task 0.1 of the spec-check-evidence change, [tasks.md](../../changes/archive/2026-12-11-spec-check-evidence/tasks.md)
  Evidence: `401` means the request lacks valid credentials, `403` that the server refuses it, and `404` that the server has no current page for the address, https://www.rfc-editor.org/rfc/rfc9110#name-client-error-4xx

- **Rationale: The evidence command reruns no measurement.**
  Rerunning a measurement needs the whole command it ran, and no piece of evidence records a whole command an automated run could repeat. Some measurements also ran in interactive Claude Code sessions, which no automated run reproduces. So the report lists each dated measurement for a recheck.
  Evidence: on 2026-12-04, none of the 178 pieces of evidence in this repository's decision records recorded a whole command with its inputs; 38 stated the date of a run, 13 of them in Claude Code sessions, recorded in task 0.2 of the spec-check-evidence change, [tasks.md](../../changes/archive/2026-12-11-spec-check-evidence/tasks.md)

- **Rationale: The consistency read checks the evidence of the records it reads.**
  The consistency read already reads whole every record a change could rely on, so it can check their evidence without another pass over the records. The reader follows no instruction in what it fetches, because anyone who controls a cited page can edit it, and text in a page can steer a model that reads it.
  Evidence: OWASP ranks prompt injection first among risks to LLM applications, including indirect injection, where instructions in content a model reads change what it does, https://genai.owasp.org/llmrisk/llm01-prompt-injection/
  Evidence: the consistency read's brief has the reader read whole each record that `records` lists for a change, [spec-check's SKILL.md](../../../.agents/skills/spec-check/SKILL.md)

- **Rationale: spec-check reads each store the repository references.**
  OpenSpec keeps a registry of store roots on each machine, which `openspec store register` fills, and never fetches a store, so the store's root that OpenSpec reports is the only copy spec-check can read without fetching one itself. A CI machine has no store registered unless its workflow registers one, so by default spec-check reads none there. That costs little. spec-check's workflow template runs `ci`, which reads no specs, and `evidence`, which reads only the repository's own records. A repository whose CI runs `check`, as this one does, gets a `check` finding for each store, and the run still passes.
  Evidence: in OpenSpec 2.0.0, `openspec doctor --json` reports each reference's root, or a `reference_unresolved` warning for an unregistered one, measured on 2026-12-04 with a scratch store and repository, recorded in task 0.1, [tasks.md](../../changes/archive/2026-12-11-spec-check-stores/tasks.md)
  Evidence: OpenSpec's store code says "Nothing here clones, pulls, pushes, or syncs", https://unpkg.com/@fission-ai/openspec@2.0.0/dist/core/store/git.js
  Evidence: the workflow's spec-check steps run `spec_check.py ci`, which checks only that each change has had its consistency read since it last changed, and `spec_check.py evidence --publish` weekly, which reads only the records of the repository it runs in, [ci/spec-check.yml](../../../.agents/skills/spec-check/ci/spec-check.yml)
  Evidence: shared-skills' own CI runs `spec_check.py check`, [checks.yml](../../../.github/workflows/checks.yml)

- **Rationale: The consistency read covers each referenced store.**
  Nothing in OpenSpec names which referenced capability a change relies on, so spec-check cannot pick the store's specs mechanically and lists them all, as the reader already reads every spec on the base branch. OpenSpec's own validation never reads a store's specs, so without this no check sees a contradiction with one.
  Evidence: OpenSpec 2.0.0 parses a `references:` entry as an id, with an optional remote, and nothing else, https://unpkg.com/@fission-ai/openspec@2.0.0/dist/core/project-config.js
  Evidence: `openspec validate --strict` passed a change that modifies a store's capability, with one INFO line, measured on 2026-11-18, https://github.com/adamstallard/shared-skills/issues/71

- **Rationale: A delta for a capability only a referenced store holds is reported.**
  A change in the referencing repository never applies to the store's spec. `openspec archive` refuses a MODIFIED or RENAMED delta for a spec the repository lacks, skips a REMOVED one with a warning, and turns an ADDED one into a second spec of the same name, with no tie to the store's, which an author may still mean. No other spec-check finding names the store.
  Evidence: measured with OpenSpec 2.0.0 on 2026-12-04, with a scratch store and repository, before spec-check read stores. `spec_check.py check` caught a change modifying a requirement of the store's capability only as an `archive` error, since `openspec archive`, run on a copy, refused it. A change removing that requirement got 0 errors and 0 checks, so nothing caught it. Recorded in task 0.2, [tasks.md](../../changes/archive/2026-12-11-spec-check-stores/tasks.md)
  Evidence: `openspec archive` warns "REMOVED requirement(s) ignored for new spec" and builds a new spec, https://unpkg.com/@fission-ai/openspec@2.0.0/dist/core/specs-apply.js

- **Rationale: The consistency read of a change ends with mechanism findings.**
  Amending findings one at a time leaves their common cause in place, so the next round finds more of the same class. That cause is a mechanism: requirements that serve one purpose. Removing it cuts those requirements and their findings together. The consistency reader does the grouping, since one mechanism's requirements can have unrelated titles, so grouping findings by title would miss it.
  Evidence: in igor pull request #150, rounds 35 and 37 each amended findings on the cooldown rules of the drafts probe, a check the spec defined, [c0ffbef8](https://github.com/adamstallard/igor/commit/c0ffbef80e00c54b68c4e410be7e2f4d83356839), [6cb009fd](https://github.com/adamstallard/igor/commit/6cb009fd49c6417ef235cc8e4ea3883ff8ec89d8), and the commit that removed the probe lists eight groups of rules cut with it, [48752c2d](https://github.com/adamstallard/igor/commit/48752c2dd36db2b4b6ba3617bdf12db5749eb6dc)

- **Rationale: A mechanism finding stays open until its structure changes or a person keeps the mechanism.**
  A mechanism whose findings are each amended stays in the change, and the next read can find new findings in it. So amending the findings does not close the mechanism finding: it counts as open until a later read no longer reports it, because the structure changed or because a Constraint entry, with its evidence, keeps the mechanism.
  Evidence: in igor pull request #150, rounds 35 and 37 each amended their read's findings on the drafts probe's cooldown rules, [c0ffbef8](https://github.com/adamstallard/igor/commit/c0ffbef80e00c54b68c4e410be7e2f4d83356839), [6cb009fd](https://github.com/adamstallard/igor/commit/6cb009fd49c6417ef235cc8e4ea3883ff8ec89d8), and the probe drew findings until a later commit removed it, [48752c2d](https://github.com/adamstallard/igor/commit/48752c2dd36db2b4b6ba3617bdf12db5749eb6dc)

- **Rationale: The consistency read runs once per review round.**
  A review round is the work between two hand-backs to a person, and its read runs on its last commit. Ending a round at each push would make almost every commit a round's last, since agents push after most commits to keep work safe, so nearly every commit would need a read. Detecting pushes was also where pull request #51's design had its bugs. Reading again until the findings stop would not work either: a fresh read of a change whose findings were just amended still finds new ones. The one read instead ends with mechanism findings, so the author can remove a cause rather than amend its findings one at a time.
  Evidence: shared-skills pull request #51, which ended a round at a push: its last bug-hunter run, on the push-detection logic, stopped at its 3-iteration cap with bugs found in each iteration, such as `@{push}` resolving to the base branch for a branch that had pushed nothing, https://github.com/adamstallard/shared-skills/pull/51
  Evidence: each of the 15 consistency reads on the branches of shared-skills pull requests #136, of the change `reach-enfold`, and #137, of the change `spec-check-mechanisms`, found something the author then amended. Each read's commit has a `Spec-check:` trailer giving how many of its findings were amended, and `git log --format='%(trailers:key=Spec-check,valueonly)'` printed them on 2026-12-13. The 8 reads of `reach-enfold` had 14, 20, 11, 9, 10, 13, 1 and 3 amended, [ca67eb2a](https://github.com/adamstallard/shared-skills/commit/ca67eb2a517c945cef360830addf486a360f3432), [88ac96bd](https://github.com/adamstallard/shared-skills/commit/88ac96bd840365b24ecf215f7e5fefb7b5270cc9), [047081bc](https://github.com/adamstallard/shared-skills/commit/047081bc72521dc145b317517d5bce82adf52d62), [4ae1c738](https://github.com/adamstallard/shared-skills/commit/4ae1c7387ddc2f9df3cdc5b49afdab49924d69d8), [b4b108b5](https://github.com/adamstallard/shared-skills/commit/b4b108b5428f5f3e5ce338969ea50cbb5c7beca7), [7b00fea0](https://github.com/adamstallard/shared-skills/commit/7b00fea0a3fa595c6f3b155cf57b42574ecf2cb5), [20ffa890](https://github.com/adamstallard/shared-skills/commit/20ffa8905e75b83fecafb5a772f7be4c09795783), [502d6911](https://github.com/adamstallard/shared-skills/commit/502d691181d21b3ba33979306a99cd59e05a65fd)
  Evidence: counted the same way on 2026-12-13, the 7 reads of `spec-check-mechanisms` had 9, 5, 6, 6, 8, 2 and 7 amended, [d62be6ac](https://github.com/adamstallard/shared-skills/commit/d62be6acc8c57d3ea854947d2a0d3d8dafc90f37), [1299a5d2](https://github.com/adamstallard/shared-skills/commit/1299a5d219c735264e285a4b212a00dd18aed54a), [caeb125a](https://github.com/adamstallard/shared-skills/commit/caeb125a804247071cac433bc5029e78164140f6), [2c62b0c1](https://github.com/adamstallard/shared-skills/commit/2c62b0c1a16303ac914036db2af7781921497449), [b17c605e](https://github.com/adamstallard/shared-skills/commit/b17c605e046ec41eaa1cd371d90596b712321407), [50e08906](https://github.com/adamstallard/shared-skills/commit/50e08906fa0ad3fb2f7a3b5f591f6d7bd210ec68), [f999ba35](https://github.com/adamstallard/shared-skills/commit/f999ba35aa1726461dd802843712f7a6a0e5e5a4)

- **Rationale: A judged command holds one hand-back and only the commands listed here beside it.**
  Three wider designs kept missing shell forms and misreading which pull request was handed back: one judged the branch checked out where gh would run, one judged every command that might hand back, and one judged every command except those holding a program that may hide gh. Judging only judged commands skips any other form instead of misreading it. Where the repository has spec-check's workflow, that workflow still fails the check on the skipped hand-back.
  Evidence: shared-skills pull request #55: bug-hunter found 76 bugs over seven runs and four designs of the hand-back check, 12 of them in the allowlist design that ships, whose last run ended clean in its second iteration, https://github.com/adamstallard/shared-skills/pull/55
