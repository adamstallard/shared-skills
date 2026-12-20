# spec-check: split a long requirement, never compress it

## Why

A requirement near OpenSpec's 500-character limit has no room for the next clarifying fix, so each fix cuts words elsewhere, and the next review finds what the cuts left unclear.

## What Changes

- spec-check reports a requirement past 400 characters and a new title past 60, and its guidance says to split, never compress.
