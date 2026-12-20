---
name: github-app
description: >-
  Let an agent act on GitHub as its own GitHub App, so its commits, branches,
  pull requests and comments show as a bot, never as its human, with tokens
  minted on demand. Use when the user asks to set up, check, wire or switch an
  agent's GitHub identity, when an agent's pushes or pull requests show up
  under a person's name, when git push or gh fails with an authentication
  error while acting as an App, or before an agent opens a pull
  request in such a repository.
---

# GitHub as an App

An agent with its own GitHub identity acts as a **GitHub App**: its work shows
as `<app-slug>[bot]` with a bot badge. `scripts/github_app.py` holds each
identity's App ID and private key and mints installation tokens from them,
which last an hour, whenever one is needed. Nobody renews anything.

Each shell command below sets `G` to the script's path before using it,
as in `G="<base directory>/scripts/github_app.py"; python3 "$G" check`. A
variable set in an earlier tool call is gone. And the hooks that check a
pull request, issue or comment before it is posted read the script's path
from the command's own text: a post through a `$G` the command did not
set is blocked, since the hooks cannot tell which script runs.

`<base directory>` is this skill's base directory: the directory that holds
this SKILL.md, which Claude Code names on the "Base directory for this skill:"
line above it. Write the path out in full; a home-directory install path may be
missing or hold a different copy.

## Which identity

`--identity <name>`, else `$GITHUB_APP_ACT_AS`, else `$GITHUB_APP_IDENTITY`,
else `default`. Use the
identity you are given; never switch to another to get around a refusal.

## Acting as the App

The App's identity lives only in the environment of the processes that act as
it: `GIT_AUTHOR_*` and `GIT_COMMITTER_*` name the bot, and `GIT_CONFIG_*` adds
a credential helper that mints tokens and turns signing off. Nothing is
written to any git config file. Check before you commit or push:

```bash
echo "$GIT_AUTHOR_NAME"     # <app-slug>[bot] when this process acts as the App
```

**In a Claude Code project wired with `wire --project`**, every command you run
already has that environment, so use plain `git`. Run every `gh` command
through the script, as in these two examples, because `gh` needs a token and a
token lasts only an hour:

```bash
G="<base directory>/scripts/github_app.py"; python3 "$G" gh pr create --draft --title "..." --body-file body.md
G="<base directory>/scripts/github_app.py"; python3 "$G" gh pr view 12 --json title,body,comments
```

**Anywhere else**, run each command through `run`, which sets the environment
and `GH_TOKEN` for that one process:

```bash
G="<base directory>/scripts/github_app.py"; python3 "$G" run -- git commit -m "..."
G="<base directory>/scripts/github_app.py"; python3 "$G" run -- git push -u origin my-branch
```

Never export `GH_TOKEN` yourself, and never run plain `gh`: it acts as the
person who logged it in.

## Relay identities and `api`

The inquisitor is a sibling skill that vets the questions agents ask a
person. Its answer service posts the person's answers to GitHub as the
service's relay identity. `answer_service.github.relay` names that identity
in `shared-skills/inquisitor.json`, under `${XDG_CONFIG_HOME:-$HOME/.config}`
beside github-app's own config folder. Every identity holding the relay's
App ID is a relay identity too, since it posts as the relay's bot. For a relay
identity, `token`, `gh`, `run`, `wire`, `env` and git's credential helper
refuse: each would hand its token to a program that can print it. It acts
only through `api`; `check`, `unwire`, `store-credentials` and `forget` keep
working. `check`'s `relay` field says whether an identity is one, and why.

`api` makes one request to `https://api.github.com` with the identity's
installation token, in the script's own process, and prints the response
body:

```bash
G="<base directory>/scripts/github_app.py"; python3 "$G" --identity <name> api <endpoint> -X <method> --input <file.json>
```

It takes only `gh api`'s method, field and input options, in gh's forms:
`-X`/`--method`, `-f`/`--raw-field`, `-F`/`--field` (with `@<file>`, or
`@-` for standard input) and `--input <file>` (or `-`). It refuses any
other option, an endpoint naming a host, and gh's placeholders such as
`{owner}`, which it does not fill. It follows no redirect. Write every
option whole: `--inp` for `--input` is refused.

