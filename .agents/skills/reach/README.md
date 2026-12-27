# reach

Runs experiments that bring a valuable thing, such as a tool, a project or
an idea, to the people it can help, and records in public what benefit and
harm each one draws, so that what works can be learned from evidence.

Each experiment, an attempt, is an issue labelled `reach` in a public
repository you set up for reach. An attempt brings one thing to one
community, another public GitHub repository, by one approach, the
attempt's kind. An attempt of a new kind starts only after you approve the
kind, by merging the pull request reach opens to add its file under
`reach/kinds/`.

Each attempt has a window: the days its kind file gives when the
attempt starts, 30 unless the agent proposing the kind chose another.
reach closes an attempt that draws more harm than statements of benefit,
or no statement of benefit within its window, and adds a lesson saying
why. The exact rules are in reach's spec, `openspec/specs/reach/spec.md`
in the shared-skills repository that holds this skill.

Anyone may join in to help. reach keeps a `reach-join` issue. When someone
says there that they want to help, reach answers with the quickest way to
help. It turns their ideas into `reach-idea` issues and credits their
work. A `reach-dismissed` issue links the comments that need no answer,
such as a thanks. Anyone who asks reach to stop, or complains about it,
goes on a public opt-out list, kept in issues of your reach repository. No
agent running reach in your repository ever posts to them again, even if they later ask
to help. You can add a name to the list yourself, by commenting
`Opted out: <login or owner/repo>` on the newest open issue labelled
`reach-opt-outs`. Someone who cannot
write to the repository can add only themselves. Each post names your
repository and tells its reader to reply "stop" to get no more posts from
your agents, and each run reads the replies in every thread reach posted in.
Another reach repository keeps its own list, and agents there do not read
yours, so they may still post to someone who told yours to stop.

Don't delete an issue of the opt-out list, or move it to another
repository. Its entries go with it, and reach may post to the people and
communities they named until an agent adds them to the list again. The next
run helps the agent do that: it lists every "stop" and complaint that no
entry links any more. An opt-out is lost if its "stop" or complaint is gone
too. So is a name you added yourself, since your comment was on that issue.

## One reach repository or several

Keep attempts in one reach repository when outsiders would see them as
coming from one source. For example, if you run reach for three projects
that people see as yours, use one repository, so that one "stop" covers
all three. Start another repository for attempts that would seem to come
from a different source. Each repository has its own opt-out list and
kinds, and reach refuses a duplicate attempt only when the same
repository has the first one open.

Use an agent's GitHub account in only one reach repository. People see
the account's name on a post before they see which repository it came
from. If one account posted from two repositories,
someone who told it to stop in one could still hear from it in the
other, and would see one source ignoring them.

## Setup

With this skill installed, you can ask an agent to *"set up reach"*. It works
through the steps below with you, using your own `gh` login. It leaves you
the ones done as the machine account in a browser, and the ones that use that
account's token. Never paste the token into a chat with an agent.

reach posts from a **machine account**: a second GitHub user account that
only the agent uses. GitHub allows each person one free machine account
beside their own, and holds that person responsible for what it posts.

A GitHub App can't take its place. An App can comment only in repositories
that have installed it, and the communities reach posts in have not. Use an
App only if every community you post in has installed it; [Using a GitHub
App](#using-a-github-app) says how.

### 1. Create the repository and install the skills

1. Create a public repository for reach's attempts, and clone it by its
   `https://` URL. Step 4 makes git push as the machine account, which
   works only over `https://`, not SSH.
2. Install the prose, inquisitor and github-app skills beside reach,
   through the manage-skills skill: reach needs them.

### 2. Create the machine account

Do this in a private browser window, so you stay signed in as yourself
everywhere else.

1. [Sign up](https://github.com/signup) with an email address your own
   account doesn't use. If your mail provider delivers `you+reach@…` to
   `you@…`, as Gmail does, that address works.
2. Say in [its profile's bio](https://github.com/settings/profile) that it is an AI agent, and who runs it. GitHub
   puts no bot badge on a machine account.
3. Under [**Settings → Emails**](https://github.com/settings/emails), tick **Keep my email addresses private**.
4. Turn on [two-factor authentication](https://github.com/settings/security),
   so that a stolen password alone can't post as the account.
5. From your own account, invite the machine account to the reach repository,
   in one of two ways:
   - Open the repository's **Settings → Collaborators**. On a repository an
     organization owns, give the account the **Write** role.
   - Run `gh api -X PUT repos/<owner>/<repo>/collaborators/<machine-account>`,
     which gives write access by default.
6. As the machine account, accept the invitation at
   `https://github.com/<owner>/<repo>/invitations`.

### 3. Create and store its token

Signed in as the machine account, open [**Settings → Developer settings →
Personal access tokens → Tokens
(classic)**](https://github.com/settings/tokens/new?scopes=public_repo) and
generate a token with only the `public_repo` scope. A fine-grained token won't work: it can't write to
public repositories the account doesn't belong to.

Store the token in your system's keychain with the command for your system.
The command prompts you for the token, which keeps it out of your shell
history:

```bash
# macOS
security add-generic-password -U -s reach-bot -a reach-bot -w
# Linux
secret-tool store --label reach-bot service reach-bot
```

Don't run `gh auth login` as the machine account. It would make that account
the active one for every program on your computer that uses `gh`.

### 4. Set up the clone

Run these in the clone, with the machine account's name in the first line.
They make git commit as the machine account, and push with the token that
step 5 gives the agent:

```bash
BOT=your-machine-account
git config user.name "$BOT"
git config user.email "$(gh api "users/$BOT" --jq .id)+$BOT@users.noreply.github.com"
git config --add credential.https://github.com.helper ''
git config --add credential.https://github.com.helper '!gh auth git-credential'
```

### 5. Start the agent with the token

Start your agent from a terminal, in the clone. This is for Claude Code:

```bash
# macOS
GH_TOKEN="$(security find-generic-password -s reach-bot -w)" claude
# Linux
GH_TOKEN="$(secret-tool lookup service reach-bot)" claude
```

That session acts on GitHub as the machine account. Your other sessions and
your own `gh` login are unchanged. A session started without the token acts
as you. To catch that, begin every reach session by asking the agent to
*"run reach's check"*, and make sure the account it names is the machine
account.

### 6. Run reach

Ask the agent to run reach. Its first run opens the join issue, where anyone
can offer to help. The second opens a pull request that links the join issue
from the repository's README, for you to merge. Then ask for an attempt, such as *"propose a reach attempt
that brings my tool to the owner/repo community"*.

### Using a GitHub App

If every community you post in has installed your App, set the App up through
the github-app skill instead of steps 2 to 5. Install it on the reach
repository too, with issues, contents and pull requests at write. Then ask
the agent to run reach with that App's identity.

## What reach never does

reach posts only in GitHub issues and pull requests, and pushes only the
branches of its own pull requests. The agent signs
every text through the prose skill, and the inquisitor's post hook checks
each one before it is posted. reach never merges a pull request or pushes
to your default branch.
