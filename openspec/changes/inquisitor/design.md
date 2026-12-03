## Open Questions

The first list below asks one question. It names the task that measures the
answer, and says what the agent does if the answer is no.

### Facts the agents' rules rely on

- **Can the agent open, and write in, a public repository's private
  security advisory?** (task 0.10) GitHub offers no advisories on a
  private repository. On a public one, an admin acting through `gh`
  creates and writes in an advisory, and a GitHub App without the
  `repository_advisories` permission can only file a private report;
  whether an App granted that permission can write in one is still to
  measure. If it cannot, an agent asks a
  vulnerability question only of the person, through the picker, records
  the question and answer nowhere, uses the answer only in the fix's code,
  and reports only that a vulnerability question is blocking.

### Answer-service cases not yet decided

The answer service's spec leaves each of these to the owner.

- What happens to a Linear question whose issue moves to another team? The
  poll of its old team no longer reads it, but the question stays in the
  queue under the old team and the old issue name, even when the person is
  not a member of the new team. Moving an issue changes its update time, so
  if the new team is subscribed too, its poll finds the question again as a
  new one. The question could move to the new team, close
  with a notice, or stay.
- Which status wins when an answer's questions-branch file arrives for a
  question already `ignored`?
