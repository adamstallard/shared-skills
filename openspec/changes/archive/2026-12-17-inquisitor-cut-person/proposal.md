# Cut the inquisitor's --person

## Why

With `inquisitor.py tag --person`, a skill that requires a person to
decide a question can choose whom that question tags: the people its tag
lines mention, whose answer services then show it. Its only user was the
approval question of the reach skill (#136), which asks a person to
approve a new kind of outreach. reach's approval now tags and mentions
no one, so nothing uses `--person`.

## What Changes

- Remove `--person` and the requirements that exist only for it.
