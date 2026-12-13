## Open Questions

Each is a choice for the repository's owner, with its options and a
recommendation.

1. **How an approver without write access approves from their answer
   service.** An approver may run their own inquisitor answer service,
   which posts their answers through a bot account of theirs, its relay.
   reach tags every approver in its questions
   (adamstallard/shared-skills#135), so every approver sees them. But
   reach counts a relay's `User says: ` post only through the answer file
   the answer service pushes to the repository's `questions` branch, and
   that push needs the approver to have write access. A place on reach's
   approver list grants none, so an approver without it can approve only
   by commenting themselves. Options: reach counts a relay's post as the
   approver's yes when their list entry names that relay, which works on
   every platform the answer service relays; or every approver gets
   write access, which also lets them change the repository. Recommend
   the first.
