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
sequence*, an `api` SHALL complete a sequence only when the line holds,
anywhere after it, a `<key>=<value>` given to `-f`, `-F`, `--field` or
`--raw-field`, or the option `--input`.

#### Scenario: A plain GET in a line the reader can't split sends no post

- **WHEN** a hook asks about `for n in 1 2; do t="$(gh api
  "repos/o/r/issues/$n" --jq .title)"; echo "$t"; done`, about `while read
  -r n; do gh api "repos/o/r/issues/$n"; done < <(seq 3)`, and about
  ``n=`cat n`; gh api repos/o/r/issues/$n | cut -d: -f1``
- **THEN** the reader reports that each line sends no post
- **AND** it reports the same of ``n=`cat n`; gh api
  repos/o/r/issues/$n/comments -f "$F"``: it may post, but only a line
  that shows it sends text is blocked

#### Scenario: An unsplit line whose api may send text is unreadable

- **WHEN** a hook asks about ``q=`cat q`; gh api -X GET search/issues -f
  q="$q"`` and about `t="$(gh api repos/o/r/git/trees --input t.json)"`
- **THEN** the reader reports each line as unreadable
- **AND** it reports the same with `-F`, `--field` or `--raw-field` in place
  of `-f`

### Requirement: A gh api write to a git data endpoint is no post

As an exception to *A gh api call clearly posts when it sends text*, a call
in a line the reader splits SHALL send no post when its endpoint is
`repos/<owner>/<repo>/git/` and then `blobs`, `commits`, `refs`, `tags` or
`trees`, alone or with a `/` or `?` and more text after it, and no unquoted
`$(…)` comes before the endpoint.

#### Scenario: A git data write sends no post

- **WHEN** a hook asks about `gh api repos/o/r/git/blobs -X POST --input
  b.json`, the same call with `trees`, `commits`, `refs` or `tags` in place
  of `blobs`, and `python3 /abs/github_app.py api repos/o/r/git/blobs -X
  POST --input b.json`
- **THEN** the reader reports that each sends no post

#### Scenario: A write to an endpoint not written as git data is unreadable

- **WHEN** a hook asks about `gh api "$E" -X POST --input b.json`, and about
  `gh api repos/git/blobs/issues -f title=x`, whose owner is `git` and
  whose repository is `blobs`
- **THEN** the reader reports each as unreadable

#### Scenario: A git data write with a substitution before its endpoint is unreadable

- **WHEN** a hook asks about `gh api -f sha=$(git rev-parse HEAD)
  repos/o/r/git/refs/heads/x`
- **THEN** the reader reports it as unreadable

### Requirement: A git data endpoint may be written in several ways

The endpoint that *A gh api write to a git data endpoint is no post* names
SHALL still count when it is in quotes or has a `/` before `repos`. A
variable may stand for the owner, the repository or both, gh's `{owner}` for
the owner, and gh's `{repo}` for the repository.

#### Scenario: Each way of writing a git data endpoint sends no post

- **WHEN** a hook asks about `gh api <endpoint> -f sha=abc` with each of the
  endpoints `/repos/o/r/git/refs`, `"repos/$R/git/refs/heads/$b"`,
  `'repos/o/r/git/refs?x=1'`, `repos/$O/r/git/refs`, `repos/o/$N/git/refs`,
  `repos/$O/$N/git/refs` and `repos/{owner}/{repo}/git/refs`
- **THEN** the reader reports that each call sends no post
