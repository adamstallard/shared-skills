## Open Questions

- **Can a pull request carry GitHub's "blocked by" relation?** (task 0.1)
  If not, the relation orders only issues.
- **Can a pull request's timeline tell apart the two ways a review
  request ends: GitHub clearing it when the reviewer reviews, and a
  person removing it?** (task 0.3) If yes, a reviewer that a person removed is no longer awaited: where #98 requested `li` and `maya`, and a person removed `li` before `li` reviewed, #98 awaits `maya` and not `li`. If not, a pull request keeps awaiting a reviewer that a person removed.
- **How does a refused "blocked by" read show that GitHub refused
  it?** (task 0.4) When the token cannot read "blocked by" relations,
  the script orders without them, so it needs to tell a refused read from
  an issue with no relations. If a refused read looks like an empty list
  or like the 404 for a missing item, the script first reads an issue that
  the order's issue lists with a "blocked by" edge, and treats an empty answer or a 404 to that
  read as a refusal of every "blocked by" read; with no such issue, the
  order's issue says "blocked by" relations may not have been read. If GitHub
  leaves out silently a relation to another repository's issue the token
  cannot see, the order's issue says that relations to other repositories
  may be missing. Permission reads
  need no such first read: a refused one is a `403`
  (`openspec/specs/inquisitor/decisions.md`).
