"""The shared post reader tells a hook what a tool call posts on a GitHub
issue or pull request, in a Discord message, or on Linear. It gives one of
three answers: the posts, no post, or that the call is unreadable. Hooks call
read_posts; the gh-post spec sets the rules.

It reads a body only from the command lines CANONICAL_FORMS lists, and
from a GitHub or Linear MCP tool's text fields. Each such line is a single
simple command whose words are all literal: a gh call, run directly or
through github-app's script, or a call of discord-bot's or linear-app's
script. It guards against an agent's mistakes, not a disguised command: a
line it can split is unreadable only when a command in it clearly posts and
is no such form, and read_command says how it matches a line it cannot
split.

It splits commands with gh_shell.py beside it, and tracks the variables
that name github-app's script with helpers from gh_shell.py and handbacks.py.
It tracks the variables that name discord-bot's and linear-app's scripts
itself. Standard library only.
"""

import json
import os
import pathlib
import re
from dataclasses import dataclass
from typing import Any, Literal, cast

from gh_shell import (
    APP_SCRIPT,
    PYTHONS,
    RESERVED,
    VARIABLE,
    _commands,  # pyright: ignore[reportPrivateUsage]
    _word,  # pyright: ignore[reportPrivateUsage]
    app_assignments,
    app_command,
)
from handbacks import forget_scripts

# A shell word as gh_shell gives it: (text after quote removal, the word as
# written, quotes included).
Word = tuple[str, str]
Surface = Literal["github", "discord", "linear"]


@dataclass(frozen=True)
class Post:
    """One body or title the call sends. The field `where` is its label in
    the block messages of prose's posting hook and the inquisitor's post
    hook, such as `gh pr comment --body-file c.md` or `comments[0].body` of a
    review. The field `surface` names the service it is posted to. The field
    `via_github_app` says whether github-app's script sends it. The field
    `title` marks a title or name the call sets: `body` holds its text, and
    prose's posting hook skips the Post. The field `summary_text` marks a
    Linear write call's summary or description, an issue's included. prose
    reads it as a body. The inquisitor's post hook refuses any question in
    it, and vets one in a Linear comment."""

    where: str
    body: str
    surface: Surface = "github"
    via_github_app: bool = False
    title: bool = False
    summary_text: bool = False


@dataclass(frozen=True)
class NoPost:
    """The call sends no post."""


@dataclass(frozen=True)
class Unreadable:
    """The call may send a post the reader cannot read; why says what stops
    it. The reader builds every one through _blocked, so why ends with
    CANONICAL_FORMS; prose's posting hook and the inquisitor skill's post
    hook print it when they block."""

    why: str


Result = list[Post] | NoPost | Unreadable

CANONICAL_FORMS = """\
The hook reads a post only in one of these forms, as the whole command line, every word \
plain text the shell does not expand (or run through github-app's script, \
`python3 <path>/github_app.py [--identity <name>] gh …`, whose `api` command stands for `gh api`):
  gh pr comment <number> --body-file <file>      (or gh issue comment; or --body '<text>')
  gh pr create --title <title> --body-file <file>   (or gh issue create)
  gh pr edit <number> --body-file <file>          (or gh issue edit; or only --title <title>)
  gh pr review <number> --approve|--request-changes|--comment --body-file <file>
  gh pr close <number> --comment '<text>'         (or reopen; or gh issue close/reopen)
  gh api <endpoint> -X <POST|PATCH> --input <file.json>   (an issue, pull request, comment or \
review endpoint, written repos/<owner>/<repo>/…; the JSON's body, and a review's comments[].body)
  python3 <path>/discord_bot.py [--identity <name>] post|edit … --message-file <file>
  python3 <path>/discord_bot.py [--identity <name>] thread --message-id <id> --name <name>   \
(or --channel <id>)
  python3 <path>/linear_app.py [--identity <name>] post|edit … --body-file <file>
Options beside the body: --title, --repo, --base, --head, --draft, --label, --assignee, \
--reviewer, --milestone, and for edit gh's --add-… and --remove-… options for reviewers, \
labels, assignees and projects and --remove-milestone, each written long with its value as \
the next word (--draft and --remove-milestone take none). A file must exist. Write the text to a file first, then post it with one of these commands on its own."""


def _blocked(why: str) -> Unreadable:
    return Unreadable(f"{why}\n\n{CANONICAL_FORMS}")


def _not_canonical(where: str) -> Unreadable:
    return _blocked(f"{where}: this call may post, and it is not one of the forms the hook "
                    "reads, so what it posts cannot be checked.")


def _fed_blocker(name: str) -> Unreadable:
    return _blocked(
        f"`{name}` posts and reads a pipe or an input redirection (<, <<, <<<), so what it "
        "posts cannot be checked.")


GROUPED = (
    "a pipe or an input redirection feeds a group, loop or subshell holding a command that "
    "posts, so what it posts cannot be checked.")


def _unassigned(name: str) -> Unreadable:
    return _blocked(
        f"`${name}` is not assigned github-app's, discord-bot's or linear-app's script path in "
        "this command, "
        "so the hook cannot tell which script runs. Assign the variable in the same command "
        f"({name}=<path>/github_app.py; python3 \"${name}\" gh …) or write the script's path.")


# -- what a line mentions, before it is split --------------------------------

# A word counts however the shell may join it (gh-post spec: a command's
# words count whether quoted or not): a word pattern lets quotes, `$`,
# backslashes and backslash-newlines sit between its letters, as in g''h,
# co$'m'ment or g\\h. The reader searches the raw line so, instead of
# rewriting it first: a rewrite guesses how quotes pair and where a
# backslash-newline joins, and some mix defeats every guess, such as an
# escaped backslash before a newline beside a real continuation.
SPLIT = r"(?:\\\n|[\\'\"$])*"


def _spelled(word: str) -> str:
    return SPLIT.join(re.escape(char) for char in word)


def _whole(*words: str) -> str:
    """A pattern matching any of words, spelled as _spelled allows, as a
    whole word: no letter, digit or `_` just before it, and none of those or
    `-` just after, so `--comment` matches but `--comments` does not."""
    return rf"(?<!\w)(?:{'|'.join(_spelled(word) for word in words)})(?![\w-])"


PR_VERBS = ("create", "new", "edit", "comment", "review", "revert", "close", "reopen")
ISSUE_VERBS = ("create", "new", "edit", "comment", "close", "reopen")
GH_WORD = re.compile(_whole("gh"))
PR_WORD = re.compile(_whole("pr"))
ISSUE_WORD = re.compile(_whole("issue"))
PR_VERB = re.compile(_whole(*PR_VERBS))
ISSUE_VERB = re.compile(_whole(*ISSUE_VERBS))
# `api` counts with no `/` or `.` beside it, so `gh repo view o/api` holds no
# gh api call.
API_WORD = re.compile(rf"(?<![\w/.]){_spelled('api')}(?![\w/.-])")
# An option with which a gh api call may send text: --input, or a field
# option given a <key>=<value>. The key starts with a letter, digit, `_` or
# variable, so the `=` in `awk -F'='` is no field.
API_TEXT = re.compile(
    r"(?<![\w-])(?:--input(?![\w-])"
    r"|(?:-[fF]|--(?:raw-)?field(?![\w-]))(?:=(?=\S))?[\"']?(?:[ \t]|\\\n)*"
    r"(?:[\\$]*[\"'])?\$?\{?\w[^\s=;&|()<>]*=)")
DISCORD_SCRIPT = "discord_bot.py"
DISCORD_MODULE = "discord_bot"
# A word naming discord-bot's script or module, for the check that lets
# through a line naming neither gh nor discord-bot (gh-post spec: *A simple
# command holding a discord-bot post word counts as naming gh*). The script
# is named by a word ending in discord_bot.py (DISCORD_SCRIPT). The module
# is named by a word that, once any leading -m is dropped, is one of
# discord_bot, discord_bot.__main__, or either after a dotted prefix. A
# word that goes on past those endings, such as `discord_bot:` in a commit
# message, names neither.
DISCORD_WORD = re.compile(
    rf"{_spelled(DISCORD_SCRIPT)}(?![\w-])"
    rf"|(?<![\w/.-])(?:-m)?(?:[\w.-]+\.)?{_spelled(DISCORD_MODULE)}"
    rf"(?:{_spelled('.__main__')})?(?=$|[\s'\";&|()<>`\\])")
