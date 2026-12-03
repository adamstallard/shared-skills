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
- What happens to a Discord thread with more than 100 messages since the
  last poll? One option: the poll reads the newest 100 and tells the
  person the older ones were not read.
- Which status wins when an answer's questions-branch file arrives for a
  question already `ignored`?
- Should a poll find a thread started on a message older than the last
  one it saw?
- What does a machine do with another machine's relay post on a question
  it holds as `ignored`?
- A reply comes after a relay post starting `User asks: ` but before an
  answer the person has not yet seen: is it a new question?
- Should a third person's reply to another machine's relay post, made
  since the last poll, hold the next post?
- What becomes of a thread whose first message was deleted, and are later
  edits to that thread's messages still read?
- Should a thread stuck on a transient error hold back posts in its
  channel?
- A `secret`, `personal` or `vulnerability` question is otherwise kept
  by hash only, yet its text stays on disk in two places: in the service's
  own files until the model's first judging turn finds it is such a
  question, and in the Claude Code session transcript, which `answer
  --resume` reloads. Is that acceptable?
- The answer-service decision record's *Rationale: The poll reads every
  GitHub question source* budgets the poll at 5,000 GitHub requests an
  hour, enough for about 27 repositories. It omits the questions-branch reads made
  through GitHub's API (*The answer service reads the questions branches
  about every minute*), which no `ETag` or rate-limit rule covers. Do they get
  the `ETag` and wait-for-reset rules of *The poll reads every GitHub
  question source*, and how many repositories does the budget then allow?
