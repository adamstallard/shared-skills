In every task below, each test tags the scenario it checks with
`@scenario sequencer: <Scenario name>`, as the spec-trace skill requires.

## 0. Measure before building

Each result goes into the requirement or term it bears on, with its
evidence in `openspec/specs/sequencer/decisions.md` where a rule rests on
it.

- [x] 0.1 The largest input a `workflow_dispatch` run accepts, against the
      size of an edges file for a large repository
- [x] 0.2 How GitHub answers a "blocked by" read it refuses (a 404, as
      for a missing item), and whether it refuses or leaves out a blocker
      the token cannot see (it leaves it out, and only the issue's
      `totalBlockedBy` counts it)

## 1. Reading the repository

- [x] 1.1 `.agents/skills/sequencer/scripts/sequencer.py`, checked by
      `pyright --strict`: read the open issues and pull requests through
      `gh`, with creation times, closing references, `Part of` lines,
      issues' blocked-by relations, requested reviewers, the review-request events
      in each pull request's timeline, drafts and changed files
- [x] 1.2 Find each open change on the default branch and on each open pull
      request's head, and the pull request it belongs to
- [x] 1.3 Read each change's deltas through OpenSpec's CLI, 1.16.1 or later,
      and report a missing or older CLI as *The script reads OpenSpec
      changes only through the OpenSpec CLI* says. The script runs the
      CLI with the default branch's OpenSpec settings, as *The CLI reads
      the default branch's OpenSpec settings* says
- [x] 1.4 List as not checked a change the CLI refuses, with the CLI's
      reason. List as not checked, too, a change whose directory holds a
      symlink or anything else but regular files and directories, and read
      none of that change's files, as *A change holding anything but files
      and directories is not checked* says
- [x] 1.5 Select the issues the order holds, as *The order holds every
      open pull request and the issues linked to the work* says

## 2. The rules

- [x] 2.1 Modifies and cites edges, with their reasons
- [x] 2.2 `Depends on` lines, outside code fences, with `#<number>` and
      `<owner>/<repo>#<number>` references whose owner and repository
      names hold only the characters *A Depends on line names items by
      number, with or without their repository* allows; issues'
      blocked-by relations; `Builds on:` lines in a
      change's `proposal.md`; and a base branch that is another open
      pull request's head branch
- [x] 2.3 Merge waits between pull requests that change a file in common,
      only where a writer opened the earlier one
- [x] 2.4 The topological order: items no rule orders go earliest opened
      first; each cycle takes one place, and a writer's `#<n> first`
      override that counts puts the member it names first
- [x] 2.5 The backticked names, such as `claim_item()`, that both
      changes' `tasks.md` files hold, printed for the model step for each
      pair of changes
- [x] 2.6 The record of checked pairs in the order's issue: its legend,
      `code edges:` and `unchecked:` lists, updated each run; taking the code
      edges of each pair in an edges file whose two changes' hashes match
      the legend's current ones, and dropping the file's other pairs; refusing
      an edges file as *publish takes an edges file only when each
      change names the repository publish runs in* says; and the
      full-issue check and what a full issue does, as *A full order's
      issue keeps the last order, marked out of date* and *A full
      order's issue with no order to keep is left as it is* say
- [x] 2.7 The statements of what the order did not check, as *The order
      says plainly what it did not check* and *The order names the
      changes whose code no model step checks* say
- [x] 2.8 A test that two runs on the same inputs give byte-identical text
- [x] 2.9 Count an edge only when a writer opened every item whose text
      sets it, counting each issue or pull request that a trusted App's
      bot opened as opened by a writer, as *Only the Apps the workflow
      trusts count as writers* says, and list the rest as not counted,
      and cap each listing for an item no writer opened, as *The order's
      issue lists at most 10 entries of each listing for an item no
      writer opened* says
- [x] 2.10 List links to outside items, as *A link to an outside item is
      listed as not counted* says, within task 2.9's limit, leaving out each private blocker in
      another repository, as *A private blocker in another repository is
      never listed* says
- [x] 2.11 Tie issues to pull requests: place each issue with its pull
      requests, list each pull request tied to no issue, and name in a
      pull request's block each issue GitHub will not close

## 3. Publishing

- [x] 3.1 Find the order's issue: where the workflow exists, the one its
      `SEQUENCER_ORDER_ISSUE` pins, ignoring and naming every other issue
      labelled `sequencer`; otherwise the labelled issue a writer opened,
      created when none is open, stopping on two or more labelled issues
      and on a labelled issue a non-writer opened; stop on broken markers
      in it; and tell an App in a session without the workflow to run
      `setup-ci`
