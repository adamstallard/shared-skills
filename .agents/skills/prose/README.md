# Prose

Prose makes agents rewrite what they write for you (docs, code comments, specs,
commit messages, pull request descriptions, ticket comments) so you can review
it in one read, and makes every commit and post carry proof that the rewrite
ran.

> Agent instructions: [SKILL.md](SKILL.md).

## What you get

- **Commits** carry a `Prose: ✓ <tree>:<message>` trailer. Its two hashes cover
  the staged files and the final message when the agent signed, so an edit
  after signing breaks it. In a repository with a pre-commit hook, prose runs
  the hook before signing, so a formatter's changes are signed instead of
  breaking the trailer. After a cold read (below), the value ends with its
  counts, such as `; cold read: 5 findings, 3 fixed, 2 kept; understood: 4
  items, 1 fixed, 0 kept`: the findings and how many were fixed or kept, then
  the items read and how many were misunderstood and then fixed or kept.
- **Pull request descriptions and comments** end with a short footer, such as
  `prose ✓ 3f2a91`. The hash covers the text above it, so it shows the pass ran
  over exactly what you are reading.

A missing trailer or footer means the agent skipped the pass. Tell it to run
`prose`.

**What it proves.** Each trailer or footer takes two calls: the first prints
the rules and a one-use pass token, the second takes the token and signs. So
the rules were on the agent's screen before it signed. Nothing proves the agent
followed them.

**A cold read.** Before it signs a changed comment, doc passage, YAML string
written in sentences, or post, the agent has a fresh agent read each of these
texts. The fresh agent never saw the conversation in which the text was
written. It quotes the words at every place it stopped, reread, guessed what a
word points at, or could not tell why a claim holds, and every place where the
words, read literally, say something other than what it took them to mean,
since a reader who takes them literally leaves misinformed. For each text it
also says in one line what it understood: who does each thing, whether it always happens,
and whether the code does it or someone could make it happen. That line catches
a confident misreading, which makes no reader stop. The agent then answers
every finding and every understood line: fixed, or kept, which leaves the text
as it is. prose's signing script checks a fixed finding by its text having
changed since the fresh agent read it, or by the quoted words being gone from
the file. It checks a fixed understood line only by its text having changed. A
person decides each kept one. The signing call refuses without the report and
those answers, both bound to that pass's token, and refuses a kept one unless
the agent says a person was asked. An agent that cannot ask leaves the change
unsigned, and hands each finding or understood line it would keep back to its
caller. Nothing proves a fresh agent wrote the report, or that the person was
asked.

**Copied text is left out of the cold read.** In a repository that uses
OpenSpec, a change that modifies a requirement repeats, in its own spec file,
the sentences it keeps, and archiving a change copies its text into the specs. The fresh agent sees those sentences
as context and reports nothing about them, so your agent has no reason to
reword text that must match its source. When your agent edits an issue's or a
pull request's body and signs the new body with `--edits <URL>`, only the
sentences it changed are judged, so it does not rewrite what others wrote
there.

To install it, ask your agent to install the `prose` skill; the
`manage-skills` skill does the rest, hooks included.

## Using it

It runs without being asked. To run it on existing text:

> Tighten this README
> This PR description is too long — rewrite it for a reviewer

The agent then drafts every section afresh, rather than choosing which to
fix, and keeps an original section only where its draft says the same thing.
It reports how many sections it redrafted, merged, kept and held back for an
open branch.

## Each document is checked for its own reader

A commit's reviewer is not the reader of the docs it changes. So before it
signs a commit, the agent names the reader goals of each changed doc and spec,
apart from the reviewer's, and does the pass on each file against its own.
Prose will not sign while a changed doc or spec has none. A code comment
without goals gets a default reader: someone about to change the code. Prose
also checks YAML strings written in sentences, and one without goals gets a
default reader too: whoever a tool shows it to.

The agent passes them as gitignore-style patterns, where the most specific
match wins: an exact path beats any pattern, and a pattern with more literal
characters beats one with fewer.

```sh
prose.py check -F msg.txt --goals "review the fix; check it is safe to merge" \
  --goals-for 'docs/**' "learn how sync works; find what to run when it fails" \
  --goals-for docs/api.md "call the API correctly"
```

