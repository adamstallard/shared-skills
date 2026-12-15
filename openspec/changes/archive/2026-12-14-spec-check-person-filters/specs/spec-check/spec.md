## ADDED Requirements

### Requirement: A finding for a person goes through the inquisitor's filters

A consistency-read finding whose *Who decides* is a person SHALL go to
the inquisitor as a question, through all four of its filters, naming no
skill in the question's `requires` field (which would skip filters 2 and
4). Only a question the filters leave open SHALL go into design.md's
Open Questions and be asked of a person; one a filter stops SHALL be
handled as that filter says.

#### Scenario: A recorded answer settles a finding for a person

- **WHEN** a read's finding names a person to decide whether retries back
  off, and a recorded answer says they back off exponentially
- **THEN** the agent amends the spec to that answer, adds no Open
  Question, and asks no one

#### Scenario: A finding the filters leave open reaches a person

- **WHEN** the filters give such a finding an `ask` verdict
- **THEN** it goes into design.md's Open Questions and is asked through
  the inquisitor, with no `requires` field

### Requirement: A mechanism stays open unless evidence keeps it

Without a failure, a measurement or an outside fact supporting its
keep, a mechanism SHALL stay open, and a person's answer alone SHALL NOT
keep it. The agent SHALL merge the change's pull request with it open
only after asking a person through the inquisitor, naming spec-check in
the question's `requires` field so that only a person answers. Building
the simpler structure a mechanism finding proposes SHALL need no
question.

#### Scenario: Merging with a mechanism open needs a person

- **WHEN** a read reports the retry policy mechanism of the change
  `cache`, and nothing but the agent's reasoning supports keeping it
- **THEN** the agent writes no Constraint entry, and merges with the
  mechanism open only after asking a person through the inquisitor,
  naming spec-check in `requires`
- **AND** an agent that builds the simpler structure the mechanism
  finding proposes instead asks no one

#### Scenario: A person's answer alone keeps no mechanism

- **WHEN** a person, asked whether to merge with the retry policy
  mechanism open, says to keep it, and nothing but their answer supports
  the reason
- **THEN** the agent adds no entry and tells the person why, and the next
  read reports the retry policy again

## MODIFIED Requirements

### Requirement: A kept mechanism is recorded in its capabilities' decision records

When a failure, a measurement or an outside fact supports keeping a
mechanism, the agent SHALL keep it, asking no one, by adding a
Constraint entry in SKILL.md's form to the record of each capability
whose spec or delta spec holds one of its requirements. The entry's
title SHALL name the mechanism, the mechanism's requirements and the
kinds of finding the mechanism draws; *Because*, why it stays;
*Evidence*, a link to that support; *Holds while*, `no read finds a new
kind of finding in it`.

#### Scenario: A kept mechanism is recorded

- **WHEN** a measurement supports keeping the retry policy mechanism of
  the change `cache`
- **THEN** the agent, asking no one, adds a Constraint entry naming the
  retry policy and its requirements to the record of each capability
  holding one of them, linking the measurement

### Requirement: A mechanism finding stays open until a read no longer reports it

`sign`, which prints a commit's `Spec-check:` value, SHALL count each
mechanism finding in a report as open, adding them to the `--open` count
of design.md's open questions: with `--open 1` and two mechanism
findings, the value ends `3 open (2 mechanisms)`. Fixing its findings
SHALL NOT close a mechanism finding; only a later read that no longer
reports it does, after its requirements are restructured or a Constraint
entry with evidence keeps it.

#### Scenario: Amending a mechanism's findings leaves it open

- **WHEN** the author amends each finding that the report's one
  mechanism finding explains, leaves the mechanism in place, and signs with `--amended 3
  --open 0`
- **THEN** the value ends `3 amended, 1 open (1 mechanism)`
- **AND** when a later read reports nothing open, the `Spec-check:`
  value of that read's commit ends `0 open`

## REMOVED Requirements

### Requirement: Only a person keeps a mechanism

**Reason**: Evidence, not a person's answer, keeps a mechanism; a person
is asked only to merge with one open.

**Migration**: see *A mechanism stays open unless evidence keeps it*.

### Requirement: A kept mechanism's entry needs evidence beyond the person's answer

**Reason**: Folded into *A mechanism stays open unless evidence keeps it*.

**Migration**: none.
