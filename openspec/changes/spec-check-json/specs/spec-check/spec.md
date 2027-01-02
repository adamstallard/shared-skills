## ADDED Requirements

### Requirement: sign and records answer a program in JSON

With `--json`, `sign` and `records` SHALL print one JSON object on stdout
and nothing else there, because a program that reads text written for people
breaks on its wording. Any text for people SHALL go to stderr. When the
command line cannot be parsed, as with an unknown option or `--amended x`,
or when `records` cannot run, they SHALL instead exit 2 with nothing on
stdout.

#### Scenario: stdout holds only the object

- **WHEN** `sign --read subagent --json` runs while `cache`, a change with
  two errors, is staged
- **THEN** stdout is one JSON object, and the text about the errors is on
  stderr

#### Scenario: There is no object to print

- **WHEN** `sign --read subagent --json --amended x` runs, or `records --json gone` while no
  open change is named `gone`
- **THEN** it exits 2, prints nothing on stdout and says why on stderr

### Requirement: The JSON's version goes up when a reader could break

`spec_check.py --json-version` SHALL print the version of this JSON and exit
0, and each object's `version` SHALL hold the same number. It SHALL go up
when a field is removed or changes meaning, or when a field with a fixed set
of values gains one. A new field does not raise it, so a program ignores
fields it does not know.

#### Scenario: A program asks for the version

- **WHEN** a program runs `spec_check.py --json-version`
- **THEN** the script prints 1 and nothing else, and exits 0
- **AND** the objects of `sign --json` and `records --json` have the `version` 1

#### Scenario: Version 1 keeps its fields and values

- **WHEN** the version is 1
- **THEN** each command's object has every field these requirements name for
  it, and a field they list values for, such as `outcome` or the `kind` of a
  read, takes only those

### Requirement: sign --json gives one outcome

`outcome` SHALL be the first of these that holds:

1. `could-not-run`: something kept `sign` from finishing;
2. `no-trailer-needed`: nothing is staged under `openspec/`, and either no
   read is due or the call has `--read deferred`;
3. `reads-due`: with `--read subagent` or `self`, a change due a read has no
   report;
4. `report-refused`: `sign` refuses a report;
5. `errors`: a check found an error;
6. `signed`.

#### Scenario: Several things stop sign

- **WHEN** `cache` is due with no report and holds an error, and `other` has
  a refused report
- **THEN** the outcome is `reads-due`
- **AND** once `cache` has an accepted report, it is `report-refused`, and
  once `other` has one too, `errors`

#### Scenario: A commit needs no trailer

- **WHEN** nothing is staged under `openspec/` and nothing is due
- **THEN** the outcome is `no-trailer-needed`
- **AND** it is the same while `cache` is due, with `--read deferred`, and
  `reads` lists `cache`

### Requirement: sign --json exits with its outcome's code

With `--json`, `sign` SHALL exit 0 for `signed`, 1 for `no-trailer-needed`,
`report-refused` and `errors`, 2 for `could-not-run` and 3 for `reads-due`,
whatever code another requirement gives the same call without `--json`. The
two can differ, because with `--json` `sign` goes on after a missing or
refused report to find every error.

#### Scenario: Each outcome has its code

- **WHEN** calls with `--json` give each of the six outcomes
- **THEN** each exits with its outcome's code

#### Scenario: The base does not exist

- **WHEN** `cache` is due with no report, and `sign --read subagent --json`
  runs with a `--base` that names no commit
- **THEN** the outcome is `could-not-run`, `message` names the base, and
  `reads`, `reports` and `errors` are empty
- **AND** without `--json` the call exits 3, since it stops at the missing
  report

### Requirement: sign --json cannot run on options that make no sense

With `--json`, the outcome SHALL be `could-not-run` when `--amended` or
`--open` is below 0, when a `--report` is not `<name>=<file>` or repeats a
name, or when `--read deferred` comes with a report or a count above 0.

#### Scenario: Options that cannot be right

- **WHEN** `sign --json` runs with a count of -1, with `--report cache`, with
  two reports for `cache`, or with `--read deferred` and a report or a count
  of 1
- **THEN** the outcome is `could-not-run`, and `message` names the option

### Requirement: sign --json gives the trailer or the reason

With the outcome `signed`, `trailer` SHALL hold the whole `Spec-check:` line
and `value` the line's value. With `could-not-run`, `message` SHALL say why.
Each of the three SHALL be null with any other outcome.

#### Scenario: A signed result carries the trailer

- **WHEN** `sign --read deferred --json` runs with `cache` staged and no
  error in it
- **THEN** `value` is what `sign` prints after `Spec-check: ` without
  `--json`, `trailer` is that whole line, and `message` is null

### Requirement: sign --json lists due reads and errors unless it cannot run

`reads` SHALL list every change and decision record due a read, and `errors`
every error found, each with the fields an error has in `check --json`:
`path`, `line`, `severity`, `kind` and `message`. With `could-not-run`,
`reads` and `errors` SHALL both be empty, even when a read is due.

#### Scenario: Errors show beside a due read