DISCORD_POSTS = ("post", "edit", "thread")
POST_OR_EDIT = re.compile(_whole(*DISCORD_POSTS))
APP_MODULE = "github_app"
# APP_WORD names github-app's script or module, as DISCORD_WORD names
# discord-bot's. APP_WORD, PYTHON_WORD, EXPANSION and API_WORD make
# _api_word_text's coarse match of an api word (gh-post spec: *An api word is
# an api after a word that may name github-app*). PYTHON_WORD also finds a
# split command's python program.
APP_WORD = re.compile(
    rf"{_spelled(APP_SCRIPT)}(?![\w-])"
    rf"|(?<![\w/.-])(?:-m)?(?:[\w.-]+\.)?{_spelled(APP_MODULE)}"
    rf"(?:{_spelled('.__main__')})?(?=$|[\s'\";&|()<>`\\])")
PYTHON_WORD = re.compile(r"(?<![\w.-])python(?:3(?:\.[0-9]+)?)?(?![\w.-])")
EXPANSION = re.compile(r"[$`]")
VARIABLE_API = re.compile(r"\$\{?\w+\}?\"?(?:(?:\s|\\\n)+--identity(?:=|(?:\s|\\\n)+)[^\s;&|]+)+(?:\s|\\\n)+[\"']?api(?![\w/.-])")

LINEAR_SCRIPT = "linear_app.py"
LINEAR_MODULE = "linear_app"
# A word naming linear-app's script or module, by DISCORD_WORD's rule with
# linear_app in place of discord_bot. The gh-post spec's list of the word
# sequences that mention a post verb includes this word with post or edit
# anywhere after it (*A command mentions a gh post verb by a skill's
# sequence*).
LINEAR_WORD = re.compile(
    rf"{_spelled(LINEAR_SCRIPT)}(?![\w-])"
    rf"|(?<![\w/.-])(?:-m)?(?:[\w.-]+\.)?{_spelled(LINEAR_MODULE)}"
    rf"(?:{_spelled('.__main__')})?(?=$|[\s'\";&|()<>`\\])")
LINEAR_POSTS = ("post", "edit")
LINEAR_POST = re.compile(_whole(*LINEAR_POSTS))


def _in_order(text: str, *patterns: re.Pattern[str]) -> bool:
    """Whether each pattern matches in text after the one before it. Taking
    the earliest match of each is enough, and keeps the scan linear: a
    single regex with `[\\s\\S]*` between the words backtracks in cubic
    time on a long line of gh and pr words with no verb."""
    at = 0
    for pattern in patterns:
        found = pattern.search(text, at)
        if not found:
            return False
        at = found.end()
    return True


def _post_words(text: str) -> bool:
    return _in_order(text, GH_WORD, PR_WORD, PR_VERB) \
        or _in_order(text, GH_WORD, ISSUE_WORD, ISSUE_VERB)


def _discord_words(text: str) -> bool:
    """Whether text holds a word naming discord-bot's script or module
    (DISCORD_WORD) and, anywhere after it in the text, even in another
    command, the word post, edit or thread: discord-bot's subcommands that
    post, which the gh-post spec lists with the gh post verbs (*The gh post
    verbs are a closed list*)."""
    return _in_order(text, DISCORD_WORD, POST_OR_EDIT)


def _linear_words(text: str) -> bool:
    """Whether text holds a word naming linear-app's script or module
    (LINEAR_WORD) and, anywhere after it, the word post or edit."""
    return _in_order(text, LINEAR_WORD, LINEAR_POST)


def _names_gh(text: str) -> bool:
    return bool(GH_WORD.search(text))


def _api_word_text(text: str, *then: re.Pattern[str]) -> bool:
    """Whether text may hold an api word: the word api anywhere after a word
    naming github-app's script or module, or anywhere after python and then
    a `$` or backtick. With patterns in then, each must also match, in
    order, after the api. Coarse, like _discord_words: a line it finds no
    api word in may still be split and judged, and on a split line _app_api
    or _app_form_posts judges each api word exactly."""
    return _in_order(text, APP_WORD, API_WORD, *then) \
        or _in_order(text, PYTHON_WORD, EXPANSION, API_WORD, *then)


def _api_sends_text(text: str) -> bool:
    """Whether a line the reader cannot split holds an api after gh, or
    github-app's api word, and anywhere after that api an option that may
    send text (gh-post spec:
    *An unsplit line's api counts only when it may send text*)."""
    return _in_order(text, GH_WORD, API_WORD, API_TEXT) or _api_word_text(text, API_TEXT)


def _expanded_api(text: str) -> bool:
    """Whether text holds a variable, then one or more --identity options
    and then the word api, as `"$G" --identity b api` does. read_command
    uses it only on a line it can split."""
    return bool(VARIABLE_API.search(text))


def _mentions(text: str) -> bool:
    """Whether text mentions a post command other than gh api: gh pr or
    gh issue with a post verb, discord-bot's post, edit or thread, or
    linear-app's post or edit."""
    return _post_words(text) or _discord_words(text) or _linear_words(text)


def literal(source: str) -> bool:
    """Whether a word, as written, is one the shell does not expand: no `$`,
    backtick or backslash outside single quotes, and no `*`, `?`, `[`, `{`
    or `~` outside quotes (gh-post spec: *A literal word is one the shell
    does not expand*). A word starting with an unquoted `=`, which zsh
    replaces with a command's path, is not literal either."""
    if re.match(r"(?:''|\"\")*=", source):
        return False
    quote: str | None = None
    for char in source:
        if quote == "'":
            quote = None if char == "'" else quote
        elif char in "\\`$":
            return False
        elif quote == '"':
            quote = None if char == '"' else quote
        elif char in "'\"":
            quote = char
        elif char in "*?[{~":
            return False
    return quote is None


def _top_level(command: str) -> set[str] | None:
    """The control operators outside quotes in a line (`;`, `&&`, `(` …), or
    None when it holds a redirection, a heredoc or a word gh_shell cannot
    read. _whole_command takes a line as one whole command only when this
    holds no control operator but `;` or `&&`, which may follow an assignment
    of github-app's, discord-bot's or linear-app's script path."""
    ops: set[str] = set()
    i, n = 0, len(command)
    while i < n:
        char = command[i]
        if char in " \t\n":
            i += 1
        elif char == "#":
            end = command.find("\n", i)
            i = n if end == -1 else end
        elif char in "<>" or command.startswith("&>", i):
            return None
        elif char in ";&|()":
            end = i
            while end < n and command[end] in ";&|()":
                end += 1
            ops.add(command[i:end])
            i = end
        else:
            word = _word(command, i)
            if word is None:
                return None
            if command[word[1]:word[1] + 1] in ("<", ">"):
                return None
            i = word[1]
    return ops


def _unsubstitute(command: str) -> str | None:
    """The line with each unquoted `$(` read as a subshell's `(`, so its
    commands are split like any others (gh-post spec: *The reader splits a
    command line into simple commands*); None when a `$(` is inside double
    quotes, or the line holds a backtick outside single quotes or any `<<`
    (a heredoc or here-string), forms the reader only matches coarsely."""
    if "<<" in command:
        return None
    out: list[str] = []
    quote: str | None = None
    i = 0
    while i < len(command):
        char = command[i]
        if quote == "'":
            quote = None if char == "'" else quote
        elif char == "\\":
            out.append(command[i:i + 2])
            i += 2
            continue
        elif char == "`":
            return None
        elif char == "$" and command.startswith("$(", i):
            if quote == '"':
                return None
            out.append(" ")
            i += 1
            continue
        elif quote == '"':
            quote = None if char == '"' else quote
        elif char in "'\"":
            quote = char
        out.append(char)
        i += 1
    return "".join(out)


# -- one simple command, a github-app call read as the command it runs ------

@dataclass
class _Command:
    words: list[Word]
    fed: bool
    app: bool = False
    # A call that runs a script through a variable, as `python3 [options]
    # "$V" …` or `"$V" …`, where gh, or a post word of a skill script V held
    # earlier in the line, follows the variable. unassigned is V's name when
    # V holds none of github-app's, discord-bot's or linear-app's script
    # paths at that point; held is that script's file name when it does.
    # Either way _posts reads the call as that script's, and _read_line
    # reports it unreadable.
    unassigned: str | None = None
    held: str | None = None
    # When unassigned or held is set: the index of the variable's word in
    # the list _command_words returns for words.
    script_at: int = 0
    # Whether an earlier command in the line set the variable `unassigned`
    # names to the path of discord-bot's script, or to a word the reader
    # cannot read (see _unread_assignments).
    was_discord: bool = False
    # The same for linear-app's script.
    was_linear: bool = False
    # A call of discord-bot's script: words then hold its subcommand and
    # that subcommand's arguments.
    discord: bool = False
    # A call of linear-app's script, its words held the same way.
    linear: bool = False


ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")


