"""What counts as handing a pull request back for review, read from a hook's
tool call.

A command holding a hand-back is judged when a hook can tell, from the
command's output, which pull request it handed back; handbacks_in_command
says which commands are.

Two skills' hooks import it from this directory of the shared-skills clone:

- spec-check's hand-back hook (.agents/skills/spec-check/scripts/
  handback.py). Before the call, it blocks a hand-back in a command that is
  not judged, and one whose pull request has an OpenSpec change with no
  consistency read since its last edit. After a judged call that went
  through, if such a change is unread, it takes the hand-back back: a pull
  request the call created or made ready is made a draft again, and the
  reviewers the call requested are removed.
- prose's hooks (.agents/skills/prose/scripts/prose.py). Its posting hook
  cold-reads a pull request body only at a hand-back. After one, its
  hand-back hook tells the agent to rewrite any doc the pull request
  changes, or its title, that still describes work as unfinished or to
  come. That note also says whether a new body must be written for a new
  reader: it must when the call requests a review from someone other than
  the pull request's author.

The functions here take the gh_shell module, beside this file, as their
`reader` argument, to split shell commands. Passed None, as a hook does
when gh_shell is missing, they find no hand-back in any shell command;
GitHub MCP calls are still read.

A hand-back is:

- `gh pr create` or `gh pr new`, unless it is a dry run, or a draft that
  requests no reviewer;
- `gh pr ready`, unless it is `--undo`;
- `gh pr edit --add-reviewer`;
- the GitHub MCP server's `create_pull_request`, unless it is a draft that
  requests no reviewer, and its
  `update_pull_request` with `draft: false` or with reviewers.

gh-shell's spec (openspec/specs/gh-shell/spec.md) has the rules: where a
hand-back is found, and when a command holding one is judged.

Standard library only.
"""

import itertools
import json
import os
import re
from dataclasses import dataclass, field
from typing import Any, NamedTuple, Protocol, cast

# A shell word as gh_shell gives it: (text after quote removal, the word as
# written).
Word = tuple[str, str]

# A word that is not literal (by the gh-post spec's *A literal word is one
# the shell does not expand*, openspec/specs/gh-post/spec.md) is read as
# this text, which no shell word can hold. It names no pull request,
# repository or reviewer. As a verb, or as a word after the verb that no
# flag takes as its value, the word the shell gives may be a hand-back's
# verb or flag, so classify counts the call as a hand-back. As a flag's
# value it counts as given, and turns no switch on.
UNKNOWN = "\x00"
# Follows UNKNOWN in a word written with a `$`, backtick or glob character
# outside quotes, which the shell may turn into no word or several. When a
# flag takes such a word as its value and the word vanishes, the flag takes
# the next word instead, so that word is not the flag it looks like; classify
# then counts the call as a hand-back.
SPLITS = "\x01"
# A cheap first test, on the command with its quotes and backslashes taken
# out: only a command this matches is split and read for a hand-back. It
# needs gh, then pr, then anywhere later a hand-back's verb, or a character
# that can make a word not literal, since that word may be the verb.
HANDBACK_WORDS = re.compile(
    r"\bgh\b[\s\S]*\bpr\b[\s\S]*(?:\b(?:create|new|ready|edit)\b|[$`*?\[{~])")
# A shell variable assignment before a command, such as GH_REPO=o/r.
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
# A pull request's URL: the repository's URL, then /pull/<number>, and any
# page of it (/files).
PR_URL = re.compile(r"^(?P<repo>.+?)/pull/(?P<number>\d+)(?:/\S*)?$")
GITHUB_MCP = re.compile(r"^mcp__(?:(?!__).)*github(?:(?!__).)*__", re.I)
# The programs, with any words, that may stand beside a hand-back in a
# judged command; git push, add and commit may too, with the options in
# GIT_OPTIONS. gh may print nothing, as when it fails, and then a pull
# request another command printed would be taken for the one handed back,
# so only commands that never print one may stand there.
BESIDE = {"cd", "true", "sleep"}
# The options those git commands may take there, as a tuple of four:
# switches; options that take the next word as their value; the letters a
# cluster of short switches such as -aq may hold; and the letters that may end
# such a cluster and take a value, as -am does. Nothing after `--` is
# checked. Any other option may print a diff (`add -p`, `commit -v`,
# `--dry-run`) or run a command (`push --exec`), so a git command using
# one may not stand there.
GIT_OPTIONS: dict[str, tuple[set[str], set[str], str, str]] = {
    "add": ({"-A", "--all", "-u", "--update"}, set(), "Au", ""),
    "commit": ({"-a", "--all", "-q", "--quiet", "-s", "--signoff", "--amend",
                "--no-edit", "--allow-empty", "-n", "--no-verify"},
               {"-m", "--message", "-F", "--file"}, "aqsn", "mF"),
    "push": ({"-u", "--set-upstream", "-q", "--quiet", "-f", "--force",
              "--force-with-lease", "--tags", "--follow-tags", "--no-verify"},
             set(), "uqf", ""),
}
# Shells whose -c word is a command line, read for hand-backs; a -c word
# inside a -c word is read too, but no deeper.
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
C_DEPTH = 2
# A shell's option that makes its next word a command line: -c, alone or in
# a cluster such as -lc. One `--` may stand between it and that word.
C_OPTION = re.compile(r"-[A-Za-z]*c[A-Za-z]*")


