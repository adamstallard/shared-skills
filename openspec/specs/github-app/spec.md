# github-app Specification

## Purpose
The github-app skill lets an agent act on GitHub as its own GitHub App,
minting installation tokens on demand, and keeps a relay identity's token
away from every program that could print it.

## Requirements

### Requirement: Every identity of the answer service's GitHub relay App is a relay identity

github-app SHALL treat as a relay identity the identity that
`answer_service.github.relay` names in `inquisitor.json`, and every
other identity with the same App ID, since each posts as the relay's bot
(answer-service spec: *The person runs the service, and a relay identity
posts for them*). The requirements below say which other
identities are relay identities.

#### Scenario: The identity the configuration names is a relay identity

- **WHEN** `inquisitor.json` holds `"answer_service": {"github": {"relay":
  "maya-relay"}}`
- **THEN** github-app treats `maya-relay` as a relay identity

#### Scenario: The same App stored for another account is a relay identity too

- **WHEN** `inquisitor.json` names `maya-relay` as the GitHub relay, and
  the identity `maya-relay-acme` holds the same App ID with another
  `owner`
- **THEN** github-app treats `maya-relay-acme` as a relay identity as well
- **AND** github-app also treats as a relay identity an identity whose credentials
  come from the environment, with the relay's App ID in `GITHUB_APP_ID`

#### Scenario: Without a GitHub relay no identity is one

- **WHEN** `inquisitor.json` is missing, or holds no
  `answer_service.github.relay`
- **THEN** github-app treats no identity as a relay identity

### Requirement: Identity names match ignoring case

