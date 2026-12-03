## Open Questions

In the first two lists below, each bullet names the task that measures its
fact, and says what the software does if the fact does not hold. Some of the
software was built before its fact was measured. The facts of tasks not
ticked in tasks.md are not fully measured; those of 0.45 and 0.25 will be
after this change merges.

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

### Facts the answer service relies on

- **Can the answer service work on Linear?** (task 0.16) If the relay's
  token cannot read the time a Linear issue was assigned, the assignment is
  dated by the time a poll first finds it. If any other part of the task
  fails, Linear stays off and the README says so.
- **Does a prompt the person submits while a judging turn runs join that
  turn?** (task 0.45) A verdict must answer the judging prompt, which the
  mod starts for the model to judge one message. So if the person's prompt
  joins, the mod refuses every `record_verdict` call made after that
  prompt until the turn ends, and the refused call's message awaits judgement again.
- **How does each surface report a post refused for lack of
  permission?** (task 0.25) A refusal
  the answer service cannot tell is for lack of permission counts as
  refused for its text, so the
  answer waits for the person.

### Answer-service cases not yet decided

The answer service's spec leaves each of these to the owner.

- Does a mention in a Linear issue's description make the issue a
  question?
- What happens to a Discord thread with more than 100 messages since the
  last poll? One option: the poll reads the newest 100 and tells the
  person the older ones were not read.
- Does an answer on a questions branch need its `answered_by` to have
  write access, as a log file's does?
- Which status wins when an answer's questions-branch file arrives for a
  question already `ignored`?
- Does a reply without Discord's reply link, paired with a relay post only
  by being the next message in a Discord thread or on Linear, reach the person when it
  mentions only someone else?
- After an answer, is a Discord reply linked to a message other than a
  relay post, such as the question, a new question when it does not
  mention the person?
- Should edits and deletions of messages older than the last one seen be
  noticed? discord-bot reports no edits, so polls miss them.
- Should a poll find a thread started on a message older than the last
  one it saw?
- What does a machine do with another machine's relay post on a question
  it holds as `ignored`?
- A reply comes after a relay post starting `User asks: ` but before an
  answer the person has not yet seen: is it a new question?
- *In a Discord channel only a linked or mentioning message holds a post*
  lets a reply chain that never mentions the asker pass. Should such a
  chain hold back the next relay post until the person has seen it?
- Do the person's own direct messages hold back a relay post?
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
- *An agent's question offers the options its numbered list gives* takes a
  question's options from its numbered list. When the asker later posts a
  reply holding a new numbered list, does the service offer the new
  options in place of the old?
- discord-bot's `check` prints no bot id, so a mention of the relay as
  `<@id>` cannot be matched to it: should `check` print it?
- The answer-service decision record's *Rationale: The poll reads every
  GitHub question source* budgets the poll at 5,000 GitHub requests an
  hour, enough for about 27 repositories. It omits the questions-branch reads made
  through GitHub's API (*The answer service reads the questions branches
  about every minute*), which no `ETag` or rate-limit rule covers. Do they get
  the `ETag` and wait-for-reset rules of *The poll reads every GitHub
  question source*, and how many repositories does the budget then allow?
