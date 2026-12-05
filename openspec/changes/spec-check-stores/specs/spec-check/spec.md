## Purpose

spec-check checks an OpenSpec change for correctness and consistency before a
person reviews it, so the reviewer judges only whether its rules are right.

## ADDED Requirements

### Requirement: spec-check reads each store the repository references

A store is a standalone OpenSpec root that a repository lists under
`references:` in `openspec/config.yaml`. spec-check SHALL read each such
store from the folder OpenSpec reports as its root on this machine, as the
files stand, fetching nothing. An unregistered store SHALL get a `check`
finding that names it, says the delta check and `records` skipped it, and
gives the `openspec store register` command that `openspec doctor`
suggests.

#### Scenario: A registered store is read where it is registered

- **WHEN** `references:` lists `platform`, and `platform` is registered on
  this machine at `/work/platform`
- **THEN** spec-check reads the specs and decision records under
  `/work/platform`

#### Scenario: An unregistered store is reported, not failed

- **WHEN** `references:` lists `platform`, and `platform` is not registered
  on this machine
- **THEN** spec-check reports a `check` finding naming `platform`, and
  exits 0 when no other error is found

### Requirement: A store's Rationale titles are not checked

spec-check SHALL NOT report a Rationale entry in a store's decision record
whose title names none of the store's requirements, because the change's
author cannot fix it there: only a change in the store can.

#### Scenario: A Rationale title naming no store requirement passes

- **WHEN** a decision record in the referenced store `platform` has a
  Rationale entry whose title names none of `platform`'s requirements
- **THEN** spec-check reports no finding about that entry

### Requirement: The consistency read covers each referenced store

`spec_check.py records <change>` SHALL list, for each store spec-check can
read, the absolute path of each spec in the store and of each decision record at
the store's `openspec/specs/<capability>/decisions.md`.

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
store and say that the store's capability changes only through a change
in the store's own root.

#### Scenario: A MODIFIED, RENAMED or REMOVED delta for a store's capability fails

- **WHEN** a change modifies, renames or removes a requirement of `billing`,
  the repository has no `billing` spec, and the referenced store
  `platform` has one
- **THEN** spec-check reports an error naming `platform` and suggesting
  `openspec new change <name> --store platform`

#### Scenario: An ADDED delta for a store's capability is a check

- **WHEN** a change adds a requirement to `billing`, the repository has no
  `billing` spec, and the referenced store `platform` has one
- **THEN** spec-check reports a `check` naming `platform`, and no error
