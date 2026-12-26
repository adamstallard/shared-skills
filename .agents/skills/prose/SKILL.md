---
name: prose
description: >-
  Rewrite any text a human will review so it is quick to read, then prove the
  pass ran. Applies by default, unasked, before every commit that adds or
  changes prose — READMEs and other docs, code comments, architecture docs,
  specs, the commit message itself — and before posting a pull request
  description, review reply, or GitHub, Linear or Discord comment. Also use when
  the user says "tighten this", "this is too long", "make this readable", or
  "rewrite this for a reviewer". Commits carry a Prose: trailer; posted text
  ends with a signed prose footer.
---

# Prose

**A reviewer should get what they need from the text in one read.** Text that is
true but slow to read has failed.

The rules live only in [rules.md](rules.md). This skill's script, `prose.py`,
prints them at `prose.py start` and at the first call of `prose.py check`
(before a commit) or `prose.py sign` (before a post); *Two calls* says how.
Work from that printout, not from memory of an earlier session.

## What counts as prose

Anything a human reviews: READMEs and other docs, code comments, architecture
docs, specs, commit messages, pull request descriptions, and posts to GitHub,
Linear and Discord. **Short kinds are not exempt.** Commit subjects and ticket
comments bloat too.

A YAML string written in sentences is prose too, since a tool may show it to a
person or an agent as text. OpenSpec, for one, prints a config's `rules:`
lists to the agent writing a proposal. `prose check` lists a string for the
pass and the cold read when it has at least six words, starts with a
capitalised word that is not all capitals, and holds a sentence end: a word
or code span followed by `.`, `?` or `!`. First, heading lines at the start
of the string, `# ` to `###### `, are dropped while text follows them, so a
Markdown title is judged by its body and a script under a `#` comment by its
commands. Then a marker before the first word, such as `**`, `- `, `1. ` or
`## `, is skipped, and an opening code span counts as a capitalised word. A
string that is one `# ` line keeps its `#`, which fails. Keys, paths, SQL,
step names and most commands fail the test. A script whose first command is
a capitalised word, such as `Rscript`, can pass it and be listed, with or
without a comment above it: a known false listing, since telling such a
script from prose would take more than its first word. A list holding one
such string is listed as one item, from the key that owns the list to its
last string.

## When the pass runs

- **Before every commit that contains prose**, on the staged change and the
  commit message. Write the code first, do the pass as one read of the
  finished text, then commit.
- **Before posting** any pull request description or comment.
- **On request**, over text you did not write, as the next section says.

## Revising existing text

