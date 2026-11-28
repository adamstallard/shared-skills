## Open Questions

- **Can a pull request carry GitHub's "blocked by" relation?** (task 0.1)
  If not, the relation orders only issues.
- **Can a pull request's timeline tell apart the two ways a review
  request ends: GitHub clearing it when the reviewer reviews, and a
  person removing it?** (task 0.3) If yes, a reviewer that a person removed is no longer awaited: where #98 requested `li` and `maya`, and a person removed `li` before `li` reviewed, #98 awaits `maya` and not `li`. If not, a pull request keeps awaiting a reviewer that a person removed.
