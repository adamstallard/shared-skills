## Open Questions

- **With no pull request trigger, should a pull request's own changes reach
  the order only through the acting agent's `publish`?** A push to a
  pull request's branch that revises its change, with no `publish` after
  it, leaves each pair holding that change shown as checked at its old
  hash until the next run, against *The order says plainly what it did
  not check*. Nothing makes a person who pushes by hand run `publish`,
  and an agent acting as a GitHub App can dispatch the workflow only if
  the App has the Actions write permission, which github-app's README
  does not list. The alternative is to trigger on `pull_request`:
  GitHub's default policy does not block it, a pull request from the
  repository's own branches gets a write token, and a fork's run gets a
  read-only token and publishes nothing, as a review's run on a fork's
  pull request already does.
- **Should *The workflow runs no code from a pull request* be narrowed
  to runs whose token the pull request's author lacks?**
  A `pull_request_review` run, like a `pull_request` one, takes the
  workflow file from the pull request's merge commit. So when someone
  reviews a pull request from the repository's own branches that edits
  `.github/workflows/sequencer.yml`, its edited workflow runs with a write
  token. That pull request's author already has write access, so the
  token gives them nothing new. The alternative is to drop the review
  trigger.
