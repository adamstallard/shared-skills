## ADDED Requirements

### Requirement: github-app records each identity's bot in its state folder

github-app SHALL keep `<identity>.bot.json` in its state folder,
`${XDG_STATE_HOME:-$HOME/.local/state}/github-app`, holding the
identity's App ID as `appId`, its bot's login `<slug>[bot]` as `name`,
and the bot's commit email as `email`, because other skills read the
bot's login there. `check` SHALL write the file on each run. `run`,
`env` and `wire` SHALL take the bot's name and email from it while its
`appId` is the identity's App ID; otherwise they SHALL ask GitHub and
write it.

#### Scenario: check records the identity's bot

- **WHEN** `check` runs for `default`, whose App ID is `123` and whose
  App's slug is `acme-agent`, while `default.bot.json` already holds App
  ID `123` with the name `old[bot]`
- **THEN** `check` replaces the file, although its App ID matched, with
  `appId` `123`, `name` `acme-agent[bot]` and `email`
  `41+acme-agent[bot]@users.noreply.github.com`, where `41` is the bot
  user's ID

#### Scenario: The bot file is reused only for the same App

- **WHEN** `default.bot.json` holds `default`'s App ID, and `env` runs
  for `default`
- **THEN** `env` takes the bot's name and email from the file, asking
  GitHub nothing
- **AND** once `default`'s configuration names another App ID, `env`
  asks GitHub and rewrites the file with that App ID
