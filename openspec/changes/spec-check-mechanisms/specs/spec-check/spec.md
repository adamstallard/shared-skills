## ADDED Requirements

### Requirement: The consistency read of a change ends with mechanism findings

Each consistency read of a change SHALL end by grouping its findings by
mechanism: requirements, under any titles, that serve one purpose, as
the reader judges. For each mechanism behind 3 or more findings, unless
kept, the read SHALL report a mechanism finding, numbered apart from the
others, giving the mechanism's requirements, the findings it explains by
number, the cause they share, a simpler structure without that cause,
and what that structure gives up.

#### Scenario: Three findings on one mechanism get a mechanism finding

- **WHEN** a read finds three problems in requirements with different
  titles that all serve one retry policy
- **THEN** the read ends with a mechanism finding naming those
  requirements and the three findings, with their cause and a simpler
  structure and what it gives up
- **AND** a mechanism behind two findings gets no mechanism finding

### Requirement: sign checks the form of each mechanism finding

`sign`, which prints a commit's `Spec-check:` value, SHALL take the
report of each change due a read, as `--report <change>=<file>`, when run
with `--read subagent` or `--read self`. When a due change has no report,
it SHALL sign nothing, name the change and exit 3. It SHALL refuse, exiting 1, a mechanism finding
that lacks a part, names fewer than 3 findings, or names a finding its
report does not hold, and SHALL NOT judge the grouping.

#### Scenario: A mechanism finding that breaks the form is refused

- **WHEN** a report's mechanism finding names findings 2, 5 and 9, and the
  report holds findings 1 to 8
- **THEN** sign signs nothing, names that mechanism finding and finding 9,
  and exits 1
- **AND** sign refuses the same way a mechanism finding with no cause, or
  one naming two findings

#### Scenario: A read signed without its report is refused

- **WHEN** `sign --read subagent` runs while the change `cache` is due a
  read, with no `--report`
- **THEN** sign signs nothing, names `cache`, and exits 3

### Requirement: A mechanism finding stays open until its structure changes or a person keeps the mechanism

`sign` SHALL count each mechanism finding in a report as open, added to
`--open` and shown as in `3 amended, 3 open (2 mechanisms)`. Amending its
findings SHALL NOT close it. It closes when a later read no longer
reports it, as after the structure changes, or when the author passes
`--kept-mechanism <change>:<number>`, its number in that change's report,
in the round a person chose to keep the mechanism. Later reads then leave
it out.

#### Scenario: Amending a mechanism's findings leaves it open

- **WHEN** the author amends each finding a report's one mechanism finding
  explains, leaves the mechanism in place, and signs with `--amended 3
  --open 0`
- **THEN** the value ends `3 amended, 1 open (1 mechanism)`

#### Scenario: A mechanism a person kept is not counted open

- **WHEN** a person, asked through the inquisitor, chose to keep the
  mechanism of the first mechanism finding in the report for `cache`, and
  sign runs with `--kept-mechanism cache:1 --open 0`
- **THEN** the value ends `0 open, 1 mechanism kept`

### Requirement: A kept mechanism is recorded in its capabilities' decision records

When a person keeps a mechanism, the author SHALL add, in that round's
commit, a Rejected entry for the simpler structure to the decision record
of each capability holding one of its requirements. The entry SHALL name
the mechanism, its requirements and the kinds of finding it draws, give
a reason a later reader can check for keeping it, and link the
inquisitor's record of the question, which states the mechanism finding,
and of the answer. Without that record, the mechanism is not kept.

#### Scenario: A kept mechanism is recorded

- **WHEN** a person, asked through the inquisitor, chose to keep the
  mechanism of the first mechanism finding in the report for `cache`
- **THEN** the round's commit adds a Rejected entry for its simpler
  structure to the record of each capability holding one of its
  requirements, linking the recorded question and answer

### Requirement: A kept mechanism is reported again only for a new kind of finding

A read SHALL report a mechanism that a decision record's entry says a
person kept only when, of its 3 or more findings, one is of a kind the
entry does not name, and that mechanism finding SHALL say what is new.

#### Scenario: A kept mechanism is reported again only for what is new

- **WHEN** the entry for a kept retry policy names findings on its retry
  limits, and a read finds three problems with those limits
- **THEN** the read reports no mechanism finding for the retry policy
- **AND** when a read finds two problems with the limits and one with how
  retries back off, it reports a mechanism finding naming the backoff as
  new
