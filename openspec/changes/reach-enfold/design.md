## Open Questions

Each is a choice for the repository's owner, with its options and a
recommendation.

1. **Whom an approval question tags.** reach's specs ask approvers
   through the inquisitor skill. The inquisitor's requirement *A
   question in a post tags one person who can decide, if there is one*
   has a question tag one person with write access to what it concerns.
   An approver may lack write access to reach's repository, and the
   inquisitor's answer service shows a person only questions that reach
   them by a tag, so an approver without write access never sees the
   question. Nor can their answer service push an answer file for them,
   so only a yes they comment themselves can count. Options: the
   inquisitor lets reach name whom its approval question tags, much as
   it already lets a skill mark a question as one a person must decide;
   or every approver gets write access to the repository, which also
   lets their answer files count, though a question would still tag only
   one approver, not all. Recommend the first, as its own change to the
   inquisitor spec.
