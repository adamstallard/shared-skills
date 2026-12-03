---
name: spec-trace
description: >-
  Link tests to OpenSpec scenarios: each test names the scenario it checks
  with an `@scenario <capability>: <Scenario name>` tag, and a checker fails
  CI on a scenario no test tags or a tag that names no scenario. Use when
  writing or changing a test in a repository that has openspec/, when
  archiving an OpenSpec change, when a spec-trace CI step fails, when
  setting up that CI step or updating the checker commit it pins, when
  editing a test runner's configuration to exclude test files in a
  repository that has adopted spec-trace, or when the user asks to "trace
  tests to specs", "tag the scenario", "which tests cover this spec" or to
  adopt or decline spec-trace in a repository, or when its hook says the
  repository has not decided.
---

# spec-trace

A test names the OpenSpec scenario it checks, with a tag in the test file:

```ts
// @scenario work-claiming: Claim precedes work
it("takes the claim before invoking the worker", async () => { ... });
```

`scripts/spec_trace.py check` fails when a scenario in `openspec/specs/` has
no tag and isn't in the repository's baseline, or when a tag names no
scenario. CI runs it; nothing runs it on commit, so run `check` yourself
after tagging.

`check`, `report` and `baseline` read the specs only through the OpenSpec
CLI, 1.15.0 or later, on `PATH`; without it they print `not run: install
OpenSpec 1.15.0 or later` and exit 2. `state` and `decline` need no CLI.

```bash
T="<base directory>/scripts/spec_trace.py"
```

`<base directory>` is the directory that holds this SKILL.md. Claude Code
shows it on a "Base directory for this skill:" line just before this file's
text. Write the path out in full. Don't use `~/.agents/skills/spec-trace`
instead: that install may be missing, or be a different version of the
script from this one.

## The tag

`@scenario <capability>: <Scenario name>`, anywhere in a test file: a comment
above the test, or inside the test's name. Tags belong in tests; see *Where
tags are found*, below.

- `<capability>` is the directory name under `openspec/specs/`.
- `<Scenario name>` is the scenario's name as OpenSpec reads it: the text
  after `#### Scenario:` in that spec, without any closing `#`s. Case
  counts; runs of spaces don't. A scenario heading with no text under it is
  not a scenario to OpenSpec, so it needs no tag.
- A test may carry several tags, one per line or several on a line. A
  scenario may be tagged by several tests.
- **A name that repeats within one capability** is written with its
  requirement: `@scenario <capability>: <Requirement name> / <Scenario name>`.
  A bare tag for such a name fails as ambiguous, and the failure lists the
  tags to choose from.
- The tag ends at the end of its line, or where a quote, `)`, `,`, `;`, `{`,
  `*/`, `-->` or a sentence's closing period follows the name. Inside a quoted
  test name, write an apostrophe the way the language escapes it (`\'`): an
  escaped quote is part of the name and never ends the tag.

Tag a test only when it checks that scenario's WHEN and THEN. A tag on a test
that merely touches the area makes the scenario look covered when it isn't.

**Never edit a spec to point at a test.** The spec stays as it is; the test
carries the link.

## Commands

Run from the repository root:

```bash
python3 $T check             # exit 1 on any problem, each named with file:line and its fix
python3 $T report            # markdown table per capability: scenario, tests that tag it; then where tags were found
python3 $T report --include-changes   # the same, with open changes applied: what an implementation has left to test
python3 $T baseline          # write every untagged scenario to a new baseline file; refused once one exists
python3 $T baseline --prune  # remove the baseline lines check fails on; never adds one
python3 $T state             # adopted, declined, undecided or unknown; n/a without openspec/
python3 $T decline           # write openspec/spec-trace.yaml, declining it for the repository
```

**Where tags are found.** Every file under the root (`--root`, by default
the current directory) whose path `.gitignore` doesn't match, tracked or
not, is searched with one `git grep`. So `check`, `report` and
`baseline` need git and a git work tree; `state` and `decline` do not. Left
out:

- files `.gitignore` matches, even ones git tracks, and binary files and
  nested repositories. A test committed under an ignored path is not
  supported: move it;
- doc files: `*.md`, `*.mdx`, `*.rst`, `*.adoc` and `*.txt`;
- everything under `openspec/`;
- paths matching a line of `openspec/spec-trace-ignore.txt`, if it exists.
  Each line is one git glob pattern, relative to the root: `vendor/**`,
  `docs/*.html`. `#` starts a comment.

Put `@scenario` tags only in tests. A tag elsewhere that names a real
scenario counts as covering it, and one that names none fails `check`.

`--baseline PATH` moves the baseline from `openspec/spec-trace-baseline.txt`.

## What `check` fails on, and the fix