class Reader(Protocol):
    """What this module uses of gh_shell, the shared command reader."""

    RESERVED: set[str]
    CLOSERS: set[str]
    APP_SCRIPT: str
    SHORT_VALUES: dict[str, dict[str, str]]
    LONG_FLAGS: dict[str, dict[str, tuple[set[str], set[str]]]]
    COMMON_LONG: tuple[set[str], set[str]]

    def _commands(self, command: str, redirects: list[tuple[str, str, str]] | None = None
                  ) -> tuple[list[tuple[list[Word], bool]], bool] | None: ...

    def _words(self, command: str) -> list[tuple[str, bool]] | None: ...

    def app_assignments(self, words: list[Word], scripts: set[str]) -> bool: ...

    def app_command(self, words: list[Word], scripts: set[str]) -> list[Word] | None: ...


@dataclass(eq=False)
class Handback:
    """One hand-back a tool call makes.

    what: how it is named in messages. kind: create (gh pr create or new),
    ready (gh pr ready), review (gh pr edit --add-reviewer), or unknown for
    an unknown verb.
    selector: the pull request named (number, URL or branch), or None. repo:
    `-R` or GH_REPO's owner/repo. reviewers: the reviewers it requests."""

    what: str
    kind: str
    selector: str | None = None
    repo: str | None = None
    reviewers: list[str] = field(default_factory=list[str])

    def named(self) -> bool:
        """Whether the pull request can be found before the call, without
        knowing which directory gh runs in."""
        return self.selector is not None and (
            bool(PR_URL.match(self.selector)) or bool(self.repo))


def literal(source: str) -> bool:
    """gh-post's literal word, from post_reader. The import is inside this
    function because post_reader imports this module."""
    from post_reader import literal as post_literal
    return post_literal(source)


def known(text: str | None) -> str | None:
    """text, or None when it is UNKNOWN."""
    return None if text is not None and UNKNOWN in text else text


# -- reading gh's flags ----------------------------------------------------

def gh_flags(reader: Reader, verb: str, args: list[str]) -> tuple[dict[str, list[str]], list[str]]:
    """({flag: [values]}, [positional]) for `gh pr <verb>` args after the verb.

    Long flags are keyed `--name` and short ones `-x`. Which flags take a value
    comes from the shared tables of gh's help (SHORT_VALUES, LONG_FLAGS and the
    body flags, plus COMMON_LONG), so the two hooks read gh's flags alike. A
    flag none of these lists as taking a value is read as a switch. Unlike
    prose's posting hook, this function does not refuse an unknown long
    flag. pflag's forms are read: `--name value`, `--name=value`, `-x value`, `-xvalue` and a group such as `-dr x`, where
    the first letter that takes a value swallows the rest of the group. An
    UNKNOWN word is positional, unless a flag takes it as its value."""
    long_values = reader.LONG_FLAGS["pr"].get(verb, (set[str](), set[str]()))[0] \
        | reader.COMMON_LONG[0] | {"body", "body-file"}
    short_values = reader.SHORT_VALUES["pr"].get(verb, "R") + "bF"
    flags: dict[str, list[str]] = {}
    positional: list[str] = []
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--":
            positional += args[i + 1:]
            break
        if arg.startswith("--"):
            name, eq, value = arg[2:].partition("=")
            if eq:
                flags.setdefault("--" + name, []).append(value)
            elif name in long_values:
                flags.setdefault("--" + name, []).append(args[i + 1] if i + 1 < len(args) else "")
                i += 1
            else:
                flags.setdefault("--" + name, []).append("true")
        elif arg.startswith("-") and len(arg) > 1:
            for position in range(1, len(arg)):
                letter, rest = arg[position], arg[position + 1:]
                if letter == "=":
                    break
                if letter in short_values:
                    if rest:
                        value = rest[1:] if rest.startswith("=") else rest
                    else:
                        value = args[i + 1] if i + 1 < len(args) else ""
                        i += 1
                    # -R and --repo are one flag to gh: the last one written counts.
                    flags.setdefault("--repo" if letter == "R" else "-" + letter,
                                     []).append(value)
                    break
                flags.setdefault("-" + letter, []).append(
                    rest[1:] if rest.startswith("=") else "true")
                if rest.startswith("="):
                    break
        else:
            positional.append(arg)
        i += 1
    return flags, positional


