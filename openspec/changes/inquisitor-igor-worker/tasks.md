## 0. Measure before building

design.md's Open Questions say what the software does if each task's fact
does not hold. Record each result on its task's line below, and as Evidence
in the decision record of each capability it bears on; task 0.4's result
goes in igor issue #247's body instead, since it is a fact about igor's
host. In the same commit, write the requirements the result supports, and
drop the task's Open Question unless the result leaves a choice to the
repository's owner.

- [x] 0.1 Record, once an igor change defines it, the form of the fixed
      marker on igor's handback comments on GitHub and on Linear, a marker
      that no text the Igor quotes from its item can produce, by which the
      answer service tells a handback from the Igor's other comments.
      Result: igor writes `<!-- igor:handback -->` as the first line of
      every handback (igor's handoff comment) and starts no other comment
      with it. Quoted text can't stand before a comment's first line, so
      the marker in that place meets the task. On Linear, a comment so
      written reads back with that first line (igor PR #216's task 7.11,
      measured 2026-12-05). That PR is unmerged; task 4.3 below waits on
      its merge
      ([igor PR #216's graceful-handoff spec](https://github.com/adamstallard/igor/blob/fb8a074f347bd5637423d892c43263bc49f1784d/openspec/changes/lore-search/specs/graceful-handoff/spec.md#L27-L43))
- [ ] 0.2 Check that igor sets `IGOR_RUN` as igor PR #216 specifies, once
      igor builds it
- [ ] 0.3 That the handback comment URL an Igor records equals character
      for character the URL the answer service builds from what it polls,
      on GitHub and Linear. Where they differ, both sides write and compare
      one canonical form
- [ ] 0.4 Whether an Igor's host has Python and the inquisitor skill
      installed for the Igor's own process, not only for its workers, so
      the Igor can run `branch-search` (inquisitor spec: *The Igor reads
      questions branches with the script*)
- [x] 0.5 How the answer service tells that a GitHub App or a Linear app
      user is an Igor's, in a form no other account can take on. A slug
      proves nothing, since anyone can register a GitHub App or Linear app
      with any free name, `igor-` ones included. Result: each Igor's
      identity is `igors/<role>.yaml` on the lore repository's default
      branch, added by a reviewed pull request, in the form the
      answer-service requirement *An identity file names an account only
      in igor's form* sets; igor refuses to start unless the file's text
      is exactly what `igor identity <role>` prints
      (igor PR #216's surface-adapter spec, *The identity file has one
      exact form*, at
      [c6004974](https://github.com/adamstallard/igor/blob/c6004974/openspec/changes/lore-search/specs/surface-adapter/spec.md)).
      The answer service reads it with the person's credentials from each
      configured lore repository
- [ ] 0.6 Once igor PR #216's task 7.3 reports, whether an Igor worker can
      feed `igor lore-search` the question on standard input, or which
      other way #216 gives the command to take it (inquisitor spec: *In an
      Igor's run, filter 1 searches through igor*)
- [x] 0.7 Whether an Igor's worker can run this skill, with a lore clone
      and `inquisitor.json` in reach. It can't. By the specs of igor PRs #174 and #175 it still can't once they
      land; neither is built yet, so this can't be tried. So the open tasks below wait on the igor changes that igor
      issue #247 lists

## 1. Igor-worker mode

- [x] 1.1 The script tells an Igor's run by `IGOR_RUN` and says so; filter 1
      then searches lore only through `igor lore-search`, passing the
      question on standard input, and a worker's covers only its working
      tree besides; `cite` pushes nothing (inquisitor spec: *The script
      tells an Igor's run by IGOR_RUN*; *In an Igor's run, filter 1 searches
      through igor*; *An Igor worker's search covers only its working tree
      beyond lore*)
- [x] 1.1b `branch-search --item`, which leaves out each file more private
      than the item and shows a file about another repository as input, and
      `file-answer`, which prints only one questions-branch file's answer,
      or `null` (inquisitor spec: *A branch search takes the item it is
      for*; *The script prints one questions-branch file's answer*). Both
      are under the test that compares each command's JSON with its stored
      copy
- [x] 1.2 The `log` command in Igor-worker mode, which writes no answer and
      no `asked_in` (inquisitor spec: *The log command in Igor-worker mode
      writes no answer*). It logs a question or an answer. Logging a miss
      during a run is open work: a miss file needs its question's `asked`
      and `repository`, and nothing gives a worker either
- [ ] 1.3 `lore` during an Igor's run: it opens nothing and writes the
      entry into the run's report for the Igor to propose. igor
      PR #216 has been asked to specify that (inquisitor spec: *During an Igor's run, the Igor proposes
      the run's lore entries*)
- [ ] 1.4 Keep the JSON of `branch-search`, `miss-check` and `file-answer`
      as igor agrees it, since the Igor runs these commands for its worker:
      a change to a stored copy under `fixtures/json/` waits for igor's
      agreement
- [ ] 1.5 Once igor provides `igor lore-search` and a role's `commands` can
      list the skill's script, build the rest of Igor-worker mode

A review found and reproduced the bugs in tasks 1.6 to 1.10, which are in
filter 1's search during an Igor's run. Fix them before any Igor runs the
skill in real work.

- [x] 1.6 Fixed: the script sent a question with a category
      (vulnerability, secret or personal) to `igor lore-search`. Such a
      question must not leave the machine, and that command has the Igor
      read questions branches on GitHub. Now the script sends none, and its
      search output names lore as not searched
- [ ] 1.7 The script ignores `landed: false` in what `igor lore-search`
      returns, so it treats a decision on an unmerged branch as an answer
- [ ] 1.8 The script crashes when `igor lore-search` returns invalid UTF-8,
      or when the question holds a lone surrogate
- [ ] 1.9 When `igor lore-search` returns a miss, or a question no one has
      answered, the script's hit has an empty quote and the returned text is
      lost
- [x] 1.10 Fixed: in a worker's working tree, the script counted a
      document that `.gitignore` matches as a decision. Now it counts it as
      input, since no commit holds it

## 2. The answer service

- [x] 2.1 Read an Igor's handback by its account (task 0.5) and marker
      (task 0.1): its newest handback shown, its untagged question sent to
      the item's assignee, and the Igor's log file following that handback.
      Open task 0.3 confirms, separately, that an Igor's recorded handback
      URL matches the one the answer service builds (answer-service spec: *A handback is an Igor's comment holding igor's
      marker*; *An account is an Igor's only when igor's identity file
      names it*; *An identity file names an account only in igor's form*; *Only an item's newest handback is shown*; *A handback's
      untagged question goes to the item's assignee*; *An Igor's log file
      follows its own handback comment*)
- [x] 2.2 The preview's line saying an answer also reaches the run on its
      item, for an Igor's question on a more private repository
      (answer-service spec: *The preview says when an answer also reaches a
      more visible item's run*)

## 3. Docs

- [x] 3.1 `SKILL.md`: an Igor worker asks only in its handback comment, and
      raises igor's flag for a categorized question, listing once each
      category its run met and marking those of the questions it stopped on
- [x] 3.2 `README.md` held a line saying that no comment counts as an
      Igor's handback; the commit that built task 2.1 removed it

## 4. Tests and archive

- [ ] 4.1 Once igor PR #202 has set the path of the scribe's records, make
      filter 1 search them there, in the repository a question concerns and
      in the lore repository
- [ ] 4.2 Write a tagged test for each scenario `spec_trace.py report
      --include-changes` marks `none` in this change. Until its rule is
      built, a scenario gets no test, not even a skipped one
- [ ] 4.3 Archive only once igor PR #216 has merged (filter 1's search in
      an Igor worker depends on it) and tasks 4.1 and 4.2 are done.
      Point the spec's links to igor PR #216's specs at igor's
      `openspec/specs/` on main, and each decision
      record's link to tasks.md at the archived tasks.md
