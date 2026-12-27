---
name: sequencer
description: >-
  Recommend the order in which a repository's open work is specified,
  built, reviewed and merged, and publish it in one pinned issue and in a
  block in each open issue's and pull request's body. Use when choosing
  what to work on, review or merge next in a repository; when the user
  asks "what's next", "what should I review", "what order should these
  merge in" or to "sequence" or "order" the open work; before opening a
  pull request that does only part of an issue's work; when a person picks
  which item of a cycle goes first; and when asked to set up the
  sequencer's CI workflow. It recommends and never merges.
---

# sequencer

The script computes the order with no model, from the repository's open
pull requests and issues and its open OpenSpec changes, and publishes it:
the whole order in the body of one issue, called the order's issue, and a
block in each ordered item's body. The order's issue names by number the
items each item waits on; the item's block and the `order` command give the reason
for each. One rule, called the model step, needs a model: a change whose code will call
another change's code is built after it.

In the commands below, `$Q` is
`<base directory>/scripts/sequencer.py`, where `<base directory>` is the
directory holding this SKILL.md, which Claude Code names on the "Base
directory for this skill:" line above it. Write the path out in full.
Run it with `python3 -I`, from inside a clone of the repository; it needs
`gh`, logged in, and the OpenSpec CLI, 1.16.1 or later, on `PATH`.

## When to run it

- **Before choosing what to do next** in a repository: run `order` and
  take the first item you can act on. The order's issue holds the same
  order, as of the last `publish`, without the reasons.
- **After opening or changing an issue or pull request**, where the
  repository has no workflow: run `publish`, so the order's issue and the
  blocks stay current. Where the default branch holds the workflow, you
  need not run it: the workflow runs on its own on issue events, on
  comments on issues and pull requests, on pushes to the default branch,
  and once a day. Anything else a pull request does, such as a push to its
  branch or a review, reaches the order at the workflow's next run, or
  sooner if you run `publish`, which dispatches the workflow.

## Commands

| Command | What it does |
|---|---|
| `python3 -I $Q order` | Prints the order with each line's reasons, which the order's issue leaves out. Then prints each change's hash, the backticked names (functions, tables and the like) that two changes both hold in their tasks, and the files of each change in a pull request a writer opened. Edits nothing |
| `python3 -I $Q order --json` | The same as JSON: each item by `repository` and `number`, its place, edges and `line`, the entries of its line with their reasons; `changes`, with hashes and files; `pairs`, each `checked` or not, with its `shared_names` |
| `python3 -I $Q order --reviewers maya,li` | A dry run with that reviewer list in place of the one from `.github/sequencer.json` and GitHub's review requests |
| `python3 -I $Q publish [--code-edges <file>]` | Publishes the order. Where the default branch holds `.github/workflows/sequencer.yml`, it edits no body: it dispatches the workflow, with the edges file if given, and waits for the run |
| `python3 -I $Q setup-ci [--model-step none\|api-key\|igor] [--trust-app <slug>]... [--force]` | Writes `.github/workflows/sequencer.yml`, with the order's issue's number in its `SEQUENCER_ORDER_ISSUE`. Run as a writer |

## The links the script reads

Where A and B are open issues or pull requests in the same repository, A comes
after B when A has one of these links to B:

- **A delta:** A's OpenSpec change modifies, removes or renames a requirement
  that B's change adds and no spec on the default branch holds.
- **A requirement's full title:** A's change holds the title of a requirement
  that B's change adds and no spec on the default branch holds. The title counts
  anywhere in the files of A's change except two places in its deltas: the
  `### Requirement:` headers, and the `FROM:` and `TO:` lines of renames. The
  two titles must match character for character, except that each run of
  whitespace, line breaks included, counts as one space. So a title wrapped over
  several lines is read.
- **`Builds on: <change> (<owner>/<repo>#<number>)`**, starting a line of the
  `proposal.md` in A's change. Only the reference in parentheses is read, and
  B must be a pull request in this repository, not an issue.
- **`Depends on #<n>`**, starting a line of A's body, capital D included. B
  can be an issue or a pull request.
- **A base branch:** A's base branch is B's head branch.
- **GitHub's "blocked by" relation:** A and B are issues, and A is blocked by
  B.

A `Builds on:` or `Depends on` line inside a code fence is not read. A link
counts only if a writer opened A: a person with write access, or an App the
workflow trusts. For the first two links, a writer must have opened B too.

The script cannot see a dependency stated any other way, such as by a term, a
capability's name or a description in prose. The model step, below, adds only
code calls between changes. So state each dependency in one of the forms
above. When A's change relies on a requirement B's change adds, use the second
form: name the requirement's full title. When A's deltas modify, remove or
rename B's requirement, the script already reads that link, but also put a
`Builds on:` line naming B's change in A's `proposal.md`. Without that line,
the spec-check skill applies A's deltas to specs that lack B's requirement,
and fails them. spec-check follows such lines from change to change. So A
needs no line for B's change when A already names a change whose own lines
lead to B's.

## The model step in a session

Where `order` shows pairs of changes not checked, check them yourself:

1. Run `order --json`. For each pair with `"checked": false`, read both
   changes' `files` and decide whether one change's code will call code
   the other's tasks add: a function, class, table, endpoint or command.
   A shared topic does not count; `shared_names` lists the backticked
   names both tasks hold, as a place to start.
