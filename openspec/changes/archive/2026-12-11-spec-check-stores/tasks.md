## 0. Measurements

- [x] 0.1 What `openspec doctor --json` reports for a referenced store.
      Done 2026-12-04, OpenSpec 2.0.0, a scratch store and repository
      under a temporary HOME: for an unregistered store it gave a
      `reference_unresolved` warning whose fix names `openspec store
      register`; once the store was registered, it gave the store's root.
- [x] 0.2 What `spec_check.py check` reports for a delta on a capability
      only a referenced store holds. Done 2026-12-04, OpenSpec 2.0.0, the
      same scratch store and repository: a change removing a requirement of
      the store's capability got 0 errors and 0 checks, and a change
      modifying that requirement got an `archive` error, which spec-check
      reports when `openspec archive`, run on a copy, refuses a change.

## 1. spec-check

- [x] 1.1 Finding each referenced store's root through `openspec doctor
      --json` (spec-check spec: *spec-check reads each store the repository
      references*)
- [x] 1.2 Listing each store's specs and records in `records`
      (spec-check spec: *The consistency read covers each referenced
      store*), and telling the consistency reader, in consistency-read.md,
      to read each listed store spec whole, as the brief already has it read
      each listed record whole
- [x] 1.3 The check of a delta for a capability only a referenced store
      holds (spec-check spec: *A delta for a capability only a referenced
      store holds is reported*)
- [x] 1.4 Tests for each scenario, tagged with `@scenario`
- [x] 1.5 SKILL.md and README: stores, and the three new `store`
      findings (an error for a MODIFIED, RENAMED or REMOVED delta, a check
      for an ADDED delta, a check for a store spec-check cannot read)
- [x] 1.6 In SKILL.md's *Decision records*, openspec-rules.yaml,
      consistency-read.md and openspec/config.yaml, state the rule that
      spec-check's decisions.md records as a Constraint: what to do when a
      store's entry stands against a change
- [x] 1.7 At archive, repoint the links in spec-check's decisions.md
      that lead to this change's tasks.md, so they lead to the archived copy