| Failure | Fix |
| --- | --- |
| `no test tags scenario 'cap: Name'` | Tag the test that checks it: `@scenario` followed by the printed `cap: Name` line. If no test checks it, write one. Never add the scenario to the baseline. |
| `tag ... names no scenario` | The scenario was renamed: change the tag to the new name (the message suggests the closest). It was removed: delete the tag. |
| `tag ... names no scenario` or `names no capability`, and the message says `openspec show` reads no requirement, or no scenario under a requirement, in a change's delta spec | If the tag names a scenario in that file, run the `openspec validate` command the message names and fix the delta spec. Otherwise, fix the tag: change it to the scenario's current capability and name, or delete it. |
| `tag ... names no scenario`, but an open change has that scenario, and another open change holds the same requirement without it | `check` applied the other change last, and that copy of the requirement won. If the change with the scenario extends the other, add a `Builds on:` line naming the other to the extending change's `proposal.md`, and `check` applies the extending change last. If the other change drops the scenario on purpose, delete the tag. When two changes don't build on each other, `check` applies them alphabetically, even if a third change's `Builds on:` lines list both. spec-check follows the listed order there, so it can keep a different copy than `check` does. |
| `tag ... names no scenario` or `names no capability`, in a file that is not a test (a vendored file, a doc that is not `.md`, `.mdx`, `.rst`, `.adoc` or `.txt`) | Add a pattern for that path to `openspec/spec-trace-ignore.txt`, such as `vendor/**`, and commit it. |
| `git grep failed` | Fix or remove the pattern git names in `openspec/spec-trace-ignore.txt`. |
| `not inside a git work tree`, or `git could not be run` | Run it from a git clone, or pass `--root` inside one. |
| `not run: install OpenSpec 1.15.0 or later` | Install it (`npm install -g @fission-ai/openspec`) or update it, then run the command again. |
| `` `openspec show` cannot read this spec `` or `cannot read its delta specs` | Fix the file until the `openspec validate` command the message names passes. |
| `tag ... is ambiguous` | Write `@scenario` followed by one of the qualified names the message lists. |
| `baseline ... is now tagged` | Run `python3 $T baseline --prune`, and commit the pruned baseline with the change that added the tag. |
| `baseline ... names no scenario` | Run `python3 $T baseline --prune`, and commit the pruned baseline with the change that renamed or removed the scenario. |

The baseline only shrinks: lines come out as tests get tagged, and no line is
ever added after adoption. `baseline --prune` only removes lines. Plain
`baseline` refuses (exit 2) once the file exists, because writing it again
would add every scenario untagged today. Keep the file when its last
scenario line goes: it records that the repository adopted spec-trace.

`check` confirms that the tag exists. It does not run the test and cannot
tell whether the test checks what the scenario says. The
repository's own test run covers passing; the review covers whether the tag
is honest. A tag counts even when its test is skipped, or sits in a file the
test runner excludes. `report` ends with *Where tags were found*, a list of
the directories holding tags; a directory there that the runner excludes
belongs in `openspec/spec-trace-ignore.txt`.

**When you edit a test runner's configuration to exclude test files** in a
repository that has adopted spec-trace (`python3 $T state` says `adopted`),
add the same paths as patterns to `openspec/spec-trace-ignore.txt`, and
commit them with the configuration change. Otherwise the excluded tests'
tags still count, though the tests never run.

## Implementing and archiving a change

`check` requires a tag only for scenarios in `openspec/specs/`, so a
pull request that only proposes a spec needs no tags. A tag may already name
a scenario that an open change in `openspec/changes/` adds: `check` accepts it
without requiring it. So tag the tests in the pull request that writes them.

**While implementing an open change,** run
`python3 $T report --include-changes`. `check` can't show which of the
change's scenarios still lack a test, because they reach `openspec/specs/`
only at the archive. The command prints the table for the specs as they will
be once every open change is archived; it applies the changes in memory and
writes no file. A change is applied after each open change named in its
`proposal.md` by a line such as `Builds on: seat-files (adamstallard/igor#171)`;
changes that no such line relates are applied in alphabetical order. Rows
marked `(change: <name>)` are that change's scenarios: every scenario of a requirement it adds, modifies or renames, unchanged ones
included. `none` in the Tests column means no test tags that row's scenario
yet.

- Tag a test for each of your change's `none` rows before you say the work
  is done.
- For each tag that the output's `### Problems` section, below the tables,
  says names no scenario, change the tag to the scenario's current name, or
  delete it if the scenario is gone. Most such tags name a scenario the
  change removes or renames.