def switch(flags: dict[str, list[str]], *names: str) -> bool:
    """Whether a boolean flag is on: its last value, under any of its names.
    An UNKNOWN value is off: each switch read here (--dry-run, --draft,
    --undo) stops a call being a hand-back, so off keeps it counted."""
    values = [v for name in names for v in flags.get(name, [])]
    if sum(name in flags for name in names) > 1:
        # Given under two names, as in -d --draft=false: the order they
        # were written in is lost, so the switch may be off.
        return False
    return bool(values) and values[-1].lower() not in ("false", "0", "f") \
        and UNKNOWN not in values[-1]


def value(flags: dict[str, list[str]], *names: str) -> str | None:
    """A flag's last value under any of its names, or None."""
    values = [v for name in names for v in flags.get(name, [])]
    return values[-1] if values else None


def classify(reader: Reader, words: list[str]) -> Handback | None:
    """The Handback a gh call makes, or None. words are the gh word and the
    words after it, each UNKNOWN when not literal. Its selector and repo
    may be UNKNOWN; the caller makes them None."""
    repo, args = strip_repo(words[1:], None)
    if not args or args[0] != "pr":
        return None
    repo, rest = strip_repo(args[1:], repo)
    if rest and UNKNOWN in rest[0]:
        return Handback("gh pr with an unknown verb", "unknown", None, repo)
    if not rest or rest[0] not in ("create", "new", "ready", "edit"):
        return None
    verb = rest[0]
    flags, positional = gh_flags(reader, verb, rest[1:])
    repo = value(flags, "--repo", "-R") or repo
    selector = positional[0] if positional else None
    # An unknown word no flag takes as its value may itself be a flag, such
    # as --reviewer=x or --undo=false. A flag's value the shell may drop, as
    # an empty unquoted $T is dropped, makes the flags after it unsure too:
    # the next word becomes the value.
    maybe_flag = any(UNKNOWN in word for word in [*positional, *flags]) \
        or any(SPLITS in v for given in flags.values() for v in given)
    if verb in ("create", "new"):
        reviewer = any(flags.get("--reviewer", []) + flags.get("-r", []))
        if not maybe_flag and (switch(flags, "--dry-run")
                               or (switch(flags, "--draft", "-d") and not reviewer)):
            return None
        return Handback(f"gh pr {verb}", "create", None, repo,
                        names(flags, "--reviewer", "-r"))
    if verb == "ready":
        return None if switch(flags, "--undo") and not maybe_flag \
            else Handback("gh pr ready", "ready", selector, repo)
    # gh adds each value of a reviewer flag to its list, so a later empty
    # value, as in --add-reviewer a --add-reviewer "", leaves a requested.
    if verb == "edit" and (any(flags.get("--add-reviewer", [])) or maybe_flag):
        return Handback("gh pr edit --add-reviewer", "review", selector, repo,
                        names(flags, "--add-reviewer"))
    return None


def names(flags: dict[str, list[str]], *keys: str) -> list[str]:
    """Every comma-separated value a repeatable flag was given, but no
    UNKNOWN one."""
    return [n.strip() for key in keys for v in flags.get(key, []) for n in v.split(",")
            if n.strip() and UNKNOWN not in n]


