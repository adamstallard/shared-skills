## Open Questions

- **Should spec-check's hook block a named hand-back that gh-shell does
  not find?** gh-shell finds a hand-back only where gh is the command of a
  simple command made of plain words, in a command its reader can split.
  So the hook lets through, unblocked, a hand-back that names its pull
  request and repository but sits after another program (`timeout 60 gh
  pr ready 12 -R o/r`), holds a word that expands (`gh pr edit 12 -R o/r
  --add-reviewer adam --body "$(cat b.md)"`), or sits in a line the reader
  cannot split (`gh pr ready 12 -R o/r # it's done`). The reviewer is
  notified, and only spec-check's workflow, where a repository has it,
  catches the hand-back afterwards. This change specs the code as it is,
  and archives with the question still open: blocking these would change
  the code, in a change of its own that the repository's owner decides.
