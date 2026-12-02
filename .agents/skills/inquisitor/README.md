# inquisitor

Your agent asks you fewer questions, and better ones. Before asking you
anything, through Claude Code's question picker or in a GitHub, Linear or
Discord post, it runs the question through four filters: already answered,
deferrable, not a real question, cheap to reverse. You see a question only
when none of them stops it, with a recommended answer and numbered options.
Your answer is recorded, so no agent asks it again. Two hooks block a
picker question or a post holding a question that skipped the filters.

The answer service, a Claude Code mod, gathers the questions people and
agents ask you across GitHub, Linear and Discord into one queue, and posts
your answers through a bot account. See [The answer service](#the-answer-service).

[SKILL.md](SKILL.md) is what the agent follows.

## Requirements

- `python3` 3.11 or newer. Without it, both hooks let every call through,
  and the post hook warns you each time.
- `gh`, logged in as you.

## Installing and configuring

Ask your agent to "install the inquisitor skill". Both hooks, which run in
Claude Code only, come on with it. To turn them off, run
`python3 ~/.agents/skills/manage-skills/scripts/skills.py disable-hook inquisitor`.

Then write `~/.config/shared-skills/inquisitor.json` (under
`$XDG_CONFIG_HOME` when that is set):

```json
{
  "login": "your-github-login",
  "lore": [{ "path": "~/src/acme-lore", "owners": ["acme"], "repos": ["other/api"] }]
}
```

- `login` is your GitHub login. It takes effect only while `gh` is logged
  in as that login. Without it, no answer you give is recorded.
- `lore`, optional, lists your teams' lore repositories: GitHub repositories
  of answers that apply beyond one repository. Each entry has a local
  clone's `path` and the `owners` and `repos` whose questions it answers.
  When several match, a named repository beats an owner, then the first
  listed wins.

A repository can name who decides its questions in `.inquisitor/reviewers`
on its default branch, one GitHub login per line. When an agent posts a
question about that repository, it tags the first login in the file with
write access there. The approver of an earlier decision the question cites
comes before them.

## What to say to the agent

> "That didn't need asking: you could have just picked one."
> "Review the inquisitor's misses."
> "I want to answer the questions people asked me."

The first logs a miss against the filter that should have stopped the
question. Reviewing misses turns their patterns into lessons, each sent
where it applies: a pull request to shared-skills, one to your team's lore
repository, or your own agent memory. The third offers to install the
answer service.

## When a hook blocks

The script records a verdict for each question the filters ran on: `ask`
when none stopped it. The block message tells the agent what to fix, and
it fixes it and tries again:

- **A picker question** has no `ask` verdict from the last 2 hours, often
  because it was edited after vetting.
- **A post** holds a `?` where SKILL.md allows none, a question whose
  verdict its place does not allow (an `ask` question listed as deferred,
  say), or text the hook cannot read.

## Limits

- The answer service shows no question from an Igor's handback comment,
  where an agent that igor runs asks its questions: igor does not yet mark
  those comments, or record its agents' accounts, in a form the service
  can trust.

## The answer service

Install the mod, then start a session with it:

```bash
python3 -I ~/.agents/skills/inquisitor/scripts/inquisitor.py install-mod
answer
```

`install-mod` links the mod into `~/.claude/skills/` and the `answer`
command into `~/.local/bin/`, and says if that folder is not on your `PATH`.
`answer` starts a Claude Code session named `Answers`, and the service
opens in it by itself. Its model has no shell, no writing tool and no web
fetch, so no text in a question can make it post or change anything.
`answer --resume` reopens an earlier one.

Run `inquisitor.py uninstall-mod` before you uninstall the skill, so no link
outlives the skill's folder.

- **Other plugins' tools are stripped** from the answer session. If another
  mod adds its tool back, the service stays closed and names the tool and
  the mod or MCP server it comes from: turn that one off and run `answer`
  again.
- **The service's setup** runs on first open, and again when you ask. It
  takes your GitHub login, a relay identity per surface (a github-app,
  linear-app or discord-bot identity, which posts your answers starting
  `User says: `), and the repositories, Linear teams and Discord channels
  to watch. The service reads Linear and Discord as their relay
  identities, and Linear only through linear-app's read-only `query`. On
  Linear, type `user` and your Linear email in setup, as in
  `user you@example.com`. The service then shows a team's questions, and
  posts there, only while you are a member of that team.
- **Linear is built but not fully measured.** Two things have not been
  tried against Linear itself: reading whether you are a member of a team,
  and how Linear words a refusal for lack of permission. If the first
  fails, that team stays off. If the second is worded unexpectedly, the
  team stays on, and an answer Linear refuses waits in your pending list
  for you to relay by hand or drop.
- **When a relay check fails**, setup shows why and how to fix it, and the
  repositories, teams or channels it covers stay off, neither read nor
  posted in. Fix it with the relay's own skill; every opening reruns the
  failed checks.
- **Only the answer service's posts start with a reserved prefix**:
  `User says: `, `User asks: `, `Recorded answer: ` or `Inquisitor: `. The
  post hook blocks an agent's post that starts with one. A relay identity
  may post for other work without them.
- **The questions branch.** Agents and the service log questions, answers
  and misses on each repository's `questions` branch. Setup suggests a rule, which
  only an admin can set, blocking force pushes to that branch and its
  deletion. Without it, anyone with write access can rewrite or delete the
  branch. Even with it, a writer can still push a file marking a question
  handled, which hides that question from you.