def strip_repo(args: list[str], repo: str | None) -> tuple[str | None, list[str]]:
    """(repo, args) with any -R/--repo flags at the front of args taken off:
    gh reads them before `pr` and between `pr` and its verb."""
    while args and (args[0] in ("-R", "--repo") or args[0].startswith(("--repo=", "-R"))):
        if args[0] in ("-R", "--repo"):
            repo, args = (args[1] if len(args) > 1 else repo), args[2:]
        else:
            repo, args = args[0].split("=", 1)[1] if "=" in args[0] else args[0][2:], args[1:]
    return repo, args


# -- finding gh calls ----------------------------------------------------------

class GhCall(NamedTuple):
    """One gh call: its hand-back or None, and whether it is the program of
    a simple command of the line the hook read, not one inside a shell's
    -c word."""
    handback: Handback | None
    program: bool


class Simple(NamedTuple):
    """One simple command, past its leading keywords.

    lead: its leading assignments. body: its program and the words after it,
    or for github-app's script the command the script runs. app: whether
    the script runs it. calls: the gh calls in it, including those in a
    shell's -c word."""
    lead: list[Word]
    body: list[Word]
    app: bool
    calls: list[GhCall]


# An option's name at the start of a word, as in `--add-reviewer=` or `-r`:
# when the rest of the word is not literal, the option is still given.
OPTION_START = re.compile(r"--[A-Za-z][A-Za-z0-9-]*=|-[A-Za-z]+")


def word_value(word: Word) -> str:
    """A word's text, or UNKNOWN when it is not literal, followed by SPLITS
    when the shell may split it. A word that starts with an option's name
    and whose rest is not literal, as in `--add-reviewer="$WHO"`, is that
    name followed by UNKNOWN."""
    if literal(word[1]):
        return word[0]
    start = OPTION_START.match(word[1])
    rest = word[1][start.end():] if start else word[1]
    return (start.group() if start else "") + UNKNOWN + (SPLITS if may_split(rest) else "")


def may_split(source: str) -> bool:
    """Whether a word as written holds a `$`, backtick or glob character
    outside quotes, so the shell may turn it into no word or several. A
    quoted "$@" or "${a[@]}" may also be no word, but this returns False
    for it, since no agent writes either as a flag's value."""
    quote: str | None = None
    i = 0
    while i < len(source):
        char = source[i]
        if char == "\\" and quote != "'":
            i += 2
            continue
        if quote == "'":
            quote = None if char == "'" else quote
        elif quote == '"':
            quote = None if char == '"' else quote
        elif char in "'\"":
            quote = char
        elif char in "$`*?[{":
            return True
        i += 1
    return False


def shell_text(source: str) -> str:
    """A -c word as the shell it is given to reads it: the word with its
    quotes removed. A `$` or backtick is kept, so that a word holding one is
    not literal on the inner line either."""
    out: list[str] = []
    quote: str | None = None
    i = 0
    while i < len(source):
        char = source[i]
        if quote == "'":
            if char == "'":
                quote = None
            else:
                out.append(char)
        elif char == "\\" and i + 1 < len(source) \
                and (quote is None or source[i + 1] in '$`"\\'):
            out.append(source[i + 1])
            i += 1
        elif quote == '"':
            if char == '"':
                quote = None
            else:
                out.append(char)
        elif char in "'\"":
            quote = char
        else:
            out.append(char)
        i += 1
    return "".join(out)


def plain_split(command: str) -> tuple[list[list[Word]], bool]:
    """(simple commands, closed) for a line gh_shell's reader cannot split.

    It splits into words at blanks, removing quotes, and into simple
    commands at `;`, `&`, `|`, `(`, `)` and line breaks outside quotes,
    dropping comments. closed is False when a quote does not close: the
    whole line is then one simple command, its words split at blanks and
    line breaks."""
    commands: list[list[Word]] = [[]]
    text: list[str] = []
    source: list[str] = []
    started = False
    quote: str | None = None
    i, n = 0, len(command)

    def end_word() -> None:
        nonlocal started
        if started:
            commands[-1].append(("".join(text), "".join(source)))
        text.clear()
        source.clear()
        started = False

    while i < n:
        char = command[i]
        if quote == "'":
            source.append(char)
            if char == "'":
                quote = None
            else:
                text.append(char)
        elif char == "\\" and i + 1 < n:
            if command[i + 1] == "\n":
                i += 2
                continue
            source.append(command[i:i + 2])
            if quote == '"' and command[i + 1] not in '$`"\\':
                text.append("\\")
            text.append(command[i + 1])
            started = True
            i += 1
        elif quote == '"':
            source.append(char)
            if char == '"':
                quote = None
            else:
                text.append(char)
        elif char in "'\"":
            quote, started = char, True
            source.append(char)
        elif char in " \t":
            end_word()
        elif char in "\n;&|()":
            end_word()
            commands.append([])
        elif char == "#" and not started:
            end = command.find("\n", i)
            i = n if end == -1 else end
            continue
        else:
            text.append(char)
            source.append(char)
            started = True
        i += 1
    if quote is not None:
        return [[(word.replace("'", "").replace('"', ""), word) for word in command.split()]], False
    end_word()
    return [words for words in commands if words], True


