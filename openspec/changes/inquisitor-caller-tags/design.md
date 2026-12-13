## Open Questions

Each is a choice for the repository's owner, with its options and a
recommendation.

1. **How a tagged person without write access gets an answer recorded.**
   Their answer service pushes its answer file to the questions branch of
   the repository the question concerns, and pushing there needs write
   access, so the push is refused for good (answer-service *An owed push
   refused for good is not retried*). Their answer still reaches the
   thread: on GitHub as their own comment or as a `User says: ` post by
   their relay, the bot account their answer service posts as; on Discord
   or Linear as their relay's post. With no answer file, the reach skill,
   which counts a relay post only through an answer file, ignores a yes
   that such an approver gives in their answer service. Options: (a) the
   calling skill counts a relay post itself, from a relay it links to the
   person, such as one named in reach's approver entry; (b) the asking
   agent logs a GitHub relay post as the answer of the user who owns the
   relay's App, when the question tags that user. GitHub's
   `GET /apps/{slug}` gives an App's owner; Discord and Linear give no such
   link, so they would still need (a). Recommend (a), a change to reach's
   spec: it works on all three surfaces and adds no new way for the
   inquisitor to credit a post to a person.
2. **Whether the people a skill names replace the inquisitor's own pick
   or join it.** Replacing it, as this change's inquisitor spec has it,
   tags exactly whom the skill needs. Joining it would make sure someone
   who can decide sees every question, but would also tag someone the
   skill may not count, such as a listed reviewer who is not one of
   reach's approvers. That person's answer would settle the question for
   filter 1 while reach still waits for an approver. Recommend replacing
   it: a skill that wants someone who can decide to see the question can
   name them, as reach does by naming the repository's admins.