def _names_script(text: str, source: str, script: str) -> bool:
    """Whether a word names a script: its text is the script's file name or
    a path ending in it, and its source, closing quotes aside, ends with that
    name too, so a name spelled with an escape or a split quote, such as
    `discord_bot.p\\y`, does not count. gh_shell names github-app's script
    by the same rule."""
    return (text == script or text.endswith("/" + script)) \
        and source.rstrip("'\"").endswith(script)


# Builtins whose NAME=value arguments assign as a bare assignment does.
DECLARING = {"export", "declare", "typeset", "local", "readonly"}


def _script_assignments(words: list[Word], scripts: set[str], script: str) -> None:
    """Track in scripts the variables a command made only of assignments
    sets to the path of script (discord-bot's or linear-app's), and drop
    those it sets to anything else, as app_assignments does for
    github-app's. A declaring builtin such as `export L=<path>` counts as
    such a command, its options aside. Untracked, `python3 "$L" post …`
    would read as an unknown script, which posts nothing the reader knows;
    tracked, the call clearly posts and, being no canonical whole line, is
    unreadable."""
    if words and words[0][0] in DECLARING and literal(words[0][1]):
        words = [word for word in words[1:] if not word[0].startswith("-")]
    if not words or not all(ASSIGNMENT.match(source) for _, source in words):
        return
    for text, source in words:
        name, _, value = text.partition("=")
        if _names_script(value, source.partition("=")[2], script):
            scripts.add(name)
        else:
            scripts.discard(name)


def _unread_assignments(words: list[Word], unread: set[str]) -> None:
    """Track in unread each variable that a command made only of
    assignments sets to a word that is not literal, such as `L=$(…)`: the
    reader cannot tell which script such a variable holds (gh-post spec:
    *A script run by an unread variable posts as a skill's would*). A word
    such as `"$HOME/discord_bot.py"`, whose own text ends in the path of
    github-app's, discord-bot's or linear-app's script, is left to the
    trackers of those scripts. A variable set to anything else is
    dropped."""
    if words and words[0][0] in DECLARING and literal(words[0][1]):
        words = [word for word in words[1:] if not word[0].startswith("-")]
    if not words or not all(ASSIGNMENT.match(source) for _, source in words):
        return
    for text, source in words:
        name, _, value = text.partition("=")
        given = source.partition("=")[2]
        if not literal(given) and not any(_names_script(value, given, script)
                                          for script in (APP_SCRIPT, DISCORD_SCRIPT, LINEAR_SCRIPT)):
            unread.add(name)
        else:
            unread.discard(name)


def _only_script_assignments(words: list[Word]) -> bool:
    return bool(words) and all(
        ASSIGNMENT.match(source) and any(
            _names_script(text.partition("=")[2], source.partition("=")[2], script)
            for script in (APP_SCRIPT, DISCORD_SCRIPT, LINEAR_SCRIPT))
        for text, source in words)


def _skill_call(words: list[Word], scripts: set[str], script: str) -> list[Word] | None:
    """The subcommand and its arguments, for a simple command that runs
    script (discord-bot's or linear-app's) with python or python3, by its
    path or a variable in scripts, past any --identity options; else None."""
    if len(words) < 3 or words[0][0].rsplit("/", 1)[-1] not in PYTHONS:
        return None
    text, source = words[1]
    variable = VARIABLE.fullmatch(source)
    if not (_names_script(text, source, script) or (
            variable and (variable.group(1) or variable.group(2)) in scripts)):
        return None
    i = 2
    while i < len(words) and (words[i][0] == "--identity"
                              or words[i][0].startswith("--identity=")):
        i += 2 if words[i][0] == "--identity" else 1
    return words[i:] if i < len(words) else None


APP_MODULE_NAME = re.compile(rf"(?:[\w.-]+\.)?{APP_MODULE}(?:\.__main__)?")


def _app_api(words: list[Word], scripts: set[str]) -> list[Word] | None:
    """The `gh api` call a github-app `api` call runs, when a simple command
    is python or python3 (PYTHONS), then the script by its path or by a
    variable assigned it earlier in the line (scripts), then any --identity
    options, then api; else None. The variable must be the whole word.
    _resolve marks a command in this form as github-app's, so a canonical
    post it carries is read as sent through github-app. _app_form_posts
    judges every other command holding an api word."""
    if len(words) < 3 or words[0][0].rsplit("/", 1)[-1] not in PYTHONS:
        return None
    text, source = words[1]
    variable = VARIABLE.fullmatch(source)
    if not (_names_script(text, source, APP_SCRIPT)
            or (variable and (variable.group(1) or variable.group(2)) in scripts)):
        return None
    i = 2
    while i < len(words) and (words[i][0] == "--identity" or words[i][0].startswith("--identity=")):
        i += 2 if words[i][0] == "--identity" else 1
    if i >= len(words) or words[i][0] != "api":
        return None
    return [("gh", "gh"), ("api", words[i][1]), *words[i + 1:]]


def _variable_script(words: list[Word]) -> tuple[str, int] | None:
    """The variable that names the script a command runs, and its word's
    index: the first word, or the word after python's options and the
    values of -X and -W, up to a -m. None when that word is not one
    variable alone, when python gets -c, or when the variable is the
    first word and the next word is a skill script's path."""
    k = 0
    if words and PYTHON.fullmatch(words[0][0].rsplit("/", 1)[-1]):
        k = 1
        while k < len(words) and words[k][0].startswith("-") and not words[k][0].startswith("-m"):
            if words[k][0].startswith("-c"):
                return None  # python runs -c's code, no script
            k += 2 if words[k][0] in ("-X", "-W") else 1
    if k >= len(words) or words[k][0]:
        return None
    # A variable run as the command with a script's path next, as in
    # `"$PY" <path>/discord_bot.py post …`, is python.
    if k == 0 and any(_names_script(text, source, script) for text, source in words[1:2]
           for script in (APP_SCRIPT, DISCORD_SCRIPT, LINEAR_SCRIPT)):
        return None
    variable = VARIABLE.fullmatch(words[k][1])
    name = variable and (variable.group(1) or variable.group(2))
    return (name, k) if name else None


def _resolve(commands: list[tuple[list[Word], bool]]) -> list[_Command]:
    """The simple commands, each call of github-app's script replaced by the
    command it runs, each call of discord-bot's or linear-app's script
    marked, and each command that only assigns one of those scripts' paths
    dropped (gh-post spec: *The reader reads posts sent through the
    github-app skill*)."""
    scripts: set[str] = set()
    discord: set[str] = set()
    ever_discord: set[str] = set()
    linear: set[str] = set()
    ever_linear: set[str] = set()
    unread: set[str] = set()
    resolved: list[_Command] = []
    for words, fed in commands:
        app_assignments(words, scripts)
        _script_assignments(words, discord, DISCORD_SCRIPT)
        _script_assignments(words, linear, LINEAR_SCRIPT)
        _unread_assignments(words, unread)
        ever_discord |= discord | unread
        ever_linear |= linear | unread
        if _only_script_assignments(words):
            continue
        lead = next((k for k, (_, src) in enumerate(words) if not ASSIGNMENT.match(src)),
                    len(words))
        run = app_command(words[lead:], scripts) or _app_api(words[lead:], scripts)
        if run:
            resolved.append(_Command(words[:lead] + run, fed, app=True))
            continue
        call = None if lead else _skill_call(words, discord, DISCORD_SCRIPT)
        if call:
            resolved.append(_Command(call, fed, discord=True))
            continue
        call = None if lead else _skill_call(words, linear, LINEAR_SCRIPT)
        if call:
            resolved.append(_Command(call, fed, linear=True))
            continue
        texts = [text for text, _ in words]
        forget_scripts(texts, scripts)
        forget_scripts(texts, discord)
        forget_scripts(texts, linear)
        command = _Command(words, fed)
        rest = _command_words(words)
        named = _variable_script(rest)
        if named:
            name, k = named
            if any(text == "gh" or name in ever_discord and text in DISCORD_POSTS
                   or name in ever_linear and text in LINEAR_POSTS for text, _ in rest[k + 1:]):
                command.held = DISCORD_SCRIPT if name in discord else LINEAR_SCRIPT \
                    if name in linear else APP_SCRIPT if name in scripts else None
                command.unassigned = None if command.held else name
                command.script_at = k
                command.was_discord = name in ever_discord
                command.was_linear = name in ever_linear
        resolved.append(command)
    return resolved


