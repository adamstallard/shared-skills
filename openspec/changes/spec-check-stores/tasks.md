## 1. spec-check

- [ ] 1.1 Finding each referenced store's root through `openspec doctor
      --json` (spec-check spec: *spec-check reads each store the repository
      references*)
- [ ] 1.2 Listing each store's specs and records in `records`
      (spec-check spec: *The consistency read covers each referenced
      store*), and telling the consistency reader, in consistency-read.md,
      to read every listed spec and the record of each store capability
      the change relies on or contradicts
- [ ] 1.3 The check of a delta for a capability only a referenced store
      holds (spec-check spec: *A delta for a capability only a referenced
      store holds is reported*)
- [ ] 1.4 Tests for each scenario, tagged with `@scenario`
- [ ] 1.5 SKILL.md and README: stores, and the three new findings
- [ ] 1.6 In SKILL.md's *Decision records*, openspec-rules.yaml,
      consistency-read.md and openspec/config.yaml, state the Constraint in
      spec-check's decisions.md on a store's entry that stands against a
      change