- A pull request body is written only once the pull request goes to
  anyone for review, since nobody reads it before then; until then it
  holds only link lines such as `Closes #N`. When a reviewer joins a pull
  request that carries the implementation (a spec's pull request counts
  once code is on it), the agent that writes the body pastes into it the
  change's part of the `report --include-changes` output: for each
  capability the change touches, the `###` heading, the
  `| Scenario | Tests |` and `| --- | --- |` lines, and the rows of the
  change that pull request implements. The table shows the reviewer which
  test covers each scenario. For each later reviewer, the agent replaces
  the body with one written afresh, with the table as it is then. It is
  already markdown.

Don't add `report --include-changes` to CI: it always exits 0, so it can't
fail a build. CI runs `check`.

Archiving moves a change's scenarios into `openspec/specs/`, and from then on
`check` requires a tag for each one. So before the archive lands, every
scenario it adds must have a tagged test. A scenario under a requirement it
renames needs one too when its name repeats in the capability: its tag
carries the requirement's name, so the old tag no longer matches. Run
`check` to confirm.

## The CI pin

The CI step fetches `spec_trace.py` at the shared-skills commit in
`SPEC_TRACE_SHA`. To choose that commit or update it, ask GitHub for the
newest commit on main that changed the checker; a later commit would hold
the same checker. This needs `gh`, installed and signed in:

```bash
gh api 'repos/adamstallard/shared-skills/commits?sha=main&path=.agents/skills/spec-trace/scripts/spec_trace.py&per_page=1' --jq '.[0].sha'
```

Put the 40-character SHA it prints in `SPEC_TRACE_SHA`. Don't take it from
a local clone: one that is stale, on another branch or ahead of GitHub would
give a wrong pin.

Before pushing, run the checker at that commit from the root of the
repository whose CI you are setting up:

```bash
curl -fsSL "https://raw.githubusercontent.com/adamstallard/shared-skills/<SHA>/.agents/skills/spec-trace/scripts/spec_trace.py" -o /tmp/spec_trace.py
python3 /tmp/spec_trace.py check
```

The workflow also pins the OpenSpec version. Change it only on purpose, to
the version you run locally (`openspec --version`).

## Adopting or declining it in a repository

spec-trace's hook runs after you write or edit a `spec.md` under
`openspec/specs/` or `openspec/changes/<name>/specs/` at the top of a git
repository. When the repository has neither adopted nor declined
spec-trace, it adds a note telling you to ask the user. When you get that
note, or the user asks, ask the user whether to adopt it or decline it, and
do what they choose. Don't decide for them.

To see where a repository stands, run `python3 $T state`. It prints
`adopted`, `declined`, `undecided` or `unknown`; ask the user only when it
says `undecided`. On `unknown` it says why, on stderr:
- `openspec/spec-trace.yaml` holds something other than `adoption: declined`:
  show the user the file and ask what it should say.
- It cannot be read, for example because it is a folder or a broken link:
  tell the user what is at that path and ask whether to delete it.

**To adopt:**

1. From the repository root, run `python3 $T baseline`. It writes
   `openspec/spec-trace-baseline.txt` listing every scenario no test tags
   yet. A repository that adopts OpenSpec at the same time has no
   `openspec/specs/` until its first change is archived, so its baseline
   holds only its comment lines, and `check` requires no tag until then.
2. Add the CI step from this skill's [README](README.md#ci). It fetches
   `spec_trace.py` pinned to a full commit SHA of shared-skills; choose the
   SHA as *The CI pin*, above, says.
3. Add one line to the repository's AGENTS.md or CLAUDE.md, in its own voice,
   saying that a test tags the OpenSpec scenario it checks with
   `@scenario <capability>: <Scenario name>`, and pointing at this skill.
4. If `openspec/spec-trace.yaml` exists, delete it. Adoption wins over it,
   but the repository should not say both.

Show the user the new and changed files before committing them. Run
`python3 $T report` and show the user its *Where tags were found* list.
Tell them that a directory holding tests their runner doesn't run, or files
that aren't tests, goes in `openspec/spec-trace-ignore.txt`.

**To decline:** run `python3 $T decline`. It writes `openspec/spec-trace.yaml`
holding `adoption: declined`, and changes nothing else; `--dry-run` shows
what it would write. Commit the file.

Either way, the commit is what stops every agent on the team from asking
again. The commit touches `openspec/`. If the repository has a commit hook
that requires a trailer on such commits (spec-check's `Spec-check:`, for
example), add the trailer that hook asks for.

Tagging existing tests is optional at adoption. Tag one where it plainly
checks a scenario's WHEN and THEN. If you tag tests after step 1 wrote the
baseline, run `python3 $T baseline --prune`, so
`openspec/spec-trace-baseline.txt` lists exactly the scenarios still
untagged.

After changing the script, run its tests from the root of your
shared-skills clone:

```bash
python3 .agents/skills/spec-trace/scripts/test_spec_trace.py
```
