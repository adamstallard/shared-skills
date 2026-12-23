# spec-check: record a mechanism a person kept

## Why

A consistency read reports a mechanism: a group of requirements that serve one purpose and keep drawing findings. When a person decides to leave one as it is, without evidence, nothing in the repository records that. So each read reports the mechanism again, and commit trailers keep counting it as open.

## What Changes

- A mechanism that a person kept without evidence is recorded in `.spec-check-kept`, so reads list it as kept and trailers stop counting it as open.
