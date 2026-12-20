## 1. Checks

- [x] 1.1 `scripts/spec_check.py`: the `long-requirement` and `long-title` checks, with their thresholds as named constants.
- [x] 1.2 Tests in `scripts/test_spec_check.py`, each tagged with the scenarios it checks, including the boundaries at 400 and 60 characters and a comparison with `openspec validate --strict`.

## 2. Guidance

- [x] 2.1 SKILL.md: a section on splitting a long requirement, and the two checks in the table of kinds.
- [x] 2.2 consistency-read.md: a checklist item for a requirement compressed to fit the limit.
- [x] 2.3 `openspec-rules.yaml`: the splitting rule for the agent writing specs, also copied by hand into this repository's `openspec/config.yaml`, as the file's header comment says.
- [x] 2.4 The spec-check decision record: a Constraint entry for splitting, and a Rationale entry for each new requirement.
