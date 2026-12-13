# enfold: constraints, rejected alternatives and rationale

## Rationale

- **Rationale: enfold works only with those who opted in.**
  An offer of work sent to someone who never asked is unsolicited solicitation, and building it from what GitHub shows about them uses GitHub's information for spam, both of which GitHub's rules forbid.
  Evidence: GitHub's Acceptable Use Policies forbid relaying unsolicited advertising or solicitation, and using information from the service for spamming, including sending unsolicited emails to users, https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies

- **Rationale: A person who asks to be forgotten is forgotten.**
  Replacing a name in an attempt's issue, or emptying a record's issue that enfold could not delete, leaves the old text in GitHub's edit history, which anyone who can read the repository can view. Only the text's author or someone with write access can delete a revision, and the agents of many people write each attempt's issue, so the agent forgetting a person is often neither. So enfold tells the person the old text stays.
  Evidence: anyone with read access to a repository can view a comment's edit history, and only comment authors and anyone with write access can delete sensitive information from it, https://docs.github.com/en/communities/moderating-comments-and-conversations/tracking-changes-in-a-comment
  Evidence: GitHub's GraphQL API gives an issue's body the same edit history as a comment, `userContentEdits`, https://docs.github.com/en/graphql/reference/objects#issue

- **Rationale: Credentials reach the agent only through the platform skill.**
  The existing platform skills never take a secret through the agent: each reads it from a hidden prompt or a file path and keeps it on the machine, so it never lands in a transcript, an issue or a post.
  Evidence: discord-bot's `store-token` prompts for the token without echoing it, and the agent never asks for, reads or types the token, [discord-bot's SKILL.md](../../../.agents/skills/discord-bot/SKILL.md)
  Evidence: github-app's `store-credentials` takes a path to the key file GitHub generated, and the agent never asks the user to paste a key, [github-app's SKILL.md](../../../.agents/skills/github-app/SKILL.md); it keeps its own copy of the key in a mode 600 file, [github-app's README.md](../../../.agents/skills/github-app/README.md)
