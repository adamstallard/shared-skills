# Types for gh_shell.py, which is untyped, so that code under the strict
# check of .agents/pyrightconfig.json can import it. Declare a name here when
# such code imports it.

import re

Word = tuple[str, str]
SimpleCommand = tuple[list[Word], bool]

RESERVED: set[str]
CLOSERS: set[str]
APP_SCRIPT: str
PYTHONS: set[str]
VARIABLE: re.Pattern[str]

def _word(command: str, i: int) -> tuple[str, int, str] | None: ...
def _commands(command: str) -> tuple[list[SimpleCommand], bool] | None: ...
def app_assignments(words: list[Word], scripts: set[str]) -> bool: ...
def app_command(words: list[Word], scripts: set[str]) -> list[Word] | None: ...
