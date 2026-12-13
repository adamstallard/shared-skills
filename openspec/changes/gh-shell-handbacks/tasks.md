The code already does what this change's requirements say: no task below
changes it. Where a test of one of this change's requirements fails, correct the
requirement: the code came first, and the spec describes it.

## 1. Tests

- [ ] 1.1 Tag a test for each gh-shell scenario no test tags yet, adding
      the test where none checks the scenario's WHEN and THEN.
- [ ] 1.2 Archive the change, and in the same commit delete each
      `@scenario spec-check:` tag whose scenario this change moves to
      gh-shell or renames. Each test holding such a tag already carries the
      gh-shell tag or the renamed scenario's tag beside it, added on this
      branch. Run spec-trace's `check`.
