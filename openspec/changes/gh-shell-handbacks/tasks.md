The code already does what this change's requirements say: no task below
changes it. Where a test of one of its requirements fails, the spec is more likely wrong than
the code: correct the requirement. design.md's open question does not
block archiving.

## 1. Tests

- [ ] 1.1 Tag a test for each gh-shell scenario no test tags yet, adding
      the test where none checks the scenario's WHEN and THEN.
- [ ] 1.2 Archive the change, and in the same commit delete each
      `@scenario spec-check:` tag whose scenario this change moves to
      gh-shell, where the test already carries the gh-shell tag. Run
      spec-trace's `check`.
