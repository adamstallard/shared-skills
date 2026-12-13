## 1. The consistency read

- [ ] 1.1 consistency-read.md: a last step, in a change's read, that
      groups the checklist findings by mechanism, as the reader judges,
      and reports a mechanism finding for each mechanism behind 3 or more
      findings, in a fixed form that `sign` can read (spec-check spec:
      *The consistency read of a change ends with mechanism findings*)

## 2. The skill

- [ ] 2.1 SKILL.md: save each read's report and pass it to `sign` with
      `--report <change>=<file>`; a mechanism finding stays open while its
      findings are amended; ask whether to keep a mechanism through the
      inquisitor, as a question spec-check requires a person to decide,
      and pass `--kept-mechanism` for one a person kept; the skill's final
      report to its caller names each mechanism finding. Two passages run
      `sign --read subagent` with no `--report`: one to see what is due,
      one before a hand-back in conversation. Both read exit 3 as a read
      due (spec-check spec: *A
      mechanism finding stays open until its structure changes or a
      person keeps the mechanism*)

## 3. sign

- [ ] 3.1 spec_check.py `sign --report <change>=<file>`: exit 3 when a due
      change has no report, and check each mechanism finding's form
      (spec-check spec: *sign checks the form of each mechanism finding*)
- [ ] 3.2 Count mechanism findings as open in the value, and
      `--kept-mechanism <change>:<number>` (spec-check spec: *A mechanism
      finding stays open until its structure changes or a person keeps the
      mechanism*)
- [ ] 3.3 Update the module docstring and the README's trailer example

## 4. Tests

- [ ] 4.1 Each test names the scenario it checks with an
      `@scenario spec-check: <Scenario name>` tag (spec-trace skill)

## 5. Archive

- [ ] 5.1 Archive with `openspec archive`, which writes the requirements
      into openspec/specs/spec-check/spec.md
