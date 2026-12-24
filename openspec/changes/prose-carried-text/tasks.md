## 0. Measurements

- [x] 0.1 How much of a modified requirement is carried text, measured on
      2026-12-23 at 6136cdb7. For each change on this repository's main
      whose delta modifies requirements, each modified requirement was
      compared, sentence by sentence, with the requirement of the same title
      in main's `openspec/specs/` just before the delta reached main. Titles
      and scenarios were included, and each run of whitespace counted as one
      space. Five changes modify 19
      requirements that had an earlier text. Of their 214 sentences, 137
      (64%) equal one in that text.
- [x] 0.2 What archiving does with verbatim markers, run with OpenSpec 2.0.0
      on 2026-12-23. In a scratch repository, a delta modified a requirement
      and put its first sentence between `<!-- prose:verbatim begin -->` and
      `<!-- prose:verbatim end -->`. `openspec validate --strict` passed, and
      `openspec archive` wrote both marker lines into
      `openspec/specs/<capability>/spec.md`.
- [x] 0.3 Which `gh api` lines the post reader calls unreadable, run through
      `read_command` in `.agents/lib/gh-shell/post_reader.py` at 6136cdb7
      on 2026-12-23:
      - In a line the reader can split, every GET sends no post, a loop's
        `gh api "repos/o/r/issues/$n"` included.
      - The same GET inside `"$(…)"`, beside `< <(…)`, or in a line with a
        backtick, `$'…'` or `${#x}` is unreadable.
      - Each write to `git/blobs`, `git/trees`, `git/commits`, `git/refs`
        and `git/tags` with a field or `--input` is unreadable.
- [x] 0.4 What findings about carried text cost, counted on 2026-12-23 in
      the cold-read reports and refusals that agents working on
      adamstallard/igor saved:
      - For adamstallard/igor#150, prose refused to sign one commit
        whose author had left 10 findings unfixed without asking a person, 9
        of them about text copied from adamstallard/igor#143.
      - Not counted here, but reported by the agents that moved a list into
        the bodies of 28 igor issues: for 16 of them, prose would not sign
        the new body, because of 5 to 23 findings in text already there.
- [x] 0.5 What the cold read of an archive commit costs, measured on
      2026-12-23:
      - `git log origin/main --format='%h %(trailers:key=Prose,valueonly)'
        --diff-filter=A -- 'openspec/changes/archive/*/proposal.md'` lists
        the eleven commits that archived a change. By their trailers, each
        had a cold read of all the docs it changed, with 5 to 68 findings,
        271 in total, of which 266 were fixed.
      - By the trailers of earlier commits that changed the same deltas,
        each delta had already had a cold read.
      - Compared as in 0.1, each of the eleven added sentences to a spec in
        force that were neither in the archived delta nor written by
        `openspec archive`, so its author had reworded the copied text.
- [x] 0.6 What `openspec archive` writes that no delta holds, run with
      OpenSpec 2.0.0 on 2026-12-23 in a scratch repository. Into a new spec
      it wrote the title `# <capability> Specification` and the headings
      `## Purpose` and `## Requirements`. When the delta had no Purpose, it
      wrote `TBD - created by archiving change <change>. Update Purpose
      after archive.` In a spec that existed, the only text of its own
      was the heading with a renamed requirement's new title, which the
      delta holds on a `TO:` line.
- [x] 0.7 How often a git data write holds an unquoted `$(…)` before its
      endpoint, and what letting it through costs, measured on 2026-12-24:
      - No agent had run such a write in 88,359 distinct Bash commands from
        one machine's Claude Code transcripts. The only commands holding one
        were scripts testing this reader.
      - The splitter cuts such a call at the `$(`, and the part before it
        looks like a post. Code that let such a call through went through three
        bug-hunter iterations. One version let real posts through, and the
        last still blocked two shapes of git data write.

## 1. prose

- [ ] 1.1 In `.agents/skills/prose/scripts/prose.py`, split a doc and its
      source into sentences and mark the carried ones. Drop an item whose
      added lines hold only carried text.
- [ ] 1.2 Add the `base-specs` command to `spec_check.py`, and describe it
      in spec-check's `SKILL.md`. In prose, find a delta's base specs: the
      default branch's or, for a stacked change, those the command prints.
- [ ] 1.3 Mark carried text in the saved brief, and record it with the pass
      token, so that the call that checks the report uses the comparison
      the brief was made with.
- [ ] 1.4 Drop findings that quote only carried text before asking for
      answers, ignoring the marks inside a quote.
- [ ] 1.5 Add `sign --edits <URL>`, reading the body with `gh`.
- [ ] 1.6 Refuse verbatim markers in an open change's delta spec.
- [ ] 1.7 In `cold-read.md`, say what the marks mean. In `SKILL.md`,
      `reference.md` and `README.md`, describe carried text, `--edits` for
      an edit of an issue or pull request body but not for replacing it with
      one written afresh, and where verbatim markers are refused.
- [ ] 1.8 When a commit archives a change, compare the text that the commit
      adds to each spec in force with the archived delta.

## 2. The post reader

- [x] 2.1 In `.agents/lib/gh-shell/post_reader.py`, let git data writes
      through in a line the reader splits, unless a `$(…)` comes before the
      endpoint. In a line it cannot split, count an `api` only when a field
      or `--input` follows it.
- [x] 2.2 In prose's `README.md` and `reference.md`, describe what
      its posting hook lets through now.
- [x] 2.3 Check that the inquisitor's post hook, which uses the same reader,
      still passes its tests.

## 3. Tests

- [ ] 3.1 Tag a test for every scenario of this change, until spec-trace's
      `report --include-changes` shows none untagged.
- [ ] 3.2 Run strict pyright on each Python file edited, as `AGENTS.md`
      says.
- [ ] 3.3 Archive the change, point the links to this file in
      `openspec/specs/prose/decisions.md` and
      `openspec/specs/gh-post/decisions.md` at its archived path, and run
      spec-trace's `check`.
