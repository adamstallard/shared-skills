## 1. The checker

- [ ] 1.1 `scripts/spec_check.py`: read mechanism entries in each `.spec-check-kept` in a decision record's folder, whether or not the folder holds a record, and report the `kept` errors and checks the spec gives.
- [ ] 1.2 `records <change>` also lists each `.spec-check-kept` that sits beside a record it lists, or in the record folder of a capability the change touches when that folder has no record.
- [ ] 1.3 `sign` accepts a `Kept mechanism:` line in a report and leaves it out of the open count.
- [ ] 1.4 Tests in `scripts/test_spec_check.py`, each tagged with the scenario it checks.

## 2. The guidance

- [ ] 2.1 consistency-read.md: the reader reads the listed `.spec-check-kept` files, matches a mechanism to an entry as it does to a Constraint entry, and writes the `Kept mechanism:` line. The brief's layout gives that line's form.
- [ ] 2.2 SKILL.md, *Keeping a mechanism*: evidence leads to a Constraint entry, and a person's answer without evidence to a `.spec-check-kept` entry, whose form the section gives. Remove the sentence that says a mechanism kept without evidence gets no entry.
- [ ] 2.3 SKILL.md, *Merging past an open mechanism*: a kept mechanism needs no issue. In *Fixing*, the table of kinds, *Commit*, *Keeping a line the evolution check flags* and *Report*, describe mechanism entries wherever the text describes `.spec-check-kept` or kept mechanisms.
- [ ] 2.4 README.md: correct the passage on the open count, which says that a decision record entry tells reads to skip a mechanism a person kept. A mechanism kept on evidence goes in the decision record, and one a person kept without evidence goes in `.spec-check-kept`. Name both uses of `.spec-check-kept` where the README describes the file.