- [x] 3.2 `render.py` and `sequencer.py`: write the order's issue and
      each item's block between the markers, the order under `# Order`
      and a block under `# Sequencer`; edit a body only when the text
      between its markers changes; reread each body just before writing
      it; and remove the block of an item that leaves the order
- [x] 3.3 Name each item whose body could not be edited or holds
      unmatched markers, leaving that body as it is
- [x] 3.4 Each reviewer's next review, with reviewers from
      `.github/sequencer.json` or GitHub's requests, `reviews_needed` as
      *A configured number of reviews ends every listed reviewer's wait*
      says, and `order --reviewers` for a dry run
- [x] 3.5 A test that no command calls a merge, approve, close or reopen
      API
- [x] 3.6 `order --json`, which edits nothing, naming each item by
      repository and number, and printing a change's files only where a
      writer opened its pull request
- [x] 3.7 End a pull request's wait for a reviewer or a team as *A pull
      request awaits a reviewer until they review its current head*
      says, counting only a review that approves, requests changes, has
      its own body, or starts a comment thread
- [x] 3.8 Write outside text inert, as *Text from a pull request or the
      model is written inert* says
- [x] 3.9 Fall back where the token cannot read permissions or "blocked by" relations, and say so; where the repository has the
      workflow, whose runs name in the order's issue each fallback they
      applied, have the script apply each named fallback in a session as
      well, or in a run by an Igor, one of adamstallard/igor's AI
      teammates, as *Sessions and Igors apply the fallbacks for
      reads the order's issue says were not made* says. After a refused
      read that no requirement gives a fallback, publish nothing, as *A
      refused read with no fallback publishes nothing* says
- [x] 3.10 Where the default branch holds the workflow, have a session's
      `publish` dispatch it instead of editing, as *Where the workflow
      exists, a session's publish dispatches it* and *A session's publish
      stops at a failed run* say

## 4. Cycle overrides

- [x] 4.1 Count writers' `#<n> first` comments on the order's issue as
      cycle overrides, and have the skill tell an agent in a session to
      record a person's choice by posting `#<n> first` there with the
      person's own `gh` login, or, in a project whose agents act as a
      GitHub App through the github-app skill, to ask the person to post
      it, since an App's comments override nothing

## 5. The CI workflow

- [x] 5.1 `.agents/skills/sequencer/ci/sequencer.yml`: every trigger
      that *The workflow recomputes the order on GitHub events and once a day*
      names, one concurrency group, pull requests read as data, the sequencer script fetched from the shared-skills commit `setup-ci`
      fills into the workflow it writes from the template, and OpenSpec's CLI installed with
      `npm ci` from a lockfile the skill holds beside the script, which
      pins a CLI version of 1.16.1 or later. The workflow also takes a
      `workflow_dispatch` run, with an edges file as its input or none, as *The workflow
      publishes an edges file a dispatched run carries* says
- [x] 5.2 The three model-step choices: none; `ANTHROPIC_API_KEY` through
      `publish --model api`, one API call with no tools, made in every
      run that can publish an order while a pair is unchecked, whose
      reply the script parses and validates; an Igor, through the label
      `sequencer: check code`. With the API key, the pairs a failed call
      covered wait, as *With an API key, a pair whose call failed waits
      for a revision or the next day* says
- [x] 5.3 `setup-ci [--model-step none|api-key|igor] [--trust-app <slug>]...
      [--force]`, where `igor` is task 5.2's third choice. It first
      checks that whoever runs it is a writer, as *setup-ci runs only as
      a writer* says. It refuses an existing workflow file without
      `--force`. It pins the order's issue in the workflow's
      `SEQUENCER_ORDER_ISSUE`: the one
      the default branch's workflow pins, while that issue is open and
      labelled `sequencer`; else the only open labelled issue, when a
      writer opened it; else a new one. It fills the template's
      `SEQUENCER_TRUSTED_APPS` setting from three sources: the github-app identities on the machine whose Apps are
      installed on the repository it runs in, each `--trust-app`, and the list in the default
      branch's workflow. Without `--model-step`, it keeps the
      `SEQUENCER_MODEL` in the default branch's workflow, as *The repository chooses how the
      model step runs* and *setup-ci refuses to keep a model step it does
      not know* say
- [x] 5.4 Install the workflow in shared-skills with `setup-ci`, as
      `.github/workflows/sequencer.yml` on main, and see it succeed on
      its triggers there

## 6. Docs

