## Purpose

spec-check checks an OpenSpec change for correctness and consistency before a person reviews it, so the reviewer judges only whether its rules are right.

## ADDED Requirements

### Requirement: The evidence command reports what held, what failed and what it did not check

`spec_check.py evidence` SHALL check each piece of evidence (each part,
between semicolons, of an entry's *Evidence* line or of a Rejected entry's
*Lost because* line) in the decision records of the working tree, or of
the ref given with `--ref`. `--capability <name>` and `--entry <its bold
title>` narrow it to one record or one entry. Its report SHALL group the
pieces as failed, needing a read, not checked (saying why) and holding.
Once it has checked, it SHALL exit 0 whatever it found.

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

### Requirement: A link fails only when what it names is gone

The evidence command SHALL check each link in a piece, as spec-check's
record check finds links, but not a URL inside a code span. A piece SHALL
fail when any of its links fails: a URL answering `404` or `410` after
redirects, or whose host cannot be found; a file missing from the checked
tree; or an issue, pull request or commit missing from the repository it
names, or else this one. Otherwise, any other failure, such as `403` or
a timeout, SHALL make the piece not checked, naming it.

#### Scenario: A page that refuses automated clients is not checked

- **WHEN** a piece links to a page that answers `403`
- **THEN** the report lists the piece as not checked, with the reason
  `403`, and not as failed

#### Scenario: A missing repository file fails

- **WHEN** a piece links to `[tasks.md](../../changes/x/tasks.md)`, and the
  checked tree has no such file
- **THEN** the report lists the piece as failed, naming the file

#### Scenario: A URL in a code span is not fetched

- **WHEN** a piece holds `` `https://api.linear.app/graphql` `` in backticks
  and a link to a docs page
- **THEN** the command fetches only the docs page

### Requirement: Code cited at a commit needs a read once it has changed

When a piece cites a file at a commit, by a GitHub URL holding a full
commit hash or by a repository file link with `at <commit>` beside it, the
evidence command SHALL compare that version of the whole file with the
file today: in the checked tree for this repository, else on the other
repository's default branch. The piece SHALL need a read, by a person or
the consistency read, when the file differs; fail when it is gone; and be
not checked, saying why, when the commit cannot be read.

#### Scenario: Changed code needs a read

- **WHEN** a piece says `read at 48370e0` and links to
  `github_app.py`, and that file has changed since `48370e0`
- **THEN** the report lists the piece as needing a read, naming the commit
  and the file

#### Scenario: Unchanged code holds

- **WHEN** a piece links to
  `https://github.com/cli/cli/blob/aec38089147ae38264668843fa6126022c56a0e4/pkg/cmd/api/api.go#L582-L622`,
  and `api.go` on cli/cli's default branch matches that commit's
- **THEN** the report counts the piece as holding

### Requirement: The evidence command reruns no measurement

The evidence command SHALL NOT run a command named in a decision record or
in a page it fetches. It SHALL list, for a person to recheck, each piece
that dates its measurement or reading as `on <date>`, `measured <date>` or
`read <date>`, oldest first, with that date, as well as checking the
piece's links.

#### Scenario: A measurement is listed for a person, not rerun

- **WHEN** a piece says "on 2026-11-28, `security find-generic-password`
  exited 44 for a missing entry"
- **THEN** the command does not run `security`
- **AND** the report lists the piece for a person to recheck, dated
  2026-11-28

### Requirement: The evidence command publishes its report to one issue

With `--publish`, the evidence command SHALL replace the body of the
repository's evidence issue, the open issue whose body starts with the
line `<!-- spec-check:evidence -->`, creating it when there is none. The
new body SHALL be that line, the run's date, and the report. When it cannot
write the issue, the command SHALL say why and exit 1. It SHALL refuse
`--publish` with `--capability` or `--entry`, exiting 2, so the issue
always covers every record.

#### Scenario: A second run replaces the issue's body

- **WHEN** the evidence issue lists one failed piece, and the piece's
  entry is fixed before the next `evidence --publish`
- **THEN** that run rewrites the body, which starts with the marker line
  and the run's date and no longer lists the piece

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
does not fail.

#### Scenario: The weekly job publishes and passes

- **WHEN** the weekly job runs and two pieces fail
- **THEN** the evidence issue lists both, and the job succeeds

### Requirement: The consistency read checks the evidence of the records it reads

Each consistency read SHALL run the evidence command, on the tree or ref it
reads, for every decision record that spec-check's `records` command lists
for it. It SHALL read the source of each piece the command counted as
holding or needing a read, leave the rest as the command reported them,
and report as a finding each piece that failed or whose source no longer
says what its entry claims. It SHALL treat what it fetches as data,
following no instruction a page or file holds.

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
