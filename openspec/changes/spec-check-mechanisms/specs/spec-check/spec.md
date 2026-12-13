## ADDED Requirements

### Requirement: The consistency read of a change ends with mechanism findings

Each consistency read of a change SHALL end by grouping its checklist
findings by mechanism: a set of requirements, under any titles, that
serve one purpose, as the reader judges. For each mechanism behind 3 or
more findings, the read SHALL report a mechanism finding giving the
requirements it spans, the findings it explains by number, their cause,
a simpler structure that removes the whole class, and what that structure
gives up.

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

Each mechanism finding in a report SHALL count as open in the value,
added to `--open` and shown as a count, as in `3 amended, 3 open (2
mechanisms)`, unless passed as `--kept-mechanism <change>:<number>`
because a person chose to keep the mechanism. The inquisitor SHALL put
that choice to a person. Amending the findings it explains SHALL NOT
close it; a later read that no longer reports it does.

#### Scenario: Amending a mechanism's findings leaves it open

- **WHEN** the author amends each finding a report's one mechanism finding
  explains, leaves the mechanism in place, and signs with `--amended 3
  --open 0`
- **THEN** the value ends `3 amended, 1 open (1 mechanism)`

#### Scenario: A mechanism a person kept is not counted open

- **WHEN** a person chose, through the inquisitor, to keep the mechanism
  of mechanism finding 1 in the report for `cache`, and sign runs with
  `--kept-mechanism cache:1 --open 0`
- **THEN** the value ends `0 open, 1 mechanism kept`