For many files, the same goes in a file passed as `--goals-file goals.txt`:

```text
docs/**: learn how sync works; find what to run when it fails
docs/api.md: call the API correctly
```

[SKILL.md](SKILL.md) has the details.

## Text you keep exactly as written

Saved chats, sent messages and raw notes should stay as written, yet the cold
read, where a fresh agent reads the text for gaps, still flags lines in them,
and your agent then asks you whether to keep each one. Declare such text
verbatim and prose skips it, so nothing is asked:

- a whole file, by a `prose-verbatim` line in `.gitattributes`:
  `chats/** prose-verbatim`;
- part of a doc, between lines holding `prose:verbatim begin` and
  `prose:verbatim end`, in any comment syntax, such as an HTML comment. In an
  open OpenSpec change's delta spec, prose refuses these lines, since
  archiving the change would copy them into the spec in force.

Both the `.gitattributes` line and the markers are committed, so a reviewer
sees them in the diff, and the commit's
`Prose:` trailer says how many files and blocks it skipped, for example
`verbatim: 2 files, 1 block`. Everything not declared gets the full pass. Your
agent marks text verbatim when you ask, and offers to when you seem annoyed
that the pass would change some text. It never marks text it is writing, since
that text needs the pass, and never without your yes. Nothing enforces either
rule, but the declaration shows in the commit, and anyone can undo it.

## Docs agents read before working stay compact

Agents reread docs such as `SKILL.md` and `AGENTS.md` before every task,
and an open OpenSpec change's `design.md` before each task on that change, so history, repetition and padding left in them
cost tokens on every read. When a commit changes a doc agents read often,
and the history, repetition and padding added since it was last compacted
make up a tenth of the doc and at least 1,000 bytes, or the doc has grown by
half since then, prose prints `compaction due for <file>`. The agent then
has a fresh subagent rewrite the file to what is current, answering for
every passage a script flagged, and runs a script that checks those answers
and that no link into the file broke. A second fresh subagent then checks
every removal against the old text and the code, and anything lost is put
back. The agent commits the result in a commit of its own, and asks you first
only when the rewrite would drop a conclusion.
[compaction.md](compaction.md) has the steps.

A compaction also looks for text that only some readers need. In a doc agents
load before every task, it lists each large section a condition opens, such
as one headed "When the caller commits", ranked by its size times how often
the doc is read. The rewriting subagent proposes moving each one into a
linked file, with the line that will point readers to it, and you decide
each move. When a commit adds a skill or changes its `description:`, which
a host loads in every session for every installed skill, prose prints the
description's size and the total for the repository's skills.

You can ask your agent to:
- compact a specific file now, whether or not it is due;
- show what agents spend most to read here: each skill's description, and
  each section that could move to a linked file (`prose.py cost`);
- mark a file as read often, so it's checked for compaction;
- exempt a file from compaction;
- drop "who decided" credits, such as "(Adam, 2026-10-24)", when files are
  compacted;
- change when compaction is due.

For all but the first, the agent edits the repository's `.gitattributes`,
in a commit of its own. When you ask for one of them, it makes the edit
directly. It never adds such a line unasked: when it thinks one would help,
it proposes the line, and once you confirm, the agent makes the edit.

## What is enforced where