def _is_gh(words: list[Word]) -> bool:
    return bool(words) and words[0][0] == "gh" and literal(words[0][1])


def _is_api(words: list[Word]) -> bool:
    return _is_gh(words) and len(words) > 1 and words[1][0] == "api" \
        and literal(words[1][1])


def _read_file(text: str, cwd: str | None, newlines: bool = False) -> str | None:
    """The text of the regular file at path text, as the command's tool
    (gh, linear-app or discord-bot) sends it, or None; a relative path is
    resolved against cwd. gh and linear-app send the file's bytes as they
    are, carriage returns included. With newlines, as discord-bot opens
    the file, each CRLF or lone CR becomes LF. `-` is never read, since gh
    and discord-bot take it for standard input. A device, pipe or
    directory is not read either: the tool would read from it text the
    post hook running this reader cannot see."""
    if text == "-" or not text:
        return None
    target = pathlib.Path(text)
    if not target.is_absolute():
        target = pathlib.Path(cwd or ".") / target
    try:
        if not target.is_file():
            return None
        body = target.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError, ValueError):  # ValueError: a NUL byte
        return None
    return body.replace("\r\n", "\n").replace("\r", "\n") if newlines else body


# -- gh pr and gh issue ----------------------------------------------------

# The long options that carry a gh pr or gh issue command's text, or take it
# from somewhere the reader cannot see (commits, a template, an editor, a
# saved draft, the browser), and the short letters gh gives them. gh's flag
# parser, pflag, does not abbreviate long options, so each is matched whole.
TEXT_LONG = {"title", "body", "body-file", "comment", "fill", "fill-first", "fill-verbose", "template",
             "editor", "web", "recover"}
TEXT_SHORT = set("bFtcfTew")


def _sends_text(args: list[Word]) -> bool:
    """Whether a gh pr or gh issue command's arguments hold an option that
    carries text (gh-post spec: *A line whose simple commands send no text is
    no post*). A short group holding any such letter counts, though an
    earlier letter might take it as its value."""
    for text, _ in args:
        if text.startswith("--"):
            if text[2:].partition("=")[0] in TEXT_LONG:
                return True
        elif text.startswith("-") and TEXT_SHORT & set(text[1:]):
            return True
    return False


PR_ISSUE = {"pr": {"comment", "create", "edit", "review", "close", "reopen"},
            "issue": {"comment", "create", "edit", "close", "reopen"}}
VALUE_OPTIONS = {"--title", "--repo", "--base", "--head", "--label", "--assignee", "--reviewer",
                 "--milestone"}
# gh pr edit's and gh issue edit's options that add or remove a reviewer,
# label, assignee or project, each taking a value. --remove-milestone is left
# out: gh gives it no value, so _read_gh reads it as a flag. Were the reader
# to take the next word as its value, a body option there would go unread
# while gh sends the body.
EDIT_OPTIONS = {
    "pr": {"--add-reviewer", "--remove-reviewer", "--add-label", "--remove-label",
           "--add-assignee", "--remove-assignee", "--add-project", "--remove-project"},
    "issue": {"--add-label", "--remove-label", "--add-assignee", "--remove-assignee",
              "--add-project", "--remove-project"}}
REVIEW_MODES = {"--approve", "--request-changes", "--comment"}


def _gh_args(words: list[Word]) -> list[Word]:
    """words[1:] for a gh command, without a leading -R or --repo and its
    value, as gh_shell's _gh_args gives them."""
    args = words[1:]
    while args and (args[0][0] in ("-R", "--repo") or args[0][0].startswith(("--repo=", "-R"))):
        args = args[2:] if args[0][0] in ("-R", "--repo") else args[1:]
    return args


def _read_gh(words: list[Word], cwd: str | None, app: bool) -> Result:
    """The body a whole-line gh pr or gh issue command posts, read only in a
    canonical form (gh-post spec: *The canonical gh pr and gh issue posts are
    a closed list*)."""
    texts = [text for text, _ in words]
    if len(texts) < 3 or texts[1] not in PR_ISSUE:
        return _not_canonical("gh")
    noun, verb = texts[1], texts[2]
    where = f"gh {noun} {verb}"
    if verb not in PR_ISSUE[noun]:
        return _not_canonical(where)
    i = 3
    if verb != "create":
        if len(texts) < 4 or not texts[3].isdigit() or not texts[3].isascii():
            return _not_canonical(where)
        i = 4
    body_options = {"--comment"} if verb in ("close", "reopen") else {"--body", "--body-file"}
    bodies: list[tuple[str, str]] = []
    titles: list[str] = []
    modes: list[str] = []
    while i < len(texts):
        option = texts[i]
        if verb == "review" and option in REVIEW_MODES:
            modes.append(option)
            i += 1
        elif option == "--draft" and verb == "create" \
                or option == "--remove-milestone" and verb == "edit":
            i += 1
        elif option in VALUE_OPTIONS or option in body_options or (
                verb == "edit" and option in EDIT_OPTIONS[noun]):
            if i + 1 >= len(texts):
                return _not_canonical(where)
            if option in body_options:
                bodies.append((option, texts[i + 1]))
            elif option == "--title":
                titles.append(texts[i + 1])
            i += 2
        else:
            return _not_canonical(where)
    named = [Post(f"{where} --title", title, via_github_app=app, title=True)
             for title in titles]
    if not bodies and named and verb == "edit":
        return named
    if len(bodies) != 1 or (verb == "review" and len(modes) != 1):
        return _not_canonical(where)
    option, value = bodies[0]
    if option != "--body-file":
        return [Post(f"{where} {option}", value, via_github_app=app)] + named
    body = _read_file(value, cwd)
    if body is None:
        return _blocked(f"{where} --body-file {value}: {value} could not be read as a file.")
    return [Post(f"{where} --body-file {value}", body, via_github_app=app)] + named


# -- gh api ----------------------------------------------------------------

NAME = r"(?!\.{1,2}/)[A-Za-z0-9_.-]+"
# The canonical gh api posts: each endpoint pattern with its one method
# (gh-post spec: *The canonical gh api posts are a closed list*).
API_POSTS = [(re.compile(rf"repos/{NAME}/{NAME}/{tail}"), method) for tail, method in (
    ("issues", "POST"), (r"issues/[0-9]+", "PATCH"), (r"issues/[0-9]+/comments", "POST"),
    (r"issues/comments/[0-9]+", "PATCH"), ("pulls", "POST"), (r"pulls/[0-9]+", "PATCH"),
    (r"pulls/[0-9]+/comments", "POST"), (r"pulls/comments/[0-9]+", "PATCH"),
    (r"pulls/[0-9]+/reviews", "POST"))]
REVIEWS = re.compile(rf"repos/{NAME}/{NAME}/pulls/[0-9]+/reviews")
# gh api's options a read may hold beside -X GET and -f: those that take a
# value, and switches. Each written alone, its value the next word.
READ_VALUES = {"--jq", "-q", "--template", "-t", "--cache", "--hostname", "--preview", "-p"}
READ_SWITCHES = {"--paginate", "--slurp", "--include", "-i", "--silent", "--verbose"}
PLACEHOLDER = re.compile(r"\{(?:owner|repo|branch)\}")
MUTATION = re.compile(r"(?<![_0-9A-Za-z])mutation(?![_0-9A-Za-z])", re.I)


def _api_read(words: list[Word]) -> bool:
    """Whether a gh api call is a read (gh-post spec: *A gh api call is a
    read only in a plain form*): its endpoint, `-X GET` as exactly those words, `-f`
    fields and read-only options, every word literal but for an endpoint's
    `?` and gh's placeholders. With no -X, gh sends a call with a field as
    POST, so such a call is a read only with no field; graphql, which gh
    always sends as POST, is a read when its one query holds no word
    mutation."""
    endpoints: list[Word] = []
    fields: list[str] = []
    methods: list[str] = []
    i = 2
    while i < len(words):
        text, source = words[i]
        if text in ("-X", "-f") or text in READ_VALUES:
            if i + 1 >= len(words) or not literal(words[i + 1][1]):
                return False
            value = words[i + 1][0]
            if text == "-X":
                methods.append(value if words[i + 1][1] == value else "")
            elif text == "-f":
                fields.append(value)
            i += 2
            continue
        if text in READ_SWITCHES:
            i += 1
            continue
        if text.startswith("-") or not literal(PLACEHOLDER.sub("", source).replace("?", "")):
            return False
        endpoints.append((text, source))
        i += 1
    if len(endpoints) != 1 or methods not in ([], ["GET"]):
        return False
    if endpoints[0] == ("graphql", "graphql"):
        queries = [f.partition("=")[2] for f in fields if f.partition("=")[0] == "query"]
        return len(queries) == 1 and not MUTATION.search(queries[0])
    return bool(methods) or not fields


