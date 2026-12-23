## MODIFIED Requirements

### Requirement: A command mentions a gh post verb by one of a closed list of word sequences

When the reader cannot split a line into simple commands, it SHALL report
the line as unreadable if the line's text **mentions** a gh post verb, and
as sending no post if not. A text mentions one when it holds one of these
sequences, or one that *A command mentions a gh post verb by a skill's
sequence* lists, each part anywhere after the one before it:

- `gh`, then `pr` or `issue`, then a post verb that *The gh post verbs are
  a closed list* lists for that word;
- `gh`, then `api`.

#### Scenario: A line the reader can't split is judged by what it mentions

- **WHEN** a hook asks about the command `git commit -m "$(cat <<'EOF' …
  EOF)"`, whose heredoc holds the line `Teach the reader about gh pr
  comment`, and about ``echo `date`; gh api repos/o/r/issues/5/comments -f
  body=hi``
- **THEN** the reader reports each as unreadable, though the first only
  mentions a post command and runs none
- **AND** it reports that `git commit -F msg.txt`, ``echo `date`; gh pr
  view 5`` and `gh pr merge 5 --body "$(cat c)"` send no post, `merge` being no
  post verb
- **AND** it reports ``echo `date`; python3 /abs/github_app.py api
  repos/o/r/issues/5/comments -X POST --input c.json``, and the same line
  with `"$G"` as the script, as unreadable

## ADDED Requirements

### Requirement: An unsplit line's api counts only when it may send text

As an exception to *A command mentions a gh post verb by one of a closed
list of word sequences* and *A command mentions a gh post verb by a skill's
sequence*, an `api` SHALL complete a sequence only when **its text**, from
that `api` to the next one or the line's end, holds `--input` or a field
option with a `<key>=<value>`. It SHALL NOT complete one when its text
gives the method `GET` or names a git data endpoint, which *A gh api write
to a git data endpoint is no post* defines.

#### Scenario: A GET in a line the reader can't split sends no post

- **WHEN** a hook asks about `for n in 1 2; do t="$(gh api
  "repos/o/r/issues/$n" --jq .title)"; echo "$t"; done`, about `while read
  -r n; do gh api "repos/o/r/issues/$n"; done < <(seq 3)`, and about
  ``q=`cat q`; gh api -X GET search/issues -f q="$q" | cut -d: -f1``
- **THEN** the reader reports that each line sends no post
- **AND** the field options are `-f`, `-F`, `--field` and `--raw-field`;
  the `-f1` of `cut` has no `<key>=<value>`, so it does not count as one
- **AND** it reports the same of ``n=`cat n`; gh api
  repos/o/r/issues/$n/comments -f "$F"``: it may post, but only a line
  that shows it sends text is blocked

#### Scenario: Each api call in an unsplit line is judged by its own text

- **WHEN** a hook asks about `s="$(gh api repos/o/r/git/blobs --input
  b.json)"; gh api repos/o/r/issues/5/comments -f body="$s"`
- **THEN** the reader reports the line as unreadable, since the second
  call's text holds a field and names no git data endpoint

### Requirement: A gh api write to a git data endpoint is no post

As an exception to *A gh api call clearly posts when it sends text*, a call
whose endpoint is a **git data endpoint** SHALL send no post, since it
stores a git object or ref and writes on no issue or pull request. Such an
endpoint reads, as written without its quotes and any leading `/`,
`repos/<owner>/<repo>/git/` and then `blobs`, `commits`, `refs`, `tags` or
`trees`, which only a `/` or `?` may follow.

#### Scenario: A git data write sends no post

- **WHEN** a hook asks about `gh api repos/o/r/git/blobs -X POST --input
  b.json`, the same call with `trees`, `commits` or `tags` in place of
  `blobs`, `gh api /repos/o/r/git/refs -f ref=refs/heads/x -f sha=abc`,
  `python3 /abs/github_app.py api repos/o/r/git/blobs -X POST --input
  b.json`, and `t="$(gh api repos/o/r/git/trees --input t.json --jq
  .sha)"`
- **THEN** the reader reports that each sends no post
- **AND** it reports the same of `gh api "repos/$R/git/refs/heads/$b" -X
  PATCH -f sha="$s"`, and of `gh api repos/{owner}/{repo}/git/refs -f
  ref=refs/heads/x -f sha=abc`, since a variable or gh's own placeholders
  may stand for the owner, the repository or both

#### Scenario: A write to an endpoint not written as git data is unreadable

- **WHEN** a hook asks about `gh api "$E" -X POST --input b.json`, and about
  `gh api repos/git/blobs/issues -f title=x`, whose owner is `git` and
  whose repository is `blobs`
- **THEN** the reader reports each as unreadable
