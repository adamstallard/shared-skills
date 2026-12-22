## 0. Measurements

- [x] 0.1 What git prints beside a hand-back, run with git 2.56.0 on
      2026-12-17 against a local bare remote whose `pre-receive` hook
      echoes a pull request URL: `git add` prints nothing; `git commit`
      prints `[main 9c19aa9] https://github.com/o/r/pull/7 ...`, its
      summary starting with `[`, even when its message is two URLs; and
      `git push` prints the hook's lines as `remote:
      https://github.com/o/r/pull/7`.

## 1. gh-shell

- [x] 1.1 In `.agents/lib/gh-shell/handbacks.py`, find hand-backs with one
      finder over every gh call, in gh-post's reader's split, or in the plain
      split when the reader cannot split the line, and in a shell's `-c`
      word up to two deep. Read a word that is not literal as unknown.
      Delete `handback_anywhere`, `loose_words` and `plain_words`, whose
      work the finder does.
- [x] 1.2 Judge with `post_reader.literal` for every word, and with one
      list of commands that may stand beside a hand-back, in place of
      `ALONGSIDE` and the shorter list of commands allowed beside a
      hand-back naming no pull request (gh-shell's decisions.md says
      why). Delete `NAMES_PR`, the `printf -v` check, and the `narrow`
      flag that `handbacks_in_command` returns beside its reason. Delete
      `expands` if nothing else uses it.
- [x] 1.3 Count a closing `fi`, `done` or `}` alone as no command, and give
      a reason for every hand-back found and not judged.
- [x] 1.4 Read `#` followed by digits, as in `#12`, as a number in `names_its_pr` and
      `number_of`.

## 2. Hooks and docs

- [x] 2.1 In spec-check's `handback.py`, block before the call each
      hand-back gh-shell gives a reason for not judging, telling the agent
      that reason, and drop the note the hook gave after such a call
      (`Note` and `note_for`). Update the module's docstring to match.
- [x] 2.2 Check that prose's hooks (`prose.py`, through `handbacks_in` and
      `gh_alone`), which act at each hand-back, still behave as their tests
      expect now that more hand-backs are found.
- [x] 2.3 Rewrite the hand-back checks in spec-check's `SKILL.md` and
      `README.md` to match this change's specs: drop `echo` and `printf`
      from the commands that may stand beside a hand-back, drop the
      shorter list for a hand-back naming no pull request, drop the rule
      that let a command holding a word starting `~/` be judged, and say that the hook blocks a hand-back gh-shell does not
      judge.

## 3. Tests

- [x] 3.1 Rewrite, for this change's scenarios, the tests tagged with
      scenarios this change removes:
      *A gh call another program runs is not found*, *A command the reader
      cannot split holds no hand-back*, *A gh call with a word that
      expands holds no hand-back*, *A body file under the home folder
      leaves a command judged*, *An escaped dollar and a ~user path
      expand, an escaped glob does not*, *An echo printing a pull request
      URL leaves the command unjudged*, *A printf that builds a URL from
      its arguments is judged*, *A hand-back with no pull request
      number allows only the short list beside it*, and spec-check's *A
      wrapped hand-back gets a note* and *An ordinary command gets no
      note*. Retag spec-check's *A named hand-back is judged on GitHub* as
      *A named hand-back is checked on GitHub*.
- [x] 3.2 Update the tests of each scenario this change rewrites, and tag
      a test for every scenario of the change, until spec-trace's
      `report --include-changes` shows none untagged.
- [x] 3.3 Run strict pyright on each Python file edited, as `AGENTS.md`
      says.
- [x] 3.4 Archive the change, point the link to this file in
      `openspec/specs/gh-shell/decisions.md` at its archived path, and run
      spec-trace's `check`.
