# prose: leave carried text out of the cold read

## Why

prose signs a commit or a post only once its author has answered each finding of a cold read, a fresh reader's list of the places that stopped it. A commit or a post often repeats text it did not write and must not change, such as the unchanged sentences of a modified requirement. A finding there has no good answer.

prose's posting hook also blocks `gh api` calls that post nothing: writes to GitHub's git data endpoints, and reads in a shell line that the hook cannot split into commands.

## What Changes

- prose's cold read judges only the text a commit or a post wrote, and its posting hook lets those `gh api` calls through.
