## Open Questions

- **Should a failing keychain tool fall back to minting a token for each
  command?** When `security` or `secret-tool` is on the host but fails,
  as with no secret service running or a locked keychain, every command
  for a relay identity exits with the tool's error (github-app spec: *A
  failing keychain tool stops a relay identity's command*). Minting per
  command, as a host with no keychain tool does, and warning that the
  tool failed would keep relay posts working on a host whose tool fails; exiting shows the
  person that their keychain is broken.
