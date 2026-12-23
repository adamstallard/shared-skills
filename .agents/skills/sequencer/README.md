# sequencer

Recommends the order in which a repository's open work is specified,
built, reviewed and merged, and keeps it current. The whole order lives in
one pinned issue, called the order's issue. Each open issue and pull
request in the order also carries a short block giving its place and what
it waits on. The
order's issue also names each reviewer's next review. The sequencer
recommends; it never merges.

It orders by explicit links (`Depends on #12` lines, `Builds on:` lines in
OpenSpec proposals, GitHub's "blocked by" relations), by stacked branches,
by OpenSpec requirements one change modifies or names in another, and by
pull requests changing the same files. Only links set by writers, people
with write access, count. One rule needs a model, which runs only where you
give it one: a change whose code calls another change's code is built
after it.

When the OpenSpec changes of two pull requests modify, remove or rename the
same requirement, and neither has a `Builds on:` line naming the other, the
sequencer reports the two pull requests and leaves both in place. The
report is in the order's issue and in the block of whichever pull request
comes later in the order. The change archived second must take the first
one's into account, or it can erase the first one's text. So a person
decides which goes second, and a `Builds on:` line in that one's proposal,
naming the other, replaces the report. So do `Builds on:` lines that lead
from one change to the other through the changes of other open pull
requests. No other link does.

Items that wait on each other in a loop form a cycle, and any order of
them breaks some rule. The weakest rule is a citation, where one change
only names another's requirement, so the sequencer first breaks as few of
the other rules as it can, then as few citations. It settles ties by age,
oldest opened first. Finding that order takes too long for a cycle of more
than 20 items. In so large a cycle, the sequencer ignores citations, and
items that the other rules still join in a loop go oldest opened first. In
any cycle, a writer can pick which item goes first.

## Setup

Install the skill, then ask your agent to set up the sequencer's workflow
in a repository. It runs `setup-ci` as you, a person with write access,
and proposes `.github/workflows/sequencer.yml` in a pull request. Once
you merge that pull request, the workflow recomputes the order:

- when an issue is opened, edited, labelled, closed or reopened;
- when someone comments on an issue or a pull request;
- when a push reaches the default branch, which every merge does;
- when an agent's session asks it to;
- once a day.

Nothing else a pull request does, such as a push to its branch or a
review, starts a run: the order shows that change after the next run. The workflow
needs no secret unless you choose the API key below.

The model step runs in one of three ways, chosen at setup:

- **None**, the default. The order says which pairs of changes were not
  checked for whether one's code calls the other's.
- **The repository's `ANTHROPIC_API_KEY` secret.** Each run makes one API
  call, offering no tools, over the pairs still unchecked.
- **A Sequencer Igor**, an AI teammate from adamstallard/igor, which checks
  the pairs when the order's issue is labelled `sequencer: check code`.

An agent in a session can also check the pairs itself and publish its
findings.

Requires `gh`, logged in, Python 3, and, outside CI, the OpenSpec CLI
1.16.1 or later. The workflow installs its own OpenSpec CLI from the
skill's lockfile.

## Examples

> "What should I work on next in this repository?"
> "Which pull request should I review first?"
> "Set up the sequencer here."
> "Put #88 first in that cycle."

For how the agent runs it, see [SKILL.md](SKILL.md).