- **WHEN** `cache` is due with no report and holds two errors
- **THEN** the outcome is `reads-due`, `errors` lists both errors, and
  `reads` lists `cache`, with the path `openspec/changes/cache`

#### Scenario: A signed result still lists a due record

- **WHEN** only `openspec/specs/cache/decisions.md` is due, and `sign --read
  subagent --json` runs with no `--report`
- **THEN** the outcome is `signed`, and `reads` lists that record

### Requirement: Each due read names what to read

Each entry of `reads` SHALL give:

- `kind`: `change` or `decision-record`;
- `name`: what `--report` calls it, which is a change's name or a record's
  path;
- `path`: its folder or file from the repository's root;
- `deleted`: whether the staged tree lacks it.

#### Scenario: A deleted record is due

- **WHEN** `openspec/spec-check.yaml` puts each decision record at
  `openspec/records/<capability>/why.md`, no open change touches `cache`,
  and the branch deletes `openspec/records/cache/why.md`
- **THEN** its entry has the kind `decision-record`, that path as its name
  and path, and `deleted` true

### Requirement: sign --json judges each report it is given

With `could-not-run`, `reports` SHALL be empty. With any other outcome, it
SHALL hold an entry for each `--report`, with its `name`, its `file` and its
`status`: `accepted`, `refused`, or `not-due` when nothing of that name is
due. `sign` does not read the file of a `not-due` report.

#### Scenario: A report is judged while another read is due

- **WHEN** `cache` and `other` are due, and only `cache` has a report, with
  a line outside the layout
- **THEN** the outcome is `reads-due`, and the report of `cache` is
  `refused`

#### Scenario: A record's report is judged too

- **WHEN** a decision record is due on its own, and `--report` gives a
  report under its path
- **THEN** its entry in `reports` is judged as a change's is

#### Scenario: Nothing of a report's name is due

- **WHEN** `--report gone=<file>` is given and nothing named `gone` is due
- **THEN** its entry has the status `not-due`, null `findings` and
  `unanswered`, and no effect on the outcome

### Requirement: sign --json says why it refuses a report

The `problems` of each entry in `reports` SHALL list every reason the report
is refused, and be empty for a report that is not. Each reason has a
`message` and a `kind`: `layout`, for a line that whoever runs `sign`
corrects; `form`, for a mechanism finding that only the subagent that wrote
the report can correct; or `file`, for a file that is empty or cannot be read.

#### Scenario: A report has two problems

- **WHEN** a report holds a line outside the layout, and a mechanism finding
  that names two findings
- **THEN** `problems` holds a `layout` problem that quotes the line and a
  `form` problem that names the mechanism finding

#### Scenario: A report's file is missing

- **WHEN** `--report cache=<file>` names a file that does not exist
- **THEN** the report is `refused`, with one `file` problem and null
  `findings` and `unanswered`
- **AND** an empty file also gives one `file` problem, but an empty
  `findings`, and every checklist item in `unanswered`

### Requirement: sign --json gives each report's findings

The `findings` of each entry in `reports` SHALL list the report's findings
and mechanism findings in its order, or be null when the report is not due
or its file cannot be read. Each has:

- `kind`: `finding` or `mechanism`;
- `number`: the number its heading gives it;
- `item`: the checklist number or `evidence` in its heading, as a string, or
  null for a mechanism finding;
- `text`: all its lines, unchanged.

#### Scenario: A finding is read whole

- **WHEN** a report holds `Finding 1 [4] …` with four indented lines under
  it, then a mechanism finding
- **THEN** `findings` holds both, and the first has the item `4` and all
  five lines as its `text`
- **AND** in an accepted report, every line that is in no `text` is blank or
  a `nothing found` line

### Requirement: sign --json names the checklist items a report leaves out

The `unanswered` of each entry in `reports` SHALL list the numbered items of
consistency-read.md's checklist that the report names in no finding and no
`nothing found` line, or be null when `findings` is.
A record's report answers only the items that section *A record read on its
own* gives.

#### Scenario: A record's report leaves an item out

- **WHEN** a record's report names items 14, 16 and 17
- **THEN** its `unanswered` holds 15 alone

### Requirement: sign accepts a report that leaves items out

`sign` SHALL NOT refuse a report because it says nothing of a checklist
item, so `unanswered` is how a caller learns that a read stopped half way.

#### Scenario: A read that stopped half way

- **WHEN** the report of `cache` names items 1 to 9 and nothing more
- **THEN** the report is `accepted`, and `unanswered` lists every later item

### Requirement: Names reach the JSON unchanged

Each `name` and `path` field that names a change or file of this repository
SHALL hold exactly the name in git's tree, never the escaped form that git
prints for some names.

#### Scenario: Git would escape a name

- **WHEN** `sign --read subagent --json` runs while a change due a read is
  named `a"b`
- **THEN** its entry in `reads` has exactly that name, and `errors` holds the
  `name` error for it

### Requirement: Text shows control characters in names escaped

