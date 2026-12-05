# spec-check: constraints, rejected alternatives and rationale

## Constraints

- **Constraint: When a store's Rejected or Constraint entry stands against a change, the author narrows that entry, in a pull request on the store, so that the change falls outside it, and waits for that pull request to merge, or changes the approach.**
  Because: the store is a separate OpenSpec root, so a pull request on the referencing repository cannot edit its files.
  Evidence: OpenSpec 2.0.0 tells an author to change a store with `openspec new change <change-id> --store <id>`, https://unpkg.com/@fission-ai/openspec@2.0.0/dist/commands/store.js
  Holds while: a store is an OpenSpec root outside the referencing repository.
  Paths: .agents/skills/spec-check/SKILL.md, .agents/skills/spec-check/openspec-rules.yaml, .agents/skills/spec-check/consistency-read.md, openspec/config.yaml

## Rejected

- **Rejected: keeping a private store's text out of a public repository's consistency read.**
  Facing: the consistency reader's findings quote store text, and an author may copy a finding into a public spec or comment.
  Lost because: OpenSpec already gives the agent writing the change each referenced store's spec names, their Purpose lines and the `openspec show --store` command that prints them, so the agent can copy that text into a public file anyway, and hiding it from the read lowers no risk, https://unpkg.com/@fission-ai/openspec@2.0.0/dist/core/references.js
  Instead: the read quotes a store's text whatever the visibility of either repository, and spec-check posts nothing itself.
  Paths: .agents/skills/spec-check/consistency-read.md, .agents/skills/spec-check/scripts/spec_check.py

## Rationale

- **Rationale: spec-check reads each store the repository references.**
  OpenSpec keeps a registry of store roots on each machine, which `openspec store register` fills, and never fetches a store, so the store's root that OpenSpec reports is the only copy spec-check can read without fetching one itself. A CI machine has no store registered: spec-check's workflow template runs only `ci`, which reads no specs, and a repository whose CI runs `check`, as this one does, gets a `check` finding for each store while the run still passes.
  Evidence: in OpenSpec 2.0.0, `openspec doctor --json` reports each reference's root, or a `reference_unresolved` warning for an unregistered one, measured on 2026-12-04 with a scratch store and repository, recorded in task 0.1, [tasks.md](../../changes/spec-check-stores/tasks.md)
  Evidence: OpenSpec's store code says "Nothing here clones, pulls, pushes, or syncs", https://unpkg.com/@fission-ai/openspec@2.0.0/dist/core/store/git.js
  Evidence: the workflow's only spec-check step runs `spec_check.py ci`, which checks only that no change is unread, [ci/spec-check.yml](../../../.agents/skills/spec-check/ci/spec-check.yml)
  Evidence: shared-skills' own CI runs `spec_check.py check`, [checks.yml](../../../.github/workflows/checks.yml)

- **Rationale: The consistency read covers each referenced store.**
  Nothing in OpenSpec names which referenced capability a change relies on, so spec-check cannot pick the store's specs mechanically and lists them all, as the reader already reads every spec on the base branch. OpenSpec's own validation never reads a store's specs, so without this no check sees a contradiction with one.
  Evidence: OpenSpec 2.0.0 parses a `references:` entry as an id, with an optional remote, and nothing else, https://unpkg.com/@fission-ai/openspec@2.0.0/dist/core/project-config.js
  Evidence: `openspec validate --strict` passed a change that modifies a store's capability, with one INFO line, measured on 2026-11-18, https://github.com/adamstallard/shared-skills/issues/71

- **Rationale: A delta for a capability only a referenced store holds is reported.**
  A change in the referencing repository never applies to the store's spec. `openspec archive` refuses a MODIFIED or RENAMED delta for a spec the repository lacks, ignores a REMOVED one, and turns an ADDED one into a second spec of the same name, linked to nothing, which an author may still mean. spec-check passed a REMOVED delta for a store's capability with no finding.
  Evidence: `spec_check.py check` gave 0 errors and 0 checks on a change removing a requirement of a store's capability, while it reported a change modifying that requirement as an `archive` error, which it reports when `openspec archive`, run on a copy, refuses a change, measured with OpenSpec 2.0.0 on 2026-12-04 with a scratch store and repository, recorded in task 0.2, [tasks.md](../../changes/spec-check-stores/tasks.md)
  Evidence: `openspec archive` warns "REMOVED requirement(s) ignored for new spec" and builds a new spec, https://unpkg.com/@fission-ai/openspec@2.0.0/dist/core/specs-apply.js
