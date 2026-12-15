## 1. Code

- [ ] 1.1 In `scripts/tagging.py`, remove `TagArgs.persons`, `choose_named`,
      the `--person` refusals in `run`, and the module docstring's
      sentence about named people. `run` always calls `choose`. Keep
      `github.gh_login`, which `github.py` still uses.
- [ ] 1.2 In `scripts/inquisitor.py`, remove the `tag` command's
      `--person` option and stop passing `persons` to `TagArgs`.

## 2. Tests

- [ ] 2.1 In `test_tagging.py`, delete `test_each_named_person_is_tagged`,
      `test_named_own_login_for_an_app_post_records_the_identity`,
      `test_person_only_for_a_required_question`,
      `test_own_login_asked_not_tagged` and
      `test_unreadable_own_login_never_tags_it`, the `persons` parameter
      of the `tag` helper, and the `gh_login` mock if nothing else uses it.
- [ ] 2.2 In `test_inquisitor.py`, drop the `--person` lines from
      `test_tag`.
- [ ] 2.3 In `test_hooks.py`, delete `test_tag_lines_for_each_named_person`.
- [ ] 2.4 In `test_log_command.py`,
      `test_tagged_answer_without_write_access_is_input` tags the removed
      scenario *A tagged person's answer without write access stays
      input*. Delete it, or retag it to an existing scenario whose WHEN
      and THEN it checks.
- [ ] 2.5 In `test_skill_md.py`, delete `test_a_requiring_skill_names_whom_it_tags`,
      and make `test_the_posts_own_login_is_asked` check task 3.1's new
      sentence about the picker, with no `@scenario` tag, since its
      scenario is gone.

## 3. SKILL.md

- [ ] 3.1 In the *Tag* bullet, remove the sentence about a requiring
      skill naming people, and the Linear or Discord sentence about the
      people it names. When the JSON `tag` prints has `picker` true, its
      `lines` list is empty, so say to ask the question through the
      picker instead of posting it.

## 4. Archive

- [ ] 4.1 In the inquisitor spec's Purpose, which archiving does not
      change, replace the citation *A tag line names the person a posted
      question tags* with *A tag line names whom a posted question tags*,
      and do the same in `qtext.py`'s comment and in answer-service's
      *Each item of a bot's message reaches the person its tag line
      mentions*.
- [ ] 4.2 Archive the change, and run spec-trace's `check`.
