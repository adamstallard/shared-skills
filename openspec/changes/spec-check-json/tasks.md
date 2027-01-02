## 1. The script

- [ ] 1.1 `scripts/spec_check.py`: `sign --json`, `records --json` and `--json-version`, built from the data the commands already hold. Without `--json`, both commands keep their text and exit codes, except for the new `name` error and for the names in 1.2.
- [ ] 1.2 Read every list of paths from git with `-z`, since git escapes some names without it. The commands then get such a name's real form, and `sign` no longer skips a change that has one. JSON gives that form as it is. Text gives it with each control character escaped, since a line break in a name could otherwise add a line to the output of `ci` that GitHub Actions runs as a command.
- [ ] 1.3 Tests in `scripts/test_sign_json.py`, each tagged with the scenario it checks. One test compares the script's JSON with a list of version 1's fields and fixed sets of values. It fails when a field is removed, or when a set gains a value. Another compares the checklist numbers the script expects with those in consistency-read.md.

## 2. The docs

- [ ] 2.1 README.md: a section *JSON for programs*, the one place that describes every field, with an example. It also says that `unanswered` leaves out the evidence step, the part of a consistency read that checks the links in decision records, since that step has no checklist number. The script's docstring, the `--json` help and SKILL.md point to it.
- [ ] 2.2 SKILL.md: say that `sign` takes a report for a record due on its own but needs none, where it now says to give none, and list the `name` error among the kinds.