def read_line(reader: Reader, command: str, depth: int,
              redirects: list[tuple[str, str, str]] | None = None) -> tuple[list[Simple], bool]:
    """(simple commands, whole) for a command line: whole is True when
    gh_shell's reader split it, and False when it was split plainly. Given a
    list as redirects, the reader appends the line's redirections to it;
    only when whole is True does the list hold all of them."""
    read = reader._commands(command, redirects)  # pyright: ignore[reportPrivateUsage]
    if read is not None:
        return read_simple(reader, [words for words, _ in read[0]], depth, True), True
    spans = substitutions(reader, command)
    commands, closed = plain_split(masked(command, spans))
    simple = read_simple(reader, commands, depth, closed)
    for start, end in spans:
        inner = read_line(reader, command[start:end], depth)[0]
        for handback in (c.handback for s in inner for c in s.calls if not closed):
            if handback:
                handback.selector = handback.repo = None
        simple += inner
    return simple, False


def substitutions(reader: Reader, command: str) -> list[tuple[int, int]]:
    """Where each command line a plain split leaves inside a word starts and
    ends: each backtick substitution, and each `$(…)` inside double quotes,
    as in `url="$(gh pr create -t x)"`."""
    found: list[tuple[int, int]] = []
    quote: str | None = None
    i, n = 0, len(command)
    while i < n:
        char = command[i]
        if quote == "'":
            quote = None if char == "'" else quote
        elif char == "\\":
            i += 1
        elif char == "`":
            end = command.find("`", i + 1)
            if end == -1:
                break
            found.append((i + 1, end))
            i = end
        elif quote == '"' and command.startswith("$(", i):
            end = substitution_end(reader, command, i + 2)
            found.append((i + 2, end))
            i = end
        elif char == '"':
            quote = None if quote == '"' else '"'
        elif char == "'" and quote is None:
            quote = "'"
        i += 1
    return found


def substitution_end(reader: Reader, command: str, start: int) -> int:
    """Where the `$(…)` whose body starts at command[start] ends: at the
    first `)` at which the reader splits the body whole.

    The `)` that balances the `(` ends it unless the body up to there opens
    a heredoc the reader cannot split. A `)` in a heredoc's text, as in a
    commit message, can unbalance the count, so next come up to 200 `)` that
    start a line, as the one after a heredoc does, then the first 200 `)`.
    With none, the balancing `)` ends it. The bounds keep a huge command from
    being split over and over."""
    balanced = balancing_paren(command, start)
    if balanced is None:
        # A quote never closes, as when a heredoc's text holds an
        # apostrophe: count every parenthesis.
        depth, balanced = 1, start
        while balanced < len(command):
            depth += {"(": 1, ")": -1}.get(command[balanced], 0)
            if depth == 0:
                break
            balanced += 1
    if "<<" not in command[start:balanced] \
            or reader._commands(command[start:balanced]) is not None:  # pyright: ignore[reportPrivateUsage]
        return balanced
    closers = [k for k in range(start, len(command)) if command[k] == ")"]
    line_starts = [k for k in closers if not command[command.rfind("\n", 0, k) + 1:k].strip()]
    return next((k for k in itertools.chain(line_starts[:200], closers[:200])
                 if reader._commands(command[start:k]) is not None),  # pyright: ignore[reportPrivateUsage]
                balanced)


