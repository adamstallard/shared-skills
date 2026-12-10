"""The credential patterns: a closed list of token shapes (inquisitor spec:
*The credential patterns are a closed list of token shapes*). The script's
`vet` command, the picker hook, the post hook and the log command all scan
with matches_credentials, over raw markdown with link targets included
(*The credential scan reads raw markdown*).

A pattern that starts with a fixed prefix (GitHub, Anthropic, Slack,
Linear) counts only where no letter, digit, `_` or `-` comes before it,
and only with at least one token character after it, so prose naming a
prefix, such as `ghp_` in backticks, is no token; the AWS and private-key
patterns carry bounds of their own. The Discord pattern's part lengths are
the spec's, and the inquisitor's decision record gives their evidence.

Standard library only.
"""

import re

_START = r"(?<![A-Za-z0-9_-])"
_B64 = r"[A-Za-z0-9_-]"
CREDENTIAL_PATTERN = re.compile("|".join([
    # A private key's -----BEGIN line: PEM, OpenSSH, encrypted and PGP keys.
    r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----",
    # GitHub tokens.
    _START + r"(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9]",
    _START + r"github_pat_[A-Za-z0-9_]",
    # Anthropic API keys.
    _START + r"sk-ant-[A-Za-z0-9_-]",
    # AWS access key IDs.
    r"(?<![A-Za-z0-9])AKIA[A-Z0-9]{16}(?![A-Za-z0-9])",
    # Slack tokens: xox, a letter, then -.
    _START + r"xox[A-Za-z]-[A-Za-z0-9-]",
    # Linear API keys.
    _START + r"lin_(?:api|oauth)_[A-Za-z0-9]",
    # Discord bot tokens: three parts of unpadded URL-safe base64 joined by
    # dots, the first of 23 characters or more, the second of exactly 6 and
    # the third of 27 or more.
    _START + _B64 + r"{23,}\." + _B64 + r"{6}\." + _B64 + r"{27,}(?![A-Za-z0-9_-])",
]))


def matches_credentials(text: str) -> bool:
    """Whether text holds any of the credential patterns."""
    return CREDENTIAL_PATTERN.search(text) is not None
