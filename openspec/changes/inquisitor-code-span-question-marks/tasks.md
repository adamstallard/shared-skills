In every task below, each test tags the scenario it checks with
`@scenario inquisitor: <Scenario name>`, as the spec-trace skill requires.

## 1. Question marks inside code spans

- [ ] 1.1 In `.agents/skills/inquisitor/scripts/qtext.py`, have
      `_stray_marks` and `holds_question_mark` skip each `?`, and each
      character reference for one, that lies inside a code span. Find
      the code spans with `_Reducer`, which already reads an unclosed
      backtick as text. Read each whole paragraph, not each line, since
      a span may wrap onto the next line. This covers
      `read_regions`, the title rule and the Linear summary rule
      (inquisitor spec: *An
      agent's post declares its questions in three regions*, *A title
      holding a question is refused*, *A question in Linear summary text
      is refused*)
- [ ] 1.2 In the same file, have `_paragraph_questions` and
      `_sentence_end` treat a `?` from a code span's inner text as ending
      no sentence, which also changes what the answer service takes from
      a person's message (inquisitor spec: *A sentence and a question's
      terms are defined*)
- [ ] 1.3 Tests for *A question mark in a code span needs no region*,
      *A question mark in a code span ends no sentence*,
      and for the code-span lines added to *A question in a title is
      refused on GitHub, Linear and Discord* and *A question in a Linear
      project's summary is refused*
- [ ] 1.4 Run strict pyright on each Python file edited, per AGENTS.md
