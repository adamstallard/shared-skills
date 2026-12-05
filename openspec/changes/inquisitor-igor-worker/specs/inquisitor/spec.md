## ADDED Requirements

### Requirement: An Igor is an igor teammate, and its worker does an item

The skill SHALL treat as an **Igor** one of the igor project's AI teammates,
and as its **worker** the agent that Igor starts to do an item, a piece of
work such as an issue or pull request that the Igor holds. **The item's
repository** SHALL be the GitHub repository holding the item or, for a
Linear issue, the repository igor runs the item's work in. **The item's
visibility** SHALL be its repository's, or private for a Linear issue.

#### Scenario: A Linear item's repository is the one its work runs in

- **WHEN** an Igor works a Linear issue, and igor runs that work in
  `o/web`
- **THEN** the item's repository is `o/web`, and the item counts as
  private

### Requirement: An Igor's handback comment hands its item back

**An Igor's handback comment** SHALL be the comment in which an Igor hands
an item back to a person, holding what its worker reported. It SHALL count
as no post, since the Igor sends it through its own code, which no tool
hook sees. Under a question in a Linear
handback, a line holding only one mention SHALL be that question's tag
line.

#### Scenario: A handback comment is no post

- **WHEN** an Igor posts a handback comment on a Linear issue, with a line
  holding only `@maya` under its worker's question
- **THEN** no hook of the skill judges the comment, and the question tags
  Maya

### Requirement: An Igor's run is as igor defines it

An agent SHALL count as **inside an Igor**, or working **during an Igor's
run**, as igor PR #216 defines "during a run": when it works for an Igor
under that Igor's role, as a worker on an item or as the Igor itself
running the filters on a question that stopped its work. The script then
runs in **Igor-worker mode**. An Igor's **role** SHALL be its job as igor
defines it, such as `reviewer`, which sets the repositories it works.

#### Scenario: An Igor's own filtering is part of its run

- **WHEN** an Igor in the `reviewer` role runs the filters on a question
  that stopped its work
- **THEN** the script runs in Igor-worker mode, as it does for that Igor's
  worker

### Requirement: The script tells an Igor's run by IGOR_RUN

The script SHALL tell an Igor's run only by the exact name and value of
`IGOR_RUN`: `worker` marks a worker's run, `igor` the Igor's own
inquisitor run, anything else no run. In either run it SHALL read no lore
clone, search lore as *In an Igor's run, filter 1 searches through igor*
says, push as *No worker or Igor-started run pushes to a questions branch*
says, and print that it runs as in an Igor's run. Outside a run, filter 1 SHALL need no Igor role,
configuration or running Igor.

#### Scenario: A run is told by IGOR_RUN

