## 1. The checker

- [x] 1.1 `scripts/spec_check.py`: resolve the dependencies in `build_stack` and `stack_onto` with one walk over the `Builds on:` lines, which gives the archive order and, for each dependency, the line and path that led to it. A change is known by its directory name. The walk makes two things needless, so remove them: the check that a proposal lists what its dependencies build on, and the hint to add missing lines in the error that quotes a refusal of `openspec archive`.
- [x] 1.2 Read each pull request at most once for each checked change, as today.
- [x] 1.3 Tests in `scripts/test_spec_check.py`, each tagged with the scenario it checks, including a property test over random sets of lines without a loop: each dependency is archived once, after every change it builds on. Rewrite the tests that expect an error for a line that is missing or out of order: `test_a_missing_link_names_the_line_to_add_first`, `test_a_chain_listed_out_of_order_is_an_error`, `test_an_unlisted_dependency_of_a_dependency_that_cannot_be_read_is_an_error` and `test_a_later_rename_does_not_drop_an_earlier_modification`.
- [x] 1.4 Judge a dependency whose pull request has merged by where the checked tree holds its change, archived, open or neither, and never by the requirement names in the specs.
- [x] 1.5 Lower the strict pyright errors in `scripts/spec_check.py` and `scripts/test_spec_check.py`: their total falls from 7139 to 4212. Neither file passes strict mode.

## 2. The guidance

- [x] 2.1 SKILL.md, *Stacked changes*. State these rules:
  - A change needs a line when it modifies, removes or renames a requirement that another open change adds, renames or rewrites. When both rewrite it, only the one that is to be archived second needs the line. The change needs no line for one that a change it already names builds on, nor for one that it only cites.
  - A change also needs a line when a `duplicate` error suggests one, because the change repeats a sentence of a requirement that another open change removes or renames.
  - A proposal does not list the changes beneath the ones it names. An author may list two of them to choose their order.
  - A line may be deleted once the branch holds the result of the change it names.
- [x] 2.2 In the same section, bring the lists of `stack` errors and checks, and the text on how each dependency is archived, in line with the spec.
- [x] 2.3 `openspec-rules.yaml`: the same rule for the agent writing `proposal.md`, copied by hand into this repository's `openspec/config.yaml`.
- [x] 2.4 consistency-read.md, item 3 of the reading order: the reader follows the lines of each dependency too, and applies each after the changes it builds on, as `check` does. The reader also looks for the open change that adds each requirement the change cites, since a citation needs no `Builds on:` line to point there.
- [x] 2.5 README.md: the description of a stacked change, and the troubleshooting entries on a refused dependency, a dependency that cannot be read and an unlisted dependency.
