## Purpose

spec-check checks an OpenSpec change for correctness and consistency before a
person reviews it, so the reviewer judges only whether its rules are right.

## ADDED Requirements

### Requirement: spec-check reads each store the repository references

A store is a standalone OpenSpec root that a repository lists under
`references:` in `openspec/config.yaml`. spec-check SHALL read each such
store from the folder OpenSpec reports as its root on this machine, as the
files stand, fetching nothing.

#### Scenario: A registered store is read where it is registered

- **WHEN** `references:` lists `platform`, and `platform` is registered on
  this machine at `/work/platform`
- **THEN** spec-check reads the specs and decision records under
  `/work/platform` as they stand, and fetches nothing

### Requirement: spec-check reports each store it cannot read

A store spec-check cannot read SHALL get a `check` finding that names it,
says that `spec_check.py records` and the check of deltas for a store's
capability skipped it, and quotes `openspec doctor`'s reason and fix, such
as `openspec store register` for an unregistered store. When doctor lists
no references, one `check` SHALL cover every store. Without OpenSpec
1.16.1 or later, spec-check SHALL skip every store and add no finding:
other checks report the missing CLI.

#### Scenario: An unregistered store is reported, not failed

- **WHEN** `references:` lists `platform`, and `platform` is not registered
  on this machine
- **THEN** spec-check reports a `check` finding that names `platform`,
  says that `records` and the store delta check skipped it, and gives the
  `openspec store register` command, and it exits 0 when no other error is
  found

#### Scenario: A registered store that OpenSpec cannot use is reported

- **WHEN** `references:` lists `platform`, and `platform` is registered on
  this machine at a folder that has since moved
- **THEN** spec-check reports a `check` finding that names `platform`,
  says what it skipped, and quotes `openspec doctor`'s reason, and it exits
  0 when no other error is found

### Requirement: A store's decision records are not checked

spec-check SHALL list a store's decision records for the consistency read
but SHALL NOT check their form, neither their Rationale titles nor their
evidence, because only a change in the store can fix them, and spec-check
run in the store's repository checks them there.

#### Scenario: A store's record entry with a stray title and no evidence passes

- **WHEN** a decision record in the referenced store `platform` has a
  Rationale entry whose title names none of `platform`'s requirements and
  that has no Evidence line
- **THEN** spec-check reports no finding about that entry

### Requirement: The consistency read covers each referenced store

`spec_check.py records <change>` SHALL list, for each store spec-check can
read, the absolute path of each spec in the store and of each decision record at
the store's `openspec/specs/<capability>/decisions.md`, spec-check's default
record path. It uses that path whatever the store's own
`openspec/spec-check.yaml` says, so records a store keeps elsewhere are not
listed.

#### Scenario: records lists a store's specs and records

- **WHEN** `references:` lists `platform`, whose root holds
  `openspec/specs/billing/spec.md` and `openspec/specs/billing/decisions.md`
- **THEN** `records <change>` lists both files by their absolute paths

### Requirement: A delta for a capability only a referenced store holds is reported

When a change has a delta for a capability that has no spec in the
repository but has one in a store the repository references, spec-check
SHALL report a MODIFIED, RENAMED or REMOVED delta as an error, and an
ADDED delta as a `check`, since an ADDED delta creates the repository's
own spec of that name, which may be meant. Each finding SHALL name the
store and suggest `openspec new change <name> --store <store>`, the
command that makes a change in the store's own root.

#### Scenario: A MODIFIED, RENAMED or REMOVED delta for a store's capability fails

- **WHEN** a change modifies, renames or removes a requirement of `billing`,
  the repository has no `billing` spec, and the referenced store
  `platform` has one
- **THEN** spec-check reports an error naming `platform` and suggesting
  `openspec new change <name> --store platform`

#### Scenario: An ADDED delta for a store's capability is a check

- **WHEN** a change adds a requirement to `billing`, the repository has no
  `billing` spec, and the referenced store `platform` has one
- **THEN** spec-check reports a `check` naming `platform` and suggesting
  `openspec new change <name> --store platform`, and no error
