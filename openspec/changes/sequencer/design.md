## Open Questions

- **Can a pull request carry GitHub's "blocked by" relation?** (task 0.1)
  If not, the relation orders only issues.
- **Can a pull request's timeline tell apart the two ways a review
  request ends: GitHub clearing it when the reviewer reviews, and a
  person removing it?** (task 0.3) If yes, a reviewer that a person removed is no longer awaited: where #98 requested `li` and `maya`, and a person removed `li` before `li` reviewed, #98 awaits `maya` and not `li`. If not, a pull request keeps awaiting a reviewer that a person removed.
- **Should a failing model call be retried on every run?** Where the
  repository chose its API key, every run that can publish an order calls
  the model for the pairs of changes still unchecked. When the call for a
  pair fails every time, as when the request is too large or the reply
  never parses, each run that a comment, edit, label or review starts
  makes another paid call. If yes, that cost is accepted. If no, the rule
  must say when a pair whose call failed is tried again, such as once one
  of its changes is revised.
