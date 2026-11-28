## Open Questions

- **Can a pull request carry GitHub's "blocked by" relation?** (task 0.1)
  If not, the relation orders only issues.
- **Can a pull request's timeline tell apart the two ways a review
  request ends: GitHub clearing it when the reviewer reviews, and a
  person removing it?** (task 0.3) If yes, a reviewer that a person removed is no longer awaited: where #98 requested `li` and `maya`, and a person removed `li` before `li` reviewed, #98 awaits `maya` and not `li`. If not, a pull request keeps awaiting a reviewer that a person removed.
- **Should a caller where the workflow exists list a blocker that the
  workflow's token cannot read?** A person decides; no measurement
  settles it. A session whose token can read a private repository would
  list that repository's blocker of #15 as a link in the order's issue,
  whereas the workflow writes `Items with "blocked by" relations the
  token could not read: #15.` The workflow run that the session's edit
  of the issue triggers would then rewrite that text. Meanwhile the
  private issue's repository and number stand in the order's issue, which
  everyone who can read this repository sees. If the answer is no, such
  a caller writes that line for each item the workflow named and lists
  none of those items' blockers outside the order.