| What | Check |
|---|---|
| Commits | A hook after each shell command reports a commit whose `Prose: ✓ <tree>:<message>` trailer is missing, or whose tree or message changed after the check |
| GitHub posts, through MCP | A hook blocks the post unless its body ends with a valid footer |
| GitHub posts, through `gh` | The same hook, for a few exact command forms (see [Posting through `gh`](#posting-through-gh)) |
| A Claude Code session's first file write or GitHub post | A hook blocks it until prose's first call has printed the rules in that session |
| A changed comment or doc passage, or a post | The signing call signs it only with a cold reader's report for that pass, and an answer to each finding and to each line saying what the reader understood. A pull request body posted between two hand-backs for review (`gh pr create`, `gh pr ready`, `gh pr edit --add-reviewer`) may defer its cold read to the next one |
| A pull request handed back for review | Before the hand-back call, the posting hook blocks the hand-back while the body still defers its cold read. After the call, a second hook, the hand-back hook, reminds the agent to rewrite the pull request's title, or any doc the pull request changes, that still describes work as unfinished or to come. The reminder also says a new body is due in two cases: the body holds only link lines and blocks a tool writes between its own markers, whoever the reviewer is; or the call requests a review from at least one person other than the author, bots aside. The new body keeps those link lines and blocks |
| A pull request created, draft or not | After any create, the hand-back hook reminds the agent to add link lines when the body has none: lines starting with a closing keyword, such as `Closes #N`, or with `Part of #N`. A create that is not a draft is a hand-back, so it gets the reminder in the row above too |

To turn the hooks off, run
`python3 ~/.agents/skills/manage-skills/scripts/skills.py disable-hook prose`;
`enable-hook prose` turns them back on. While they are off, nothing is checked.

There is no GitHub Action: installing the skill installs these hooks, so every
agent that uses it is checked where it works.

## Using it in Cursor: unverified

The posting hook is wired for Cursor as a best guess, on
`beforeShellExecution` and `beforeMCPExecution`. It follows Cursor's documented
hook contract but has not been run in a real Cursor, so it may need fixing. If
it blocks every shell command, or never blocks an unsigned post, turn it off
with `python3 ~/.agents/skills/manage-skills/scripts/skills.py disable-hook
prose` and report it as an issue on this repository.

## Posting through `gh`

The posting hook reads the body only when one `gh` call is the whole command:

- `gh pr` or `gh issue` with `--body '<text>'` or `--body-file <existing file>`,
  or `--comment '<text>'` for a close or reopen;
- `gh api` with `--input <file.json>`, posting to an issue, pull request,
  comment or review.

For longer text, sign it into a file and pass that. A `--title` is not checked.

A `gh` command that sends text in any other shape is blocked: beside another
command, such as after `cd`; with `--fill`, `--editor`, `--web` or
`--template`, whose text the hook cannot read; or as a `gh api` call with a
field, such as `-f body=hi`. The block message lists the forms that work.

These pass, in a command line the hook can split into commands:

- a `gh` command that sends no text: a label, assignee or milestone edit,
  `gh pr ready`, a close without `--comment`, a `gh api` read;
- a `gh api` write to `blobs`, `commits`, `refs`, `tags` or `trees` under
  `repos/<owner>/<repo>/git/`, since it posts on no issue or pull request.
  With a `$(…)` before the endpoint, though, the hook blocks it, so put the
  endpoint first;
- a command that only mentions a post, such as `grep "gh pr create"`;
- a post that another program runs, as in `bash -c` or `xargs`. The hook does
  not see it, so its text goes unchecked.

The hook cannot split some command lines, such as one with a backtick, or
with `$(…)` inside double quotes. It blocks such a line when its
text holds the words of a post in order, such as `gh`, `pr` and `create`, even
if it only mentions them. `gh` and `api` count only when a field or `--input`
follows them, so a loop of `gh api` reads passes. To run a blocked line that
posts nothing, put the text that mentions the post in a file or, as a last
resort, turn the hooks off as in
[What is enforced where](#what-is-enforced-where).

## Tests

From the root of your clone, all of them:

```sh
python3 -m unittest discover -s .agents/skills/prose/scripts
```

Or run one file, such as `python3 .agents/skills/prose/scripts/test_compact.py`:

| File | Tests |
|---|---|
| `test_check.py` | `prose check` and `prose sign`: the rules file, signatures, pass tokens |
| `test_hooks.py` | the posting hook, the commit hook and commit script, the first-call gate |
| `test_cold_read.py` | the cold read: briefs, reports, findings, saved brief files |
| `test_carried.py` | text the cold read leaves out because it was copied unchanged |
| `test_compact_triggers.py` | which docs are due for compaction, and the bloat detectors |
| `test_compact.py` | compaction itself: `prose compact`, `--verify`, the gate on signing |
| `test_reading_cost.py` | the reading cost: sections to move out, skill descriptions, `prose cost` |
| `test_comment_scan.py` | `comment_scan.py` |

Their shared helpers are in `prose_test_support.py`.
