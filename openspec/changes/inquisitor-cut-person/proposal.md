# Cut the inquisitor's --person

## Why

`inquisitor.py tag --person` lets a skill that requires a person to
decide a question name whom that question tags. Its only user was the reach skill's approval question, and
reach now approves by a GitHub label and mentions no one, so nothing
uses it.

## What Changes

- Remove `--person` and the requirements that exist only for it.