class _Bad(Exception):
    pass


def _no_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
    keys = [key for key, _ in pairs]
    if len(keys) != len(set(keys)):
        raise _Bad("it holds a key twice")
    return dict(pairs)


def _read_api(words: list[Word], cwd: str | None, app: bool) -> Result:
    """The bodies a whole-line gh api write posts, read only in a canonical
    form: `gh api <endpoint> -X <method> --input <file>`, in any order."""
    texts = [text for text, _ in words]
    rest = texts[2:]
    shown = " ".join(source for _, source in words)
    if len(rest) != 5 or not all(literal(source) for _, source in words):
        return _not_canonical(f"`{shown}`")
    method = file = endpoint = None
    i = 0
    while i < len(rest):
        if rest[i] in ("-X", "--input") and i + 1 < len(rest):
            if rest[i] == "-X" and method is None:
                method = rest[i + 1]
            elif rest[i] == "--input" and file is None:
                file = rest[i + 1]
            else:
                return _not_canonical(f"`{shown}`")
            i += 2
        elif endpoint is None and not rest[i].startswith("-"):
            endpoint = rest[i]
            i += 1
        else:
            return _not_canonical(f"`{shown}`")
    if endpoint is None or file is None or not any(
            pattern.fullmatch(endpoint) and method == want for pattern, want in API_POSTS):
        return _not_canonical(f"`{shown}`")
    where = f"gh api {endpoint} --input {file}"
    text = _read_file(file, cwd)
    if text is None:
        return _blocked(f"{where}: {file} could not be read as a file.")
    try:
        data = json.loads(text, object_pairs_hook=_no_duplicates)
        if not isinstance(data, dict):
            raise _Bad("it is not a JSON object")
        data = cast(dict[str, object], data)
        posts: list[Post] = []
        if "body" in data:
            if not isinstance(data["body"], str):
                raise _Bad("its body is not a string")
            posts.append(Post(f"{where} body", data["body"], via_github_app=app))
        if "title" in data:
            if not isinstance(data["title"], str):
                raise _Bad("its title is not a string")
            posts.append(Post(f"{where} title", data["title"], via_github_app=app, title=True))
        if REVIEWS.fullmatch(endpoint) and "comments" in data:
            comments = data["comments"]
            if not isinstance(comments, list):
                raise _Bad("its comments are not a list")
            for k, item in enumerate(cast(list[object], comments)):
                body = cast(dict[str, object], item).get("body") \
                    if isinstance(item, dict) else None
                if not isinstance(body, str):
                    raise _Bad(f"comments[{k}].body is not a string")
                posts.append(Post(f"{where} comments[{k}].body", body, via_github_app=app))
        if not posts:
            raise _Bad("it holds no body or title")
        return posts
    except ValueError:
        return _blocked(f"{where}: {file} is not JSON.")
    except _Bad as bad:
        return _blocked(f"{where}: {file} cannot be read as a post: {bad}.")


# -- discord-bot -------------------------------------------------------------

DISCORD_QUIET = {"delete", "read", "check", "invite-url", "store-token", "forget-token"}
THREAD_OPTIONS = {"--channel", "--message-id"}


def _read_discord(words: list[Word], cwd: str | None) -> Result:
    """The message a whole-line discord-bot call posts: none for a
    subcommand that posts no text; for post and edit, the file that the
    one `--message-file <file>` names, with no other option starting
    `--message` except `--message-id` (gh-post spec: *The reader reads
    discord-bot's post and edit only from a message file*)."""
    texts = [text for text, _ in words]
    if texts[0] in DISCORD_QUIET and literal(words[0][1]):
        return NoPost()
    if texts[0] == "thread" and all(literal(source) for _, source in words):
        return _read_thread(texts)
    if texts[0] not in ("post", "edit") or not all(literal(source) for _, source in words):
        return _not_canonical("discord-bot")
    where = f"discord-bot {texts[0]}"
    given = [k for k, text in enumerate(texts) if text == "--message-file"]
    if len(given) != 1 or given[0] + 1 >= len(texts) \
            or texts[given[0] + 1].startswith("-") or any(
                text.startswith("--message") and text != "--message-id"
                and not text.startswith("--message-id=")
                for k, text in enumerate(texts) if k != given[0]):
        return _not_canonical(where)
    file = texts[given[0] + 1]
    body = _read_file(file, cwd, newlines=True)
    if body is None:
        return _blocked(f"{where} --message-file {file}: {file} could not be read as a file.")
    return [Post(f"{where} --message-file {file}", body, "discord")]


def _read_thread(texts: list[str]) -> Result:
    """For a discord-bot thread call that is the whole command line, texts
    holding thread and the words after it: its --name value as a Discord
    title, when --name comes once and every other option is --channel or
    --message-id, each at most once, each value the next word and not
    starting with -. Anything else makes the call unreadable, an --identity
    after thread included, since it belongs before thread; discord-bot
    accepts an abbreviated option, such as `--na` for --name, so an unknown
    word may be one (gh-post spec: *A discord-bot thread's name is read as a
    title*)."""
    names: list[str] = []
    seen: set[str] = set()
    i = 1
    while i < len(texts):
        option = texts[i]
        if i + 1 >= len(texts) or texts[i + 1].startswith("-") or option in seen or not (
                option == "--name" or option in THREAD_OPTIONS):
            return _not_canonical("discord-bot thread")
        seen.add(option)
        if option == "--name":
            names.append(texts[i + 1])
        i += 2
    if len(names) != 1:
        return _not_canonical("discord-bot thread")
    return [Post("discord-bot thread --name", names[0], "discord", title=True)]


# -- linear-app --------------------------------------------------------------

# Paths under these folders reach standard input or another stream, so a
# body file there is refused by its folder. The regular-file check alone
# misses one: /dev/stdin reaches a regular file when standard input is a
# redirect, and the hook opening it would read its own standard input, not
# the text sent.
DEVICE_DIRS = ("/dev/", "/proc/")


def _names_device(text: str, cwd: str | None) -> bool:
    """Whether the path, or any link it leads through, is under /dev or
    /proc. Each link is followed one hop at a time: on Linux /dev/stdin
    leads through /proc/self/fd/0 to whatever standard input is, so a fully
    resolved path can look like an ordinary file."""
    hop = os.path.normpath(os.path.join(cwd or ".", text))
    try:
        for _ in range(40):  # the kernel's own limit on links followed
            if hop.startswith(DEVICE_DIRS):
                return True
            if not os.path.islink(hop):
                return False
            hop = os.path.normpath(os.path.join(os.path.dirname(hop), os.readlink(hop)))
    except (OSError, ValueError):
        return True
    return True


def _read_linear(words: list[Word], cwd: str | None) -> Result:
    """The comment a whole-line linear-app post or edit call posts; _read_whole
    calls this once _linear_posts finds the call posts. The body is the
    regular file that the one `--body-file <file>` names. Any other word
    starting `--b` that is a prefix of --body-file, such as `--body`, or
    `--body-file=c.md`, makes the call unreadable: argparse could take such
    a word for --body-file, so the reader cannot be sure which file is sent
    (gh-post spec: *The reader reads linear-app's post and edit only from a
    body file*)."""
    texts = [text for text, _ in words]
    if texts[0] not in LINEAR_POSTS or not all(literal(source) for _, source in words):
        return _not_canonical("linear-app")
    where = f"linear-app {texts[0]}"
    given = [k for k, text in enumerate(texts) if text == "--body-file"]
    if len(given) != 1 or given[0] + 1 >= len(texts) \
            or texts[given[0] + 1].startswith("-") or any(
                text.startswith("--b") and "--body-file".startswith(text.split("=", 1)[0])
                for k, text in enumerate(texts) if k != given[0]):
        return _not_canonical(where)
    file = texts[given[0] + 1]
    body = None if _names_device(file, cwd) else _read_file(file, cwd)
    if body is None:
        return _blocked(f"{where} --body-file {file}: {file} could not be read as a regular file.")
    return [Post(f"{where} --body-file {file}", body, "linear")]


