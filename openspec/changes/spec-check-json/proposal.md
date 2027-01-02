# spec-check: answer programs in JSON

## Why

A program that runs `sign` or `records` has to read the answer out of text written for people, and its guesses go wrong. Igor, the program in adamstallard/igor that runs coding agents, is one.

## What Changes

- `sign --json` and `records --json` print their result as one JSON object, and `--json-version` says which version of that JSON the script prints.