def balancing_paren(command: str, start: int) -> int | None:
    """The index of the `)` that closes a `$(` whose body starts at
    command[start], or None when a quote or parenthesis never closes.
    Parentheses inside quotes or comments are not counted, except those of
    a `$(…)` inside double quotes."""
    closes = [")"]
    i = start
    while i < len(command):
        char = command[i]
        if char == "\\":
            i += 2
            continue
        if closes[-1] == '"':
            if char == '"':
                closes.pop()
            elif command.startswith("$(", i):
                closes.append(")")
                i += 1
        elif char == "#" and (i == start or command[i - 1] in " \t\n;&|("):
            end = command.find("\n", i)
            if end == -1:
                return None
            i = end
        elif char == "'":
            end = command.find("'", i + 1)
            if end == -1:
                return None
            i = end
        elif char == '"':
            closes.append('"')
        elif char == "(":
            closes.append(")")
        elif char == ")":
            closes.pop()
            if not closes:
                return i
        i += 1
    return None


def masked(command: str, spans: list[tuple[int, int]]) -> str:
    """command with each substitution's body taken out, so that a quote or
    a gh in a heredoc's text there is not read by the plain split."""
    for start, end in reversed(spans):
        command = command[:start] + command[end:]
    return command


def read_simple(reader: Reader, commands: list[list[Word]], depth: int,
                closed: bool) -> list[Simple]:
    """Each simple command, with the gh calls in it. A hand-back found where
    a quote does not close (closed False) names no pull request or
    repository."""
    read: list[Simple] = []
    scripts: set[str] = set()
    for words in commands:
        while words and words[0][1] in reader.RESERVED:
            words = words[1:]
        if not words or (len(words) == 1 and words[0][1] in reader.CLOSERS):
            continue
        if reader.app_assignments(words, scripts):
            continue
        lead = next((k for k, (_, src) in enumerate(words) if not ASSIGNMENT.match(src)),
                    len(words))
        app = reader.app_command(words[lead:], scripts)
        if not app:
            forget_scripts([text for text, _ in words], scripts)
        body = app or words[lead:]
        values = [word_value(w) for w in body]
        gh_repo = next((known(word_value(w).partition("=")[2]) or None
                        for w in reversed(words[:lead]) if w[0].startswith("GH_REPO=")), None)
        calls: list[GhCall] = []
        for i, text in enumerate(values):
            if text == "gh" or text.endswith("/gh"):
                handback = classify(reader, values[i:])
                if handback:
                    handback.selector = known(handback.selector) if closed else None
                    handback.repo = known(handback.repo if handback.repo is not None
                                          else gh_repo if i == 0 else None) if closed else None
                    if app:
                        handback.what = f"{reader.APP_SCRIPT} {handback.what}"
                calls.append(GhCall(handback, i == 0))
            option = i - 1 - (i > 1 and values[i - 1] == "--")
            if depth and option > 0 and C_OPTION.fullmatch(values[option]) \
                    and any(t.rsplit("/", 1)[-1] in SHELLS for t in values[:option]):
                inner, _ = read_line(reader, shell_text(body[i][1]), depth - 1)
                calls += [GhCall(call.handback, False) for s in inner for call in s.calls]
        read.append(Simple(words[:lead], body, bool(app), calls))
    return read


# -- judging a command -------------------------------------------------------

def handbacks_in_command(reader: Reader | None,
                         command: str) -> tuple[list[Handback], Handback | None, str | None]:
    """([Handback], sole, reason) for a shell command.

    - [Handback]: each hand-back in it, in every gh call (gh-shell's *gh-shell
      looks for a hand-back in every gh call*).
    - sole: the command's one hand-back, when the command is judged
      (gh-shell's *A judged command holds one gh call, which is a
      hand-back*): a hook may then take the one pull request the command
      printed as the pull request that hand-back went to.
    - reason: why a command holding a hand-back is not judged, naming the
      word or simple command that breaks the first condition broken; None
      when it is judged or holds no hand-back.

    With reader None, nothing is found and no reason is given."""
    stripped = re.sub(r"\\\n|['\"\\]", "", command)
    if reader is None or not HANDBACK_WORDS.search(stripped):
        return [], None, None
    redirects: list[tuple[str, str, str]] = []
    simple, whole = read_line(reader, command, C_DEPTH, redirects)
    calls = [call for s in simple for call in s.calls]
    found = [call.handback for call in calls if call.handback]
    if not found:
        return [], None, None
    reason = judge(simple, whole, calls, redirects)
    return found, (found[0] if reason is None else None), reason


