# Sequencer

Builds on: inquisitor (adamstallard/shared-skills#25)
Builds on: github-app-relay-token (adamstallard/shared-skills#122)

## Why

Each session, agents decide again, with no tool, which of a repository's
open items comes next: which issue to specify or build, and which pull
request to review or merge. Nothing keeps that order current as the work
changes.

## What Changes

- A new skill, `sequencer`, that computes the order of a repository's
  open work and writes it into one pinned issue and into the body of
  every open issue and pull request. Each block it writes opens with a
  heading, because the inquisitor (#25) reads an issue's text before its
  first heading as a decision. Its workflow counts nothing posted by the
  App of a github-app relay identity (#122) as a writer's, because that
  App posts other people's text unvetted.
