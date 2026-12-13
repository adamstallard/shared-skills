In this change's `specs/spec-check/spec.md`, the requirements from
*The consistency read runs once per review round* to the end of the file
describe behavior the code already has. They moved into this change from
spec-check's DECISIONS.md (issue #57). Don't reimplement them: no task
below builds them.
Where a test of one fails, whether new or existing, the spec is more
likely wrong than the code: correct the requirement, and list the
correction when you hand back your work.

## 1. The consistency read

- [x] 1.1 consistency-read.md: a last step, in a change's read, that
      groups the checklist findings by mechanism, as the reader judges,
      and reports a mechanism finding for each mechanism behind 3 or more
      findings, with the parts the first requirement cited below lists, in a form `sign`
      can parse; a mechanism a decision record's entry says was kept gets
      a mechanism finding only for a kind of finding that entry does not
      name (spec-check spec: *The consistency read of a change ends with mechanism findings*; *A kept
      mechanism is reported again only for a new kind of finding*)

## 2. The skill

- [x] 2.1 SKILL.md: save each read's report and pass it to `sign` with
      `--report <change>=<file>`; a mechanism finding stays open while its
      findings are amended; ask whether to keep a mechanism through the
      inquisitor, naming spec-check in the question's `requires` field;
      for a mechanism a person kept, when evidence supports it, add the
      Constraint entry that the requirement *A kept mechanism is recorded
      in its capabilities' decision records* describes. Two passages run `sign --read
      subagent` with no `--report`: one to see what is due, one before a
      hand-back in conversation. Both treat exit 3 as meaning a read is
      due, not as an error (spec-check spec: *sign checks the form of each
      mechanism finding*; *A mechanism finding stays open until its
      structure changes or a person keeps the mechanism*; *A kept
      mechanism is recorded in its capabilities' decision records*; *A
      kept mechanism's entry needs evidence beyond the person's answer*)

## 3. sign

- [x] 3.1 spec_check.py `sign --report <change>=<file>`: exit 3 when a change
      due a read has no report, check each mechanism finding's form, and
      refuse a report line outside consistency-read.md's layout
      (spec-check spec: *sign checks the form of each mechanism
      finding*; *sign refuses a report line outside the layout and says
      how to fix it*)
- [x] 3.2 Count mechanism findings as open in the value, and carry the
      last reads' open counts onto a value with no read of its own
      (spec-check spec: *A mechanism finding stays open until its
      structure changes or a person keeps the mechanism*; *A value with no
      read of its own carries the last reads' open counts*)
- [x] 3.3 Update the module docstring and the README's trailer example

## 4. Tests

- [x] 4.1 Each test names the scenario it checks with an
      `@scenario spec-check: <Scenario name>` tag (spec-trace skill)
- [x] 4.2 Tag the existing tests of the round, due-change and hand-back
      rules with the scenarios of the requirements from *The consistency
      read runs once per review round* to the end of this change's
      spec.md, and add a test for each such scenario no existing test
      checks

## 5. Archive

- [ ] 5.1 Archive with `openspec archive`, which writes the requirements
      into openspec/specs/spec-check/spec.md