# -- a whole command line --------------------------------------------------

def _split(command: str) -> tuple[list[tuple[list[Word], bool]], bool] | None:
    """The line as gh_shell's _commands splits it: (simple commands,
    grouped), grouped being True when input may reach more than one simple
    command. A line that does not split is tried again with each unquoted
    `$(` read as a subshell (_unsubstitute). When the line splits and holds
    an unquoted `$(`, the list also gets each command around a
    substitution, whole, with the substitution as one word (_substituted).
    None when the line holds a form the reader cannot split exactly."""
    read = _commands(command)
    if read is None and "$(" in command:
        unsubstituted = _unsubstitute(command)
        read = _commands(unsubstituted) if unsubstituted is not None else None
    outer = _commands(_substituted(command)) if read is not None and "$(" in command else None
    if read is not None and outer is not None:
        read = (read[0] + outer[0], read[1])
    return read


# The word _substituted puts in place of a substitution; a block message
# shows it as `$(…)`.
SUBSTITUTION = "$__substitution__"


def _substituted(command: str) -> str:
    """The line with each unquoted `$(…)` replaced by one variable word, so
    the command around a substitution is judged whole, for _split."""
    out: list[str] = []
    quote: str | None = None
    depth = 0
    i = 0
    while i < len(command):
        char = command[i]
        if quote == "'":
            quote = None if char == "'" else quote
        elif char == "\\":
            if not depth:
                out.append(command[i:i + 2])
            i += 2
            continue
        elif char == "$" and command.startswith("$(", i) and quote is None:
            if not depth:
                out.append(SUBSTITUTION)
            depth += 1
            i += 2
            continue
        elif quote == '"':
            quote = None if char == '"' else quote
        elif char in "'\"":
            quote = char
        elif depth and char == "(":
            depth += 1
        elif depth and char == ")":
            depth -= 1
            i += 1
            continue
        if not depth:
            out.append(char)
        i += 1
    return "".join(out)


def _whole_command(command: str) -> _Command | None:
    """The one simple command the line is: a gh call or a call of
    discord-bot's or linear-app's script, with nothing beside it but
    assignments of a script's path, and no redirection, pipe, subshell or
    substitution."""
    ops = _top_level(command)
    if ops is None or not ops <= {";", "&&"}:
        return None
    split = _commands(command)
    if split is None or split[1]:
        return None
    resolved = [c for c in _resolve(split[0]) if c.words]
    if len(resolved) != 1 or not (resolved[0].discord or resolved[0].linear
                                  or _is_gh(resolved[0].words)):
        return None
    return resolved[0]


def gh_command(command: str) -> list[str] | None:
    """The arguments after `gh`, less any leading -R and its value, when
    the line is one whole gh command, run directly or through github-app's
    script; else None."""
    whole = _whole_command(command)
    if whole is None or whole.discord or whole.linear:
        return None
    return [text for text, _ in _gh_args(whole.words)]


def _names(words: list[Word]) -> list[str]:
    return [text.lstrip("=").rsplit("/", 1)[-1] for text, _ in words]


PYTHON = re.compile(r"python[0-9.]*")
# A word that expands to a list of arguments.
ARGUMENT_LIST = re.compile(r"\$\{?[@*]|\[[@*]\]")
# gh pr and gh issue options that take no value.
NO_VALUE = {"--draft", "-d", "--remove-milestone", "--fill", "--fill-first", "--fill-verbose",
            "--web", "-w", "--no-maintainer-edit", "--dry-run", "--approve",
            "--request-changes", "--edit-last", "--delete-last", "--yes"}
# The gh pr and gh issue verbs that post text.
POST_VERBS = {"pr": set(PR_VERBS), "issue": set(ISSUE_VERBS)}


def _noun(args: list[Word]) -> int | None:
    """Where a gh command's pr or issue stands: the first word that is not
    an option or the value right after one; None when that word is anything
    else."""
    for k, (text, _) in enumerate(args):
        if text in PR_ISSUE:
            return k
        if not text.startswith("-") and not (k and args[k - 1][0].startswith("-")):
            return None
    return None


def _gh_posts(words: list[Word]) -> bool:
    """Whether a gh command clearly posts, which is when one of these
    holds, a word being literal as literal() defines it:
    - a gh pr or gh issue post verb has an option carrying text;
    - such a verb has an argument list that is not literal ("$@",
      "${a[@]}"), which may hold such an option;
    - such a verb has more positional words than targets (create and new
      take none, the other verbs one), and one of them is not literal;
    - the noun or the verb is not literal, and an option carries text."""
    args = _gh_args(words)
    noun = _noun(args)
    if noun is None:
        return bool(args) and not literal(args[0][1]) and _sends_text(args)
    at = noun + 1
    while at < len(args) and args[at][0].startswith("-"):
        # An option between the noun and the verb, such as -R o/r.
        at += 1 if "=" in args[at][0] or len(args[at][0]) > 2 and args[at][0][1] != "-" else 2
    if at >= len(args):
        return False
    verb, verb_source = args[at]
    if not literal(verb_source):
        return _sends_text(args)
    if verb not in POST_VERBS[args[noun][0]]:
        return False
    if _sends_text(args):
        return True
    rest = args[at + 1:]
    positional: list[str] = []
    for k, (text, source) in enumerate(rest):
        if not literal(source) and ARGUMENT_LIST.search(source):
            return True
        if not (text.startswith("-") or k and rest[k - 1][0].startswith("-")
                and "=" not in rest[k - 1][0] and rest[k - 1][0] not in NO_VALUE):
            positional.append(source)
    targets = 0 if verb in ("create", "new") else 1
    return len(positional) > targets and not all(literal(source) for source in positional)


# gh api's options that take the next word as their value.
API_VALUES = READ_VALUES | {"-X", "--method", "-f", "--raw-field", "-F", "--field", "-H", "--header",
                            "--input"}
# A variable that is the whole of a path's owner, repository or both. It must
# not match SUBSTITUTION, the word put in place of a `$(…)`: the spec lets
# only a variable stand there.
PATH_VARIABLE = rf"(?!{re.escape(SUBSTITUTION)})\$(?:\w+|\{{\w+\}})"
GIT_DATA = re.compile(
    rf"/?repos/(?:{PATH_VARIABLE}|(?:{NAME}|{PATH_VARIABLE}|\{{owner\}})"
    rf"/(?:{NAME}|{PATH_VARIABLE}|\{{repo\}}))"
    r"/git/(?:blobs|commits|refs|tags|trees)(?:[/?].*)?", re.S)


def _git_data(words: list[Word]) -> bool:
    """Whether a gh api call's endpoint, its first word that is no option or
    option's value, is one of GitHub's git data endpoints. A write there is
    on no issue or pull request (gh-post spec: *A gh api write to a git data
    endpoint is no post*)."""
    k = 2
    while k < len(words) and words[k][0].startswith("-"):
        k += 2 if words[k][0] in API_VALUES else 1
    return k < len(words) and bool(GIT_DATA.fullmatch(re.sub("[\"']", "", words[k][1])))


def _api_posts(words: list[Word]) -> bool:
    """Whether a gh api call clearly posts. A call to a git data endpoint
    never does. A graphql call posts when it takes --input, or its query
    field holds a mutation, comes from a file or expands. Any other call
    posts when it sends a field or takes --input, unless its method is
    GET."""
    if _api_read(words) or _git_data(words):
        return False
    texts = [text for text, _ in words[2:]]
    sources = [source for _, source in words[2:]]
    method: str | None = None
    fields: list[tuple[str, str]] = []
    sends = False
    k = 0
    while k < len(texts):
        text = texts[k]
        if text in ("-X", "--method", "-f", "-F", "--field", "--raw-field") and k + 1 < len(texts):
            if text in ("-X", "--method"):
                method = texts[k + 1]
            else:
                fields.append((texts[k + 1], sources[k + 1]))
            k += 2
            continue
        if text.startswith("-X") and len(text) > 2:
            method = text[2:]
        elif text.startswith("--method="):
            method = text.partition("=")[2]
        elif text.startswith(("--field=", "--raw-field=")):
            fields.append((text.partition("=")[2], sources[k]))
        elif text[:2] in ("-f", "-F") and len(text) > 2:
            fields.append((text[2:], sources[k]))
        elif text == "--input" or text.startswith("--input="):
            sends = True
        k += 1
    if "graphql" in texts or "/graphql" in texts:
        return sends or any(MUTATION.search(value) or _expands(source)
                            or value.partition("=")[2].startswith("@")
                            for value, source in fields if value.partition("=")[0] == "query")
    if method is not None and method.upper() == "GET":
        return False
    return sends or bool(fields)


