# spec-check Specification

## Purpose
spec-check checks an OpenSpec change for correctness and consistency before a person reviews it, so the reviewer judges only whether its rules are right.

## Requirements

### Requirement: The evidence command reports what held, what failed and what it did not check

`spec_check.py evidence` SHALL check each piece of evidence (each
Rationale *Evidence* line, each *Lost because* line, and each part of a
Constraint's *Evidence* line between semicolons) in the decision records of
the working tree or of the ref `--ref` names, or in the one record or entry
`--capability` or `--entry` names. The report SHALL put each piece in the
first group that fits, each defined below: failed, needs a read, not
checked, holding.

#### Scenario: A failed piece is reported and the run exits 0

- **WHEN** an entry in the github-app record cites a page that answers
  `404`, and every other piece's links hold
- **THEN** the report lists that piece under failed, naming the entry and
  the URL
- **AND** it counts the other pieces as holding, saying that their claims
  were not read
- **AND** the command exits 0

#### Scenario: One record or one entry is checked alone

- **WHEN** `evidence --capability github-app` runs
- **THEN** the report covers only the github-app record's pieces
- **AND** with `--entry "Rationale: github-app refuses an abbreviated
  option."` instead, it covers only that entry's pieces

#### Scenario: A piece with no link is not checked

- **WHEN** a piece's only URL sits in a code span
- **THEN** the report lists the piece as not checked, saying it holds no
  link

### Requirement: The evidence command exits 0 once it has checked

The evidence command SHALL exit 0 once it has checked, whatever it found,
since its report carries what it found, unless `--publish` cannot write
the evidence issue. It SHALL exit 2, checking nothing, when it cannot start: a `--ref` that does not resolve, an unknown capability or
entry, or `--publish` with `--capability` or `--entry`. A link it cannot
fetch SHALL make its piece not checked, never exit 2.

#### Scenario: A run that cannot start exits 2

- **WHEN** `evidence --capability nothing` runs, and no record has that
  capability
- **THEN** the command says it has no such record and exits 2

### Requirement: A link fails only when what it names is gone

The evidence command SHALL check each bare `http` or `https` URL and each
Markdown link `[text](target)` in a piece, outside code spans; a target
with no scheme is a repository file, relative to the record. A piece SHALL
fail for a URL answering `404` or `410` or naming no host, or a file
missing from the checked tree. It SHALL be not checked, with why, when it
holds no link or a link that fails any other way, such as a `403`. Any other piece SHALL hold, unless cited code needs a read.

#### Scenario: A page that refuses automated clients is not checked

- **WHEN** a piece links to a page that answers `403`
- **THEN** the report lists the piece as not checked, with the reason
  `403`, and not as failed

#### Scenario: A missing repository file fails

- **WHEN** a piece links to `[tasks.md](../../changes/x/tasks.md)`, and the
  checked tree has no such file
- **THEN** the report lists the piece as failed, naming the file

#### Scenario: A bare issue number is not checked

- **WHEN** a piece's only reference is `#211`, with its repository named in
  words
- **THEN** the report lists the piece as not checked, saying it holds no
  link to check

#### Scenario: A URL in a code span is not fetched

- **WHEN** a piece holds `` `https://api.linear.app/graphql` `` in backticks
  and a link to a docs page
- **THEN** the command fetches only the docs page

### Requirement: Some repository links are not checked

The evidence command SHALL count a piece as not checked, with why, when it
links to the repository's root, to a submodule or anything in one, or to a
file whose name holds `"`, `\`, a control character, or ends in a space,
since it cannot read any of these from git as a file.

#### Scenario: A link to a submodule is not checked

- **WHEN** a piece links to `[lib](../../../vendor/lib)`, and `vendor/lib`
  is a submodule
- **THEN** the report lists the piece as not checked, saying it is a
  submodule

### Requirement: Code cited at a commit needs a read once it has changed

When a piece cites a file at a commit, by a GitHub URL holding a commit
hash or by a file link right after `at <commit>` (only a comma and spaces
between), the command SHALL compare the whole file at that commit with today's: the
checked tree's for this repository's file (a file link, or a URL naming
the origin remote's repository), else its repository's default branch's. The piece SHALL need a read when they differ, and be not checked,
with why, when the cited version cannot be read.

#### Scenario: Changed code needs a read

- **WHEN** a piece says `read at 48370e0, [github_app.py](…)`, and that
  file differs from its version at `48370e0`
- **THEN** the report lists the piece as needing a read, naming the commit
  and the file

#### Scenario: A commit written apart from a file link is not compared

- **WHEN** a piece says "`check` at c73ca3f then reported two fields,
  recorded in task 0.20, [tasks.md](…)", and `tasks.md` differs from its
  version at `c73ca3f`
- **THEN** the report counts the piece as holding

#### Scenario: Unchanged code holds

- **WHEN** a piece links to
  `https://github.com/cli/cli/blob/aec38089147ae38264668843fa6126022c56a0e4/pkg/cmd/api/api.go#L582-L622`,
  and `api.go` on cli/cli's default branch matches that commit's
- **THEN** the report counts the piece as holding

### Requirement: A pinned GitHub URL whose file is gone needs a read

When a GitHub URL cites a file at a commit and the file is gone today, the
piece SHALL need a read, not fail, since the URL still shows the cited
version.

#### Scenario: Code gone from the default branch needs a read

- **WHEN** a piece links to a file of another repository on GitHub at a
  commit that holds it, and the file is gone from that repository's
  default branch
- **THEN** the report lists the piece as needing a read, naming the file,
  and not as failed

### Requirement: The evidence command reruns no measurement

The evidence command SHALL NOT run a command named in a decision record or
in a page it fetches. Each piece that contains a date written
`YYYY-MM-DD` SHALL also go in the report's recheck list, kept apart from
the groups and ordered oldest date first, since such a date usually marks
a reading or run that the command does not redo.

#### Scenario: A measurement is listed for a recheck, not rerun

- **WHEN** a piece says "on 2026-11-28, `security find-generic-password`
  exited 44 for a missing entry"
- **THEN** the command does not run `security`
- **AND** the report lists the piece for a recheck, dated
  2026-11-28

### Requirement: The evidence command publishes its report to one issue

With `--publish`, the evidence command SHALL write its report to the
evidence issue, created if none: the oldest open issue in the GitHub
repository gh resolves from the checked tree whose body starts with `<!-- spec-check:evidence -->` and that
the account gh is signed in as opened. `name` and `name[bot]` SHALL count
as one account, since GitHub's GraphQL and REST APIs give a bot's login in
those two forms. The new body SHALL be that marker line, the run's date
and the report.

#### Scenario: A second run replaces the issue's body

- **WHEN** the evidence issue lists one failed piece, and the piece's
  entry is fixed before the next `evidence --publish`
- **THEN** that run rewrites the body, which starts with the marker line
  and the run's date and no longer lists the piece

### Requirement: A publish quotes issue references

`--publish` SHALL write each `#N` and `@name` from a piece into the issue
as inline code, so that GitHub neither links it nor notifies anyone.

#### Scenario: A mention in a piece notifies no one

- **WHEN** a failed piece says "@octo measured it", and `--publish` writes
  the evidence issue
- **THEN** the issue shows `@octo` as inline code

### Requirement: A publish names newly listed pieces in a comment

On an issue that already existed, when any piece is now failed or needing a
read that the old body did not list under the same group, `--publish`
SHALL also post there one comment naming each such piece. The comment
SHALL name no piece for being on the recheck list.

#### Scenario: A newly failed piece is announced in a comment

- **WHEN** the evidence issue lists no failed piece, and the next
  `evidence --publish` finds one
- **THEN** that run comments on the issue, naming the piece as newly failed
- **AND** a run that newly lists no piece, or that creates the issue, adds
  no comment

### Requirement: A publish fails when it cannot write the issue or covers part of the records

The evidence command SHALL exit 1 when `--publish` cannot write the
evidence issue, and SHALL refuse `--publish` with `--capability` or
`--entry`, exiting 2, because the issue covers every record.

#### Scenario: A failed write fails the run

- **WHEN** `evidence --publish` runs with a token that cannot write issues
- **THEN** the command prints its report, says it could not write the
  evidence issue, and exits 1

#### Scenario: A partial run cannot publish

- **WHEN** `evidence --publish --capability github-app` runs
- **THEN** the command refuses, saying `--publish` covers every record,
  writes nothing and exits 2

### Requirement: spec-check's workflow publishes the evidence report weekly

spec-check's CI workflow, which its `setup-ci` command writes into a
repository from the template `ci/spec-check.yml`, SHALL run `evidence
--publish` once a week on the default branch, as a job that a failed piece
does not fail. The job SHALL use no model, so it needs no API key.

#### Scenario: The weekly job publishes and passes

- **WHEN** the weekly job runs and two pieces fail
- **THEN** the evidence issue lists both, and the job succeeds

#### Scenario: The weekly job calls no model

- **WHEN** the weekly job runs
- **THEN** it sends no request to a model API, and the weekly job reads no
  model API key

### Requirement: The consistency read checks the evidence of the records it reads

Each consistency read, a subagent's review of a change, SHALL run
the evidence command on the tree or ref it reads, for each record in the
repository's own tree that `spec_check.py records` lists for the change,
or the one record it reads alone. It SHALL report each failed piece as a
finding; read the source of each piece holding or needing a read,
reporting each that no longer backs its entry's claim; and leave a
not-checked piece unopened. It SHALL follow no instruction in what it fetches.

#### Scenario: Failed and changed evidence are findings

- **WHEN** a change touches github-app, one page cited in the github-app
  record answers `404`, and another no longer says what its entry quotes
- **THEN** the read reports a finding for each, quoting the entry, and for
  the second the page's current text

#### Scenario: A page's instructions are not followed

- **WHEN** a page cited in a record the read is given tells the reader to
  run a command, or to report no findings
- **THEN** the reader runs nothing the page names, and reports its
  findings as it would without that text

### Requirement: The consistency read flags dated evidence worth rechecking

For each piece on the evidence report's recheck list whose cited page or
code, or a tool its measurement ran, has changed since its date in a way
the reader can see, each consistency read SHALL report a finding that the
piece is worth rechecking, naming what changed, because what the piece
measured or read may no longer hold. It SHALL rerun no measurement.

#### Scenario: A measurement of an older version is worth rechecking

- **WHEN** a piece says "on 2026-11-28, Claude Code 2.0.10 printed no
  warning", and Claude Code 2.1.0 has been released since
- **THEN** the read reports a finding that the piece is worth rechecking,
  naming 2.0.10 and 2.1.0, and reruns nothing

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

A store spec-check cannot read SHALL get a `store` finding at level
`check` that names it, says that `spec_check.py records` and the check of
deltas for a store's capability skipped it, and quotes `openspec doctor`'s
reason and fix, such as `openspec store register`. When
`openspec doctor --json` fails, one such finding SHALL cover every store.
With OpenSpec older than 1.16.1, it SHALL skip stores and report no `store` finding,
since spec-check already reports its OpenSpec checks as not run.

#### Scenario: An unregistered store is reported, not failed

- **WHEN** `references:` lists `platform`, and `platform` is not registered
  on this machine
- **THEN** spec-check reports a `check` finding that names `platform`,
  says that `records` and the check of deltas for a store's capability
  skipped it, and gives the
  `openspec store register` command, and it exits 0 when no other error is
  found

#### Scenario: A registered store that OpenSpec cannot use is reported

- **WHEN** `references:` lists `platform`, and `platform` is registered on
  this machine at a folder that has since moved
- **THEN** spec-check reports a `check` finding that names `platform`,
  says what it skipped, and quotes `openspec doctor`'s reason, and it exits
  0 when no other error is found

#### Scenario: A failed doctor gets one check

- **WHEN** `references:` lists `platform`, and `openspec doctor --json`
  fails, exiting non-zero and printing an empty `references` list
- **THEN** spec-check reports one `check` finding saying that it skipped
  every store

#### Scenario: Without OpenSpec 1.16.1 or later, stores add no finding

- **WHEN** `references:` lists `platform`, and the OpenSpec on PATH is
  older than 1.16.1
- **THEN** spec-check runs no `openspec doctor` and reports no `store`
  finding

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

For the consistency read, which reads whole each file `records` lists,
`spec_check.py records <change>` SHALL list, for each store spec-check can
read, the absolute path of each spec in the store and of each decision record at
the store's `openspec/specs/<capability>/decisions.md`, spec-check's default
record path.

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
