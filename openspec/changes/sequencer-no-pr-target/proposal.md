# Sequencer without pull_request_target

Builds on: sequencer (adamstallard/shared-skills#64)

## Why

GitHub blocks the `pull_request_target` trigger in public repositories by
default, so every run of the sequencer's workflow that a
`pull_request_target` event starts fails before it begins.

## What Changes

- The workflow triggers on no pull request event but a review, so neither
  on `pull_request_target` nor on `pull_request`, and an agent runs
  `publish` after opening or changing a pull request.