def _expands(source: str) -> bool:
    """Whether a word as written holds a $ or backtick outside single
    quotes and not escaped."""
    unquoted = re.sub(r"\\.", "", re.sub(r"'[^']*'", "", source))
    return "$" in unquoted or "`" in unquoted


def _subcommand(words: list[Word]) -> str | None:
    """A skill script's subcommand, from its words after the script: the
    first word after any options and their values (gh-post spec: *A skill's
    script clearly posts by its subcommand*). A `--` takes no value: the
    script's argparse drops it and reads the next word as the subcommand."""
    k = 0
    while k < len(words) and words[k][0].startswith("-"):
        k += 1 if "=" in words[k][0] or words[k][0] == "--" else 2
    return words[k][0] if k < len(words) else None


def _discord_posts(words: list[Word]) -> bool:
    """Whether a discord-bot call's words, after the script, clearly post:
    its subcommand is post, edit or thread."""
    return _subcommand(words) in DISCORD_POSTS


def _linear_posts(words: list[Word]) -> bool:
    """Whether a linear-app call's words, after the script, clearly post:
    its subcommand is post or edit."""
    return _subcommand(words) in LINEAR_POSTS


def _python_posts(words: list[Word]) -> bool | None:
    """Whether a command clearly posts (see _posts) whose first word is
    python, github-app's script or no literal word, as its callers pass
    it. It posts when python runs discord-bot's script or module with the
    subcommand post, edit or thread. Otherwise it posts in github-app's
    form: right after the script or module python runs, of any name, or
    after the first word when it is not python, come any `--identity`
    options and then `gh`, or `run` and one optional `--`, starting a
    command that posts. A first word that is no literal word is tried as
    both python and the script."""
    if not PYTHON.fullmatch(_names(words[:1])[0]):
        posts = _app_form_posts(words, 0)
        return _python_args_post(words) if posts is None and not literal(words[0][1]) else posts
    return _python_args_post(words)


def _python_args_post(words: list[Word]) -> bool | None:
    """Whether words[1:], read as python's arguments, clearly post (see
    _python_posts): python's options and the values of -X and -W come
    first, then the script, or the module after -m or joined to it."""
    k = 1
    while k < len(words) and words[k][0].startswith("-") and not words[k][0].startswith("-m"):
        k += 2 if words[k][0] in ("-X", "-W") else 1
    if k < len(words) and words[k][0].startswith("-m"):
        joined = words[k][0] != "-m"
        if not joined and k + 1 >= len(words):
            return None
        module = words[k][0][2:] if joined else words[k + 1][0]
        name = module.removesuffix(".__main__").split(".")[-1]
        if name == DISCORD_MODULE:
            return _discord_posts(words[k + (1 if joined else 2):]) or None
        if name == LINEAR_MODULE:
            return _linear_posts(words[k + (1 if joined else 2):]) or None
        return _app_form_posts(words, k if joined else k + 1)
    if k < len(words) and words[k][0].endswith(DISCORD_SCRIPT):
        return _discord_posts(words[k + 1:]) or None
    if k < len(words) and words[k][0].endswith(LINEAR_SCRIPT):
        return _linear_posts(words[k + 1:]) or None
    return _app_form_posts(words, k)


def _app_form_posts(words: list[Word], script: int) -> bool | None:
    """Whether the command whose script or module, of any name, is at index
    script clearly posts. After any --identity options, it may hold a gh
    call that posts, with or without `run [--]` before it, or an api word
    (gh-post spec: *An api word is an api after a word that may name
    github-app*; *A command run by a variable may hold an api word*). False
    when it holds an api word that clearly posts nothing; None when it holds
    neither."""
    i = script + 1
    while i < len(words) and (words[i][0] == "--identity" or words[i][0].startswith("--identity=")):
        i += 2 if words[i][0] == "--identity" else 1
    if i >= len(words):
        return None
    if words[i][0] == "run":
        rest = words[i + 1:]
        rest = rest[1:] if rest[:1] and rest[0][0] == "--" else rest
        return bool(rest) and _starts_post(rest)
    if words[i][0] == "api":
        text, source = words[script]
        if not (text.endswith(APP_SCRIPT) or APP_MODULE_NAME.fullmatch(text.removeprefix("-m"))):
            # An expanded script may be github-app's; an expanded -m module or -c code is not read.
            may_name = not literal(source) and not words[script - 1][0].startswith(("-m", "-c")) \
                and not text.startswith("-m") \
                if PYTHON.fullmatch(_names(words[:1])[0]) \
                else all(VARIABLE.fullmatch(src) for _, src in words[:script + 1])
            if not may_name:
                return None
        return _api_posts([("gh", "gh"), *words[i:]])
    return _names(words[i:i + 1])[0] == "gh" and _starts_post(words[i:]) or None


def _starts_post(words: list[Word]) -> bool:
    """Whether the command these words start clearly posts: gh, gh api,
    discord-bot's, linear-app's or github-app's script, python running one
    of them, or a first word that is no literal word, followed by a skill
    script's subcommand and arguments or by gh's arguments."""
    name = _names(words[:1])[0]
    if name == "gh":
        return _api_posts(words) if len(words) > 1 and words[1][0] == "api" else _gh_posts(words)
    if name.endswith(DISCORD_SCRIPT):
        return _discord_posts(words[1:])
    if name.endswith(LINEAR_SCRIPT):
        return _linear_posts(words[1:])
    if PYTHON.fullmatch(name) or name.endswith(APP_SCRIPT):
        return bool(_python_posts(words))
    if not literal(words[0][1]):
        posts = _python_posts(words)
        return _starts_post([("gh", "gh")] + words[1:]) if posts is None else posts
    return False


def _command_words(words: list[Word]) -> list[Word]:
    """words past any leading reserved words, assignments and a function's
    `function NAME`. time is kept: it runs the command after it, so a
    command under time is not read."""
    while words:
        if words[0][1] in RESERVED - {"time"} or ASSIGNMENT.match(words[0][0]):
            words = words[1:]
        elif words[0][0] == "function":
            words = words[2:]
        else:
            break
    return words


def _posts(command: _Command) -> bool:
    """Whether a simple command clearly posts. A command run through
    another command is not read."""
    words = _command_words(command.words)
    if not words:
        return False
    if command.discord:
        return _discord_posts(words)
    if command.linear:
        return _linear_posts(words)
    if command.unassigned or command.held:
        after = words[command.script_at + 1:]
        return bool(_python_posts(words)) or command.was_discord and _discord_posts(after) \
            or command.was_linear and _linear_posts(after)
    return _starts_post(words)


def _read_line(resolved: list[_Command], grouped: bool) -> Result:
    """What a line other than one canonical command posts: unreadable when
    a simple command in it clearly posts (_posts), since only a whole-line
    canonical post is read; otherwise no post."""
    for command in resolved:
        if not _posts(command):
            continue
        words = _command_words(command.words)
        source = " ".join(src for _, src in words).replace(SUBSTITUTION, "$(…)")
        if command.unassigned:
            return _unassigned(command.unassigned)
        script = DISCORD_SCRIPT if command.discord else LINEAR_SCRIPT if command.linear else None
        if command.fed:
            return _fed_blocker(script or command.held
                                or ("gh" if _names(words)[0] == "gh" else source))
        if grouped:
            return _blocked(GROUPED)
        return _not_canonical(f"`{script} {source}`" if script else f"`{source}`")
    return NoPost()


# The reader guards against an agent's honest mistakes: on a line it can
# split, it makes unreadable only a command that clearly posts and is no
# canonical whole-line post. A command run through another command, such as
# under xargs or time, is never looked at, so it passes as no post. A line
# the splitter cannot read is matched coarsely: it is unreadable when its
# text mentions a gh pr or gh issue post verb, a discord-bot or linear-app
# post, or a gh api call with an option after it that may send text, and
# passes otherwise. So such a line that only names a post command, such as
# a heredoc commit message, is unreadable (commit with -F <file> instead),
# and a post the match does not recognise passes, which is rare, as an
# honest agent writes a post plainly. Add no checks for a deliberately disguised command;
# a hijacked agent bypasses any line check with a script or curl.
def read_command(command: str, cwd: str | None) -> Result:
    """What a Bash command line posts (gh-post spec): a list of the texts
    sent, when the whole line is one canonical post; unreadable when a command in the line clearly
    posts and is no canonical whole-line post, or when the line cannot be
    split and mentions a post command or a gh api call that may send text;
    otherwise no post."""
    if not (_names_gh(command) or _discord_words(command) or _linear_words(command)
            or _api_word_text(command) or _expanded_api(command)):
        return NoPost()
    split = _split(command)
    if split is None:
        if _mentions(command) or _api_sends_text(command):
            return _not_canonical("this command")
        return NoPost()
    commands, grouped = split
    whole = _whole_command(command)
    if whole is not None:
        return _read_whole(whole, cwd)
    return _read_line(_resolve(commands), grouped)


