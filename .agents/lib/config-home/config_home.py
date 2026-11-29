"""The base folder for configuration files, `${XDG_CONFIG_HOME:-$HOME/.config}`.

linear-app, github-app and discord-bot keep their configs under it, and the
inquisitor keeps `shared-skills/inquisitor.json` there. linear-app learns
which identity is the Linear relay from inquisitor.json, and keeps each
identity's `<identity>.json` in its `linear-app/` folder. Found under
another base, inquisitor.json could be hidden while the relay's config stayed
in reach, and linear-app's `token` would print the relay's token.

Standard library only.
"""

import os
from collections.abc import Mapping
from pathlib import Path


def config_home(env: Mapping[str, str] | None = None) -> Path:
    """`${XDG_CONFIG_HOME:-$HOME/.config}`; an empty XDG_CONFIG_HOME counts as unset."""
    env = os.environ if env is None else env
    value = env.get("XDG_CONFIG_HOME")
    return Path(value) if value else Path(os.path.expanduser("~")) / ".config"


def inquisitor_config_path(env: Mapping[str, str] | None = None) -> Path:
    """The inquisitor's configuration (inquisitor spec: *The inquisitor's
    configuration is found under the XDG config home*)."""
    return config_home(env) / "shared-skills" / "inquisitor.json"
