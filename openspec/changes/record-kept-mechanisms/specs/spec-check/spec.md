## ADDED Requirements

### Requirement: A mechanism a person keeps goes in .spec-check-kept

When a person who was asked keeps a mechanism, and no evidence supports
keeping it, the agent SHALL add an entry for it to the `.spec-check-kept`
file in the decision record's folder of each capability in this repository
that holds one of the mechanism's requirements. It SHALL add no Constraint
entry, since a decision record holds only evidence.

#### Scenario: A person keeps a mechanism without evidence

- **WHEN** a person is asked about the retry policy mechanism of an open
  change to the capability `cache`, and keeps it, giving a reason but no
  failure, measurement or outside fact
- **THEN** the agent adds an entry to `openspec/specs/cache/.spec-check-kept`
  and none to `openspec/specs/cache/decisions.md`
- **AND** it creates that folder and file when `cache` has neither

### Requirement: A kept mechanism's entry has one form

An entry that keeps a mechanism SHALL be one line of the form `mechanism:
<name>; <kinds of finding>; «<title>», «<title>» kept (asked): <date>,
<link>`. The agent describes in its own words what the mechanism's findings
are about. The titles are those of all its requirements in this repository,
whichever capability holds them. The date, written `YYYY-MM-DD`, is when the
person answered, and the link leads to where the answer is recorded.

#### Scenario: An entry in the form draws no finding

- **WHEN** `openspec/specs/cache/.spec-check-kept` holds `mechanism: retry
  policy; gaps in the retry limits; «Retries back off», «Retries stop at
  five» kept (asked): 2026-12-23, https://example.com/answers/retry`, on one
  line, and both titles are requirements in force
- **THEN** `check specs` reports no `kept` finding

### Requirement: A wrong mechanism entry is a kept error

`check` and `sign` SHALL report a `kept` error for a mechanism entry that is
not in its form, lacks `(asked)` (the agent's statement that a person
answered), or has the name of an earlier entry in its file. They SHALL also
report one for a mechanism entry in a change's own `.spec-check-kept`,
because `openspec archive` moves that file to where no read looks. When
`sign` refuses for such an error, its message SHALL quote the entry whole.

#### Scenario: A wrong mechanism entry blocks the commit

- **WHEN** a commit stages a mechanism entry without `(asked)`
- **THEN** `sign` signs nothing and quotes the entry
- **AND** it does the same for an entry with no link, a second entry named
  `retry policy` in one file, and an entry in
  `openspec/changes/<change>/.spec-check-kept`

### Requirement: A mechanism entry lapses once a quoted requirement is gone

A mechanism entry SHALL keep nothing when it quotes a title that no
requirement has in the specs in force, in an open change, or in a change that
the checked change builds on. spec-check SHALL then report no error for the
entry, even when it lacks `(asked)`, but a `kept` finding that does not block
a commit. The finding's message says to write the new title if the
requirement was renamed, and otherwise to remove the entry.

#### Scenario: An entry whose requirement was removed keeps nothing

- **WHEN** the entry for the retry policy quotes *Retries stop at five*,
  which an archived change removed, and a read groups three findings under
  the retry policy
- **THEN** `check` reports a `kept` finding of severity `check` on the entry,
  and the read reports a mechanism finding for the retry policy

### Requirement: A read lists a kept mechanism instead of reporting it

When a read groups 3 or more findings under a kept mechanism, all of kinds
that the entry keeping it names, its report SHALL hold a line `Kept mechanism: <name>; findings
<numbers>` in place of a mechanism finding. `sign` SHALL NOT count that
mechanism as open. It SHALL refuse the line, as it does a mechanism finding,
when it names fewer than 3 findings or one the report lacks.

#### Scenario: A kept mechanism is listed and not counted as open

- **WHEN** a read's only findings are 1, 2 and 3, all on retry limits, and it
  groups them under a retry policy kept for findings on its retry limits
- **THEN** its report holds `Kept mechanism: retry policy; findings 1, 2, 3`
- **AND** the value `sign` prints with `--amended 3 --open 0` ends `3
  amended, 0 open`
- **AND** `sign` signs nothing when the line names finding 4 instead of 3

### Requirement: A record folder's .spec-check-kept is part of the record