When asked to improve, fix or tighten existing text, read
[reference.md](reference.md#revising-existing-text)'s *Revising existing
text* before you touch it, and follow it: draft every section fresh, rather than
choosing which sections need work.

## Compaction

Agents read some docs before every task, so those docs stay compact. When
`prose check` prints `compaction due for <file>`, or a person asks you to
compact a file, read [compaction.md](compaction.md) and follow it before
compacting. Never compact by hand: only `prose compact` runs the checks and
the review, and only a compaction it started is gated. A file with a
compaction started and not finished makes `prose check` refuse to sign while
it is staged; each refusal names the step to run, or
`prose compact --abandon <file>`.

## Two calls: the rules, then the signature

Each commit and each post takes two calls. The first takes the goals of that
text's reader, prints the rules and a pass token, and exits 4. You do the
pass; then the second call takes the token and signs. A token signs one text,
once, within 2 hours, and only of the kind that issued it: `check` for a
commit, `sign` for a post.

`S` is the `scripts/` directory beside this SKILL.md, in the directory Claude
Code names on the "Base directory for this skill:" line it shows above this
file's text when the skill loads. Write the path out in full, as that line
gives it; a home-directory install path may be missing or hold a different
copy.

**Before a session's first file edit or post,** put the rules in front of you:

```sh
python3 $S/prose.py start --goals "review the fix; check it is safe to merge"
```

`--goals` lists the most probable reasons a reader opens this text, most
probable first. Other users of the machine can read the command line, so a
first call may take the goals from a file instead: `--goals-file` for `start`
and `sign`, `--message-goals-file` for `check`
([reference.md](reference.md#goals-from-a-file)'s *Goals from a file* has its
format). `start` prints the goals and the rules and signs nothing. In
Claude Code a hook blocks the session's first file write and first GitHub post
until `start` or a first call has run.

**Before a commit**, stage the change, write the final message to a file, and
run the first call:

```sh
python3 $S/prose.py check -F msg.txt --goals "review the fix; check it is safe to merge"
```

Its `--goals` are the commit message's reader's: the reviewer's. Each changed
doc and spec has a reader of its own, who is not the reviewer and was not in
the conversation behind the change. Name that reader's goals for each file
with `--goals-for <path or pattern> '<goal; goal>'`, repeated as needed:

```sh
python3 $S/prose.py check -F msg.txt --goals "review the fix; check it is safe to merge" \
  --goals-for 'docs/**' "learn how sync works; find what to run when it fails" \
  --goals-for docs/api.md "call the API correctly; see what each error means"
```

Patterns are gitignore-style; the most specific match wins. For many docs,
`check` also takes `--goals-file goals.txt`, a different file from `start`'s
and `sign`'s: its lines are `pattern: goal; goal`. Every changed doc
and spec needs goals (a deleted one excepted); a code comment without them
gets the reader table's default.
[reference.md](reference.md#per-file-goals-patterns-and-the-goals-file)'s
*Per-file goals: patterns and the goals file* has the pattern syntax and file
format.

The call prints each item of prose under its goals, then the rules and the
pass token. It runs the repository's pre-commit hook first; if the hook
fails, fix what it reports, restage and rerun.

Do the pass over each listed item against the goals above it, rereading each
changed doc passage inside its section, and restage. Then run that command on
the final text, with the token. When the change holds a comment or doc
passage, it first asks for a [cold read](#the-cold-read). The token holds the
per-file goals, so the second call needs no `--goals-for`. It refuses
per-file goals other than the token's, and a doc staged since the first
call that the token's goals don't cover.

```sh
python3 $S/prose.py check -F msg.txt --pass <token>
```

It prints only the result block, holding the trailer for this commit:

```text
=== prose result ===
Prose: ✓ 4d593e935186:9138830a72a2
=== prose open decisions: 0 ===
=== end prose ===
```

## The cold read

You read your own text knowing what you meant, so you fill its gaps without
seeing them. Before a text is signed, an agent that has never seen the
conversation reads it and reports every place it stopped, reread, guessed or
could not tell why. For each text it also says in one line what it
understood that text to state, because a reader who misreads with confidence
never stops. The line says:
- who or what does each thing;
- whether it always happens, or only in some case;
- whether the code does it, or someone else could make it happen.

**What gets one:** every comment block the change adds to or edits, read
whole even when one line changed; every YAML prose string or list of them it
adds to or edits, read whole with the key lines it is nested under; every doc
or spec passage it adds to, except text copied unchanged from its source
(*Carried text*, below); and every post, whatever its length, except a pull request body
posted inside a review round, whose cold read comes at the hand-back (see
[Posting](#posting)). The commit message gets none, so a commit that
changes no comment or doc signs without one. A doc that git diffs as
binary is skipped, since prose cannot read it. So is verbatim text: a file
`.gitattributes` sets `prose-verbatim` on, and a doc's block between
`prose:verbatim begin` and `prose:verbatim end` marker lines. Verbatim text gets no
pass and no cold read, so nothing is asked, and the trailer says how many
files and blocks were skipped. Mark text verbatim when a person asks, and
offer to when they seem annoyed that the pass would change some text. Never
mark text you are writing, since it needs the pass, and never without the
person's yes. Nothing enforces either rule, but the declaration shows in the
commit, and anyone can undo it.
[reference.md](reference.md#verbatim-text) has the details.

**Carried text gets no cold read, and you must not reword it.** Carried text
is a sentence copied unchanged from its source. Only these texts have a
source:
- **A requirement under `## MODIFIED Requirements`** in an open change's delta
  spec. Its source is the requirement it modifies, as the specs in force on
  the default branch hold it.
- **What a commit that archives a change adds to a spec in force.** Its source
  is the archived delta.
- **A body signed with `--edits`** (see [Posting](#posting)). Its source is
  the body it replaces.

`check` and `sign` find carried text themselves. When the change adds nothing
else to a doc or spec, or to the body, they ask for no cold read of it.
Otherwise the brief shows carried text between `[carried <token>]` and
`[/carried <token>]`, as context. Leave that text as it is, since a reworded
copy no longer matches its source. The signing call drops a finding that
quotes only carried text, so don't answer it.
[reference.md](reference.md#carried-text) has the details.

**A merge's change is only what the merge itself changed:** the passages where
the staged result differs from every parent, exactly the hunks `git show`
prints for the merge (`git diff --cc`), such as a conflict resolution or an
edit neither branch made. Text the result takes unchanged from a parent is not
listed, except a line one parent lacks within those hunks' 3 lines of context,
such as a clean change from the merged-in branch. This covers a merge in
progress and `--amend` of a merge commit.

**How.** Run the signing call as usual. When it has something to read cold and
you pass no report, it signs nothing, keeps the token and exits 5. It prints a
brief between `=== cold-read brief ===` lines, on stdout for `check` and on
stderr for `sign`, and then a `Brief file:` line naming the file it saved the
brief in. The brief is [cold-read.md](cold-read.md), then the line the
report must start with, then each text with its reader's goals: a comment or
doc by its file and lines, a post quoted in full. The brief file goes on
with the staged lines each item needs, its section or the code it sits on,
so the reader needs nothing else.

1. Give a new subagent only the brief file's path, telling it to read the
   file and follow it. In Claude Code, start it as the `Explore` agent type,
   with `model` set to the model you run on, never a cheaper one; on another
   host, start a fresh general agent. Don't copy the brief into its prompt:
   a retyped brief can drop or repeat lines. Add nothing: not the
   conversation, not what the text is meant to say, not a summary of the
   change.
2. Save its report, as it wrote it, to a file outside the commit, such as
   `cold-read.txt` beside `msg.txt`. The brief asks for one line per
   finding, quoting the words the finding is about, one line for each
   item read straight through, and one understood line for every item:

   ```text
   cold-read <token>
   Finding 1, item 1, guessed: «It runs there» What runs, and where?
   Item 1, understood: The worker runs each command in its own clone.
   Item 2: read straight through.
   Item 2, understood: A person may rerun a failed upload; nothing retries it.
   ```

   If the signing call refuses the report itself, because a line is not in
   the brief's form or an item has no line, give the same brief file to
   another new subagent. Never edit a report or ask its reader to rewrite
   it: a reader revising its own report is no longer reading cold.

3. Fix each place the report names with the first fix that works of
   those [rules.md](rules.md)'s step 4 lists: a cut, a move, or a
   rewording. Restage. Compare each
   understood line with what you meant, and fix the item where they differ.
4. Answer every finding and every understood line in a dispositions file
   beside the report, such as `dispositions.txt`. Its first line binds it to
   the same token; then one line per finding, and one per item:

   ```text
   dispositions <token>
   1. fixed
   Item 1: matches
   Item 2: fixed
   ```

   `fixed` means you changed the item: the one the finding is in, or the one
   the understood line describes. For a doc passage, a change to any line
   the brief copies with it counts. A finding also counts as fixed when the
   words it quotes are nowhere in the item's file any more, even if you
   edited them on a line beside its item. `matches`
   means the understood line says what you meant on all three points above.
5. **A person decides every kept finding and understood line.** To keep one
   is to leave its item as it is: for an understood line, although it shows
   a meaning other than yours. For each one you would keep, ask a person one
   question through your host's interactive picker (in Claude Code, the
   `AskUserQuestion` tool): show the quoted words and the cold reader's note,
   or its understood line beside what you meant, and your reason, with two
   options. "Fix it": rewrite the passage, restage it, and make its line
   `fixed`. "Keep as is": make its line `kept (asked): <reason>`. The token
   stays unspent. `(asked)` is your statement that a person answered; the
   script cannot check it.
6. Run the signing call again, `--pass <token>` as before, adding
   `--cold-read cold-read.txt --dispositions dispositions.txt`. After
   fixing, never run the call without `--pass`: it issues a new token, and
   a new token needs a new cold read. Your fixes are not read cold again.

**When you cannot ask** (you are a subagent or a background job, or your host
has no picker), don't sign or commit. Write each line you would keep
without `(asked)`, as `<n>. kept: <reason>` or `Item <n>: kept: <reason>`,
and run the signing call anyway. It refuses, keeps the token, and names each
kept line (a finding with its quote and the cold reader's note, an
understood line with its text) with your reason, then the paths of the
report and the dispositions file. Leave the change staged and put that
message, whole, in your result. Whoever receives it asks the person, edits
the dispositions file and runs the signing call before the token's 2 hours
are up.

After any cold read, the `Prose:` value ends with its counts, which the
script mints. When the signing call refuses (exit 2), its message says why.
The refusal rules, the reuse of a cold read on a re-sign of the same tree, and
what to do **without subagents** are in
[reference.md](reference.md#cold-read-counts-refusals-reuse-and-hand-back)'s
*Cold read: counts, refusals, reuse and hand-back*. Without subagents, read
that section before anything else: when a caller or workflow stage reads your
result, you hand the brief back and never read it yourself.

## Committing

Every commit carries `Prose: ✓ <tree>:<message>`, because every commit has a
message a reviewer reads. The two hashes bind it to the staged files and the
final message as they were when the signing `prose check` ran. After a cold
read, the value ends with its counts (see [The cold read](#the-cold-read)),
and, for a compaction, with the files compacted (see
[compaction.md](compaction.md)).

Commit through the shared commit script, with nothing staged or edited
between the signing call and the commit. Pass the block's `Prose:` value (the
text after `Prose: `) with `--verified-value`, and the message file you
signed with `--message-file`:

```sh
C=$S/../../../lib/commit-trailer/commit-with-trailers.sh
$C --verified-value $S/verify-staged.sh Prose "✓ 4d593e935186:9138830a72a2" \
   --co-authored-by "<co-author>" --message-file msg.txt --
```

The file keeps the message off the command line, so apostrophes, quotes and
`$` in it are safe. Its first line is the subject, the next line must be
blank, and the rest is the body. Passing the message as two words instead,
`-- "<subject>" "<body>"`, still works.

Just before it commits, the script runs `verify-staged.sh`, which refuses the
commit if the staged files or the message no longer match the trailer. If it
refuses, run both calls again and pass the new value. When only the message
changed, the new signing call reuses the cold read (*The cold read*).

**When the hook reports a commit,** it names the commit and the reason:

- no `Prose:` trailer, or one that is not `✓ <tree>:<message>`: the pass did
  not run through `prose check`;
- `mismatch:`: the message changed after the check;
- `tree:`: the staged files changed after the check.

Run the pass and both calls again, and ask before rewriting a pushed commit.

**With bug-hunter or spec-check installed, or to amend,** read
[reference.md](reference.md#committing-with-other-skills-trailers-and-amending)'s
*Committing with other skills' trailers, and amending*.

## Posting

Posted text ends with a signed footer, such as `prose ✓ 3f2a91`, which a hook
checks before the post goes out. Post only text that went through `sign`,
exactly as `sign` printed it. The first call prints the rules and the token on
stderr, and nothing on stdout:

```sh
python3 $S/prose.py sign --goals "approve the change"
python3 $S/prose.py sign --pass <token> < body.md > signed.md
gh pr create --title "..." --body-file signed.md
```

The second call, with `--pass`, may pass the same goals or none, and refuses
other goals.

One poster is exempt: the answer service of the inquisitor skill, which
posts a person's answers to agents' questions through a bot account, the
relay. It runs the relay's script itself, not through an agent's tool
call, so this hook never sees its posts, and none carries a prose footer.
A relay post holds the person's answer word for word as they confirmed
it, so a pass would change their words; an automatic post, one starting
`Recorded answer: ` or `Inquisitor: `, has text the service fixes. Any
post you send yourself still needs the pass, even one quoting a person.

If shared-skills' post reader is missing, as after a broken install, the
hook cannot read what a tool call posts. It then blocks every tool call
that may post: any shell command whose text holds the word `gh`,
`discord_bot.py` or `linear_app.py`, and any GitHub MCP call. Its message
says how to reinstall shared-skills.

**To edit part of an issue's or a pull request's body,** pass its URL on the
signing call:

```sh
python3 $S/prose.py sign --pass <token> --edits https://github.com/o/r/issues/5 < body.md > signed.md
```

`body.md` holds the whole new body. `sign` reads the old body from GitHub, and
only sentences the old body lacks are read cold. An edit that only cuts needs
no cold read. Leave `--edits` out when you write a body afresh, as you do when a
pull request gets a new reader, so that the whole body is read cold.

**A pull request body is written when it gets a first-time reader:** when a pull
request whose body was never written goes to anyone for review, the
person you work for included, and again for each new reader who joins
after someone has read it. Never update a body for someone who has read
it: they won't reread it. Until its first reviewer, the body holds two
things only. First, link lines: a line
starting with `Closes #N`, or another of GitHub's closing keywords, for
each issue the pull request closes, and one starting with `Part of #N`
for each it partly implements. GitHub and the sequencer, which orders
open pull requests, tie a pull request to its issue through these lines;
a `Part of` mid-sentence ties it to nothing. Second, any block a tool writes between its own markers, such as
`<!-- sequencer:begin -->` … `<!-- sequencer:end -->`, since the tool keeps
it current. Anything more would go stale before anyone read it. For each
first-time reader, start a subagent that has
not seen the work to write the body from whichever of the specs, decision
records, code and `tasks.md` the repository has. It is an introduction for
a first-time reader, naming the pull requests or OpenSpec changes this one
builds on, and keeps the link lines and marked blocks. Each new reader gets a body written
afresh, never an update of the last one, since an update carries stale
text forward. Nobody rewrites it for the merge, except in a repository
that squash-merges: there the body becomes the squashed commit's message,
so whoever merges rewrites it as that commit message. Never point an
agent's brief at a body as a record of what is settled: nobody keeps a
body current.

**The title is kept current.** The agent that pushes an implementation
onto a pull request that held only a spec updates its title in the same
turn, dropping wording such as "specification only".

**A pull request body is cold-read at a hand-back,** not at each edit. A
hand-back is `gh pr create` (not a draft, unless it requests a review),
`gh pr ready`, `gh pr edit --add-reviewer`, or the GitHub MCP's equivalents;
a review round is your work between two of them. A body posted inside a
round, by `gh pr create --draft` or `gh pr edit`, still gets the pass: sign
it with `--defer-cold-read` on the signing call, and its footer ends `(cold
read deferred to the hand-back)`. The hook refuses that footer on any other
post. Before `gh pr ready` or `--add-reviewer`, it reads the pull request's
body from GitHub, when the call names its pull request (by URL, `-R` or
`GH_REPO`) or gh is the whole command, and blocks the hand-back while that body
still defers its cold read: sign the body without `--defer-cold-read`, post
it with `gh pr edit`, and hand back again.

**After a hand-back,** a hook prints `current-state pass due for: ...`. Do
that final pass at once, without asking first: fix any doc the pull request
changes, and its title, that still describes work as unfinished or to
come. Ask a person only before such a fix would delete a result or decision
the text states. The hook's note then says one of four things about the body:

- *Leave the body as it is*: the body has been written, and the call
  requested no reviewer, or none but the author and bots. A bot,
  `@copilot` or a login ending in `[bot]`, reviews the diff whatever the
  body says.
- *Pull request body due*: the body holds only link lines and marked
  blocks, whoever reviews; or a review was requested from a person other
  than the author, bots aside.
  Have the body written afresh, as above, and sign it without
  `--defer-cold-read`.
- *Pull request body due if* a review was requested from anyone but the
  author: the hook could not work out who the author is. Compare the
  reviewers it names with the pull request's author
  (`gh pr view --json author`); if any differs, treat it as a body due.
- *This hook could not read the body*: if it holds only link lines and
  marked blocks, treat it as a body due; otherwise leave it as it is.

**After a pull request is created,** draft or not, the same hook reminds
you to add link lines when its body has none. A pull request with no
issue needs none.

Run `gh` as the whole command with `--body-file <file>` or `--body '<text>'`;
other shapes are blocked
([reference.md](reference.md#posting-through-gh)'s *Posting through gh*).
Any edit after signing breaks the footer, so sign again.

The hook reads posts through the shared post reader in `.agents/lib/gh-shell/`.
When that reader is missing, the hook blocks every call that may post,
judged by its text:

- a command whose text holds the word `gh` or discord-bot's script;
- a command whose text holds the word `api` after `github_app`, or after
  python and then a `$` or backtick, since a github-app `api` call
  holds no `gh`;
- a GitHub MCP tool; and on Cursor, any tool of an MCP server whose name
  holds "github".

## Never

- Skip the pass because the text is short.
- Type a trailer or footer by hand. It is valid only when a script produces
  it.
- Run the signing call before the pass is done. The rules are printed for the
  rewrite between the two calls.
- Change the cold-read brief, or add to it, before giving it to the cold
  reader.
