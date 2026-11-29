## Open Questions

- **Can a pull request carry GitHub's "blocked by" relation?** (task 0.1)
  If not, the relation orders only issues.
- **Can a pull request's timeline tell apart the two ways a review
  request ends: GitHub clearing it when the reviewer reviews, and a
  person removing it?** (task 0.3) If yes, a reviewer that a person removed is no longer awaited: where #98 requested `li` and `maya`, and a person removed `li` before `li` reviewed, #98 awaits `maya` and not `li`. If not, a pull request keeps awaiting a reviewer that a person removed.
- **Should a reply in a review thread end a reviewer's wait?** GitHub
  records each such reply as a submitted review of the pull request's
  newest commit. So as *A pull request awaits a reviewer until they
  review its current head* stands, a reply from a writer other than the
  author, or from a trusted App, ends a team's wait, and a reply from a
  user whose review was requested ends that user's wait, though nobody
  reviewed the new head. If not, the script would count only a review
  that approves, requests changes, or holds a body or a comment that
  starts a thread.