The inquisitor's post hooks vet every agent's posts, whatever the
identity, and judge an `api` call by their rules for `gh api`, which read
a post's text only from an `--input` file. So they let a write through
only in the form of the `api` example above: the endpoint, `-X` with the
method, `--input` naming a JSON file, and nothing else. They block any
other write, one sending `-f` or `-F` fields included. A read passes with
no method or with `-X GET`, and with no field option but `-f`.

## When something fails

Run `G="<base directory>/scripts/github_app.py"; python3 "$G" check`.

- **`ok: true`**: the App works. `commitsAs` is who commits will show as, and
  `canPushAndOpenPullRequests` must be `true`. `canClaimIssues` must be
  `true` before you claim or comment on an issue. Warnings name any missing
  permission or unreachable repository; tell the user, who changes the App's
  settings or installation in a browser.
- **"no App credentials"**: this identity isn't set up on this machine. Ask
  the user for the App ID and the path to its `.pem` file, and store it (see
  *Doing it for the user*). If the App doesn't exist yet, point them at the
  README's setup, steps 1 and 2.
- **"is not installed on"** or **"several accounts"**: the App isn't
  installed where the config says, or the config needs an `owner`.
- **git push asks for a password**, or commits or pushes as the person: the
  command ran without the App's environment (`$GIT_AUTHOR_NAME` isn't the
  bot), or `origin` uses SSH, which pushes with the person's SSH key. Use
  `run --` and an `https://` remote.

## Doing it for the user

Only a person can do these, on GitHub in a browser: create the App, generate
its private key, install it on an account, set it to install on any account
(GitHub's **Make public**), and accept new
permissions on an installation. When one of them is what's missing, say
exactly which, and point at that step in the README.

Everything else you can run when the user asks. Run `check` after each change
to an identity, and report what it shows.

| The user asks | You run |
| --- | --- |
| Store an identity from a key | `G="<base directory>/scripts/github_app.py"; python3 "$G" --identity <name> store-credentials --app-id <ID> --key-file <path>`, then tell them to delete the downloaded `.pem` |
| Add the App for another account | the same, under a new `--identity`, with `--owner <account>`. The App must be installable on any account, and installed on that one |
| Check an identity | `G="<base directory>/scripts/github_app.py"; python3 "$G" --identity <name> check` |
| Make a project act as the App | `G="<base directory>/scripts/github_app.py"; python3 "$G" --identity <name> wire --project <folder>`. Only the folder they named |
| Stop a project acting as the App | `G="<base directory>/scripts/github_app.py"; python3 "$G" unwire --project <folder>` |
| Set up a server role | `G="<base directory>/scripts/github_app.py"; python3 "$G" --identity <name> env >> <env file>`, with `--offset N` if that file already sets `GIT_CONFIG_COUNT=N` |
| Remove an identity | `G="<base directory>/scripts/github_app.py"; python3 "$G" --identity <name> forget`, then `unwire` each project still wired to it, found with `grep -l GITHUB_APP_WIRED <folders>/.claude/settings.local.json` |

If `wire` refuses because the project's settings already set a key, tell the
user which keys and let them decide; never remove their keys yourself.

## What an App can't do

An App **can't be an issue's assignee** or a **requested reviewer**. Never
try to assign yourself. To claim a GitHub issue, add the label that names you
and comment; the assignee is a person's. Claim only on the tracker the team
uses for claims. A person reviews and merges every pull request an App opens;
never merge your own.

## Rules

- Never wire a project the user didn't ask for, and never write the App's
  identity into git config, local or `--global`: config outlives the process
  and reaches the person's own commits and pushes.
- Never print, copy or commit the private key or a token. `token` prints a raw
  token for programs; don't run it to look at one.
- Never ask the user to paste a key to you. `store-credentials` takes a path to
  the file GitHub generated.
