## 1. The script

- [x] 1.1 `scripts/spec_check.py`: `sign --json`, `records --json` and `--json-version`, built from the data the commands already hold. Without `--json`, and apart from what task 1.2 changes, both commands keep their text and exit codes, with three exceptions: the new `name` error is added, a deleted record with a refused name is no longer due a read, and a name that git escapes is printed as the spec's *Text shows control characters in names escaped* says.
- [x] 1.2 Read every list of paths from git with `-z`, since git escapes some names without it. The commands then get such a name's real form, and `sign` no longer skips a change whose name git escapes.
- [x] 1.3 Tests in `scripts/test_sign_json.py`, each tagged with the scenario it checks. One test compares the script's JSON with a list of version 1's fields and fixed sets of values. It fails when a field is removed, or when a set gains a value. Another compares the checklist numbers the script expects with those in consistency-read.md.
- [x] 1.4 `check` follows *Text shows control characters in names escaped*, and `check --json` keeps names exact.

## 2. The docs

- [x] 2.1 README.md: a section *JSON for programs*, the one place that describes every field, with an example. It also says that `unanswered` leaves out the evidence step, the part of a consistency read that checks the links in decision records, since that step has no checklist number. The script's docstring, the `--json` help and SKILL.md point to it.
- [x] 2.2 SKILL.md: say that `sign` takes a report for a record due on its own but needs none, and list the `name` error among the kinds.
