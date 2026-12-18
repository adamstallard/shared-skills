## Open Questions

- **What happens to a waiting attempt whose kind pull request never
  opens?** reach opens a new kind's pull request, the one that adds the
  attempt's kind file, in a second step after the attempt's issue opens,
  so the pull request can say `Part of` the issue. If the agent never
  takes that step, or reach refuses its description and the agent gives
  up, the attempt stays waiting. No rule closes it, and it blocks any new
  attempt of the same thing, kind and community. Each run reminds the
  agent to take the step. The options:
  - Leave it to a person to close the issue. Nothing changes, but a
    forgotten attempt blocks its thing, kind and community until
    someone notices.
  - Have a run close a waiting attempt that has had no kind pull request
    for 30 days, the default window, with a lesson. One more closing
    rule, and an attempt waiting on a slow agent could close early.
  - Have one step open the issue and the pull request together, writing
    the pull request's body once the issue's number is known. No
    attempt waits without a pull request, but a failure between the two
    writes leaves the same state, so it still needs one of the other
    two.
