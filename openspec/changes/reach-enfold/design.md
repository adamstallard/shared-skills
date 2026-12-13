## Open Questions

Each is a choice for the repository's owner, with its options and a
recommendation.

1. **What an agent does when it cannot read a yes posted on Discord.**
   An approver's relay, the bot that posts their answers, may post their
   yes to a new kind of attempt in a Discord channel, and the issue
   asking about that kind links the post. Discord shows a channel's
   messages only to accounts the server lets in, so a later agent whose
   bot is not in that channel cannot check that the yes is unedited and
   from the relay the approver's list entry names. Options:
   - such an agent trusts the `reach-kind` label, which anyone with
     triage access could add;
   - it treats the kind as not approved and says so in the issue, so
     only agents in that channel can run the kind until a yes on GitHub
     is linked;
   - it counts a GitHub comment in which the run that saw the yes quotes
     it with its link, trusting that run's agent as the first option
     trusts whoever added the label.

   Recommend the second.
