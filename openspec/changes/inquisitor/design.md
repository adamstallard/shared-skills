## Open Questions

In the first two lists below, each bullet's task measures its fact before
anything resting on it is built, and the bullet says what the software does
if the fact does not hold.

### Facts measured before building

- **Can a headless session that is not an Igor worker post?** (task 0.9)
  If it cannot, or the inquisitor script cannot tell, the session counts
  as unable to post and asks nowhere. Once igor builds what igor PR #216
  specifies, task 0.9 also checks that igor sets `IGOR_RUN`, the variable
  by which the script tells an Igor's run apart.
- **Can the agent open, and write in, a repository's private security
  advisory?** (task 0.10) That needs private vulnerability reporting
  enabled, or an admin or security-manager role. If not, an agent asks a
  vulnerability question only of the person, through the picker, records
  the question and answer nowhere, uses the answer only in the fix's code,
  and reports only that a vulnerability question is blocking.
- **Can an advisory's private-fork pull request merge before the advisory
  is published?** (task 0.13) A merge would put the fork's commits on a
  public branch. So whatever task 0.13 finds, the agent commits the
  regression test to the fork, or describes the weakness there, only once
  the advisory's publisher says the fork merges only at publication.
- **Does an Igor's host have Python and this skill for the Igor's own
  process?** (task 0.29) If not, the Igor's `branch-search` call for its
  worker fails, and the worker's search names the questions branches as not
  searched.
- **Can an Igor worker pass the question to `igor lore-search` on standard
  input?** (task 0.40) If not, the worker's inquisitor script passes it the
  way igor PR #216 gives, and the spec scenario *The question reaches
  igor's command on standard input* is rewritten to that way before it is built. Either way,
  a failed call leaves filter 1, the search for an answer already
  recorded, searching no lore in an Igor's run and saying so.

### Facts the answer service relies on

- **Can the answer service work on Linear, and on Discord?** (tasks 0.16,
  0.17) If any part of a surface's task fails, that surface stays off and
  the README says so. Task 0.16 also measures whether the person's key can
  read when a Linear issue was assigned. If it can, that time dates the
  assignment; if not, the time a poll first finds it does.
- **Can the Linear relay comment in a private team it can see?** (task
  0.44) If not, setup's posting check passes for that team, but each relay
  post there is refused. Once task 0.25 shows how Linear reports a lack of
  permission, such a refusal turns the team off until the person next
  launches the answer service. Before then, the service cannot tell a
  permission refusal from one of the post's content, so it counts it as
  refused for its text: the answer stays pending, each post refused, until
  the person edits or drops it.
- **Can the answer mod tell a judging turn, which it starts for the model
  to judge one message, from the person's?** (task 0.45) A verdict must
  come from the judging prompt. So if a prompt the person submits while a judging turn runs can join it, the mod refuses
  every `record_verdict` call made after that prompt until the turn ends,
  and the refused call's message awaits judgement again. If the mod cannot
  tell which turn a call runs in, it assumes every such prompt joins the
  turn.
- **Do the URL `gh pr comment` prints and an Igor's handback URL equal the
  URL the answer service builds?** (task 0.23) If not, the asking agent's
  `asked_in`, the Igor's recorded handback URL and the answer service all
  use one canonical form.
- **How does each surface report a refused post?** (task 0.25) A refusal
  the answer service cannot place counts as refused for its text, so the
  answer waits for the person.
- **Do the person-required and concerns lines come back unchanged from
  Linear and Discord?** (task 0.28) If not, the answer service matches the
  form each surface returns.
- **Can the person's Linear key read Linear's GitHub-integration links?**
  (task 0.35) If not, setup's guess for a Linear team names nothing, and
  setup asks the person.
- **Which GitHub App or Linear app user is an Igor's?** (task 0.38) If
  nothing the person can read tells an Igor's identity from any other App
  or app user, the answer service treats no comment as a handback, and the
  README says so.

### Values an igor change sets

Each rule resting on one of these values states what holds once igor's
change lands, with no fallback before it. The inquisitor decision record's
Constraint on rules that depend on igor says why. Each value's task records
it before its rule is built.

- **What form does igor's handback marker take, and which igor change
  defines it?** (task 0.6) igor issue #211 names the marker, but no igor
  pull request, #216 included, defines it; this repository's owner decides
  which igor change will. The answer service's *A handback is an Igor's
  comment holding igor's marker* is built from that form, and not before.
- **At what path does igor's scribe write its decision records?** (task
  8.0) igor PR #202 will set the path, once merged. Filter 1 searches the scribe's records in the
  question's repository and in the lore repository, so it is built for that
  path, and this change archives only once igor has set it.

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
  question already `ignored` or `passed`?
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
- *A message awaits judgement until its turn ends* has the answer mod
  judge the next message only once each judging prompt it sent has ended
  its turn or never reached the model. Whether the mod can learn that a
  prompt never reached the model is unmeasured (task 0.46). If it cannot,
  it waits for good on a prompt that never reached the model and judges no
  other message: what does
  the mod do then?