- [x] 6.1 `.agents/skills/sequencer/SKILL.md`: when to run it, the session's
      model step, the commands, the identity a session's `publish` runs as
      (the App's, through the github-app skill, in a project wired to
      one), the `Part of` line for a pull request that does only part
      of an issue's work, and that the agent proposes the workflow
      `setup-ci` wrote, with its `SEQUENCER_TRUSTED_APPS` setting, in a pull request
- [x] 6.2 The README's skills table

## 7. Scenario coverage

- [x] 7.1 Every scenario but the expected gaps has a tagged test:
      in `spec_trace.py report --include-changes`, the only scenarios
      marked `none` (tagged by no test) are the expected gaps. An expected
      gap is a scenario only code in adamstallard/igor can make pass:
      the code of the Sequencer Igor, which igor#231 tracks. It gets no test, not
      even a skipped one, since a skipped test's tag would hide the gap.
      The expected gaps:
      - *A cancelled dispatch is sent again*
      - *A long edges file goes in several dispatches*
      - *A Sequencer Igor's dispatch names the default branch*
- [ ] 7.2 Once igor provides the Sequencer Igor, write a tagged test for
      each expected gap and remove it from task 7.1's list. Archiving
      this change waits for these tests, because it moves the scenarios
      under `openspec/specs/`, where spec-trace's CI fails on an untagged
      scenario

## 8. The TLA+ model

- [x] 8.1 Keep `openspec/specs/sequencer/model/Sequencer.tla` and its
      README in step with the requirements its invariants name and with
      the order of the code's reads and writes: a commit that changes
      one of those requirements, or the order of those reads and writes,
      changes the model too

## 9. Triggering on no pull request event

- [x] 9.1 `.agents/skills/sequencer/ci/sequencer.yml`: drop the
      `pull_request_target` and `pull_request_review` triggers, add no
      other pull request event, and reword the comment at the top of
      `sequencer.yml` to match
- [x] 9.2 Tests: in `test_setup_ci.py`, make `test_triggers` assert the
      workflow's exact triggers, and move its `@scenario` tag from *Pull
      request events trigger through pull_request_target* to *The workflow
      declares no pull_request trigger*; in the same file, remove the
      `@scenario` tags of the four scenarios no longer in the spec (*A
      commit to the default branch starts a run*, *A review request starts
      a run*, *An issue event starts a run*, *A day without events still
      gets a run*), and keep their tests; move the tag *A fork's pull
      request cannot run code with the token* to *A pull request cannot
      run code with the workflow's write token*; in `test_model_api.py`,
      move the tag *A comment's run checks the pair a cancelled push run
      left* to *A comment's run checks the pair a push revised*; adjust
      each retagged test to its scenario
- [x] 9.3 Make SKILL.md's *When to run it* and
      `.agents/skills/sequencer/README.md` say that the workflow runs on
      issue events, comments, pushes to the default branch, dispatches and
      once a day, and that a push or other update to a pull request reaches
      the order at the next run
- [x] 9.4 Once 9.1 is on main, regenerate
      `.github/workflows/sequencer.yml` with `setup-ci --force`, and land
      it in a pull request of its own. Run it from a checkout of main:
      `setup-ci` writes the template from its checkout and pins the
      newest commit on main that changes the sequencer, so the two
      match. Run it under the owner's gh login, since
      `setup-ci` refuses a login without write access to the repository
- [x] 9.5 A tagged test in `test_ghrepo.py` checks *A session's
      dispatch names the default branch*; *A Sequencer Igor's dispatch
      names the default branch* is an expected gap of task 7.1

## 10. A cycle ordered by the fewest broken rules

- [x] 10.1 `order.py`: rank a cycle's members as *A cycle's members break
      the fewest rules* says, by an exact search over subsets of the
      members; rank a cycle of more than 20 as *Citations do not order a
      cycle of more than 20 members* says, with no search
- [x] 10.2 `order.py`, `render.py` and `sequencer.py`: the marks `ordered by
      fewest broken rules` and `ordered by rules except citations, then
      age`, written to the order's issue and read back from it with the
      cycle's `since` time; `ordered by age` still read back, since
      issues already published hold it; a reason that names a broken edge
      worded `before #85, though it ...`, without `by age` or `by
      override` after the number; and, in `order --json`, `fewest broken rules` and `rules
      except citations, then age` as values of `ordered_by` beside
      `override`, in place of `age`
- [x] 10.3 Tests in `test_order.py` for each scenario of the
      consecutive requirements in the spec that start at *A cycle's members
      share one place* and end at *A cycle override is read from the
      order's issue*
