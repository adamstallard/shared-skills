"""`cite`: push a citation file to the questions branch of the lore
repository holding a cited entry (inquisitor spec: *A lore entry that stops
a question gets a citation file*; *A citation file has one format*).

Its callers decide whether a citation is owed: never for a question with a
category (`vulnerability`, `secret` or `personal`), which the spec records
by hash only, nor for an entry out of scope or not `active`. This command does
not check those, nor any visibility, since a citation names only the entry
and the day.

Owned by build part P5 of the implementation plan (task 2.4b). Standard library only.
"""

import re
from dataclasses import dataclass

from common import Refused, print_json
from formats import CitationFile
import log_command
from log_command import check_repository, push
from lore import ID_PATTERN


@dataclass(frozen=True)
class CiteArgs:
    """lore: the lore repository as owner/repo; entry: the cited entry's
    id; service: the answer service's option, which keeps nothing
    pending."""

    lore: str
    entry: str
    service: bool = False


def run(args: CiteArgs) -> int:
    """Push a new citation file for the lore entry."""
    lore = check_repository(args.lore, "--lore")
    if re.fullmatch(ID_PATTERN, args.entry) is None:
        raise Refused(f"--entry {args.entry!r} is no lore entry id")
    date = log_command.today()
    citation = CitationFile(name=f"{date}-{log_command.random_hex()}", entry=args.entry, date=date)
    path = f"citations/{citation.name}"
    result = push(lore, path, citation, True, args.service)
    print_json(result)
    return 0
