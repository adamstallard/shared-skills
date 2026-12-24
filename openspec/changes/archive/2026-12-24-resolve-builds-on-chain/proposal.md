# spec-check: follow Builds on lines instead of having each proposal copy them

## Why

A proposal must list every change under each change it builds on, in the order they apply, and also each change it only cites. Such a list goes stale whenever a change in it gains or drops a `Builds on:` line of its own.

## What Changes

- A change needs a `Builds on:` line only when it modifies, removes or renames a requirement that another open change adds, renames or rewrites. The line names that other change, and spec-check finds the rest by following those changes' own lines.
