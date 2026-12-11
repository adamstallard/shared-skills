# spec-check stores

## Why

A store is a standalone OpenSpec root, usually another repository, that a
repository lists under `references:` in `openspec/config.yaml`. spec-check
reads only the repository's own `openspec/`, so nothing catches a change
that contradicts a store's spec or decision record (shared-skills issue
#71).

## What Changes

- spec-check reads each referenced store and checks changes against it.