- **WHEN** filter 1 runs with `IGOR_RUN=igor` in its environment, the
  plain marker igor sets (igor PR #216's `task-execution` spec)
- **THEN** the search reads no lore clone, searches lore through `igor
  lore-search`, the script pushes nothing to a questions branch, and the
  script's output says it runs as in an Igor's run because `IGOR_RUN` is set

#### Scenario: Only the exact name and value of IGOR_RUN mark a run

- **WHEN** a session's environment holds `IGOR_RUN_TOKEN` (the token of an
  Igor seat, a person's Claude subscription lent to Igors) or another name that starts with `IGOR_RUN`, and no `IGOR_RUN`, or
  holds `IGOR_RUN=yes`
- **THEN** the script counts the session as outside any Igor's run

#### Scenario: A headless session without IGOR_RUN searches lore

- **WHEN** a session with no person in it, such as a scheduled agent, runs
  filter 1 with no `IGOR_RUN` in its environment
- **THEN** the script counts it as outside any Igor's run, and searches
  the configured lore clones

### Requirement: In an Igor's run, filter 1 searches through igor

During an Igor's run, filter 1 SHALL search lore and the questions branch
only through `igor lore-search`, the read-only command igor PR #216's
lore-firing requirement *An Igor runs its worker's lore searches*
defines, passing the question as the scenario below gives, and show the labelled results it
returns. If the command fails, the search SHALL search no lore and say so.

#### Scenario: The question reaches igor lore-search on standard input

- **WHEN** filter 1 runs in an Igor's run
- **THEN** the script runs `igor lore-search` with no argument and the
  question on standard input, as that igor requirement has the command
  take it

#### Scenario: An Igor worker whose igor search fails searches no lore

- **WHEN** an Igor worker runs filter 1, and `igor lore-search` fails
- **THEN** the search covers no lore, and its output says lore was not
  searched

### Requirement: In an Igor's own run, a questions branch igor may not have searched is named

In an Igor's own inquisitor run, filter 1 SHALL name as not searched the
questions branch of a question's repository unless that repository is
the one the run's checkout's `origin` remote names, compared ignoring
case: `igor lore-search` covers only the run's item's repository, which
the script takes to be that one, and the Igor's lore repository.

#### Scenario: Another repository's questions branch is named not searched

- **WHEN** an Igor's own run, in a checkout of `o/web`, runs filter 1 on a
  question about `o/api`, and `igor lore-search` succeeds
- **THEN** the search output says `o/api`'s questions branch was not
  searched
- **AND** for a question about `O/Web` it names no questions branch

### Requirement: A run's lore search keeps to the Igor's lore repository and scope

During an Igor's run, igor's search, which igor builds, SHALL cover only the
lore repository the Igor injects lore from, its checkout and questions branch, and the item's
repository's questions branch, read as *The Igor reads questions branches
with the script* says. It SHALL keep to the role's scope, the `project:`
entries of each repository the role works, and the item's visibility.

#### Scenario: A run's search keeps to the role's scope and the item's visibility

- **WHEN** an Igor's role works the private `o/api` and the public `o/web`,
  its run works an item of `o/web`, and its public lore repository holds
  `project:api` and `project:web` entries, a question file naming the public
  `o/doc` and a miss file naming the private `o/api`
- **THEN** `igor lore-search` returns the `project:web` entry and, as
  input, the `o/doc` file. The role's scope covers `project:api`, but the
  item's visibility hides that entry and the `o/api` file, both about a
  private repository
- **AND** it returns nothing from any lore repository but the one the Igor
  injects lore from

### Requirement: The Igor reads questions branches with the script

During an Igor's run, the Igor SHALL run `branch-search`, from the version of
the script its worker has, with its own credentials and naming the run's item, on the
item's repository's questions branch and its lore repository's, and return
the output to the worker over `igor lore-search`'s channel. The worker
SHALL NOT fetch either branch or judge its files itself. A call that fails or times out
SHALL be reported as a source not searched.

#### Scenario: A worker's search gets the item's questions branch from its Igor

- **WHEN** an Igor worker on an item of `o/api` runs filter 1 on a question
- **THEN** the Igor runs `branch-search` for `o/api` with its own
  credentials, and the worker's search shows the hits it returns, labelled
  as the script labelled them, having fetched nothing itself

#### Scenario: A failed branch search is named as not searched

- **WHEN** the Igor's `branch-search` call fails or times out
- **THEN** the worker's search output says the item's repository's
  questions branch was not searched

### Requirement: The Igor runs the skill's scripts only under igor serve

igor SHALL run `branch-search`, `miss-check` and `file-answer` only
under `igor serve`, whose worker runs as a user of its own (igor
PR #175), since under `igor run` the worker is the Igor's own user and
could rewrite those scripts. Under `igor run` the Igor runs none of them,
so the worker's search names the item's repository's and the lore
repository's questions branches as not searched, a miss check counts as
failed, and no later run gets a file's answer.

#### Scenario: Under igor run, the Igor runs no branch search

- **WHEN** an Igor worker runs filter 1 under `igor run`
- **THEN** the Igor runs no `branch-search`, and the worker's search
  output names the item's repository's and the lore repository's
  questions branches as not searched

### Requirement: A branch search takes the item it is for

The `branch-search` command SHALL take the item's repository as `--item`,
with `--linear` for a Linear issue, and then apply *Given an item, a file
about another repository is input*.

#### Scenario: Given an item, the branch search hides and labels files for it

- **WHEN** `branch-search` is run with `--item o/web`, `o/web` being
  public, on a public lore repository's questions branch, and two files
  match: a `decision` file that would count, about the public `o/doc`, and a file
  about a private repository
- **THEN** the first is an `input` hit whose `reason` is `unconfirmed`, as
  for any file about another repository, and the second is in no hit
- **AND** with `--linear` added, the item counts as private, so the
  second is shown too, as an `input` hit whose `reason` is `unconfirmed`

#### Scenario: A search for an item sees its own repository's questions branch

- **WHEN** `branch-search` runs with `--item o/api` on `o/api`'s questions
  branch, the visibility of `o/api` cannot be read, and a log file there is
  about `o/api` and asked from `O/api`, the same repository in other letter
  case
- **THEN** the file is shown, though a file more private than the item
  would be hidden

### Requirement: Given an item, a file about another repository is input

Given an item, the branch search SHALL show a questions-branch file whose
`repository` key names a repository other than the item's only as input,
labelled unconfirmed, whoever its `answered_by` names, because an agent
steered by text in its item could name any repository in a file it logs.
It SHALL leave out each file more private than the item's visibility.

#### Scenario: A file about a repository other than the item's is input

- **WHEN** given an item in `o/web`, a questions-branch
  `decision` file whose `repository` key names `o/api` matches the question,
  and its `answered_by` has write access to `o/api`
- **THEN** the search shows the file as input, labelled unconfirmed
- **AND** a file about the organization, holding no `repository`, is not
  about another repository, so this rule leaves it to the other checks

### Requirement: A file the item's visibility hides still supersedes

A file more private than the item SHALL still count and supersede
as any other file does, and the search SHALL show nothing of it.
A visible file that the hidden file answers SHALL show as unanswered, because
the hidden answer can't be used on the item, while asking again on that item gets
one that can. An older visible file in its hash group SHALL be shown as
input, labelled as superseded; the label alone shows that a newer answer
exists.

#### Scenario: A hidden newer answer supersedes a visible older one

- **WHEN** a branch search for the public item `o/web` finds two
  `decision` files with the same question that would each count, the
  older asked from `o/web` and the newer from the private `o/priv`, and
  the newer names in `answers` an unanswered file asked from `o/web`
- **THEN** it shows the older as input, labelled as superseded, shows
  nothing of the newer, and shows the named file as unanswered

### Requirement: The Igor checks a reply's miss file for its worker

The Igor SHALL run `miss-check`, in the script version its worker runs and
with the Igor's own credentials, for the reply the worker names, and return
the output over `igor lore-search`'s channel. The worker SHALL act on the
reply only when `backed` is `true`, and a failed or timed-out call SHALL
leave the reply input.

#### Scenario: A worker acts on a reply its Igor found backed

- **WHEN** an Igor worker's question about `o/api` has a reply starting
  `Inquisitor: question 1: filter 4`, and the Igor's `miss-check` for `o/api` prints
  `backed` as `true`
- **THEN** the worker chooses one option and records what it chose and
  why, as filter 4 says, having fetched nothing itself

#### Scenario: A failed miss check leaves the reply input

- **WHEN** the Igor's `miss-check` call fails or times out
- **THEN** the reply is input to the worker, and the question stands

### Requirement: The Igor runs a worker's miss check only where an agent would look

The Igor SHALL run a worker's `miss-check` only on the repository its
handback record's concerns lines name for the question the reply
answers, since injected text could make a worker name one where an
attacker can push a backing miss file. Reading the reply by id, the Igor
takes it as answering the question its `question <n>: ` numbers. If that
question's concerns lines name another repository, or the reply's `Re: `
line links no handback of the Igor's, the reply stays input.

#### Scenario: A miss check on a repository the question never concerned is not run

- **WHEN** an Igor worker on an item of `o/api` asks for `miss-check` on
  `o/other` for a reply to a question whose handback, by the Igor's
  handback record, carried `Concerns: o/api`
- **THEN** the Igor runs no `miss-check`, and the reply is input to the
  worker
- **AND** so it does for a reply whose `Re: ` line links another
  handback, whatever the worker's copy of the reply says

### Requirement: An Igor worker's search covers only its working tree beyond lore

Apart from its lore search, an Igor worker's filter 1 search SHALL run as
in any session, but cover only the worker's working tree and report every
other source as not searched.

#### Scenario: An Igor worker's search reports sources beyond its working tree as unsearched

- **WHEN** an Igor worker runs filter 1 on a question
- **THEN** beyond what `igor lore-search` returns, the search covers only
  the decision documents in its working tree, and reports every other
  source, GitHub's issues included, as not searched

### Requirement: A lore decision record counts

Filter 1 SHALL count an `accepted` decision record by igor's scribe, at the
path igor PR #202 sets, on the default branch of a lore repository it
searches, as an answer to a question about a repository or collective that lore
repository serves.

#### Scenario: A lore repository's accepted decision record is an answer

- **WHEN** an `accepted` decision record at the path igor PR #202 sets, on
  the default branch of the team's lore repository, which serves `o/api`,
  answers a question about `o/api`
- **THEN** the search shows it, and filter 1 treats it as an answer

### Requirement: An Igor's handback declares its questions as a post does

An Igor's handback comment SHALL keep every `?` inside one of the regions
of *An agent's post declares its questions in three regions*: an item
under a question or deferral label, or text a `(not a question)` line
covers. The answer service reads it by those regions, and no hook checks
it, since no hook sees it sent.

#### Scenario: An Igor's handback lists its question and labels a quote

- **WHEN** an Igor's handback asks its worker's one question and quotes
  a log line holding a `?`
- **THEN** the question is the only item under "Open questions", with
  any tag line under it, and a `(not a question)` line follows the quote

### Requirement: An Igor writes the concerns line of a question in its handback

In an Igor's handback comment, the Igor SHALL write each question's
concerns line as *A question in a post or message names what it
concerns on a line of its own* sets for a post. It SHALL keep each
person-required line its worker's report put after a question.

#### Scenario: An Igor's handback names the repository a question concerns

- **WHEN** an Igor posts a handback on an item of `o/web` asking its
  worker's question about `o/api`
- **THEN** the Igor puts `Concerns: o/api` after the question

#### Scenario: An Igor's handback keeps a question's person-required line

- **WHEN** a worker's report holds a question whose second call named
  spec-trace as requiring it, with spec-trace's person-required line after
  it, and the Igor posts the handback asking it
- **THEN** the handback carries that line after the question

### Requirement: A flagged run's handback comment asks no question

A **flagged run** SHALL be an Igor's run that igor PR #216 counts as
flagged: one whose worker met a question with a category, whether or not
that question stopped it, or that ended without the worker's completed
report. Its Igor's handback comment SHALL
ask no question; igor PR #216 sets what the Igor does
with the question that flagged or stopped the run.

#### Scenario: A run that ends without its worker's report is flagged

- **WHEN** an Igor's worker ends its run without its completed report,
  holding a question that survived the filters
- **THEN** igor counts the run flagged, and the Igor's handback comment
  asks no question

### Requirement: No worker or Igor-started run pushes to a questions branch

No Igor worker, and no inquisitor run an Igor starts itself, SHALL push
anything to a questions branch, a citation included. igor PR #216's
lore-firing spec sets every rule for a run's citations, in
[*An Igor publishes the citations its worker reports* and the three
requirements after it](https://github.com/adamstallard/igor/blob/fb8a074f347bd5637423d892c43263bc49f1784d/openspec/changes/lore-search/specs/lore-firing/spec.md#L394-L477)
on.

#### Scenario: An agent pushes no citation during an Igor's run

- **WHEN** during an Igor's run, filter 1 stops a question with no category
  with an `active` lore entry
- **THEN** the agent pushes no citation itself; igor's rule sets how a
  worker reports the citation, which reported citations the Igor pushes,
  and when

### Requirement: An Igor's run reports the questions-branch files it would push

A worker, and an inquisitor run the Igor starts itself, SHALL report each
question file and miss file it would push to a
questions branch, a repository's or the lore repository's. igor PR #216's
*An Igor publishes the questions-branch files its worker reports* sets
which of them the Igor pushes, and when.

#### Scenario: An Igor worker's question files are pushed by its Igor

- **WHEN** an Igor worker asks, in its handback comment, a question about
  the item's repository and one about the organization, and later logs a
  miss about another question about the organization
- **THEN** its report holds the two question files and the miss file
- **AND** its Igor pushes the first to the questions branch of the item's
  repository, and the others to the lore repository's

### Requirement: A worker's question about a more private repository is asked on that repository's questions branch

When an Igor worker's question concerns a repository more private than its
item's, the Igor SHALL push the question file to that repository's
questions branch at the run's handback, with no `asked_in`. The file SHALL
tag whom *A worker's question on a more private repository tags someone
who can answer it* names. The handback SHALL
say only that the work waits on a question recorded elsewhere. A failed
push SHALL leave the question in the run's report.

#### Scenario: A public item's question about a private repository goes to its branch

- **WHEN** an Igor worker on an issue of the public `o/web` has a question
  about the private `o/api`
- **THEN** its handback comment says only that the work waits on a question
  recorded elsewhere, and its Igor pushes the question file, with no
  `asked_in`, to the questions branch of `o/api`

#### Scenario: A question the Igor cannot push stays in the report

- **WHEN** the Igor cannot push to the questions branch of `o/api`
- **THEN** the handback comment says only that the work waits on a question
  recorded elsewhere, and the question stays in the run's report, pushed
  nowhere

### Requirement: A worker's question on a more private repository tags someone who can answer it

In the question file it pushes for a worker's question on a more private
repository, the Igor SHALL tag the person *A question in a post tags one
person who can decide, if there is one* names for a question about that
repository. When that rule names no one, the file SHALL tag no one, the
Igor's own login included, and carry the fixed untagged tag line of *A
question no candidate can decide turns to the session's login*.

#### Scenario: The private question's file tags someone with write access to the private repository

- **WHEN** an Igor worker on an issue of the public `o/web` that is
  assigned to `zed` has a question about the private `o/api`, `zed`
  cannot write to `o/api`, and the `.inquisitor/reviewers` file of
  `o/api` lists `alice`, who can write to it
- **THEN** the file's question tags `alice`, never `zed`
- **AND** when neither the approver of a related decision, nor a listed
  reviewer, nor the last committer to the files it concerns can write to
  `o/api`, the question tags no one, with the fixed untagged tag line

### Requirement: The script prints one questions-branch file's answer

The script's `file-answer` command SHALL take a repository and the date
and 6-hex-digit suffix of a file name on its questions branch, and print
one JSON object holding only that file's answer, as *A named file's answer
is the newest answer file naming it* decides it, or `null` when it has
none. When not exactly one file on the branch has that date and suffix, it
SHALL exit with an error and print no `answer`.

#### Scenario: The file answer prints the named file's answer and nothing else

- **WHEN** `file-answer` is run for `o/api` and the date and suffix of a
  question file tagging `alice`, and two answer files name that file in
  `answers`, both passing every other check: the older answered by
  `alice`, the newer by `bob`, whom the file does not tag
- **THEN** it prints `{"version": 1, "answer": "<alice's answer>"}`, since
  only the tagged person's file can be its answer, and no other field: no
  answer file's name, path or author
- **AND** when it cannot read the branch, or no single file has that date
  and suffix, it exits with an error and prints no `answer`

### Requirement: A later run gets only the answer to its Igor's question on a more private repository

On each later run on an item, for each question file the Igor pushed for
it to a more private repository, the Igor SHALL run `file-answer` with that
repository and the file name's date and 6-hex-digit suffix, which the Igor
records at the push, and pass any answer to the
worker as from a more private repository and not to be quoted in the item.
The run SHALL be shown nothing else from that branch, since the item's
readers may not read that repository.

#### Scenario: A later run receives the answer to its private question, and nothing else

- **WHEN** a later run starts on the issue of the public `o/web` whose
  question its Igor pushed to the questions branch of the private `o/api`,
  and that question file has an answer, as *A named file's answer is the
  newest answer file naming it* decides
- **THEN** `file-answer` for that file prints
  `{"version": 1, "answer": "<the answer>"}`, and the Igor passes the answer
  to the worker, saying it comes from a more private repository and must
  not be quoted in the item
- **AND** the run's `branch-search` still shows no file from the questions
  branch of `o/api`

#### Scenario: An unanswered private question passes nothing to the run

- **WHEN** no answer file that counts names the question file
- **THEN** `file-answer` prints `{"version": 1, "answer": null}`, and the
  Igor passes the worker nothing from `o/api`

### Requirement: A worker logs no answer, and its Igor writes it from the comment

A worker on an item whose handback question a person answered in a
GitHub comment SHALL report to its Igor a new questions-branch log
file whose `answer_link` names that comment. The Igor
writes the answer from the comment. It sets that file's `authority` by *An
answer is a decision only from a person with write access*, its `answered_by`
and `recorded_in` (the comment's URL) as the `log` command would, and its
`answers` to the handback question's log file.

#### Scenario: A worker re-working an answered handback reports the answer

- **WHEN** a person answers, in a comment on the item, the organization
  question an Igor worker asked in its handback comment, and a worker
  re-works the item
- **THEN** the worker pushes nothing, and its report
  holds a new log file, beside the unanswered one, holding the question and
  an `answer_link` to that comment, and no answer
- **AND** the Igor, pushing the file, writes the comment's text as its
  answer, an `authority` and `answered_by` as the `log` command would give
  for that comment's author, and `answers` naming the handback question's
  log file

### Requirement: No log file records a flagged run's question

No log file SHALL record the question that stopped a flagged run, from that
run or a later one, since the run's handback asks no question to log.

#### Scenario: A flagged run's question is logged nowhere

- **WHEN** an Igor worker's run stops on a question it would ask in its
  handback comment, and the run is flagged
- **THEN** no log file records that question, from that run or from a later
  run on the item, and the Igor pushes none

### Requirement: The log command in Igor-worker mode writes no answer

In Igor-worker mode the `log` command SHALL read no comment and write none
of the keys an Igor refuses in a worker's file (scenario *A file an Igor
pushes names where it was asked from*); its Igor writes those it needs.

#### Scenario: In Igor-worker mode the log command reads no comment

- **WHEN** the `log` command runs under `IGOR_RUN=worker` with an answer
  whose `answer_link` names a comment
- **THEN** it makes no GitHub call, and the log file it writes holds the
  `answer_link` but no answer, `authority` or `asked_in`; its Igor writes
  the answer before pushing the file

### Requirement: A later Igor run names the answered file only from the Igor's record

A later Igor run SHALL learn which file an answer answers only from the
Igor's handback record. That record SHALL hold, for each
posted question, its number as *A numbered Inquisitor reply is about the
item at that number* counts, its hash, its concerns line or that it
had none, the repository its file went to, and any pushed file's date
and suffix, but no question's text. Unless exactly one file on that
repository's questions branch has that date and suffix, the Igor SHALL
write no `answers`.

#### Scenario: The Igor's handback record holds no question text

- **WHEN** an Igor posts a handback asking a question about `o/api` and
  pushes its file to the questions branch of `o/api`
- **THEN** its handback record holds the question's number, its hash, its
  concerns line, `o/api`, and the file name's suffix and date, and not the
  question's text
- **AND** in a handback whose open-questions section lists a deferred
  item, one begun by a label such as "Not in this change", before that
  question, the question's number is 2, since a deferred item
  keeps its place in the numbering

#### Scenario: A later run finds the file by the Igor's record

- **WHEN** an Igor's later run records a person's answer to a handback
  question whose record, kept by the Igor, holds the suffix and date of the
  questions-branch file the Igor pushed
- **THEN** the Igor writes the answer file naming that file in `answers`

#### Scenario: A later run with no named file writes no answers key

- **WHEN** an Igor's later run records a person's answer to a handback
  question whose record holds no suffix and date, though its comment's text
  names a file
- **THEN** the answer file holds no `answers`

#### Scenario: A later run with two matching files writes no answers key

- **WHEN** an Igor's later run records a person's answer to a handback
  question whose record holds a suffix and date, and two files on the
  questions branch carry that suffix and date
- **THEN** the answer file holds no `answers`

### Requirement: An Igor pushes a handback answer only for a question its record holds

For the log file a worker reports for a person's comment answering a
handback, the Igor SHALL push it only when both hold: its question's
hash is in the Igor's handback record, which the Igor checks without
reading the comment; and the comment, which `answer_link` names, is
newer than a handback comment of the Igor's on the same GitHub issue or
pull request whose record entry holds the hash. An answer on Linear is
never pushed.

#### Scenario: An answer to a question not in the handback record is not pushed

- **WHEN** a worker reports a log file whose `answer_link` names a person's
  comment on the item, for a question whose hash the Igor's handback record
  does not hold
- **THEN** the Igor pushes nothing for it

#### Scenario: An answer linked to an earlier comment or another item is not pushed

- **WHEN** a worker reports a log file for a question whose hash the
  Igor's handback record holds, and its `answer_link` names a comment
  posted before each handback comment that asked the question, or one
  on another issue or pull request, even a comment by a person with
  write access, which would otherwise be logged as their `decision`
- **THEN** the Igor pushes nothing for it

### Requirement: An Igor's worker writes a miss file only for a question a hit holds

An Igor's worker SHALL write a miss file only for a question that a hit of
the Igor's `branch-search`, on the questions branch the miss goes to, holds
as its `question`. It SHALL name the file as *Every miss file is named by
one hash* says. Where that rule hashes the log file's path, the path is that
hit's `path`, the first in byte order if several hits hold the question.

#### Scenario: A worker writes no miss file for a question no hit holds

- **WHEN** a person says a worker's question did not need asking, and no
  `branch-search` hit holds the question
- **THEN** the worker writes no miss file

### Requirement: During an Igor's run, the Igor proposes the run's lore entries

During an Igor's run, the agent SHALL open no lore pull request but put
each entry it would propose in the run's report, as it does each file it
would push, and the Igor SHALL open the pull request adding it as a
`provisional` entry, under *A lore pull request goes to a more visible
lore repository only once confirmed* and *A proposed lore entry's path,
fields and id follow igor's rules*, and never with the script's
confirmation option.

#### Scenario: A run's lore entry goes in its report

- **WHEN** during an Igor's run, a worker re-working an item judges the
  person's handback answer lore-worthy, and a configured lore repository
  serves the item's repository
- **THEN** the worker opens no pull request but reports the entry, and the
  Igor proposes it to that lore repository as a `provisional` entry

#### Scenario: The Igor proposes no run entry to a more visible lore repository

- **WHEN** a run's report holds a lore entry, the lore repository is
  public, and the repository the question concerns is private
- **THEN** the Igor opens no pull request for it, and says why: the pull
  request would need the script's confirmation option, which the Igor
  never passes

## MODIFIED Requirements

### Requirement: The repository a question concerns defaults to the current work's

When the agent cannot tell which git repository's code, docs or decisions a
question is about, **the repository the question concerns** SHALL be the one
holding the current work, which during an Igor's run is the item's
repository. A question clearly about another repository SHALL concern that one,
in a run too.

#### Scenario: A question whose repository the agent cannot tell concerns the current work's

- **WHEN** an agent working in `o/web`, or an Igor's worker on an item of
  `o/web`, cannot tell which repository's code, docs or decisions a
  question is about
- **THEN** the repository the question concerns is `o/web`

#### Scenario: In an Igor's run, a question about another repository names it

- **WHEN**, during an Igor's run on an item of `o/web`, the worker has a
  question clearly about the code of `o/api`
- **THEN** the repository the question concerns is `o/api`

### Requirement: Only four kinds of document are decision documents

A **decision document** SHALL be an OpenSpec document (a spec, a change or a
capability decision record, `openspec/specs/<capability>/decisions.md`), a
decision record igor's scribe writes at the path igor PR #202 sets, an
issue's decision block, or a lore entry, and nothing else. An issue's
**decision block**, stating what is decided, SHALL be the start of its body
before its first heading when that holds text, otherwise the first of its
sections whose heading starts with "Decision".

#### Scenario: A file outside the list is no decision document

- **WHEN** a repository's `NOTES.md` or `DECISIONS.md` states a choice that
  answers a question, and no file of the list does
- **THEN** filter 1 does not search it as a decision document, and the agent
  records no choice in it

#### Scenario: An issue's opening text is its decision block

- **WHEN** an issue's body opens with "Decided: use Go." before any heading
- **THEN** that sentence is its decision block

#### Scenario: An issue's Decision section is its decision block

- **WHEN** an issue's body starts with the heading `## Context`, and a
  later section is headed `## Decision`
- **THEN** its decision block is that `## Decision` section

### Requirement: Nothing about a repository goes somewhere more visible

Visibility SHALL rank private, then internal, then public. Nothing about a
repository SHALL go anywhere **more visible** than that repository, except
words the person confirms to the answer service, a handled file, and as these allow: *The answerer's confirmation can send a record somewhere more
visible*; *A later run gets only the answer to its Igor's question on a
more private repository*; *A lore entry that stops a question gets a citation file*; and answer-service's *A miss more visible than its thread
is pushed as a hash-only file*.

#### Scenario: A handled file may go to a more visible questions branch

- **WHEN** an answer service closes a question logged on the public
  `o/web`'s questions branch and asked from the private `o/api`
- **THEN** its handled file, holding only the day and the closed file's
  name, is pushed to `o/web`'s questions branch, though that branch is
  more visible than `o/api`

#### Scenario: A private repository's question goes to no internal or public place

- **WHEN** a question concerns the private `o/api`, and the agent could
  post it in an internal or a public repository
- **THEN** nothing about `o/api` goes to either, both being more visible

#### Scenario: A person's confirmed answer is relayed in its thread

- **WHEN** a person confirms, in their answer service, an answer that
  names the private `o/api`, to a question asked in a public repository
- **THEN** the answer service's relay identity posts it in that thread,
  in the words the person confirmed

#### Scenario: A person's confirmed decline note goes into its miss file

- **WHEN** a person declines, in their answer service, an agent's
  question about the public `o/web` with a note naming the private
  `o/api`, and confirms the decline with that note
- **THEN** the miss file on the questions branch of `o/web` holds the
  note as the person typed it

### Requirement: An unreadable visibility that changes an outcome is reported

When counting a visibility that cannot be read as *An unreadable
visibility counts against sharing* says changes what is posted, pushed
or warned about, the answer service SHALL say which repository's
visibility it could not read and how it treated it: in the preview of
an answer being confirmed, and otherwise where it shows the question.
Outside an Igor's run, which has no person to tell, an agent SHALL tell the
person in its session the same about a visibility it could not read.

#### Scenario: The answer service reports a visibility it could not read

- **WHEN** a question in an issue of the public `o/web` has as its
  recorded answer a log file on the questions branch of `o/web` whose
  `asked_from` names `o/api`, and the visibility of `o/api` cannot be
  read
- **THEN** the answer service does not post the answer on its own, and
  where it shows the question it says that it could not read the
  visibility of `o/api` and treated it as private, so it did not post
  the answer

#### Scenario: The agent reports a visibility it could not read

- **WHEN** outside an Igor's run, the agent leaves the private `o/api`
  out of a post to `o/web` because it cannot read the visibility of
  `o/web` and so counts it as public
- **THEN** it tells the person in its session that it could not read the
  visibility of `o/web` and treated it as public, so nothing about
  `o/api` is posted there

### Requirement: Filter 1 searches every place an answer is recorded

Filter 1 SHALL search, as its scenarios list, the decision documents,
issues with their comments and questions branch of the repository the
question concerns, and the lore entries, questions branch and decision
records, read without a checkout, of each configured lore repository
serving what the question concerns.

#### Scenario: The repository's questions branch is searched

- **WHEN** a file under `questions/` or `misses/` on the questions branch
  of the repository the question concerns holds a question whose text
  matches the question's terms
- **THEN** the search reads that branch through GitHub's API and shows
  that file

#### Scenario: Two lore repositories serving one owner are both searched

- **WHEN** outside an Igor's run, the configuration names two lore
  repositories that both serve the owner `o`, and the question concerns
  `o/api`
- **THEN** the search covers the entries of both

#### Scenario: A lore repository's questions are searched

- **WHEN** a file on the team's lore repository's questions branch, whose
  question matches the question's terms, holds a `decision` that counts
- **THEN** the search shows the file, and filter 1 treats it as an answer

#### Scenario: A proposed decision record is input

- **WHEN** a decision record at the path igor PR #202 sets, whose status is
  `proposed`, answers the question, in the repository the question concerns
  or in a lore repository
- **THEN** the search shows it only as input, labelled as not accepted

#### Scenario: An archived change is searched

- **WHEN** the only answer to a question is in a change under
  `openspec/changes/archive/`
- **THEN** the search shows it

#### Scenario: A decision block in an issue's body is searched

- **WHEN** an issue's body opens with a decision block that answers the
  question
- **THEN** the search, reading each issue with `gh issue view <n> --json
  title,body,comments`, shows the issue and that block

### Requirement: Filter 1 hides every lore entry outside the question's scope

Filter 1 SHALL never show, count or mention a lore entry outside the
question's scope. During an Igor's run, *A run's lore search keeps
to the Igor's lore repository and scope* sets that scope. Otherwise it is `global` and `project:`
plus the short name of the repository the question concerns, the part of
its name after its `/`, and for a collective's question only `global`.

#### Scenario: Out-of-scope lore entries are hidden

- **WHEN** outside an Igor's run, the question concerns `o/api`, and lore
  entries scoped `global`, `project:api` and `project:web` match it
- **THEN** the search shows the first two, `project:api` matching the short
  name of `o/api`
- **AND** it never shows, counts or mentions the `project:web` entry, even
  as input

#### Scenario: A collective's question sees only global entries

- **WHEN** outside an Igor's run, a question about the organization `o`
  is asked from `o/api`, and its lore repository holds matching entries
  scoped `global` and `project:api`
- **THEN** the search shows only the `global` entry, since `project:api`
  belongs to the repository named `api`, which the question does not
  concern

#### Scenario: A role entry is hidden outside that role

- **WHEN** an `active` entry scoped `role:reviewer` matches a question in a
  session that is not an Igor in the `reviewer` role
- **THEN** the search does not show it

### Requirement: Filter 1 matches terms as plain text and caps its hits

Filter 1 SHALL match the question's terms as plain text, list the hits
its authority rules make answers before those they leave as input, and
rank each group by how many terms a hit matches, a term found several
times counting once, in any order among ties. It SHALL show at
most 20 hits in all, the lore hits of `igor lore-search` included in an
Igor's run, and say when it left some out.

#### Scenario: Hits are ranked by terms matched and capped

- **WHEN** more than 20 lore entries that filter 1 shows only as input
  match a question's terms in their `claim`, `conditions` or body, and
  no hit is an answer
- **THEN** the search, with no embedding or model call, shows the 20 that
  match the most of the question's terms, and says that it left hits out

#### Scenario: An answer matching fewer terms is still shown

- **WHEN** 20 hits that filter 1 labels as input each match three of a
  question's terms, and a questions-branch `decision` file, which filter
  1 treats as an answer, matches only one of the question's terms
- **THEN** the search shows the `decision` file first and any 19 of the
  input hits after it, and says that it left one out

#### Scenario: In an Igor's run, igor's lore hits share the ranking and the cap

- **WHEN** in an Igor's run, `igor lore-search` returns 15 lore hits and
  the questions branches give 15 more, all input matching the question's
  terms
- **THEN** the search ranks all 30 in one list and shows 20 of them

### Requirement: Only an answer with authority stops a question

Filter 1 SHALL treat a search hit as an earlier answer only when it is a
decision document on the default branch of the question's repository, the
decision block of an issue whose author has write access to it, an in-scope
`active` lore entry, or counted by *A work-branch decision answers only its
own work*, *A questions-branch decision counts only unchanged and by write access* or *A lore decision record counts*. A decision record with a
status counts only if `accepted`.

#### Scenario: A decision block by an outsider is input

- **WHEN** an issue whose author has no write access opens with a decision
  block that answers the question
- **THEN** the search shows it only as input

#### Scenario: A role entry answers in that role's Igor

- **WHEN** an `active` entry scoped `role:reviewer` matches a question in an
  Igor worker running the `reviewer` role
- **THEN** filter 1 treats it as an answer

#### Scenario: Inside an Igor, a project entry matches any repository the role works

- **WHEN** an Igor worker whose role works `o/api` and `o/web`, running
  on an item in `o/web`, has a question about `o/web`, and an `active`
  entry scoped `project:api` matches that question
- **AND** `o/web` is no more visible than `o/api`
- **THEN** the search shows the entry, and filter 1 treats it as an answer

### Requirement: A question another skill requires carries a person-required line

When the `ask` verdict that the script's second call records for a question
names the skill that
requires it (*A question another skill requires skips filters 2 and 4*),
the question, asked in a post, in a Linear or Discord message or in an
Igor worker's report, SHALL carry its **person-required line**,
`Inquisitor: a person must decide this (required by <skill>).`, exactly as
the second call prints it, `<skill>` being the requiring skill's name.

#### Scenario: A question spec-trace requires is posted with its line

- **WHEN** an agent asks in a pull request comment whether to adopt
  spec-trace, which spec-trace requires a person to decide
- **THEN** the second call prints spec-trace's person-required line with the
  `ask`, the agent puts that line directly after the question, and the post
  hook lets the post through
- **AND** the question's text and hash are as they would be without the
  line, and the post hook's reserved-prefix block does not apply, since the
  post starts with the question, not `Inquisitor: `

### Requirement: A session with no person in it asks in a post or nowhere

A session with no person in it SHALL NOT use the picker. An Igor worker
SHALL ask only through its Igor. Any other
such session SHALL ask in a post if the script finds the session's `gh` can comment
where the question goes, tagged as *A question in a post tags
one person who can decide, if there is one* and *A question no candidate
can decide turns to the session's login* say. If not, it SHALL ask nowhere but
in an advisory (*A session with no person in it holds back a question with
a category*), stop only work needing the answer, and report it.

#### Scenario: A headless session that can post posts its question

- **WHEN** a scheduled agent with no person in it, whose `gh` can post, has
  a question that survives the filters
- **THEN** it does not call the picker, and asks the question in a post

#### Scenario: An Igor worker asks in its handback comment

- **WHEN** an Igor worker has a question that survives the filters
- **THEN** its Igor asks the question in the handback comment it posts, and the
  worker opens no post and calls no picker

#### Scenario: A headless session that cannot post asks nowhere

- **WHEN** a `claude -p` job that is not an Igor worker has a question
  that survives the filters, the work needs the answer, and its `gh` is
  logged in to no account, or the script cannot tell whether its `gh` can
  comment where the question would go
- **THEN** it opens no post and calls no picker, stops, and reports the
  question in its output

#### Scenario: The script tells a person's session by CLAUDE_CODE_SESSION_ATTENDED

- **WHEN** the script runs where `CLAUDE_CODE_SESSION_ATTENDED` is `0`, or
  is unset, as on every host other than Claude Code
- **THEN** it counts the session as having no person in it, even an
  interactive session on another host
- **AND** where the variable is `1`, it counts the session as having one

### Requirement: A question goes only where its audience is no wider than its subject

A question SHALL go only where its audience is no wider than what it
concerns, by *Nothing about a repository goes somewhere more visible* for a
post or issue. If it is wider or unknown, with a person in session, the
agent SHALL ask through the picker.
With no person in the session: if wider, it SHALL post in the
repository the question concerns, or, for a collective's, the one it
was asked from, when it can; if unknown, it SHALL post
nothing and say so.

#### Scenario: A headless organization's question is posted where it was asked from

- **WHEN** a session with no person in it, working in `o/web`, has a
  question about the organization `o` whose only place to ask is wider than
  `o/web`
- **THEN** it posts the question in `o/web` when it can, but an Igor worker
  asks as *A session with no person in it asks in a post or nowhere* says

#### Scenario: A message to an audience of unknown width is not sent headless

- **WHEN** a session with no person in it would ask a question about a
  private repository in another repository whose visibility it cannot
  read
- **THEN** it does not post the question, and reports that it did not

#### Scenario: A Linear or Discord message goes to no wider an audience

- **WHEN** an agent in a session with a person in it would ask a question
  about a private repository in a Linear team or a Discord channel that
  people who cannot read that repository can read
- **THEN** it does not send the message, and asks through the picker

#### Scenario: A headless session posts in the repository the question concerns

- **WHEN** a session with no person in it that can post, working in a
  public repository, has a question about a private repository
- **THEN** it posts the question in the private repository

### Requirement: No record goes somewhere more visible than its source

A record's **source** SHALL be two parts: each thread its question was
asked or answered in, a Linear or Discord thread counting as private;
and the repository it was asked from. No log or miss file SHALL be
pushed or kept pending for a questions branch more visible than either
part, except a handled file, a hash-only miss file, or what *The
answerer's confirmation can send a record somewhere more visible*
allows. When this bars a
question's file, the asking agent, outside an Igor's run, SHALL say why.

#### Scenario: A private repository's question stays out of an internal lore repository

- **WHEN** a question about an organization is raised by work in a private
  repository, and the team's lore repository is internal or public, or its
  visibility cannot be read, and the person answering has not confirmed
  the record
- **THEN** the script refuses to push it, and the agent tells the person
  why

#### Scenario: A question asked in a private thread stays off a public questions branch

- **WHEN** a headless agent asks, in an issue of the private `o/api`, a
  question about the public `o/web`
- **THEN** the script refuses to push its log file to the questions branch
  of `o/web`

#### Scenario: A picker question from private work reaches a public questions branch only once confirmed

- **WHEN** an agent working in the private `o/api` asks, through the
  picker, a question about the public `o/web`
- **THEN** its record line names `o/api` as the more private source
- **AND** the script pushes the file to the questions branch of `o/web`
  only once the person's answer confirms it, and then with
  `asked_from: "o/web"`

#### Scenario: A private repository's organization question is not logged when asked

- **WHEN** an agent working in the private `o/api` asks, in an issue of
  `o/api`, a question about the organization `o`, and the team's lore
  repository `o/lore` is public
- **THEN** the script pushes no log file and keeps none pending, and the
  agent's report says the question is not yet logged

#### Scenario: The question is found in its thread and logged once confirmed

- **WHEN** the person's answer service, which reads `o/api`, shows that
  question from its issue, and the person answers it and confirms the
  preview's warning that the record is more visible than `o/api`
- **THEN** the answer is relayed in the issue, and a log file holding the
  question and the answer, with no `asked_in` or `answer_link`, is pushed
  to the questions branch of `o/lore`
- **AND** it holds no `answers`, since no file was logged when the
  question was asked

#### Scenario: An answer given only in the thread is not logged on the lore repository

- **WHEN** a person answers that question in a comment on the issue,
  outside any answer service
- **THEN** no log file is pushed to the questions branch of `o/lore`,
  since nobody confirmed sending the record there

### Requirement: A lore entry that stops a question gets a citation file

When filter 1 stops a question with a lore entry it treats as an answer,
the agent SHALL push a
citation file to the entry's lore repository's questions branch, unless
the question has a category or *No worker or Igor-started run pushes to
a questions branch* bars it. Whether it is pushed SHALL not depend on
the visibility of the repository the question concerns, of any thread
it has, or of the lore repository, *Nothing about a repository goes
somewhere more visible* notwithstanding.

#### Scenario: A question about a private repository cites a public lore entry

- **WHEN** filter 1 stops a question about the private `o/api` with an
  entry of the public lore repository `o/lore`
- **THEN** the agent pushes a citation file to the questions branch of
  `o/lore`

#### Scenario: Only the citation file names the lore entry

- **WHEN** filter 1 stops a question about a repository because a lore
  entry answers it
- **THEN** the agent pushes, with the script's `cite` command, a citation
  file holding the entry's id to the lore repository's questions branch,
  and no log file holds the entry's id
- **AND** a citation file is not a log file and never an answer, and the
  search never shows one

#### Scenario: A categorized question is not cited

- **WHEN** filter 1 stops a question with the category `personal` because a
  lore entry answers it
- **THEN** no citation file is pushed

### Requirement: The log command takes its input in a private file

The `log` command, which writes every log and miss file but those an
Igor writes itself under igor's rules, SHALL take where
the file goes, its keys and its body sections in an input file, never as
arguments. It SHALL refuse, and write nothing, an input file that *The two
calls' files and records stay private* would refuse: one inside a git
working tree, or one its group or others can read or whose directory they
can read.

#### Scenario: A log command input others can read is refused

- **WHEN** the agent passes the `log` command a file with mode 0644 holding
  a question's text and its answer
- **THEN** the command refuses as the first call refuses such a file, and
  writes and pushes nothing

### Requirement: The log command records a linked GitHub comment's own text

Outside Igor-worker mode, for a github.com `answer_link`, the `log` command
SHALL read the linked comment through GitHub with the `gh` login it runs
under, and record it as *An answer logged from a comment is the comment's
whole text* says. It SHALL write nothing and say why when it cannot read
the comment.

#### Scenario: A linked comment the script cannot read is not logged

- **WHEN** the `log` command is given an answer whose `answer_link` names a
  comment GitHub does not return
- **THEN** the command writes nothing and says why

### Requirement: A questions-branch log file links where its question was asked

A log file for a question also asked in a GitHub post SHALL hold that
post's URL as `asked_in`, so the agent SHALL post the question first. The
Igor writes a worker's file's `asked_in` after posting the handback
comment, writing into it that comment's URL.

#### Scenario: A question logged and asked in a post links the post

- **WHEN** an agent asks a question in a post and logs it on a questions
  branch
- **THEN** the log file holds the post's URL as `asked_in`

### Requirement: A log file and a miss file have one format

Every log and miss file SHALL take one format wherever it is written, as the
scenarios below give: its path, name and slug; UTF-8 with LF line ends; YAML
frontmatter between two `---` lines, each value a double-quoted string,
holding only the keys the scenarios list for its kind of file, each only
where they allow it; then a markdown body. Every log file but a handled one, and every miss file but a hash-only
one, SHALL hold `asked_from`; in an Igor's run the Igor sets it.

#### Scenario: Where a file goes and how its slug is made

- **WHEN** the agent logs a question or a miss
- **THEN** a miss file is named as *Every miss file is named by one hash*
  says, and any other file is `questions/<name>` on a questions branch,
  where `<name>` is `<date>-<slug>-<6 random hex digits>.md`, `<date>` is the day the file is first written, as
  `yyyy-mm-dd` in UTC, and the hex digits are lowercase
- **AND** the slug is the question's text in lower case, with each run of
  characters other than `a` to `z` and `0` to `9` made one `-`, cut to at
  most 40 characters, with no `-` at either end, or `question` when nothing
  is left; a handled file's slug is always `handled`, so its name carries
  none of the question's text

#### Scenario: A log file's name and keys

- **WHEN** on 2026-10-20 an agent working in `o/api` logs the question
  "Should retries back off?" about `o/api`, asked that day in a post, and
  it is not yet answered
- **THEN** the file is
  `questions/2026-10-20-should-retries-back-off-<hex>.md`, where `<hex>` is
  6 lowercase hex digits, and its frontmatter holds only `repository:
  "o/api"`, the repository the question concerns, as `owner/repo`;
  `asked_from: "o/api"`, the repository it was asked from; `asked:
  "2026-10-20"`, the day asked, in UTC; and `asked_in`, the post's URL

#### Scenario: An organization's file names where it was asked from

- **WHEN**, outside an Igor's run, an agent working in `o/web` logs a
  question about the organization `o` on the lore repository's questions
  branch
- **THEN** the script writes `asked_from: "o/web"`, the repository it was
  asked from, as `owner/repo`, and no `repository`, the question concerning
  no one repository

#### Scenario: An answered log file's keys

- **WHEN** a log file is pushed with an answer
- **THEN** it holds `answered_by`, a GitHub login, ending `[bot]` for a bot; `authority`, `decision`
  or `input`; and `recorded_in`, where the question's
  answer is recorded, as a path from that repository's root or a URL, never
  a lore entry
- **AND** a `recorded_in` naming a decision document on a branch other than
  the default one pins it to the commit recording the answer, as
  `<path>@<the commit's full hash>`

#### Scenario: Where an answer_link may be written

- **WHEN** a log file's answer has a link
- **THEN** its `answer_link` is the github.com URL of the comment or review
  holding the answer, written only on a questions branch no more visible
  than the repository it points into
- **AND**, for an answer an answer service relayed on Linear or Discord, it
  is that relay comment's or message's URL, which nothing fetches, written
  only on the questions branch of a repository whose visibility its writer
  reads as private: `https://discord.com/channels/<id>/<id>/<id>` with
  decimal ids, or a Linear comment's slugless URL in the form *Where an
  asked_in may be written* gives

#### Scenario: Where an asked_in may be written

- **WHEN** a log file is for a question asked in a post or a Linear or
  Discord message, or for an Igor worker's question that its Igor's
  handback comment asks
- **THEN** its `asked_in` is that post's or message's URL, or the URL of the
  handback comment asking the question, written only where an `answer_link`
  of the same kind may be
- **AND** no other file holds `asked_in`, except the miss file of a Linear
  or Discord thread's question, as *A miss file's keys* gives
- **AND** a Discord message's URL is written as
  `https://discord.com/channels/<guild id>/<channel id>/<message id>`,
  with the message's own `channel_id`, which for a message that starts a
  thread is the parent channel's; and a Linear comment's as
  `https://linear.app/<workspace>/issue/<TEAM>-<n>#comment-<first 8 hex
  digits of the comment's id>`, with no title slug, which changes when the
  issue is renamed; a GitHub comment's or review's URL
  takes the form *The forms a repository key and an answer_link must take*
  gives an `answer_link`, and a question in an issue's or pull request's
  own body takes that form without its `#` fragment

#### Scenario: A handled file's keys

- **WHEN** an answer service marks a questions-branch file handled
- **THEN** the new file holds only `handled`, the day in UTC, as
  `yyyy-mm-dd`, on which the service closed the question, even when the push
  succeeds on a later poll, and `closes`, that file's name
  `<date>-<slug>-<6 hex digits>.md` without its directory, and has no body
- **AND** no other file holds either key

#### Scenario: A file logged before its question got a category is closed by its plain name

- **WHEN** an answer service closes `2026-01-05-can-the-token-leak-3f9a1c.md`,
  logged before the service's model judged its question has a category
- **THEN** the handled file's `closes` is
  `2026-01-05-can-the-token-leak-3f9a1c.md`, as for a question with no
  category, and never a hash of that name

#### Scenario: An answer file names the questions-branch file it answers

- **WHEN** a questions-branch file holding an answer answers a file on that
  branch that holds no answer
- **THEN** its `answers` lists that file's name, without its directory,
  beside the name of any other file it answers on that branch, the names
  separated by single spaces, which no file name holds
- **AND** no other file holds `answers`, and `answers` names no file that
  is missing from the branch

#### Scenario: A file an Igor pushes names where it was asked from

- **WHEN** an Igor pushes, for its worker on an item in `o/web`, a log file
  whose `repository` key is `o/api`
- **THEN** its frontmatter also holds `asked_from: "o/web"`, though the
  script, run in the worker, wrote none
- **AND** the Igor sets `asked_from`, the item's repository as `owner/repo`,
  on every log and miss file it pushes that holds no answer it wrote
- **AND** on a log file into which the Igor writes an answer, `asked_from`
  names the most private repository among the `asked_from` of the files the
  answer file's `answers` key names, or, when it has no such key, the item's
  repository, as this spec's requirement *An answer file names every
  unanswered file it answers* sets; and a citation file never holds `asked_from`
- **AND** of the files that the Igor's worker or the Igor's own inquisitor
  run reports, the Igor pushes none holding a key such a run may not write
  (`asked_from`, `asked_in`, an `## Answer` section, `authority`,
  `answered_by`, `recorded_in`, `answers`, `handled`, `closes` or
  `said_by`),
  and no hash-only miss file

#### Scenario: A miss file's keys

- **WHEN** the agent logs a miss against filter 1 for a question logged on
  a questions branch
- **THEN** the miss file is under `misses/` there, and its frontmatter
  holds only `asked`, `asked_by`, `filter: "1"`, `said`, `said_by`, and
  `repository`, `asked_from` and `asked_in` as below
- **AND** `repository`, `asked_from` and `asked` are as in the question's
  log file; `filter`, `"1"` to `"4"`, is the filter that should have
  stopped the question; `said` is what the person said, in their words or
  in one sentence, with any place they named that *A question is written
  at the privacy of what it concerns* allows, such as a spec's path;
  `said_by` is that person's GitHub login, or for a miss an answer service
  logs, the login of the person running it; `asked_by` is the account
  that posted the question, as its thread shows it, left out for a question
  with no thread; a miss an Igor's worker or its own inquisitor run reports
  holds no `said_by`, since neither is the person who judged it, and a
  worker's holds no `asked_by`; and the body is the question
  under `## Question`
- **AND** for a miss an answer service logs, `repository` and `asked_from`
  are instead as the `answer-service` spec's *A miss holds the repository its
  question concerns* and *A miss records who judged it and where it was
  asked from* give, `said` is the person's note as they typed it or,
  when the service logs the miss by itself or the person gave no note,
  the fixed text the `answer-service` spec gives for that case, and `asked` is the day the
  question was asked
- **AND** a questions-branch miss file for a question asked in a Linear or
  Discord thread holds the asking message's URL as `asked_in`, which
  makes the file private, as *A log or miss file is as
  private as its more private repository* sets

#### Scenario: What a log file's body holds

- **WHEN** a log file is written
- **THEN** its body holds the question under `## Question` and, in a
  file that records an answer, `input` or `decision`, the answer under
  `## Answer`: for a github.com
  `answer_link`, the comment's text, as *An answer logged from a comment is
  the comment's whole text* says; for a Linear or Discord one, the text the
  answer service relayed, `User says: ` included; and for any other answer a person gave, their words, such as the picker option they chose or the text
  they typed, each word for word

#### Scenario: A whole comment fits as the answer

- **WHEN** the script logs, as an answer, a comment whose text is `Yes.`, a
  blank line, and `## Answer: quoted from the question`
- **THEN** the body ends with `## Answer`, then `> Yes.`, `>` and
  `> ## Answer: quoted from the question`, and filter 1 reads those three
  lines, with their quote marks dropped, as the answer
- **AND** every answer keeps all its lines, each written as `> ` and the
  line, or `>` alone for a blank line, with line ends made LF and blank
  lines at its start and end dropped; the only other line dropped is a
  `Re: ` line *The answerer's confirmation can send a record somewhere
  more visible* drops

#### Scenario: A rephrased question's log file holds the rephrasing

- **WHEN** a log file records the answer to a question that the person
  answered as rephrased in an answer service
- **THEN** the log file's body holds `## Question`, `## Rephrased
  question`, `## Discussion` and `## Answer`, in that order, and its
  frontmatter gains no key
- **AND** the script writes the rephrased question, and the discussion in
  one sentence, each on one line under its heading, with each run of
  whitespace made one space

#### Scenario: Hostile text is logged safely

- **WHEN** a question's text holds `../`, a `---` line and a colon
- **THEN** the log file's name holds none of them, and its frontmatter
  still parses to the same text

#### Scenario: A logged question keeps its tag line

- **WHEN** an agent logs a question asked in a post with the tag line
  `@alice`
- **THEN** the log file's `## Question` holds that line, so the file's
  question tags `alice`, and the question's hash, which drops tag lines,
  still matches the hash vetted before the tag line was added (*Adding
  the tag line keeps the vetted hash*)
- **AND** a question in an Igor's Linear handback is logged without the
  tag line the handback puts under it
- **AND** a related-decision, person-required or concerns line after the
  question (*A related-decision line is one URL on a line of its own*,
  *A question another skill requires carries a person-required line*,
  *A question in a post or message names what it concerns on a line of
  its own*) stays in `## Question` too, the hash dropping it as well

### Requirement: A citation file has one format

Every citation file SHALL take one format, whoever pushes it:
`citations/<date>-<6 random hex digits>` on a lore repository's questions
branch, with no extension, named as its scenarios give; YAML holding, each
as a quoted string, only `entry`, the cited entry's id, `date`, as in the
name, and, only when an Igor pushes it from a run, `run`, the run's opaque
id that igor PR #216 defines; and a commit by
`inquisitor <noreply>`, with the message and date its scenarios give.

#### Scenario: A citation an Igor pushes from a run holds the run's id

- **WHEN** an Igor pushes a citation from a run, under igor's requirement
  *An Igor publishes the citations its worker reports*
- **THEN** the file is under `citations/`, named by the date and 6 random
  hex digits, holding `entry`, `date` and `run`, the run's id
- **AND** in every citation file's name, `<date>` is the day it is pushed,
  as `yyyy-mm-dd` in UTC, and the hex digits are lowercase

#### Scenario: A citation holds nothing about the question

- **WHEN** outside an Igor's run, an agent pushes a citation file
- **THEN** the file holds only `entry` and `date`, and nothing about the
  question

#### Scenario: A citation's commit names no person

- **WHEN** the agent or an Igor pushes the citation file
  `citations/2026-10-20-3f9a1c`
- **THEN** the commit's message is `inquisitor: log
  citations/2026-10-20-3f9a1c` and nothing else, with no trailer, its
  author and committer are `inquisitor <noreply>`, and its date is midnight
  UTC on the file's day

### Requirement: A session with no person in it holds back a question with a category

A session with no person in it SHALL ask or post no `secret` or `personal`
question, ask a `vulnerability` one only in the advisory, list none as
deferred, stop only work needing the answer, and report only its category as blocking or
waiting. An Igor worker SHALL instead report its questions with a
category only through the flag igor PR #216 defines for them. The flag
lists each
category met once, marked if a question of it stopped the worker.

#### Scenario: A headless session files a vulnerability's advisory

- **WHEN** a scheduled agent with no person in it, which can open a private
  security advisory in the repository or write in the one already open for
  the weakness, has a `vulnerability` question
- **THEN** it asks the question only in that advisory, posts nothing, stops
  the work needing the answer, and reports, with no text, only that a
  `vulnerability` question is blocking

#### Scenario: A headless session goes on past a deferrable personal question

- **WHEN** a `claude -p` job that is not an Igor worker has a question with
  the category `personal`, and the current work does not need the answer
- **THEN** it asks and posts nothing, lists the question as deferred
  nowhere, goes on with the work, and reports only that a `personal`
  question waits, with no text

#### Scenario: A categorized question raises the flag whatever its verdict

- **WHEN** during an Igor's run the worker gives a question the category
  `secret`, and decides it under filter 4
- **THEN** the worker's report holds igor's flag listing `secret` unmarked,
  since the question did not stop the work, and no question or answer

#### Scenario: The flag lists each category once and marks the stopped questions' categories

- **WHEN** three questions stop an Igor worker, two `personal` and one with
  no category, after it decided a `secret` question and a `personal`
  question under filter 4 in the same run
- **THEN** its report holds igor's flag listing `personal`, marked, and
  `secret`, unmarked, each once as one word, and no question, answer or
  count of questions
- **AND** the flag does not say which question had which category,
  and a question with no category that stopped the worker adds nothing to it

#### Scenario: An Igor worker's vulnerability or personal question is asked nowhere

- **WHEN** an Igor worker has a question with the category
  `vulnerability` or `personal`, and the work needs the answer
- **THEN** it asks the question nowhere, its handback comment included,
  stops the work needing the answer, and its report holds igor's flag
  listing that category, marked, and no question or answer

### Requirement: An answer that generalizes is proposed as lore

Outside an Igor's run, when a person's answer holds beyond the question's
repository and the agent judges it lore-worthy, it SHALL, unasked, open a
pull request adding it as a `provisional` entry to the team's lore
repository and report the link. Asked to promote an answer from a questions
branch, it SHALL open such a pull request and leave the question's file
there. If no configured lore repository serves the
question's repository, it SHALL tell the person the lesson.

#### Scenario: A general answer becomes a lore pull request

- **WHEN** a person's answer holds for every repository the team works on,
  the agent judges it lore-worthy, and a configured lore repository serves
  the question's repository
- **THEN** the agent opens a pull request adding the entry to the team's
  lore repository, and reports its link

#### Scenario: A logged answer is promoted to lore

- **WHEN** a person asks the agent to promote an answer logged on a
  questions branch
- **THEN** the agent opens a pull request to the team's lore repository's
  default branch adding the answer as a `provisional` entry, and the
  question's file stays on its questions branch

#### Scenario: No lore repository is configured

- **WHEN** an answer generalizes and no configured lore repository serves
  the question's repository
- **THEN** the agent tells the person the lesson, and opens no pull request

### Requirement: A person can confirm a generalized lore entry for a more visible lore repository

Outside an Igor's run, with a person in the session, for a lore
repository more visible than an entry's source, the agent SHALL
generalise away private context and ask them, in the picker, a question showing the entry and lore repository and warning
that it is more visible, logged on the questions branch of the
entry's most private source. Only on their yes SHALL it pass the
script's confirmation option. The entry SHALL hold no link, path or
provenance into the source.

#### Scenario: A confirmed entry is proposed with generalized text

- **WHEN** a person's answer to a question about the private `o/api`
  holds for every repository the team works on, the team's lore
  repository `o/lore` is public, and the person confirms, in the picker,
  the entry's text and the warning that `o/lore` is more visible than
  `o/api`
- **THEN** the agent opens the pull request to `o/lore`, and the entry
  holds no name, code or other detail of `o/api`, and no link, path or
  provenance into it
- **AND** the confirmation question, being about `o/api`, is logged on the
  questions branch of `o/api`, never on one more visible
- **AND** filter 4, which lets the agent choose for itself between
  options cheap to reverse, never stops the confirmation question, since
  a pull request to a public repository publishes the entry for good

#### Scenario: A declined entry is not proposed

- **WHEN** the person declines that confirmation
- **THEN** no pull request is opened, and the agent tells the person so

#### Scenario: A team lesson from a private repository's misses reaches a public lore repository only once confirmed

- **WHEN** a lesson for a collective, the team, draws on misses logged in the private
  `o/api`, the team's lore repository `o/lore` is public, and the person
  in the session confirms the generalized lesson and the warning that
  `o/lore` is more visible than those misses
- **THEN** the agent opens a pull request to `o/lore` adding the lesson,
  which holds no name, code or other detail of `o/api` and no link, path
  or provenance into it
- **AND** when the person declines, or no person is in the session, the
  agent opens no pull request, and tells the person why if one is there

### Requirement: A proposed lore entry's path, fields and id follow igor's rules

A proposed lore entry SHALL be the lore repository's `entries/<id>.md`, with
every frontmatter field igor's lore store requires for an entry of its
status and an id passing igor's id rule; the script SHALL refuse any other
id. The agent SHALL pick another id for one an entry there holds, and
propose nothing for one a rejected candidate holds. During an Igor's run the
Igor SHALL propose nothing for an id igor reports only as "id taken", and
SHALL say so.

#### Scenario: A proposed entry goes in entries/

- **WHEN** the agent proposes a lore entry with the id `x`
- **THEN** the pull request adds `entries/x.md`, whose frontmatter holds
  every field igor's lore-store spec requires for an entry of its status

#### Scenario: An id outside igor's id rule is refused

- **WHEN** the agent would propose a lore entry with the id `Retry_Policy`
  or `../x`, which igor's rule refuses: a kebab-case slug derived from the
  entry's claim, as igor's lore-store requirement *Ids are derived from the
  claim and then immutable* says, matching `^[a-z0-9][a-z0-9-]*$`
  (`ID_PATTERN` in igor's `src/entry.ts` at commit 7d969cd)
- **THEN** the script refuses, and no pull request is opened

#### Scenario: An id an entry already holds is not reused

- **WHEN** the entry the agent would propose has an id that an existing
  lore entry holds
- **THEN** the agent gives the new entry another id

#### Scenario: An out-of-scope id collision during a run names nothing

- **WHEN** the id of a lore entry an Igor's run reports is held by an entry
  or rejection outside the run's role's scope, which igor reports only as
  "id taken", naming nothing, as igor PR #216's lore-review requirement
  *During a run, an id held out of scope is reported only as taken* says
- **THEN** the Igor does not propose the entry, says so naming no entry,
  and a person can propose it outside a run

#### Scenario: A rejected candidate is not proposed again

- **WHEN** the entry the agent would propose has an id that a file under
  the lore repository's `rejected/` holds
- **THEN** the agent opens no pull request for it, and tells the person it
  was rejected before