spec-check SHALL treat the `.spec-check-kept` in a decision record's folder
as part of that record, even when the folder holds no `decisions.md`.
`records` SHALL list it for the consistency read, and an edit to it SHALL
make the same read due as an edit to the record. The `evolution` check SHALL
NOT read it, since an entry has to say when a person answered.

#### Scenario: An entry added after the read makes the change due

- **WHEN** a commit records a read of a change to `cache`, and a later commit
  only adds an entry to `openspec/specs/cache/.spec-check-kept`
- **THEN** the change is due, and `records` lists that file for its read
- **AND** both hold when `openspec/specs/cache/` has no `decisions.md`

#### Scenario: An entry's own words are not checked for history

- **WHEN** a mechanism entry in `openspec/specs/cache/.spec-check-kept` holds
  words that would be an `evolution` error in the record beside it
- **THEN** `check` reports no `evolution` error for the entry

### Requirement: A kept mechanism needs no tracking issue

As an exception to *An agent that merges past an open mechanism tracks it in
an issue*, an agent SHALL file no `spec-mechanism` issue for a mechanism that
an entry in the merged tree keeps, even when the last read reported it before
the entry was added.

#### Scenario: A mechanism kept after the last read gets no issue

- **WHEN** the last read reports the retry policy mechanism, a person then
  keeps it, the commit that records the read also adds the entry, and an
  agent merges the pull request with no further read
- **THEN** the agent files no issue for the retry policy

## RENAMED Requirements

- FROM: `### Requirement: A kept mechanism is recorded in its capabilities' decision records`
- TO: `### Requirement: A mechanism kept on evidence goes in the decision records`

## MODIFIED Requirements

### Requirement: A kept mechanism is reported again only for a new kind of finding

A read SHALL NOT report a mechanism kept by a decision record's
Constraint entry (an entry whose *Holds while* is `no read finds a new
kind of finding in it`) or by a `.spec-check-kept` entry, unless at least one
of the 3 or more findings the read groups under it is of a kind the entry
does not name, as the consistency reader judges. Then it SHALL report it,
saying what is new. A `spec-mechanism` GitHub issue is no such entry.

#### Scenario: A kept mechanism is reported again only for what is new

- **WHEN** the entry for a kept retry policy names findings on its retry
  limits, and a read finds three problems with those limits
- **THEN** the read reports no mechanism finding for the retry policy
- **AND** when a read finds two problems with the limits and one with how
  retries back off, it reports a mechanism finding naming the backoff as
  new
- **AND** when a read groups three findings under a retry policy with no
  such entry, it reports the mechanism whether or not an open
  `spec-mechanism` GitHub issue names it

### Requirement: A mechanism finding stays open until a read no longer reports it

`sign` SHALL count each mechanism finding in a report as open, adding
them to the number of design.md's open questions it is given with
`--open`. Fixing its findings SHALL NOT end that count; a later read
that no longer reports the mechanism ends the count, after its
requirements are restructured or an entry keeps the mechanism: a Constraint
entry with evidence, or a `.spec-check-kept` entry.

#### Scenario: Amending a mechanism's findings leaves it open

- **WHEN** the agent amends each of the three findings that the
  report's one mechanism finding explains, leaves the mechanism in
  place, and signs with `--amended 3 --open 0`
- **THEN** the value ends `3 amended, 1 open (1 mechanism)`
- **AND** when a later read reports no mechanism finding, and design.md
  lists no open question, the `Spec-check:` value of that read's commit
  ends `0 open`

### Requirement: sign refuses a report line outside the layout and says how to fix it

`sign` SHALL sign nothing and exit 1 when a report strays from
consistency-read.md's layout: a line of no kind the layout has; a mechanism finding's heading or labelled part in
another form; or its `Findings:` part holding more than finding numbers.
For each such line it SHALL name the report's file and the line's
number, quote the line, say how to fix it, and show the whole layout.
The agent running `sign` fixes these lines itself, with no new read.

#### Scenario: sign refuses a bolded part label and says how to write the part

- **WHEN** a report's mechanism finding writes its `Cause:` part as
  `**Cause:** each kind of record has its own retry rule`
- **THEN** sign signs nothing, exits 1, names the report's file and that
  line's number, quotes the line, says to write each part as `<Label>:
  <text>`, and shows the whole layout