Except in JSON, `check`, `sign`, `records` and `ci` SHALL print each control
character in the name of a change or file as an escape, such as `\n` for a
line break, because a raw one can alter the output around it. A line break
adds a line, and GitHub Actions runs a line that starts with `::` as a
command.

#### Scenario: A name holds a workflow command

- **WHEN** `ci` runs on a pull request whose unread change has a name with a
  line break, followed by `::warning::hello`
- **THEN** its output names the change, and no line starts with
  `::warning::hello`
- **AND** the same holds for `check`, `sign` and `records` when they print
  that name

### Requirement: sign refuses special characters in a name due a read

With `--read subagent` or `--read self`, `sign` SHALL report a `name` error,
at line 0 of its path, for each change or record due a read whose name holds
anything but the letters `a` to `z` and `A` to `Z`, the digits `0` to `9`,
`-`, `_`, `.` and `/`. A record's name is its path from the repository's
root.

#### Scenario: A name holds another character

- **WHEN** `sign --read subagent` runs with no `--report` while a change due
  a read is named `a=b`, `a,b`, `a b` or `café`, or has a line break in its
  name
- **THEN** `sign` prints a `name` error for it, then says that its report is
  missing, and exits 3
- **AND** once `a,b` has an accepted report, its `name` error still stops
  `sign` from signing
- **AND** a record due a read at `openspec/my records/cache/why.md` gets a
  `name` error too, for the space in its path

#### Scenario: A name holds only allowed characters

- **WHEN** the change `Add_cache-2.0` is due a read, has an accepted report
  and holds no error
- **THEN** `sign` signs, naming it

### Requirement: A deleted record with a refused name is not due

As an exception to *A record the branch edits is due on its own when no open
change touches its capability*, a decision record that the branch has deleted
SHALL NOT be due a read when its name holds a character that *sign refuses
special characters in a name due a read* does not allow. Renaming a record
deletes its old path, and if that path stayed due, `sign` would give its
`name` error again.

#### Scenario: Renaming a record clears its name error

- **WHEN** no open change touches `my cache` or `cache`, and a branch renames
  `openspec/specs/my cache/decisions.md` to
  `openspec/specs/cache/decisions.md`
- **THEN** only the new path is due a read, and `sign --read subagent` signs
  with no `--report`, naming it

### Requirement: records --json gives each file with its reason

`records --json` SHALL give, in `records`, each file that `records` lists,
in the same order: its `path`; in `why`, the reason that `records` gives for
listing it; and `store`, the id of the referenced store that holds it, or
null for a file of this repository.

#### Scenario: A change touches one record

- **WHEN** `cache` touches one capability with a decision record, and no
  store is referenced
- **THEN** `records` has one entry, with that record's path, the reason and
  a null `store`, and `incomplete` is empty
- **AND** for a change with no record, `records` is empty

#### Scenario: A store's file names its store

- **WHEN** the store `platform` is referenced and holds a spec
- **THEN** the spec's entry has its absolute path and the store `platform`

### Requirement: records --json says what may be missing from its list

`incomplete` SHALL hold a message for people about each of these that left
files out of `records`, and be empty when none did:

- a referenced store that cannot be read;
- when a store is referenced, an OpenSpec that is missing or too old, or
  whose `openspec doctor` fails, because without it no store is read;
- a missing merge base with the base branch, since then `records` cannot
  tell which files the branch changed, and lists no record because its
  *Paths* line names one of them.

#### Scenario: A store cannot be read

- **WHEN** the store `platform` is referenced and not registered
- **THEN** `incomplete` holds one message, which names `platform`
- **AND** with no OpenSpec on PATH, with one that is too old, or when
  `openspec doctor` fails, the only message is instead one that says so

#### Scenario: No merge base

- **WHEN** the branch shares no commit with its base branch
- **THEN** `incomplete` holds one message, which names the base branch

## MODIFIED Requirements

### Requirement: sign checks the form of each mechanism finding

`sign`, which prints a commit's `Spec-check:` value, SHALL take the
report of each change due a read as `--report <change>=<file>` with
`--read subagent` or `--read self`, and need none for a record due on its
own. Lacking a change's report, it SHALL sign nothing, name the change and
exit 3. It SHALL refuse, exiting 1, a mechanism finding that lacks a part,
names fewer than 3 findings, or names a finding its report does not hold, and
SHALL NOT judge the grouping.

#### Scenario: A mechanism finding that breaks the form is refused

- **WHEN** a report's mechanism finding names findings 2, 5 and 9, and the
  report holds findings 1 to 8
- **THEN** sign signs nothing, names that mechanism finding and finding 9,
  and exits 1
- **AND** sign refuses the same way a mechanism finding with no cause, or
  one naming two findings

#### Scenario: A read signed without its report is refused

- **WHEN** `sign --read subagent`, or `sign --read self`, runs while the
  change `cache` is due a read, with no `--report`
- **THEN** sign signs nothing, names `cache`, and exits 3

#### Scenario: A record read on its own needs no report

- **WHEN** `sign --read subagent` runs with no `--report` while only
  `openspec/specs/cache/decisions.md` is due
- **THEN** it signs, naming that record
