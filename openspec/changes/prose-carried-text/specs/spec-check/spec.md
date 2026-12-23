## ADDED Requirements

### Requirement: The base-specs command prints the specs a change applies to

`spec_check.py base-specs <change>` SHALL print the specs that `sign` applies
the change's deltas to. They are the staged tree's specs after spec-check has
applied every change that this one builds on. The output is a JSON object
that maps each capability's name to the text of its spec. When a `stack`
error, one about the changes it builds on, stops spec-check from building
these specs, the command SHALL print none, exit 1 and give that error.

#### Scenario: The printed specs hold what the change builds on

- **WHEN** `search` builds on `audit`, whose open pull request adds a
  requirement to the capability `log`, and `search` modifies it
- **THEN** `base-specs search` prints `log`'s spec with the requirement as
  `audit` has it
- **AND** `base-specs` of a change that builds on no other prints the staged
  tree's specs

#### Scenario: A change it builds on cannot be read

- **WHEN** `search` builds on `audit`, whose pull request GitHub does not
  return
- **THEN** `base-specs search` prints no specs, exits 1 and gives the
  `stack` error that names `audit`