- [x] 10.4 SKILL.md's *A person's choice in a cycle* and
      `.agents/skills/sequencer/README.md` say how a cycle's members are
      ordered

## 11. A requirement's title wrapped over two lines

- [x] 11.1 `order.py` and `changes.py`: find citations as *A change that
      names another change's requirement comes after it* says. Leave out the
      change's own delta header lines first, and only then turn line breaks
      into spaces, since the script recognises a header by the start of its
      line
- [x] 11.2 A tagged test in `test_order.py` for each of *A title wrapped
      over two lines is a citation*, *A title that differs in more than
      whitespace is no citation* and *A change's own delta header is no
      citation*
- [x] 11.3 SKILL.md's *A person's choice in a cycle* and
      `.agents/skills/sequencer/README.md`, where they say what a citation
      is, say that a title wrapped over several lines counts
- [x] 11.4 `changes.py`: leave out the FROM and TO lines of the change's own
      renames along with its header lines, with tagged tests in
      `test_order.py` for *A rename's own lines are no citation*. SKILL.md's
      *The links the script reads* names those lines among the ones not
      searched for citations
- [x] 11.5 Once 11.1 and 11.4 are on main, run `setup-ci --force` from a
      checkout of main, under the owner's gh login. It rewrites
      `.github/workflows/sequencer.yml`, pinning the newest commit on main
      that changes the sequencer. The workflow runs the sequencer's scripts
      from the pinned commit, so it gets 11.1 and 11.4 only when the pin moves

## 12. Two changes to one requirement

- [x] 12.1 `changes.py` and `order.py`: report each pair of changes that the
      requirement *Two changes to one requirement are reported* describes, in
      the form that the requirement *A reported pair has one entry, on the
      later pull request* gives.
      Match requirements by capability and title, taking the capability from
      the `spec` field of each delta in `openspec show --json`
- [x] 12.2 A tagged test in `test_order.py` for each scenario of the two
      requirements that 12.1 names
- [x] 12.3 SKILL.md and `.agents/skills/sequencer/README.md` say what the
      report means, and that a `Builds on:` line in the change that should go
      second replaces the report with an order
- [x] 12.4 Once 12.1 is on main, move the workflow's pin as task 11.5 does,
      so that the workflow runs the sequencer's scripts with 12.1 in them

## 13. Lines that name what an item waits on, and blocks that say why

- [x] 13.1 `order.py` and `render.py`: write each item's line in the
      order's issue as *An item's line names what it waits on by number*
      says, and its `shares a requirement with` entry as *A line names
      the pull requests it shares a requirement with* says. A line keeps
      what other requirements already put on it: the mark on a cycle
      member's line, `tied to no issue` and the line's `not counted:`
      entries, each as its own requirement says
- [x] 13.2 `render.py` and `sequencer.py`: write the line in full, as
      *`order` prints every line in full* says, for every item in what
      `order` prints. In `order --json`, that is each item's `line` field
      and the order's text in the `text` field
- [x] 13.3 Tagged tests in `test_order.py` and `test_publish.py` for
      each scenario of the two requirements that 13.1 names and the one
      that 13.2 names, and for the scenario *A cycle keeps its time when
      a member's line holds reasons*, which reads such a line back. Change
      the tests of *Two changes to one requirement are reported* and *A
      reported pair has one entry, on the later pull request* to read the
      block and
      `order`'s output, as their scenarios say
- [x] 13.4 SKILL.md and `.agents/skills/sequencer/README.md` say that
      the order's issue names what each item waits on by number, and
      that the item's block and `order` give the reasons. SKILL.md's
      commands table says that `order` prints the order with each line's
      reasons, and its *Two changes to one requirement* says that the
      report is in the later pull request's block, and that the same
      pull request's line in the order's issue names the other pull
      request by number
- [x] 13.5 `render.py`: an item's block gives no place, as *Each item's
      body carries a block saying what it waits on* says, and `order.py`
      lists the block's entries as *A block lists its entries by the
      numbers they name* says and writes a cycle's mark as *A cycle's
      mark names the other members by number* says, with a tagged test
      in `test_publish.py` for each scenario of those three requirements.
      SKILL.md and `.agents/skills/sequencer/README.md` no longer say
      that a block gives its item's place
- [x] 13.6 Once 13.1, 13.2 and 13.5 are on main, run `setup-ci --force`
      from a checkout of main. It pins the workflow to the newest commit on
      main that changes the sequencer, so that the workflow publishes the
      lines as 13.1 leaves them and the blocks as 13.5 leaves them
