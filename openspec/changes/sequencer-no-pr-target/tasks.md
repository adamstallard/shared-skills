Every test tags the scenario it checks with `@scenario sequencer:
<Scenario name>` (spec-trace). This change archives after the sequencer
change it builds on, since the requirements this change modifies and
removes are only in that change's delta.

## 1. The workflow template

- [ ] 1.1 `.agents/skills/sequencer/ci/sequencer.yml`: drop the
      `pull_request_target` trigger, keep `pull_request_review`, and
      reword the header comment where it assumes pull request events
- [ ] 1.2 `test_setup_ci.py`: in `test_triggers`, assert no
      `pull_request_target` and no `pull_request` trigger, and move its tag
      to *Of the pull request event types, only pull_request_review triggers a
      run*; delete the test
      tagged *A review request starts a run*, whose scenario is gone; and
      write a test for *A merge starts a run*, or tag an existing one that
      checks it

## 2. When agents publish

- [ ] 2.1 SKILL.md's *When to run it*: after opening or changing an issue
      or pull request, run `publish`, whether or not the repository has
      the workflow, since the workflow runs on no pull request event but a
      review; where the workflow exists, `publish` dispatches it
- [ ] 2.2 README.md: fix any line saying the workflow runs on every pull
      request event

## 3. shared-skills' own workflow

- [ ] 3.1 Once the template change is on main, run `setup-ci --force`
      from a checkout of main, logged in to gh as a writer of
      adamstallard/shared-skills (the owner's login), so that
      `.github/workflows/sequencer.yml` pins in `SEQUENCER_SKILLS_COMMIT`
      a commit holding the new template, and land that file in a pull
      request of its own

## 4. The model

- [ ] 4.1 `openspec/specs/sequencer/model/`: in `Sequencer.tla`, a push to
      a pull request's branch and a new pull request's change start no
      run unless a `publish` dispatches one; say so in the model's
      README, rerun TLC on every config, and amend this change's spec
      delta where an invariant fails
