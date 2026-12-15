## 1. Skill text

- [ ] 1.1 SKILL.md, *Fixing*: a finding whose *Who decides* is a person
      goes through all four of the inquisitor's filters, with no
      `requires` field. The agent removes a mechanism by building its
      simpler structure, or keeps it by a Constraint entry the evidence
      supports, asking no one either way; merging with it open needs a
      person, asked with spec-check in `requires`. SKILL.md's sections
      *Keeping a mechanism* and *Decisions and open questions* match.
- [ ] 1.2 consistency-read.md: the *Who decides* line's "a person" says
      the inquisitor's filters may settle the question first.
- [ ] 1.3 openspec-rules.yaml: design.md's questions for a person are
      those the inquisitor's filters leave open.

## 2. Tests

- [ ] 2.1 Update `KeptMechanismTests` in `scripts/test_decision_records.py`
      to the new wording. Tag each test with `@scenario spec-check: <name>`
      for each new scenario it checks, and drop the tags naming removed
      scenarios.
