## 1. The consistency read

- [ ] 1.1 consistency-read.md: a last step, in a change's read, that
      groups the checklist findings by mechanism, as the reader judges,
      and reports a mechanism finding for each mechanism behind 3 or more
      findings, with the parts that requirement lists, in a form `sign`
      can parse; a mechanism a decision record's entry says was kept gets
      a mechanism finding only for a kind of finding that entry does not
      name (spec-check spec: *The
      consistency read of a change ends with mechanism findings*; *A kept
      mechanism is reported again only for a new kind of finding*)

## 2. The skill

- [ ] 2.1 SKILL.md: save each read's report and pass it to `sign` with
      `--report <change>=<file>`; a mechanism finding stays open while its
      findings are amended; ask whether to keep a mechanism through the
      inquisitor, naming spec-check in the question's `requires` field;
      for one a person kept, add the Rejected entry to the record of each
      capability holding one of its requirements, and, in the round the
      person answered, pass `--kept-mechanism` with the link to the
      recorded answer; the skill's final report to its caller names each
      mechanism finding, open or kept. Two passages run `sign --read
      subagent` with no `--report`: one to see what is due, one before a
      hand-back in conversation. Both treat exit 3 as meaning a read is
      due, not as an error (spec-check spec: *sign checks the form of each
      mechanism finding*; *A mechanism finding stays open until its
      structure changes or a person keeps the mechanism*; *A kept
      mechanism is recorded in its capabilities' decision records*)

## 3. sign

- [ ] 3.1 spec_check.py `sign --report <change>=<file>`: exit 3 when a due
      change has no report, and check each mechanism finding's form
      (spec-check spec: *sign checks the form of each mechanism finding*)
- [ ] 3.2 Count mechanism findings as open in the value; add
      `--kept-mechanism <change>:<number>=<link>`, refused with no link,
      or when the linked answer file does not exist (spec-check spec: *A mechanism finding
      stays open until its structure changes or a person keeps the
      mechanism*; *sign keeps a mechanism only with a link to its recorded
      answer*)
- [ ] 3.3 Update the module docstring and the README's trailer example

## 4. Tests

- [ ] 4.1 Each test names the scenario it checks with an
      `@scenario spec-check: <Scenario name>` tag (spec-trace skill)
- [ ] 4.2 Tag the existing tests of the round, due-change and hand-back
      rules with the scenarios of the requirements from *The consistency
      read runs once per review round* to the end of this change's
      spec.md, and add a test for each such scenario no existing test
      checks

## 5. Archive

- [ ] 5.1 Archive with `openspec archive`, which writes the requirements
      into openspec/specs/spec-check/spec.md