def judge(simple: list[Simple], whole: bool, calls: list[GhCall],
          redirects: list[tuple[str, str, str]]) -> str | None:
    """None when a command holding a hand-back is judged, else the reason:
    the first condition broken, in the order of gh-shell's *A judged command
    holds one gh call, which is a hand-back*."""
    if not whole:
        return "the shell reader cannot read the command whole"
    for s in simple:
        word = next((src for _, src in s.lead + s.body if not literal(src)), None)
        if word is not None:
            return f"the word `{word}` is not literal"
    if len(calls) > 1:
        return f"the command runs {len(calls)} gh calls"
    own = next(s for s in simple if s.calls)
    if not calls[0].program:
        return f"`{own.body[0][1]}` stands before the gh call"
    for s in simple:
        for text, src in s.lead:
            if not s.body:
                return f"`{src}` assigns a variable with no command after it"
            if s is own and text.startswith("GH_REPO=") and text != "GH_REPO=":
                continue
            if text.startswith("GH_REPO="):
                return f"`{src}` comes before `{s.body[0][1]}`, not gh"
            return f"`{src}` assigns a variable"
    hidden = next((r for r in redirects if hides_output(*r)), None)
    if hidden is not None:
        return f"`{''.join(hidden)}` sends output where the hook cannot read it"
    for s in simple:
        if s is not own and not on_list_beside([text for text, _ in s.body]):
            return f"`{' '.join(src for _, src in s.body)}` may not stand beside a hand-back"
    return None


def hides_output(descriptor: str, op: str, target: str) -> bool:
    """Whether a redirection sends output anywhere but standard output or
    standard error (gh-shell's *A judged command hides no output*). Only
    reading standard input, and joining the two outputs (2>&1, >&2), do
    not."""
    if op in ("<", "<<", "<<-", "<<<", "<&", "<>"):
        return descriptor not in ("", "0")
    return not (op == ">&" and target in ("1", "2"))


# Commands that may set any variable without gh_shell seeing which.
SETS_ANY = {"source", ".", "eval"}


def forget_scripts(texts: list[str], scripts: set[str]) -> None:
    """Take out of scripts, the names of variables holding github-app's
    script's path, each name a command may change other than by a
    plain assignment (`unset G`, `export G=x`, `G+=x`, `G[0]=x`, `read G`,
    `for G in`), and empty scripts when the command is source, `.` or eval.

    It may drop a name the command leaves alone, as in `echo G`. A later
    `python3 $G gh …` is then not read as the script's gh call, but its gh
    word is still found."""
    if texts and texts[0] in SETS_ANY:
        scripts.clear()
    for name in list(scripts):
        if any(t == name or t.startswith((name + "=", name + "+=", name + "["))
               for t in texts):
            scripts.discard(name)


def gh_alone(reader: Reader | None, command: object) -> bool:
    """Whether a shell command runs one gh call and nothing else, so no other
    command, such as a cd, can move gh out of the directory in the hook's
    payload (see where). The gh call may be plain words with gh first, or
    that gh call through github-app's script, named by its path or by a
    variable the command assigned it first (`G=<path>; python3 $G gh …`)."""
    if reader is None or not isinstance(command, str):
        return False
    words = reader._words(command.strip())  # pyright: ignore[reportPrivateUsage]
    if words:
        if words[0] == ("gh", False):
            return True
        app = reader.app_command([(text, text) for text, _ in words], set())
        return bool(app) and app[0][0] == "gh"
    read = reader._commands(command)  # pyright: ignore[reportPrivateUsage]
    if read is None:
        return False
    scripts: set[str] = set()
    rest = [words for words, _ in read[0] if not reader.app_assignments(words, scripts)]
    app = reader.app_command(rest[0], scripts) if len(rest) == 1 else None
    return bool(app) and app[0][0] == "gh" and all(literal(src) for _, src in app)


def on_list_beside(texts: list[str]) -> bool:
    """Whether a simple command may stand beside a hand-back in a judged
    command: one of BESIDE, or git push, add or commit with only
    GIT_OPTIONS."""
    if texts[0] in BESIDE:
        return True
    if texts[0] != "git" or len(texts) < 2 or texts[1] not in GIT_OPTIONS:
        return False
    switches, valued, letters, ending = GIT_OPTIONS[texts[1]]
    args, i = texts[2:], 0
    while i < len(args):
        arg = args[i]
        if arg == "--":
            return True
        if arg in valued:
            i += 2
            continue
        if any(arg.startswith(v + "=") for v in valued if v.startswith("--")):
            pass
        elif arg.startswith("--force-with-lease=") and "--force-with-lease" in switches:
            pass
        elif arg.startswith("--"):
            if arg not in switches:
                return False
        elif arg.startswith("-") and len(arg) > 1:
            body = arg[1:]
            cut = next((k for k, c in enumerate(body) if c in ending), None)
            if any(c not in letters for c in body[:cut]):
                return False
            if cut is not None and cut == len(body) - 1:
                i += 1  # the value is the next word
        i += 1
    return True


