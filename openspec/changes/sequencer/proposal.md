# Sequencer

Builds on: inquisitor (adamstallard/shared-skills#25)

## Why

Each session, agents decide again, with no tool, which of a repository's
open items comes next: which issue to specify or build, and which pull
request to review or merge. Nothing keeps that order current as the work
changes.

## What Changes

- A new skill, `sequencer`, that computes the order of a repository's
  open work and writes it into one pinned issue and into the body of
  every open issue and pull request. Each block it writes opens with a
  heading, so the inquisitor (#25) never reads it as an issue's decision.
