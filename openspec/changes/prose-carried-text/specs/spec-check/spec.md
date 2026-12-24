## ADDED Requirements

### Requirement: The base-specs command prints the specs a change applies to

`spec_check.py base-specs <change>` SHALL print the specs that `sign` applies
the change's deltas to. The output is a JSON object that maps each
capability's name to the text of its spec. When a `stack` error, one about
the changes that `<change>` builds on, stops spec-check from building these
specs, the command SHALL print none, exit 1 and give that error.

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

### Requirement: The checked tree is the tree a command reads

The **checked tree** SHALL be the staged tree for `sign` and `base-specs`,
and for every other command `--ref`'s commit when `--ref` is given, else the
working tree.

#### Scenario: A change that is not staged is only in the working tree

- **WHEN** the working tree holds a change `plain` that is not staged
- **THEN** `check plain` checks it
- **AND** `base-specs plain` says that there is no open change `plain`

## MODIFIED Requirements

### Requirement: spec-check follows Builds on lines to their end

`check` and `sign` SHALL check a change on top of its **dependencies**: the
changes that the `Builds on:` lines in its `proposal.md` name, then those
that the lines of these changes name, and so on. They SHALL NOT follow the
lines of a dependency that is held or missing (*A dependency is archived
unless it is held or missing*).

#### Scenario: A change names only what it builds on directly

- **WHEN** `search`'s one `Builds on:` line names `audit`, `audit`'s one
  line names `seats`, both are open, `audit` modifies a requirement `seats`
  adds, and `search` modifies one `audit` adds
- **THEN** `check` archives `seats`, then `audit`, then `search`, and
  reports no `stack` finding
- **AND** a sentence of `search` that repeats one `seats` adds gets a
  `duplicate` error
