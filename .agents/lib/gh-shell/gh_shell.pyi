# Types for gh_shell.py, which is untyped, so that code under the strict
# check of .agents/pyrightconfig.json can import it. Declare a name here when
# such code imports it.

import re

Word = tuple[str, str]
SimpleCommand = tuple[list[Word], bool]

GITHUB_MCP: re.Pattern[str]
RESERVED: set[str]
SHORT_VALUES: dict[str, dict[str, str]]
LONG_FLAGS: dict[str, dict[str, tuple[set[str], set[str]]]]
COMMON_LONG: tuple[set[str], set[str]]
CLOSERS: set[str]
APP_SCRIPT: str
PYTHONS: set[str]
VARIABLE: re.Pattern[str]

def _word(command: str, i: int) -> tuple[str, int, str] | None: ...
def _words(command: str) -> list[tuple[str, bool]] | None: ...
def _commands(command: str, redirects: list[tuple[str, str, str]] | None = None
              ) -> tuple[list[SimpleCommand], bool] | None: ...
def _gh_args(words: list[tuple[str, bool]]) -> list[tuple[str, bool]]: ...
def app_assignments(words: list[Word], scripts: set[str]) -> bool: ...
def app_command(words: list[Word], scripts: set[str]) -> list[Word] | None: ...
