# github-app bot file

## Why

github-app writes one `<identity>.bot.json` per identity in
`${XDG_STATE_HOME:-$HOME/.local/state}/github-app`, and the sequencer and
the inquisitor read the bot's login from it, but no spec says the file
exists or what it holds.

## What Changes

- A github-app requirement says what the file holds (the App ID, the
  bot's login and its commit email) and which commands write and reuse
  it, as the code does today.