def _read_whole(whole: _Command, cwd: str | None) -> Result:
    if not _posts(whole):
        return NoPost()
    if whole.discord:
        return _read_discord(whole.words, cwd)
    if whole.linear:
        return _read_linear(whole.words, cwd)
    if _is_api(whole.words):
        return _read_api(whole.words, cwd, whole.app)
    if not all(literal(source) for _, source in whole.words):
        return _not_canonical(f"`{' '.join(source for _, source in whole.words)}`")
    return _read_gh(whole.words, cwd, whole.app)


# -- a tool call -----------------------------------------------------------

BODY_KEYS = {"body", "comment"}
# A GitHub or Linear MCP tool: its server name, the part of its name
# between mcp__ and the next __, holds github or linear, ignoring case. A
# server name holding both matches both, and read_posts makes that tool
# unreadable (gh-post spec: *An MCP tool's server name tells GitHub's tools
# from Linear's*). GITHUB_MCP copies gh_shell.py's and must match it.
GITHUB_MCP = re.compile(r"^mcp__(?:(?!__).)*github(?:(?!__).)*__", re.I)
LINEAR_MCP = re.compile(r"^mcp__(?:(?!__).)*linear(?:(?!__).)*__", re.I)
LINEAR_WRITES = ("save_", "create_", "update_", "submit_")
BOTH_SERVERS = ("This MCP tool's server name holds both github and linear, so "
                "the hook cannot tell which service it posts to.")
# The keys whose strings hold no text Linear shows (gh-post spec: *The
# no-text list names keys that hold no text*).
NO_TEXT_KEYS = frozenset((
    "id issue project initiative cycle team teamId parent parentId lead leadTeam addTeams "
    "removeTeams setTeams addInitiatives removeInitiatives setInitiatives labels pipeline "
    "stage releases rangeFromRelease rangeToRelease urlOrId commentId draftId user "
    "externalUserId githubTeamId removedIssueLinks commitSha state health type decision "
    "statusAction groupType startDateResolution targetDateResolution startDate targetDate "
    "startedAt completedAt createdAt color").split())


def body_fields(value: object, path: str = "") -> list[Post]:
    """A Post for every non-blank string under a key BODY_KEYS names, and a
    title for every one under a key named title, at any depth, in a GitHub
    MCP tool's input. Keys match in any case."""
    found: list[Post] = []
    if isinstance(value, dict):
        for key, item in cast(dict[object, object], value).items():
            where = f"{path}.{key}" if path else str(key)
            if str(key).lower() in BODY_KEYS and isinstance(item, str) and item.strip():
                found.append(Post(where, item))
            elif str(key).lower() == "title" and isinstance(item, str) and item.strip():
                found.append(Post(where, item, title=True))
            else:
                found.extend(body_fields(item, where))
    elif isinstance(value, list):
        for index, item in enumerate(cast(list[object], value)):
            found.extend(body_fields(item, f"{path}[{index}]"))
    return found


def _mcp(tool_input: object) -> Result:
    return body_fields(tool_input) or NoPost()


LINEAR_TITLES = {"title", "name"}
LINEAR_SUMMARIES = {"summary", "description"}


def _strings(value: object, key: str = "") -> list[tuple[str, str]]:
    """Each string in value with the key it sits under: its nearest object
    key, so a string in a list takes the list's key."""
    if isinstance(value, str):
        return [(key, value)]
    found: list[tuple[str, str]] = []
    if isinstance(value, dict):
        for name, item in cast(dict[object, object], value).items():
            found += _strings(item, str(name))
    elif isinstance(value, list):
        for item in cast(list[object], value):
            found += _strings(item, key)
    return found


def _text_keys(value: object) -> set[str]:
    """The keys that a string in value sits under and that are on neither
    the no-text list nor among the keys read as titles or summary text."""
    return {key for key, _ in _strings(value)
            if key not in NO_TEXT_KEYS | LINEAR_TITLES | LINEAR_SUMMARIES}


def _linear_write(tool: str, given: dict[str, object]) -> Result:
    """The titles and summary text of a Linear write tool other than
    save_comment and save_issue (gh-post spec: *Another Linear write tool
    sends no post only when it holds no text*; *A Linear write tool's titles
    and descriptions are read*). A string under a key that is neither on the
    no-text list nor read as a title or summary text makes the call
    unreadable."""
    keys = _text_keys(given)
    if keys:
        return _blocked(f"Linear {tool}: {', '.join(sorted(keys))} may hold text the hook "
                        "cannot check.")
    posts = [Post(key, text, "linear", title=key in LINEAR_TITLES,
                  summary_text=key in LINEAR_SUMMARIES)
             for key, text in _strings(given)
             if key in LINEAR_TITLES | LINEAR_SUMMARIES and text.strip()]
    return posts or NoPost()


def _linear(tool: str, tool_input: object) -> Result:
    """A Linear MCP save_comment's body or save_issue's description (gh-post
    spec: *The reader reads a Linear MCP comment or issue description*). A
    save_issue holding `patch`, or `template` with no description text,
    takes its text from what Linear already holds, so it is unreadable."""
    if not isinstance(tool_input, dict):
        return NoPost()
    given = cast(dict[str, object], tool_input)
    key = {"save_comment": "body", "save_issue": "description"}.get(tool)
    if key is None:
        # A write tool is read by _linear_write; a tool whose name starts with
        # none of LINEAR_WRITES, such as get_issue, sends no post.
        return _linear_write(tool, given) if tool.startswith(LINEAR_WRITES) else NoPost()
    text = given.get(key)
    if tool == "save_issue" and ("patch" in given or (
            "template" in given and not (isinstance(text, str) and text))):
        return _blocked(f"Linear {tool}: a patch or a template builds the description from "
                        "what Linear holds, so what it posts cannot be checked. Send the whole "
                        "description instead.")
    title = given.get("title") if tool == "save_issue" else None
    named = [Post("title", title, "linear", title=True)] \
        if isinstance(title, str) and title.strip() else []
    if text is None:
        return named or NoPost()
    if not isinstance(text, str):
        return _blocked(f"Linear {tool}: its {key} is not text.")
    return [Post(key, text, "linear", summary_text=tool == "save_issue")] + named


def read_posts(payload: dict[str, Any], host: str) -> Result:
    """What the hook payload's tool call posts. host is "claude" or
    "cursor", as prose's hook names it, since the two hosts send different
    payload shapes. A call that posts several bodies, such as a review with
    comments, gives one Post per body."""
    cwd = payload.get("cwd")
    cwd = cwd if isinstance(cwd, str) else None
    if host == "cursor":
        if "command" in payload and "tool_name" not in payload:
            command = payload.get("command")
            return read_command(command if isinstance(command, str) else "", cwd)
        server = payload.get("mcp_server_name")
        server = server.lower() if isinstance(server, str) else ""
        tool_input: object = payload.get("tool_input")
        if isinstance(tool_input, str):
            try:
                tool_input = json.loads(tool_input)
            except ValueError:
                tool_input = {}
        if "github" in server and "linear" in server:
            return _blocked(BOTH_SERVERS)
        if "github" in server:
            return _mcp(tool_input)
        if "linear" in server:
            name = payload.get("tool_name")
            return _linear(name if isinstance(name, str) else "", tool_input)
        return NoPost()
    tool = payload.get("tool_name")
    tool = tool if isinstance(tool, str) else ""
    tool_input = payload.get("tool_input") or {}
    if GITHUB_MCP.match(tool) and LINEAR_MCP.match(tool):
        return _blocked(BOTH_SERVERS)
    if GITHUB_MCP.match(tool):
        return _mcp(tool_input)
    if LINEAR_MCP.match(tool):
        return _linear(LINEAR_MCP.sub("", tool), tool_input)
    if tool == "Bash" and isinstance(tool_input, dict):
        command = cast(dict[str, object], tool_input).get("command")
        return read_command(command if isinstance(command, str) else "", cwd)
    return NoPost()