2. Write an edges file:

   ```json
   {"changes": [{"repository": "octo/app", "name": "add-claims-table", "hash": "<hash from order --json>"},
                {"repository": "octo/app", "name": "claim-retries", "hash": "<hash>"}],
    "pairs": [[{"repository": "octo/app", "name": "add-claims-table"},
               {"repository": "octo/app", "name": "claim-retries"}]],
    "code_edges": [{"after": {"repository": "octo/app", "name": "claim-retries"},
                    "before": {"repository": "octo/app", "name": "add-claims-table"},
                    "reason": "calls claim_item()"}]}
   ```

   `pairs` lists every pair you checked, edge or none; `changes` gives
   the hash `order --json` printed for each change a pair names. Each
   edge needs a short reason, and must join the two changes of a pair listed
   in the file's `pairs`; `publish` refuses the whole file otherwise.
3. Run `publish --code-edges <file>`. A pair whose change was revised
   after your `order` run is not taken; run `order` again.

## Identity

`publish` and `setup-ci` act as whoever runs `gh`. In a project wired to
a GitHub App through the github-app skill, run them as the App, through
that skill's script: `python3 $G run -- python3 -I $Q publish`, where `$G`
is the script path the github-app skill's SKILL.md gives. An App
counts as a writer only when the workflow's `SEQUENCER_TRUSTED_APPS`
lists it; without the workflow, `publish` says the App is not trusted,
and a person with write access should run `setup-ci`.

## Setting up the workflow

Where the default branch holds no `.github/workflows/sequencer.yml`, ask the
person how the model step should run: not at all (`none`, the default), through the repository's
`ANTHROPIC_API_KEY` secret (`api-key`), or by a Sequencer Igor (`igor`). Pass
that choice to `setup-ci` as `--model-step`. Where that branch holds the file,
`setup-ci --force` keeps the choice in it, so pass `--model-step` only to
change it. `setup-ci` writes the
order's issue's number into the workflow: the issue the default branch's
workflow names, else the only open issue labelled `sequencer` that a
writer opened, else a new one. It lists in `SEQUENCER_TRUSTED_APPS` the
Apps from three sources: the github-app identities on this machine whose
Apps are installed on the repository; each `--trust-app`; and those the default
branch's workflow lists. Then propose the workflow file in a pull request,
naming the trusted Apps in its description so the reviewer sees whom it
trusts. To stop trusting an App, edit the list by hand.

## A pull request that does part of an issue's work

Write `Part of #<n>` in its body. Use `Closes #<n>` only in the pull
request that finishes the issue.

## Two changes to one requirement

The block of a pull request may hold the report `` this and #82
both change the requirement `Retries back off` ``, and `order` prints it on
that pull request's line. The report means that an
OpenSpec change in each of the two pull requests modifies, removes or
renames that requirement, and that neither change's `Builds on:` lines lead
to the other, directly or through the changes of other open pull requests.
The report is there even when another rule, such as a `Depends on` line,
already orders the two. Only the later of the two in the order carries it,
and the report moves neither. That pull request's line in the order's issue names
the other by number: `shares a requirement with #82`.

`openspec archive` replaces the whole text of a requirement that a change
modifies. So a change that modifies the requirement and is archived second
must take the first change into account. Otherwise:

- If the first modified the requirement, archiving the second erases the
  first one's text without a warning, or is refused because the second
  lacks a scenario that the first added.
- If the first removed or renamed the requirement, archiving the second is
  refused.

Ask a person which of the two should go second. In that change:

1. Add the line `Builds on: <change> (<owner>/<repo>#<number>)` to its
   `proposal.md`, naming the other change and its pull request.
2. Update its delta to fit the spec as the other change leaves it. If both
   modify the requirement, include the other change's text.

At the next run, the order puts that pull request after the other, with
the reason `builds on it`, in place of the report.

## A person's choice in a cycle

A cycle is a set of items that wait on each other in a loop, so any order
of them breaks some pair: it puts one item before another, though a rule
says the first comes after the second. The mark on each member's line says how the script ordered
the cycle:

- `ordered by fewest broken rules`, for up to 20 members: a citation, where
  one change only names another's requirement by its full title, counts
  least. A title wrapped over several lines is still a citation; one whose
  letter case, markup or wording differs is not. The script
  takes the orders that break the fewest pairs through rules other than
  citations, even if they break more citations. Of those, it takes the ones that break the
  fewest pairs in all, and of those, the one that puts the earliest opened
  first.
- `ordered by rules except citations, then age`, for more than 20 members:
  the order ignores citations and follows the other rules. Where the other
  rules still join some members in a loop, those members go earliest opened
  first.
- `ordered by override`: a person picked which member goes first, and the
  rest are ordered as above.

When a person picks which item goes first, record it as a comment on the
order's issue starting `#<n> first`, posted from the person's own account:
run `gh issue comment` with their own `gh` login. In a project whose
agents act as a GitHub App, ask the person to post it themselves: an
override counts only from a writer's own account, so no App's comment
overrides, trusted or not.

## Never

- Merge, approve, close or reopen anything. The order is a
  recommendation.
- Edit text in a body outside the `<!-- sequencer:begin -->` and
  `<!-- sequencer:end -->` markers, or the markers by hand.
