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
