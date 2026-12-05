# spec-check: constraints, rejected alternatives and rationale

## Rationale

- **Rationale: spec-check reads each store the repository references.**
  OpenSpec registers a store's root on each machine and never fetches one, so the store's root that OpenSpec reports is the only copy spec-check can read without fetching one itself. spec-check's GitHub workflow runs none of the checks that read specs, so no CI machine, where no store is registered, needs one.
  Evidence: in OpenSpec 2.0.0, `openspec doctor --json` reports each reference's root, or a `reference_unresolved` warning for an unregistered one, measured on 2026-12-04 with a scratch store and repository, https://github.com/adamstallard/shared-skills/issues/71
  Evidence: OpenSpec's store code says "Nothing here clones, pulls, pushes, or syncs", https://unpkg.com/@fission-ai/openspec@2.0.0/dist/core/store/git.js
  Evidence: the workflow's only spec-check step runs `spec_check.py ci`, which checks only that no change is unread, [ci/spec-check.yml](../../../.agents/skills/spec-check/ci/spec-check.yml)

- **Rationale: The consistency read covers each referenced store.**
  Nothing in OpenSpec names which referenced capability a change relies on, so spec-check cannot pick the store's specs mechanically and lists them all, as the reader already reads every spec on the base branch. OpenSpec's own validation never reads a store's specs, so without this no check sees a contradiction with one.
  Evidence: OpenSpec 2.0.0 parses a `references:` entry as an id, with an optional remote, and nothing else, https://unpkg.com/@fission-ai/openspec@2.0.0/dist/core/project-config.js
  Evidence: `openspec validate --strict` passed a change that modifies a store's capability, with one INFO line, measured on 2026-11-18, https://github.com/adamstallard/shared-skills/issues/71

- **Rationale: A delta for a capability only a referenced store holds is reported.**
  A change in the referencing repository never applies to the store's spec. `openspec archive` refuses a MODIFIED or RENAMED delta for a spec the repository lacks, ignores a REMOVED one, and turns an ADDED one into a second spec of the same name, linked to nothing, which an author may still mean. spec-check passed a REMOVED delta for a store's capability with no finding.
  Evidence: `spec_check.py check` gave 0 errors and 0 checks on a change removing a requirement of a store's capability, while it reported a MODIFIED one as an error because `openspec archive` refused it, measured with OpenSpec 2.0.0 on 2026-12-04 with a scratch store and repository, https://github.com/adamstallard/shared-skills/issues/71
  Evidence: `openspec archive` warns "REMOVED requirement(s) ignored for new spec" and builds a new spec, https://unpkg.com/@fission-ai/openspec@2.0.0/dist/core/specs-apply.js