def names_its_pr(handback: Handback) -> bool:
    """Whether a hand-back names its pull request by number (`7` or `#7`)
    or URL."""
    selector = handback.selector or ""
    return bool(re.fullmatch(r"#?[0-9]+", selector) or PR_URL.match(selector))


def number_of(selector: str) -> str:
    """A pull request's number, as gh reads it, from a number (007 is 7,
    and so is #7) or a URL; any other selector as given."""
    m = PR_URL.match(selector)
    number = m.group("number") if m else selector
    if re.fullmatch(r"#[0-9]+", number):
        number = number[1:]
    return str(int(number)) if re.fullmatch(r"[0-9]+", number) else number


def handbacks_in_mcp(tool: str, tool_input: dict[str, Any]) -> list[Handback]:
    """[Handback] for a GitHub MCP tool call."""
    repo = None
    owner, name = tool_input.get("owner"), tool_input.get("repo")
    if isinstance(owner, str) and isinstance(name, str):
        repo = f"{owner}/{name}"
    listed: object = tool_input.get("reviewers")
    reviewers = [r for r in cast(list[object], listed) if isinstance(r, str)] \
        if isinstance(listed, list) else []
    if tool == "create_pull_request":
        if tool_input.get("draft") is True and not reviewers:
            return []
        return [Handback(f"MCP {tool}", "create", None, repo, reviewers)]
    if tool == "update_pull_request":
        number = tool_input.get("pullNumber", tool_input.get("pull_number"))
        if tool_input.get("draft") is False or reviewers:
            return [Handback(f"MCP {tool}", "ready" if tool_input.get("draft") is False
                             else "review", str(number) if number is not None else None,
                             repo, reviewers)]
    return []


def call_of(payload: dict[str, Any],
            host: str) -> tuple[str | None, str | None, dict[str, Any] | None]:
    """(kind, tool, tool_input) of a hook payload: kind is "shell", "mcp" or
    None."""
    if host == "cursor" and "command" in payload and "tool_name" not in payload:
        return "shell", None, {"command": payload.get("command")}
    tool, tool_input = payload.get("tool_name"), payload.get("tool_input")
    if isinstance(tool_input, str):
        try:
            tool_input = json.loads(tool_input)
        except ValueError:
            tool_input = {}
    if not isinstance(tool, str) or not isinstance(tool_input, dict):
        return None, None, None
    tool_input = dict[str, Any](tool_input)  # pyright: ignore[reportUnknownArgumentType]
    server = payload.get("mcp_server_name")
    if host == "cursor" and isinstance(server, str):
        return ("mcp", tool, tool_input) if "github" in server.lower() \
            else (None, None, None)
    if GITHUB_MCP.match(tool):
        return "mcp", GITHUB_MCP.sub("", tool), tool_input
    if tool in ("Bash", "Shell"):
        return "shell", None, tool_input
    return None, None, None


def handbacks_in(reader: Reader | None, payload: dict[str, Any],
                 host: str) -> tuple[list[Handback], Handback | None, str | None]:
    """([Handback], sole, reason) for one hook payload, as
    handbacks_in_command gives them; for an MCP call, its one hand-back."""
    kind, tool, tool_input = call_of(payload, host)
    if kind == "mcp" and tool is not None and tool_input is not None:
        found = handbacks_in_mcp(tool, tool_input)
        return found, (found[0] if len(found) == 1 else None), None
    command = tool_input.get("command") if kind == "shell" and tool_input is not None else None
    if isinstance(command, str):
        return handbacks_in_command(reader, command)
    return [], None, None


def where(payload: dict[str, Any]) -> str:
    """The directory the hook was called in. A hook that looks up a pull
    request runs `gh pr view` there."""
    cwd = payload.get("cwd")
    if not isinstance(cwd, str) or not cwd:
        roots = payload.get("workspace_roots")
        first = roots[0] if isinstance(roots, list) and roots else None  # pyright: ignore[reportUnknownVariableType]
        cwd = first if isinstance(first, str) else os.getcwd()
    return cwd if os.path.isdir(cwd) else os.path.expanduser("~")
