## Open Questions

1. **Whether the session's own login may be among the people a skill
   names.** Reach, a skill that requires its approvers' yes, passes a
   repository's admins as `--person`, and the person running the agent
   may be one of them. When the agent posts as that person's own login,
   not as a GitHub App, the question tags them on their own post. *A
   question no candidate can decide turns to the session's login* avoids
   this: it tags the session's login only on a post that goes out as an
   App, and otherwise asks through the picker. Options:
   - (a) Accept the self-tag.
   - (b) The script leaves that login out of the tag lines. The agent
     posts for the others and, with a person in the session, also asks
     that person through the picker, an exception to the scenario *Each
     person a requiring skill names is tagged*. With no person in the
     session, that person is not asked.
   - (c) The script refuses such a `--person`.

   Recommend (b): like the existing rule, it never tags a person on their
   own post, and still asks them when they are present.