When github-app decides which identity is the GitHub relay, which are
sharers (*A sharer is an identity that uses the relay's App ID*), and which
identity `GITHUB_APP_IDENTITY` gives the environment's credentials to, it
SHALL match identity names ignoring case, as a case-insensitive file system
does, so the answers are the same on any file system.

#### Scenario: A relay named in another letter case is the relay

- **WHEN** `inquisitor.json` names `Maya-Relay` as the GitHub relay, whose
  credentials are stored as `Maya-Relay`, and `maya-relay-acme` holds the
  relay's App ID
- **THEN** github-app treats the stored `Maya-Relay`, asked for as
  `maya-relay`, as the relay that
  `inquisitor.json` names
- **AND** `check`, run for `maya-relay` or for `MAYA-RELAY-ACME`, warns
  that `maya-relay-acme` shares the relay's App, and warns of no other
  identity
- **AND** when `worker` stores an App other than the relay's, but
  `GITHUB_APP_IDENTITY=WORKER` gives it the environment's credentials,
  which hold the relay's App ID, `token` refuses to run for `worker`,
  judging it a relay identity

### Requirement: github-app finds inquisitor.json by the rule that finds its own config

github-app SHALL read `inquisitor.json` where the inquisitor spec's *The
inquisitor's configuration is found under the XDG config home* puts it,
by the same rule that finds its own config folder under
`${XDG_CONFIG_HOME:-$HOME/.config}`. A changed `HOME` then moves both
files together, so it cannot hide the relay setting while the relay's
credentials stay readable, a state that would let github-app hand out
the relay's token.

#### Scenario: A changed HOME does not hide the relay setting

- **WHEN** an agent runs `token` as `maya-relay` with `HOME` set to an
  empty folder, and `XDG_CONFIG_HOME` set to a folder holding
  `github-app/maya-relay.json` and a `shared-skills/inquisitor.json` that
  names `maya-relay` as the GitHub relay
- **THEN** github-app treats `maya-relay` as a relay identity, and `token`
  refuses, printing no token

### Requirement: The relay's App ID comes only from its stored credentials

github-app SHALL read the GitHub relay's own App ID only from the
`appId` that `store-credentials` stored for it, never from
`GITHUB_APP_ID`, which any agent's environment can set, though another
identity's App ID may come from there. When github-app cannot read that
`appId`, it SHALL treat every identity as a relay identity, saying why in
each refusal and in `check`'s warnings.

#### Scenario: A relay whose App ID cannot be read makes every identity a relay identity

- **WHEN** `inquisitor.json` names `maya-relay` as the GitHub relay,
  `store-credentials` has stored no `appId` for `maya-relay`, and `token`
  runs for `worker`
- **THEN** it refuses, saying it cannot read `maya-relay`'s App ID and
  to run `store-credentials` for `maya-relay`, and prints no token
- **AND** `check`'s warnings for `worker` say the same
- **AND** `token` for `worker` refuses the same way while the
  environment holds credentials for `maya-relay`: `GITHUB_APP_IDENTITY`
  names `maya-relay`, and `GITHUB_APP_ID` holds the relay App's ID

### Requirement: An identity holding a client ID is a relay identity when its App is the relay's

While a GitHub relay is named, and an identity's App ID is a client ID,
not all digits, github-app SHALL take the numeric App ID behind it from
the result stored for that client ID, or with none stored, from `GET
/app`, called with a JWT the identity signs. It SHALL treat the identity
as a relay identity when that App ID is the relay's, and when that call
fails, saying why in each refusal and in `check`'s warnings.

#### Scenario: A client ID of the relay's App makes the identity a relay identity

- **WHEN** `inquisitor.json` names `maya-relay` as the GitHub relay,
  whose stored App ID is `123`, and `token` runs for `worker`, whose
  credentials come from the environment with `Iv23liAbCdEf`, a client
  ID, in `GITHUB_APP_ID`, and `GET /app` answers with the App ID `123`
- **THEN** `token` refuses, saying `worker` is a relay identity, and
  prints no token

#### Scenario: A client ID of another App leaves the identity alone

- **WHEN** `token` runs for `worker` as above, and `GET /app` answers
  with the App ID `456`
- **THEN** `token` prints `worker`'s token

#### Scenario: A client ID whose App cannot be learned makes the identity a relay identity

- **WHEN** `token` runs for `worker` as above, and `GET /app` fails,
  with no network or with GitHub refusing `worker`'s key
- **THEN** `token` refuses and prints no token, saying it could not
  learn which App `worker`'s client ID belongs to, and why
- **AND** `check`'s warnings for `worker` say the same

### Requirement: A client ID's App ID is stored after its first lookup

After `GET /app` answers for an identity holding a client ID, github-app
SHALL store the App ID it returns, keyed by that client ID, in
`<identity>.json` in github-app's config folder, creating the file if
needed and leaving any `appId` there unchanged, since a client ID's App
never changes. Later commands for that identity SHALL use the stored App
ID, making no request, while the identity holds that client ID. A failed
lookup, or a file that can't be written, SHALL store nothing.

#### Scenario: A later command uses the stored App ID

- **WHEN** `token` runs for `worker`, whose credentials come from the
  environment with the client ID `Iv23liAbCdEf` in `GITHUB_APP_ID`,
  `GET /app` answers with the App ID `456`, and `token` then runs for
  `worker` again
- **THEN** the second run makes no `GET /app` request, and judges
  whether `worker` is a relay identity by the stored `456`
- **AND** any `appId` in `worker.json` is unchanged
- **AND** once `GITHUB_APP_ID` holds another client ID, the next run
  calls `GET /app` again

#### Scenario: A failed lookup stores nothing

- **WHEN** `token` runs for `worker` as above, and `GET /app` fails or
  `worker.json` can't be written, and `token` then runs for `worker`
  again
- **THEN** the second run calls `GET /app` again

### Requirement: A sharer is an identity that uses the relay's App ID

A **sharer** SHALL be an identity, other than the GitHub relay, whose App
ID is the relay's stored `appId`. Its App ID is its stored `appId`, unless the
environment holds credentials and `GITHUB_APP_IDENTITY` (`default` when
unset) names the identity; then it is `GITHUB_APP_ID`. A client ID
counts as the App ID stored for it (*A client ID's App ID is stored after
its first lookup*), and an identity whose client ID has none stored is no
sharer.
A sharer is a relay identity.

#### Scenario: A sharer is judged by the App ID its credentials hold

- **WHEN** `inquisitor.json` names `maya-relay`, whose stored App ID is
  `123`, as the GitHub relay, and `acme` stores `123`, but the
  environment's credentials name `acme` (`GITHUB_APP_IDENTITY=acme`) and
  hold `GITHUB_APP_ID=999`
- **THEN** `check` for `acme` reports it as no relay identity, and
  neither `check` for `acme` nor `check` for `maya-relay` warns that
  `acme` uses the relay's App
- **AND** when the environment's credentials name `envbot` instead,
  which has no stored config, with `GITHUB_APP_ID=123` and a key, `check` for
  `maya-relay` warns that `envbot` uses the relay's App, and that `acme` does too, judged by its stored `123` since the
  environment's credentials are `envbot`'s
- **AND** `worker`, whose credentials come from the environment with a
  client ID in `GITHUB_APP_ID`, is a sharer when `worker.json` stores
  the App ID `123` for that client ID, and no sharer when it stores none

### Requirement: store-credentials and check warn of each sharer

`store-credentials` and `check`, run for the relay or for a sharer
(*A sharer is an identity that uses the relay's App ID*),
SHALL warn in `warnings`, for each sharer, `<identity> uses the relay's
App, so it counts as a relay identity and can't run gh, github-app's run
or git push; use a different App for agent work.`, with the sharer's
name for `<identity>`.

#### Scenario: Storing the relay's App under another identity warns

- **WHEN** `inquisitor.json` names `maya-relay` as the GitHub relay,
  whose stored App ID is `123`, and `store-credentials` stores `123` for
  `maya-relay-acme`
- **THEN** its warnings hold `maya-relay-acme uses the relay's App, so it
  counts as a relay identity and can't run gh, github-app's run or git
  push; use a different App for agent work.`
- **AND** `check`, run for `maya-relay` or for `maya-relay-acme`, warns
  the same, and no warning of either run has `maya-relay` for `<identity>`

#### Scenario: An identity with its own App gets no such warning

- **WHEN** `inquisitor.json` names `maya-relay` as the GitHub relay,
  whose stored App ID is `123`, and no identity but `maya-relay` stores
  `123`, and `store-credentials`, then `check`, runs for `worker`, which
  stores `456`, and `check` runs for `maya-relay`
- **THEN** none of them warns that the relay's App backs another
  identity

### Requirement: A malformed relay setting makes every identity a relay identity

While `inquisitor.json` exists but holds no JSON object,
`answer_service.github.relay` or a key on the way to it has the wrong
type, or that relay is not an identity name, github-app SHALL treat
every identity as a relay identity under every rule of this spec,
because it cannot trust the setting. Its refusals and `check`'s warnings
SHALL say why, and how to fix it.

#### Scenario: An unreadable configuration refuses token commands for every identity

- **WHEN** `inquisitor.json` holds text that is not JSON, and an agent
  runs `github_app.py --identity worker gh pr view 5`
- **THEN** github-app refuses, naming `inquisitor.json`, and runs no gh

#### Scenario: A malformed relay setting is named with its fix

- **WHEN** `inquisitor.json` holds `{"answer_service": 5}`, or
  `{"answer_service": {"github": "x"}}`, and `token`, then `check`, runs
  for `worker`
- **THEN** `token`'s refusal and `check`'s warnings each say that
  `answer_service` must be a JSON object, or for the second file
  `answer_service.github`, and how to fix the file

#### Scenario: A relay named a/b makes every identity a relay identity

- **WHEN** `inquisitor.json` names `a/b` as the GitHub relay, and `token`,
  then `check`, runs for `worker`
- **THEN** `token` refuses and prints no token, saying the relay name
  `a/b` is invalid and that the relay must be an identity name, of
  letters, digits, `_`, `.` and `-` only
- **AND** `check` runs, and its warnings hold the same explanation

### Requirement: check reports whether the identity is a relay identity, and why

`check`'s output SHALL hold `relay`: `{"isRelay": false, "reason":
null}` for an identity that is no relay identity, else `{"isRelay":
true, "reason": <reason>}`. The reason SHALL be the first that applies
of `named`, `untrusted-setting`, `invalid-name`,
`relay-app-id-unreadable`, `same-app-id`, `client-id` and
`lookup-failed`, in that order, each for the case the first scenario
below gives it. `check` SHALL work `relay` out without minting an
installation token.

#### Scenario: check names why an identity is a relay identity

- **WHEN** `check` runs for an identity that is a relay identity
- **THEN** `relay.reason` is:
  - `named` when `inquisitor.json` names the identity as the GitHub
    relay;
  - `untrusted-setting` when `inquisitor.json` holds no JSON object, or
    the relay setting or a key on the way to it has the wrong type;
  - `invalid-name` when the relay setting is not an identity name, such
    as `a/b`;
  - `relay-app-id-unreadable` when the relay's stored `appId` cannot be
    read, which makes every identity a relay identity;
  - `same-app-id` when the identity's own numeric App ID, stored or from
    the environment, is the relay's;
  - `client-id` when the identity's App ID is a client ID whose App ID,
    stored from an earlier lookup or answered by `GET /app`, is the
    relay's;
  - `lookup-failed` when the identity's App ID is a client ID with no
    stored App ID, and the `GET /app` request errors
- **AND** for the named relay whose stored `appId` cannot be read, it
  is `named`, the first that applies

#### Scenario: check reports an identity that is no relay identity

- **WHEN** `inquisitor.json` names `maya-relay` as the GitHub relay,
  and `check` runs for `worker`, which stores its own App's ID
- **THEN** `relay` is `{"isRelay": false, "reason": null}`

#### Scenario: check reports relay without minting a token

- **WHEN** `check` runs for `maya-relay`, the named relay, and GitHub
  refuses to mint an installation token for it
- **THEN** `check`'s output still holds `relay` as `{"isRelay": true,
  "reason": "named"}`

### Requirement: check gives a relay identity no push-permission warning

For an identity that is no relay identity, `check` SHALL warn when the
App's installation lacks `contents: write` or `pull_requests: write`,
naming each one missing. For a relay identity it SHALL give no such
warning, since github-app hands a relay identity's token to no program
that could push. `canPushAndOpenPullRequests` SHALL be `true` only when both are granted, for a relay identity and any other alike.

#### Scenario: A relay identity's check gives no push-permission warning

- **WHEN** `check` runs for `maya-relay`, the named relay, and for
  `worker`, no relay identity, each App's installation granting
  `issues: write` and `pull_requests: write` but not `contents: write`
- **THEN** `maya-relay`'s warnings say nothing of `contents: write`,
  and `worker`'s warn that its installation lacks `contents: write`
- **AND** each reports `canPushAndOpenPullRequests` as `false`

### Requirement: No github-app command hands a relay identity's token to a program

For a relay identity, github-app SHALL refuse `token`, `gh`, `run`,
`wire`, `env` and the credential helper's `get`, saying the identity is a
relay identity that acts only through `api`, and print no token;
`wire` and `env` refuse because they set git up to fetch the token
through that helper. It SHALL hand the token to no program but the
keychain tool that caches it. github-app's other commands, `api`, `check` and `unwire` among them, SHALL keep
working.

#### Scenario: Each token-handing command refuses a relay identity

- **WHEN** an agent runs, for the relay identity `maya-relay`, `token`,
  `gh auth token`, `run -- git push`, `wire --project .`, `env`, or
  `credential get` with `protocol=https` and `host=github.com` on
  standard input
- **THEN** each exits non-zero, saying `maya-relay` is a relay identity
  that acts only through `api`, starts no program, writes no settings,
  and prints no token

#### Scenario: A project wired before its identity became a relay cannot push

- **WHEN** a project was wired to `worker`, and `inquisitor.json` then
  names `worker` as the GitHub relay, and an agent there runs `git push`
- **THEN** git's call to the credential helper gets no token, and the
  helper's message says `worker` is a relay identity
- **AND** `unwire --project` still removes that project's wiring

#### Scenario: A relay identity's check still runs

- **WHEN** the answer service's setup runs `check` for the relay identity `maya-relay`
- **THEN** it reports the App and installation as it does for any
  identity, with no token in its output

### Requirement: A relay identity's token is cached only in the keychain

Wherever github-app caches a relay identity's token, it SHALL cache it in the system keychain, in the entry whose service field is `github-app` and
account field `<identity>:token`, with
`<identity>` in lower case,
reusing the token until it is halfway through its life. It SHALL never
cache that token in github-app's state folder, nor put it in the
arguments of any program it starts. Whenever any command runs for the
identity, github-app SHALL delete any token that folder holds for it.

#### Scenario: A relay identity's token is cached in the keychain

- **WHEN** `api` runs for a relay identity, and then `api` runs again
  before the token is halfway through its life
- **THEN** the keychain holds the token the first command minted, under
  the service `github-app` and the account `<identity>:token`, the second
  command reuses it without minting, and no file in github-app's state
  folder holds it
- **AND** once the token is halfway through its life, `api` mints a new one

#### Scenario: A relay identity's token is on no command line

- **WHEN** github-app caches a relay identity's token in the keychain
- **THEN** no command github-app runs holds the token in its arguments

#### Scenario: A token cached before the identity became a relay identity is deleted

- **WHEN** github-app's state folder holds a cached token for an identity
  that `inquisitor.json` then names as the GitHub relay, and any command
  runs for it
- **THEN** that folder holds no token for the identity

### Requirement: A cached relay token is used only while the identity's credentials are unchanged

github-app SHALL use a relay identity's cached token only while the
identity's App ID, private key, installation ID and owner, each set or unset,
are all as they were when the token was minted. Otherwise it SHALL mint a new
token and cache that instead.

#### Scenario: A token cached before the identity's credentials changed is not used

- **WHEN** the keychain holds a relay identity's token, and the identity's
  App ID, private key, installation ID or owner then changes
- **THEN** the next command that needs a token mints a new one and caches it
  in place of the old one

### Requirement: forget deletes any identity's token from the keychain

github-app's `forget` SHALL delete the token cached in the keychain under
the account `<identity>:token` for any identity, relay identity or not,
whatever the letter case of the name `forget` is given. A token cached while
the identity was a relay identity stays in the keychain after the identity
stops being one, so `forget` covers every identity. When the keychain tool
fails to delete a token the keychain holds, `forget` SHALL warn.

#### Scenario: forget deletes any identity's cached token

- **WHEN** `forget` runs for an identity, relay identity or not, whose
  token the keychain holds
- **THEN** the keychain holds no cached token for it

#### Scenario: forget deletes a token whatever letter case its identity is given in

- **WHEN** `api` caches a token for `Maya-Relay`, and then `forget` runs for
  `maya-relay`, or `api` runs for `maya-relay` and `forget` for `Maya-Relay`
- **THEN** the keychain holds no cached token for that identity

#### Scenario: forget warns when the keychain tool fails to delete the token

- **WHEN** `forget` runs, and the keychain tool fails to delete the token
  it holds for the identity
- **THEN** `forget` still exits 0, and its output warns that the token could
  not be deleted

### Requirement: A host with no keychain tool mints a relay identity's token for each command

On a host with neither macOS `security` nor Linux `secret-tool`,
github-app SHALL cache no token for a relay identity, and mint a fresh
one for each command that needs it, since it can mint whenever it holds
the App's private key, which it reads from a file.

#### Scenario: A host with no keychain tool mints a relay identity's token for each command

- **WHEN** neither `security` nor `secret-tool` is on the host, and `api`
  runs twice for a relay identity
- **THEN** each run mints its own token and succeeds, and no file in
  github-app's state folder holds a token for the identity

### Requirement: A failing keychain tool falls back to minting a relay identity's token for each command

When the keychain tool fails reading a relay identity's token, or
storing one github-app minted, github-app SHALL make the request with the
one token it mints for that command, cache it nowhere, and print on
standard error a warning that the keychain tool failed. Each run of a
keychain tool still going 10 seconds after github-app started it SHALL
count as failing, and github-app SHALL kill it.

#### Scenario: A failing secret-tool falls back to minting a token for each command

- **WHEN** `secret-tool` is on the host but fails, as with no secret
  service running, and `api` runs twice for a relay identity
- **THEN** each run mints its own token, makes its request, and prints
  on standard error a warning that `secret-tool` failed, and no file in
  github-app's state folder holds a token for the identity

#### Scenario: A keychain tool waiting on a locked keychain falls back after 10 seconds

- **WHEN** the keychain is locked, so `security find-generic-password`
  shows macOS's unlock prompt and waits, and `api` runs for a relay
  identity
- **THEN** 10 seconds after starting `security`, github-app kills it,
  makes the request with a token it minted for this command, and prints
  on standard error a warning that `security` failed
- **AND** when instead the lookup finds no token at once, and `security
  add-generic-password`, storing the token github-app minted, waits the
  same way, github-app kills it after 10 seconds, makes the request, and
  warns the same

#### Scenario: A missing cached token is no failure

- **WHEN** `api` runs for a relay identity, and `security
  find-generic-password` exits 44, or `secret-tool lookup` exits 1 with
  nothing on standard error, as each does when the keychain holds no
  token for the identity
- **THEN** `api` mints a token, stores it in the keychain, and makes its
  request
- **AND** any other failing lookup, such as `secret-tool lookup`
  exiting 1 with an error message, is a failure, and `api` falls back
  as the requirement above says

### Requirement: The api command makes a GitHub request with the installation token and prints only the response

`github_app.py api <endpoint>` SHALL make a request to
`https://api.github.com`, for any identity, with the identity's
installation token and never the App's own key, in its own process, handing the token to no
other program. It
SHALL print the response body on success. On an HTTP error it SHALL
print the status and GitHub's `message`; on a redirect, which it SHALL
not follow, the status and that it was a redirect, never the location,
which may hold a token. On either it SHALL exit non-zero.

#### Scenario: A relay posts, edits and deletes a comment through api

- **WHEN** a program runs, as the relay identity `maya-relay`, `api -X
  POST repos/o/r/issues/5/comments -F body=@-` with the post's text on standard
  input, then `api -X PATCH repos/o/r/issues/comments/9 -F body=@-`, then
  `api -X DELETE repos/o/r/issues/comments/9`
- **THEN** the comment is posted, edited and deleted as the App's bot,
  each response body is printed, and github-app gives the token to no program it starts but the
  keychain tool

#### Scenario: api follows no redirect

- **WHEN** an agent runs `api repos/o/r/tarball/main`, and GitHub answers
  302 with a redirect to another host whose location holds `?token=`
- **THEN** `api` exits non-zero, saying GitHub answered 302 with a
  redirect, shows no part of the location, and sends no request there,
  so the token reaches no other host

#### Scenario: api cannot mint a token

- **WHEN** an agent runs, as the relay identity, `api -X POST
  app/installations/7/access_tokens`
- **THEN** the request carries the installation token, GitHub refuses it,
  and `api` prints the HTTP status and GitHub's message and exits
  non-zero

### Requirement: The api command accepts only gh api's method, field and input options

`api` SHALL accept, of `gh api`'s options, only its method, field and
input options, with gh's forms and meanings. It SHALL refuse a call
whose endpoint names a host, or that holds, in the endpoint or in a `-F`
value typed in the command and not read with `@`, a placeholder gh would
fill (`{owner}`, `{repo}`, `{branch}`, `:owner`, `:repo`, `:branch`).
`api` fills no placeholder, so these refusals keep each call meaning what
it means to gh.

#### Scenario: gh api's method, field and input options are accepted

- **WHEN** an agent runs `api` with `-X`/`--method`, `-f`/`--raw-field`,
  `-F`/`--field` or `--input`, in any form gh accepts
- **THEN** `api` sends a request that means what gh api's would, with
  `@-` and `--input -` reading standard input
- **AND** for the raw field `-f body={owner}`, and for `-F body=@c.md` where `c.md`
  holds `{owner}`, it sends `{owner}` unfilled, as gh does

#### Scenario: An option or endpoint api does not accept is refused

- **WHEN** an agent runs `api -H 'Accept: text/plain' repos/o/r/issues/5`,
  `api --paginate repos/o/r/issues`, `api http://localhost:8000/x`, `api
  //evil.example/x`, `api
  repos/{owner}/{repo}/issues/5/comments -f body=x`, `api
  repos/:owner/:repo/issues/5/comments -f body=x`, or `api
  repos/o/r/issues/5/comments -F body={owner}`
- **THEN** each exits non-zero naming what it does not accept, and sends
  no request

### Requirement: github-app refuses an abbreviated option

github-app SHALL read every option, its own and `api`'s, only by its
whole name, refusing a prefix such as `--iden` for `--identity` or
`--inp` for `--input`, since a prefix such as `--iden` between the
script and `api` would hide an `api` post from the post hooks.

#### Scenario: An abbreviated option is refused

- **WHEN** an agent runs `github_app.py --iden=worker token`, where
  `worker` is no relay identity, or `api repos/o/r/issues/5/comments -X
  POST --inp c.json`
- **THEN** each exits non-zero naming the option it does not know, prints
  no token and sends no request

### Requirement: github-app records each identity's bot in its state folder

github-app SHALL keep `<identity>.bot.json` in its state folder,
`${XDG_STATE_HOME:-$HOME/.local/state}/github-app`, holding the
identity's App ID as `appId`, its bot's login `<slug>[bot]` as `name`,
and its commit email as `email`, because other skills read the
login from that file. `check` SHALL write the file on each run.
`run`, `env` and `wire` SHALL take the bot's name and email from the
file while its `appId` is the identity's App ID, and otherwise ask
GitHub for them and write the file.

#### Scenario: check records the identity's bot

- **WHEN** `check` runs for `default`, whose App ID is `123` and whose
  App's slug is `acme-agent`, while `default.bot.json` already holds App
  ID `123` with the name `old[bot]`
- **THEN** `check` replaces the file, although its App ID matched, with
  `appId` `123`, `name` `acme-agent[bot]` and `email`
  `41+acme-agent[bot]@users.noreply.github.com`, the noreply address
  of the bot user, whose GitHub ID is `41`

#### Scenario: The bot file is reused only for the same App

- **WHEN** `default.bot.json` holds `default`'s App ID, and `env` runs
  for `default`
- **THEN** `env` takes the bot's name and email from the file, asking
  GitHub nothing
- **AND** once `default`'s stored credentials hold another App ID, or
  the file is missing, `env` asks GitHub and writes the file with that
  App ID and its bot's name and email
